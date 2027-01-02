"""Posty at work on a person's task (HAND_IT_OVER_PLAN, part B).

Where a task stands is read from the task each time, never remembered here: `sync` looks at every
task Posty is doing and sets going what can go on, so a restart, a tick, a handover and an answer
all end in the same place. Each run is a wake-up in the task's own chat (wakeups.py), one at a time.
What comes for a task is noted on it first (`task_answers`), so two answers at once are both read,
and one that doesn't answer leaves the wait standing: a wait ends only when its step is done.
"""

import json
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from nexusai.contracts.agent import PermissionMode, WaitFor
from nexusai.contracts.events import AppEvent
from nexusai.contracts.planner import Sending, Task, TaskPerson, WorkStep
from nexusai.kernel import textmatch
from nexusai.kernel.database import Database, Migration
from nexusai.kernel.module import Context
from nexusai.modules.agent import cards, channel, clock, policy, scheduler, waits, wakeups
from nexusai.modules.agent.context import WAKEUP
from nexusai.modules.agent.prompts_builder import packaged
from nexusai.modules.planner import module as planner
from nexusai.modules.planner import outgoing, work

MIGRATION = Migration(
    "agent_task_wakeups_001",
    # The task a wake-up belongs to. Those from before belong to their chat alone.
    """
ALTER TABLE routines ADD COLUMN task INTEGER;
CREATE INDEX routines_task ON routines (task) WHERE task IS NOT NULL;
""",
)
NOTICE_KIND = "task"
MOST_REMINDERS = 2
# A message that still waits for the person.
WAITING = {"ready", "failed", "held"}
# Runs in a row that ended with a step open and nothing to wait for, before the person is told.
MOST_CARRIED_ON = 2
NUDGE_CLOCK = "10:00"

# Why a run starts, as its chat shows it.
START = "Start on the task"
BACK = "Go on with the task"
ANSWER = "An answer came"
ARRIVED = "What it waited for came"
NUDGE = "Look at who hasn't answered"
EDITED = "The person changed the task"
SENT = "Its messages went out"
HELD = "Someone answered before a message went out"
CARRY_ON = "Go on with the next step"
OKAYED = "The person gave their OK"

ASKS = "It has a question for you."
STUCK = "It stopped with a step still open."
STOPPED = "You stopped it."
# How a run ended that waited for the person when what its task was waiting for came.
GAVE_WAY = "gave_way"
TOO_MANY = "It ran {count} times today, the most for one task."


def _actor(ctx: Context) -> Context:
    return replace(ctx, actor="agent")


def task_of(ctx: Context, session: str) -> Task | None:
    """The task this chat works on, when Posty is doing it."""
    found = work.of_chat(ctx.bus.db, session)
    task = work.find(ctx, found) if found is not None else None
    return task if task is not None and going(task) else None


def going(task: Task) -> bool:
    return task.done_by == "posty" and not task.proposed and task.status not in {"done", "stopped"}


# How it runs


def nudging(db: Database, task: Task) -> bool:
    """Whether the run going on is the one for reminders."""
    return bool(
        db.fetch_all(
            "SELECT 1 FROM trigger_runs t JOIN schedules s ON s.id = t.schedule JOIN routines r"
            " ON r.ref = CAST(s.id AS TEXT) AND r.use = 'wakeup' WHERE r.task = ?"
            " AND t.status = 'running' AND r.outcome = ?",
            (task.id, NUDGE),
        )
    )


def answered_since(db: Database, task: int, people: list[int], when: str) -> list[str]:
    return [
        str(row["name"])
        for row in db.fetch_all(
            "SELECT DISTINCT p.name FROM task_answers a JOIN task_people p ON p.id = a.person"
            " WHERE a.task = ? AND a.at > ? AND a.person IN (SELECT value FROM json_each(?))",
            (task, when, json.dumps(people)),
        )
    ]


def unread_from(db: Database, task: Task, people: list[TaskPerson]) -> str:
    """Who of these answered and nobody has read it yet."""
    new = {row["person"] for row in _unseen(db, task.id)}
    return " and ".join(p.name for p in people if p.id in new)


def went_out(ctx: Context, runtime: Any, identifier: int, why: str) -> None:
    """Its messages were sent, or held back. It goes on unless all that's left are answers."""
    task = work.find(ctx, identifier)
    if task is not None and going(task) and (why == HELD or not (task.ready or task.waiting)):
        pulse(ctx, runtime, task, why)
    sync(ctx, runtime)


def paused(ctx: Context, session: str, waiting: bool) -> None:
    """Its run stopped to ask the person something, or got its answer."""
    found = work.of_chat(ctx.bus.db, session)
    task = work.find(ctx, found) if found is not None else None
    if task is None or not going(task):
        return
    if waiting:
        asked = channel.open_ask(ctx.bus.db, session)
        need(ctx, task, str(asked["text"])[:300] if asked is not None else ASKS)
    elif task.needs:
        work.note(_actor(ctx), task.id, needs="")


def sending_for(db: Database, mode: PermissionMode, tool: str = "send_mail") -> Sending:
    """What a new task does with its messages, from the mode it was set up in."""
    if mode.read_only:
        return "prepare"
    if mode.confirm_actions:
        return "ask"
    if mode.yolo:
        return "auto"
    allowed = policy.for_tool(policy.load_permissions(db), tool).send
    return "auto" if allowed == "allow" else "ask"


def mode_of(db: Database, task: Task) -> PermissionMode:
    """What a task's run may do besides sending, which has its own setting. Only preparing changes
    nothing. The others go by the person's own permissions, whichever mode the chats are in now.
    One that began in Confirm actions with no Start pressed asks before each change, for good."""
    if task.sending == "prepare":
        return policy.permission_mode("plan")
    if db.fetch_all("SELECT 1 FROM tasks WHERE id = ? AND asks_first = 1", (task.id,)):
        return policy.permission_mode("confirm")
    chosen = policy.active_mode_id(policy.load_permissions(db))
    return policy.permission_mode("auto" if chosen == "auto" else "ask")


