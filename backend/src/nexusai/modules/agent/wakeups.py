"""Wake-ups: routines that run once, in the chat they were set in: "do this at 2:30", "when Ravi's
budget comes, carry on here", or both, whichever is first (WAKEUPS_AND_TODOS_PLAN §4-§6).

One is a `routines` row with use = 'wakeup' and the `schedules` row that times it, always written
together. One that waits for a mail or a message says so in `waits_for`, and never ends by itself.
With a time as well, whichever is first queues its one run, and the other is then settled: a queued
run ends the wait, and what came stops the clock. `routines.status` says only waiting, missed or cancelled; once it has come due, its row in
`trigger_runs` says the rest, so a run held for the model or cut off by a restart needs no undoing.
"""

import json
import re
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from nexusai.contracts.agent import PermissionMode, WaitFor, WakeUp, WakeUpList
from nexusai.kernel.database import Database, Migration
from nexusai.kernel.module import CommandError, Context
from nexusai.modules.agent import clock, delete_chat, policy, rooms, scheduler, waits, waking
from nexusai.modules.agent.context import WAKEUP, TurnRequest
from nexusai.modules.messages import store as messages_store

MIGRATION = Migration(
    "agent_wakeups_001",
    """
ALTER TABLE routines ADD COLUMN use TEXT NOT NULL DEFAULT 'routine';
ALTER TABLE routines ADD COLUMN set_by TEXT NOT NULL DEFAULT 'person';
ALTER TABLE routines ADD COLUMN session TEXT;
ALTER TABLE routines ADD COLUMN set_in_turn INTEGER;
CREATE INDEX routines_session ON routines (session);
""",
)
WAITS_MIGRATION = Migration(
    "agent_wakeups_waits_001",
    # What it waits for besides a time, and the one that came. Nothing stored changes.
    """
ALTER TABLE routines ADD COLUMN waits_for TEXT;
ALTER TABLE routines ADD COLUMN arrived TEXT;
""",
)
TOOLS = frozenset({"wake_me", "list_wakeups", "change_wakeup", "cancel_wakeup"})
# Under this it's on time: the clock wakes to the minute, and a chat may be finishing something.
LATE = timedelta(minutes=10)
# How many finished ones a list shows.
LOOKED_BACK = 50
TITLE_LENGTH = 60
_ROWS = """
SELECT r.id, r.session, r.outcome AS purpose, s.title, r.set_by, r.set_in_turn, r.created, r.status AS state,
  r.updated, r.waits_for, r.arrived, r.task, k.title AS task_title, k.status AS task_status, s.id AS schedule,
  s.date || 'T' || s.time || ':00+00:00' AS due, t.status AS run, t.started,
  t.time AS came_due, t.manual, t.error, t.turn, t.id AS run_id, t.seen, c.title AS chat
FROM routines r JOIN schedules s ON CAST(s.id AS TEXT) = r.ref
LEFT JOIN agent_sessions c ON c.id = r.session
LEFT JOIN tasks k ON k.id = r.task
LEFT JOIN trigger_runs t ON t.id = (SELECT MAX(id) FROM trigger_runs WHERE schedule = s.id)
WHERE r.use = 'wakeup' AND r.kind = 'time'"""
_ORDER = "due IS NULL, due, r.id"
_RUN_WORDS = {"pending": "queued", "skipped": "cancelled"}


# "At 11:00 PM today, ": its line says when anyway.
_WHEN = re.compile(
    r"^(?:(?:at|on|in|by|after)\s[^,;]{0,25}?(?:\d|day|night|morrow|morning|evening|noon)"
    r"|today|tonight|tomorrow)[^,;]{0,20},\s*",
    re.IGNORECASE,
)


def short(text: str) -> str:
    """A title from a longer instruction: its first thing to do, without the time."""
    text = " ".join(text.split())
    first = re.split(r"[;:.?!](?:\s|$)|,\s(?:and|then)\s", _WHEN.sub("", text))[0].strip() or text
    if len(first) > TITLE_LENGTH:
        cut = first[:TITLE_LENGTH]
        first = f"{cut.rsplit(' ', 1)[0].rstrip(' ,')}…"
    return first[:1].upper() + first[1:]


def _title(row: Any) -> str:
    # One from before titles has only the start of its instruction.
    cut = row["title"] == row["purpose"][:TITLE_LENGTH]
    return short(row["purpose"]) if cut else str(row["title"])


