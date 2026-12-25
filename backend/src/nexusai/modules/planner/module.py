"""The person's own to-dos and reminders. The agent may only propose them."""

import calendar
import json
import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, cast, get_args

from nexusai.contracts.events import AppEvent
from nexusai.contracts.notifications import NotificationRequested
from nexusai.contracts.planner import (
    FinishTodo,
    ListReminders,
    ListTasks,
    ListTodoPins,
    PinTodos,
    PlannerDone,
    Reminder,
    ReminderAction,
    ReminderList,
    Repeat,
    SaveReminder,
    SaveTask,
    SaveTodo,
    SnoozeReminder,
    Task,
    TaskAction,
    TaskList,
    TaskStatus,
    TodoDone,
    TodoPin,
    TodoPins,
)
from nexusai.kernel import textmatch
from nexusai.kernel.database import Database, Migration
from nexusai.kernel.module import CommandError, Context, Module
from nexusai.modules.mail.source import asker, own_addresses, thread_source
from nexusai.modules.messages.source import room_name
from nexusai.modules.planner import parts

planner_module = Module(
    name="planner",
    migrations=[
        Migration(
            "planner_001",
            """
CREATE TABLE tasks (
  id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, notes TEXT NOT NULL DEFAULT '', status TEXT NOT NULL,
  due TEXT, thread INTEGER, source TEXT NOT NULL, proposed INTEGER NOT NULL DEFAULT 0, created TEXT NOT NULL);
CREATE TABLE reminders (
  id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, due_at TEXT NOT NULL, repeat TEXT NOT NULL, thread INTEGER,
  task INTEGER, source TEXT NOT NULL, proposed INTEGER NOT NULL DEFAULT 0, fired INTEGER NOT NULL DEFAULT 0);
CREATE INDEX reminders_due ON reminders (fired, proposed, due_at);
""",
        ),
        Migration(
            "planner_times_001",
            """
ALTER TABLE tasks ADD COLUMN updated TEXT;
ALTER TABLE tasks ADD COLUMN completed TEXT;
ALTER TABLE reminders ADD COLUMN created TEXT;
ALTER TABLE reminders ADD COLUMN updated TEXT;
""",
        ),
        Migration(
            "planner_repeats_001",
            # A repeat word the app didn't know made the whole list fail to load. Known
            # spellings become what they meant; anything else stops repeating.
            """
ALTER TABLE reminders ADD COLUMN repeat_day INTEGER;
UPDATE reminders SET repeat = CASE LOWER(TRIM(repeat))
  WHEN 'daily' THEN 'day' WHEN 'weekly' THEN 'week' WHEN 'monthly' THEN 'month'
  WHEN 'yearly' THEN 'year' WHEN 'annually' THEN 'year' WHEN 'annual' THEN 'year'
  WHEN 'day' THEN 'day' WHEN 'week' THEN 'week' WHEN 'month' THEN 'month' WHEN 'year' THEN 'year'
  ELSE 'none' END;
UPDATE reminders SET repeat_day = CAST(SUBSTR(due_at, 9, 2) AS INTEGER)
  WHERE repeat IN ('month', 'year');
""",
        ),
        Migration(
            "planner_matters_001",
            # Work belongs to a matter, and remembers the email that asked for it. A reminder
            # that goes with a task keeps its task as its parent instead.
            """
ALTER TABLE tasks ADD COLUMN matter INTEGER;
ALTER TABLE tasks ADD COLUMN source_message INTEGER;
ALTER TABLE reminders ADD COLUMN matter INTEGER;
CREATE INDEX tasks_matter ON tasks (matter);
CREATE INDEX reminders_matter ON reminders (matter);
CREATE INDEX reminders_task ON reminders (task);
""",
        ),
        Migration(
            "planner_task_status_001",
            # The same for a task status an agent once wrote in its own words.
            """
UPDATE tasks SET status = CASE
  WHEN LOWER(TRIM(status)) IN ('done', 'complete', 'completed', 'finished', 'closed') THEN 'done'
  WHEN LOWER(TRIM(status)) IN ('in_progress', 'in progress', 'in-progress', 'doing', 'started')
    THEN 'in_progress'
  ELSE 'todo' END
  WHERE status NOT IN ('todo', 'in_progress', 'done');
""",
        ),
        Migration(
            "planner_repeat_rules_001",
            # Reminders that repeat every so many minutes, on chosen days, between two times,
            # until a date: "every hour, 10:00 to 20:00, Monday to Friday" is one reminder.
            """
ALTER TABLE reminders ADD COLUMN every_minutes INTEGER;
ALTER TABLE reminders ADD COLUMN days TEXT;
ALTER TABLE reminders ADD COLUMN window_start TEXT;
ALTER TABLE reminders ADD COLUMN window_end TEXT;
ALTER TABLE reminders ADD COLUMN until TEXT;
""",
        ),
        Migration(
            "planner_looks_done_001",
            # A later email showed it done. Why, kept until the person closes it or keeps it.
            """
ALTER TABLE tasks ADD COLUMN looks_done TEXT;
ALTER TABLE reminders ADD COLUMN looks_done TEXT;
""",
        ),
        Migration(
            "planner_rooms_001",
            # Where a to-do from a messenger room came from: the room, the message that asked,
            # who sent it, and the run that prepared the work.
            """
ALTER TABLE tasks ADD COLUMN room INTEGER;
ALTER TABLE tasks ADD COLUMN room_message INTEGER;
ALTER TABLE tasks ADD COLUMN asked_by TEXT;
ALTER TABLE tasks ADD COLUMN asked_by_id TEXT;
ALTER TABLE tasks ADD COLUMN prepared_in INTEGER;
ALTER TABLE reminders ADD COLUMN room INTEGER;
ALTER TABLE reminders ADD COLUMN room_message INTEGER;
ALTER TABLE reminders ADD COLUMN asked_by TEXT;
ALTER TABLE reminders ADD COLUMN asked_by_id TEXT;
ALTER TABLE reminders ADD COLUMN prepared_in INTEGER;
CREATE UNIQUE INDEX tasks_room_message ON tasks (room_message) WHERE room_message IS NOT NULL;
CREATE UNIQUE INDEX reminders_room_message ON reminders (room_message)
  WHERE room_message IS NOT NULL;
""",
        ),
        Migration(
            "planner_todo_001",
            # A reminder that went off stays until it's ticked. Those from before this went off
            # and were over, so they count as done: none comes back as late.
            """
ALTER TABLE reminders ADD COLUMN completed TEXT;
ALTER TABLE reminders ADD COLUMN rang_at TEXT;
ALTER TABLE reminders ADD COLUMN notes TEXT NOT NULL DEFAULT '';
ALTER TABLE reminders ADD COLUMN early_minutes INTEGER NOT NULL DEFAULT 0;
ALTER TABLE reminders ADD COLUMN source_message INTEGER;
UPDATE reminders SET completed = COALESCE(strftime('%Y-%m-%dT%H:%M:%S+00:00', due_at, 'utc'), due_at)
  WHERE fired = 1;
CREATE INDEX reminders_open ON reminders (completed, proposed);
CREATE TABLE todo_pins (
  id INTEGER PRIMARY KEY AUTOINCREMENT, room INTEGER UNIQUE, person TEXT UNIQUE,
  name TEXT NOT NULL, created TEXT NOT NULL, CHECK ((room IS NULL) != (person IS NULL)));
""",
        ),
    ],
)
REPEATS = {"day": timedelta(days=1), "week": timedelta(weeks=1)}
# How far back reminders that went off are still listed, as done.
DONE_SHOWN_DAYS = 30
KNOWN_REPEATS: tuple[str, ...] = get_args(Repeat)
# What models and people often write instead.
REPEAT_WORDS = {
    "": "none", "never": "none", "once": "none", "no": "none",
    "daily": "day", "every day": "day", "weekly": "week", "every week": "week",
    "monthly": "month", "every month": "month",
    "yearly": "year", "annually": "year", "annual": "year", "every year": "year",
}  # fmt: skip


