"""Pinning a chat, and deleting one for good (docs/CHAT_AND_FILES_PLAN.md step 2, PC-8)."""

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from nexusai.api.app import create_app
from nexusai.contracts.agent import Permissions
from nexusai.kernel.config import Config
from nexusai.modules.agent import app_commands, memory_rows, module
from nexusai.modules.agent.providers import TextChunk, ToolCall
from test_agent_sessions import (  # noqa: F401 - fixtures
    Script,
    app_config,
    approvals,
    client,
    new_session,
    script,
    start_turn,
    status,
    stream_parts,
    wait,
    write_call,
)

NOW = "2026-12-22T10:00:00+00:00"


def do(client: TestClient, name: str, /, code: int = 200, **body: Any) -> Any:  # noqa: F811
    response = client.post(f"/api/commands/{name}", json=body)
    assert response.status_code == code, response.text
    return response.json()


def ask(client: TestClient, name: str, /, **body: Any) -> Any:  # noqa: F811
    return client.post(f"/api/queries/{name}", json=body).json()


def listed(client: TestClient, **body: Any) -> list[str]:  # noqa: F811
    """The person's own; the Mail agent's chat is always there too."""
    return [row["id"] for row in ask(client, "sessions.list", **body)["sessions"] if row["own"]]


def mentions(session: str) -> set[str]:
    """Every table with the chat's id anywhere in it."""
    db = module.current().db
    tables = db.fetch_all("SELECT name FROM sqlite_master WHERE type = 'table'")
    return {
        name
        for name in (row["name"] for row in tables)
        # The event log says what happened, and is cleared by age.
        if name != "events"
        for row in db.fetch_all(f'SELECT * FROM "{name}"')  # noqa: S608
        if any(session in str(value) for value in tuple(row))
    }


def test_a_pinned_chat_is_first_after_a_restart_and_keeps_its_time(
    app_config: Config,  # noqa: F811
    script: Script,  # noqa: F811
) -> None:
    with TestClient(create_app(app_config), base_url="http://127.0.0.1:4100") as client:  # noqa: F811
        first, second = new_session(client), new_session(client)
        before = ask(client, "session.get", id=first)["session"]["updated"]
        assert listed(client) == [second, first]
        do(client, "session.pin", id=first, pinned=True)
    with TestClient(create_app(app_config), base_url="http://127.0.0.1:4100") as client:
        assert listed(client) == [first, second]
        row = ask(client, "session.get", id=first)["session"]
        assert (row["pinned"], row["own"], row["updated"]) == (True, True, before)
        do(client, "session.pin", id=first, pinned=False)
        assert listed(client) == [second, first]