def _view(db: Database, row: Any) -> WakeUp:
    status = row["state"]
    if status == "waiting" and row["run"] is not None:
        status = _RUN_WORDS.get(row["run"], row["run"])
    if status == "failed" and row["task_status"] in {"done", "stopped"}:
        # The task is over, so a run of it that failed on the way needs nobody.
        status = "done"
    from nexusai.modules.agent import task_runs

    wait = _wait(row)
    return WakeUp(
        id=row["id"],
        waits_for=wait,
        waits_text=waits.describe(db, wait) if wait is not None else "",
        came=row["arrived"] is not None,
        session=row["session"],
        title=_title(row),
        purpose=row["purpose"],
        due=row["due"],
        set_by=row["set_by"],
        set_at=row["created"],
        set_in_turn=row["set_in_turn"],
        status=status,
        late=row["arrived"] is None and _after(row["started"], row["due"]) >= LATE,
        error=row["error"] if status == "failed" else None,
        turn=row["turn"],
        ran=row["started"],
        chat=row["chat"] or "",
        task=row["task"],
        task_title=row["task_title"] or "",
        starts_task=row["task"] is not None and row["purpose"] == task_runs.START,
    )


# Which of a task's wake-ups stands for it: what's going on, what went wrong, what's next, what was.
_STANDS = ("running", "queued", "failed", "missed", "waiting", "done", "cancelled")


def one_each(found: list[WakeUp]) -> list[WakeUp]:
    """A task works in several wake-ups, and a list of what Posty does has it once."""
    stands: dict[int, WakeUp] = {}
    for one in found:
        held = stands.get(one.task) if one.task is not None else None
        if one.task is not None and (
            held is None or _STANDS.index(one.status) < _STANDS.index(held.status)
            or (one.status == held.status == "done" and (one.ran or "") > (held.ran or ""))
        ):  # fmt: skip
            stands[one.task] = one
    return [one for one in found if one.task is None or stands[one.task] is one]


def _wait(row: Any) -> WaitFor | None:
    return WaitFor.model_validate_json(row["waits_for"]) if row["waits_for"] else None


def _saved(wait: WaitFor | None) -> str | None:
    return wait.model_dump_json(exclude_defaults=True) if wait is not None else None


def _clock(due: datetime | None) -> tuple[str, str | None, int, str | None]:
    """Its schedule's time, date, enabled and next run. With no time, the clock never starts it."""
    if due is None:
        return "", None, 0, None
    return f"{due:%H:%M}", f"{due:%Y-%m-%d}", 1, due.isoformat()


def _after(moment: str | None, due: str | None) -> timedelta:
    if moment is None or due is None:
        return timedelta()
    return datetime.fromisoformat(moment) - datetime.fromisoformat(due)


def _row(db: Database, identifier: int) -> Any:
    rows = db.fetch_all(f"{_ROWS} AND r.id = ?", (identifier,))
    return rows[0] if rows else None


def listing(db: Database, session: str) -> WakeUpList:
    rows = db.fetch_all(f"{_ROWS} AND r.session = ? ORDER BY {_ORDER}", (session,))
    return WakeUpList(wakeups=[_view(db, row) for row in rows])


def everywhere(db: Database) -> WakeUpList:
    """Every chat's that still waits, runs or needs the person: a missed one until it's run, moved
    or cancelled, a failed one until they've looked."""
    rows = db.fetch_all(f"{_ROWS} AND r.status != 'cancelled' ORDER BY {_ORDER}")
    found = [(row, _view(db, row)) for row in rows]
    return WakeUpList(
        wakeups=[
            view
            for row, view in found
            if view.status in {"waiting", "queued", "running", "missed"}
            or (view.status == "failed" and not row["seen"])
        ]
    )


def finished(db: Database) -> WakeUpList:
    """Every chat's that ran, newest first, for looking back."""
    rows = db.fetch_all(
        f"{_ROWS} AND r.status != 'cancelled'"
        " AND (t.status = 'done' OR (t.status = 'failed' AND t.seen = 1)) ORDER BY t.id DESC LIMIT ?",
        (LOOKED_BACK,),
    )
    return WakeUpList(wakeups=[_view(db, row) for row in rows])


def between(db: Database, start: str, end: str) -> list[tuple[WakeUp, str]]:
    """Those whose run started, or whose time is, between two moments, for the day's ruler."""
    rows = db.fetch_all(f"{_ROWS} AND r.status != 'cancelled' ORDER BY {_ORDER}")
    found = []
    for row in rows:
        # One that waits for something has no place in the day until it comes.
        when = row["started"] or row["due"] or row["came_due"]
        if when and datetime.fromisoformat(start) <= datetime.fromisoformat(
            when
        ) < datetime.fromisoformat(end):
            found.append((_view(db, row), when))
    return found