INTERVAL = re.compile(r"^(?:every\s+)?(\d+\s*)?(minutes?|mins?|hours?|hrs?)$")
# A reminder more often than this is noise, and one a day or rarer is a daily repeat.
FEWEST_MINUTES = 5
MOST_MINUTES = 1440
DAY_WORDS = {
    "monday": 0, "mon": 0, "tuesday": 1, "tue": 1, "tues": 1, "wednesday": 2, "wed": 2,
    "thursday": 3, "thu": 3, "thurs": 3, "friday": 4, "fri": 4, "saturday": 5, "sat": 5,
    "sunday": 6, "sun": 6,
}  # fmt: skip
DAY_GROUPS = {"weekdays": (0, 1, 2, 3, 4), "weekends": (5, 6), "every day": tuple(range(7))}
DAY_SHORT = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
CLOCK = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


@dataclass(frozen=True)
class Rule:
    """What narrows a repeat: how far apart, which days, which hours, until when."""

    every_minutes: int | None = None
    days: tuple[int, ...] | None = None
    window_start: str | None = None
    window_end: str | None = None
    until: str | None = None


@dataclass(frozen=True)
class Asked:
    """The room message a to-do came from. Code fills it, never a model."""

    room: int
    message: int
    by: str
    by_id: str
    # The run that prepared the work.
    turn: int | None = None


ASKED_COLUMNS = ("room", "room_message", "asked_by", "asked_by_id", "prepared_in")


def _asked_values(
    asked: Asked | None, by: str | None, room: int | None
) -> tuple[int | str | None, ...]:
    if asked is None:
        return room, None, by, None, None
    return asked.room, asked.message, asked.by, asked.by_id, asked.turn


# Who asked, when the person wrote it: None keeps it, and a new name drops the old one's id.
ASKED_BY_SET = (
    " asked_by_id = CASE WHEN ? IS NULL THEN asked_by_id END, asked_by = COALESCE(?, asked_by)"
)


def _written(asked_by: str | None) -> str | None:
    return None if asked_by is None else asked_by.strip()


def interval_of(value: str | None) -> int | None:
    """Minutes apart, from words like "hourly", "every hour" or "every 30 minutes"."""
    word = (value or "").strip().lower()
    if word == "hourly":
        return 60
    match = INTERVAL.match(word)
    if not match:
        return None
    count = int(match.group(1)) if match.group(1) else 1
    return count * (60 if match.group(2).startswith("h") else 1)


def repeat_of(value: str | None) -> Repeat:
    """How often it repeats, from the words used, or a plain error naming the choices."""
    word = (value or "none").strip().lower()
    if interval_of(word) is not None:
        return "interval"
    word = REPEAT_WORDS.get(word, word)
    if word not in KNOWN_REPEATS:
        raise CommandError(
            "reminder.repeat",
            f"A reminder can't repeat {value!r}. Use one of: {', '.join(KNOWN_REPEATS)}.",
            422,
        )
    return cast(Repeat, word)


STATUS_WORDS = {
    "to do": "todo", "open": "todo", "pending": "todo", "not started": "todo", "new": "todo",
    "in progress": "in_progress", "in-progress": "in_progress", "doing": "in_progress",
    "started": "in_progress", "done": "done", "complete": "done", "completed": "done",
    "finished": "done", "closed": "done", "cancelled": "stopped", "canceled": "stopped",
    "dropped": "stopped",
}  # fmt: skip
KNOWN_STATUSES: tuple[str, ...] = get_args(TaskStatus)


def status_of(value: str) -> TaskStatus:
    word = value.strip().lower()
    word = STATUS_WORDS.get(word, word)
    if word not in KNOWN_STATUSES:
        raise CommandError(
            "task.status",
            f"A task can't be {value!r}. Use one of: {', '.join(KNOWN_STATUSES)}.",
            422,
        )
    return cast(TaskStatus, word)


def when_of(value: str) -> str:
    """A reminder's time as the app stores it. Anything else would never come due, silently."""
    try:
        parsed = datetime.fromisoformat(value.strip())
    except ValueError:
        raise CommandError(
            "reminder.when",
            f"{value!r} isn't a time. Use YYYY-MM-DDTHH:MM in their local time, "
            "like 2031-05-01T09:00.",
            422,
        ) from None
    return parsed.strftime("%Y-%m-%dT%H:%M")


def due_of(value: str | None) -> str | None:
    """A task's due date as the app stores it, or None for no date."""
    if value is None or not value.strip():
        return None
    try:
        return datetime.fromisoformat(value.strip()).strftime("%Y-%m-%d")
    except ValueError:
        raise CommandError(
            "task.due", f"{value!r} isn't a date. Use YYYY-MM-DD, like 2031-05-01.", 422
        ) from None


def _clock(value: str, what: str) -> str:
    text = value.strip()
    if len(text) == 4 and text[1] == ":":
        text = f"0{text}"
    if not CLOCK.match(text):
        raise CommandError(
            "reminder.window", f"{value!r} isn't a time for {what}. Use HH:MM, like 09:30.", 422
        )
    return text


def days_of(values: list[str | int] | None) -> tuple[int, ...] | None:
    """Days by name or number (Monday is 0), or "weekdays" and "weekends"."""
    if not values:
        return None
    found: set[int] = set()
    for value in values:
        if isinstance(value, int) and 0 <= value <= 6:
            found.add(value)
            continue
        word = str(value).strip().lower()
        if word.isdigit() and 0 <= int(word) <= 6:
            # As kept in the database: Monday is 0.
            found.add(int(word))
        elif word in DAY_GROUPS:
            found.update(DAY_GROUPS[word])
        elif word in DAY_WORDS:
            found.add(DAY_WORDS[word])
        else:
            raise CommandError(
                "reminder.days",
                f"{value!r} isn't a day. Use day names like monday, or weekdays or weekends.",
                422,
            )
    return None if len(found) == 7 else tuple(sorted(found))


