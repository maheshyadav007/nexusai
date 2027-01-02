"""One timer for whatever's due next, so nothing polls. Missed work happens on the next wake.

The clock only says something came due. Starting the agent is the same as for any other event.
"""

import calendar
import os
import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import structlog
from tzlocal import get_localzone_name

from nexusai.contracts.agent import Schedule, ScheduleRow
from nexusai.kernel.database import Migration
from nexusai.kernel.module import CommandError, Context
from nexusai.modules.agent import channel, checks, rooms
from nexusai.modules.planner import habits
from nexusai.modules.planner import module as planner

log = structlog.get_logger()
MIGRATION = Migration(
    "agent_schedule_001",
    """
CREATE TABLE schedules (
  id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, prompt TEXT NOT NULL, kind TEXT NOT NULL, every TEXT NOT NULL, time TEXT NOT NULL,
  weekday INTEGER NOT NULL DEFAULT 0, date TEXT, enabled INTEGER NOT NULL DEFAULT 1, token_limit INTEGER NOT NULL DEFAULT 0,
  next_run TEXT, last_run TEXT, last_session TEXT);
CREATE TABLE agent_defaults (key TEXT PRIMARY KEY, value TEXT NOT NULL);
""",
)
TIMES_MIGRATION = Migration(
    "agent_schedule_times_001",
    """
ALTER TABLE schedules ADD COLUMN created TEXT;
ALTER TABLE schedules ADD COLUMN updated TEXT;
""",
)
# A closed laptop can skip any timer, so the wait is capped and the clock is re-read on waking.
LONGEST_SLEEP_SECONDS = 60
OVERDUE_NOTICE_KIND = "overdue"
CONTEXT_MIGRATION = Migration(
    "agent_schedule_context_001",
    """
ALTER TABLE schedules ADD COLUMN context_mode TEXT;
ALTER TABLE schedules ADD COLUMN keep_messages INTEGER;
INSERT INTO schedules (title, prompt, kind, every, time, enabled) VALUES ('Mail agent, hourly', '', 'mail-hourly', 'hour', '00:00', 0);
""",
)


BUILT_IN_MIGRATION = Migration(
    "agent_schedule_built_in_001",
    """
INSERT INTO schedules (title, prompt, kind, every, time, enabled) VALUES ('Morning brief', '', 'mail-brief', 'day', '08:30', 1);
INSERT INTO schedules (title, prompt, kind, every, weekday, time, enabled) VALUES ('Inbox review', '', 'mail-review', 'week', 0, '09:00', 1);
""",
)
RELIABILITY_MIGRATION = Migration(
    "agent_schedule_reliability_001",
    "ALTER TABLE work_board ADD COLUMN overdue_notified_at TEXT;"
    "ALTER TABLE trigger_runs ADD COLUMN manual INTEGER NOT NULL DEFAULT 0;"
    "ALTER TABLE trigger_runs ADD COLUMN completed_through TEXT;"
    "ALTER TABLE schedules ADD COLUMN timezone TEXT NOT NULL DEFAULT '';",
)
# Overdue notices follow tasks, not the retired work board. What's already overdue counts as told.
TASK_OVERDUE_MIGRATION = Migration(
    "agent_task_overdue_001",
    "ALTER TABLE tasks ADD COLUMN overdue_notified_for TEXT;"
    "UPDATE tasks SET overdue_notified_for = due"
    " WHERE due IS NOT NULL AND due < date('now', 'localtime');",
)
CADENCE_MIGRATION = Migration(
    "agent_schedule_cadence_001",
    "ALTER TABLE schedules ADD COLUMN month_day INTEGER NOT NULL DEFAULT 1;"
    "ALTER TABLE schedules ADD COLUMN month INTEGER NOT NULL DEFAULT 1;"
    "ALTER TABLE schedules ADD COLUMN until TEXT;",
)
FOLLOW_UP_NOTICE_KIND = "follow-up"
BRIEF_KIND = "mail-brief"
# What the app runs for itself, which the person turns on and off in Settings.
NIGHT_KIND = "night-shift"
BUILT_IN_KINDS = ("mail-hourly", BRIEF_KIND, NIGHT_KIND)
# Times a wake-up, which shows in its chat (wakeups.py) and nowhere routines do.
WAKEUP_KIND = "wakeup"
NOT_ROUTINES = (*BUILT_IN_KINDS, WAKEUP_KIND)


