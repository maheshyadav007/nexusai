# ruff: noqa: F811
"""An agent's definition can name its model (To do 29)."""

from typing import Any

from fastapi.testclient import TestClient

from nexusai.modules.agent import cards, runtime
from nexusai.modules.agent.module import current
from nexusai.modules.agent.providers import TextChunk
from test_agent_work import (
    Script,
    app_config,  # noqa: F401
    client,  # noqa: F401
    fake,  # noqa: F401
    script,  # noqa: F401
)
from test_chat_engine_tools import chat, new_session


def test_inherit_or_nothing_means_the_model_chosen_in_settings() -> None:
    assert cards._model("inherit") == "" and cards._model(None) == ""
    assert cards._model(" gpt-strong ") == "gpt-strong"


def test_an_agent_with_its_own_model_uses_it_and_a_chats_choice_comes_first(
    client: TestClient, script: Script, monkeypatch: Any
) -> None:
    default = None

    def own(db: Any, agent: str) -> str | None:
        return "gpt-strong" if agent == "session" else None

    session = new_session(client)
    script.replies = [[TextChunk("Hello.")]]
    chat(client, session, "Hi")
    default = script.requests[-1].model
    assert default != "gpt-strong"

    monkeypatch.setattr(cards, "model_of", own)
    script.replies = [[TextChunk("Hello.")]]
    chat(client, session, "Hi again")
    assert script.requests[-1].model == "gpt-strong"

    chosen = client.post("/api/commands/session.setModel", json={"id": session, "model": default})
    assert chosen.is_success, chosen.text
    script.replies = [[TextChunk("Hello.")]]
    chat(client, session, "And again")
    assert script.requests[-1].model == default


def test_a_chats_thinking_level_is_kept_and_sent(client: TestClient, script: Script) -> None:
    session = new_session(client)
    script.replies = [[TextChunk("Hello.")]]
    chat(client, session, "Hi")
    assert script.requests[-1].effort is None

    chosen = client.post(
        "/api/commands/session.setModel", json={"id": session, "model": None, "effort": "minimal"}
    )
    assert chosen.is_success, chosen.text
    row = client.post("/api/queries/session.get", json={"id": session}).json()
    assert row["session"]["effort"] == "minimal"
    script.replies = [[TextChunk("Hello.")]]
    chat(client, session, "Hi again")
    assert script.requests[-1].effort == "minimal"


def test_the_thinking_level_set_for_the_default_reaches_its_calls(
    client: TestClient, script: Script
) -> None:
    body = {"provider": "gemini", "model": None, "effort": "low"}
    listed = client.post("/api/commands/models.default.save", json=body).json()
    gemini = next(row for row in listed["providers"] if row["id"] == "gemini")
    assert gemini["default_effort"] == "low"
    session = new_session(client)
    script.replies = [[TextChunk("Hello.")]]
    chat(client, session, "Hi")
    assert script.requests[-1].effort == "low"
    # A call to another provider doesn't get the default's level.
    ctx = current().ctx
    assert runtime.settings_effort(ctx, "chatgpt/x") is None
    assert runtime.settings_effort(ctx, "gemini/gemini-3.1-pro-preview") == "low"


def _post(client: TestClient, kind: str, name: str, body: dict[str, Any]) -> Any:
    response = client.post(f"/api/{kind}/{name}", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def test_the_model_picked_in_a_chat_is_where_the_next_chat_starts(client: TestClient) -> None:
    """Asked 2026-12-09: the default only counts until the person picks; then their pick carries."""
    assert _post(client, "queries", "chat.choice", {}) == {"model": None, "effort": None}
    session = _post(client, "commands", "session.create", {"title": "One"})
    body = {"id": session["id"], "model": "chatgpt/gpt-best", "effort": "high"}
    _post(client, "commands", "session.setModel", body)
    assert _post(client, "queries", "chat.choice", {}) == {
        "model": "chatgpt/gpt-best",
        "effort": "high",
    }
    # A pick in a new chat, Default included, is kept too.
    _post(client, "commands", "chat.choice.save", {"model": None, "effort": None})
    assert _post(client, "queries", "chat.choice", {}) == {"model": None, "effort": None}