def rule_of(
    repeat: str | None,
    every_minutes: int | None = None,
    days: list[str | int] | None = None,
    window_start: str | None = None,
    window_end: str | None = None,
    until: str | None = None,
) -> tuple[Repeat, Rule]:
    """The repeat and its rule, checked, with an error that says how to fix it."""
    kind = repeat_of(repeat)
    minutes = every_minutes or (interval_of(repeat) if kind == "interval" else None)
    if minutes is not None and kind == "none":
        kind = "interval"
    if kind == "interval":
        if minutes is None or not FEWEST_MINUTES <= minutes <= MOST_MINUTES:
            raise CommandError(
                "reminder.every",
                f"A reminder can repeat every {FEWEST_MINUTES} to {MOST_MINUTES} minutes. Give"
                " every_minutes, such as 60 for hourly, or use day for once a day.",
                422,
            )
    else:
        minutes = None
    if (window_start is None) != (window_end is None):
        raise CommandError(
            "reminder.window", "Give both ends of the hours it goes off, like 10:00 and 20:00.", 422
        )
    start = _clock(window_start, "the first one") if window_start else None
    end = _clock(window_end, "the last one") if window_end else None
    if start and end and start >= end:
        raise CommandError(
            "reminder.window",
            f"The hours run from {start} to {end}: the start must come first.",
            422,
        )
    last = due_of(until) if until else None
    if (days or start or last) and kind == "none":
        raise CommandError(
            "reminder.repeat",
            "Days, hours and an end date are for a repeating reminder. Set repeat too.",
            422,
        )
    return kind, Rule(minutes, days_of(days), start, end, last)


def rule_from_row(row: Any) -> Rule:
    keys = row.keys() if hasattr(row, "keys") else ()
    days = row["days"] if "days" in keys else None
    return Rule(
        every_minutes=row["every_minutes"] if "every_minutes" in keys else None,
        days=tuple(int(d) for d in days.split(",")) if days else None,
        window_start=row["window_start"] if "window_start" in keys else None,
        window_end=row["window_end"] if "window_end" in keys else None,
        until=row["until"] if "until" in keys else None,
    )


def rule_columns(rule: Rule) -> tuple[int | None, str | None, str | None, str | None, str | None]:
    days = ",".join(str(d) for d in rule.days) if rule.days else None
    return rule.every_minutes, days, rule.window_start, rule.window_end, rule.until


def fit(when: datetime, rule: Rule) -> datetime | None:
    """The first time at or after `when` the rule allows, or None once it's past its end date."""
    at = when
    # Enough for a year of skipped days; a rule that allows nothing ends the repeat.
    for _ in range(800):
        if rule.until and at.date().isoformat() > rule.until:
            return None
        clock = at.strftime("%H:%M")
        if rule.window_start and rule.window_end:
            start_h, start_m = (int(part) for part in rule.window_start.split(":"))
            if clock < rule.window_start:
                at = at.replace(hour=start_h, minute=start_m)
                continue
            if clock > rule.window_end:
                at = (at + timedelta(days=1)).replace(hour=start_h, minute=start_m)
                continue
        if rule.days is not None and at.weekday() not in rule.days:
            at = at + timedelta(days=1)
            if rule.window_start:
                start_h, start_m = (int(part) for part in rule.window_start.split(":"))
                at = at.replace(hour=start_h, minute=start_m)
            continue
        return at
    return None


def describe_repeat(repeat: str, rule: Rule) -> str:
    """The rule in words, such as "every 60 minutes, 10:00 to 20:00, Mon to Fri"."""
    if repeat == "none":
        return "once"
    parts = [f"every {rule.every_minutes} minutes" if repeat == "interval" else f"every {repeat}"]
    if rule.window_start and rule.window_end:
        parts.append(f"{rule.window_start} to {rule.window_end}")
    if rule.days:
        days = list(rule.days)
        consecutive = days == list(range(days[0], days[-1] + 1)) and len(days) > 2
        parts.append(
            f"{DAY_SHORT[days[0]]} to {DAY_SHORT[days[-1]]}"
            if consecutive
            else ", ".join(DAY_SHORT[d] for d in days)
        )
    if rule.until:
        parts.append(f"until {rule.until}")
    return ", ".join(parts)


def reminder_state(row: Any) -> str:
    """Where a reminder stands, for a model: done, went off and still to do, or when it's next."""
    if row["completed"]:
        return f"done {row['completed'][:16]}"
    if row["fired"]:
        return f"went off {row['due_at']}, not ticked yet"
    waiting = f", went off {row['rang_at']}, not ticked yet" if row["rang_at"] else ""
    early = f", reminds {row['early_minutes']} minutes before" if row["early_minutes"] else ""
    return f"at {row['due_at']}{early}, repeats {describe_repeat(row['repeat'], rule_from_row(row))}{waiting}"


def _day_for(repeat: str, due_at: str) -> int | None:
    """The day of the month a monthly or yearly reminder keeps, so the 31st stays the 31st
    after a shorter month."""
    return int(due_at[8:10]) if repeat in {"month", "year"} and len(due_at) >= 10 else None


def next_due(
    due: datetime, repeat: str, day: int | None, rule: Rule | None = None
) -> datetime | None:
    """The next time it goes off, or None when its rule has ended."""
    rule = rule or Rule()
    if repeat == "interval":
        return fit(due + timedelta(minutes=rule.every_minutes or MOST_MINUTES), rule)
    following = _next_plain(due, repeat, day)
    return fit(following, rule) if rule != Rule() else following


def _next_plain(due: datetime, repeat: str, day: int | None) -> datetime:
    step = REPEATS.get(repeat)
    if step:
        return due + step
    if repeat == "month":
        year, month = (due.year + 1, 1) if due.month == 12 else (due.year, due.month + 1)
    else:
        year, month = due.year + 1, due.month
    wanted = day or due.day
    return due.replace(year=year, month=month, day=min(wanted, calendar.monthrange(year, month)[1]))


def _asked_by(db: Database, data: dict[str, Any], message: int | None, own: set[str]) -> str | None:
    if data["asked_by"] is not None:
        return str(data["asked_by"])
    return asker(db, data["thread"], message, data["created"], own)


ASKED_WORDS = 400


def _asked_words(db: Database, data: dict[str, Any]) -> dict[str, str]:
    """The message that asked, in the asker's own words, and when they wrote it."""
    for message, sql in (
        (data["room_message"], "SELECT text, sent_at AS at FROM chat_messages"
                               " WHERE id = ? AND deleted_at IS NULL"),
        (data["source_message"], "SELECT own_text AS text, date AS at FROM messages WHERE id = ?"),
    ):  # fmt: skip
        rows = db.fetch_all(sql, (message,)) if message else []
        if rows:
            said = " ".join(str(rows[0]["text"]).split())
            short = said[:ASKED_WORDS].rsplit(" ", 1)[0] + "…" if len(said) > ASKED_WORDS else said
            return {"asked_text": short, "asked_at": rows[0]["at"]}
    return {}


def _task(
    db: Database, row: object, own: set[str], held: dict[int, dict[str, Any]] | None = None
) -> Task:
    data = dict(row)  # type: ignore[call-overload]
    if held is None:
        held = parts.details(db, [data])
    # One bad row mustn't stop the whole list from loading.
    if data["status"] not in KNOWN_STATUSES:
        data["status"] = "todo"
    return Task(
        **{
            **data,
            "proposed": bool(data["proposed"]),
            "updated": data["updated"] or data["created"],
            "source_ref": thread_source(db, data["thread"]),
            "room_name": room_name(db, data["room"]),
            "asked_by": _asked_by(db, data, data["source_message"], own),
            **_asked_words(db, data),
            **held[data["id"]],
        }
    )


