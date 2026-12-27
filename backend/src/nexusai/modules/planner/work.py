"""Setting a task up, working through its steps, and who does it: the person or Posty
(HAND_IT_OVER_PLAN, part B). A task is always the person's own. Handing it over or back keeps every
step, result and message, and only says so in an event, which the agents act on."""

import json
from pathlib import Path
from typing import Any

from nexusai.contracts.agent import WaitFor
from nexusai.contracts.events import AppEvent
from nexusai.contracts.planner import (
    ChangeStep,
    DoneBy,
    GetTask,
    HandTask,
    ListSetUp,
    PlannerDone,
    PlanTask,
    StepState,
    Task,
    TaskAction,
    TaskList,
    TaskPersonInput,
    WorkStepInput,
)
from nexusai.kernel.database import Database
from nexusai.kernel.module import CommandError, Context, Module
from nexusai.modules.mail.source import own_addresses
from nexusai.modules.messages.source import room_name
from nexusai.modules.planner import module as planner
from nexusai.modules.planner import parts

work_module = Module(
    name="tasks", migrations=[parts.MIGRATION, parts.START_MIGRATION, parts.ASKS_MIGRATION]
)
MOST_STEPS = 20


# Reading


def _tasks(ctx: Context, rows: list[Any]) -> list[Task]:
    own = own_addresses(ctx.config)
    held = parts.details(ctx.bus.db, rows)
    return [planner._task(ctx.bus.db, row, own, held) for row in rows]


def find(ctx: Context, task: int) -> Task | None:
    rows = ctx.bus.db.fetch_all("SELECT * FROM tasks WHERE id = ?", (task,))
    return _tasks(ctx, rows)[0] if rows else None


def get(ctx: Context, task: int) -> Task:
    found = find(ctx, task)
    if found is None:
        raise CommandError("todo.not_found", "That task no longer exists.", 404)
    return found


def of_chat(db: Database, session: str) -> int | None:
    """The task Posty works on in this chat, however it stands."""
    rows = db.fetch_all("SELECT id FROM tasks WHERE chat = ? ORDER BY id DESC LIMIT 1", (session,))
    return int(rows[0]["id"]) if rows else None


def by_posty(ctx: Context) -> list[Task]:
    """The open ones Posty is doing."""
    return _tasks(
        ctx,
        ctx.bus.db.fetch_all(
            f"SELECT * FROM tasks WHERE done_by = 'posty' AND proposed = 0 AND {parts.OPEN} ORDER BY id"  # noqa: S608
        ),
    )


@work_module.query("tasks.get")
def get_task(query: GetTask, ctx: Context) -> Task:
    return get(ctx, query.id)


@work_module.query("tasks.setUp")
def set_up_here(query: ListSetUp, ctx: Context) -> TaskList:
    return TaskList(
        tasks=_tasks(
            ctx,
            ctx.bus.db.fetch_all(
                "SELECT * FROM tasks WHERE set_up_in = ? OR chat = ? ORDER BY id",
                (query.session, query.session),
            ),
        )
    )


# Setting up and changing


def key_of(name: str) -> str:
    return planner.person_key(name)


def who_is(people: list[Any], name: str) -> Any | None:
    """One of a task's people, by their whole name, their address, or a part of the name only one
    of them has."""
    wanted = key_of(name)
    same = [p for p in people if wanted in {key_of(p["name"]), str(p["address"]).casefold()}]
    near = same or [
        p for p in people if wanted and set(wanted.split()) <= set(key_of(p["name"]).split())
    ]
    return near[0] if len(near) == 1 else None


