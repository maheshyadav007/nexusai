"""Memory is noted during the work: what's said to be kept is kept, and recall keeps what matters."""
# ruff: noqa: F811

from typing import Any

from fastapi.testclient import TestClient

from nexusai.modules.agent.providers import TextChunk, ToolCall
from test_agent_work import Script, app_config, client, fake, script  # noqa: F401


def chat(client: TestClient, text: str) -> None:
    session = client.post("/api/commands/session.create", json={}).json()["id"]
    with client.stream("POST", "/api/sessions/chat", json={"id": session, "text": text}) as r:
        list(r.iter_lines())


def rows(client: TestClient) -> list[dict[str, Any]]:
    return list(client.post("/api/queries/memory.list", json={}).json()["rows"])


def test_a_reply_after_saving_is_left_alone(client: TestClient, script: Script) -> None:
    script.replies = [
        [ToolCall("r", "write_memory", {"text": "Vikram Desai is their manager", "kind": "fact"})],
        [TextChunk("Noted.")],
    ]
    chat(client, "Vikram is my manager.")
    assert len(script.requests) == 2


def test_a_change_edits_the_row_it_replaces(client: TestClient, script: Script) -> None:
    """A change edits the memory it replaces rather than adding a second one. Quoting, planting
    and suggestions are in test_il_memory.py."""
    said = "Keep my brief to three lines at most, please."
    rule = {"text": "Three lines at most", "kind": "instruction", "scope": {"agent": "daily-prep"}}
    script.replies = [
        [ToolCall("p", "write_memory", {**rule, "evidence": [said]})],
        [TextChunk("Saved.")],
    ]
    chat(client, said)
    [first] = rows(client)
    assert (first["agent"], first["status"]) == ("daily-prep", "active")
    changed = "Actually make my brief five lines at most."
    change = {**rule, "text": "Five lines at most", "evidence": [changed], "replaces": first["id"]}
    script.replies = [[ToolCall("q", "write_memory", change)], [TextChunk("Changed.")]]
    chat(client, changed)
    [only] = rows(client)
    assert (only["id"], only["text"], only["version"]) == (first["id"], "Five lines at most", 2)
