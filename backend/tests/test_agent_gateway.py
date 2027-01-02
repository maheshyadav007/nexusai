import json
import sys
import uuid
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest

from nexusai.kernel.config import Config
from nexusai.kernel.database import Database
from nexusai.kernel.event_bus import EventBus
from nexusai.kernel.home import create_home
from nexusai.kernel.module import Context
from nexusai.modules.agent import context, gateway, gemini_api, guard, providers
from nexusai.modules.agent.gateway import DailyCapReached, Layer, call_model
from nexusai.modules.agent.guard import (
    DAMAGED_KEY,
    DamagedToken,
    DataGuard,
    GuardBlocked,
    default_rules,
)
from nexusai.modules.agent.providers import (
    UNREADABLE_KEY,
    ChatGptProvider,
    Message,
    ModelFlagged,
    ModelRateLimited,
    ModelRequest,
    ModelServerError,
    ModelUnavailable,
    OpenAiCompatibleProvider,
    RawText,
    ReasoningChunk,
    ReplyReader,
    TextChunk,
    ToolCall,
    ToolSpec,
    Usage,
    _chat_messages,
    _json_tool_calls,
    _responses_input,
)
from nexusai.modules.models import module as models
from nexusai.modules.notifications.module import notifications_module

SECRET = "kim.j@samsung.com"
LINK = "http://wiki.samsung.net/proj-x"
PHONE = "+91 98765 43210"


@pytest.fixture
def ctx(config: Config) -> Iterator[Context]:
    create_home(config.home)
    db = Database(config.database_path)
    db.migrate(
        [
            guard.MIGRATION,
            gateway.MIGRATION,
            gateway.GENERATION_MIGRATION,
            gateway.AGENT_CAP_MIGRATION,
            gateway.RUN_LIMIT_MIGRATION,
            gateway.RUN_LIMIT_SINCE_MIGRATION,
            gateway.RUN_RECORD_MIGRATION,
            gateway.CACHED_MIGRATION,
            *notifications_module.migrations,
        ]
    )
    bus = EventBus(db, config)
    yield Context(bus=bus, config=config, trace_id="t")
    db.close()


class FakeProvider:
    name = "fake"

    def __init__(self, script: list[Any] | None = None) -> None:
        self.script = script if script is not None else [TextChunk("ok"), Usage(10, 2)]
        self.requests: list[ModelRequest] = []

    def stream(self, request: ModelRequest) -> Iterator[Any]:
        self.requests.append(request)
        for item in self.script:
            if isinstance(item, Exception):
                raise item
            yield item


@pytest.fixture
def provider(monkeypatch: pytest.MonkeyPatch) -> FakeProvider:
    fake = FakeProvider()
    monkeypatch.setattr(gateway, "resolve_provider", lambda _: (fake, "fake-model"))
    return fake


def everything_sent(request: ModelRequest) -> str:
    calls = [str(call.arguments) for m in request.messages for call in m.tool_calls]
    return " ".join(
        [
            request.instructions,
            *[m.text for m in request.messages],
            *calls,
            *[str(t.parameters) + t.description for t in request.tools],
        ]
    )


def test_rules_catch_the_starter_values(ctx: Context) -> None:
    guarded = DataGuard(ctx.bus.db, default_rules())
    masked = guarded.mask(
        f"Ask {SECRET}, see {LINK} or call {PHONE} and 9876543210. Priya Nair agrees."
    )
    for value in (SECRET, "samsung", "98765", "9876543210"):
        assert value not in masked
    assert "<EMAIL_" in masked and "<INT_URL_" in masked and "<PHONE_" in masked
    assert "Priya Nair" in masked


def test_plain_text_and_ordinary_numbers_are_left_alone(ctx: Context) -> None:
    guarded = DataGuard(ctx.bus.db, default_rules())
    text = "Invoice 1234567 for 2026 at https://example.org/page costs 50000."
    assert guarded.mask(text) == text


def test_tokens_are_stable_and_round_trip(ctx: Context) -> None:
    guarded = DataGuard(ctx.bus.db, default_rules())
    first = guarded.mask(f"{SECRET} and {SECRET}")
    token = first.split()[0]
    assert first == f"{token} and {token}"
    assert DataGuard(ctx.bus.db, default_rules()).mask(SECRET) == token
    assert guarded.restore(f"Contact {token}") == f"Contact {SECRET}"


@pytest.mark.parametrize("sizes", [1, 2, 3, 5, 100])
def test_tokens_split_across_chunks_are_restored(ctx: Context, sizes: int) -> None:
    guarded = DataGuard(ctx.bus.db, default_rules())
    token = guarded.mask(SECRET)
    text = f"Please contact {token} today, {token}."
    restorer = guarded.stream_restorer()
    pieces = [text[i : i + sizes] for i in range(0, len(text), sizes)]
    out = "".join(restorer.feed(piece) for piece in pieces) + restorer.finish()
    assert out == f"Please contact {SECRET} today, {SECRET}."


def test_ordinary_angle_brackets_in_a_stream_arent_lost(ctx: Context) -> None:
    restorer = DataGuard(ctx.bus.db, default_rules()).stream_restorer()
    text = "if a <b and c > d then <html> ok <"
    out = "".join(restorer.feed(c) for c in text) + restorer.finish()
    assert out == text