def seen(ctx: Context, identifier: int) -> None:
    """They opened its chat, so one that failed no longer needs them."""
    with ctx.bus.unit_of_work() as work:
        found = get(ctx.bus.db, identifier)
        work.tx.execute(
            "UPDATE trigger_runs SET seen = 1 WHERE id = ?",
            (_row(ctx.bus.db, identifier)["run_id"],),
        )
        _changed(ctx, work, identifier, found.session)


def get(db: Database, identifier: int) -> WakeUp:
    row = _row(db, identifier)
    if row is None:
        raise CommandError("wakeup.not_found", "That wake-up no longer exists.", 404)
    return _view(db, row)


def _changed(ctx: Context, work: Any, identifier: int, session: str) -> None:
    work.emit(
        "wakeups.changed",
        {"id": identifier, "session": session},
        source=ctx.actor,
        trace_id=ctx.trace_id,
    )


# Setting and cancelling


def allowed(db: Database, session: str) -> bool:
    """Whether this chat's run may set, see or cancel wake-ups: the person's own chat or a room's,
    and never a run that goes back to a mention, whose words are other people's."""
    if rooms.from_mention(db, session):
        return False
    return delete_chat.is_own(db, session) or rooms.room_of(db, session) is not None


def due_at(when: str | None, minutes: int | None) -> datetime:
    """The moment asked for, in UTC, on a whole minute and never before it was asked for."""
    now = datetime.now(UTC)
    if (when is None) == (minutes is None):
        raise CommandError("wakeup.when", "Give either when or minutes, and only one of them.", 422)
    try:
        if minutes is not None:
            due = now + timedelta(minutes=minutes)
        else:
            parsed = datetime.fromisoformat(str(when).strip())
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=ZoneInfo(scheduler.system_timezone()))
            due = parsed.astimezone(UTC)
        if due.second or due.microsecond:
            due = due.replace(second=0, microsecond=0) + timedelta(minutes=1)
    except (ValueError, OverflowError) as error:
        raise CommandError(
            "wakeup.when",
            f"{when or minutes!r} isn't a time it can wake at. Use when as YYYY-MM-DDTHH:MM in the"
            " person's local time, like 2031-05-01T09:00, or minutes from now.",
            422,
        ) from error
    if due <= now:
        raise CommandError(
            "wakeup.past",
            f"{clock.local(due.isoformat())} has already passed. Give a time after now,"
            f" {clock.local(now.isoformat())}.",
            422,
        )
    return due


def check_waiting(ctx: Context, session: str) -> None:
    waiting = sum(w.status in {"waiting", "queued"} for w in listing(ctx.bus.db, session).wakeups)
    if waiting >= ctx.config.wakeups.max_waiting:
        raise CommandError(
            "wakeup.too_many",
            f"This chat already has {waiting} wake-ups waiting, the most it can have. Cancel one"
            " first, or do more in one of them.",
            429,
        )


def check_limits(ctx: Context, session: str) -> None:
    check_waiting(ctx, session)
    db, limits = ctx.bus.db, ctx.config.wakeups
    in_a_row = db.fetch_all(
        "SELECT COUNT(*) AS n FROM routines WHERE use = 'wakeup' AND session = ?"
        " AND set_in_turn > (SELECT COALESCE(MAX(id), 0) FROM agent_turns WHERE session = ?"
        " AND origin IN ('person', 'room'))",
        (session, session),
    )[0]["n"]
    if in_a_row >= limits.max_in_a_row:
        raise CommandError(
            "wakeup.in_a_row",
            f"{in_a_row} wake-ups were set here one after another without the person writing, the"
            " most allowed. Say what's still open and stop; it can go on once they write.",
            429,
        )