# Starting runs


def _live(db: Database, task: int) -> list[Any]:
    """Its wake-ups that still wait, with their run when they have one."""
    return db.fetch_all(
        "SELECT r.id, r.session, r.outcome, r.set_by, s.id AS schedule, s.next_run, t.status AS run"
        " FROM routines r JOIN schedules s ON CAST(s.id AS TEXT) = r.ref"
        " LEFT JOIN trigger_runs t ON t.id = (SELECT MAX(id) FROM trigger_runs WHERE schedule = s.id)"
        " WHERE r.use = 'wakeup' AND r.kind = 'time' AND r.task = ? AND r.status = 'waiting'"
        " AND (t.id IS NULL OR t.status IN ('pending', 'running')) ORDER BY r.id",
        (task,),
    )


def _is_nudge(row: Any) -> bool:
    return bool(row["set_by"] == "app" and row["outcome"] == NUDGE)


def _runs_today(db: Database, task: int) -> int:
    since = datetime.now().astimezone().replace(hour=0, minute=0, second=0, microsecond=0)
    return int(
        db.fetch_all(
            "SELECT COUNT(*) AS n FROM trigger_runs t JOIN schedules s ON s.id = t.schedule"
            " JOIN routines r ON r.ref = CAST(s.id AS TEXT) AND r.use = 'wakeup'"
            " WHERE r.task = ? AND t.started >= ?",
            (task, since.astimezone(UTC).isoformat()),
        )[0]["n"]
    )


def _chat(ctx: Context, runtime: Any, task: Task) -> str:
    """Its own chat, so a busy task never holds up another."""
    if task.chat is not None and ctx.bus.db.fetch_all(
        "SELECT 1 FROM agent_sessions WHERE id = ? AND archived = 0", (task.chat,)
    ):
        return task.chat
    made = str(runtime.create(task.title[: wakeups.TITLE_LENGTH], [], "session").id)
    work.note(_actor(ctx), task.id, chat=made)
    return made


def pulse(ctx: Context, runtime: Any, task: Task, why: str) -> None:
    """One run as soon as its chat is free. One that's already waiting to start covers this too,
    since it reads the task as it is by then. One that starts at a time of its own waits for that,
    whatever comes before."""
    db = ctx.bus.db
    if task.start_at:
        return
    with db.serialized():
        if any(row["run"] == "pending" for row in _live(db, task.id)):
            return
        most = ctx.config.wakeups.max_per_task_a_day
        if _runs_today(db, task.id) >= most:
            need(ctx, task, TOO_MANY.format(count=most))
            return
        wakeups.add_for_task(ctx, _chat(ctx, runtime, task), task.id, why, None)


def need(ctx: Context, task: Task, why: str) -> None:
    """Posty can't go on alone. The person is told once."""
    if task.needs == why:
        return
    work.note(_actor(ctx), task.id, needs=why)
    _tell(ctx, task, f"{task.title}: needs you", why)


def _tell(ctx: Context, task: Task, title: str, detail: str) -> None:
    with ctx.bus.unit_of_work() as change:
        channel.notify(
            ctx,
            change,
            title,
            detail,
            f"/planner?task={task.id}",
            NOTICE_KIND,
            False,
            f"task:{task.id}",
        )


def _drop(ctx: Context, row: Any) -> None:
    """Stops one of its wake-ups without a word: the task itself says why."""
    wakeups.drop(ctx, row["id"])


def sync(ctx: Context, runtime: Any) -> None:
    """Every task Posty is doing, looked at once: what no longer holds is stopped, and one that
    has nothing to wait for goes on."""
    db = ctx.bus.db
    going_on = {task.id: task for task in work.by_posty(ctx)}
    for row in db.fetch_all(
        "SELECT DISTINCT task FROM routines WHERE use = 'wakeup' AND task IS NOT NULL AND status = 'waiting'"
    ):
        if row["task"] not in going_on:
            for live in _live(db, row["task"]):
                if live["run"] != "running":
                    _drop(ctx, live)
    for task in going_on.values():
        with db.serialized():
            fresh = work.find(ctx, task.id)
            if fresh is not None and going(fresh):
                _look(ctx, runtime, fresh)


def _handed(db: Database, task: Task) -> str:
    """Who is still working on something its chat gave them."""
    if task.chat is None:
        return ""
    owners = db.fetch_all(
        "SELECT DISTINCT owner FROM team_tasks WHERE assigner_session = ? AND state IN"
        " ('queued','working','paused','waiting_budget','waiting_event') ORDER BY id",
        (task.chat,),
    )
    return " and ".join(cards.name(db, row["owner"]) for row in owners)