def test_damaged_tokens_stop_actions_and_arent_guessed(ctx: Context) -> None:
    guarded = DataGuard(ctx.bus.db, default_rules())
    token = guarded.mask(SECRET)
    assert guarded.restore_arguments({"to": [token]}) == {"to": [SECRET]}
    with pytest.raises(DamagedToken):
        guarded.restore_arguments({"to": "<EMAIL_999>"})
    assert guarded.restore("see <EMAIL_999>") == "see <EMAIL_999>"
    assert guarded.restore_arguments({"note": "<NOTATOKEN_1> stays"}) == {
        "note": "<NOTATOKEN_1> stays"
    }


def test_block_rules_refuse_to_send(ctx: Context) -> None:
    rules = default_rules().model_copy(deep=True)
    rules.rules[0].action = "block"
    with pytest.raises(GuardBlocked):
        DataGuard(ctx.bus.db, rules).mask(SECRET)


def test_rules_file_survives_being_created_by_many_sessions_at_once(config: Config) -> None:
    create_home(config.home)
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(lambda _: guard.load_rules(config.home), range(32)))
    assert all(r == results[0] for r in results)


def test_rule_test_reports_without_saving_tokens(ctx: Context) -> None:
    result = guard.test_rules(default_rules(), f"Ask {SECRET} at {LINK}")
    assert SECRET not in result.masked and {f.rule for f in result.findings} >= {
        "Email addresses",
        "Samsung links and hosts",
    }
    assert ctx.bus.db.fetch_all("SELECT COUNT(*) AS n FROM guard_tokens")[0]["n"] == 0
    bad = default_rules().model_copy(deep=True)
    bad.rules[0].pattern = "("
    assert guard.test_rules(bad, "x").errors


def test_no_raw_value_reaches_a_provider_from_any_layer(
    ctx: Context, provider: FakeProvider
) -> None:
    call_model(
        ctx,
        agent="mail",
        session="s1",
        layers=[Layer("System", f"You help {SECRET}"), Layer("About me", f"My wiki is {LINK}")],
        messages=[
            Message("user", f"Mail from {SECRET}, phone {PHONE}"),
            Message(
                "assistant",
                "",
                tool_calls=[ToolCall("c1", "read", {"path": LINK, "people": [SECRET]})],
            ),
            Message("tool", f"Result mentions {SECRET}", tool_call_id="c1"),
        ],
        tools=[ToolSpec("send", f"Send like {SECRET}", {"example": SECRET})],
    )
    sent = everything_sent(provider.requests[0])
    for value in (SECRET, "samsung", "98765"):
        assert value not in sent


def test_replies_stream_restored_and_tool_arguments_come_back_real(
    ctx: Context, provider: FakeProvider
) -> None:
    token = DataGuard(ctx.bus.db, default_rules()).mask(SECRET)
    provider.script = [
        TextChunk(f"Ask {token[:4]}"),
        TextChunk(f"{token[4:]} now"),
        ToolCall("c", "send", {"to": [token]}),
        Usage(5, 1),
    ]
    seen: list[str] = []
    result = call_model(
        ctx,
        agent="a",
        session=None,
        layers=[Layer("S", "x")],
        messages=[Message("user", "hi")],
        on_text=seen.append,
    )
    assert result.text == f"Ask {SECRET} now"
    assert "".join(seen) == result.text
    assert not any("<EMAIL" in piece for piece in seen)
    assert result.tool_calls[0].arguments == {"to": [SECRET]}


@pytest.mark.parametrize("value", ["<EMAIL_999>", "<email>", "<Phone_2>", "< PHONE >"])
def test_a_damaged_tool_argument_marks_the_call_and_isnt_guessed(
    ctx: Context, provider: FakeProvider, value: str
) -> None:
    provider.script = [ToolCall("c", "send", {"to": f"Write to {value} today"})]
    result = call_model(
        ctx, agent="a", session=None, layers=[Layer("S", "x")], messages=[Message("user", "hi")]
    )
    arguments = result.tool_calls[0].arguments
    assert arguments[DAMAGED_KEY] == [value]
    assert ctx.bus.db.fetch_all("SELECT status FROM model_calls")[0]["status"] == "done"


def test_a_call_that_cant_be_read_is_marked_and_the_rest_of_the_reply_stays(
    ctx: Context, provider: FakeProvider
) -> None:
    """One broken call ended a whole run (2026-12-26)."""
    provider.script = [TextChunk("Saving."), providers._call("c", "save", '{"summary": "## Rep')]
    found = list(
        gateway.stream_model(ctx, agent="a", session=None, layers=[Layer("S", "x")], messages=[])
    )
    assert found[:2] == [TextChunk("Saving."), ToolCall("c", "save", {UNREADABLE_KEY: '{"summary": "## Rep'})]  # fmt: skip
    told = context.Placeholders().wrap_tool_call(
        SimpleNamespace(tool_call={"id": "c", "name": "save", "args": found[1].arguments}),
        lambda _: pytest.fail("it must not run"),
    )
    assert told.status == "error" and "one JSON object" in told.content
    # Work nobody watches still hears that the reply was no good, and asks again itself.
    with pytest.raises(providers.ModelResponseInvalid):
        call_model(ctx, agent="a", session=None, layers=[Layer("S", "x")], messages=[])


def test_plain_angle_brackets_are_not_placeholders(ctx: Context) -> None:
    guard = DataGuard(ctx.bus.db, default_rules())
    assert guard.damaged_tokens("Use <b>bold</b> and a <note> or <EMAIL_ADDRESS_HERE>") == []


