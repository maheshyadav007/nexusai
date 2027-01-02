from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from nexusai.contracts.agent import SourceRef, WaitFor

# Stopped is closed without being done: called off.
TaskStatus = Literal["todo", "in_progress", "done", "stopped"]
# Every task is the person's own. This only says who is doing it, and it can change midway.
DoneBy = Literal["me", "posty"]
# What happens to a message written for a task: kept ready, kept ready while the rest goes on, or
# sent to the task's own people.
Sending = Literal["prepare", "ask", "auto"]
StepState = Literal["pending", "in_progress", "done"]
# Where a task Posty is doing stands. Worked out from its steps and messages, never stored.
# Planned: it starts at a time of its own that hasn't come.
TaskStage = Literal["planned", "working", "waiting_you", "waiting_others"]
MessageState = Literal["ready", "sending", "sent", "failed", "held", "dropped"]


class TaskPerson(BaseModel):
    """Someone a task needs, with where to reach them: a mail address or a room."""

    id: int
    name: str
    address: str = ""
    room: int | None = None
    room_name: str | None = None
    # They have answered since they were last written to.
    answered: bool = False


class TaskFile(BaseModel):
    id: int
    # As the documents list has it, such as "u:12".
    key: str
    name: str


class TaskMessage(BaseModel):
    """A mail or a room message Posty wrote, for a step or for the chat it was asked in."""

    id: int
    task: int | None = None
    step: int | None = None
    # Whom of the task's people it's for.
    people: list[int] = Field(default_factory=list)
    kind: Literal["mail", "room"]
    # Who it goes to, as shown: a name, else the address, or the room.
    to_name: str
    to: list[str] = Field(default_factory=list)
    cc: list[str] = Field(default_factory=list)
    room: int | None = None
    subject: str = ""
    text: str
    state: MessageState
    # Why it wasn't sent, or is held back.
    note: str = ""
    # A repeat to someone who hasn't answered.
    reminder: bool = False
    created: str
    sent: str | None = None


class WorkStep(BaseModel):
    id: int
    text: str
    state: StepState = "pending"
    # Whose answer it needs, by their id in the task.
    person: int | None = None
    result: str = ""
    # Where the result came from, by address: "mail:12", "message:40", "doc:u:3".
    source: str = ""
    # When it was done.
    at: str | None = None
    # What has to come first, when that isn't an answer from its person.
    waits_for: WaitFor | None = None
    waits_text: str = ""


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
    done_by: DoneBy = "me"
    # What has to be true for it to be done.
    done_when: str = ""
    sending: Sending = "ask"
    # The chat Posty works on it in, and the one it was set up in.
    chat: str | None = None
    set_up_in: str | None = None
    # When Posty first started on it.
    started: str | None = None
    # When Posty begins, in local time. Empty once it has begun, or when nobody gave a time.
    start_at: str | None = None
    # When anyone quiet is reminded, in local time.
    nudge_at: str | None = None
    # What came of it, in Markdown.
    result: str = ""
    # Why Posty needs the person, when it can't go on alone.
    needs: str = ""
    # Who is working on a part Posty gave them, so the task waits for them.
    handed: str = ""
    stage: TaskStage | None = None
    # Messages waiting for the person's Send, and people who haven't answered.
    ready: int = 0
    waiting: int = 0
    steps: list[WorkStep] = Field(default_factory=list)
    people: list[TaskPerson] = Field(default_factory=list)
    files: list[TaskFile] = Field(default_factory=list)
    messages: list[TaskMessage] = Field(default_factory=list)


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


class TaskPersonInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=200)
    address: str = Field(default="", max_length=320)
    room: int | None = None


class TaskFileInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str = Field(min_length=1, max_length=300)
    name: str = Field(min_length=1, max_length=500)


class WorkStepInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # An existing step, to keep it.
    id: int | None = None
    text: str = Field(min_length=1, max_length=300)
    # By name, one of the task's people.
    person: str = Field(default="", max_length=200)
    waits_for: WaitFor | None = None
    # That in words, for the screen.
    waits_text: str = Field(default="", max_length=500)


class PlanTask(BaseModel):
    """Sets a task up, or changes what it holds. Only what's sent changes. Steps that are done, and
    messages that went out, stay whatever is sent."""

    model_config = ConfigDict(extra="forbid")

    id: int | None = None
    title: str | None = Field(default=None, min_length=1, max_length=500)
    notes: str | None = Field(default=None, max_length=20000)
    due: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    done_when: str | None = Field(default=None, max_length=1000)
    sending: Sending | None = None
    nudge_at: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$")
    # Null on one that waits for its time starts it now.
    start_at: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$")
    steps: list[WorkStepInput] | None = Field(default=None, max_length=20)
    people: list[TaskPersonInput] | None = Field(default=None, max_length=20)
    files: list[TaskFileInput] | None = Field(default=None, max_length=20)
    thread: int | None = None
    matter: int | None = None
    # The chat it's set up in, which shows its card.
    set_up_in: str | None = Field(default=None, max_length=80)
    # A new one waits under Suggested until it's started or kept.
    proposed: bool = True


class ChangeStep(BaseModel):
    """One step, by the person: ticked, answered, reworded, added or removed."""

    model_config = ConfigDict(extra="forbid")

    task: int
    # Left out, it's a new step.
    id: int | None = None
    text: str | None = Field(default=None, min_length=1, max_length=300)
    done: bool | None = None
    result: str | None = Field(default=None, max_length=2000)
    remove: bool = False


class HandTask(BaseModel):
    """Who does it from now on. The first time it's Posty, that starts it."""

    model_config = ConfigDict(extra="forbid")

    id: int
    to: DoneBy


class StartTask(BaseModel):
    """Posty starts on it, and what's ready for it goes out."""

    model_config = ConfigDict(extra="forbid")

    id: int


class SendMessages(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ids: list[int] = Field(min_length=1, max_length=100)


class ChangeMessage(BaseModel):
    """A message that hasn't gone out, in the person's words."""

    model_config = ConfigDict(extra="forbid")

    id: int
    subject: str | None = Field(default=None, max_length=1000)
    text: str | None = Field(default=None, min_length=1, max_length=100_000)


class MessageAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int


class ListPrepared(BaseModel):
    """Every message waiting for a Send, or all those written in one chat outside a task."""

    model_config = ConfigDict(extra="forbid")

    session: str | None = None


class PreparedMessage(BaseModel):
    message: TaskMessage
    # The task's name, for a list across tasks.
    title: str = ""
    # The chat it was written in, and the tool call that wrote it.
    session: str | None = None
    call: str | None = None


class PreparedMessages(BaseModel):
    messages: list[PreparedMessage]


class GetTask(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int


class ListSetUp(BaseModel):
    """The tasks a chat shows as cards: set up in it, or worked on in it."""

    model_config = ConfigDict(extra="forbid")

    session: str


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