def _look(ctx: Context, runtime: Any, task: Task) -> None:
    db = ctx.bus.db
    handed = _handed(db, task)
    if handed != task.handed:
        work.note(_actor(ctx), task.id, handed=handed)
    _set_nudge(ctx, runtime, task)
    if not task.start_at:
        # Told to start now, it doesn't start again at the time it had.
        for row in _live(db, task.id):
            if row["set_by"] == "app" and not _is_nudge(row) and row["run"] is None and row["next_run"]:  # fmt: skip
                _drop(ctx, row)
    live = _live(db, task.id)
    if any(row["run"] in {"pending", "running"} for row in live):
        return
    if task.chat is not None and runtime.active_turn(task.chat) is not None:
        return
    if task.steps and all(step.state == "done" for step in task.steps):
        if _more_to_come(db, task):
            return
        # Ticked before the work was written down, and then the run failed: there's nothing to
        # show, so it isn't done. The person is told, and can have it go on.
        if not (task.needs and not task.result and _failed(db, task)):
            finish(ctx, task)
        return
    if task.start_at:
        _set_start(ctx, runtime, task, live)
        return
    if _unseen(db, task.id):
        # After a run that failed it waits for the person or for news. Starting by itself, it would
        # fail again at once, until the day's runs are used up.
        if not (task.needs and _failed(db, task)):
            pulse(ctx, runtime, task, ANSWER)
        return
    if task.ready or task.needs or handed:
        # Work handed over is waited for: its report wakes Posty.
        return
    if waits_for_you(task):
        # What Posty found is what they say yes to, so it stands with the question.
        said = _last_said(db, task.chat or "")
        if said:
            work.note(_actor(ctx), task.id, result=said)
        need(ctx, task, task.steps[_current(task)].text)
        return
    if task.waiting:
        open_step = _all_answered(db, task)
        if open_step and all(_is_nudge(row) for row in live):
            # Nobody is left to wait for, and what came didn't settle it: never in silence.
            need(ctx, task, f'They answered, but "{open_step}" is still open.')
        return
    if any(step.waits_for and step.state != "done" for step in task.steps[: _current(task) + 1]):
        return
    # One Posty set for itself in this chat.
    if any(not _is_nudge(row) for row in live):
        return
    last = db.fetch_all(
        "SELECT outcome FROM routines WHERE use = 'wakeup' AND task = ? AND outcome != ?"
        " ORDER BY id DESC LIMIT ?",
        (task.id, NUDGE, MOST_CARRIED_ON),
    )
    if not last:
        pulse(ctx, runtime, task, START)
    elif len(last) == MOST_CARRIED_ON and all(row["outcome"] == CARRY_ON for row in last):
        need(ctx, task, STUCK)
    else:
        pulse(ctx, runtime, task, CARRY_ON)


def _all_answered(db: Database, task: Task) -> str | None:
    """The first open step of someone who answered, when everyone written to has."""
    for person in task.people:
        sent = [m.sent for m in task.messages if m.sent and person.id in m.people]
        if sent and not db.fetch_all(
            "SELECT 1 FROM task_answers WHERE person = ? AND at >= ?", (person.id, max(sent))
        ):
            return None
    answered = {
        p.id for p in task.people if any(m.sent and p.id in m.people for m in task.messages)
    }
    return next((s.text for s in task.steps if s.state != "done" and s.person in answered), None)


def _failed(db: Database, task: Task) -> bool:
    last = db.fetch_all(
        "SELECT failure FROM agent_turns WHERE session = ? ORDER BY id DESC LIMIT 1", (task.chat,)
    )
    return bool(last and last[0]["failure"])


def waits_for_you(task: Task) -> bool:
    """Whether the next open step is the person's own yes."""
    step = next((s for s in task.steps if s.state != "done"), None)
    return step is not None and step.waits_for is not None and step.waits_for.on == "you"


def _set_start(ctx: Context, runtime: Any, task: Task, live: list[Any]) -> None:
    """The one wake-up a task begins with, at the time it has."""
    due = utc(task.start_at or "")
    held = [row for row in live if not _is_nudge(row)]
    same = [r for r in held if r["next_run"] and datetime.fromisoformat(r["next_run"]) == due]
    for row in held:
        # One that has come due is about to run.
        if row not in same[:1] and row["next_run"] is not None:
            _drop(ctx, row)
    if not same and all(row["next_run"] is not None for row in held):
        wakeups.add_for_task(ctx, _chat(ctx, runtime, task), task.id, START, due)


def utc(local: str) -> datetime:
    zone = ZoneInfo(scheduler.system_timezone())
    return datetime.fromisoformat(local).replace(tzinfo=zone).astimezone(UTC)


def starts(ctx: Context, runtime: Any, task: int) -> str | None:
    """When its wake-up really is, set now if it isn't yet, so nobody is told a time that isn't."""
    sync(ctx, runtime)
    due = [row["next_run"] for row in _live(ctx.bus.db, task) if not _is_nudge(row)]
    return next((when for when in due if when), None)


def begin(ctx: Context, task: Task) -> bool:
    """Its start has come: what they said yes to with Start goes out. False when that asked everyone
    who has to answer, so there's nothing to do until they have."""
    if not task.start_at:
        return True
    from nexusai.modules.agent import prepared

    for message in task.messages:
        approved = task.started is not None and message.created <= task.started
        if message.state in WAITING and (approved or task.sending == "auto"):
            prepared.deliver(replace(ctx, actor="person"), message.id)
    work.note(_actor(ctx), task.id, start_at=None)
    return bool(_unseen(ctx.bus.db, task.id)) or not _asked_all(work.get(ctx, task.id))


def _current(task: Task) -> int:
    return next((i for i, step in enumerate(task.steps) if step.state != "done"), len(task.steps))


def _asked_all(task: Task) -> bool:
    """What went out with Start asked everyone the next step needs, so a run would only find
    nothing to do, or write to them again."""
    now = _current(task)
    asked = {p for m in task.messages if m.sent for p in m.people}
    owed = {s.person for s in task.steps if s.person is not None and s.state != "done"}
    return (
        now < len(task.steps)
        and task.steps[now].person is not None
        and not task.ready
        and owed <= asked
    )


def handed(ctx: Context, runtime: Any, identifier: int, to: str) -> None:
    """Started, handed back to Posty, or told to go on. Handed to the person, `sync` stops it."""
    task = work.find(ctx, identifier)
    if task is not None and to == "posty" and going(task):
        ran = ctx.bus.db.fetch_all("SELECT 1 FROM routines WHERE task = ? LIMIT 1", (task.id,))
        if ran or not _asked_all(task):
            pulse(ctx, runtime, task, BACK if ran else START)
    sync(ctx, runtime)