def _reminder(db: Database, row: object, own: set[str]) -> Reminder:
    data = dict(row)  # type: ignore[call-overload]
    return Reminder(
        source_ref=thread_source(db, data["thread"]),
        id=data["id"],
        title=data["title"],
        when=data["due_at"],
        # One bad row mustn't stop the whole list from loading.
        repeat=data["repeat"] if data["repeat"] in KNOWN_REPEATS else "none",
        thread=data["thread"],
        task=data["task"],
        source=data["source"],
        proposed=bool(data["proposed"]),
        fired=bool(data["fired"]),
        rang=data["rang_at"],
        completed=data["completed"],
        notes=data["notes"],
        early_minutes=data["early_minutes"],
        looks_done=data["looks_done"],
        created=data["created"],
        updated=data["updated"] or data["created"],
        every_minutes=data.get("every_minutes"),
        days=[int(d) for d in data["days"].split(",")] if data.get("days") else None,
        window_start=data.get("window_start"),
        window_end=data.get("window_end"),
        until=data.get("until"),
        room_name=room_name(db, data["room"]),
        **{
            **{name: data[name] for name in ASKED_COLUMNS},
            "asked_by": _asked_by(db, data, data["source_message"], own),
            **_asked_words(db, data),
        },
    )


def _now() -> str:
    return datetime.now(UTC).isoformat()


# When a reminder rings: at its time, or as long before as it was asked to.
RINGS_AT = "strftime('%Y-%m-%dT%H:%M', due_at, '-' || early_minutes || ' minutes')"


def _rings(due_at: str, early: int) -> datetime:
    return datetime.fromisoformat(due_at).replace(tzinfo=None) - timedelta(minutes=early)


def _passed(row: Any, due_at: str | None = None) -> bool:
    """Whether it would ring at once."""
    return _rings(due_at or row["due_at"], row["early_minutes"]) <= datetime.now()


def _local_now() -> str:
    """Now, as a reminder's time is kept."""
    return datetime.now().strftime("%Y-%m-%dT%H:%M")


ORIGIN_FIELDS = {"asked_by", "room", "room_message", "source_message", "prepared_in"}
TASK_FIELDS = {"title", "notes", "status", "due", "proposed", "looks_done"} | ORIGIN_FIELDS
# In the order rule_columns gives them.
RULE_COLUMNS = ("every_minutes", "days", "window_start", "window_end", "until")
RULE_FIELDS = set(RULE_COLUMNS)
REMINDER_FIELDS = {
    "title", "due_at", "repeat", "repeat_day", "proposed", "fired", "looks_done",
    "every_minutes", "days", "window_start", "window_end", "until",
    "notes", "early_minutes",
} | ORIGIN_FIELDS  # fmt: skip


def _change(ctx: Context, table: str, identifier: int, values: dict[str, Any], kind: str) -> None:
    """Only the named columns of a fixed list, so what a tool passes can't reach the SQL."""
    allowed = TASK_FIELDS if table == "tasks" else REMINDER_FIELDS
    named = {name: value for name, value in values.items() if name in allowed}
    if table == "reminders" and "repeat" in named:
        named["repeat"] = repeat_of(named["repeat"])
    if table == "reminders" and named.get("due_at") is not None:
        named["due_at"] = when_of(named["due_at"])
    if table == "tasks" and "status" in named:
        named["status"] = status_of(named["status"])
    if table == "tasks" and "due" in named:
        named["due"] = due_of(named["due"])
    if "asked_by" in named:
        # A name the person wrote isn't the sender's any more.
        named["asked_by_id"] = None
    if "room" in named and "room_message" not in named:
        # Chosen by hand, so no message in it asked.
        named["room_message"] = None
    named["updated"] = _now()
    if table == "tasks" and "status" in named:
        named["completed"] = None if parts.is_open(named["status"]) else _now()
    with ctx.bus.unit_of_work() as work:
        before = work.tx.execute(f"SELECT * FROM {table} WHERE id=?", (identifier,)).fetchone()  # noqa: S608
        if table == "reminders" and before and ({"repeat", "due_at"} & named.keys()):
            named["repeat_day"] = _day_for(
                named.get("repeat", before["repeat"]), named.get("due_at", before["due_at"])
            )
        if table == "reminders" and before and (RULE_FIELDS | {"due_at", "repeat"}) & named.keys():
            # A new rule or time moves it into the rule, as a new reminder is.
            merged = {**dict(before), **named}
            named["due_at"] = _first_time(merged["due_at"], merged["repeat"], rule_from_row(merged))
        if table == "reminders" and before:
            after = {**dict(before), **named}
            moved = after["due_at"] != before["due_at"] or (
                # An earlier or later reminder for the same time rings, if that's still ahead.
                after["early_minutes"] != before["early_minutes"] and not _passed(after)
            )
            if named.get("fired"):
                named |= {"completed": before["completed"] or _now(), "rang_at": None}
            elif moved or "fired" in named:
                # Opened again as it was, one whose time has passed is late, and doesn't ring twice.
                rang = not moved and before["fired"] and _passed(before)
                named |= {"completed": None, "fired": int(bool(rang))}
                if moved:
                    named["rang_at"] = None
        columns = ", ".join(f"{name} = ?" for name in named)
        changed = work.tx.execute(
            f"UPDATE {table} SET {columns} WHERE id = ?",  # noqa: S608
            (*named.values(), identifier),
        ).rowcount
        if not changed:
            raise CommandError(
                f"{kind}.not_found", f"{kind.capitalize()} {identifier} is gone.", 404
            )
        if table == "tasks" and before:
            _children_follow(work, identifier, dict(before), named)
        work.emit(
            f"{table}.changed",
            {
                "id": identifier,
                "by": ctx.actor,
                "changes": values,
                "old": {key: before[key] for key in values} if before else {},
                "thread": before["thread"] if before else None,
            },
            source="planner",
            trace_id=ctx.trace_id,
        )


def _children_follow(work: Any, task: int, before: dict[str, Any], after: dict[str, Any]) -> None:
    """A task's reminders go with it: finished with it, back with it, and moved by as many days
    as its due date moved. Nobody is asked, since they were only ever about this task."""
    status = after.get("status")
    if status is not None and not parts.is_open(status) and parts.is_open(before["status"]):
        moved = work.tx.execute(
            "UPDATE reminders SET fired = 1, completed = ?, updated = ? WHERE task = ? AND fired = 0",
            (_now(), _now(), task),
        ).rowcount
    elif status is not None and parts.is_open(status) and not parts.is_open(before["status"]):
        # Only the ones still ahead: one that's passed would only ring at once.
        moved = work.tx.execute(
            "UPDATE reminders SET fired = 0, completed = NULL, updated = ?"
            f" WHERE task = ? AND fired = 1 AND {RINGS_AT} > ?",  # noqa: S608
            (_now(), task, _local_now()),
        ).rowcount
    elif after.get("due") and before["due"] and after["due"] != before["due"]:
        try:
            days = (
                date.fromisoformat(after["due"][:10]) - date.fromisoformat(before["due"][:10])
            ).days
        except ValueError:
            return
        moved = 0
        for row in work.tx.execute(
            "SELECT id, due_at FROM reminders WHERE task = ? AND fired = 0", (task,)
        ).fetchall():
            shifted = (datetime.fromisoformat(row["due_at"]) + timedelta(days=days)).strftime(
                "%Y-%m-%dT%H:%M"
            )
            moved += work.tx.execute(
                "UPDATE reminders SET due_at = ?, updated = ? WHERE id = ?",
                (shifted, _now(), row["id"]),
            ).rowcount
    else:
        return
    if moved:
        work.emit("reminders.changed", {}, source="planner")