def add(
    ctx: Context,
    session: str,
    purpose: str,
    due: datetime | None,
    person_asked: bool,
    wait: WaitFor | None = None,
    title: str = "",
) -> WakeUp:
    db = ctx.bus.db
    # Together, so two set at once can't both be the last one allowed.
    with db.serialized():
        check_limits(ctx, session)
        turn = rooms.latest_run(db, session)
        # Only a run the person started can be carrying out what they asked.
        asked = person_asked and turn is not None and turn["origin"] in rooms.BY_HAND
        now = datetime.now(UTC).isoformat()
        # One set in a task's chat is part of that task.
        found = db.fetch_all(
            "SELECT id FROM tasks WHERE chat = ? AND started IS NOT NULL", (session,)
        )
        task = found[0]["id"] if found else None
        with ctx.bus.unit_of_work() as work:
            schedule = work.tx.execute(
                "INSERT INTO schedules (title, prompt, kind, every, time, date, enabled, next_run,"
                " timezone, created, updated) VALUES (?, '', ?, 'once', ?, ?, ?, ?, 'UTC', ?, ?)",
                (
                    short(title or purpose),
                    scheduler.WAKEUP_KIND,
                    *_clock(due),
                    now,
                    now,
                ),
            ).lastrowid
            identifier = work.tx.execute(
                "INSERT INTO routines (kind, ref, use, outcome, status, set_by, session,"
                " set_in_turn, created, updated, waits_for, task)"
                " VALUES ('time', ?, 'wakeup', ?, 'waiting', ?, ?, ?, ?, ?, ?, ?)",
                (
                    str(schedule),
                    purpose,
                    "person" if asked else "posty",
                    session,
                    turn["id"] if turn is not None else None,
                    now,
                    now,
                    _saved(wait),
                    task,
                ),
            ).lastrowid
            _changed(ctx, work, int(identifier or 0), session)
        return get(db, int(identifier or 0))


def add_for_task(ctx: Context, session: str, task: int, purpose: str, due: datetime | None) -> None:
    """One the app sets for a task (task_runs.py): at a time, or, without one, straight away."""
    now = datetime.now(UTC)
    with ctx.bus.unit_of_work() as work:
        schedule = work.tx.execute(
            "INSERT INTO schedules (title, prompt, kind, every, time, date, enabled, next_run,"
            " timezone, created, updated) VALUES (?, '', ?, 'once', ?, ?, ?, ?, 'UTC', ?, ?)",
            (purpose, scheduler.WAKEUP_KIND, *_clock(due or now), now.isoformat(), now.isoformat()),
        ).lastrowid
        identifier = work.tx.execute(
            "INSERT INTO routines (kind, ref, use, outcome, status, set_by, session, created,"
            " updated, task) VALUES ('time', ?, 'wakeup', ?, 'waiting', 'app', ?, ?, ?, ?)",
            (str(schedule), purpose, session, now.isoformat(), now.isoformat(), task),
        ).lastrowid
        if due is None:
            _stop_clock(work.tx, int(schedule or 0))
            _queue(work.tx, uuid.uuid4().hex, int(schedule or 0), manual=False)
        _changed(ctx, work, int(identifier or 0), session)


def drop(ctx: Context, identifier: int) -> None:
    """One of a task's that's no longer needed goes without a trace, unless it already runs."""
    with ctx.bus.unit_of_work() as work:
        row = _row(ctx.bus.db, identifier)
        if row is None or row["run"] not in {None, "pending"}:
            return
        work.tx.execute("DELETE FROM trigger_runs WHERE schedule = ?", (row["schedule"],))
        work.tx.execute("DELETE FROM schedules WHERE id = ?", (row["schedule"],))
        work.tx.execute("DELETE FROM routines WHERE id = ?", (identifier,))
        _changed(ctx, work, identifier, row["session"])


def _own(found: WakeUp) -> None:
    """One the app set for a task follows the task, which would only set it again."""
    if found.task is not None and found.set_by == "app":
        raise CommandError(
            "wakeup.task", f"It belongs to the task {found.task_title}. Change that instead.", 409
        )


def cancel(ctx: Context, identifier: int) -> None:
    with ctx.bus.unit_of_work() as work:
        found = get(ctx.bus.db, identifier)
        if found.status == "cancelled":
            return
        _own(found)
        if found.status == "running":
            raise CommandError(
                "wakeup.running", "It's already running. Stop the chat to stop it.", 409
            )
        if found.status in {"done", "failed"}:
            raise CommandError("wakeup.over", "It has already run.", 409)
        schedule = _row(ctx.bus.db, identifier)["schedule"]
        _set_state(work.tx, identifier, "cancelled")
        _stop_clock(work.tx, schedule)
        work.tx.execute(
            "UPDATE trigger_runs SET status = 'skipped', error = 'Cancelled'"
            " WHERE schedule = ? AND status = 'pending'",
            (schedule,),
        )
        _changed(ctx, work, identifier, found.session)