def edited(ctx: Context, runtime: Any, identifier: int, by: str) -> None:
    task = work.find(ctx, identifier)
    # What Posty changes from the task's own chat, it's already working from.
    own = task is not None and task.chat and runtime.active_turn(task.chat) is not None
    if (by == "person" or not own) and task is not None and going(task):
        okayed = any(s.waits_for and s.waits_for.on == "you" and s.state == "done" for s in task.steps)  # fmt: skip
        left = not all(step.state == "done" for step in task.steps)
        if task.needs:
            # What they said yes to is in the steps and the chat; what comes of the rest is new.
            again = {"result": ""} if okayed and left else {}
            work.note(_actor(ctx), task.id, needs="", **again)
        if left:
            pulse(ctx, runtime, task, OKAYED if task.needs and okayed else EDITED if _began(ctx, task) else START)  # fmt: skip
    sync(ctx, runtime)


def _began(ctx: Context, task: Task) -> bool:
    """Whether it was ever worked on. A start that's only set isn't that."""
    return bool(
        ctx.bus.db.fetch_all(
            "SELECT 1 FROM routines r JOIN schedules s ON CAST(s.id AS TEXT) = r.ref"
            " JOIN trigger_runs t ON t.schedule = s.id WHERE r.task = ? AND r.outcome != ? LIMIT 1",
            (task.id, NUDGE),
        )
    )


def should_end(db: Database, session: str) -> bool:
    """A run of a task stops before its next step once the task isn't Posty's to do."""
    rows = db.fetch_all(
        "SELECT t.done_by, t.status FROM tasks t JOIN agent_turns a ON a.session = t.chat"
        " WHERE t.chat = ? AND a.closed = 0 AND a.origin = ?",
        (session, WAKEUP),
    )
    return any(row["done_by"] != "posty" or row["status"] in {"done", "stopped"} for row in rows)


def ended(ctx: Context, runtime: Any, turn: int, error: str | None) -> None:
    """A run in a task's chat is over. One that failed hands its answers to the next."""
    db = ctx.bus.db
    rows = db.fetch_all("SELECT session, origin FROM agent_turns WHERE id = ?", (turn,))
    found = work.of_chat(db, rows[0]["session"]) if rows else None
    task = work.find(ctx, found) if found is not None else None
    if task is None or not going(task):
        return
    if error:
        with db.transaction() as tx:
            tx.execute("UPDATE task_answers SET seen = NULL WHERE seen = ?", (turn,))
        gave_way = db.fetch_all(
            "SELECT 1 FROM agent_turns WHERE id = ? AND failure = ?", (turn, GAVE_WAY)
        )
        if not gave_way:
            need(ctx, task, STOPPED if error.startswith("Run stopped") else error[:300])
    elif task.needs == ASKS or (task.needs and rows[0]["origin"] == "person"):
        work.note(_actor(ctx), task.id, needs="")
    sync(ctx, runtime)


def _more_to_come(db: Database, task: Task) -> bool:
    """Whether the person wrote in its chat while Posty worked. That's read before it's done."""
    return bool(db.fetch_all("SELECT 1 FROM session_queue WHERE session = ?", (task.chat,)))


def finish(ctx: Context, task: Task, result: str = "") -> None:
    """Every step is done, so it is."""
    if not (result or task.result) and task.chat is not None:
        result = _last_words(ctx.bus.db, task.id, task.chat)
    if result:
        work.note(_actor(ctx), task.id, result=result)
    planner.change_task(_actor(ctx), task.id, {"status": "done"})
    _tell(ctx, task, f"Done: {task.title}", "")


def _last_said(db: Database, session: str) -> str:
    """The words Posty ended its last run in this chat with."""
    return _closing(
        db,
        "SELECT part FROM agent_parts WHERE turn ="
        " (SELECT MAX(id) FROM agent_turns WHERE session = ? AND closed = 1) ORDER BY id",
        session,
    )


def _closing(db: Database, parts: str, session: str) -> str:
    text = ""
    for row in db.fetch_all(parts, (session,)):
        part = json.loads(row["part"])
        if part.get("type") == "text-start":
            text = ""
        elif part.get("type") == "text-delta":
            text += str(part.get("delta", ""))
    return text.strip()


def _last_words(db: Database, task: int, session: str) -> str:
    """What Posty said as it finished the last step, also when the person was the one to write. When
    the person ticked it off themselves, what it said before isn't what came of it."""
    last = db.fetch_all(
        "SELECT by FROM task_steps WHERE task = ? ORDER BY at DESC, position DESC LIMIT 1", (task,)
    )
    if not last or last[0]["by"] != "posty":
        return ""
    ticked = db.fetch_all(
        "SELECT t.failure FROM agent_parts p JOIN agent_turns t ON t.id = p.turn WHERE"
        " t.session = ? AND json_extract(p.part, '$.toolName') = 'update_plan'"
        " ORDER BY p.turn DESC LIMIT 1",
        (session,),
    )
    if ticked and ticked[0]["failure"]:
        # That run broke before it said what came of it; the one after it did.
        return _last_said(db, session)
    return _closing(
        db,
        "SELECT part FROM agent_parts WHERE turn = (SELECT MAX(p.turn) FROM agent_parts p"
        " JOIN agent_turns t ON t.id = p.turn WHERE t.session = ?"
        " AND json_extract(p.part, '$.toolName') = 'update_plan') ORDER BY id",
        session,
    )


# Reminding whoever is quiet


def _local_day(stamp: str) -> date:
    return datetime.fromisoformat(stamp).astimezone().date()