def _set_people(tx: Any, task: int, wanted: list[TaskPersonInput]) -> None:
    held = tx.execute("SELECT * FROM task_people WHERE task = ? ORDER BY id", (task,)).fetchall()
    kept = set()
    for person in wanted:
        address = person.address.strip().lower()
        before = next(
            (
                p for p in held
                if p["id"] not in kept
                and (key_of(p["name"]) == key_of(person.name) or (address and p["address"] == address))
            ),
            None,
        )  # fmt: skip
        values = (" ".join(person.name.split()), address, person.room)
        if before is not None:
            kept.add(before["id"])
            tx.execute(
                "UPDATE task_people SET name = ?, address = ?, room = ? WHERE id = ?",
                (*values, before["id"]),
            )
        else:
            tx.execute(
                "INSERT INTO task_people (name, address, room, task) VALUES (?, ?, ?, ?)",
                (*values, task),
            )
    for person in held:
        # Someone who was written to stays: what went out to them is part of the task.
        if person["id"] not in kept:
            tx.execute(
                "DELETE FROM task_people WHERE id = ? AND NOT EXISTS"
                " (SELECT 1 FROM task_messages m, json_each(m.people) p"
                " WHERE p.value = ? AND m.sent IS NOT NULL)",
                (person["id"], person["id"]),
            )
            tx.execute(
                "UPDATE task_messages SET state = 'dropped' WHERE state IN ('ready', 'held', 'failed')"
                " AND EXISTS (SELECT 1 FROM json_each(people) WHERE value = ?)",
                (person["id"],),
            )


def _set_steps(tx: Any, task: int, wanted: list[WorkStepInput]) -> None:
    held = tx.execute(
        "SELECT * FROM task_steps WHERE task = ? ORDER BY position, id", (task,)
    ).fetchall()
    people = tx.execute("SELECT * FROM task_people WHERE task = ?", (task,)).fetchall()
    kept: list[int] = []
    order: list[int] = []
    for item in wanted:
        text = " ".join(item.text.split())
        person = who_is(people, item.person) if item.person.strip() else None
        before = next(
            (
                s for s in held
                if s["id"] not in kept
                and (s["id"] == item.id or (item.id is None and key_of(s["text"]) == key_of(text)))
            ),
            None,
        )  # fmt: skip
        waits = item.waits_for.model_dump_json(exclude_defaults=True) if item.waits_for else None
        if before is None:
            made = tx.execute(
                "INSERT INTO task_steps (task, position, text, person, waits_for, waits_text)"
                " VALUES (?, 0, ?, ?, ?, ?)",
                (task, text, person["id"] if person else None, waits, item.waits_text),
            ).lastrowid
            order.append(int(made or 0))
            continue
        kept.append(before["id"])
        order.append(before["id"])
        if before["state"] != "done":
            tx.execute(
                "UPDATE task_steps SET text = ?, person = COALESCE(?, person),"
                " waits_for = COALESCE(?, waits_for),"
                " waits_text = CASE WHEN ? IS NULL THEN waits_text ELSE ? END WHERE id = ?",
                (text, person["id"] if person else None, waits, waits, item.waits_text, before["id"]),
            )  # fmt: skip
    # What's done stays, whether or not it was named again.
    done = [s["id"] for s in held if s["id"] not in kept and s["state"] == "done"]
    for row in held:
        if row["id"] not in kept and row["state"] != "done":
            _drop_step(tx, row["id"])
    for position, step in enumerate([*done, *order], 1):
        tx.execute("UPDATE task_steps SET position = ? WHERE id = ?", (position, step))


def _drop_step(tx: Any, step: int) -> None:
    """Out, with its unsent message. Whoever only that step was for goes too, or Posty would still
    write to them; someone already written to stays."""
    held = tx.execute("SELECT person FROM task_steps WHERE id = ?", (step,)).fetchone()
    tx.execute("DELETE FROM task_steps WHERE id = ?", (step,))
    tx.execute(
        "UPDATE task_messages SET state = 'dropped' WHERE step = ?"
        " AND state IN ('ready', 'held', 'failed')",
        (step,),
    )
    if held is not None and held["person"] is not None:
        tx.execute(
            "DELETE FROM task_people WHERE id = ?"
            " AND NOT EXISTS (SELECT 1 FROM task_steps WHERE person = task_people.id)"
            " AND NOT EXISTS (SELECT 1 FROM task_messages m, json_each(m.people) p"
            " WHERE p.value = task_people.id AND m.sent IS NOT NULL)",
            (held["person"],),
        )