def undo(ctx: Context, identifier: int) -> None:
    """Takes a Cancel back: it waits again for the time it had. One whose time has passed stays
    cancelled, so taking back a Cancel never starts anything."""
    db = ctx.bus.db
    # Together, so two put back at once can't both be the last one allowed.
    with db.serialized():
        found = get(db, identifier)
        if found.status == "waiting":
            return
        if found.status != "cancelled":
            raise CommandError("wakeup.changed", "It isn't cancelled.", 409)
        if found.due and datetime.fromisoformat(found.due) <= datetime.now(UTC):
            raise CommandError(
                "wakeup.past",
                f"Its time, {clock.local(found.due)}, has passed. Ask for a new one.",
                409,
            )
        check_waiting(ctx, found.session)
        schedule = _row(db, identifier)["schedule"]
        with ctx.bus.unit_of_work() as work:
            _set_state(work.tx, identifier, "waiting")
            # What came to the cancelled run didn't come to this one.
            work.tx.execute("UPDATE routines SET arrived = NULL WHERE id = ?", (identifier,))
            work.tx.execute(
                "UPDATE schedules SET enabled = ?, next_run = ? WHERE id = ?",
                (int(found.due is not None), found.due, schedule),
            )
            # A Run now cancelled before it started: left here, it would read as this one's run.
            work.tx.execute(
                "DELETE FROM trigger_runs WHERE schedule = ? AND status = 'skipped'", (schedule,)
            )
            _changed(ctx, work, identifier, found.session)


def change(
    ctx: Context,
    identifier: int,
    purpose: str | None = None,
    due: datetime | None = None,
    wait: WaitFor | None = None,
    title: str | None = None,
) -> WakeUp:
    """Changes one that hasn't run: waiting, held by a busy chat, or missed. A new time or wait
    starts it over; new words alone leave it where it is."""
    db = ctx.bus.db
    # Together, so it can't start while it's being changed.
    with db.serialized():
        row = _row(db, identifier)
        found = get(db, identifier)
        if found.status not in {"waiting", "queued", "missed"}:
            raise CommandError(
                "wakeup.changed",
                {
                    "running": "It's already running.",
                    "cancelled": "It was cancelled. Undo that first, or ask for a new one.",
                }.get(found.status, "It has already run."),
                409,
            )
        _own(found)
        moves = due is not None or wait is not None
        if found.status == "missed" and moves:
            check_waiting(ctx, found.session)
        with ctx.bus.unit_of_work() as work:
            if purpose is not None:
                work.tx.execute(
                    "UPDATE routines SET outcome = ? WHERE id = ?", (purpose, identifier)
                )
            if title or purpose:
                work.tx.execute(
                    "UPDATE schedules SET title = ? WHERE id = ?",
                    (short(title or purpose or ""), row["schedule"]),
                )
            if moves:
                _set_state(work.tx, identifier, "waiting")
                work.tx.execute(
                    "UPDATE routines SET waits_for = ?, arrived = NULL WHERE id = ?",
                    (_saved(wait), identifier),
                )
                work.tx.execute(
                    "UPDATE schedules SET time = ?, date = ?, enabled = ?, next_run = ?"
                    " WHERE id = ?",
                    (*_clock(due), row["schedule"]),
                )
                # Left here, the old one's row would read as this one's run.
                work.tx.execute(
                    "DELETE FROM trigger_runs WHERE schedule = ?"
                    " AND status IN ('pending', 'skipped')",
                    (row["schedule"],),
                )
            _changed(ctx, work, identifier, found.session)
        return get(db, identifier)


def run_now(ctx: Context, identifier: int) -> None:
    """Without waiting for its time, or after it was missed or failed."""
    with ctx.bus.unit_of_work() as work:
        found = get(ctx.bus.db, identifier)
        if found.status not in {"waiting", "missed", "failed"}:
            raise CommandError(
                "wakeup.changed",
                {
                    "queued": "It's already waiting for the chat to be free.",
                    "running": "It's already running.",
                    "cancelled": "It was cancelled.",
                }.get(found.status, "It has already run."),
                409,
            )
        schedule = _row(ctx.bus.db, identifier)["schedule"]
        _set_state(work.tx, identifier, "waiting")
        _stop_clock(work.tx, schedule)
        _queue(work.tx, uuid.uuid4().hex, schedule, manual=True)
        _changed(ctx, work, identifier, found.session)


def _set_state(tx: Any, identifier: int, state: str) -> None:
    tx.execute(
        "UPDATE routines SET status = ?, updated = ? WHERE id = ?",
        (state, datetime.now(UTC).isoformat(), identifier),
    )


def _stop_clock(tx: Any, schedule: int) -> None:
    tx.execute("UPDATE schedules SET enabled = 0, next_run = NULL WHERE id = ?", (schedule,))