def test_a_deleted_chat_leaves_nothing_behind_and_what_came_of_it_stays(
    client: TestClient,  # noqa: F811
    script: Script,  # noqa: F811
    config: Config,
) -> None:
    session, other = new_session(client), new_session(client)
    plan = config.home / "documents" / "plan.md"
    plan.parent.mkdir(exist_ok=True)
    plan.write_text("the old plan")
    script.replies = [
        [
            write_call("note.md", "working"),
            write_call(str(plan), "the plan", "c2"),
            ToolCall("c3", "create_tasks", {"tasks": [{"title": "Buy zebra food"}]}),
        ],
        [TextChunk("Done.")],
    ]
    do(client, "permissions.save", **Permissions(write="allow").model_dump())
    stream_parts(client, session, "Remember the zebra")
    stream_parts(client, other, "Something else")
    runtime = module.current()
    db, ctx = runtime.db, runtime.ctx
    turn = db.fetch_all("SELECT id FROM agent_turns WHERE session = ?", (session,))[0]["id"]
    learned = memory_rows.write(
        ctx,
        text="They keep a zebra",
        kind="fact",
        source="Chats",
        status="active",
        agent="all",
        evidence=[f"chat:{session}#{turn} Remember the zebra"],
    )[0].id
    with db.transaction() as tx:
        tx.execute(
            "INSERT INTO notifications (time, kind, title, detail, link)"
            " VALUES (?, 'agent', 'It answered', '', ?)",
            (NOW, f"/agent/sessions/{session}"),
        )
        tx.execute(
            "INSERT INTO channel_messages (kind, agent, session, text, time)"
            " VALUES ('ask', 'session', ?, 'Which one?', ?), ('note', 'session', ?, 'Told', ?)",
            (session, NOW, session, NOW),
        )
        tx.execute(
            "INSERT INTO night_cursors (source, last, updated) VALUES (?, '1', ?)",
            (f"chat:{session}", NOW),
        )
        tx.execute(
            "INSERT INTO session_allowances (session, kind) VALUES (?, 'command')", (session,)
        )
    usage = db.fetch_all("SELECT SUM(input_tokens) AS n, COUNT(*) AS calls FROM model_calls")[0]
    activity = ask(client, "activity.list")["items"]
    scratch = config.home / "scratch" / session
    assert (scratch / "note.md").is_file() and len(activity) >= 2
    assert runtime.saver.get_tuple({"configurable": {"thread_id": session}})

    do(client, "session.delete", id=session)

    # Only where the copy that undoes the document is kept.
    assert mentions(session) == {"activity"}
    assert listed(client) == [other] and listed(client, query="zebra") == []
    assert client.post("/api/queries/session.get", json={"id": session}).status_code == 404
    assert not scratch.exists()
    assert runtime.saver.get_tuple({"configurable": {"thread_id": session}}) is None
    left = db.fetch_all("SELECT COUNT(*) AS n FROM agent_turns WHERE session = ?", (session,))
    assert left[0]["n"] == 0
    assert not db.fetch_all("SELECT 1 FROM agent_parts WHERE turn = ?", (turn,))
    # What stays.
    assert [t["title"] for t in ask(client, "tasks.list")["tasks"]] == ["Buy zebra food"]
    assert plan.read_text() == "the plan"
    after = db.fetch_all("SELECT SUM(input_tokens) AS n, COUNT(*) AS calls FROM model_calls")[0]
    assert tuple(after) == tuple(usage)
    kept = db.fetch_all("SELECT evidence FROM memory WHERE id = ?", (learned,))[0]
    assert json.loads(kept["evidence"]) == ["Remember the zebra"]
    assert db.fetch_all("SELECT link FROM notifications WHERE title = 'It answered'")[0][0] is None
    log = ask(client, "activity.list")["items"]
    assert [item["summary"] for item in log] == [item["summary"] for item in activity]
    assert not any(item["session"] or item["turn"] for item in log)
    # The document can still be undone; the note went with the chat.
    undoable = [item for item in log if item["undoable"]]
    assert len(undoable) == 1
    do(client, "activity.undo", id=undoable[0]["id"])
    assert plan.read_text() == "the old plan"
    # The other chat is untouched, and a second delete says it's gone.
    assert stream_parts(client, other, "Still there?")
    do(client, "session.delete", 404, id=session)


def test_deleting_a_running_chat_stops_it(client: TestClient, script: Script) -> None:  # noqa: F811
    session = new_session(client)
    do(client, "permissions.save", **Permissions(command="allow").model_dump())
    script.replies = [
        [ToolCall("c1", "run_command", {"command": "sleep 30"})],
        [TextChunk("never")],
    ]
    start_turn(client, session, "Wait")
    wait(lambda: len(script.replies) == 1, "the command")
    do(client, "session.queue.add", session=session, text="And then this")
    do(client, "session.delete", id=session)
    assert mentions(session) == set()
    assert session not in module.current().live
    assert len(script.replies) == 1  # Neither it nor the waiting message went on.


