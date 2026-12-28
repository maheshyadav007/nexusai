# ruff: noqa: F811
"""Gemini straight from Google's Code Assist service, without the CLI (NEXUSAI_GEMINI_MODE=api,
2026-12-09), with Google faked."""

import json
from collections.abc import Iterator
from dataclasses import replace
from itertools import pairwise
from typing import Any
from urllib.parse import parse_qs

import httpx
import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, HumanMessage

from nexusai import __version__
from nexusai.kernel.config import GEMINI_MODELS, Config
from nexusai.modules.agent import cli_sign_in, context, gateway, gemini_api
from nexusai.modules.agent.model import to_messages
from nexusai.modules.agent.module import current
from nexusai.modules.agent.providers import (
    Message,
    ModelContextExceeded,
    ModelNotConfigured,
    ModelRateLimited,
    ModelRequest,
    Picture,
    ReasoningChunk,
    TextChunk,
    ToolCall,
    ToolSpec,
    Usage,
)
from test_agent_work import (
    app_config as work_config,  # noqa: F401
)
from test_agent_work import (
    client,  # noqa: F401
    fake,  # noqa: F401
    script,  # noqa: F401
)
from test_chat_engine import chat, new_session, status

TASKS = ToolSpec(
    "list_tasks",
    "See the person's tasks.",
    {"type": "object", "properties": {"due": {"type": "string"}}},
)
ANSWER = [
    {
        "candidates": [
            {"content": {"role": "model", "parts": [{"text": "Weighing it.", "thought": True}]}}
        ]
    },
    {"candidates": [{"content": {"role": "model", "parts": [{"text": "Hello from "}]}}]},
    {
        "candidates": [
            {"content": {"role": "model", "parts": [{"text": "Gemini."}]}, "finishReason": "STOP"}
        ],
        "usageMetadata": {
            "promptTokenCount": 120,
            "candidatesTokenCount": 30,
            "thoughtsTokenCount": 8,
            "cachedContentTokenCount": 100,
        },
    },
]
ENDS_WITH_MODEL = "Requests ending with a model turn are not supported."
CALL = [
    {
        "candidates": [
            {
                "content": {
                    "role": "model",
                    "parts": [
                        {
                            "functionCall": {"name": "list_tasks", "args": {"due": "today"}},
                            "thoughtSignature": "sig-1",
                        }
                    ],
                },
                "finishReason": "STOP",
            }
        ],
        "usageMetadata": {"promptTokenCount": 50, "candidatesTokenCount": 5},
    }
]


def sse(replies: list[dict[str, Any]]) -> bytes:
    return "".join(f"data: {json.dumps({'response': r})}\n\n" for r in replies).encode()


def refused(body: dict[str, Any]) -> str | None:
    """What Google's guide says it answers with a 400, from Gemini 3 on."""
    contents = body["request"]["contents"]
    if contents[-1]["role"] == "model":
        return ENDS_WITH_MODEL
    for asked, turn in pairwise(contents):
        calls = sum("functionCall" in part for part in asked["parts"])
        results = ["functionResponse" in part for part in turn["parts"]]
        if sum(results) != calls:
            return "The number of function response parts must match the function call parts."
        if calls and not all(results):
            return ENDS_WITH_MODEL
    return None


def said(*parts: dict[str, Any]) -> list[dict[str, Any]]:
    content = {"role": "model", "parts": list(parts)}
    return [{"candidates": [{"content": content, "finishReason": "STOP"}]}]


def use(name: str, **args: Any) -> dict[str, Any]:
    return {"functionCall": {"name": name, "args": args}, "thoughtSignature": f"sig-{name}"}