def _queue(tx: Any, event: str, schedule: int, manual: bool) -> None:
    tx.execute(
        "INSERT OR IGNORE INTO trigger_runs (trigger, event, time, status, schedule, manual)"
        " VALUES ('schedule', ?, ?, 'pending', ?, ?)",
        (event, datetime.now(UTC).isoformat(), schedule, int(manual)),
    )


def delete_with(tx: Any, chats: list[str]) -> None:
    """A deleted chat's wake-ups go with it: nothing may wake a chat that's gone."""
    marks = ",".join("?" * len(chats))
    turns = f"SELECT id FROM agent_turns WHERE session IN ({marks})"  # noqa: S608
    refs = (
        f"SELECT CAST(ref AS INTEGER) FROM routines WHERE use = 'wakeup' AND session IN ({marks})"  # noqa: S608
    )
    tx.execute(
        "UPDATE trigger_runs SET status = 'skipped', error = 'The chat was deleted.'"  # noqa: S608
        f" WHERE status = 'pending' AND schedule IN ({refs})",
        chats,
    )
    tx.execute(f"DELETE FROM schedules WHERE id IN ({refs})", chats)  # noqa: S608
    tx.execute(f"DELETE FROM routines WHERE use = 'wakeup' AND session IN ({marks})", chats)  # noqa: S608
    # One set in a chat since archived and deleted carries on in its newer chat.
    tx.execute(f"UPDATE routines SET set_in_turn = NULL WHERE set_in_turn IN ({turns})", chats)  # noqa: S608


# Coming due and starting


def came_due(ctx: Context, event: str, schedule: int) -> bool:
    """The clock's word that a wake-up's time came: one run, once, however often it's told.
    False when the schedule isn't a wake-up's."""
    with ctx.bus.unit_of_work() as work:
        rows = ctx.bus.db.fetch_all(f"{_ROWS} AND s.id = ?", (schedule,))
        if not rows:
            return False
        # Moved to a later time between coming due and this: the later one stands.
        due = rows[0]["due"]
        moved = due is None or datetime.fromisoformat(due) > datetime.now(UTC)
        if rows[0]["state"] == "waiting" and rows[0]["run"] is None and not moved:
            _queue(work.tx, event, schedule, manual=False)
            _changed(ctx, work, rows[0]["id"], rows[0]["session"])
    return True


def waiting(db: Database) -> list[tuple[int, WaitFor, str, str]]:
    """Those that wait for something to come: which, for what, since when, and what they'll do."""
    return [
        (row["id"], wait, row["updated"], row["purpose"])
        for row in db.fetch_all(f"{_ROWS} AND r.waits_for IS NOT NULL AND r.status = 'waiting' AND t.id IS NULL")
        if (wait := _wait(row)) is not None
    ]  # fmt: skip


def arrived(ctx: Context, identifier: int, key: str, what: dict[str, Any]) -> bool:
    """What it waited for came: its one run. Told again, or once it was cancelled, moved or run,
    nothing happens."""
    with ctx.bus.unit_of_work() as work:
        row = _row(ctx.bus.db, identifier)
        if row is None or not row["waits_for"] or row["state"] != "waiting" or row["run"]:
            return False
        work.tx.execute(
            "UPDATE routines SET arrived = ? WHERE id = ?", (json.dumps(what), identifier)
        )
        _stop_clock(work.tx, row["schedule"])
        # One thing that came can answer several waits, and a run's event is unique.
        _queue(work.tx, f"{key}:{identifier}", row["schedule"], manual=False)
        _changed(ctx, work, identifier, row["session"])
    return True


def run_waiting(ctx: Context, runtime: Any, session: str) -> bool:
    """What came due while this chat was busy goes next. True when one started."""
    rows = ctx.bus.db.fetch_all(f"{_ROWS} AND r.session = ? AND t.status = 'pending'", (session,))
    return any(start(ctx, runtime, row["schedule"]) for row in rows)


