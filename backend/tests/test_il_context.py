# ruff: noqa: F811 - pytest fixtures are imported and then named as arguments.
"""M6 Context (IL-1, IL-7, IL-15, IL-28, IL-33): one builder fed by each agent's file."""

import json
import re
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from nexusai.modules.agent import recall
from nexusai.modules.agent.providers import TextChunk, ToolCall
from test_agent_work import (  # noqa: F401  (fixtures)
    Script,
    app_config,
    client,
    fake,
    run_tool,
    script,
)

AGENT = Path(__file__).parents[1] / "src" / "nexusai" / "modules" / "agent"
SAID = "Remember that Arun owns the modem bugs, please."


def layers(client: TestClient, agent: str = "session", text: str = "modem") -> dict[str, str]:
    sent = client.post("/api/queries/agent.preview", json={"agent": agent, "text": text}).json()
    return {layer["name"]: layer["text"] for layer in sent["layers"]}


def save_fact(client: TestClient, script: Script) -> None:
    write = {"text": "Arun owns the modem bugs", "kind": "fact", "evidence": [SAID]}
    run_tool(client, script, ToolCall("w", "write_memory", write), SAID)


def test_the_builder_names_no_agent() -> None:
    """IL-1: what an agent gets comes from its file, not a branch in the builder."""
    for name in ("prompts_builder.py", "recall.py"):
        code = (AGENT / name).read_text("utf-8")
        named = re.findall(
            r"""["'](mail|daily-prep|session|interview|routines|computer)["']""", code
        )
        assert named == [], (name, named)
    builder = (AGENT / "knowledge.py").read_text("utf-8")
    body = builder[builder.index("def layers_for(") : builder.index("def _waiting(")]
    assert not re.search(r"""== ["'](mail|daily-prep|session)["']""", body)


def test_a_part_left_out_of_the_file_is_off(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Decision 25 and IL-33: change the list, not the code."""
    assert "About the person" in layers(client) or "Who you are" in layers(client)
    order = list(layers(client))
    monkeypatch.setattr(recall, "context_of", lambda agent: ["role", "system"])
    assert list(layers(client, text="hello")) == ["Agent prompt", "System prompt"] != order


def test_pushed_rows_come_with_a_header_saying_what_and_why(
    client: TestClient, script: Script
) -> None:
    """IL-28."""
    save_fact(client, script)
    memory = layers(client, text="Who owns the modem bugs?")["Memory"]
    assert memory.startswith("Searched for this run: 0 instructions, 1 facts (matched on")
    assert "read_memory" in memory and "Arun owns the modem bugs" in memory


def test_each_call_records_its_turn_and_the_rows_it_was_pushed(
    client: TestClient, script: Script
) -> None:
    """IL-7: the run's record is the tables we have, each row knowing its turn."""
    save_fact(client, script)
    session, _ = run_tool(
        client, script, ToolCall("r", "read_memory", {"query": "modem"}), "Who owns modem bugs?"
    )
    db = client.app.state.bus.db  # type: ignore[attr-defined]
    calls = db.fetch_all(
        "SELECT turn, memory FROM model_calls WHERE session = ? ORDER BY id", (session,)
    )
    pushed = json.loads(calls[-1]["memory"])["pushed"]
    assert calls[-1]["turn"] and [row["id"] for row in pushed] == [1]
    pulled = db.fetch_all("SELECT turn, result FROM tool_calls WHERE tool = 'read_memory'")
    assert pulled[-1]["turn"] == calls[-1]["turn"] and "[memory:1]" in pulled[-1]["result"]


def test_saving_an_instruction_runs_no_model_and_applies_from_the_next_run(
    client: TestClient, script: Script
) -> None:
    """IL-15."""
    db = client.app.state.bus.db  # type: ignore[attr-defined]
    before = db.fetch_all("SELECT COUNT(*) AS n FROM model_calls")[0]["n"]
    saved = client.post(
        "/api/commands/memory.save",
        json={"text": "Keep answers short", "kind": "instruction", "agent": "session"},
    )
    assert saved.status_code == 200, saved.text
    assert db.fetch_all("SELECT COUNT(*) AS n FROM model_calls")[0]["n"] == before
    assert "Keep answers short" in layers(client)["Your instructions"]


def test_the_lead_can_page_through_feedback_by_target(client: TestClient, script: Script) -> None:
    from test_chat_engine import chat, new_session, view

    session = new_session(client)
    script.replies = [[TextChunk("One.")]]
    chat(client, session, "First")
    turn = view(client, session)["messages"][-1]["metadata"]["turn"]
    client.post("/api/commands/message.rate", json={"turn": turn, "value": "up"})
    _, told = run_tool(
        client, script, ToolCall("f", "read_feedback", {"target": "turn"}), "What did I rate?"
    )
    found: Any = told
    assert '"action": "reacted"' in found and "<untrusted>" in found