def test_deleting_a_chat_that_waits_takes_its_question_away(
    client: TestClient,  # noqa: F811
    script: Script,  # noqa: F811
) -> None:
    client.post("/api/commands/permissions.save", json=Permissions(command="ask").model_dump())
    session = new_session(client)
    script.replies = [[ToolCall("c1", "run_command", {"command": "echo hi"})]]
    start_turn(client, session, "Run it")
    wait(lambda: approvals(client), "the approval")
    wait(lambda: status(client, session) == "waiting", "waiting")
    do(client, "session.delete", id=session)
    assert approvals(client) == [] and mentions(session) == set()


def test_deleting_a_chat_takes_its_subagents_chats_too(
    client: TestClient,  # noqa: F811
    config: Config,
) -> None:
    runtime = module.current()
    lead = new_session(client)
    child = runtime.create("Part 1", [], "session", parent_session=lead).id
    with runtime.db.transaction() as tx:
        for task, owner, state in ((1, child, "verified"), (2, "elsewhere", "verified")):
            tx.execute(
                "INSERT INTO team_tasks (id, objective, expected_output, done_criteria, assigner,"
                " owner, assigner_session, owner_session, state, budget_tokens, created, updated)"
                " VALUES (?, 'Part', '', '', 'session', 'session', ?, ?, ?, 0, ?, ?)",
                (task, lead, owner, state, NOW, NOW),
            )
        tx.execute("INSERT INTO team_task_sessions (task, session) VALUES (1, ?)", (child,))
    folder = config.home / "scratch" / "task-1"
    folder.mkdir(parents=True)
    do(client, "session.delete", 409, id=child)
    do(client, "session.delete", id=lead)
    assert mentions(lead) == mentions(child) == set()
    assert not folder.exists()
    # Work another agent did in a chat of its own is that agent's.
    assert [row["id"] for row in runtime.db.fetch_all("SELECT id FROM team_tasks")] == [2]


@pytest.mark.parametrize("whose", ["agent", "room", "routine", "schedule"])
def test_a_chat_that_isnt_the_persons_cant_be_pinned_or_deleted(
    client: TestClient,  # noqa: F811
    whose: str,
) -> None:
    runtime = module.current()
    session = runtime.create("Theirs", [], "mail" if whose == "agent" else "session").id
    with runtime.db.transaction() as tx:
        if whose == "room":
            tx.execute("INSERT INTO agent_room_sessions (room, session) VALUES (1, ?)", (session,))
        if whose == "routine":
            tx.execute(
                "INSERT INTO trigger_runs (trigger, event, time, status, session, routine)"
                " VALUES ('schedule', 'e', ?, 'done', ?, 1)",
                (NOW, session),
            )
        if whose == "schedule":
            tx.execute(
                "UPDATE schedules SET last_session = ? WHERE id = (SELECT MIN(id) FROM schedules)",
                (session,),
            )
    assert ask(client, "session.get", id=session)["session"]["own"] is False
    do(client, "session.pin", 409, id=session, pinned=True)
    do(client, "session.delete", 409, id=session)
    assert ask(client, "session.get", id=session)["session"]["title"] == "Theirs"


def test_a_message_cant_start_a_run_in_a_deleted_chat(client: TestClient) -> None:  # noqa: F811
    session = new_session(client)
    do(client, "session.delete", id=session)
    sent = client.post("/api/sessions/chat", json={"id": session, "text": "Hello?"})
    assert sent.status_code == 404
    assert mentions(session) == set()


def test_agents_cant_delete_a_chat() -> None:
    assert "session.delete" not in app_commands.ALLOWED


def test_cleaning_up_again_is_safe(client: TestClient, config: Config) -> None:  # noqa: F811
    runtime = module.current()
    session = new_session(client)
    copies = config.home / "system" / "snapshots" / session
    copies.mkdir(parents=True)
    (copies / "1-old.md").write_text("before")
    do(client, "session.delete", id=session)
    assert not Path(copies).exists()
    from nexusai.modules.agent import delete_chat

    delete_chat.clean_up(runtime, [session], [99])