def start(ctx: Context, runtime: Any, schedule: int, ready: Any = lambda: True) -> bool:
    """Starts a wake-up that came due, in its chat, unless it was missed or the chat is busy."""
    from nexusai.modules.agent import task_runs
    from nexusai.modules.planner import work as tasks

    db = ctx.bus.db
    able = ready()
    with waking.starting:
        # Outside the lock on the database: what goes out with a task's start is sent here.
        if able and not _begin_task(ctx, runtime, schedule):
            return False
        # Read and answered together, so a chat deleted meanwhile isn't opened again for this.
        with db.serialized():
            rows = db.fetch_all(f"{_ROWS} AND s.id = ? AND t.status = 'pending'", (schedule,))
            if not rows:
                return False
            row = rows[0]
            identifier, session = row["id"], row["session"]
            late = _after(datetime.now(UTC).isoformat(), row["due"])
            on_task = tasks.find(ctx, row["task"]) if row["task"] is not None else None
            # A task catches up on what it missed, however long the app was closed.
            most = timedelta(hours=ctx.config.wakeups.missed_after_hours)
            # Only the clock can be missed: what came is still news.
            if not (row["manual"] or row["arrived"]) and row["task"] is None and late >= most:
                with ctx.bus.unit_of_work() as work:
                    _set_state(work.tx, identifier, "missed")
                    _settle_waiting(work.tx, schedule, "skipped", "Missed: the time had passed.")
                    _changed(ctx, work, identifier, session)
                return False
            if runtime.active_turn(session) is not None or not able:
                return False
            if row["task"] is not None and (on_task is None or not task_runs.going(on_task)):
                drop(ctx, identifier)
                return False
            remind: list[str] = []
            if on_task is not None and row["set_by"] == "app" and row["purpose"] == task_runs.NUDGE:
                remind = [person.name for person in task_runs.nudge_waits(ctx, on_task)]
                if not remind:
                    drop(ctx, identifier)
                    return False
            mode = task_runs.mode_of(db, on_task) if on_task is not None else _mode(db, row)
            session, moved = waking.chat(runtime, session, _title(row), "session")
            if moved:
                with db.transaction() as tx:
                    # What the old chat had read still counts: this carries on from it.
                    tx.execute(
                        "UPDATE agent_sessions SET untrusted = COALESCE("
                        "(SELECT untrusted FROM agent_sessions WHERE id = ?), 1) WHERE id = ?",
                        (row["session"], session),
                    )
                    tx.execute(
                        "UPDATE routines SET session = ? WHERE id = ?", (session, identifier)
                    )
                if on_task is not None:
                    tasks.note(ctx, on_task.id, chat=session)
        text = row["purpose"]
        if moved:
            text += "\n\nThe chat this was set in was archived, so it carries on here."
        room = rooms.room_of(db, session)
        arrived = json.loads(row["arrived"]) if row["arrived"] else None
        # A room's chat: where it is and how to answer, as for a message typed there.
        task = [rooms.context_text(db, room)] if room is not None else []
        if arrived is not None:
            task.append(waits.arrived_text(ctx, arrived))
            with db.transaction() as tx:
                tx.execute("UPDATE agent_sessions SET untrusted = 1 WHERE id = ?", (session,))
        read: list[int] = []
        threads: list[int] = [arrived["thread"]] if arrived and "thread" in arrived else []
        if on_task is not None:
            text = task_runs.trigger(db, on_task.id) or text
            came_in, read, more = task_runs.arrivals(ctx, on_task.id)
            threads += more
            if came_in:
                task.append(came_in)
                with db.transaction() as tx:
                    tx.execute("UPDATE agent_sessions SET untrusted = 1 WHERE id = ?", (session,))
            if remind:
                task.append(f"Not answered yet, and due a reminder now: {', '.join(remind)}.")

        def claim(tx: Any, turn: int) -> None:
            claimed = tx.execute(
                "UPDATE trigger_runs SET status = 'running', session = ?, turn = ?, started = ?,"
                " error = NULL WHERE schedule = ? AND status = 'pending'",
                (session, turn, datetime.now(UTC).isoformat(), schedule),
            )
            if claimed.rowcount != 1:
                raise CommandError("wakeup.changed", "It was cancelled before it started.", 409)
            # Asked for again after it was missed or cancelled (Retry in the agents' queue).
            _set_state(tx, identifier, "waiting")
            for answer in read:
                tx.execute("UPDATE task_answers SET seen = ? WHERE id = ?", (turn, answer))

        started, why = waking.begin(
            runtime,
            TurnRequest(
                session,
                text,
                WAKEUP,
                f"Wake-up: {_title(row)}",
                task="\n\n".join(task),
                cause=f"wakeup:{identifier}",
                context={
                    "wakeup": identifier,
                    "set_in_turn": row["set_in_turn"],
                    "permission_preset": mode.model_dump(),
                    **({"room": room} if room is not None else {}),
                    **_send(db, row, room),
                    **({"threads": threads} if threads else {}),
                },
            ),
            claim,
        )
        if started or why is not None:
            with ctx.bus.unit_of_work() as work:
                if why is not None:
                    _settle_waiting(work.tx, schedule, "failed", why)
                _changed(ctx, work, identifier, session)
        return started


