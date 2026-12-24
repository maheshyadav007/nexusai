# ruff: noqa: F811
"""One To do page: reminders that stay until they're ticked, ticks from two sides, pinned groups,
and data from before the update."""

from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from nexusai.kernel.database import Database
from nexusai.modules.agent import module as agent
from nexusai.modules.agent.providers import ToolCall
from nexusai.modules.planner import module as planner
from test_agent_work import (
    Script,
    app_config,  # noqa: F401
    client,  # noqa: F401
    fake,  # noqa: F401
    script,  # noqa: F401
)
from test_chat_engine_tools import use_tool

STAMP = "%Y-%m-%dT%H:%M"


def post(client: TestClient, name: str, **body: Any) -> dict[str, Any]:
    kind = "queries" if name in {"tasks.list", "reminders.list", "todos.pins"} else "commands"
    answer = client.post(f"/api/{kind}/{name}", json=body)
    assert answer.status_code == 200, answer.text
    return dict(answer.json())


def reminder(client: TestClient, identifier: int) -> dict[str, Any]:
    rows = post(client, "reminders.list", include_done=True)["reminders"]
    return next(dict(r) for r in rows if r["id"] == identifier)


def fire(client: TestClient, at: datetime) -> int:
    return planner.fire_due_reminders(agent.current().ctx, at)


def test_reminders_from_before_the_update_stay_done_and_never_ring_again(tmp_path: Path) -> None:
    db = Database(tmp_path / "old.sqlite")
    migrations = planner.planner_module.migrations
    assert migrations[-1].id == "planner_todo_001"
    db.migrate(migrations[:-1])
    ahead = (datetime.now() + timedelta(days=3)).strftime(STAMP)
    with db.transaction() as tx:
        tx.execute(
            "INSERT INTO tasks (title, notes, status, due, thread, source, created)"
            " VALUES ('Late', 'Bring the badge', 'todo', '2020-01-02', 7, 'user', '2020-01-01')"
        )
        for title, due, repeat, fired in (
            ("Rang", "2020-01-02T09:00", "none", 1),
            ("Ahead", ahead, "none", 0),
            ("Weekly", ahead, "week", 0),
        ):
            tx.execute(
                "INSERT INTO reminders (title, due_at, repeat, source, fired, task)"
                " VALUES (?, ?, ?, 'user', ?, 1)",
                (title, due, repeat, fired),
            )
    before = [dict(r) for r in db.fetch_all("SELECT * FROM reminders ORDER BY id")]
    db.migrate(migrations)
    after = [dict(r) for r in db.fetch_all("SELECT * FROM reminders ORDER BY id")]
    assert [{k: a[k] for k in b} for a, b in zip(after, before, strict=True)] == before
    assert [bool(r["completed"]) for r in after] == [True, False, False]
    # Kept as the same moment, in the clock the app compares with.
    moment = datetime.fromisoformat(after[0]["completed"]).astimezone().strftime(STAMP)
    assert moment == "2020-01-02T09:00"
    assert db.fetch_all("SELECT notes, due, thread FROM tasks")[0]["notes"] == "Bring the badge"
    db.migrate(migrations)
    db.close()


def test_a_reminder_that_went_off_stays_until_it_is_ticked(client: TestClient) -> None:
    now = datetime.now()
    made = post(client, "reminders.save", title="Call Meera", when="2099-01-01T09:00")["id"]
    assert fire(client, datetime(2099, 1, 1, 9, 1)) == 1
    shown = reminder(client, made)
    assert shown["fired"] and shown["rang"] == "2099-01-01T09:00" and not shown["completed"]
    assert fire(client, datetime(2099, 1, 2)) == 0
    post(client, "todos.done", kind="reminder", id=made)
    assert reminder(client, made)["completed"]
    assert post(client, "reminders.list")["reminders"] == []
    # Taken back, one whose time has passed is open again and doesn't ring twice.
    late = (now - timedelta(hours=1)).strftime(STAMP)
    post(client, "todos.save", kind="reminder", id=made, due="2099-01-01")
    db = planner_db()
    with db.transaction() as tx:
        tx.execute("UPDATE reminders SET due_at = ?, fired = 1, completed = 'x'", (late,))
    post(client, "todos.done", kind="reminder", id=made, done=False)
    shown = reminder(client, made)
    assert not shown["completed"] and shown["fired"]


def planner_db() -> Database:
    return agent.current().ctx.bus.db