@work_module.command("tasks.plan")
def plan_task(command: PlanTask, ctx: Context) -> PlannerDone:
    """Sets a task up, or changes one, also while it runs. Nothing starts here."""
    db = ctx.bus.db
    sent = command.model_dump(exclude_unset=True, exclude={"id"})
    with db.serialized():
        _check(ctx, command)
        if command.id is None:
            by = "user" if ctx.actor == "person" else "agent"
            task = planner.add_task(
                ctx, str(command.title), command.due, command.thread, by, command.proposed,
                command.notes or "", command.matter,
            )  # fmt: skip
        else:
            task = command.id
            values: dict[str, Any] = {
                name: sent[name]
                for name in ("title", "notes", "due")
                if name in sent and (sent[name] is not None or name == "due")
            }
            if values:
                planner.change_task(ctx, task, values)
        own = {
            name: sent[name]
            for name in ("done_when", "sending", "nudge_at", "start_at", "set_up_in", "matter")
            if name in sent and (sent[name] is not None or name in {"nudge_at", "start_at"})
        }
        with ctx.bus.unit_of_work() as work:
            if own:
                work.tx.execute(
                    f"UPDATE tasks SET {', '.join(f'{name} = ?' for name in own)} WHERE id = ?",  # noqa: S608
                    (*own.values(), task),
                )
            if command.people is not None:
                _set_people(work.tx, task, command.people)
            if command.steps is not None:
                _set_steps(work.tx, task, command.steps)
            if command.files is not None:
                work.tx.execute("DELETE FROM task_files WHERE task = ?", (task,))
                for file in {f.key: f for f in command.files}.values():
                    work.tx.execute(
                        "INSERT INTO task_files (task, key, name) VALUES (?, ?, ?)",
                        (task, file.key, file.name),
                    )
            _changed(ctx, work, task)
            _edited(ctx, work, task)
    return PlannerDone(id=task)


def _check(ctx: Context, command: PlanTask) -> None:
    """Whatever can't be saved is refused before anything is."""
    db = ctx.bus.db
    if command.id is None and not command.title:
        raise CommandError("todo.title", "Write what needs doing.", 422)
    if command.id is not None and not db.fetch_all(
        "SELECT 1 FROM tasks WHERE id = ?", (command.id,)
    ):
        raise CommandError("todo.not_found", "That task no longer exists.", 404)
    for when in (command.nudge_at, command.start_at):
        if when is not None:
            planner.when_of(when)
    planner.due_of(command.due)
    for person in command.people or []:
        if person.room is not None and room_name(db, person.room) is None:
            raise CommandError("todo.room", "That room no longer exists.", 404)
    people = (
        [{"id": 0, "name": p.name, "address": p.address} for p in command.people]
        if command.people is not None
        else [
            dict(r) for r in db.fetch_all("SELECT * FROM task_people WHERE task = ?", (command.id,))
        ]
    )
    for step in command.steps or []:
        if step.person.strip() and who_is(people, step.person) is None:
            names = ", ".join(str(p["name"]) for p in people) or "nobody yet"
            raise CommandError(
                "task.person", f"{step.person} isn't one of the task's people: {names}.", 422
            )


def _changed(ctx: Context, work: Any, task: int) -> None:
    work.tx.execute("UPDATE tasks SET updated = ? WHERE id = ?", (parts.now(), task))
    work.emit("tasks.changed", {"id": task}, source="planner", trace_id=ctx.trace_id)


def _edited(ctx: Context, work: Any, task: int) -> None:
    """The person changed something Posty is working from."""
    work.emit("task.edited", {"id": task, "by": ctx.actor}, source="planner", trace_id=ctx.trace_id)


# Steps