def test_final_prompt_view_has_each_layer_masked_and_real(
    ctx: Context, provider: FakeProvider
) -> None:
    result = call_model(
        ctx,
        agent="a",
        session="s9",
        layers=[Layer("System", f"Hi {SECRET}")],
        messages=[Message("user", f"From {SECRET}")],
    )
    view = gateway.call_view(ctx.bus.db, result.call_id, None)
    assert view
    assert (
        view.layers[0].name == "System"
        and SECRET in view.layers[0].real
        and SECRET not in view.layers[0].masked
    )
    assert view.layers[-1].name == "Task content" and SECRET not in view.layers[-1].masked
    assert (view.input_tokens, view.output_tokens, view.status) == (10, 2, "done")
    assert gateway.call_view(ctx.bus.db, None, "s9").id == result.call_id  # type: ignore[union-attr]


def test_usage_adds_up_by_agent_and_the_cap_stops_calls(
    ctx: Context, provider: FakeProvider
) -> None:
    call_model(ctx, agent="mail", session=None, layers=[Layer("S", "x")], messages=[])
    call_model(ctx, agent="mail", session=None, layers=[Layer("S", "x")], messages=[])
    call_model(ctx, agent="chat", session=None, layers=[Layer("S", "x")], messages=[])
    usage = gateway.usage_view(ctx)
    assert usage.total_today == 36
    assert {r.agent: r.calls for r in usage.today} == {"mail": 2, "chat": 1}
    gateway.set_cap(ctx.bus.db, 36)
    with pytest.raises(DailyCapReached):
        call_model(ctx, agent="mail", session=None, layers=[Layer("S", "x")], messages=[])
    assert len(provider.requests) == 3


def test_usage_by_week_compares_with_the_week_before(ctx: Context, provider: FakeProvider) -> None:
    """Item 35: today or the last seven days, against the same stretch before it."""
    call_model(ctx, agent="mail", session=None, layers=[Layer("S", "x")], messages=[])
    with ctx.bus.db.transaction() as tx:
        # One call three days ago (this week), and one ten days ago (the week before).
        for days in (3, 10):
            day = (datetime.now(UTC) - timedelta(days=days)).strftime("%Y-%m-%d")
            tx.execute(
                "INSERT INTO model_calls (time, day, agent, provider, model, input_tokens,"
                " output_tokens, layers, status) VALUES (?, ?, 'chat', 'p', 'm', 50, 50, '[]', 'done')",
                (day, day),
            )
    today = gateway.usage_view(ctx)
    week = gateway.usage_view(ctx, "week")
    assert (today.total, today.calls) == (12, 1)
    assert (week.period, week.total, week.calls, week.previous) == ("week", 112, 2, 100)
    assert [row.agent for row in week.today] == ["chat", "mail"]


def test_near_the_cap_warns_once(ctx: Context, provider: FakeProvider) -> None:
    gateway.set_cap(ctx.bus.db, 13)
    call_model(ctx, agent="a", session=None, layers=[Layer("S", "x")], messages=[])
    events = [e for e in ctx.bus.events_since(0) if e.type == "notification.requested"]
    assert len(events) == 1 and events[0].payload["kind"] == "usage"


@pytest.mark.parametrize("failure", [ModelUnavailable("down"), ModelFlagged("flagged")])
def test_failures_are_recorded_and_raised(
    ctx: Context, provider: FakeProvider, failure: Exception
) -> None:
    provider.script = [failure]
    with pytest.raises(type(failure)):
        call_model(ctx, agent="a", session=None, layers=[Layer("S", "x")], messages=[])
    row = ctx.bus.db.fetch_all("SELECT status, error FROM model_calls")[0]
    assert row["status"] == ("flagged" if isinstance(failure, ModelFlagged) else "failed")


def test_responses_format_for_chatgpt() -> None:
    items = _responses_input(
        [
            Message("user", "hi"),
            Message("assistant", "ok", tool_calls=[ToolCall("c1", "read", {"p": 1})]),
            Message("tool", "done", tool_call_id="c1"),
        ]
    )
    assert items[0] == {"role": "user", "content": [{"type": "input_text", "text": "hi"}]}
    assert items[1]["content"][0]["type"] == "output_text"
    assert items[2]["type"] == "function_call" and items[2]["call_id"] == "c1"
    assert items[3] == {"type": "function_call_output", "call_id": "c1", "output": "done"}


def test_json_fallback_for_servers_without_tool_calling() -> None:
    request = ModelRequest(
        "m",
        "Be useful",
        [
            Message("assistant", "", tool_calls=[ToolCall("c", "read", {"a": 1})]),
            Message("tool", "res", tool_call_id="c"),
        ],
        [ToolSpec("read", "Reads", {})],
    )
    messages = _chat_messages(request, native_tools=False)
    assert "read" in messages[0]["content"] and "JSON" in messages[0]["content"]
    assert messages[1]["content"] == '{"tool": "read", "arguments": {"a": 1}}'
    assert messages[2] == {"role": "user", "content": "Tool result:\nres"}


READ = ToolSpec("read", "Reads", {"properties": {"a": {}, "summary": {}}})


