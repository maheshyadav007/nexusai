from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from nexusai.contracts.agent import SourceRef

TaskStatus = Literal["todo", "in_progress", "done"]


class Task(BaseModel):
    id: int
    title: str
    notes: str
    status: TaskStatus
    due: str | None
    thread: int | None
    source: Literal["user", "agent"]
    proposed: bool
    created: str
    updated: str | None = None
    completed: str | None = None
    # The email it came from, named from the database.
    source_ref: SourceRef | None = None
    # The email in that conversation it came from, and the matter it belongs to, when known.
    source_message: int | None = None
    matter: int | None = None
    # Why a later email shows it done, until the person closes it or keeps it.
    looks_done: str | None = None
    # The messenger room and message that asked: filled by code, never by a model. Who did is
    # what the person wrote, else who sent that message or email; "" when they cleared it.
    room: int | None = None
    room_name: str | None = None
    room_message: int | None = None
    asked_by: str | None = None
    asked_by_id: str | None = None
    # What they wrote, shortened, and when.
    asked_text: str = ""
    asked_at: str | None = None
    # The run that prepared the work.
    prepared_in: int | None = None


class ListTasks(BaseModel):
    model_config = ConfigDict(extra="forbid")

    include_done: bool = False


class TaskList(BaseModel):
    tasks: list[Task]