@work_module.command("tasks.step")
def change_step(command: ChangeStep, ctx: Context) -> PlannerDone:
    with ctx.bus.unit_of_work() as work:
        if work.tx.execute("SELECT 1 FROM tasks WHERE id = ?", (command.task,)).fetchone() is None:
            raise CommandError("todo.not_found", "That task no longer exists.", 404)
        step = command.id
        if step is None:
            if not command.text:
                raise CommandError("task.step", "Write what the step does.", 422)
            count = work.tx.execute(
                "SELECT COUNT(*) AS n, COALESCE(MAX(position), 0) AS last FROM task_steps WHERE task = ?",
                (command.task,),
            ).fetchone()
            if count["n"] >= MOST_STEPS:
                raise CommandError("task.step", f"A task has {MOST_STEPS} steps at most.", 422)
            step = work.tx.execute(
                "INSERT INTO task_steps (task, position, text) VALUES (?, ?, ?)",
                (command.task, count["last"] + 1, " ".join(command.text.split())),
            ).lastrowid
        elif work.tx.execute(
            "SELECT 1 FROM task_steps WHERE id = ? AND task = ?", (step, command.task)
        ).fetchone() is None:  # fmt: skip
            raise CommandError("task.step", "That step no longer exists.", 404)
        elif command.remove:
            _drop_step(work.tx, step)
        elif command.text is not None:
            work.tx.execute(
                "UPDATE task_steps SET text = ? WHERE id = ?",
                (" ".join(command.text.split()), step),
            )
        done = True if command.result and command.done is None else command.done
        if done is not None:
            set_step(
                work.tx, int(step or 0), "done" if done else "pending", command.result, "", "me"
            )
        _changed(ctx, work, command.task)
        _edited(ctx, work, command.task)
    return PlannerDone(id=step)


def set_step(
    tx: Any, step: int, state: StepState, result: str | None, source: str, by: DoneBy
) -> None:
    """A step moves on. What came of it stays unless there's something new to say."""
    tx.execute(
        "UPDATE task_steps SET state = ?, at = CASE WHEN ? = 'done' THEN COALESCE(at, ?) END,"
        " by = CASE WHEN ? = 'done' THEN ? END, result = COALESCE(?, result),"
        " source = CASE WHEN ? = '' THEN source ELSE ? END WHERE id = ?",
        (state, state, parts.now(), state, by, result, source, source, step),
    )
    if state == "done":
        # Nothing more is needed from this step, so what wasn't sent for it no longer is.
        tx.execute(
            "UPDATE task_messages SET state = 'dropped', note = 'Its step was done.'"
            " WHERE step = ? AND state IN ('ready', 'held', 'failed')",
            (step,),
        )


def save_steps(ctx: Context, task: int, steps: list[dict[str, Any]]) -> None:
    """Posty's progress: each step by its id, or a new one by its text. What the person or an
    earlier run finished is never undone."""
    with ctx.bus.unit_of_work() as work:
        held = {
            s["id"]: s
            for s in work.tx.execute("SELECT * FROM task_steps WHERE task = ?", (task,)).fetchall()
        }
        last = max((s["position"] for s in held.values()), default=0)
        for item in steps:
            step = item.get("id")
            if step is None and len(held) < MOST_STEPS:
                last += 1
                step = work.tx.execute(
                    "INSERT INTO task_steps (task, position, text) VALUES (?, ?, ?)",
                    (task, last, item["text"]),
                ).lastrowid
            if step is None or (step in held and held[step]["state"] == "done"):
                continue
            set_step(
                work.tx, step, item["state"], item.get("result"), item.get("source", ""), "posty"
            )
        _changed(ctx, work, task)


def wait_at(ctx: Context, task: int, step: int, wait: WaitFor, words: str) -> None:
    """What a step waits for, known only now, so what was said about it no longer holds."""
    with ctx.bus.unit_of_work() as work:
        work.tx.execute(
            "UPDATE task_steps SET waits_for = ?, waits_text = ? WHERE id = ? AND task = ?",
            (wait.model_dump_json(exclude_defaults=True), words, step, task),
        )
        work.tx.execute("UPDATE tasks SET needs = '' WHERE id = ?", (task,))
        _changed(ctx, work, task)


def reopen(ctx: Context, task: int, steps: list[int]) -> None:
    """Steps that wait for someone once more. What came of them so far stays, and so does a step
    the person ticked themselves."""
    with ctx.bus.unit_of_work() as work:
        for step in steps:
            work.tx.execute(
                "UPDATE task_steps SET state = 'in_progress', at = NULL, by = NULL"
                " WHERE id = ? AND by = 'posty'",
                (step,),
            )
        _changed(ctx, work, task)


# Who does it