def change_task(ctx: Context, identifier: int, values: dict[str, Any]) -> None:
    _change(ctx, "tasks", identifier, values, "task")


def change_reminder(ctx: Context, identifier: int, values: dict[str, Any]) -> None:
    _change(ctx, "reminders", identifier, values, "reminder")


def _remove(ctx: Context, table: str, identifiers: list[int]) -> None:
    with ctx.bus.unit_of_work() as work:
        for identifier in identifiers:
            gone = work.tx.execute(
                f"SELECT title, thread, matter, proposed FROM {table} WHERE id = ?",  # noqa: S608
                (identifier,),
            ).fetchone()
            if table == "tasks":
                parts.set_aside(work, identifier)
            work.tx.execute(f"DELETE FROM {table} WHERE id = ?", (identifier,))  # noqa: S608
            if table == "tasks":
                # They were only ever about this task.
                beside = work.tx.execute("DELETE FROM reminders WHERE task = ?", (identifier,))
                if beside.rowcount:
                    work.emit("reminders.changed", {}, source="planner", trace_id=ctx.trace_id)
            # What went, so a suggestion turned down shows as declined where it was made.
            work.emit(
                f"{table}.changed",
                {"removed": dict(gone) if gone else None, "by": ctx.actor},
                source="planner",
                trace_id=ctx.trace_id,
            )


def remove_tasks(ctx: Context, identifiers: list[int]) -> None:
    _remove(ctx, "tasks", identifiers)


def remove_reminders(ctx: Context, identifiers: list[int]) -> None:
    _remove(ctx, "reminders", identifiers)


def has_task(db: Database, title: str, thread: int | None) -> bool:
    """Whether this conversation already led to this task, including one that's finished, in
    any wording. Only exact titles used to count, so a re-judged email added "Respond to Priya
    re budget" beside "Reply to Priya about the budget"."""
    if thread is None:
        # Without a conversation, only open suggestions are compared, not the whole task list.
        rows = db.fetch_all(
            "SELECT title FROM tasks WHERE thread IS NULL AND (proposed = 1 OR title = ?)",
            (title,),
        )
    else:
        rows = db.fetch_all("SELECT title FROM tasks WHERE thread = ?", (thread,))
    return any(row["title"] == title or textmatch.same(row["title"], title) for row in rows)


def from_message(db: Database, message: int) -> tuple[str, int, str] | None:
    """The to-do a room message already led to: its kind, id and title."""
    for kind, table in (("task", "tasks"), ("reminder", "reminders")):
        rows = db.fetch_all(f"SELECT id, title FROM {table} WHERE room_message = ?", (message,))  # noqa: S608
        if rows:
            return kind, int(rows[0]["id"]), str(rows[0]["title"])
    return None


def asked_text(db: Database, row: Any) -> str:
    """Who asked for it and where, for lists an agent reads: ", asked by Ana in PLM"."""
    where = room_name(db, row["room"])
    if not row["asked_by"]:
        return f", from {where}" if where else ""
    return f", asked by {row['asked_by']}" + (f" in {where}" if where else "")


def in_room(db: Database, title: str, room: int) -> int | None:
    """The open task from this room that says the same, in any wording. A finished one doesn't
    count: a room goes on for years, and the same thing is asked again."""
    rows = db.fetch_all(
        f"SELECT id, title FROM tasks WHERE room = ? AND {parts.OPEN} ORDER BY id",  # noqa: S608
        (room,),
    )
    return next((int(r["id"]) for r in rows if textmatch.same(r["title"], title)), None)


def has_reminder(db: Database, title: str, thread: int | None) -> bool:
    return bool(
        db.fetch_all("SELECT id FROM reminders WHERE title = ? AND thread IS ?", (title, thread))
    )


def add_task(
    ctx: Context,
    title: str,
    due: str | None,
    thread: int | None,
    source: str,
    proposed: bool,
    notes: str = "",
    matter: int | None = None,
    source_message: int | None = None,
    asked: Asked | None = None,
    asked_by: str | None = None,
    room: int | None = None,
) -> int:
    """`room` is one chosen for it; `asked` is the message in a room it came from."""
    due = due_of(due)
    with ctx.bus.unit_of_work() as work:
        cursor = work.tx.execute(
            "INSERT INTO tasks (title, notes, status, due, thread, source, proposed, created, updated,"
            f" matter, source_message, {', '.join(ASKED_COLUMNS)})"  # noqa: S608
            " VALUES (?, ?, 'todo', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                title,
                notes,
                due,
                thread,
                source,
                int(proposed),
                _now(),
                _now(),
                matter,
                source_message,
                *_asked_values(asked, asked_by, room),
            ),
        )
        # Which conversation it's for, so whatever follows that conversation can follow this.
        work.emit(
            "tasks.changed",
            {"id": cursor.lastrowid, "thread": thread, "proposed": proposed},
            source="planner",
            trace_id=ctx.trace_id,
        )
    return int(cursor.lastrowid or 0)


def add_reminder(
    ctx: Context,
    title: str,
    when: str,
    repeat: str,
    thread: int | None,
    task: int | None,
    source: str,
    proposed: bool,
    matter: int | None = None,
    rule: Rule | None = None,
    asked: Asked | None = None,
    asked_by: str | None = None,
    notes: str = "",
    early_minutes: int = 0,
    room: int | None = None,
) -> int:
    rule = rule or Rule()
    repeat = "interval" if rule.every_minutes else repeat_of(repeat)
    when = _first_time(when_of(when), repeat, rule)
    with ctx.bus.unit_of_work() as work:
        cursor = work.tx.execute(
            "INSERT INTO reminders (title, due_at, repeat, repeat_day, thread, task, source,"
            " proposed, created, updated, matter, every_minutes, days, window_start, window_end,"
            f" until, notes, early_minutes, {', '.join(ASKED_COLUMNS)})"  # noqa: S608
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                title,
                when,
                repeat,
                _day_for(repeat, when),
                thread,
                task,
                source,
                int(proposed),
                _now(),
                _now(),
                None if task else matter,
                *rule_columns(rule),
                notes,
                early_minutes,
                *_asked_values(asked, asked_by, room),
            ),
        )
        work.emit(
            "reminders.changed",
            {"id": cursor.lastrowid, "proposed": proposed},
            source="planner",
            trace_id=ctx.trace_id,
        )
    return int(cursor.lastrowid or 0)


def _first_time(when: str, repeat: str, rule: Rule) -> str:
    """A repeating reminder's first time moved into its rule, as "every hour from 10:00" asked
    at 21:00 starts tomorrow at 10:00. One whose rule never allows a time is refused."""
    if repeat == "none" or rule == Rule():
        return when
    first = fit(datetime.fromisoformat(when), rule)
    if first is None:
        raise CommandError(
            "reminder.until", "With that end date it would never go off. Pick a later one.", 422
        )
    return first.strftime("%Y-%m-%dT%H:%M")