def next_working(day: date) -> date:
    day += timedelta(days=1)
    while day.weekday() >= 5:
        day += timedelta(days=1)
    return day


def first_nudge(due: str | None) -> str | None:
    """When to look at who's quiet, when nobody chose: the working day before it's due, or after
    two working days."""
    today = datetime.now().date()
    if due is None:
        return f"{next_working(next_working(today))}T{NUDGE_CLOCK}"
    day = date.fromisoformat(due) - timedelta(days=1)
    while day.weekday() >= 5:
        day -= timedelta(days=1)
    return f"{day}T{NUDGE_CLOCK}" if day > today else None


def reminded(task: Task, person: int) -> int:
    return sum(m.reminder and m.sent is not None for m in task.messages if person in m.people)


def let_off(task: Task, person: TaskPerson) -> bool:
    """Whether they were only written to for steps that have been taken out since."""
    held = {step.id for step in task.steps}
    sent = [m for m in task.messages if m.sent and person.id in m.people]
    return (
        bool(sent)
        and all(m.step is not None and m.step not in held for m in sent)
        and not any(step.person == person.id for step in task.steps)
    )


def quiet(db: Database, task: Task) -> list[TaskPerson]:
    """Who still owes an answer, and hasn't sent one that nobody has read yet."""
    unread = {row["person"] for row in _unseen(db, task.id)}
    found = []
    for person in task.people:
        sent = [m for m in task.messages if m.sent and person.id in m.people]
        theirs = [step for step in task.steps if step.person == person.id]
        owes = any(s.state != "done" for s in theirs) if theirs else not person.answered
        if sent and owes and person.id not in unread and not let_off(task, person):
            found.append(person)
    return found


def may_remind(task: Task, person: TaskPerson) -> str | None:
    """Why this person can't be reminded now, or None when they can."""
    if reminded(task, person.id) >= MOST_REMINDERS:
        return f"{person.name} has had {MOST_REMINDERS} reminders, the most there are"
    last = max(m.sent for m in task.messages if m.sent and person.id in m.people)
    today = datetime.now().date()
    if next_working(_local_day(last)) > today:
        return f"{person.name} was last written to less than a working day ago"
    if task.due and today > date.fromisoformat(task.due):
        return "the date has passed"
    return None


def nudge_waits(ctx: Context, task: Task) -> list[TaskPerson]:
    """The reminder time came: who to remind now. Nobody means no run. The next time is set here,
    and once there's no reminder left for someone, the person is told instead."""
    db = ctx.bus.db
    still = quiet(db, task)
    unsent = {p for m in task.messages if m.state in WAITING for p in m.people}
    now = [p for p in still if p.id not in unsent and may_remind(task, p) is None]
    today = datetime.now().date()
    late = task.due is not None and today > date.fromisoformat(task.due)
    out = [p for p in still if reminded(task, p.id) >= MOST_REMINDERS or late]
    if out:
        names = " and ".join(p.name for p in out)
        need(ctx, task, f"{names} {'has' if len(out) == 1 else 'have'}n't answered.")
    again = f"{next_working(today)}T{(task.nudge_at or NUDGE_CLOCK)[-5:]}"
    work.note(_actor(ctx), task.id, nudge_at=again if len(still) > len(out) else None)
    return now


def _set_nudge(ctx: Context, runtime: Any, task: Task) -> None:
    """One waiting reminder time, the task's own."""
    db = ctx.bus.db
    due: datetime | None = None
    if task.nudge_at and task.people and task.steps:
        due = utc(task.nudge_at)
    held = [row for row in _live(db, task.id) if _is_nudge(row)]
    same = [
        row
        for row in held
        if due and row["next_run"] and datetime.fromisoformat(row["next_run"]) == due
    ]
    for row in held:
        # One that has come due is about to run.
        if row["run"] is None and row not in same[:1] and row["next_run"] is not None:
            _drop(ctx, row)
    if (
        due is None
        or any(row["run"] is not None or row["next_run"] is None for row in held)
        or same
    ):
        return
    # A time that passed while the app was closed stays as it was, so it's due at once and every
    # look finds the same one.
    wakeups.add_for_task(ctx, _chat(ctx, runtime, task), task.id, NUDGE, due)


# What comes for a task


def _unseen(db: Database, task: int) -> list[Any]:
    return db.fetch_all(
        "SELECT * FROM task_answers WHERE task = ? AND seen IS NULL ORDER BY id", (task,)
    )


# Task, person, step, kind, what it was, and its mail conversation.
Found = tuple[int, int | None, int | None, str, str, int | None]


def came(ctx: Context, runtime: Any, event: AppEvent) -> bool:
    """Answers from the people a task wrote to, noted on it. True when one came. What a step waits
    for from anyone else is settled in wait_checks.py."""
    tasks = _open(ctx)
    if not tasks:
        return False
    if event.type == "mail.received":
        return arrived(ctx, runtime, _from_mail(ctx, tasks, event))
    if event.type == "message.received":
        return arrived(ctx, runtime, _from_rooms(ctx, tasks, event))
    return False


def _open(ctx: Context) -> list[Task]:
    """Those handed back to the person too: what comes is noted on them, and nothing runs."""
    rows = ctx.bus.db.fetch_all(
        "SELECT id FROM tasks WHERE started IS NOT NULL AND status NOT IN ('done', 'stopped')"
    )
    return [task for row in rows if (task := work.find(ctx, row["id"])) is not None]


def waiting(ctx: Context) -> list[tuple[int, int, WaitFor, str, str]]:
    """Open steps that wait for something to come: task, step, for what, since when, and what
    it's for."""
    return [
        (task.id, step.id, step.waits_for, task.started or "", f"{step.text} (for: {task.title})")
        for task in _open(ctx)
        for step in task.steps
        if step.state != "done" and step.waits_for is not None and step.waits_for.on != "you"
    ]