def system_timezone() -> str:
    try:
        candidate = os.environ.get("TZ") or get_localzone_name()
        ZoneInfo(candidate)
        return candidate
    except ZoneInfoNotFoundError, ValueError, OSError, RuntimeError, LookupError:
        return "UTC"


def next_scheduled_run(schedule: Schedule, after: datetime) -> str | None:
    zone = ZoneInfo(schedule.timezone or system_timezone())
    instant = after if after.tzinfo else after.replace(tzinfo=ZoneInfo(system_timezone()))
    local = instant.astimezone(zone).replace(tzinfo=None)
    candidate = next_run_after(schedule, local)
    if candidate is None:
        return None
    # Ambiguous times use the first occurrence. Nonexistent times advance by the DST gap.
    result = datetime.fromisoformat(candidate).replace(tzinfo=zone, fold=0).astimezone(UTC)
    while schedule.every != "once" and result <= instant.astimezone(UTC):
        next_value = next_run_after(schedule, datetime.fromisoformat(candidate))
        if next_value is None:
            return None
        candidate = next_value
        result = datetime.fromisoformat(candidate).replace(tzinfo=zone, fold=0).astimezone(UTC)
    if schedule.until and candidate[:10] > schedule.until:
        return None
    return result.isoformat()


def upcoming(schedule: Schedule) -> str:
    """Its next run, refused when there is none: a time that has passed must neither run at once
    nor sit there switched on."""
    now = datetime.now(UTC)
    found = next_scheduled_run(schedule, now)
    if found is None:
        raise CommandError(
            "schedule.never", "It would never run again. Pick a later end date first.", 422
        )
    if datetime.fromisoformat(found) <= now:
        raise CommandError("schedule.past", "That time has passed. Pick a later one.", 422)
    return found


def initialize_timezones(ctx: Context) -> None:
    zone = system_timezone()
    with ctx.bus.db.transaction() as tx:
        for row in tx.execute("SELECT id,next_run FROM schedules WHERE timezone='' ").fetchall():
            value = datetime.fromisoformat(row["next_run"]) if row["next_run"] else None
            if value and value.tzinfo is None:
                value = value.replace(tzinfo=ZoneInfo(zone))
            tx.execute(
                "UPDATE schedules SET timezone=?,next_run=? WHERE id=?",
                (zone, value.astimezone(UTC).isoformat() if value else None, row["id"]),
            )


def _local_now() -> datetime:
    # Preserve the OS offset: losing it can reinterpret local wall time as UTC.
    return datetime.now().astimezone().replace(second=0, microsecond=0)


SATURDAY = 5


def _on_day(year: int, month: int, day: int, at: datetime) -> datetime:
    """A day of the month that's past its end means the last day, so the 31st runs every month."""
    return at.replace(year=year, month=month, day=min(day, calendar.monthrange(year, month)[1]))


def next_run_after(schedule: Schedule, after: datetime) -> str | None:
    """The first local wall time strictly after `after`, as YYYY-MM-DDTHH:MM."""
    hour, minute = map(int, schedule.time.split(":"))
    if schedule.every == "once":
        if not schedule.date:
            return None
        return f"{schedule.date}T{schedule.time}"
    if schedule.every == "hour":
        candidate = after.replace(minute=minute, second=0, microsecond=0)
        if candidate <= after:
            candidate += timedelta(hours=1)
        return candidate.strftime("%Y-%m-%dT%H:%M")
    candidate = after.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if schedule.every == "week":
        candidate += timedelta(days=(schedule.weekday - candidate.weekday()) % 7)
        if candidate <= after:
            candidate += timedelta(weeks=1)
    elif schedule.every == "month":
        candidate = _on_day(
            candidate.year, candidate.month, schedule.month_day, candidate.replace(day=1)
        )
        if candidate <= after:
            year, month = (
                (candidate.year + 1, 1)
                if candidate.month == 12
                else (candidate.year, candidate.month + 1)
            )
            candidate = _on_day(year, month, schedule.month_day, candidate.replace(day=1))
    elif schedule.every == "year":
        candidate = _on_day(
            candidate.year, schedule.month, schedule.month_day, candidate.replace(day=1)
        )
        if candidate <= after:
            candidate = _on_day(
                candidate.year + 1, schedule.month, schedule.month_day, candidate.replace(day=1)
            )
    else:
        if candidate <= after:
            candidate += timedelta(days=1)
        while schedule.every == "weekdays" and candidate.weekday() >= SATURDAY:
            candidate += timedelta(days=1)
    return candidate.strftime("%Y-%m-%dT%H:%M")


WEEKDAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def _ordinal(day: int) -> str:
    suffix = "th" if 11 <= day <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(day % 10, "th")
    return f"{day}{suffix}"


def describe(schedule: Schedule) -> str:
    """When it runs, in the words a person would use: "every Friday at 17:00, until 2026-12-31"."""
    at = schedule.time
    month_day = (
        "the last day" if schedule.month_day == 31 else f"the {_ordinal(schedule.month_day)}"
    )
    words = {
        "once": f"once, on {schedule.date} at {at}",
        "hour": f"every hour at {at[3:]} past",
        "day": f"every day at {at}",
        "weekdays": f"every weekday (Monday to Friday) at {at}",
        "week": f"every {WEEKDAY_NAMES[schedule.weekday]} at {at}",
        "month": f"on {month_day} of every month at {at}",
        "year": f"every year on {calendar.month_name[schedule.month]} {schedule.month_day} at {at}",
    }[schedule.every]
    return (
        f"{words}, until {schedule.until}" if schedule.until and schedule.every != "once" else words
    )


def local_time(value: str | None, timezone: str | None) -> str:
    """A stored UTC moment as the schedule's own wall time, such as "Fri 21 Nov 2026, 17:00"."""
    if not value:
        return "not scheduled"
    moment = datetime.fromisoformat(value)
    zone = ZoneInfo(timezone or system_timezone())
    local = (moment if moment.tzinfo else moment.replace(tzinfo=UTC)).astimezone(zone)
    return f"{local:%a %d %b %Y, %H:%M} ({zone.key})"


def row_to_schedule(row: object) -> ScheduleRow:
    data = dict(row)  # type: ignore[call-overload]
    data["timezone"] = data.get("timezone") or system_timezone()
    return ScheduleRow(**{**data, "enabled": bool(data["enabled"])})


def time_check_enabled(ctx: Context) -> bool:
    rows = ctx.bus.db.fetch_all("SELECT value FROM agent_defaults WHERE key = 'time_check_enabled'")
    return not rows or rows[0]["value"] == "1"


def set_default(ctx: Context, key: str, value: bool | str) -> None:
    text = value if isinstance(value, str) else "1" if value else "0"
    with ctx.bus.db.transaction() as tx:
        tx.execute(
            "INSERT INTO agent_defaults (key, value) VALUES (?, ?) ON CONFLICT (key) DO UPDATE SET value = excluded.value",
            (key, text),
        )


def start_built_ins(ctx: Context) -> None:
    """The ones that come with the app have no time set until they first run."""
    initialize_timezones(ctx)
    rows = ctx.bus.db.fetch_all(
        "SELECT * FROM schedules WHERE enabled = 1 AND next_run IS NULL AND kind IN (?, ?)",
        (BRIEF_KIND, NIGHT_KIND),
    )
    for row in rows:
        following = next_scheduled_run(row_to_schedule(row), datetime.now(UTC))
        with ctx.bus.db.transaction() as tx:
            tx.execute("UPDATE schedules SET next_run = ? WHERE id = ?", (following, row["id"]))


def built_in_on(ctx: Context, kind: str) -> bool:
    rows = ctx.bus.db.fetch_all("SELECT enabled FROM schedules WHERE kind = ?", (kind,))
    return bool(rows and rows[0]["enabled"])


def set_built_in(ctx: Context, kind: str, enabled: bool) -> None:
    rows = ctx.bus.db.fetch_all("SELECT * FROM schedules WHERE kind = ?", (kind,))
    if not rows:
        return
    following = next_scheduled_run(row_to_schedule(rows[0]), datetime.now(UTC)) if enabled else None
    with ctx.bus.db.transaction() as tx:
        tx.execute(
            "UPDATE schedules SET enabled = ?, next_run = ? WHERE id = ?",
            (int(enabled), following, rows[0]["id"]),
        )
        if not enabled:
            tx.execute(
                "UPDATE trigger_runs SET status='skipped',error='Schedule paused' WHERE schedule=? AND status='pending' AND manual=0",
                (rows[0]["id"],),
            )


