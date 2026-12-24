"""Small things that repeat within the day, such as drinking water (docs/TODAY_LETTER_PLAN.md).
Each is one mark on Today that fills a step at a time: a time that passed is never late."""

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from nexusai.contracts.events import AppEvent
from nexusai.contracts.notifications import NotificationRequested
from nexusai.contracts.planner import (
    Habit,
    HabitList,
    ListHabits,
    PlannerDone,
    RemoveHabit,
    SaveHabit,
    StepHabit,
)
from nexusai.kernel.database import Migration
from nexusai.kernel.module import CommandError, Context, Module

STAMP = "%Y-%m-%dT%H:%M"

habits_module = Module(
    name="habits",
    migrations=[
        Migration(
            "habits_001",
            # Two to start with, that don't remind until asked to. Made here, once, so one the
            # person removes never comes back with a restart or an update.
            """
CREATE TABLE habits (
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, icon TEXT NOT NULL,
  every_minutes INTEGER NOT NULL, window_start TEXT NOT NULL, window_end TEXT NOT NULL,
  weekdays INTEGER NOT NULL DEFAULT 0, remind INTEGER NOT NULL DEFAULT 0, next_at TEXT,
  day TEXT NOT NULL DEFAULT '', done INTEGER NOT NULL DEFAULT 0,
  removed INTEGER NOT NULL DEFAULT 0, created TEXT NOT NULL);
INSERT INTO habits (name, icon, every_minutes, window_start, window_end, created) VALUES
  ('Drink water', 'water', 60, '09:00', '17:00', strftime('%Y-%m-%dT%H:%M:%S+00:00', 'now')),
  ('Stretch', 'stretch', 120, '10:00', '17:00', strftime('%Y-%m-%dT%H:%M:%S+00:00', 'now'));
""",
        ),
    ],
)


def _minutes(clock: str) -> int:
    return int(clock[:2]) * 60 + int(clock[3:])


def times(row: Any) -> list[int]:
    """Its times in a day, as minutes since midnight."""
    first, last = _minutes(row["window_start"]), _minutes(row["window_end"])
    return list(range(first, last + 1, row["every_minutes"]))


def _on(row: Any, day: datetime) -> bool:
    return not row["weekdays"] or day.weekday() < 5


def _done(row: Any, now: datetime) -> int:
    """Today's count, which starts again with the day."""
    return min(row["done"], len(times(row))) if row["day"] == now.strftime("%Y-%m-%d") else 0