def test_a_repeating_reminder_ticked_twice_for_one_day_skips_none(client: TestClient) -> None:
    made = post(client, "reminders.save", title="Water", when="2099-01-01T09:00", repeat="day")[
        "id"
    ]
    assert fire(client, datetime(2099, 1, 3, 10, 0)) == 1
    shown = reminder(client, made)
    # Only the last time it went off shows, however many were missed.
    assert (shown["rang"], shown["when"]) == ("2099-01-03T09:00", "2099-01-04T09:00")
    for _ in range(2):
        post(client, "todos.done", kind="reminder", id=made, when="2099-01-03T09:00")
    shown = reminder(client, made)
    assert (shown["rang"], shown["when"]) == (None, "2099-01-04T09:00")
    for _ in range(2):
        post(client, "todos.done", kind="reminder", id=made, when="2099-01-04T09:00")
    assert reminder(client, made)["when"] == "2099-01-05T09:00"
    post(client, "todos.done", kind="reminder", id=made, when="2099-01-04T09:00", done=False)
    assert reminder(client, made)["when"] == "2099-01-04T09:00"


def test_a_tick_from_a_list_a_moment_old_keeps_what_an_agent_changed(client: TestClient) -> None:
    made = post(client, "tasks.save", title="Send the list", notes="From Jin")["id"]
    planner.change_task(
        agent.current().ctx, made, {"title": "Send the risk list", "due": "2099-02-01"}
    )
    post(client, "todos.done", kind="task", id=made)
    task = post(client, "tasks.list", include_done=True)["tasks"][0]
    assert (task["title"], task["due"], task["notes"]) == (
        "Send the risk list", "2099-02-01", "From Jin",
    )  # fmt: skip
    assert task["status"] == "done" and task["completed"]
    refused = client.post("/api/commands/todos.save", json={"id": made, "title": None})
    assert refused.status_code == 422


def test_changing_a_time_keeps_the_rule_and_the_rule_keeps_the_time(client: TestClient) -> None:
    made = post(
        client, "reminders.save", title="Plan", when="2099-01-05T09:00", repeat="week", days=[0]
    )["id"]
    post(client, "todos.save", kind="reminder", id=made, time="10:00")
    shown = reminder(client, made)
    assert (shown["when"], shown["repeat"], shown["days"]) == ("2099-01-05T10:00", "week", [0])
    post(client, "todos.save", kind="reminder", id=made, until="2099-03-01")
    shown = reminder(client, made)
    assert (shown["when"], shown["days"], shown["until"]) == ("2099-01-05T10:00", [0], "2099-03-01")


def test_a_task_and_its_reminder_are_one_to_do(client: TestClient) -> None:
    task = post(client, "tasks.save", title="Ship", due="2099-01-02")["id"]
    linked = post(client, "reminders.save", title="Ship", when="2099-01-01T09:00", task=task)["id"]
    assert fire(client, datetime(2099, 1, 1, 9, 0)) == 1
    # It rang, and the task is what's left to tick.
    assert reminder(client, linked)["completed"]
    post(client, "tasks.remove", id=task)
    assert post(client, "reminders.list", include_done=True)["reminders"] == []


def test_people_pin_by_name_and_a_room_that_is_gone_is_left_out(client: TestClient) -> None:
    db = planner_db()
    with db.transaction() as tx:
        for identifier, name in ((1, "plm-core"), (2, "old room")):
            tx.execute(
                "INSERT INTO chat_rooms (id, source, source_room_id, name, kind, created)"
                " VALUES (?, 'x', ?, ?, 'group', '2030-01-01')",
                (identifier, str(identifier), name),
            )
    post(client, "todos.pin", room=1)
    post(client, "todos.pin", person="Jin  Park")
    post(client, "todos.pin", person="jin park")
    post(client, "todos.pin", room=2)
    found = post(client, "todos.pins")["pins"]
    assert [p["name"] for p in found] == ["plm-core", "Jin Park", "old room"]
    # Undo of an unpin puts it back in its place.
    post(client, "todos.pin", room=1, pinned=False)
    post(client, "todos.pin", room=1, created=found[0]["created"])
    with db.transaction() as tx:
        tx.execute("DELETE FROM chat_rooms WHERE id = 2")
    assert [p["name"] for p in post(client, "todos.pins")["pins"]] == ["plm-core", "Jin Park"]
    assert client.post("/api/commands/todos.pin", json={"room": 99}).status_code == 404
    assert client.post("/api/commands/todos.pin", json={}).status_code == 422


def test_moving_a_ticked_reminder_opens_it_again(client: TestClient) -> None:
    made = post(client, "reminders.save", title="Call", when="2099-01-01T09:00")["id"]
    post(client, "todos.done", kind="reminder", id=made)
    post(client, "todos.save", kind="reminder", id=made, due="2099-01-02")
    shown = reminder(client, made)
    assert not shown["completed"] and not shown["fired"]