@work_module.command("tasks.hand")
def hand_task(command: HandTask, ctx: Context) -> PlannerDone:
    """Hands it over or back. Told twice, it happens once."""
    with ctx.bus.unit_of_work() as work:
        row = work.tx.execute("SELECT * FROM tasks WHERE id = ?", (command.id,)).fetchone()
        if row is None:
            raise CommandError("todo.not_found", "That task no longer exists.", 404)
        # Handed again while it needs the person, it goes on.
        if row["done_by"] == command.to and not (command.to == "posty" and row["needs"]):
            return PlannerDone(id=command.id)
        if not parts.is_open(row["status"]):
            raise CommandError("task.closed", "It's done. Open it again first.", 409)
        steps = work.tx.execute(
            "SELECT COUNT(*) AS n FROM task_steps WHERE task = ?", (command.id,)
        ).fetchone()["n"]
        if command.to == "posty" and (not steps or not row["done_when"]):
            raise CommandError(
                "task.not_set_up", "It needs its steps and when it's done first.", 409
            )
        work.tx.execute(
            "UPDATE tasks SET done_by = ?, needs = '', proposed = 0, started = CASE WHEN ? = 'posty'"
            " THEN COALESCE(started, ?) ELSE started END, status = CASE WHEN ? = 'posty' THEN"
            " 'in_progress' ELSE status END, updated = ? WHERE id = ?",
            (command.to, command.to, parts.now(), command.to, parts.now(), command.id),
        )
        work.emit(
            "tasks.changed",
            {
                "id": command.id,
                "by": ctx.actor,
                "changes": {"proposed": False, "done_by": command.to},
                "old": {"proposed": bool(row["proposed"]), "done_by": row["done_by"]},
                "thread": row["thread"],
            },
            source="planner",
            trace_id=ctx.trace_id,
        )
        work.emit(
            "task.handed",
            {"id": command.id, "to": command.to},
            source="planner",
            trace_id=ctx.trace_id,
        )
    return PlannerDone(id=command.id)


@work_module.command("tasks.restore")
def restore_task(command: TaskAction, ctx: Context) -> PlannerDone:
    """Undo of a removal: the same task, with its steps, people and messages."""
    with ctx.bus.unit_of_work() as work:
        if not parts.put_back(work, command.id, ctx.trace_id):
            raise CommandError("todo.not_found", "That task can't be put back any more.", 404)
    return PlannerDone(id=command.id)


# What the agents say about a task they work on


def note(ctx: Context, task: int, **values: Any) -> None:
    """Its chat and the one it was asked for in, what came of it, why it needs the person, the next reminder time, or that its
    start has come."""
    assert values.keys() <= {
        "chat",
        "set_up_in",
        "result",
        "needs",
        "nudge_at",
        "start_at",
        "asks_first",
    }  # noqa: S101
    with ctx.bus.unit_of_work() as work:
        work.tx.execute(
            f"UPDATE tasks SET {', '.join(f'{name} = ?' for name in values)} WHERE id = ?",  # noqa: S608
            (*values.values(), task),
        )
        _changed(ctx, work, task)


def chats_gone(tx: Any, chats: list[str]) -> None:
    """A deleted chat takes no task with it: the work goes on in a new one."""
    marks = ",".join("?" * len(chats))
    for column in ("chat", "set_up_in"):
        tx.execute(f"UPDATE tasks SET {column} = NULL WHERE {column} IN ({marks})", chats)  # noqa: S608
    tx.execute(f"DELETE FROM task_messages WHERE task IS NULL AND session IN ({marks})", chats)  # noqa: S608
    tx.execute(f"UPDATE task_messages SET session = NULL WHERE session IN ({marks})", chats)  # noqa: S608


@work_module.on("data.exportRequested", "tasks.export")
def export_parts(event: AppEvent, ctx: Context) -> None:
    """What the tasks hold, beside the tasks themselves."""
    found = {
        table: [dict(r) for r in ctx.bus.db.fetch_all(f"SELECT * FROM {table} ORDER BY id")]  # noqa: S608
        for table in parts.PARTS
        if table != "reminders"
    }
    (Path(str(event.payload["folder"])) / "task-steps.json").write_text(
        json.dumps(found, indent=2, ensure_ascii=False), "utf-8"
    )
    with ctx.bus.unit_of_work() as work:
        work.emit("data.exported", {"part": "tasks"}, source="planner", trace_id=ctx.trace_id)