def set_built_in_time(ctx: Context, kind: str, time: str) -> None:
    """At this time on this computer's clock from now on, on or off."""
    with ctx.bus.db.transaction() as tx:
        tx.execute(
            "UPDATE schedules SET time = ?, timezone = ? WHERE kind = ?",
            (time, system_timezone(), kind),
        )
    if built_in_on(ctx, kind):
        set_built_in(ctx, kind, True)


def set_hourly(ctx: Context, enabled: bool) -> None:
    """The Mail agent's hourly run, which the person turns on through its setting."""
    rows = ctx.bus.db.fetch_all("SELECT * FROM schedules WHERE kind = 'mail-hourly'")
    if not rows:
        return
    following = next_scheduled_run(row_to_schedule(rows[0]), datetime.now(UTC)) if enabled else None
    with ctx.bus.db.transaction() as tx:
        tx.execute(
            "UPDATE schedules SET enabled = ?, next_run = ? WHERE id = ?",
            (int(enabled), following, rows[0]["id"]),
        )
        if not enabled:
            tx.execute(
                "UPDATE trigger_runs SET status='skipped',error='Schedule paused' WHERE schedule=? AND status='pending' AND manual=0",
                (rows[0]["id"],),
            )


class Scheduler:
    def __init__(self, ctx: Context, tidy: Callable[[], object] | None = None) -> None:
        self.ctx = ctx
        # Daily housekeeping beyond the event log, such as old agent checkpoints.
        self.tidy = tidy
        self.wake = threading.Event()
        self.stopping = threading.Event()
        self.thread = threading.Thread(target=self._loop, daemon=True, name="scheduler")
        self.pruned_on: str | None = None

    def start(self) -> None:
        self.thread.start()

    def stop(self) -> None:
        self.stopping.set()
        self.wake.set()
        self.thread.join(timeout=10)

    def poke(self) -> None:
        """Something changed, so the next due time may be sooner."""
        self.wake.set()

    def _next_due(self) -> datetime | None:
        rows = self.ctx.bus.db.fetch_all(
            "SELECT MIN(next_run) AS due FROM schedules WHERE enabled = 1 AND next_run IS NOT NULL"
        )
        candidates = [
            rows[0]["due"],
            planner.next_reminder_due(self.ctx),
            habits.next_due(self.ctx),
            checks.next_due(self.ctx),
            rooms.next_due(self.ctx.bus.db),
        ]
        moments = []
        for value in candidates:
            if value:
                parsed = datetime.fromisoformat(value)
                moments.append(
                    (
                        parsed
                        if parsed.tzinfo
                        else parsed.replace(tzinfo=ZoneInfo(system_timezone()))
                    ).astimezone(UTC)
                )
        return min(moments) if moments else None

    def _loop(self) -> None:
        while not self.stopping.is_set():
            seconds = float(LONGEST_SLEEP_SECONDS)
            try:
                self.tick(_local_now())
                due = self._next_due()
                if due is not None:
                    seconds = max(
                        1.0, min((due - datetime.now(UTC)).total_seconds(), LONGEST_SLEEP_SECONDS)
                    )
            except Exception:
                # Reading the next due time can fail too; keep the timer alive.
                log.exception("scheduler_failed")
                seconds = min(60.0, LONGEST_SLEEP_SECONDS)
            self.wake.wait(seconds)
            self.wake.clear()

    def _prune_events(self, now: datetime) -> None:
        """Once a day, since the event log would otherwise grow forever."""
        day = now.strftime("%Y-%m-%d")
        if self.pruned_on == day:
            return
        keep = timedelta(days=self.ctx.config.log_retention_days)
        self.ctx.bus.prune((datetime.now(UTC) - keep).isoformat())
        if self.tidy is not None:
            self.tidy()
        self.pruned_on = day

    def tick(self, now: datetime) -> None:
        jobs: list[tuple[str, Callable[[datetime], object]]] = [("prune", self._prune_events)]
        if time_check_enabled(self.ctx):
            jobs.extend(
                [
                    ("reminders", lambda instant: planner.fire_due_reminders(self.ctx, instant)),
                    ("habits", lambda instant: habits.fire_due(self.ctx, instant)),
                    ("overdue", self._overdue),
                    ("follow-ups", self._follow_ups),
                ]
            )
        jobs.append(("schedules", self._run_due))
        jobs.append(("checks", lambda instant: checks.run_due(self.ctx, instant)))
        jobs.append(("rooms", self._run_rooms))
        for name, job in jobs:
            try:
                job(now)
            except Exception:
                # One broken reminder must not stop all scheduled agents.
                log.exception("scheduler_job_failed", job=name)

    def _run_rooms(self, now: datetime) -> None:
        """Chat messages that waited for their sender to be quiet."""
        from nexusai.modules.agent import module

        rooms.run_quiet(self.ctx, module.current())

    def _overdue(self, now: datetime) -> None:
        """Kept tasks whose date has passed. Uses no model, and tells the person once for each
        date, so a task moved to a new date and missed again is told about again."""
        if channel.in_quiet_hours(channel.load_quiet(self.ctx.bus.db), now):
            return
        today = now.strftime("%Y-%m-%d")
        rows = self.ctx.bus.db.fetch_all(
            "SELECT id, title, due, matter FROM tasks WHERE status NOT IN ('done', 'stopped') AND proposed = 0"
            " AND due IS NOT NULL AND due < ? AND overdue_notified_for IS NOT due",
            (today,),
        )
        for row in rows:
            with self.ctx.bus.unit_of_work() as work:
                work.tx.execute(
                    "UPDATE tasks SET overdue_notified_for = ? WHERE id = ?",
                    (row["due"], row["id"]),
                )
                channel.notify(
                    self.ctx,
                    work,
                    f"Overdue: {row['title']}",
                    "",
                    f"/matters?matter={row['matter']}" if row["matter"] else "/planner",
                    OVERDUE_NOTICE_KIND,
                    False,
                )

    def _follow_ups(self, now: datetime) -> None:
        """Nobody's answered by the day it was worth chasing. Uses no model, and tells them once."""
        if channel.in_quiet_hours(channel.load_quiet(self.ctx.bus.db), now):
            return
        today = now.strftime("%Y-%m-%d")
        rows = self.ctx.bus.db.fetch_all(
            "SELECT id, subject FROM threads WHERE status = 'waiting_on_others' AND follow_up_on <= ?"
            " AND followup_notified IS NULL AND in_trash = 0",
            (today,),
        )
        for row in rows:
            with self.ctx.bus.unit_of_work() as work:
                work.tx.execute(
                    "UPDATE threads SET followup_notified = ? WHERE id = ?", (today, row["id"])
                )
                channel.notify(
                    self.ctx,
                    work,
                    f"No answer yet: {row['subject'] or 'your message'}",
                    "It's time to follow up.",
                    f"/mail/thread/{row['id']}",
                    FOLLOW_UP_NOTICE_KIND,
                    False,
                )
                work.emit(
                    "mail.changed",
                    {"threads": 1, "reason": "follow-up"},
                    source="agent",
                    trace_id=self.ctx.trace_id,
                )

    def _run_due(self, now: datetime) -> None:
        instant = now if now.tzinfo else now.replace(tzinfo=ZoneInfo(system_timezone()))
        stamp = instant.astimezone(UTC).isoformat()
        rows = self.ctx.bus.db.fetch_all(
            "SELECT * FROM schedules WHERE enabled = 1 AND next_run IS NOT NULL AND next_run <= ? ORDER BY next_run",
            (stamp,),
        )
        for row in rows:
            schedule = row_to_schedule(row)
            following = None if schedule.every == "once" else next_scheduled_run(schedule, instant)
            with self.ctx.bus.unit_of_work() as work:
                # Once done, or past its end date, it turns itself off rather than sit there idle.
                # Paused, skipped or moved since it was read: that stands, and this isn't due.
                due = work.tx.execute(
                    "UPDATE schedules SET next_run = ?, last_run = ?, enabled = ?"
                    " WHERE id = ? AND enabled = 1 AND next_run = ?",
                    (following, stamp, int(following is not None), schedule.id, row["next_run"]),
                )
                if due.rowcount != 1:
                    continue
                work.emit(
                    "schedule.due",
                    {"id": schedule.id},
                    source="agent",
                    trace_id=self.ctx.trace_id,
                )