@planner_module.query("tasks.list")
def list_tasks(query: ListTasks, ctx: Context) -> TaskList:
    where = "" if query.include_done else f"WHERE {parts.OPEN}"
    rows = ctx.bus.db.fetch_all(
        f"SELECT * FROM tasks {where} ORDER BY proposed DESC, due IS NULL, due, id DESC"
    )  # noqa: S608
    own = own_addresses(ctx.config)
    held = parts.details(ctx.bus.db, rows)
    return TaskList(tasks=[_task(ctx.bus.db, row, own, held) for row in rows])


@planner_module.command("tasks.save")
def save_task(command: SaveTask, ctx: Context) -> PlannerDone:
    if command.id is None:
        # Proposed when asked, so Undo can put back a suggestion that was set aside as it was.
        made = add_task(
            ctx,
            command.title,
            command.due,
            command.thread,
            "user",
            command.proposed,
            command.notes,
            asked_by=_written(command.asked_by),
        )
        return PlannerDone(id=made)
    with ctx.bus.unit_of_work() as work:
        before = work.tx.execute("SELECT * FROM tasks WHERE id = ?", (command.id,)).fetchone()
        work.tx.execute(
            # Saved by the person, so a "looks done" mark has had its answer either way.
            "UPDATE tasks SET title = ?, notes = ?, status = ?, due = ?, thread = ?, proposed = ?,"
            " updated = ?, completed = CASE WHEN ? IN ('done', 'stopped') THEN COALESCE(completed, ?) END,"
            f" looks_done = NULL,{ASKED_BY_SET} WHERE id = ?",  # noqa: S608
            (
                command.title,
                command.notes,
                command.status,
                command.due,
                command.thread,
                int(command.proposed),
                _now(),
                command.status,
                _now(),
                *(_written(command.asked_by),) * 2,
                command.id,
            ),
        )
        if before:
            _children_follow(
                work, command.id, dict(before), {"status": command.status, "due": command.due}
            )
        # What changed, like a tool's change says, so ticking the last task of a conversation
        # can finish the conversation too.
        changes = {"status": command.status, "proposed": command.proposed, "due": command.due}
        work.emit(
            "tasks.changed",
            {
                "id": command.id,
                "by": ctx.actor,
                "changes": changes,
                "old": {key: before[key] for key in changes} if before else {},
                "thread": before["thread"] if before else None,
            },
            source="planner",
            trace_id=ctx.trace_id,
        )
    return PlannerDone()


@planner_module.command("tasks.remove")
def remove_task(command: TaskAction, ctx: Context) -> PlannerDone:
    remove_tasks(ctx, [command.id])
    return PlannerDone()


@planner_module.query("reminders.list")
def list_reminders(query: ListReminders, ctx: Context) -> ReminderList:
    since = (datetime.now(UTC) - timedelta(days=DONE_SHOWN_DAYS)).isoformat()[:16]
    rows = ctx.bus.db.fetch_all(
        "SELECT * FROM reminders WHERE completed IS NULL OR (? AND proposed = 0 AND completed >= ?)"
        " ORDER BY completed IS NOT NULL, proposed DESC, due_at",
        (int(query.include_done), since),
    )
    own = own_addresses(ctx.config)
    return ReminderList(reminders=[_reminder(ctx.bus.db, row, own) for row in rows])


@planner_module.command("reminders.save")
def save_reminder(command: SaveReminder, ctx: Context) -> PlannerDone:
    repeat, rule = rule_of(
        command.repeat,
        command.every_minutes,
        list(command.days) if command.days else None,
        command.window_start,
        command.window_end,
        command.until,
    )
    if command.id is None:
        made = add_reminder(
            ctx,
            command.title,
            command.when,
            repeat,
            command.thread,
            command.task,
            "user",
            command.proposed,
            rule=rule,
            asked_by=_written(command.asked_by),
        )
        return PlannerDone(id=made)
    # Seconds or an offset would make it come due a minute late, so it's stored like a new one.
    when = _first_time(when_of(command.when), repeat, rule)
    with ctx.bus.unit_of_work() as work:
        work.tx.execute(
            "UPDATE reminders SET title = ?, due_at = ?, repeat = ?, repeat_day = ?, thread = ?,"
            " task = ?, proposed = ?, fired = 0, completed = NULL, rang_at = NULL, updated = ?,"
            " looks_done = NULL,"
            " every_minutes = ?, days = ?, window_start = ?, window_end = ?, until = ?,"
            f"{ASKED_BY_SET} WHERE id = ?",  # noqa: S608
            (
                command.title,
                when,
                repeat,
                _day_for(repeat, when),
                command.thread,
                command.task,
                int(command.proposed),
                _now(),
                *rule_columns(rule),
                *(_written(command.asked_by),) * 2,
                command.id,
            ),
        )
        work.emit("reminders.changed", {"id": command.id}, source="planner", trace_id=ctx.trace_id)
    return PlannerDone()


TABLES = {"task": "tasks", "reminder": "reminders"}
# What a to-do keeps when it gets a time or loses it, in either table.
KEPT = ("title", "notes", "thread", "source", "proposed", "created", "matter", "source_message",
        *ASKED_COLUMNS)  # fmt: skip


@planner_module.command("todos.save")
def save_todo(command: SaveTodo, ctx: Context) -> TodoDone:
    """A to-do made or changed by the person. With a time it's kept as a reminder, without one as
    a task. Only what's sent changes, so a list that's a moment old can't put back what an agent
    changed since."""
    sent = command.model_dump(exclude_unset=True, exclude={"kind", "id"})
    if "asked_by" in sent:
        sent["asked_by"] = _written(sent["asked_by"])
    if sent.get("room") is not None and room_name(ctx.bus.db, sent["room"]) is None:
        raise CommandError("todo.room", "That room no longer exists.", 404)
    before: dict[str, Any] | None = None
    if command.id is not None:
        rows = ctx.bus.db.fetch_all(
            f"SELECT * FROM {TABLES[command.kind]} WHERE id = ?",  # noqa: S608
            (command.id,),
        )
        if not rows:
            raise CommandError("todo.not_found", "That task no longer exists.", 404)
        before = dict(rows[0])
    elif not sent.get("title"):
        raise CommandError("todo.title", "Write what needs doing.", 422)
    timed = before is not None and command.kind == "reminder"
    held_at = str(before["due_at"]) if before and timed else ""
    day = sent.get("due", held_at[:10] or (before["due"] if before and not timed else None))
    clock = sent.get("time", held_at[11:16] or None) if day else None
    values = {k: v for k, v in sent.items() if k in REMINDER_FIELDS | TASK_FIELDS and k != "due"}
    if clock is None:
        if sent.get("repeat", "none") != "none":
            raise CommandError("todo.time", "Pick a day and a time for it to repeat.", 422)
        values = {k: v for k, v in values.items() if k in TASK_FIELDS}
        if "due" in sent or timed:
            values["due"] = day
        if before is None:
            made = add_task(
                ctx, sent["title"], day, sent.get("thread"), "user", False, sent.get("notes", "")
            )
            _set(ctx, "tasks", made, values)
            return TodoDone(kind="task", id=made)
        identifier = _switch(ctx, "reminders", before) if timed else int(before["id"])
        change_task(ctx, identifier, {**values, "looks_done": None})
        return TodoDone(kind="task", id=identifier)
    when = f"{day}T{clock}"
    if before is not None and not timed:
        with ctx.bus.db.serialized():
            if parts.holds_work(ctx.bus.db, before["id"]):
                return _time_beside(ctx, before, str(day), when, sent, values)
    if before is None or not timed or (RULE_FIELDS | {"repeat"}) & sent.keys():
        kept = {f: before[f] if before and timed else None for f in RULE_COLUMNS}
        repeat = sent.get("repeat", before["repeat"] if before and timed else "none")
        if repeat == "none":
            kept = dict.fromkeys(RULE_COLUMNS)
        elif kept["days"]:
            kept["days"] = kept["days"].split(",")
        repeat, rule = rule_of(repeat, **{f: sent.get(f, kept[f]) for f in RULE_COLUMNS})
        values |= {"repeat": repeat, **dict(zip(RULE_COLUMNS, rule_columns(rule), strict=True))}
        when = _first_time(when, repeat, rule)
    if before is None:
        made = add_reminder(
            ctx, sent["title"], when, repeat, sent.get("thread"), None, "user", False, rule=rule,
            notes=sent.get("notes", ""), early_minutes=sent.get("early_minutes", 0),
        )  # fmt: skip
        _set(ctx, "reminders", made, {**values, "due_at": when})
        return TodoDone(kind="reminder", id=made)
    identifier = int(before["id"]) if timed else _switch(ctx, "tasks", before, when, values)
    if {"due", "time"} & sent.keys() or not timed:
        values["due_at"] = when
    change_reminder(ctx, identifier, {**values, "looks_done": None})
    return TodoDone(kind="reminder", id=identifier)


