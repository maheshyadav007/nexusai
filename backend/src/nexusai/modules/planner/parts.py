"""What a task holds besides its title and date: who does it, its steps, people, files and the
messages written for it (HAND_IT_OVER_PLAN, part B). Read and kept here; work.py has the commands."""

import json
from collections import defaultdict
from datetime import UTC, datetime
from typing import Any

from nexusai.contracts.agent import WaitFor
from nexusai.contracts.planner import TaskFile, TaskMessage, TaskPerson, TaskStage, WorkStep
from nexusai.kernel.database import Database, Migration
from nexusai.modules.messages.source import room_name

MIGRATION = Migration(
    "task_parts_001",
    # Every task from before keeps what it says: done by the person, with nothing else in it.
    """
ALTER TABLE tasks ADD COLUMN done_by TEXT NOT NULL DEFAULT 'me';
ALTER TABLE tasks ADD COLUMN done_when TEXT NOT NULL DEFAULT '';
ALTER TABLE tasks ADD COLUMN sending TEXT NOT NULL DEFAULT 'ask';
ALTER TABLE tasks ADD COLUMN chat TEXT;
ALTER TABLE tasks ADD COLUMN set_up_in TEXT;
ALTER TABLE tasks ADD COLUMN started TEXT;
ALTER TABLE tasks ADD COLUMN nudge_at TEXT;
ALTER TABLE tasks ADD COLUMN result TEXT NOT NULL DEFAULT '';
ALTER TABLE tasks ADD COLUMN needs TEXT NOT NULL DEFAULT '';
CREATE INDEX tasks_chat ON tasks (chat);
CREATE INDEX tasks_set_up_in ON tasks (set_up_in);
CREATE TABLE task_people (
  id INTEGER PRIMARY KEY AUTOINCREMENT, task INTEGER NOT NULL, name TEXT NOT NULL,
  address TEXT NOT NULL DEFAULT '', room INTEGER);
CREATE INDEX task_people_task ON task_people (task);
CREATE TABLE task_steps (
  id INTEGER PRIMARY KEY AUTOINCREMENT, task INTEGER NOT NULL, position INTEGER NOT NULL,
  text TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'pending', person INTEGER,
  result TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT '', at TEXT, by TEXT,
  waits_for TEXT, waits_text TEXT NOT NULL DEFAULT '');
CREATE INDEX task_steps_task ON task_steps (task, position);
CREATE TABLE task_files (
  id INTEGER PRIMARY KEY AUTOINCREMENT, task INTEGER NOT NULL, key TEXT NOT NULL, name TEXT NOT NULL);
CREATE INDEX task_files_task ON task_files (task);
CREATE TABLE task_messages (
  id INTEGER PRIMARY KEY AUTOINCREMENT, task INTEGER, step INTEGER, people TEXT NOT NULL DEFAULT '[]', session TEXT,
  tool_call TEXT, kind TEXT NOT NULL, to_name TEXT NOT NULL, to_json TEXT NOT NULL DEFAULT '[]',
  cc_json TEXT NOT NULL DEFAULT '[]', room INTEGER, reply_to TEXT, thread INTEGER, draft INTEGER,
  subject TEXT NOT NULL DEFAULT '', text TEXT NOT NULL, state TEXT NOT NULL, note TEXT NOT NULL DEFAULT '',
  reminder INTEGER NOT NULL DEFAULT 0, sent_ref TEXT, created TEXT NOT NULL, sent TEXT);
CREATE INDEX task_messages_task ON task_messages (task);
CREATE INDEX task_messages_session ON task_messages (session, state);
CREATE INDEX task_messages_ref ON task_messages (sent_ref) WHERE sent_ref IS NOT NULL;
CREATE UNIQUE INDEX task_messages_call ON task_messages (session, tool_call) WHERE tool_call IS NOT NULL;
CREATE TABLE task_answers (
  id INTEGER PRIMARY KEY AUTOINCREMENT, task INTEGER NOT NULL, person INTEGER, step INTEGER,
  kind TEXT NOT NULL, ref TEXT NOT NULL, thread INTEGER, at TEXT NOT NULL, seen INTEGER,
  UNIQUE (task, kind, ref));
CREATE TABLE removed_tasks (id INTEGER PRIMARY KEY, body TEXT NOT NULL, removed TEXT NOT NULL);
""",
)
START_MIGRATION = Migration(
    "task_start_001",
    # When Posty begins. Every task from before has none: it began with Start.
    "ALTER TABLE tasks ADD COLUMN start_at TEXT;",
)
HANDED_MIGRATION = Migration(
    "tasks_handed_001",
    "ALTER TABLE tasks ADD COLUMN handed TEXT NOT NULL DEFAULT '';",
)
ASKS_MIGRATION = Migration(
    "task_asks_first_001",
    # Begun with no Start pressed where the person is asked before each change: it keeps asking.
    "ALTER TABLE tasks ADD COLUMN asks_first INTEGER NOT NULL DEFAULT 0;",
)
CLOSED = ("done", "stopped")
OPEN = "status NOT IN ('done', 'stopped')"
# The tables that hold a task's parts, each row by its task.
PARTS = ("task_people", "task_steps", "task_files", "task_messages", "task_answers", "reminders")
# How long a removed task can be put back.
REMOVED_KEPT_DAYS = 30