def next_time(row: Any, now: datetime) -> str | None:
    """When it reminds next, or None when it doesn't."""
    if not row["remind"] or row["removed"]:
        return None
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    for ahead in range(8):
        day = midnight + timedelta(days=ahead)
        for minute in times(row) if _on(row, day) else ():
            # The clock's own hour, so a change to or from summer time doesn't move it.
            at = day.replace(hour=minute // 60, minute=minute % 60)
            if at > now:
                return at.strftime(STAMP)
    return None


def _habit(row: Any, now: datetime) -> Habit:
    return Habit(
        id=row["id"],
        name=row["name"],
        icon=row["icon"],
        every_minutes=row["every_minutes"],
        window_start=row["window_start"],
        window_end=row["window_end"],
        weekdays=bool(row["weekdays"]),
        remind=bool(row["remind"]),
        today=_on(row, now),
        done=_done(row, now),
        of=len(times(row)),
    )


def _changed(work: Any, ctx: Context, identifier: int) -> None:
    """Its next time set from how it is now, and everyone told."""
    row = work.tx.execute("SELECT * FROM habits WHERE id = ?", (identifier,)).fetchone()
    if row is None:
        raise CommandError("habit.not_found", "That one no longer exists.", 404)
    work.tx.execute(
        "UPDATE habits SET next_at = ? WHERE id = ?", (next_time(row, datetime.now()), identifier)
    )
    work.emit("habits.changed", {"id": identifier}, source="planner", trace_id=ctx.trace_id)


@habits_module.query("habits.list")
def list_habits(query: ListHabits, ctx: Context) -> HabitList:
    now = datetime.now()
    rows = ctx.bus.db.fetch_all("SELECT * FROM habits WHERE removed = 0 ORDER BY id")
    return HabitList(habits=[_habit(row, now) for row in rows])


@habits_module.command("habits.save")
def save_habit(command: SaveHabit, ctx: Context) -> PlannerDone:
    name = " ".join(command.name.split())
    if not name:
        raise CommandError("habit.name", "Give it a name.", 422)
    if command.window_start >= command.window_end:
        raise CommandError("habit.hours", "The first time must come before the last.", 422)
    values = {**command.model_dump(exclude={"id"}), "name": name}
    with ctx.bus.unit_of_work() as work:
        if command.id is None:
            values["created"] = datetime.now().astimezone().isoformat()
            made = work.tx.execute(
                f"INSERT INTO habits ({', '.join(values)})"  # noqa: S608
                f" VALUES ({', '.join('?' * len(values))})",
                tuple(values.values()),
            ).lastrowid
        else:
            made = command.id
            work.tx.execute(
                f"UPDATE habits SET {', '.join(f'{name} = ?' for name in values)} WHERE id = ?",  # noqa: S608
                (*values.values(), made),
            )
        _changed(work, ctx, int(made or 0))
    return PlannerDone(id=made)


@habits_module.command("habits.step")
def step_habit(command: StepHabit, ctx: Context) -> PlannerDone:
    now = datetime.now()
    with ctx.bus.unit_of_work() as work:
        row = work.tx.execute("SELECT * FROM habits WHERE id = ?", (command.id,)).fetchone()
        if row is not None:
            done = max(0, min(_done(row, now) + command.by, len(times(row))))
            work.tx.execute(
                "UPDATE habits SET day = ?, done = ? WHERE id = ?",
                (now.strftime("%Y-%m-%d"), done, command.id),
            )
        _changed(work, ctx, command.id)
    return PlannerDone(id=command.id)


@habits_module.command("habits.remove")
def remove_habit(command: RemoveHabit, ctx: Context) -> PlannerDone:
    with ctx.bus.unit_of_work() as work:
        work.tx.execute(
            "UPDATE habits SET removed = ? WHERE id = ?", (int(command.removed), command.id)
        )
        _changed(work, ctx, command.id)
    return PlannerDone(id=command.id)


def next_due(ctx: Context) -> str | None:
    due = ctx.bus.db.fetch_all("SELECT MIN(next_at) AS due FROM habits")[0]["due"]
    return str(due) if due else None


def fire_due(ctx: Context, now: datetime) -> int:
    """Reminds of what's due. One missed while the computer slept, or already done as often as
    it's meant to be today, only moves on."""
    now = now.replace(tzinfo=None)
    told = 0
    for row in ctx.bus.db.fetch_all(
        "SELECT * FROM habits WHERE next_at IS NOT NULL AND next_at <= ?", (now.strftime(STAMP),)
    ):
        done, of = _done(row, now), len(times(row))
        fresh = now - datetime.fromisoformat(row["next_at"]) < timedelta(
            minutes=row["every_minutes"]
        )
        with ctx.bus.unit_of_work() as work:
            work.tx.execute(
                "UPDATE habits SET next_at = ? WHERE id = ?", (next_time(row, now), row["id"])
            )
            if fresh and done < of:
                told += 1
                work.emit(
                    "notification.requested",
                    NotificationRequested(
                        kind="reminder", title=row["name"], detail=f"{done} of {of}", link="/today"
                    ).model_dump(),
                    source="planner",
                    trace_id=ctx.trace_id,
                )
    return told


@habits_module.on("data.exportRequested", "habits.export")
def export_habits(event: AppEvent, ctx: Context) -> None:
    rows = [dict(row) for row in ctx.bus.db.fetch_all("SELECT * FROM habits ORDER BY id")]
    (Path(str(event.payload["folder"])) / "through-the-day.json").write_text(
        json.dumps(rows, indent=2, ensure_ascii=False), "utf-8"
    )
    with ctx.bus.unit_of_work() as work:
        work.emit("data.exported", {"part": "habits"}, source="planner", trace_id=ctx.trace_id)