class SaveTask(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int | None = None
    title: str = Field(min_length=1, max_length=500)
    notes: str = Field(default="", max_length=20000)
    status: TaskStatus = "todo"
    due: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    thread: int | None = None
    proposed: bool = False
    # Who asked, in the person's words. None leaves it as it is, "" clears it.
    asked_by: str | None = Field(default=None, max_length=200)


class TaskAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int


Repeat = Literal["none", "interval", "day", "week", "month", "year"]
# Monday is 0, as Python's weekday().
Weekday = Literal[0, 1, 2, 3, 4, 5, 6]


class Reminder(BaseModel):
    id: int
    title: str
    when: str
    repeat: Repeat
    thread: int | None
    task: int | None
    source: Literal["user", "agent"]
    proposed: bool
    # Nothing more to ring. It's still open until `completed` says when it was ticked.
    fired: bool
    # The last time it went off, until that's ticked. A repeating one's `when` has moved on.
    rang: str | None = None
    notes: str = ""
    # Rings this long before its time.
    early_minutes: int = 0
    completed: str | None = None
    created: str | None = None
    source_ref: SourceRef | None = None
    updated: str | None = None
    looks_done: str | None = None
    # For repeat "interval": how many minutes apart, such as 60 for hourly.
    every_minutes: int | None = None
    # Only on these days (Monday is 0). None is every day.
    days: list[Weekday] | None = None
    # Only between these local times, as HH:MM. Both or neither.
    window_start: str | None = None
    window_end: str | None = None
    # The last day it goes off, YYYY-MM-DD.
    until: str | None = None
    # The messenger room and message that asked: filled by code, never by a model. Who did is
    # what the person wrote, else who sent that message or email; "" when they cleared it.
    room: int | None = None
    room_name: str | None = None
    room_message: int | None = None
    asked_by: str | None = None
    asked_by_id: str | None = None
    # What they wrote, shortened, and when.
    asked_text: str = ""
    asked_at: str | None = None
    # The run that prepared the work.
    prepared_in: int | None = None


class ListReminders(BaseModel):
    # Those ticked lately too.
    include_done: bool = False


class ReminderList(BaseModel):
    reminders: list[Reminder]


class SaveReminder(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int | None = None
    title: str = Field(min_length=1, max_length=500)
    when: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}")
    repeat: Repeat = "none"
    thread: int | None = None
    task: int | None = None
    proposed: bool = False
    every_minutes: int | None = Field(default=None, ge=5, le=1440)
    days: list[Weekday] | None = None
    window_start: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    window_end: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    until: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    # Who asked, as in SaveTask.
    asked_by: str | None = Field(default=None, max_length=200)


class SnoozeReminder(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int
    minutes: int = Field(default=60, ge=1, le=100000)


class ReminderAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int


TodoKind = Literal["task", "reminder"]


class SaveTodo(BaseModel):
    """A to-do from the To do page. Without an id it's a new one; with one, only what's sent
    changes. A time makes it ring."""

    model_config = ConfigDict(extra="forbid")

    kind: TodoKind = "task"
    id: int | None = None
    title: str = Field(default="", min_length=1, max_length=500)
    notes: str = Field(default="", max_length=20000)
    due: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    time: str | None = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    # Rings this long before its time, up to four weeks.
    early_minutes: int = Field(default=0, ge=0, le=40320)
    repeat: Repeat = "none"
    every_minutes: int | None = Field(default=None, ge=5, le=1440)
    days: list[Weekday] | None = None
    until: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    # Who asked, in the person's words, and the room it belongs to.
    asked_by: str = Field(default="", max_length=200)
    room: int | None = None
    # The conversation it was made from.
    thread: int | None = None
    proposed: bool = False
    # Where a removed one came from, sent back when the removal is undone.
    room_message: int | None = None
    source_message: int | None = None
    prepared_in: int | None = None


class FinishTodo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: TodoKind
    id: int
    # False takes the tick back.
    done: bool = True
    # The time it was shown with, so a repeating one is ticked for that time only.
    when: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}")


class TodoDone(BaseModel):
    """Which to-do it is now: one that gets a time, or loses it, is kept elsewhere."""

    kind: TodoKind
    id: int


class TodoPin(BaseModel):
    """A room or a person whose to-dos show as a group."""

    id: int
    room: int | None
    # Their name as it's compared: one space between words, no capitals.
    person: str | None
    name: str
    created: str


class ListTodoPins(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TodoPins(BaseModel):
    pins: list[TodoPin]


class PinTodos(BaseModel):
    """One room or one person."""

    model_config = ConfigDict(extra="forbid")

    room: int | None = None
    person: str | None = Field(default=None, max_length=200)
    pinned: bool = True
    # When it was first pinned, so Undo puts it back in its place.
    created: str | None = Field(default=None, max_length=40)


class PlannerDone(BaseModel):
    ok: bool = True
    # What was made or changed.
    id: int | None = None


HabitIcon = Literal[
    "water", "stretch", "eyes", "walk", "tea", "medicine",
    "breathe", "fruit", "read", "rest", "sun", "clock",
]  # fmt: skip


class Habit(BaseModel):
    """A small thing that repeats within the day, such as drinking water: one mark on Today that
    fills a step each time, never a to-do of its own."""

    id: int
    name: str
    icon: HabitIcon
    every_minutes: int
    # Local, as HH:MM.
    window_start: str
    window_end: str
    # Monday to Friday only.
    weekdays: bool
    # Whether it reminds at its times.
    remind: bool
    # Whether today is one of its days.
    today: bool
    # How often today, and out of how many times.
    done: int
    of: int


class ListHabits(BaseModel):
    model_config = ConfigDict(extra="forbid")


class HabitList(BaseModel):
    habits: list[Habit]


class SaveHabit(BaseModel):
    """Something small to do several times a day. Without an id it's a new one."""

    model_config = ConfigDict(extra="forbid")

    id: int | None = None
    name: str = Field(min_length=1, max_length=40)
    icon: HabitIcon = "clock"
    every_minutes: int = Field(default=60, ge=15, le=720)
    window_start: str = Field(default="09:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    window_end: str = Field(default="17:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    weekdays: bool = False
    remind: bool = True


class StepHabit(BaseModel):
    """Done once more today, or one taken back."""

    model_config = ConfigDict(extra="forbid")

    id: int
    by: Literal[1, -1] = 1


class RemoveHabit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int
    # False puts it back, with today's count.
    removed: bool = True