def arrived(ctx: Context, runtime: Any, found: list[Found]) -> bool:
    """Notes what came on each task it's for, once, and sets it going."""
    noted = set()
    with ctx.bus.unit_of_work() as change:
        for number, person, step, kind, ref, thread in found:
            added = change.tx.execute(
                "INSERT OR IGNORE INTO task_answers (task, person, step, kind, ref, thread, at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (number, person, step, kind, ref, thread, datetime.now(UTC).isoformat()),
            ).rowcount
            if added:
                noted.add(number)
        for number in noted:
            change.emit("tasks.changed", {"id": number}, source="planner", trace_id=ctx.trace_id)
    for number in noted:
        one = work.find(ctx, number)
        if one is not None and going(one):
            if one.needs:
                work.note(_actor(ctx), one.id, needs="")
            waited = next(step for t, _, step, *_ in found if t == one.id)
            pulse(ctx, runtime, one, ARRIVED if waited else ANSWER)
            if waited and one.chat is not None:
                # Its last run may still wait for an Allow or an answer. That can take days, and
                # what the task was waiting for is here.
                runtime.give_way(one.chat)
    return bool(noted)


def _only(people: list[int]) -> int | None:
    """Who an answer is from, when what it answers went to one person."""
    return people[0] if len(people) == 1 else None


def _owes(task: Task, person: TaskPerson) -> bool:
    theirs = [step for step in task.steps if step.person == person.id]
    if theirs:
        return any(step.state != "done" for step in theirs)
    return any(m.sent and person.id in m.people for m in task.messages)


def _step_of(task: Task, person: int | None) -> int | None:
    return (
        next((s.id for s in task.steps if s.person == person and s.state != "done"), None)
        if person
        else None
    )


def _from_mail(ctx: Context, tasks: list[Task], event: AppEvent) -> list[Found]:
    db = ctx.bus.db
    message, thread = event.payload.get("message_id"), event.payload.get("thread_id")
    rows = db.fetch_all("SELECT from_addr FROM messages WHERE id = ?", (message,))
    if not rows:
        return []
    sender = str(rows[0]["from_addr"]).lower()
    # What it answers, whoever it's from: a reply from another address counts.
    answers = {
        row["task"]: _only(json.loads(row["people"]))
        for row in db.fetch_all(
            "SELECT m.task, m.people FROM task_messages m JOIN message_refs r ON r.ref = m.sent_ref"
            " WHERE r.message = ? AND m.task IS NOT NULL ORDER BY m.id",
            (message,),
        )
    }
    mail: list[Found] = []
    for task in tasks:
        person = next(
            (p.id for p in task.people if p.address and p.address == sender and _owes(task, p)),
            answers.get(task.id),
        )
        if person is not None or task.id in answers:
            mail.append((task.id, person, None, "mail", str(message), thread))
    return mail


def _from_rooms(ctx: Context, tasks: list[Task], event: AppEvent) -> list[Found]:
    db = ctx.bus.db
    found: list[Found] = []
    for message in db.fetch_all(
        "SELECT * FROM chat_messages WHERE deleted_at IS NULL AND from_me = 0"
        " AND id IN (SELECT value FROM json_each(?)) ORDER BY sent_at, id",
        (json.dumps(event.payload.get("new", [])),),
    ):
        rooms = db.fetch_all("SELECT * FROM chat_rooms WHERE id = ?", (message["room"],))
        if not rooms or not waits.posty_on(db, rooms[0]):
            continue
        # The message it answers, by the id its source gave it once it was sent.
        answers = {
            row["task"]: _only(json.loads(row["people"]))
            for row in db.fetch_all(
                "SELECT m.task, m.people FROM task_messages m JOIN chat_messages c ON c.client_id = m.sent_ref"
                " WHERE m.task IS NOT NULL AND c.room = ? AND c.source_message_id IN (?, ?)",
                (message["room"], message["reply_to"], message["thread_root"]),
            )
        }
        sender = [{"id": 0, "name": message["sender_name"], "address": ""}]
        for task in tasks:
            person = next(
                (
                    p.id
                    for p in task.people
                    if p.room == message["room"] and _owes(task, p) and work.who_is(sender, p.name)
                ),
                answers.get(task.id),
            )
            if person is not None or task.id in answers:
                found.append((task.id, person, None, "message", str(message["id"]), None))
    return found


def trigger(db: Database, task: int) -> str:
    """Why this run starts, in words for its chat, when someone's answer is what started it."""
    names = [
        row["name"]
        for row in db.fetch_all(
            "SELECT p.name FROM task_answers a JOIN task_people p ON p.id = a.person"
            " WHERE a.task = ? AND a.seen IS NULL GROUP BY p.id ORDER BY MIN(a.id)",
            (task,),
        )
    ]
    return f"{' and '.join(names)} replied" if names else ""


def arrivals(ctx: Context, task: int) -> tuple[str, list[int], list[int]]:
    """What came and nobody has read, as data for the run; the answers and mail threads in it."""
    db = ctx.bus.db
    rows = _unseen(db, task)
    people = {p["id"]: p["name"] for p in db.fetch_all("SELECT id, name FROM task_people WHERE task = ?", (task,))}  # fmt: skip
    texts = []
    for row in rows:
        who = people.get(row["person"])
        head = f"From {who}. " if who else ""
        if row["kind"] == "file":
            texts.append(f"A file came: [doc:{row['ref'].partition('@')[0]}]")
        else:
            given = (
                {"thread": row["thread"]} if row["kind"] == "mail" else {"message": int(row["ref"])}
            )
            texts.append(head + waits.arrived_text(ctx, given))
    threads = [int(r["thread"]) for r in rows if r["thread"] is not None]
    return "\n\n".join(texts), [int(r["id"]) for r in rows], list(dict.fromkeys(threads))