class FakeGoogle:
    def __init__(self) -> None:
        # Replies in order, before the usual one.
        self.next: list[list[dict[str, Any]]] = []
        self.replies: list[dict[str, Any]] = ANSWER
        self.error: tuple[int, dict[str, Any]] | None = None
        self.requests: list[tuple[str, Any]] = []
        self.access = "access-1"
        self.reject_token_once = False
        self.load: dict[str, Any] = {
            "currentTier": {"id": "standard-tier", "name": "Gemini Code Assist Standard"},
            "cloudaicompanionProject": "company-project",
        }

    def __call__(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url == gemini_api.TOKEN_URL:
            form = {k: v[0] for k, v in parse_qs(request.content.decode()).items()}
            self.requests.append(("token", form))
            if form.get("code") == "WRONG":
                return httpx.Response(
                    400, json={"error": "invalid_grant", "error_description": "Bad Request"}
                )
            return httpx.Response(
                200,
                json={
                    "access_token": self.access,
                    "refresh_token": "refresh-1",
                    "expires_in": 3600,
                },
            )
        method = url.split(":")[-1].split("?")[0]
        body = json.loads(request.content)
        self.requests.append((method, body))
        if request.headers["Authorization"] != f"Bearer {self.access}" or self.reject_token_once:
            self.reject_token_once = False
            self.access = "access-2"
            return httpx.Response(401, json={"error": {"code": 401, "message": "expired"}})
        if method == "loadCodeAssist":
            return httpx.Response(200, json=self.load)
        if method == "retrieveUserQuota":
            return httpx.Response(
                200,
                json={
                    "buckets": [
                        {
                            "modelId": "gemini-2.5-pro",
                            "remainingFraction": 0.82,
                            "resetTime": "2026-12-10T00:00:00Z",
                        },
                        {"modelId": "gemini-2.5-flash", "remainingFraction": 1},
                    ]
                },
            )
        if method == "streamGenerateContent":
            if self.error:
                return httpx.Response(self.error[0], json=self.error[1])
            why = None if body["model"].startswith("gemini-2") else refused(body)
            if why:
                return httpx.Response(400, json={"error": {"code": 400, "message": why}})
            replies = self.next.pop(0) if self.next else self.replies
            return httpx.Response(
                200, content=sse(replies), headers={"content-type": "text/event-stream"}
            )
        return httpx.Response(404)

    def calls(self, method: str) -> list[Any]:
        return [body for name, body in self.requests if name == method]


@pytest.fixture
def project() -> str | None:
    return "company-project"


@pytest.fixture
def user_agent() -> str | None:
    return None


@pytest.fixture
def effort() -> str | None:
    return None


@pytest.fixture
def models() -> tuple[str, ...]:
    return GEMINI_MODELS


@pytest.fixture
def app_config(
    work_config: Config,
    project: str | None,
    user_agent: str | None,
    effort: str | None,
    models: tuple[str, ...],
) -> Config:
    """As if .env said NEXUSAI_GEMINI_MODE=api and named the company's project."""
    return replace(
        work_config,
        gemini_project=project,
        gemini_user_agent=user_agent,
        gemini_effort=effort,
        gemini_models=models,
        gemini_client_id="app-id",
        gemini_client_secret="app-secret",  # noqa: S106
    )


@pytest.fixture
def google(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeGoogle]:
    fake_google = FakeGoogle()
    monkeypatch.setattr(gemini_api, "transport", httpx.MockTransport(fake_google))
    gemini_api.forget()
    yield fake_google
    gemini_api.forget()
    cli_sign_in.cancel("gemini")


def post(client: TestClient, kind: str, name: str, body: dict[str, Any]) -> Any:
    response = client.post(f"/api/{kind}/{name}", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def gemini_row(client: TestClient) -> dict[str, Any]:
    rows = post(client, "queries", "models.providers", {})["providers"]
    return next(row for row in rows if row["id"] == "gemini")


def sign_in(client: TestClient) -> dict[str, Any]:
    post(client, "commands", "models.cli.signIn", {"provider": "gemini"})
    post(client, "commands", "models.cli.code", {"provider": "gemini", "code": " GOOD "})
    return gemini_row(client)


def ask(
    model: str = "gemini/gemini-2.5-pro",
    tools: list[ToolSpec] | None = None,
    messages: list[Message] | None = None,
    effort: str | None = None,
) -> list[Any]:
    request = ModelRequest(
        model, "Be brief.", messages or [Message("user", "Hi")], tools or [], effort
    )
    return list(gemini_api.GeminiApiProvider(current().ctx).stream(request))


def test_signs_in_with_a_pasted_code_and_shows_its_models(
    client: TestClient, google: FakeGoogle
) -> None:
    assert gemini_row(client)["state"] == "signed_out"
    started = post(client, "commands", "models.cli.signIn", {"provider": "gemini"})
    signing = next(r for r in started["providers"] if r["id"] == "gemini")["sign_in"]
    assert signing["state"] == "waiting" and signing["asks_code"]
    assert signing["url"].startswith(gemini_api.AUTH_URL) and "code_challenge=" in signing["url"]

    done = post(client, "commands", "models.cli.code", {"provider": "gemini", "code": " GOOD "})
    row = next(r for r in done["providers"] if r["id"] == "gemini")
    assert row["state"] == "ready" and row["sign_in"]["state"] == "done"
    assert row["detail"] is None
    assert [m["id"] for m in row["models"]] == [
        "gemini",
        "gemini/gemini-3.1-pro-preview",
    ]
    exchange = google.calls("token")[0]
    assert exchange["code"] == "GOOD" and exchange["redirect_uri"] == gemini_api.REDIRECT
    assert (exchange["client_id"], exchange["client_secret"]) == ("app-id", "app-secret")
    assert "client_id=app-id" in signing["url"]
    assert google.calls("loadCodeAssist")[0]["cloudaicompanionProject"] == "company-project"
    # The sign-in never leaves the backend.
    assert "access-1" not in json.dumps(done) and "refresh-1" not in json.dumps(done)


def test_a_wrong_code_can_be_pasted_again(client: TestClient, google: FakeGoogle) -> None:
    post(client, "commands", "models.cli.signIn", {"provider": "gemini"})
    wrong = client.post(
        "/api/commands/models.cli.code", json={"provider": "gemini", "code": "WRONG"}
    )
    assert wrong.status_code == 422 and "didn't accept that code" in wrong.text
    assert gemini_row(client)["sign_in"]["state"] == "waiting"
    post(client, "commands", "models.cli.code", {"provider": "gemini", "code": "GOOD"})
    assert gemini_row(client)["state"] == "ready"


@pytest.mark.parametrize("project", [None])
def test_an_account_without_a_project_says_what_google_said(
    client: TestClient, google: FakeGoogle
) -> None:
    google.load = {
        "allowedTiers": [],
        "ineligibleTiers": [
            {"tierId": "free-tier", "reasonMessage": "This client is no longer supported."}
        ],
    }
    row = sign_in(client)
    assert row["state"] == "signed_out" and row["sign_in"]["state"] == "failed"
    assert "NEXUSAI_GEMINI_PROJECT" in row["sign_in"]["error"]
    assert "This client is no longer supported." in row["sign_in"]["error"]


def test_it_answers_with_thinking_and_usage(client: TestClient, google: FakeGoogle) -> None:
    sign_in(client)
    chunks = ask(effort="high")
    assert "".join(c.text for c in chunks if isinstance(c, TextChunk)) == "Hello from Gemini."
    assert [c.text for c in chunks if isinstance(c, ReasoningChunk)] == ["Weighing it."]
    assert chunks[-1] == Usage(120, 38, 100)  # thinking counts as output
    sent = google.calls("streamGenerateContent")[0]
    assert sent["model"] == "gemini-2.5-pro" and sent["project"] == "company-project"
    inner = sent["request"]
    assert inner["systemInstruction"]["parts"] == [{"text": "Be brief."}]
    assert inner["contents"] == [{"role": "user", "parts": [{"text": "Hi"}]}]
    assert inner["generationConfig"]["thinkingConfig"] == {
        "includeThoughts": True,
        "thinkingBudget": 24576,
    }
    # Gemini 3 takes a level, and no model chosen means the CLI's default.
    ask(model="gemini/gemini-2.5-pro", effort="high")
    assert google.calls("streamGenerateContent")[1]["request"]["generationConfig"][
        "thinkingConfig"
    ] == {"includeThoughts": True, "thinkingBudget": 24576}
    ask(model="gemini/gemini-3-pro-preview", effort="low")
    ask(model="gemini")
    later = google.calls("streamGenerateContent")
    assert later[2]["request"]["generationConfig"]["thinkingConfig"]["thinkingLevel"] == "LOW"
    assert later[3]["model"] == gemini_api.DEFAULT_MODEL


def test_a_tool_call_and_its_result_go_back_with_its_signature(
    client: TestClient, google: FakeGoogle
) -> None:
    sign_in(client)
    google.replies = CALL
    chunks = ask(tools=[TASKS])
    call = next(c for c in chunks if isinstance(c, ToolCall))
    assert call.name == "list_tasks" and call.arguments == {"due": "today"}
    tools = google.calls("streamGenerateContent")[0]["request"]["tools"]
    assert tools == [
        {
            "functionDeclarations": [
                {
                    "name": "list_tasks",
                    "description": TASKS.description,
                    "parametersJsonSchema": TASKS.parameters,
                }
            ]
        }
    ]

    google.replies = ANSWER
    old = ToolCall("call_from_before", "list_tasks", {})
    ask(
        tools=[TASKS],
        messages=[
            Message("user", "Hi"),
            Message("assistant", "", [call, old]),
            Message("tool", "No tasks.", tool_call_id=call.id),
            Message("tool", "None.", tool_call_id=old.id),
        ],
    )
    contents = google.calls("streamGenerateContent")[1]["request"]["contents"]
    assert [c["role"] for c in contents] == ["user", "model", "user"]
    assert contents[1]["parts"][0] == {
        "functionCall": {"name": "list_tasks", "args": {"due": "today"}},
        "thoughtSignature": "sig-1",
    }
    # A call from an earlier run of the backend has no kept signature.
    assert contents[1]["parts"][1]["thoughtSignature"] == gemini_api.SKIP_SIGNATURE
    assert contents[2]["parts"] == [
        {"functionResponse": {"name": "list_tasks", "response": {"output": "No tasks."}}},
        {"functionResponse": {"name": "list_tasks", "response": {"output": "None."}}},
    ]


def _after_a_result(*said: Message, model: str = gemini_api.DEFAULT_MODEL) -> list[dict[str, Any]]:
    return gemini_api._contents(
        [
            Message("user", "What's due?"),
            Message("assistant", "", tool_calls=[ToolCall("a", "list_tasks", {})]),
            Message("tool", "No tasks.", tool_call_id="a"),
            *said,
        ],
        model,
    )


def test_what_is_said_after_a_tools_result_goes_inside_it() -> None:
    """Beside the result, Gemini refused the request as "ending with a model turn", and the chat
    with it from then on (Mahesh, 2026-12-28)."""
    contents = _after_a_result(Message("user", "A note."), Message("user", "And tomorrow?"))
    assert [c["role"] for c in contents] == ["user", "model", "user"]
    assert contents[-1]["parts"] == [
        {
            "functionResponse": {
                "name": "list_tasks",
                "response": {"output": "No tasks.\n\nA note.\n\nAnd tomorrow?"},
            }
        }
    ]


def test_a_picture_sent_after_a_tools_result_goes_inside_it_too() -> None:
    sent = Message("user", "This one?", pictures=[Picture("image/png", "AAAA")])
    shown = {"inlineData": {"mimeType": "image/png", "data": "AAAA"}}
    [part] = _after_a_result(sent)[-1]["parts"]
    assert part["functionResponse"]["parts"] == [shown]
    assert part["functionResponse"]["response"]["output"].endswith("\n\nThis one?")
    # Gemini 2 takes no pictures inside a result.
    parts = _after_a_result(sent, model="gemini-2.5-pro")[-1]["parts"]
    assert parts[1:] == [shown] and "parts" not in parts[0]["functionResponse"]


def test_a_chat_stopped_during_a_tool_goes_on() -> None:
    """The saved chat has a call with no result, then what the person wrote next."""
    call = {"name": "list_tasks", "args": {}, "id": "a"}
    saved = [HumanMessage("What's due?"), AIMessage("", tool_calls=[call]), HumanMessage("Go on")]
    contents = gemini_api._contents(to_messages(context.mend(saved))[0])
    [part] = contents[-1]["parts"]
    assert part["functionResponse"]["response"]["output"] == f"{context.UNFINISHED}\n\nGo on"


def turns(google: FakeGoogle) -> list[list[dict[str, Any]]]:
    return [body["request"]["contents"] for body in google.calls("streamGenerateContent")]


@pytest.mark.parametrize("last", [{"text": "Two things."}, {"text": "Hm", "thought": True}])
@pytest.mark.parametrize("together", [False, True])
def test_many_tool_calls_in_a_row_are_never_refused(
    client: TestClient, google: FakeGoogle, last: dict[str, Any], together: bool
) -> None:
    """After ten calls the app adds a note of its own beside the last result, with nobody
    stopping or steering (Mahesh's Windows PC, "what's waiting on me", 2026-12-28)."""
    sign_in(client)
    session = new_session(client)
    client.post("/api/commands/session.setModel", json={"id": session, "model": "gemini"})
    looks = [use("search_mail", query=f"waiting {n}") for n in range(8)]
    steps = [use("list_tasks"), use("list_reminders"), *looks]
    # An answer that is only a thought leaves nothing to send back as the model's.
    google.next = [*([said(*steps)] if together else map(said, steps)), said(last)]
    chat(client, session, "What's waiting on me?")
    assert status(client, session) == "done"
    noted = turns(google)[-1][-1]["parts"][-1]["functionResponse"]["response"]["output"]
    assert "A note from the app" in noted

    chat(client, session, "And tomorrow?")
    assert status(client, session) == "done"
    assert not any(refused(body) for body in google.calls("streamGenerateContent"))


def test_a_request_never_ends_with_the_models_words() -> None:
    chat = [Message("user", "Hi"), Message("assistant", "Hello."), Message("user", " ")]
    assert gemini_api._contents(chat)[-1] == {
        "role": "user",
        "parts": [{"text": gemini_api.CARRY_ON}],
    }


def test_an_ended_token_is_renewed_once(client: TestClient, google: FakeGoogle) -> None:
    sign_in(client)
    google.reject_token_once = True
    assert "".join(c.text for c in ask() if isinstance(c, TextChunk)) == "Hello from Gemini."
    assert [f["grant_type"] for f in google.calls("token")] == [
        "authorization_code",
        "refresh_token",
    ]


@pytest.mark.parametrize(
    ("status", "error", "kind", "words"),
    [
        (
            429,
            {
                "error": {
                    "code": 429,
                    "message": "Quota exceeded",
                    "details": [
                        {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "12s"}
                    ],
                }
            },
            ModelRateLimited,
            "Quota exceeded",
        ),
        (
            403,
            {
                "error": {
                    "code": 403,
                    "message": "Verify your account",
                    "details": [
                        {
                            "reason": "VALIDATION_REQUIRED",
                            "metadata": {"validation_url": "https://accounts.google.com/verify"},
                        }
                    ],
                }
            },
            ModelNotConfigured,
            "https://accounts.google.com/verify",
        ),
        (
            403,
            {
                "error": {
                    "code": 403,
                    "message": "You do not have a valid license",
                    "details": [{"reason": "SUBSCRIPTION_REQUIRED"}],
                }
            },
            ModelNotConfigured,
            "You do not have a valid license",
        ),
        (
            400,
            {
                "error": {
                    "code": 400,
                    "message": "The input token count (2000000) exceeds the maximum number of tokens allowed (1048576).",
                }
            },
            ModelContextExceeded,
            "context limit",
        ),
    ],
)
def test_each_failure_says_what_google_said(
    client: TestClient,
    google: FakeGoogle,
    status: int,
    error: dict[str, Any],
    kind: type,
    words: str,
) -> None:
    sign_in(client)
    google.error = (status, error)
    with pytest.raises(kind) as raised:
        ask()
    assert words in str(raised.value)
    if status == 429:
        assert raised.value.retry_after == 12  # type: ignore[attr-defined]


def test_without_a_sign_in_it_says_where_to_sign_in(client: TestClient, google: FakeGoogle) -> None:
    with pytest.raises(ModelNotConfigured, match="Settings › Models"):
        ask()


def test_a_gemini_model_goes_to_the_service_when_the_mode_is_api(
    client: TestClient, google: FakeGoogle
) -> None:
    sign_in(client)
    done = gateway.call_model(
        current().ctx, agent="eval", session=None, layers=[], messages=[Message("user", "Hi")],
        model_override="gemini/gemini-2.5-flash",
    )  # fmt: skip
    assert done.text == "Hello from Gemini."
    assert google.calls("streamGenerateContent")[-1]["model"] == "gemini-2.5-flash"


@pytest.mark.parametrize(
    ("user_agent", "sent"),
    [
        (None, f"NexusAI/{__version__}"),
        ("GeminiCLI/0.30.0/{model} (win32; x64)", "GeminiCLI/0.30.0/gemini-2.5-flash (win32; x64)"),
    ],
)
def test_calls_name_nexusai_unless_the_company_names_them(
    client: TestClient, google: FakeGoogle, monkeypatch: pytest.MonkeyPatch, sent: str
) -> None:
    sign_in(client)
    seen: list[str] = []
    real = google.__call__

    def record(request: httpx.Request) -> httpx.Response:
        seen.append(request.headers["User-Agent"])
        return real(request)

    monkeypatch.setattr(gemini_api, "transport", httpx.MockTransport(record))
    ask(model="gemini/gemini-2.5-flash")
    assert seen == [sent]


@pytest.mark.parametrize(
    ("effort", "model", "asked", "thinking"),
    [
        ("medium", "gemini", None, {"includeThoughts": True, "thinkingLevel": "MEDIUM"}),
        (
            "minimal",
            "gemini/gemini-2.5-pro",
            None,
            {"includeThoughts": True, "thinkingBudget": 512},
        ),
        ("medium", "gemini", "high", {"includeThoughts": True, "thinkingLevel": "HIGH"}),
    ],
)
def test_the_effort_setting_is_used_when_nothing_else_names_one(
    client: TestClient, google: FakeGoogle, model: str, asked: str | None, thinking: dict[str, Any]
) -> None:
    sign_in(client)
    ask(model=model, effort=asked)
    assert google.calls("streamGenerateContent")[0]["request"]["generationConfig"] == {
        "thinkingConfig": thinking
    }


@pytest.mark.parametrize("models", [("gemini-3.1-pro-preview", "gemini-3.8-flash")])
def test_the_models_env_names_are_offered_and_the_first_is_the_default(
    client: TestClient, google: FakeGoogle
) -> None:
    row = sign_in(client)
    assert row["models"] == [
        {"id": "gemini", "name": "3.1 Pro Preview", "efforts": ["low", "medium", "high"]},
        {"id": "gemini/gemini-3.8-flash", "name": "3.8 Flash", "efforts": ["minimal", "low", "medium", "high"]},
    ]  # fmt: skip
    ask(model="gemini")
    assert google.calls("streamGenerateContent")[0]["model"] == "gemini-3.1-pro-preview"


def test_a_chat_keeps_one_session_and_a_prompt_id_per_message(
    client: TestClient, google: FakeGoogle
) -> None:
    sign_in(client)

    def send(thread: str, messages: list[Message]) -> dict[str, Any]:
        request = ModelRequest("gemini", "Be brief.", messages, [TASKS], None, thread)
        list(gemini_api.GeminiApiProvider(current().ctx).stream(request))
        sent: dict[str, Any] = google.calls("streamGenerateContent")[-1]
        return sent

    call = ToolCall("call_1", "list_tasks", {})
    first = send("chat/1", [Message("user", "Hi")])
    step = send(
        "chat/1",
        [
            Message("user", "Hi"),
            Message("assistant", "", [call]),
            Message("tool", "None.", tool_call_id="call_1"),
        ],
    )
    later = send(
        "chat/1", [Message("user", "Hi"), Message("assistant", "Hello."), Message("user", "More")]
    )
    other = send("chat/2", [Message("user", "Hi")])
    session = first["request"]["session_id"]
    assert step["request"]["session_id"] == later["request"]["session_id"] == session
    assert other["request"]["session_id"] != session
    # A tool step is the same prompt; the person's next message is the next one.
    assert first["user_prompt_id"] == step["user_prompt_id"] == f"{session}########1"
    assert later["user_prompt_id"] == f"{session}########2"


def test_signing_out_forgets_the_google_sign_in(client: TestClient, google: FakeGoogle) -> None:
    assert sign_in(client)["state"] == "ready"
    listed = post(client, "commands", "models.cli.signOut", {"provider": "gemini"})
    assert next(r for r in listed["providers"] if r["id"] == "gemini")["state"] == "signed_out"