def test_a_to_do_gets_a_time_and_loses_it_and_stays_the_same_to_do(client: TestClient) -> None:
    made = post(
        client, "todos.save", title="Visit", notes="Safety shoes", due="2099-01-05", asked_by="Ravi"
    )
    assert made["kind"] == "task"
    timed = post(client, "todos.save", **made, time="17:00", early_minutes=60)
    assert timed["kind"] == "reminder" and post(client, "tasks.list")["tasks"] == []
    shown = reminder(client, timed["id"])
    assert (shown["title"], shown["notes"], shown["when"], shown["asked_by"]) == (
        "Visit", "Safety shoes", "2099-01-05T17:00", "Ravi",
    )  # fmt: skip
    post(client, "todos.save", **timed, repeat="day", days=[0, 1])
    shown = reminder(client, timed["id"])
    assert (shown["repeat"], shown["days"], shown["early_minutes"]) == ("day", [0, 1], 60)
    # Only the day moves; the time, the rule and the note stay.
    post(client, "todos.save", **timed, due="2099-01-06")
    shown = reminder(client, timed["id"])
    assert (shown["when"], shown["days"]) == ("2099-01-06T17:00", [0, 1])
    back = post(client, "todos.save", **timed, time=None, repeat="none")
    task = post(client, "tasks.list")["tasks"][0]
    assert back == {"kind": "task", "id": task["id"]}
    assert (task["due"], task["notes"], task["asked_by"]) == ("2099-01-06", "Safety shoes", "Ravi")
    assert post(client, "reminders.list")["reminders"] == []
    refused = client.post("/api/commands/todos.save", json={**back, "repeat": "day"})
    assert refused.status_code == 422


def test_an_earlier_reminder_rings_once_before_its_time(client: TestClient) -> None:
    made = post(
        client, "todos.save", title="Call", due="2099-01-05", time="17:00", early_minutes=60
    )["id"]
    assert fire(client, datetime(2099, 1, 5, 15, 59)) == 0
    assert fire(client, datetime(2099, 1, 5, 16, 0)) == 1
    assert fire(client, datetime(2099, 1, 5, 17, 0)) == 0
    shown = reminder(client, made)
    assert shown["when"] == shown["rang"] == "2099-01-05T17:00" and not shown["completed"]
    weekly = post(
        client, "todos.save", title="Report", due="2099-01-05", time="10:00", early_minutes=60,
        repeat="week",
    )["id"]  # fmt: skip
    assert fire(client, datetime(2099, 1, 5, 9, 0)) == 1
    shown = reminder(client, weekly)
    assert (shown["rang"], shown["when"]) == ("2099-01-05T10:00", "2099-01-12T10:00")


def test_a_room_picked_by_hand_and_nothing_to_do_is_refused(client: TestClient) -> None:
    with planner_db().transaction() as tx:
        tx.execute(
            "INSERT INTO chat_rooms (id, source, source_room_id, name, kind, created)"
            " VALUES (1, 'x', '1', 'plm-core', 'group', '2030-01-01')"
        )
    made = post(client, "todos.save", title="Check", room=1)
    assert post(client, "tasks.list")["tasks"][0]["room_name"] == "plm-core"
    post(client, "todos.save", **made, room=None)
    assert post(client, "tasks.list")["tasks"][0]["room"] is None
    assert client.post("/api/commands/todos.save", json={"due": "2099-01-01"}).status_code == 422
    answer = client.post("/api/commands/todos.save", json={"title": "x", "room": 9})
    assert answer.status_code == 404


def rooms(*names: str) -> None:
    with planner_db().transaction() as tx:
        for name in names:
            tx.execute(
                "INSERT INTO chat_rooms (source, source_room_id, name, kind, created)"
                " VALUES ('x', ?, ?, 'group', '2030-01-01')",
                (name, name),
            )