def now() -> str:
    return datetime.now(UTC).isoformat()


def is_open(status: str) -> bool:
    return status not in CLOSED


def holds_work(db: Database, task: int) -> bool:
    """Whether it's more than a line on a list, so turning it into a reminder would lose something."""
    return bool(
        db.fetch_all(
            "SELECT 1 FROM tasks WHERE id = ? AND (done_by = 'posty' OR started IS NOT NULL)"
            " UNION ALL SELECT 1 FROM task_steps WHERE task = ?"
            " UNION ALL SELECT 1 FROM task_people WHERE task = ?"
            " UNION ALL SELECT 1 FROM task_files WHERE task = ? LIMIT 1",
            (task,) * 4,
        )
    )


def _of(db: Database, table: str, tasks: list[int], order: str) -> dict[int, list[Any]]:
    found: dict[int, list[Any]] = defaultdict(list)
    for row in db.fetch_all(
        f"SELECT * FROM {table} WHERE task IN (SELECT value FROM json_each(?)) ORDER BY {order}",  # noqa: S608
        (json.dumps(tasks),),
    ):
        found[row["task"]].append(row)
    return found


def message(row: Any) -> TaskMessage:
    return TaskMessage(
        **{
            name: row[name]
            for name in (
                "id", "task", "step", "kind", "to_name", "room", "subject", "text",
                "state", "note", "created", "sent",
            )
        },
        people=json.loads(row["people"]),
        to=json.loads(row["to_json"]),
        cc=json.loads(row["cc_json"]),
        reminder=bool(row["reminder"]),
    )  # fmt: skip


def step(row: Any) -> WorkStep:
    return WorkStep(
        **{
            name: row[name]
            for name in ("id", "text", "state", "person", "result", "source", "at", "waits_text")
        },
        waits_for=WaitFor.model_validate_json(row["waits_for"]) if row["waits_for"] else None,
    )


def waiting_for(
    people: list[Any], steps: list[Any], messages: list[Any], answers: list[Any]
) -> set[int]:
    """The people who were written to and still owe the task something: a step that needs them is
    open, or, with no step of their own, they haven't answered. Someone whose step was taken out is
    let off: what they were asked isn't needed any more."""
    found = set()
    held = {None, *(s["id"] for s in steps)}
    for person in people:
        sent = [
            m["sent"]
            for m in messages
            if m["sent"] and m["step"] in held and person["id"] in json.loads(m["people"])
        ]
        theirs = [s for s in steps if s["person"] == person["id"]]
        answered = sent and any(
            a["person"] == person["id"] and a["at"] >= max(sent) for a in answers
        )
        if sent and (any(s["state"] != "done" for s in theirs) if theirs else not answered):
            found.add(person["id"])
    return found