@pytest.mark.parametrize(
    ("reply", "said", "calls"),
    [
        ('{"tool": "read", "arguments": {"a": 1}}', "", [("read", {"a": 1})]),
        ('```json\n{"tool": "read", "arguments": {"a": 1}}\n```', "", [("read", {"a": 1})]),
        # Fields of the tool beside arguments are kept, and anything else is left out.
        (
            '{"tool": "read", "arguments": {"a": 1}, "summary": "S", "reason": "R"}',
            "",
            [("read", {"a": 1, "summary": "S"})],
        ),
        ('{"tool": "read", "a": 1}', "", [("read", {"a": 1})]),
        ('Let me look.\n{"tool": "read", "arguments": {}}', "Let me look.", [("read", {})]),
        ('Looking.\n```json\n{"tool": "read", "arguments": {}}\n```', "Looking.", [("read", {})]),
        ('{"tool": "read", "arguments": {}}\nIt says hello.', "", [("read", {})]),
        ('<think>Hm {"a"}</think>\n{"tool": "read", "arguments": {}}', "", [("read", {})]),
        ('{"tool": "read", "arguments": {"a": "one\ntwo"}}', "", [("read", {"a": "one\ntwo"})]),
        ('{"tool": "read", "arguments": "{\\"a\\": 1}"}', "", [("read", {"a": 1})]),
        ('{"name": "read", "args": {"a": 1}}', "", [("read", {"a": 1})]),
        (
            '{"tool": "read", "arguments": {"a": 1}}\n{"tool": "read", "arguments": {"a": 2}}',
            "",
            [("read", {"a": 1}), ("read", {"a": 2})],
        ),
        ('[{"tool": "read", "arguments": {}}]', "", [("read", {})]),
        # A tool we didn't offer still goes through when named plainly, so the model is told.
        ('{"tool": "other", "arguments": {}}', "", [("other", {})]),
        ("Just words", "Just words", []),
        ('{"answer": 1}', '{"answer": 1}', []),
        ('{"name": "Priya"} is who wrote', '{"name": "Priya"} is who wrote', []),
    ],
)
def test_tool_calls_written_as_text(reply: str, said: str, calls: list[Any]) -> None:
    text, found = _json_tool_calls(reply, [READ])
    assert text == said
    assert [(call.name, call.arguments) for call in found] == calls
    assert len({call.id for call in found}) == len(found)


def test_several_calls_are_all_replayed_to_a_server_without_tool_calling() -> None:
    request = ModelRequest(
        "m",
        "i",
        [
            Message(
                "assistant",
                "",
                tool_calls=[ToolCall("a", "read", {"a": 1}), ToolCall("b", "read", {"a": 2})],
            )
        ],
        [READ],
    )
    assert _chat_messages(request, native_tools=False)[1]["content"].splitlines() == [
        '{"tool": "read", "arguments": {"a": 1}}',
        '{"tool": "read", "arguments": {"a": 2}}',
    ]


def sse(*events: str) -> Any:
    import httpx

    return httpx.Response(
        200,
        content="\n\n".join(f"data: {e}" for e in events).encode(),
        headers={"content-type": "text/event-stream"},
    )


def provider_with(handler: Any, supports_tools: bool = True) -> OpenAiCompatibleProvider:
    import httpx

    made = OpenAiCompatibleProvider("https://llm.example/v1", "k", supports_tools, 5)
    made.http = httpx.Client(
        transport=httpx.MockTransport(handler), headers={"Authorization": "Bearer k"}
    )
    return made


def test_litellm_streams_text_tools_and_usage() -> None:
    def handler(request: Any) -> Any:
        assert request.headers["authorization"] == "Bearer k"
        return sse(
            '{"choices":[{"delta":{"content":"Hel"}}]}',
            '{"choices":[{"delta":{"content":"lo"}}]}',
            '{"choices":[{"delta":{"tool_calls":[{"index":0,"id":"c1","function":{"name":"read","arguments":"{\\"a\\""}}]}}]}',
            '{"choices":[{"delta":{"tool_calls":[{"index":0,"function":{"arguments":":1}"}}]}}]}',
            '{"usage":{"prompt_tokens":7,"completion_tokens":3,"prompt_tokens_details":{"cached_tokens":4}},"choices":[]}',
            "[DONE]",
        )

    chunks = list(
        provider_with(handler).stream(
            ModelRequest("m", "i", [Message("user", "hi")], [ToolSpec("read", "r", {})])
        )
    )
    assert "".join(c.text for c in chunks if isinstance(c, TextChunk)) == "Hello"
    assert [c.arguments for c in chunks if isinstance(c, ToolCall)] == [{"a": 1}]
    assert [(c.input_tokens, c.cached_tokens) for c in chunks if isinstance(c, Usage)] == [(7, 4)]


def test_litellm_json_fallback_turns_replies_into_tool_calls() -> None:
    def handler(_: Any) -> Any:
        return sse(
            '{"choices":[{"delta":{"content":"{\\"tool\\": \\"read\\","}}]}',
            '{"choices":[{"delta":{"content":" \\"arguments\\": {}}"}}]}',
            "[DONE]",
        )

    chunks = list(
        provider_with(handler, supports_tools=False).stream(
            ModelRequest("m", "i", [Message("user", "hi")], [ToolSpec("read", "r", {})])
        )
    )
    assert [c.name for c in chunks if isinstance(c, ToolCall)] == ["read"]
    # The server's own words are kept too, written call and all, for "Copy raw reply".
    assert "".join(c.text for c in chunks if isinstance(c, RawText)) == (
        '{"tool": "read", "arguments": {}}'
    )


@pytest.mark.parametrize(
    ("status", "body", "error"),
    [(400, b"Request flagged by content policy", ModelFlagged), (500, b"boom", ModelServerError)],
)
def test_litellm_classifies_errors(status: int, body: bytes, error: type[Exception]) -> None:
    import httpx

    made = provider_with(lambda _: httpx.Response(status, content=body))
    with pytest.raises(error):
        list(made.stream(ModelRequest("m", "i", [Message("user", "hi")])))