def test_posty_sets_every_part_in_one_call_and_says_what_it_set(
    client: TestClient, script: Script
) -> None:
    rooms("plm-core", "pilot-planning")
    item = {
        "title": "Send the report", "when": "2099-01-05T10:00", "repeat": "week",
        "remind_before_minutes": 60, "notes": "Use the new sheet", "asked_by": "Jin",
        "room": "PLM-Core",
    }  # fmt: skip
    said = use_tool(client, script, ToolCall("c1", "create_reminders", {"reminders": [item]}))
    assert "2099-01-05T10:00: Send the report, every week, reminds 60 minutes before" in said
    row = post(client, "reminders.list")["reminders"][0]
    assert (row["room_name"], row["asked_by"], row["notes"], row["early_minutes"]) == (
        "plm-core", "Jin", "Use the new sheet", 60,
    )  # fmt: skip
    fire(client, datetime(2099, 1, 5, 9, 0))
    change = {"reminder_id": row["id"], "done": True}
    use_tool(client, script, ToolCall("c2", "update_reminders", {"changes": [change]}))
    # The person ticking the same one from a list a moment old changes nothing more.
    post(client, "todos.done", kind="reminder", id=row["id"], when="2099-01-05T10:00")
    row = reminder(client, row["id"])
    assert (row["rang"], row["when"]) == (None, "2099-01-12T10:00")
    bad = use_tool(
        client,
        script,
        ToolCall("c3", "create_tasks", {"tasks": [{"title": "x", "room": "nowhere"}]}),
    )
    assert "No room fits" in bad and "plm-core" in bad
    assert post(client, "tasks.list")["tasks"] == []


def test_posty_answers_for_one_room_or_person_and_pins_when_asked(
    client: TestClient, script: Script
) -> None:
    rooms("plm-core", "pilot-planning")
    use_tool(
        client,
        script,
        ToolCall(
            "c1",
            "create_tasks",
            {"tasks": [
                {"title": "Risk list", "room": "plm-core", "asked_by": "Jin Park"},
                {"title": "Budget", "asked_by": "Ravi Shankar"},
            ]},
        ),
    )  # fmt: skip
    post(client, "todos.save", title="Call", due="2099-01-05", time="09:00", asked_by="Jin Park")
    said = use_tool(client, script, ToolCall("c2", "list_tasks", {"of": "nobody"}))
    assert "No room or person fits" in said and "Ravi Shankar" in said
    said = use_tool(client, script, ToolCall("c3", "list_tasks", {"of": "plm core"}))
    assert "Risk list" in said and "Budget" not in said and "Call" not in said
    said = use_tool(client, script, ToolCall("c4", "list_tasks", {"of": "jin"}))
    assert "Risk list" in said and "Call at 2099-01-05T09:00" in said and "Budget" not in said
    said = use_tool(client, script, ToolCall("c5", "pin_todos", {"name": "Ravi"}))
    assert "Pinned Ravi Shankar" in said
    assert [p["name"] for p in post(client, "todos.pins")["pins"]] == ["Ravi Shankar"]
    said = use_tool(client, script, ToolCall("c6", "list_tasks", {}))
    assert "Pinned: Ravi Shankar" in said
    use_tool(client, script, ToolCall("c7", "pin_todos", {"name": "Ravi", "pinned": False}))
    assert post(client, "todos.pins")["pins"] == []


def test_a_to_do_shows_what_was_asked_and_comes_back_whole(client: TestClient) -> None:
    rooms("plm-core")
    with planner_db().transaction() as tx:
        tx.execute(
            "INSERT INTO chat_messages (id, source, source_message_id, room, version, sender_id,"
            " sender_name, from_me, sent_at, received_at, text, format, kind)"
            " VALUES (7, 'x', 'm7', 1, '1', 'jin', 'Jin Park', 0, '2030-01-02T09:00:00+00:00',"
            " '2030-01-02', 'Can you send the\nrisk list?', 'text', 'text')"
        )
    came = {"room": 1, "room_message": 7, "asked_by": "Jin Park", "notes": "n", "due": "2099-01-05"}
    for time in (None, "10:00"):
        made = post(client, "todos.save", title="Send it", time=time, **came)
        name = f"{made['kind']}s"
        row = post(client, f"{name}.list")[name][0]
        assert (row["asked_text"], row["asked_at"], row["room_message"], row["asked_by"]) == (
            "Can you send the risk list?", "2030-01-02T09:00:00+00:00", 7, "Jin Park",
        )  # fmt: skip
        post(client, f"{name}.remove", id=made["id"])


def test_kept_open_after_it_looked_done_it_does_not_ring_again(client: TestClient) -> None:
    due = datetime.now() - timedelta(minutes=5)
    made = post(client, "reminders.save", title="Call Omar", when=due.strftime(STAMP))["id"]
    fire(client, datetime.now())
    planner.change_reminder(agent.current().ctx, made, {"looks_done": "Omar called"})
    post(client, "todos.save", kind="reminder", id=made, proposed=False)
    kept = reminder(client, made)
    assert (kept["looks_done"], kept["completed"], kept["fired"]) == (None, None, True)
    assert fire(client, datetime.now()) == 0