def details(db: Database, tasks: list[Any]) -> dict[int, dict[str, Any]]:
    """Each task's parts, read together for a whole list."""
    ids = [int(row["id"]) for row in tasks]
    people = _of(db, "task_people", ids, "id")
    steps = _of(db, "task_steps", ids, "position, id")
    files = _of(db, "task_files", ids, "id")
    messages = _of(db, "task_messages", ids, "id")
    answers = _of(db, "task_answers", ids, "id")
    found: dict[int, dict[str, Any]] = {}
    for row in tasks:
        task = int(row["id"])
        quiet = waiting_for(people[task], steps[task], messages[task], answers[task])
        ready = sum(m["state"] in {"ready", "failed", "held"} for m in messages[task])
        found[task] = {
            "people": [
                TaskPerson(
                    id=p["id"],
                    name=p["name"],
                    address=p["address"],
                    room=p["room"],
                    room_name=room_name(db, p["room"]),
                    answered=any(
                        a["person"] == p["id"]
                        and all(
                            m["sent"] <= a["at"]
                            for m in messages[task]
                            if m["sent"] and p["id"] in json.loads(m["people"])
                        )
                        for a in answers[task]
                    ),
                )
                for p in people[task]
            ],
            "steps": [step(s) for s in steps[task]],
            "files": [TaskFile(id=f["id"], key=f["key"], name=f["name"]) for f in files[task]],
            "messages": [message(m) for m in messages[task] if m["state"] != "dropped"],
            "ready": ready,
            "waiting": len(quiet),
            "stage": _stage(row, ready, len(quiet), steps[task]),
        }
    return found


def _stage(row: Any, ready: int, waiting: int, steps: list[Any]) -> TaskStage | None:
    if row["done_by"] != "posty" or not is_open(row["status"]):
        return None
    if row["start_at"]:
        return "planned"
    if ready or row["needs"]:
        return "waiting_you"
    current = next((s for s in steps if s["state"] != "done"), None)
    if waiting or row["handed"] or (current is not None and current["waits_for"]):
        return "waiting_others"
    return "working"


# Removing and putting back


def set_aside(work: Any, task: int) -> None:
    """Keeps a task that's being removed, with all it holds, so Undo brings back the same one."""
    row = work.tx.execute("SELECT * FROM tasks WHERE id = ?", (task,)).fetchone()
    if row is None:
        return
    body = {"tasks": [dict(row)]}
    for table in PARTS:
        body[table] = [
            dict(part)
            for part in work.tx.execute(f"SELECT * FROM {table} WHERE task = ?", (task,)).fetchall()  # noqa: S608
        ]
        if table != "reminders":
            work.tx.execute(f"DELETE FROM {table} WHERE task = ?", (task,))  # noqa: S608
    work.tx.execute(
        "INSERT OR REPLACE INTO removed_tasks (id, body, removed) VALUES (?, ?, ?)",
        (task, json.dumps(body), now()),
    )
    work.tx.execute(
        "DELETE FROM removed_tasks WHERE julianday('now') - julianday(removed) > ?",
        (REMOVED_KEPT_DAYS,),
    )


def put_back(work: Any, task: int, trace_id: str) -> bool:
    """The removed task as it was, with its own number, so what points to it works again."""
    row = work.tx.execute("SELECT body FROM removed_tasks WHERE id = ?", (task,)).fetchone()
    if row is None:
        return False
    body = json.loads(row["body"])
    for table, rows in body.items():
        for part in rows:
            work.tx.execute(
                f"INSERT INTO {table} ({', '.join(part)}) VALUES ({', '.join('?' * len(part))})",  # noqa: S608
                tuple(part.values()),
            )
    work.tx.execute("DELETE FROM removed_tasks WHERE id = ?", (task,))
    work.emit("tasks.changed", {"id": task}, source="planner", trace_id=trace_id)
    if body["reminders"]:
        work.emit("reminders.changed", {}, source="planner", trace_id=trace_id)
    return True
