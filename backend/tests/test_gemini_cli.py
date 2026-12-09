# ruff: noqa: F811
"""Gemini through the installed Gemini CLI in its ACP mode, NexusAI's tools over MCP (2026-12-08),
with the CLI faked."""

import json
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from nexusai.modules.agent import gateway, gemini_cli
from nexusai.modules.agent.module import current
from nexusai.modules.agent.providers import (
    Message,
    ModelNotConfigured,
    ModelRateLimited,
    ModelRequest,
    ModelUnavailable,
    ReasoningChunk,
    TextChunk,
    ToolCall,
    ToolSpec,
    Usage,
)
from test_agent_work import (
    app_config,  # noqa: F401
    client,  # noqa: F401
    fake,  # noqa: F401
    script,  # noqa: F401
)

FAKE = Path(__file__).with_name("fake_gemini.py")
TASKS = ToolSpec("list_tasks", "See the person's tasks.", {"type": "object", "properties": {}})


@pytest.fixture
def recorded(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[Path]:
    monkeypatch.setenv("NEXUSAI_GEMINI_CLI", f"{sys.executable} {FAKE}")
    monkeypatch.setenv("NEXUSAI_GEMINI_PROJECT", "company-project")
    record = tmp_path / "call.json"
    monkeypatch.setenv("FAKE_GEMINI_RECORD", str(record))
    gemini_cli.reset()
    yield record
    gemini_cli.reset()


def ask(
    model: str = "gemini-cli/gemini-2.5-pro",
    tools: list[ToolSpec] | None = None,
    messages: list[Message] | None = None,
    effort: str | None = None,
) -> list[Any]:
    request = ModelRequest(
        model, "Be brief.", messages or [Message("user", "Hi")], tools or [], effort, "t/1"
    )
    return list(gemini_cli.GeminiCliProvider(current().ctx).stream(request))


def text(chunks: list[Any]) -> str:
    return "".join(c.text for c in chunks if isinstance(c, TextChunk))


def test_it_answers_with_thinking_and_usage(client: TestClient, recorded: Path) -> None:
    chunks = ask()
    assert text(chunks) == "Hello from Gemini."
    # The CLI's notes on retrying aren't the model's thinking.
    assert [c.text for c in chunks if isinstance(c, ReasoningChunk)] == ["Thinking it over."]
    assert Usage(120, 38) in chunks  # thinking counts as output
    call = json.loads(recorded.read_text())
    assert call["args"] == ["--acp", "-e", "none"]
    assert call["model"] == "gemini-2.5-pro" and call["project"] == "company-project"
    assert call["system"] == "Be brief." and call["prompt"] == "Hi"
    assert call["trust"] == "true"
    # Only NexusAI's tools are declared, never the CLI's own.
    assert call["settings"]["tools"]["core"] == ["mcp_nexusai_*"]


def test_a_tool_call_runs_through_nexusai_and_the_same_prompt_goes_on(
    client: TestClient, recorded: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_GEMINI_MODE", "tool")
    first = ask(tools=[TASKS])
    calls = [c for c in first if isinstance(c, ToolCall)]
    assert [(c.name, c.arguments) for c in calls] == [("list_tasks", {})]
    seen = json.loads(recorded.read_text())
    assert seen["tools"] == ["list_tasks"]
    assert seen["settings"]["tools"]["allowed"] == ["mcp_nexusai_list_tasks"]
    messages = [
        Message("user", "Hi"),
        Message("assistant", "", tool_calls=calls),
        Message("tool", "pay rent", tool_call_id=calls[0].id),
    ]
    started = time.monotonic()
    second = ask(tools=[TASKS], messages=messages)
    assert text(second) == "You have: pay rent"
    assert time.monotonic() - started < 5  # the same CLI prompt, no new process


def test_new_tools_mid_turn_start_a_new_prompt_with_the_conversation(
    client: TestClient, recorded: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_GEMINI_MODE", "tool")
    calls = [c for c in ask(tools=[TASKS]) if isinstance(c, ToolCall)]
    found = ToolSpec("find_tools", "Find more tools.", {"type": "object", "properties": {}})
    messages = [
        Message("user", "Hi"),
        Message("assistant", "", tool_calls=calls),
        Message("tool", "pay rent", tool_call_id=calls[0].id),
    ]
    again = [c for c in ask(tools=[TASKS, found], messages=messages) if isinstance(c, ToolCall)]
    assert again and again[0].id != calls[0].id
    seen = json.loads(recorded.read_text())
    assert seen["tools"] == ["list_tasks", "find_tools"]
    assert "(used list_tasks with {})" in seen["prompt"] and "pay rent" in seen["prompt"]


def test_effort_is_set_for_each_model_the_cli_offers(client: TestClient, recorded: Path) -> None:
    ask(effort="low")
    overrides = json.loads(recorded.read_text())["settings"]["modelConfigs"]["customOverrides"]
    thinking = {
        o["match"]["model"]: o["modelConfig"]["generateContentConfig"]["thinkingConfig"]
        for o in overrides
    }
    # Set on the bases every chat model inherits, so it holds for whatever `auto` picks.
    assert thinking["chat-base-3"] == {"thinkingLevel": "LOW"}
    assert thinking["chat-base-2.5"] == {"thinkingBudget": 1024}
    assert thinking["gemini-3-flash-preview"] == {"thinkingLevel": "LOW"}
    assert thinking["gemini-2.5-pro"] == {"thinkingBudget": 1024}


def test_the_models_are_the_clis_own(client: TestClient, recorded: Path) -> None:
    assert gemini_cli.models(current().ctx) == [
        ("", "Gemini CLI's default"),
        ("gemini-3-flash-preview", "gemini-3-flash-preview"),
        ("gemini-2.5-pro", "gemini-2.5-pro"),
    ]


def test_warm_processes_are_reused(client: TestClient, recorded: Path) -> None:
    ask()
    started = time.monotonic()
    for _ in range(3):
        ask(messages=[Message("user", "Again")])
    assert time.monotonic() - started < 2


@pytest.mark.parametrize(
    ("mode", "error", "words"),
    [
        ("signed-out", ModelNotConfigured, "isn't signed in"),
        ("quota", ModelRateLimited, "quota"),
        ("crash", ModelUnavailable, "the CLI fell over"),
    ],
)
def test_each_failure_says_what_happened(
    client: TestClient,
    recorded: Path,
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
    error: type,
    words: str,
) -> None:
    monkeypatch.setenv("FAKE_GEMINI_MODE", mode)
    with pytest.raises(error, match=words):
        ask()


def test_no_cli_installed_says_so(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NEXUSAI_GEMINI_CLI", "/no/such/gemini")
    gemini_cli.reset()
    with pytest.raises(ModelNotConfigured, match="isn't installed"):
        ask()


def test_a_gemini_model_goes_to_the_cli_whatever_settings_chose(
    client: TestClient, recorded: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def settings_provider(_: Any) -> Any:
        raise AssertionError("the provider in Settings must not be asked")

    monkeypatch.setattr(gateway, "resolve_provider", settings_provider)
    done = gateway.call_model(
        current().ctx, agent="eval", session=None, layers=[], messages=[Message("user", "Hi")],
        model_override="gemini-cli",
    )  # fmt: skip
    assert done.text == "Hello from Gemini."
    assert json.loads(recorded.read_text())["model"] is None


def test_a_result_after_the_cli_gave_up_goes_to_a_new_prompt(
    client: TestClient, recorded: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An approval that waited longer than the CLI waits on a tool call."""
    monkeypatch.setenv("FAKE_GEMINI_MODE", "tool")
    calls = [c for c in ask(tools=[TASKS]) if isinstance(c, ToolCall)]
    monkeypatch.setattr(gemini_cli, "HOLD_SECONDS", 0)
    messages = [
        Message("user", "Hi"),
        Message("assistant", "", tool_calls=calls),
        Message("tool", "pay rent", tool_call_id=calls[0].id),
    ]
    again = [c for c in ask(tools=[TASKS], messages=messages) if isinstance(c, ToolCall)]
    assert again and again[0].id != calls[0].id
    assert "pay rent" in json.loads(recorded.read_text())["prompt"]


def test_a_new_message_while_a_tool_waits_stops_that_prompt(
    client: TestClient, recorded: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The person stopped the run, or wrote again, before the tool's result came back."""
    monkeypatch.setenv("FAKE_GEMINI_MODE", "tool")
    calls = [c for c in ask(tools=[TASKS]) if isinstance(c, ToolCall)]
    messages = [
        Message("user", "Hi"),
        Message("assistant", "", tool_calls=calls),
        Message("user", "Never mind, just say hello"),
    ]
    again = [c for c in ask(tools=[TASKS], messages=messages) if isinstance(c, ToolCall)]
    assert again and again[0].id != calls[0].id
    assert "Never mind" in json.loads(recorded.read_text())["prompt"]
    assert not gemini_cli._turns or all(t.pending for t in gemini_cli._turns.values())


def test_a_denied_tool_result_goes_back_as_the_result(
    client: TestClient, recorded: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_GEMINI_MODE", "tool")
    calls = [c for c in ask(tools=[TASKS]) if isinstance(c, ToolCall)]
    messages = [
        Message("user", "Hi"),
        Message("assistant", "", tool_calls=calls),
        Message("tool", "The person said no.", tool_call_id=calls[0].id),
    ]
    assert text(ask(tools=[TASKS], messages=messages)) == "You have: The person said no."


def test_stopping_part_way_frees_the_process(client: TestClient, recorded: Path) -> None:
    """Pressing Stop while the answer streams must not leave the CLI process busy for good."""
    request = ModelRequest("gemini-cli", "Be brief.", [Message("user", "Hi")], [], None, "t/2")
    for _ in range(5):
        chunks = gemini_cli.GeminiCliProvider(current().ctx).stream(request)
        next(chunks)  # the first piece, then the reader stops
        chunks.close()
    assert len(gemini_cli._idle) == 1 and not gemini_cli._turns


@pytest.mark.parametrize(
    ("model", "effort", "sent"),
    [
        ("gemini-3.8-flash", "minimal", "minimal"),
        ("gemini-3.1-pro-preview", "minimal", "low"),
        ("gemini-3-pro-preview", "medium", "low"),
        ("gemini-3.1-pro-preview", "medium", "medium"),
    ],
)
def test_a_level_a_model_doesnt_take_becomes_the_nearest_it_does(
    model: str, effort: str, sent: str
) -> None:
    assert gemini_cli.fit(model, effort) == sent