# What Posty is told, and what it writes back


def brief(ctx: Context, task: Task) -> str:
    """The task as it stands, for every run in its chat."""
    names = {person.id: person.name for person in task.people}
    lines = [f'"{task.title}" [task:{task.id}]', f"Done when: {task.done_when}"]
    if task.notes:
        lines.append(f"Details: {task.notes}")
    if task.due:
        lines.append(f"By: {task.due}")
    if task.matter:
        lines.append(f"Matter: [matter:{task.matter}]")
    if task.files:
        lines.append("Files: " + ", ".join(f"{f.name} [doc:{f.key}]" for f in task.files))
    if task.people:
        lines.append("People:")
        for person in task.people:
            where = person.address or (
                f"room {person.room} ({person.room_name})" if person.room else ""
            )
            sent = [m.sent for m in task.messages if m.sent and person.id in m.people]
            told = (
                f"written to {clock.local(max(sent))}"
                + (
                    f", {reminded(task, person.id)} of {MOST_REMINDERS} reminders"
                    if reminded(task, person.id)
                    else ""
                )
                + (", wrote back since" if person.answered else ", no answer yet")
                if sent
                else "not written to yet"
            )
            theirs = [step for step in task.steps if step.person == person.id]
            if theirs and all(step.state == "done" for step in theirs):
                told = "nothing more is needed from them"
            if let_off(task, person):
                told = "taken out of the task, so don't write to them"
            lines.append(f"- {person.name}, {where}: {told}")
    done = sum(step.state == "done" for step in task.steps)
    lines.append(f"Steps, {done} of {len(task.steps)} done:")
    mark = {"pending": "[ ]", "in_progress": "[>]", "done": "[x]"}
    for number, step in enumerate(task.steps, 1):
        needs = f" (needs {names[step.person]}'s answer)" if step.person in names else ""
        waiting = (
            f" (waits for: {step.waits_text})" if step.waits_text and step.state != "done" else ""
        )
        if step.waits_for is not None and step.waits_for.on == "you" and step.state != "done":
            waiting = " (the person's yes: end with what they need to see, and the app asks them)"
        came_of = f": {step.result}" if step.result else ""
        lines.append(f"{number}. {mark[step.state]} {step.text}{needs}{waiting}{came_of}")
    ready = [m for m in task.messages if m.state in WAITING]
    if ready:
        lines.append("Messages waiting for the person's Send:")
        lines += [
            f"- to {m.to_name}: {m.text[:200]}" + (f" ({m.note})" if m.note else "") for m in ready
        ]
    dropped = outgoing.not_sent(ctx, task.id)
    if dropped:
        lines.append("Messages they chose not to send, so don't write them again:")
        lines += [f"- to {m['to_name']}: {m['text'][:200]}" for m in dropped]
    if task.result:
        lines.append(f"Where it stood last: {task.result}")
    return "\n".join(lines)


SENDS: dict[Sending, str] = {
    "prepare": "A message you write is kept ready for them to send. You change nothing else.",
    "ask": "A message you write is kept ready for them to send. Everything else you do yourself.",
    "auto": "A message to the task's people is sent at once. One to anyone else is kept ready for them to send.",
}


def layer(ctx: Context, session: str) -> str | None:
    """The task and how to work on it, for a run in its chat."""
    found = work.of_chat(ctx.bus.db, session)
    task = work.find(ctx, found) if found is not None else None
    if task is None:
        return None
    if not going(task):
        state = (
            "It's done."
            if task.status == "done"
            else "The person is doing it themselves now, so change nothing in it unless they ask."
        )
        return f"This chat worked on a task.\n\n{brief(ctx, task)}\n\n{state}"
    return f"{packaged('task.md').format(sending=SENDS[task.sending])}\n\n## The task\n\n{brief(ctx, task)}"


def _match(task: Task, position: int, text: str, count: int, taken: set[int]) -> WorkStep | None:
    left = [step for step in task.steps if step.id not in taken]
    wanted = work.key_of(text.lstrip("0123456789.) "))
    named = next((step for step in left if work.key_of(step.text) == wanted), None)
    named = named or next((step for step in left if textmatch.same(step.text, text)), None)
    if named is not None:
        return named
    # The same list in other words: each step by its place.
    if count == len(task.steps) and task.steps[position].id not in taken:
        return task.steps[position]
    return None


def _someone_else(task: Task, step: WorkStep, text: str) -> TaskPerson | None:
    """Whose step this was, when its new words no longer name them."""
    person = next((p for p in task.people if p.id == step.person), None)
    if person is None:
        return None
    name, now = set(work.key_of(person.name).split()), textmatch.words(text)
    return person if name & textmatch.words(step.text) and not name & now else None


