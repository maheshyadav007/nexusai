# ruff: noqa: F811
"""Each model call's reply is kept as the server sent it, for developer options' "Copy raw reply"
(2026-12-02): a reply shown wrong on the company model could only be described, not seen."""

from typing import Any

from fastapi.testclient import TestClient

from nexusai.modules.agent import gateway
from nexusai.modules.agent import module as agent_module
from nexusai.modules.agent.providers import RawText, TextChunk, ToolCall
from test_agent_work import (
    Script,
    app_config,  # noqa: F401
    client,  # noqa: F401
    fake,  # noqa: F401
    script,  # noqa: F401
)


def _chat(client: TestClient, text: str) -> str:
    session = client.post("/api/commands/session.create", json={}).json()["id"]
    with client.stream(
        "POST", "/api/sessions/chat", json={"id": session, "text": text}
    ) as response:
        assert response.status_code == 200
        list(response.iter_lines())
    return str(session)


def _replies(client: TestClient, session: str) -> list[dict[str, Any]]:
    turns = agent_module.current().db.fetch_all(
        "SELECT id FROM agent_turns WHERE session = ? ORDER BY id DESC LIMIT 1", (session,)
    )
    response = client.post(
        "/api/queries/modelReplies.get", json={"session": session, "turn": turns[0]["id"]}
    )
    assert response.status_code == 200, response.text
    return list(response.json()["calls"])


def test_the_reply_is_kept_exactly_as_the_server_sent_it(
    client: TestClient, script: Script
) -> None:
    script.replies = [[RawText("Call Arun [[task:1]] <untrusted>"), TextChunk("Call Arun")]]
    session = _chat(client, "What's next?")
    calls = _replies(client, session)
    assert [call["text"] for call in calls] == ["Call Arun [[task:1]] <untrusted>"]
    assert calls[0]["model"] == "script-model" and calls[0]["status"] == "done"


def test_without_the_servers_words_the_reply_is_kept_as_read_with_its_tool_calls(
    client: TestClient, script: Script
) -> None:
    script.replies = [
        [TextChunk("Looking."), ToolCall("c", "list_tasks", {})],
        [TextChunk("Nothing due.")],
    ]
    session = _chat(client, "What's due?")
    texts = [call["text"] for call in _replies(client, session)]
    assert texts[0].startswith("Looking.") and "[tool call] list_tasks {}" in texts[0]
    assert texts[1] == "Nothing due."


def test_only_the_newest_are_kept(client: TestClient, script: Script, monkeypatch: Any) -> None:
    monkeypatch.setattr(gateway, "RAW_REPLIES_KEPT", 2)
    for word in ("one", "two", "three"):
        script.replies = [[TextChunk(word)]]
        _chat(client, word)
    kept = agent_module.current().db.fetch_all("SELECT text FROM model_replies ORDER BY call_id")
    assert [row["text"] for row in kept][-2:] == ["two", "three"] and len(kept) <= 2
