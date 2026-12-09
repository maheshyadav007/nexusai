# ruff: noqa: F811
"""An agent's definition can name its model (To do 29)."""

from typing import Any

from fastapi.testclient import TestClient

from nexusai.modules.agent import cards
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
    assert cards._model("inherit") == "" and cards._model(None) == ""  # noqa: SLF001
    assert cards._model(" gpt-strong ") == "gpt-strong"  # noqa: SLF001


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