def read_stream(replies: list[str], supports_tools: bool = False, base: str = "") -> list[Any]:
    """The reply arriving piece by piece, with what came out after each piece."""
    import json

    def handler(_: Any) -> Any:
        events = [json.dumps({"choices": [{"delta": {"content": piece}}]}) for piece in replies]
        return sse(*events, "[DONE]")

    made = provider_with(handler, supports_tools)
    if base:
        made.base_url = base
    return list(
        made.stream(ModelRequest("m", "i", [Message("user", "hi")], [ToolSpec("read", "r", {})]))
    )


def thoughts(chunks: list[Any]) -> str:
    return "".join(c.text for c in chunks if isinstance(c, ReasoningChunk))


def words(chunks: list[Any]) -> str:
    return "".join(c.text for c in chunks if isinstance(c, TextChunk))


@pytest.mark.parametrize(
    ("opening", "closing"),
    [("<think>", "</think>"), ("<thinking>", "</thinking>"), ("[THINK]", "[/THINK]")],
)
@pytest.mark.parametrize("supports_tools", [False, True])
def test_thinking_has_its_own_place_however_its_marked(
    opening: str, closing: str, supports_tools: bool
) -> None:
    chunks = read_stream(
        [opening[:3], opening[3:] + "Let me ", 'see {"tool": ', closing[:2], closing[2:], "Hello"],
        supports_tools,
    )
    assert thoughts(chunks) == 'Let me see {"tool": '
    assert words(chunks) == "Hello"
    assert not [c for c in chunks if isinstance(c, ToolCall)]


def test_a_tool_call_drafted_in_thought_doesnt_run_and_the_real_one_does() -> None:
    chunks = read_stream(
        [
            '<think>maybe {"tool": "other", "arguments": {}}',
            "</think>",
            '{"tool": "read", "arguments": {"a": 1}}',
        ]
    )
    assert [(c.name, c.arguments) for c in chunks if isinstance(c, ToolCall)] == [
        ("read", {"a": 1})
    ]
    assert words(chunks) == ""


def test_thinking_the_server_opened_is_caught_from_then_on() -> None:
    base = f"https://llm-{uuid.uuid4().hex}.example/v1"
    first = read_stream(["pondering</think>", '{"tool": "read", "arguments": {}}'], base=base)
    assert [c.name for c in first if isinstance(c, ToolCall)] == ["read"]
    # It can't be known until the closing tag, but it's never mistaken for an answer again.
    second = read_stream(["pondering", "</think>", "Hello"], base=base)
    assert thoughts(second) == "pondering"
    assert words(second) == "Hello"


def test_thinking_sent_in_its_own_field_is_kept_apart_and_never_replayed() -> None:
    sent: list[Any] = []

    def handler(request: Any) -> Any:
        sent.append(request.content)
        return sse(
            '{"choices":[{"delta":{"reasoning_content":"Hmm"}}]}',
            '{"choices":[{"delta":{"reasoning":" more"}}]}',
            '{"choices":[{"delta":{"content":"Hello"}}]}',
            "[DONE]",
        )

    chunks = list(provider_with(handler).stream(ModelRequest("m", "i", [Message("user", "hi")])))
    assert thoughts(chunks) == "Hmm more"
    assert words(chunks) == "Hello"


def test_words_stream_on_a_server_without_tool_calling() -> None:
    reader = ReplyReader([ToolSpec("read", "r", {})], True, False)
    assert [c.text for c in reader.feed("Hello ")] == ["Hello "]
    assert [c.text for c in reader.feed("there")] == ["there"]
    # Only what could be a tool call waits.
    assert reader.feed('{"tool": "read",') == []
    assert reader.feed(' "arguments": {}}') == []
    assert [c.name for c in reader.finish() if isinstance(c, ToolCall)] == ["read"]


def test_braces_that_arent_a_call_still_show() -> None:
    reader = ReplyReader([ToolSpec("read", "r", {})], True, False)
    shown = [*reader.feed("Use {"), *reader.feed("x} and [a"), *reader.finish()]
    assert words(shown) == "Use {x} and [a"


def test_thinking_reaches_the_caller_with_real_values_restored(
    ctx: Context, provider: FakeProvider
) -> None:
    masked = DataGuard(ctx.bus.db, default_rules()).mask("Mail me at a@b.example")
    provider.script = [ReasoningChunk(masked), TextChunk("ok"), Usage(1, 1)]
    chunks = list(gateway.stream_model(ctx, agent="a", session=None, layers=[], messages=[]))
    assert thoughts(chunks) == "Mail me at a@b.example"


def test_a_429_is_told_apart_and_carries_the_wait() -> None:
    import httpx

    made = provider_with(lambda _: httpx.Response(429, headers={"retry-after": "7"}))
    with pytest.raises(ModelRateLimited) as caught:
        list(made.stream(ModelRequest("m", "i", [Message("user", "hi")])))
    assert caught.value.retry_after == 7