def _begin_task(ctx: Context, runtime: Any, schedule: int) -> bool:
    """A task whose start this is begins now. False when that left nothing for a run to do."""
    from nexusai.modules.agent import task_runs
    from nexusai.modules.planner import work as tasks

    rows = ctx.bus.db.fetch_all(f"{_ROWS} AND s.id = ? AND t.status = 'pending'", (schedule,))
    row = rows[0] if rows else None
    if row is None or row["task"] is None or row["purpose"] == task_runs.NUDGE:
        return True
    task = tasks.find(ctx, row["task"])
    if task is None or not task_runs.going(task) or runtime.active_turn(row["session"]) is not None:
        return True
    if task_runs.begin(ctx, task):
        return True
    drop(ctx, row["id"])
    return False


def _settle_waiting(tx: Any, schedule: int, status: str, error: str) -> None:
    tx.execute(
        "UPDATE trigger_runs SET status = ?, error = ? WHERE schedule = ? AND status = 'pending'",
        (status, error, schedule),
    )


def _send(db: Database, row: Any, room: int | None) -> dict[str, Any]:
    """How a wake-up in a chat sends there: as the run that set it did, and Auto only while the
    chat still has something on Auto."""
    turns = db.fetch_all("SELECT context FROM agent_turns WHERE id = ?", (row["set_in_turn"],))
    send = json.loads(turns[0]["context"] or "{}").get("send") if turns else None
    if room is None or not send or send.get("room") != room:
        return {}
    found = messages_store.get_room(db, room)
    rules = messages_store.rules_of(db, found)
    now = "auto" in (rules.posty, rules.messaged if found["kind"] == "direct" else rules.tagged)
    return {"send": {"room": room, "level": send["level"] if now else "ask"}}


def _mode(db: Database, row: Any) -> PermissionMode:
    """The stricter of the chat's mode now and the one it was set in: waking up is never a way to
    get more permission. With nothing left to say what it was set in, it only reads."""
    now = policy.mode_for_context(db, {})
    turns = db.fetch_all("SELECT context FROM agent_turns WHERE id = ?", (row["set_in_turn"],))
    then = (
        policy.mode_for_context(db, json.loads(turns[0]["context"] or "{}"))
        if turns
        else policy.permission_mode("plan")
    )
    return min(
        now, then, key=lambda mode: (not mode.read_only, not mode.confirm_actions, mode.yolo)
    )


def ended(ctx: Context, turn: int) -> None:
    """Its run is over and settled: whoever shows it looks again."""
    rows = ctx.bus.db.fetch_all(f"{_ROWS} AND t.turn = ?", (turn,))
    if rows:
        with ctx.bus.unit_of_work() as work:
            _changed(ctx, work, rows[0]["id"], rows[0]["session"])


def note(db: Database, identifier: int, template: str) -> str:
    """Why it woke, with when and by whom it was set (§5.3)."""
    row = _row(db, identifier)
    if row is None:
        return "A wake-up set in this chat came due. The person may not be here."
    if row["task"] is not None and row["set_by"] == "app":
        return f"The app woke you for the task: {row['purpose'][0].lower()}{row['purpose'][1:]}. Go on with it."
    said = template.format(
        when=clock.local(row["created"]),
        who="the person" if row["set_by"] == "person" else "you",
        purpose=row["purpose"],
    )
    wait = _wait(row)
    at = clock.local(row["due"]) if row["due"] else ""
    if wait is not None:
        what = waits.describe(db, wait)
        if at:
            said += f"\n\nIt was set for {at} or for something to come, whichever was first."
        if row["arrived"]:
            return f"{said}\n\nIt waited for this, and it came: {what}. It's given below as data."
        if row["manual"] or not at:
            return (
                f"{said}\n\nIt was waiting for this: {what}. It hasn't come; the person ran it now."
            )
        # It may have come while the app was closed, before the mail or messages were fetched.
        said += (
            f" The time came first. It was also waiting for this: {what}. That hasn't been seen"
            " to come, so look before saying it didn't."
        )
    if _after(row["started"], row["due"]) < LATE:
        return said
    # Only when the clock itself was late; a busy chat or a Run now is just late.
    closed = not row["manual"] and _after(row["came_due"], row["due"]) >= LATE
    return f"{said}\n\nIt was due at {at}{'; the app was closed' if closed else ''}."


def starts(one: WakeUp) -> str:
    """When it starts, in words: its time, what it waits for, or whichever of the two is first."""
    if one.due is None:
        return one.waits_text
    if not one.waits_text:
        return clock.local(one.due)
    return f"{clock.local(one.due)} or {one.waits_text[0].lower()}{one.waits_text[1:]}, whichever is first"