def _time_beside(
    ctx: Context,
    before: dict[str, Any],
    day: str,
    when: str,
    sent: dict[str, Any],
    values: dict[str, Any],
) -> TodoDone:
    """A time for a task with steps or Posty at work: a reminder that goes with it, since moving
    the task itself among the reminders would leave all of that behind."""
    if sent.get("repeat", "none") != "none":
        raise CommandError("todo.repeat", "A task with steps can't repeat.", 422)
    task = int(before["id"])
    kept = {name: value for name, value in values.items() if name in TASK_FIELDS}
    change_task(ctx, task, {**kept, "due": day, "looks_done": None})
    beside = ctx.bus.db.fetch_all(
        "SELECT id FROM reminders WHERE task = ? AND fired = 0 ORDER BY due_at LIMIT 1", (task,)
    )
    early = int(sent.get("early_minutes", 0))
    if beside:
        change_reminder(ctx, int(beside[0]["id"]), {"due_at": when, "early_minutes": early})
    else:
        title = str(sent.get("title") or before["title"])
        add_reminder(ctx, title, when, "none", None, task, "user", False, early_minutes=early)
    return TodoDone(kind="task", id=task)


def _set(ctx: Context, table: str, identifier: int, values: dict[str, Any]) -> None:
    if values:
        _change(ctx, table, identifier, values, table.removesuffix("s"))


def _switch(
    ctx: Context,
    table: str,
    row: dict[str, Any],
    when: str | None = None,
    rule: dict[str, Any] | None = None,
) -> int:
    """The same to-do in the other table, because it got a time or lost it. A reminder that went
    with the task goes: the to-do has its own time now."""
    other = "reminders" if table == "tasks" else "tasks"
    values = {name: row[name] for name in KEPT} | {"updated": _now()}
    if other == "reminders":
        # Its rule with it, as one whose time has come rings at once.
        values |= {k: v for k, v in (rule or {}).items() if k in RULE_FIELDS | {"early_minutes"}}
        repeat = str((rule or {}).get("repeat", "none"))
        values |= {"due_at": when, "repeat": repeat, "repeat_day": _day_for(repeat, str(when))}
        values |= {"completed": row["completed"], "fired": int(row["completed"] is not None)}
    else:
        done = row["completed"] is not None
        values |= {"status": "done" if done else "todo", "completed": row["completed"]}
    names = ", ".join(values)
    with ctx.bus.unit_of_work() as work:
        work.tx.execute(f"DELETE FROM {table} WHERE id = ?", (row["id"],))  # noqa: S608
        if table == "tasks":
            for part in parts.PARTS:
                work.tx.execute(f"DELETE FROM {part} WHERE task = ?", (row["id"],))  # noqa: S608
            work.tx.execute("DELETE FROM reminders WHERE task = ?", (row["id"],))
        made = work.tx.execute(
            f"INSERT INTO {other} ({names}) VALUES ({', '.join('?' * len(values))})",  # noqa: S608
            tuple(values.values()),
        ).lastrowid
        work.emit(f"{table}.changed", {}, source="planner", trace_id=ctx.trace_id)
        work.emit(f"{other}.changed", {"id": made}, source="planner", trace_id=ctx.trace_id)
    return int(made or 0)


@planner_module.command("todos.done")
def finish_todo(command: FinishTodo, ctx: Context) -> TodoDone:
    """Ticked, or a tick taken back."""
    if command.kind == "task":
        status = "done" if command.done else "todo"
        change_task(ctx, command.id, {"status": status, "looks_done": None})
    else:
        tick_reminder(ctx, command.id, command.done, command.when)
    return TodoDone(kind=command.kind, id=command.id)


def tick_reminder(ctx: Context, identifier: int, done: bool, when: str | None = None) -> None:
    """A repeating one is ticked for the time it was shown with, so the person and an agent
    ticking the same one don't skip a day."""
    with ctx.bus.unit_of_work() as work:
        row = work.tx.execute("SELECT * FROM reminders WHERE id = ?", (identifier,)).fetchone()
        if not row:
            raise CommandError("reminder.not_found", "That reminder no longer exists.", 404)
        values = (_finished if done else _taken_back)(row, when)
        if values:
            values |= {"updated": _now(), "looks_done": None}
            columns = ", ".join(f"{name} = ?" for name in values)
            work.tx.execute(
                f"UPDATE reminders SET {columns} WHERE id = ?",  # noqa: S608
                (*values.values(), identifier),
            )
            # Finished for good, or open again: what it was for follows. One time of a repeating
            # one is neither.
            over = "completed" in values
            said = {"id": identifier, "by": ctx.actor, "done": done} if over else {}
            work.emit("reminders.changed", said, source="planner", trace_id=ctx.trace_id)


def _finished(row: Any, when: str | None) -> dict[str, Any]:
    over = {"fired": 1, "completed": row["completed"] or _now()}
    if row["fired"] or row["repeat"] == "none":
        return over
    shown = when_of(when) if when else row["rang_at"] or row["due_at"]
    if shown == row["rang_at"]:
        return {"rang_at": None}
    if shown != row["due_at"]:
        return {}
    following = next_due(
        datetime.fromisoformat(row["due_at"]), row["repeat"], row["repeat_day"], rule_from_row(row)
    )
    return {"due_at": following.strftime("%Y-%m-%dT%H:%M")} if following else over