def test_told_to_slow_down_it_waits_and_tries_again(
    ctx: Context, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(gateway, "pacer", gateway.CallPacer())
    waits: list[float] = []
    monkeypatch.setattr(gateway.time, "sleep", waits.append)
    clock = [1000.0]
    monkeypatch.setattr(gateway.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(
        gateway.time, "sleep", lambda s: (waits.append(s), clock.__setitem__(0, clock[0] + s))
    )

    class Busy(FakeProvider):
        def stream(self, request: ModelRequest) -> Iterator[Any]:
            self.requests.append(request)
            if len(self.requests) == 1:
                raise ModelRateLimited("slow down", 2)
            yield TextChunk("ok")

    fake = Busy()
    monkeypatch.setattr(gateway, "resolve_provider", lambda _: (fake, "m"))
    chunks = list(gateway.stream_model(ctx, agent="a", session=None, layers=[], messages=[]))
    assert words(chunks) == "ok"
    assert len(fake.requests) == 2
    assert sum(waits) >= 2


@pytest.mark.parametrize(("failures", "calls"), [(2, 3), (9, 4)])
def test_a_server_that_fails_is_tried_again_a_few_times(
    ctx: Context, monkeypatch: pytest.MonkeyPatch, failures: int, calls: int
) -> None:
    waits: list[float] = []
    monkeypatch.setattr(gateway.time, "sleep", waits.append)

    class Failing(FakeProvider):
        def stream(self, request: ModelRequest) -> Iterator[Any]:
            self.requests.append(request)
            if len(self.requests) <= failures:
                raise ModelServerError("HTTP 502")
            yield TextChunk("ok")

    fake = Failing()
    monkeypatch.setattr(gateway, "resolve_provider", lambda _: (fake, "m"))
    said = gateway.stream_model(ctx, agent="a", session=None, layers=[], messages=[])
    if failures < calls:
        assert words(list(said)) == "ok"
    else:
        with pytest.raises(ModelServerError):
            list(said)
    assert len(fake.requests) == calls
    assert waits == [5, 15, 45][: calls - 1]


@pytest.mark.parametrize(("status", "again"), [(500, True), (502, True), (400, False)])
def test_only_chatgpts_own_failures_count_as_the_servers(status: int, again: bool) -> None:
    import httpx

    from nexusai.modules.models import chatgpt

    with pytest.raises(chatgpt.ChatGptError) as caught:
        chatgpt._raise_for_status(httpx.Response(status))
    assert isinstance(caught.value, chatgpt.ChatGptServerError) is again


SAYS_HI = {
    "chatgpt": {"type": "response.output_text.delta", "delta": "Hi"},
    "litellm": {"choices": [{"delta": {"content": "Hi"}}]},
    "gemini": {"response": {"candidates": [{"content": {"parts": [{"text": "Hi"}]}}]}},
}


@pytest.mark.parametrize("server", list(SAYS_HI))
@pytest.mark.parametrize(
    ("begun", "error", "again"),
    [
        (False, "RemoteProtocolError", True),
        (True, "RemoteProtocolError", False),
        (False, "ConnectError", False),
        (False, "ReadTimeout", False),
    ],
)
def test_a_dropped_call_is_made_again_until_the_reply_began(
    ctx: Context, monkeypatch: pytest.MonkeyPatch, server: str, begun: bool, error: str, again: bool
) -> None:
    """Dropped after a minute with nothing said, it wasn't tried again (6 Luna, 2026-12-27)."""
    import httpx

    from nexusai.modules.agent import gemini_api, providers
    from nexusai.modules.models import chatgpt

    line = f"data: {json.dumps(SAYS_HI[server])}\n\n".encode()
    calls: list[int] = []

    class Drops(httpx.SyncByteStream):
        def __iter__(self) -> Iterator[bytes]:
            if begun or len(calls) > 1:
                yield line
            if len(calls) == 1:
                raise getattr(httpx, error)("gone")

    def answer(_: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(200, stream=Drops())

    http = httpx.Client(transport=httpx.MockTransport(answer))
    provider: Any
    if server == "chatgpt":
        client = chatgpt.ChatGptClient(ctx.config.chatgpt)
        client.http = http
        monkeypatch.setattr(
            providers.models, "chatgpt_events", lambda _, body: client.stream_events("t", body)
        )
        provider = providers.ChatGptProvider(ctx)
    elif server == "gemini":
        monkeypatch.setattr(gemini_api, "transport", httpx.MockTransport(answer))
        monkeypatch.setattr(gemini_api, "setup", lambda _: gemini_api.Setup("p", "t", "T"))
        monkeypatch.setattr(gemini_api, "_token", lambda *_, **__: "t")
        provider = gemini_api.GeminiApiProvider(ctx)
    else:
        provider = providers.OpenAiCompatibleProvider("http://x", "", True, 5)
        provider.http = http
    check_drop(ctx, monkeypatch, provider, again, lambda: len(calls))


def check_drop(
    ctx: Context, monkeypatch: pytest.MonkeyPatch, provider: Any, again: bool, calls: Any
) -> None:
    monkeypatch.setattr(gateway.time, "sleep", lambda _: None)
    monkeypatch.setattr(gateway, "resolve_provider", lambda _: (provider, "m"))
    said = gateway.stream_model(ctx, agent="a", session=None, layers=[], messages=[])
    if again:
        assert words(list(said)).startswith("H")
    else:
        with pytest.raises(ModelUnavailable):
            list(said)
    assert calls() == (2 if again else 1)


@pytest.mark.parametrize(
    ("mode", "again"), [("drops", True), ("drops-midway", False), ("refused", False)]
)
def test_claude_code_that_lost_its_connection_is_asked_again(
    ctx: Context, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, mode: str, again: bool
) -> None:
    from nexusai.modules.agent import claude_cli

    fake = Path(__file__).with_name("fake_claude.py")
    monkeypatch.setenv("NEXUSAI_CLAUDE_CLI", f"{sys.executable} {fake}")
    monkeypatch.setenv("FAKE_CLAUDE_MODE", mode)
    monkeypatch.setenv("FAKE_CLAUDE_WENT", str(tmp_path / "went"))
    provider = claude_cli.ClaudeCliProvider(ctx)
    ran: list[int] = []

    class Counted:
        name, sees = "claude-cli", False

        def stream(self, request: ModelRequest) -> Iterator[Any]:
            ran.append(1)
            yield from provider.stream(request)

    check_drop(ctx, monkeypatch, Counted(), again, lambda: len(ran))


def test_a_long_wait_goes_back_in_line_instead_of_holding_the_call(
    ctx: Context, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(gateway, "pacer", gateway.CallPacer())
    fake = FakeProvider([ModelRateLimited("slow down", 3600)])
    monkeypatch.setattr(gateway, "resolve_provider", lambda _: (fake, "m"))
    with pytest.raises(ModelRateLimited):
        list(gateway.stream_model(ctx, agent="a", session=None, layers=[], messages=[]))
    assert len(fake.requests) == 1
    assert gateway.pacer.seconds_to_wait() > 3000


def test_calls_a_minute_are_kept_to_the_limit() -> None:
    clock = [1000.0]
    pacer = gateway.CallPacer()
    original = gateway.time
    try:

        class Clock:
            monotonic = staticmethod(lambda: clock[0])
            sleep = staticmethod(lambda s: clock.__setitem__(0, clock[0] + s))

        gateway.time = Clock  # type: ignore[assignment]
        for _ in range(3):
            pacer.take_turn(3, 60)
        assert clock[0] == 1000.0
        pacer.take_turn(3, 60)
        assert clock[0] >= 1060.0
    finally:
        gateway.time = original


def test_generation_lifecycle_is_scoped_and_contains_no_prompt(
    ctx: Context, provider: FakeProvider
) -> None:
    from nexusai.contracts.agent import GetGeneration

    provider.script = [TextChunk("Private reply"), Usage(1, 2)]
    call_model(ctx, agent="summary", session="chat-one", layers=[Layer("S", SECRET)], messages=[])
    events = [e for e in ctx.bus.events_since(0) if e.type == "generation.changed"]
    assert [e.payload["phase"] for e in events] == ["queued", "generating", "done"]
    assert SECRET not in str([e.payload for e in events])
    assert "Private reply" not in str([e.payload for e in events])
    assert gateway.generation_state(ctx, GetGeneration(session="chat-one")).phase == "done"
    assert gateway.generation_state(ctx, GetGeneration(trace_id=ctx.trace_id)).phase == "done"
    assert gateway.generation_state(ctx, GetGeneration(session="other")).phase == "idle"


def test_generation_stops_on_unexpected_provider_failure(
    ctx: Context, provider: FakeProvider
) -> None:
    from nexusai.contracts.agent import GetGeneration

    provider.script = [RuntimeError("connection lost")]
    with pytest.raises(RuntimeError, match="connection lost"):
        call_model(ctx, agent="a", session=None, layers=[], messages=[])
    assert gateway.generation_state(ctx, GetGeneration(trace_id=ctx.trace_id)).phase == "failed"
    assert ctx.bus.db.fetch_all("SELECT status FROM model_calls")[0]["status"] == "failed"


def test_closing_a_stream_ends_the_generation_glow(ctx: Context, provider: FakeProvider) -> None:
    from nexusai.contracts.agent import GetGeneration

    provider.script = [TextChunk("first"), TextChunk("second")]
    stream = gateway.stream_model(ctx, agent="a", session="chat", layers=[], messages=[])
    next(stream)
    assert gateway.generation_state(ctx, GetGeneration(session="chat")).phase == "generating"
    stream.close()
    assert gateway.generation_state(ctx, GetGeneration(session="chat")).phase == "stopped"


def test_a_server_that_refuses_reasoning_effort_gets_the_request_again_without_it() -> None:
    """An installed agent's file can set effort; a company server that doesn't know the field
    answers 400. The call goes again without it, and later calls leave it out (TODO 49 audit)."""
    import json as json_lib

    sent: list[dict[str, Any]] = []

    def handler(request: Any) -> Any:
        import httpx

        body = json_lib.loads(request.content)
        sent.append(body)
        if "reasoning_effort" in body:
            return httpx.Response(
                400, json={"error": "Unrecognized request argument: reasoning_effort"}
            )
        return sse('{"choices":[{"delta":{"content":"ok"}}]}', "[DONE]")

    made = provider_with(handler)
    ask = ModelRequest("m-effort", "i", [Message("user", "hi")], [], effort="high")
    chunks = list(made.stream(ask))
    assert "".join(c.text for c in chunks if isinstance(c, TextChunk)) == "ok"
    list(made.stream(ask))
    assert ["reasoning_effort" in body for body in sent] == [True, False, False]


def test_what_the_server_had_cached_is_kept(ctx: Context, monkeypatch: pytest.MonkeyPatch) -> None:
    """Of ChatGPT's own count, and nothing rather than 0 when it doesn't say."""
    usage: dict[str, Any] = {"input_tokens": 900, "output_tokens": 5}
    monkeypatch.setattr(
        models,
        "chatgpt_events",
        lambda ctx, body: iter([{"type": "response.completed", "response": {"usage": usage}}]),
    )
    monkeypatch.setattr(gateway, "resolve_provider", lambda ctx: (ChatGptProvider(ctx), "m"))

    def cached() -> tuple[int | None, int | None]:
        done = call_model(
            ctx, agent="a", session=None, layers=[Layer("S", "x")], messages=[Message("user", "y")]
        )
        view = gateway.call_view(ctx.bus.db, done.call_id, None)
        assert view
        return view.cached_tokens, gateway.usage_view(ctx).today[0].cached_tokens

    assert cached() == (None, None)
    usage["input_tokens_details"] = {"cached_tokens": 700}
    assert cached() == (700, 700)


def test_chatgpt_gets_what_is_new_beside_the_question(
    ctx: Context, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The instructions stay the same from run to run, so ChatGPT needn't read them again."""
    sent: list[dict[str, Any]] = []

    def events(ctx: Context, body: dict[str, Any]) -> Iterator[dict[str, Any]]:
        sent.append(body)
        return iter([])

    monkeypatch.setattr(models, "chatgpt_events", events)
    monkeypatch.setattr(gateway, "resolve_provider", lambda ctx: (ChatGptProvider(ctx), "m"))
    talk = [Message("user", "Hi"), Message("assistant", "Hello."), Message("user", "And now?")]
    for time in ("10:42", f"10:43, {SECRET}"):
        layers = [Layer("S", "Rules."), Layer("This run", f"Now: {time}", fresh=True)]
        call_model(ctx, agent="a", session=None, layers=layers, messages=talk)
    assert [body["instructions"] for body in sent] == ["Rules.", "Rules."]
    # Not part of a chat, so there's nothing to keep together.
    assert not any("prompt_cache_key" in body for body in sent)
    said = [(item["role"], item["content"][0]["text"]) for item in sent[0]["input"]]
    assert said == [
        ("user", "Hi"),
        ("assistant", "Hello."),
        ("developer", "# This run\nNow: 10:42"),
        ("user", "And now?"),
    ]
    # It's masked like the rest.
    assert "10:43" in str(sent[1]) and SECRET not in str(sent[1])


def test_chatgpt_calls_of_one_chat_share_a_cache_key(
    ctx: Context, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without it, ChatGPT may read the same start again on each call of a run."""
    keys: list[str] = []

    def events(ctx: Context, body: dict[str, Any]) -> Iterator[dict[str, Any]]:
        keys.append(body["prompt_cache_key"])
        return iter([])

    monkeypatch.setattr(models, "chatgpt_events", events)
    monkeypatch.setattr(gateway, "resolve_provider", lambda ctx: (ChatGptProvider(ctx), "m"))
    for session, agent in (("one", "a"), ("one", "a"), ("two", "a"), ("one", "b" * 80)):
        layers = [Layer("S", "Rules.")]
        call_model(
            ctx, agent=agent, session=session, layers=layers, messages=[Message("user", "Hi")]
        )
    assert keys[0] == keys[1] and len(set(keys)) == 3
    assert all(len(key) <= 64 for key in keys)


def test_every_server_gets_the_same_start_call_after_call(monkeypatch: pytest.MonkeyPatch) -> None:
    """A server charges less for a start it has read: the instructions that stay and the whole tool
    list come first, byte for byte, whatever changes at the end (the time, a tool it has to call)."""
    tools = [ToolSpec(name, "Does it.", {"type": "object"}) for name in ("a", "b", "c")]

    def request(now: str, said: str, must: str | None = None) -> ModelRequest:
        messages = [Message("user", said)]
        return ModelRequest(
            "claude-x", f"Rules\n\n# Now\n{now}", messages, tools, thread="s/posty", must=must,
            lasting="Rules", fresh=f"# Now\n{now}",
        )  # fmt: skip

    first, second = request("09:00", "hi"), request("09:05", "and then?")
    forced = request("09:06", "do it", must="a,b")

    def written(call: ModelRequest) -> str:
        return str(providers._chat_messages(call, native_tools=False)[0]["content"])

    stable = written(first).split("\n\n# Now")[0]
    assert "Rules" in stable and written(second).startswith(stable + "\n\n# Now\n09:05")

    one, two, three = (gemini_api._body(call, "p")["request"] for call in (first, second, forced))
    assert one["tools"] == two["tools"] and one["session_id"] == two["session_id"]
    assert one["systemInstruction"]["parts"][0]["text"].startswith("Rules\n\n")
    assert three["toolConfig"]["functionCallingConfig"] == {"mode": "ANY"}
    assert [tool["name"] for tool in three["tools"][0]["functionDeclarations"]] == ["a", "b"]

    sent: list[dict[str, Any]] = []

    def events(_: Any, body: dict[str, Any]) -> Any:
        sent.append(body)
        yield {"type": "response.output_text.delta", "delta": "Hi"}

    monkeypatch.setattr(providers.models, "chatgpt_events", events)
    for call in (first, forced):
        list(providers.ChatGptProvider(None).stream(call))  # type: ignore[arg-type]
    for key in ("instructions", "tools", "prompt_cache_key"):
        assert sent[0][key] == sent[1][key]
    assert sent[1]["tool_choice"]["type"] == "allowed_tools"

    posted: list[dict[str, Any]] = []

    def answer(incoming: httpx.Request) -> httpx.Response:
        posted.append(json.loads(incoming.content))
        return httpx.Response(200, text="data: [DONE]\n")

    server = providers.OpenAiCompatibleProvider("http://server/v1", "k", True, 5)
    server.http = httpx.Client(transport=httpx.MockTransport(answer))
    for call in (first, second, forced):
        list(server.stream(call))
    system = [body["messages"][0]["content"] for body in posted]
    assert system[0][0] == system[1][0] and system[0][0]["cache_control"] == {"type": "ephemeral"}
    assert system[1][1] == {"type": "text", "text": "# Now\n09:05"}
    assert posted[0]["tools"] == posted[1]["tools"]
    # A server that may ignore a named tool is only given what it has to pick from.
    assert [tool["function"]["name"] for tool in posted[2]["tools"]] == ["a", "b"]
