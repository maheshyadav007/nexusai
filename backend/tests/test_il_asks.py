# ruff: noqa: F811 - pytest fixtures are imported and then named as arguments.
"""M9 Posty asks in passing (IL-30): once a day, inside a reply about something else."""

from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient

from nexusai.modules.agent import briefs
from nexusai.modules.agent.providers import TextChunk, ToolCall
from test_agent_work import (  # noqa: F401  (fixtures)
    Script,
    app_config,
    client,
    fake,
    run_tool,
    script,
)
from test_chat_engine import chat, new_session


def memory(client: TestClient, **filters: Any) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = client.post("/api/queries/memory.list", json=filters).json()[
        "rows"
    ]
    return rows


def guess(client: TestClient, script: Script, text: str) -> int:
    """A row an agent only noticed: kept as a suggestion."""
    write = {"text": text, "kind": "fact", "topic": "habit", "evidence": ["seen in mail"]}
    run_tool(client, script, ToolCall("w", "write_memory", write), "Go")
    [row] = [r for r in memory(client, status="proposed") if r["text"] == text]
    return int(row["id"])


@pytest.fixture
def brief_today(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(briefs, "latest", lambda ctx: {"created": datetime.now(UTC).isoformat()})


def test_posty_asks_once_a_day_inside_a_reply_and_the_answer_sets_it(
    client: TestClient, script: Script, brief_today: None
) -> None:
    first = guess(client, script, "Arun leads the modem team")
    session = new_session(client)
    script.replies = [[TextChunk("It's at 3pm.")]]
    chat(client, session, "When is the review?")
    sent = script.requests[-1].instructions
    assert "Ask in passing" in sent and "Arun leads the modem team" in sent
    # Never a message of its own: one reply, the question inside it.
    script.replies = [
        [ToolCall("a", "answer_suggestions", {"id": first, "answer": "no"})],
        [TextChunk("Thanks.")],
    ]
    chat(client, session, "No, Arun moved to radio.")
    assert "answer_suggestions" in {t.name for t in script.requests[-2].tools}
    [row] = [r for r in memory(client) if r["id"] == first]
    assert row["status"] == "declined"
    # A second ask that day is refused, and a declined row is never asked again.
    guess(client, script, "Jae owns the release")
    other = new_session(client)
    script.replies = [[TextChunk("Sure.")]]
    chat(client, other, "Anything else today?")
    assert "Ask in passing" not in script.requests[-1].instructions


def test_no_brief_today_no_ask_and_a_stranger_row_cant_be_answered(
    client: TestClient, script: Script
) -> None:
    row = guess(client, script, "Mina is on leave")
    session = new_session(client)
    script.replies = [[TextChunk("Done.")]]
    chat(client, session, "Thanks")
    assert "Ask in passing" not in script.requests[-1].instructions
    _, told = run_tool(
        client, script, ToolCall("a", "answer_suggestions", {"id": row, "answer": "yes"}), "Yes"
    )
    assert "wasn't asked about" in told
    assert [r["status"] for r in memory(client) if r["id"] == row] == ["proposed"]