def update_steps(ctx: Context, task: Task, steps: list[dict[str, Any]]) -> str:
    """Posty's plan, written on the task. A step isn't done while what it needs is still out."""
    owing = {person.id: person for person in quiet(ctx.bus.db, task)}
    asked = by_hand(ctx.bus.db, task)
    values: list[dict[str, Any]] = []
    refused: list[str] = []
    taken: set[int] = set()
    unneeded: list[int] = []
    texts = [" ".join(str(item["text"]).split()) for item in steps]
    matched: list[WorkStep | None] = []
    for position, text in enumerate(texts):
        step = _match(task, position, text, len(steps), taken)
        matched.append(step)
        if step is not None:
            taken.add(step.id)
    # Whose next question still has an open step of its own to wait in.
    held = {
        step.person: step.id
        for step, item in reversed(list(zip(matched, steps, strict=True)))
        if step is not None and step.person is not None and item["state"] != "done"
    }
    moved: list[tuple[int, int]] = []
    for text, step, item in zip(texts, matched, steps, strict=True):
        if step is not None:
            other = _someone_else(task, step, text)
            if other is not None and step.state != "done":
                return (
                    f'Not saved: the task still has "{step.text}", which needs {other.name}. If the'
                    " person asked for someone else, change the task first: propose_task with todo"
                    f" task:{task.id}, the new person in people and steps, their first message in"
                    f' messages, and remove ["{other.name}"]. Otherwise keep the step\'s own words.'
                )
        state = item["state"]
        if step is not None and state == "done" and step.state != "done" and not asked:
            waiting = [m for m in task.messages if m.step == step.id and m.state in WAITING]
            person = owing.get(step.person or 0)
            if (
                step.waits_for is not None
                and step.waits_for.on == "you"
                and not _told(ctx.bus.db, task)
            ):
                refused.append(f"\"{step.text}\" isn't done: it needs the person's yes")
                state = "in_progress"
            elif (
                step.waits_for is not None
                and step.waits_for.on != "you"
                and not _came_for(ctx, task, step, str(item.get("source") or ""))
                and not _told(ctx.bus.db, task)
            ):
                refused.append(
                    f'"{step.text}" isn\'t done: it waits for {step.waits_text or "something to come"}.'
                    " If that's already here, tick it again with where it is as source"
                )
                state = "in_progress"
            elif waiting and all(answered_since(ctx.bus.db, task.id, m.people, m.created) for m in waiting):  # fmt: skip
                # It asks for what has come since, so it isn't sent any more.
                unneeded += [m.id for m in waiting]
            elif waiting:
                refused.append(f'"{step.text}" isn\'t done: its message still waits for Send')
                state = "in_progress"
            elif (
                person is not None
                and not person.answered
                and person.id in held
                and _answered_step(ctx.bus.db, task, step)
            ):
                # They gave this, and were then asked for the next thing, which waits in its own step.
                moved.append((step.id, held[person.id]))
            elif person is not None and not person.answered:
                refused.append(f"\"{step.text}\" isn't done: {person.name} hasn't answered")
                state = "in_progress"
        values.append(
            {
                "id": step.id if step else None,
                "text": text,
                "state": state,
                "result": item.get("note"),
                "source": str(item.get("source") or "").strip("[] "),
            }
        )
    for old, new in moved:
        outgoing.move_later(_actor(ctx), task.id, old, new)
    if unneeded:
        outgoing.not_needed(_actor(ctx), task.id, unneeded)
    work.save_steps(_actor(ctx), task.id, values)
    after = work.get(ctx, task.id)
    done = sum(step.state == "done" for step in after.steps)
    said = f"Saved: {done} of {len(after.steps)} steps done."
    if refused:
        said += " " + ". ".join(refused) + ". End with what you have. You're woken when it comes."
    if done == len(after.steps):
        said += "\n" + "\n".join(f"- {s.text}: {s.result or 'done'}" for s in after.steps) + "\n"
        said += f'Check it against "Done when: {after.done_when}". If that holds, call save_checkpoint with the whole answer as summary, any table first. That is all the person reads, so write it in markdown, a short heading and a list for each part, with links. That finishes the task.'
    return said


def _answered_step(db: Database, task: Task, step: WorkStep) -> bool:
    """Whether they answered after they were written to for this step, whatever went out since."""
    return bool(
        db.fetch_all(
            "SELECT 1 FROM task_answers WHERE task = ?1 AND person = ?2 AND at >="
            " (SELECT MIN(sent) FROM task_messages WHERE task = ?1 AND step = ?3)",
            (task.id, step.person, step.id),
        )
    )


def _came_for(ctx: Context, task: Task, step: WorkStep, source: str) -> bool:
    """Whether something came for a step that waits, or was here before: what's named as its source
    is looked at like anything that comes. A small model looked, found nothing, and ticked it with
    another mail as its source (GPT-6 Luna, 2026-12-27)."""
    if ctx.bus.db.fetch_all(
        "SELECT 1 FROM task_answers WHERE task = ? AND step = ?", (task.id, step.id)
    ):
        return True
    from nexusai.modules.agent import wait_checks

    about = f"{step.text} (for: {task.title})"
    return step.waits_for is not None and wait_checks.is_it(ctx, step.waits_for, about, source)


def _told(db: Database, task: Task) -> bool:
    """Whether the person answered a question in the run going on."""
    return bool(
        db.fetch_all(
            "SELECT 1 FROM channel_messages c JOIN agent_turns a ON a.session = c.session"
            " WHERE c.session = ? AND a.closed = 0 AND c.kind = 'ask' AND c.status = 'answered'"
            " AND c.time >= a.created",
            (task.chat,),
        )
    )


def by_hand(db: Database, task: Task) -> bool:
    """Whether the person's own message started the run, so what they say about a step holds."""
    return bool(
        db.fetch_all(
            "SELECT 1 FROM agent_turns WHERE session = ? AND closed = 0 AND origin = 'person'",
            (task.chat,),
        )
    )


def checkpoint(ctx: Context, task: Task, summary: str) -> str:
    summary = summary.strip()
    if not summary:
        return "Not done: say what came of it in the summary."
    if task.steps and all(step.state == "done" for step in task.steps):
        if _more_to_come(ctx.bus.db, task):
            work.note(_actor(ctx), task.id, result=summary)
            return "Saved. The person wrote more while you worked. It comes next, so the task stays open. End here."
        finish(ctx, task, summary)
        return "The task is done, and the person is told. End with one short line."
    work.note(_actor(ctx), task.id, result=summary[:4000])
    return "Saved on the task. The next run starts from it."