def _taken_back(row: Any, when: str | None) -> dict[str, Any]:
    if row["completed"]:
        # One whose time has passed is open again without ringing twice.
        return {"completed": None, "fired": int(_passed(row))}
    if row["repeat"] == "none" or not when or (when := when_of(when)) >= row["due_at"]:
        return {}
    return {"rang_at": when} if _passed(row, when) else {"due_at": when}


@planner_module.command("reminders.snooze")
def snooze_reminder(command: SnoozeReminder, ctx: Context) -> PlannerDone:
    when = (datetime.now().astimezone() + timedelta(minutes=command.minutes)).strftime(
        "%Y-%m-%dT%H:%M"
    )
    with ctx.bus.unit_of_work() as work:
        changed = work.tx.execute(
            "UPDATE reminders SET due_at = ?, fired = 0, completed = NULL, rang_at = NULL,"
            " updated = ? WHERE id = ?",
            (when, _now(), command.id),
        ).rowcount
        if not changed:
            raise CommandError("reminder.not_found", "That reminder no longer exists.", 404)
        work.emit("reminders.changed", {"id": command.id}, source="planner", trace_id=ctx.trace_id)
    return PlannerDone()


@planner_module.command("reminders.remove")
def remove_reminder(command: ReminderAction, ctx: Context) -> PlannerDone:
    remove_reminders(ctx, [command.id])
    return PlannerDone()


def person_key(name: str) -> str:
    """The same person, however their name was spaced or capitalised."""
    return " ".join(name.split()).casefold()


def pin(
    ctx: Context, room: int | None, person: str | None, pinned: bool, created: str | None = None
) -> str:
    """Pins a room or a person's to-dos as a group, or takes the pin off. Returns its name."""
    if (room is None) == (person is None or not person.strip()):
        raise CommandError("pin.what", "Pin one room or one person.", 422)
    key = person_key(person) if person and room is None else None
    with ctx.bus.unit_of_work() as work:
        column, value = ("room", room) if room is not None else ("person", key)
        held = work.tx.execute(
            f"SELECT name FROM todo_pins WHERE {column} = ?",  # noqa: S608
            (value,),
        ).fetchone()
        name = room_name(ctx.bus.db, room) if room is not None else " ".join((person or "").split())
        name = name or (held["name"] if held else None)
        if name is None:
            raise CommandError("pin.not_found", "That room no longer exists.", 404)
        if pinned:
            work.tx.execute(
                "INSERT OR IGNORE INTO todo_pins (room, person, name, created) VALUES (?, ?, ?, ?)",
                (room, key, name, created or _now()),
            )
        else:
            work.tx.execute(f"DELETE FROM todo_pins WHERE {column} = ?", (value,))  # noqa: S608
        work.emit("todoPins.changed", {}, source="planner", trace_id=ctx.trace_id)
    return str(name)


def pins(db: Database) -> list[TodoPin]:
    """In the order they were pinned. A room that's gone is left out; its to-dos stay."""
    found = []
    for row in db.fetch_all("SELECT * FROM todo_pins ORDER BY created, id"):
        name = room_name(db, row["room"]) if row["room"] is not None else row["name"]
        if name is not None:
            found.append(
                TodoPin(
                    id=row["id"],
                    room=row["room"],
                    person=row["person"],
                    name=name,
                    created=row["created"],
                )
            )
    return found


@planner_module.query("todos.pins")
def list_pins(query: ListTodoPins, ctx: Context) -> TodoPins:
    return TodoPins(pins=pins(ctx.bus.db))


@planner_module.command("todos.pin")
def pin_todos(command: PinTodos, ctx: Context) -> PlannerDone:
    pin(ctx, command.room, command.person, command.pinned, command.created)
    return PlannerDone()


def next_reminder_due(ctx: Context) -> str | None:
    rows = ctx.bus.db.fetch_all(
        f"SELECT MIN({RINGS_AT}) AS due FROM reminders WHERE fired = 0 AND proposed = 0"  # noqa: S608
    )
    due = rows[0]["due"]
    return str(due) if due else None


def early_note(row: Any, rang: str) -> str:
    """The time it's for, when it rings before then."""
    return f"At {rang[11:16]}, {rang[:10]}" if row["early_minutes"] else ""


def fire_due_reminders(ctx: Context, now: datetime) -> int:
    """Everything that came due, including while the computer was asleep."""
    stamp = now.strftime("%Y-%m-%dT%H:%M")
    rows = ctx.bus.db.fetch_all(
        f"SELECT * FROM reminders WHERE fired = 0 AND proposed = 0 AND {RINGS_AT} <= ?"  # noqa: S608
        " ORDER BY due_at",
        (stamp,),
    )
    for row in rows:
        link = f"/mail/thread/{row['thread']}" if row["thread"] else "/planner"
        with ctx.bus.unit_of_work() as work:
            following: datetime | None = None
            rang = row["due_at"]
            if row["repeat"] in REPEATS or row["repeat"] in {"month", "year", "interval"}:
                # The next one still in the future, however long the computer was off. Those
                # missed while it slept aren't repeated: this one notification stands for them.
                rule = rule_from_row(row)
                following = datetime.fromisoformat(row["due_at"])
                early = timedelta(minutes=row["early_minutes"])
                while following is not None and following.replace(
                    tzinfo=None
                ) - early <= now.replace(tzinfo=None):
                    rang = following.strftime("%Y-%m-%dT%H:%M")
                    following = next_due(following, row["repeat"], row["repeat_day"], rule)
            # It stays until it's ticked. One that goes with a task has nothing to tick: the task
            # is what's left to do.
            tasked = work.tx.execute("SELECT 1 FROM tasks WHERE id = ?", (row["task"],)).fetchone()
            if following is not None:
                work.tx.execute(
                    "UPDATE reminders SET due_at = ?, rang_at = ? WHERE id = ?",
                    (following.strftime("%Y-%m-%dT%H:%M"), None if tasked else rang, row["id"]),
                )
            else:
                # Its last time: it didn't repeat, or its rule has passed its end date.
                work.tx.execute(
                    "UPDATE reminders SET fired = 1, due_at = ?, rang_at = ?, completed = ?"
                    " WHERE id = ?",
                    (rang, None if tasked else rang, _now() if tasked else None, row["id"]),
                )
            work.emit(
                "notification.requested",
                NotificationRequested(
                    kind="reminder", title=row["title"], detail=early_note(row, rang), link=link
                ).model_dump(),
                source="planner",
                trace_id=ctx.trace_id,
            )
            work.emit("reminders.changed", {}, source="planner", trace_id=ctx.trace_id)
    return len(rows)


@planner_module.on("data.exportRequested", "planner.export")
def export_planner(event: AppEvent, ctx: Context) -> None:
    """To-dos and pinned groups as JSON, every field as it's kept."""
    target = Path(str(event.payload["folder"]))
    db = ctx.bus.db
    for name, table in (
        ("tasks", "tasks"),
        ("reminders", "reminders"),
        ("todo-pins", "todo_pins"),
    ):
        rows = [dict(row) for row in db.fetch_all(f"SELECT * FROM {table} ORDER BY id")]  # noqa: S608
        (target / f"{name}.json").write_text(
            json.dumps(rows, indent=2, ensure_ascii=False), "utf-8"
        )
    with ctx.bus.unit_of_work() as work:
        work.emit("data.exported", {"part": "planner"}, source="planner", trace_id=ctx.trace_id)
