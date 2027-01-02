"""Tools for the person's own data, each able to create, change and remove, and to do many at once.

Every tool here goes through the same door as file and command tools, so its permission is set in
Settings. A session that has read mail always asks before changing anything.
"""

import re
import sqlite3
import time
import uuid
from collections.abc import Callable, Iterable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from functools import partial
from typing import Annotated, Any, Literal, cast, get_args

from langchain_core.tools import InjectedToolCallId
from pydantic import BaseModel, Field, ValidationError, model_validator

from nexusai.contracts.agent import (
    RunSchedule,
    SaveCheck,
    SaveTrigger,
    Schedule,
    SetRoutineEnabled,
    SkipRoutine,
    WaitFor,
)
from nexusai.contracts.documents import ListDocuments, RemoveDocument, UpdateDocument
from nexusai.contracts.mail import (
    AddPstImport,
    CategoryName,
    CategorySaved,
    Draft,
    DraftList,
    GetPstImports,
    ListDrafts,
    ListThreads,
    MailRule,
    MergeCategories,
    MoveThread,
    PstImport,
    PstImports,
    Recipient,
    ReorderCategories,
    RuleActions,
    RuleCondition,
    SaveCategory,
    SearchMail,
    SearchResults,
    SendDraft,
    SetThreadCategory,
    SetThreadFlag,
    SetThreadRead,
    SetThreadStatus,
    ThreadList,
    UpdateCategory,
)
from nexusai.contracts.mail import RemoveDraft as RemoveDraftCommand
from nexusai.contracts.panels import GetPanelBoard, Panel, PanelBoard, PanelFilters
from nexusai.contracts.planner import (
    ListReminders,
    ListTasks,
    Reminder,
    ReminderList,
    Task,
    TaskList,
)
from nexusai.kernel.database import connect_raw
from nexusai.kernel.module import CommandError, Context
from nexusai.modules.agent import (
    cards,
    citations,
    clock,
    drafts,
    paging,
    results,
    routines,
    scheduler,
    signals,
    sources,
)
from nexusai.modules.agent import skills as skills_module
from nexusai.modules.agent.kinds import address
from nexusai.modules.agent.matters import RECENTLY_DONE_DAYS
from nexusai.modules.agent.sources import brief
from nexusai.modules.documents import module as documents_module
from nexusai.modules.mail import module as mail
from nexusai.modules.mail import rules as mail_rules
from nexusai.modules.mail import sorting as mail_sorting
from nexusai.modules.messages.source import room_name
from nexusai.modules.panels import module as panels
from nexusai.modules.planner import module as planner
from nexusai.modules.semantic import module as semantic

# What read_database can see. Masking tokens, approvals and the event log stay out of reach.
WEAK_MATCHES_SHOWN = 5
# A search of the usual places is over in seconds; past this, the agent hears what's found so far.
PST_SEARCH_WAIT_SECONDS = 20.0
READABLE_TABLES = frozenset(
    {
        "messages",
        "threads",
        "message_parts",
        "mail_categories",
        "tasks",
        "reminders",
        "schedules",
        "agent_sessions",
        "notifications",
    }
)
MAX_ROWS = 200
MAX_CELL = 2000
QUERY_SECONDS = 5.0
PROGRESS_STEPS = 10_000
SELECT_ONLY = re.compile(r"^\s*(select|with)\b", re.IGNORECASE)
MOVABLE = {"inbox", "archive"}
# Rooms or people named when none fits the one asked for.
ROOMS_NAMED = 20


def _room_key(name: str) -> str:
    """People say "plm core" for the room #plm-core."""
    return planner.person_key(re.sub(r"[-_#]+", " ", name))


Guard = Callable[..., str]
Spec = tuple[Callable[..., str], type[BaseModel], str]


# Any web address in a message, listed on the approval so a link built from mail is seen.
LINK = re.compile(r"https?://[^\s<>\")\]]+")


class _Call(BaseModel):
    tool_call_id: Annotated[str, InjectedToolCallId]


# Tasks and reminders


class _TaskItem(BaseModel):
    title: str = Field(description="What needs doing.")
    due: str | None = Field(default=None, description="YYYY-MM-DD, if it has a date.")
    notes: str = Field(default="", description="Any detail worth keeping.")
    thread_id: int | None = Field(default=None, description="The related conversation, if any.")
    asked_by: str | None = Field(default=None, description="Who asked for it, if someone did.")
    room: str | None = Field(default=None, description="The messenger room it belongs to, by name.")


class _NewTasks(_Call):
    tasks: list[_TaskItem] = Field(description="One or many.")


class _TaskChange(BaseModel):
    task_id: int = Field(description="The number in its [task:N].")
    title: str | None = None
    due: str | None = Field(default=None, description="YYYY-MM-DD.")
    clear_due: bool = Field(default=False, description="Remove the due date.")
    notes: str | None = None
    status: str | None = Field(default=None, description="todo, in_progress or done.")
    asked_by: str | None = Field(default=None, description="Who asked for it, if someone did.")
    room: str | None = Field(default=None, description="The messenger room it belongs to, by name.")
    accept: bool = Field(default=False, description="Accept a task that was only suggested.")


class _ChangeTasks(_Call):
    changes: list[_TaskChange] = Field(description="One or many.")


class _TaskIds(_Call):
    task_ids: list[int] = Field(description="The number in each [task:N]. One or many.")


class _ListTasks(_Call):
    include_done: bool = Field(
        default=False, description="Include all finished tasks, not just the last two days'."
    )
    of: str | None = Field(
        default=None,
        description="Only what's from this messenger room or person, by name. Lists reminders too.",
    )
    page: int = paging.page_field()


class _Page(_Call):
    page: int = paging.page_field()


REPEAT_HELP = (
    "none, interval, day, week, month or year. For more than once a day use interval with"
    " every_minutes, or words like hourly or every 2 hours."
)


class _ReminderItem(BaseModel):
    title: str = Field(description="What to remind the person about.")
    when: str = Field(description="YYYY-MM-DDTHH:MM, in the person's local time: the first time.")
    repeat: str = Field(default="none", description=REPEAT_HELP)
    every_minutes: int | None = Field(
        default=None, description="For repeat interval: minutes apart, such as 60 for hourly."
    )
    days: list[str] | None = Field(
        default=None,
        description="Only on these days: monday to sunday, or weekdays or weekends. Leave out for every day.",
    )
    between: str | None = Field(
        default=None,
        description="Only between these local times, as HH:MM-HH:MM, such as 10:00-20:00.",
    )
    until: str | None = Field(default=None, description="The last day it goes off, YYYY-MM-DD.")
    remind_before_minutes: int = Field(
        default=0, ge=0, le=40320, description="Remind this long before `when`, such as 60."
    )
    notes: str = Field(default="", description="Any detail worth keeping.")
    thread_id: int | None = Field(default=None, description="The related conversation, if any.")
    asked_by: str | None = Field(default=None, description="Who asked for it, if someone did.")
    room: str | None = Field(default=None, description="The messenger room it belongs to, by name.")


class _NewReminders(_Call):
    reminders: list[_ReminderItem] = Field(description="One or many.")


class _ReminderChange(BaseModel):
    reminder_id: int = Field(description="The number in its [reminder:N].")
    title: str | None = None
    when: str | None = Field(default=None, description="YYYY-MM-DDTHH:MM.")
    repeat: str | None = Field(default=None, description=REPEAT_HELP)
    every_minutes: int | None = Field(
        default=None, description="For repeat interval: minutes apart, such as 60 for hourly."
    )
    days: list[str] | None = Field(
        default=None,
        description="Only on these days: monday to sunday, or weekdays or weekends. Leave out for every day.",
    )
    between: str | None = Field(
        default=None,
        description="Only between these local times, as HH:MM-HH:MM, such as 10:00-20:00.",
    )
    until: str | None = Field(default=None, description="The last day it goes off, YYYY-MM-DD.")
    snooze_minutes: int | None = Field(default=None, description="Push it back this far from now.")
    done: bool | None = Field(
        default=None,
        description="Tick it off. A repeating one is ticked for its last time, and goes on.",
    )
    remind_before_minutes: int | None = Field(
        default=None, ge=0, le=40320, description="Remind this long before `when`, such as 60."
    )
    notes: str | None = None
    asked_by: str | None = Field(default=None, description="Who asked for it, if someone did.")
    room: str | None = Field(default=None, description="The messenger room it belongs to, by name.")
    accept: bool = Field(default=False, description="Accept a reminder that was only suggested.")


class _ChangeReminders(_Call):
    changes: list[_ReminderChange] = Field(description="One or many.")


class _ReminderIds(_Call):
    reminder_ids: list[int] = Field(description="The number in each [reminder:N]. One or many.")


class _PinTodos(_Call):
    name: str = Field(description="The messenger room or person, by name.")
    pinned: bool = Field(default=True, description="false takes the pin off.")


class _Nothing(_Call):
    pass


# Mail


class _ListMail(_Call):
    folder: str = Field(
        default="priority", description="priority, important, starred, all, sent, archive or trash."
    )
    category: str | None = Field(default=None, description="Only this category.")
    page: int = paging.page_field()


class _ChangeMail(_Call):
    thread_ids: list[int] = Field(description="The conversations. One or many, all in one call.")
    category: str | None = Field(default=None, description="File under this category.")
    clear_category: bool = Field(default=False, description="Take them out of their category.")
    status: str | None = Field(
        default=None, description="none, waiting_on_you, waiting_on_others, resolved or fyi."
    )
    flagged: bool | None = None
    read: bool | None = None
    move_to: str | None = Field(default=None, description="archive or inbox.")


class _ThreadIds(_Call):
    thread_ids: list[int] = Field(description="The conversations. One or many.")


class _CategoryItem(BaseModel):
    name: str = Field(description="A short name, like Invoices.")
    in_priority: bool = Field(default=True, description="Show this in the Priority inbox.")
    mode: Literal["exact", "smart"] | None = None
    description: str = Field(default="", max_length=500)
    sender: str | None = Field(
        default=None, description="File mail from this exact email address here automatically."
    )
    subject: str | None = Field(
        default=None,
        description="File mail whose subject starts with this literal prefix here automatically.",
    )


class _NewCategories(_Call):
    categories: list[_CategoryItem] = Field(description="One or many.")


class _CategoryNames(_Call):
    names: list[str] = Field(description="One or many. Their mail stays, without the label.")


class _UpdateMailFolders(_Call):
    action: Literal["change", "merge", "reorder"] = Field(
        description="change one folder (name, new_name, in_priority, sender, subject, clear_rule, "
        "mode, description); merge several (names, into); or reorder them all (names, in order)."
    )
    name: str | None = Field(default=None, description="change: the folder as it's called now.")
    new_name: str | None = Field(default=None, description="change: rename it; its mail goes too.")
    in_priority: bool | None = Field(default=None, description="change: show it in Priority.")
    sender: str | None = Field(default=None, description="change: file mail from this sender here.")
    subject: str | None = Field(
        default=None, description="change: file mail with this subject here."
    )
    clear_rule: bool = Field(
        default=False, description="change: stop filing mail here automatically."
    )
    mode: Literal["exact", "smart"] | None = None
    description: str | None = Field(default=None, max_length=500)
    names: list[str] | None = Field(
        default=None,
        description="merge: the folders to fold in. reorder: every folder, in the order to show.",
    )
    into: str | None = Field(
        default=None, description="merge: the folder they become; made if new."
    )


class _Rule(_Call):
    name: str = Field(description="What to call the rule. Saving an existing name replaces it.")
    sender: str | None = Field(default=None, description="Matches this sender or domain.")
    subject: str | None = Field(default=None, description="Matches this in the subject.")
    body: str | None = Field(default=None, description="Matches this in the text.")
    category: str | None = Field(default=None, description="File matching mail here.")
    mark_read: bool = False
    skip_agent: bool = Field(default=False, description="Don't use the model on matching mail.")
    notify: bool = False
    enabled: bool = True


class _MoveSender(_Call):
    sender: str = Field(description="The sender's email address.")
    side: Literal["reads", "ignores"] = Field(
        description="reads: the AI reads its mail. ignores: it's kept from the AI."
    )
    folder: str | None = Field(
        default=None, description="Where to file it. Left out, it keeps its folder, or Automated."
    )


class _RuleNames(_Call):
    names: list[str] = Field(description="From list_rules. One or many.")


class _SendMail(_Call):
    to: list[str] = Field(description="Email addresses to send to.")
    subject: str = Field(description="The subject line.")
    body: str = Field(description="The message, as plain text.")
    cc: list[str] = Field(default_factory=list, description="Addresses to copy.")
    thread_id: int | None = Field(default=None, description="The conversation this replies in.")
    draft_id: int | None = Field(default=None, description="The draft this sends, if any.")


class _SaveDraft(_Call):
    draft_id: int | None = Field(
        default=None, description="Change this draft instead of a new one."
    )
    to: list[str] = Field(default_factory=list, description="Email addresses to send to.")
    cc: list[str] = Field(default_factory=list, description="Addresses to copy.")
    subject: str = Field(default="", description="The subject line.")
    body: str = Field(default="", description="The message, as plain text.")
    thread_id: int | None = Field(default=None, description="The conversation this replies in.")


class _DraftIds(_Call):
    draft_ids: list[int] = Field(description="From list_drafts. One or many.")


# Everything else


class _FindPst(_Call):
    everywhere: bool = Field(
        default=False,
        description=(
            "Look on the whole computer, not just where Outlook and people usually keep them."
            " Slower; use it only when the usual places found nothing."
        ),
    )


class _ImportPst(_Call):
    path: str = Field(
        min_length=1, max_length=1000, description="The full path of the .pst or .ost file."
    )


class _Query(_Call):
    sql: str = Field(
        description=(
            "One read-only SELECT. Tables: messages, threads, message_parts, mail_categories,"
            " tasks, reminders, schedules, agent_sessions, notifications."
        )
    )


class _MeaningSearch(_Call):
    query: str = Field(description="What you're looking for, in plain words.")
    scope: str = Field(default="all", description="all, mail or documents.")
    page: int = paging.page_field()


Weekday = Literal["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
WEEKDAYS: tuple[Weekday, ...] = cast("tuple[Weekday, ...]", Weekday.__args__)  # type: ignore[attr-defined]
Every = Literal["once", "hour", "day", "weekdays", "week", "month", "year"]
CLOCK = r"^([01]\d|2[0-3]):[0-5]\d$"
DAY = r"^\d{4}-\d{2}-\d{2}$"
EVERY_HELP = (
    "once (needs date), hour, day, weekdays (Monday to Friday), week (needs weekday),"
    " month (needs month_day) or year (needs month and month_day)."
)


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _today() -> str:
    return datetime.now().astimezone().strftime("%Y-%m-%d")


class _When(_Call):
    """When a schedule runs. Checked before anything is shown to the person, so a wrong call is
    fixed by the model rather than approved and then failing."""

    every: Every | None = Field(default=None, description=EVERY_HELP)
    time: str | None = Field(
        default=None, pattern=CLOCK, description="24-hour HH:MM local time, like 17:00 for 5 pm."
    )
    weekday: Weekday | None = Field(default=None, description="For every=week, like Friday.")
    month_day: int | None = Field(
        default=None, ge=1, le=31, description="For month or year: 1 to 31. 31 means the last day."
    )
    month: int | None = Field(default=None, ge=1, le=12, description="For year: 1 to 12.")
    date: str | None = Field(default=None, pattern=DAY, description="For once: YYYY-MM-DD.")
    until: str | None = Field(
        default=None,
        pattern=DAY,
        description="Last day it runs, YYYY-MM-DD. Leave out to keep going.",
    )

    @model_validator(mode="after")
    def _complete(self) -> _When:
        today = _today()
        if self.date and self.date < today:
            raise ValueError(f"date {self.date} is in the past; today is {today}")
        if self.until and self.until < today:
            raise ValueError(f"until {self.until} is in the past; today is {today}")
        return self


DELIVER_HELP = (
    "Where each run's result goes: chat (its own chat), today (a line on Today), draft to <who>,"
    " task, document, or email to <who>."
)


class _RoutineParts(BaseModel):
    """What a run does, besides when: the method (a skill), and how the app checks the result."""

    skills: list[str] | None = Field(
        default=None,
        description="Skills that hold the method, by name from list_skills. Never write the method"
        " yourself: without one, ask for a skill.",
    )
    arguments: dict[str, str] | None = Field(
        default=None, description='Values for the skill\'s arguments, like {"for": "Ravi"}.'
    )
    deliver_to: str | None = Field(default=None, max_length=200, description=DELIVER_HELP)
    success_check: str | None = Field(
        default=None,
        max_length=500,
        description="Something the app can check after a run, like: a draft to Ravi exists.",
    )
    avoid: str | None = Field(default=None, max_length=500, description="What not to do.")
    context: str | None = Field(
        default=None,
        max_length=300,
        description="What to read each run. Default: since the last run.",
    )


class _NewSchedule(_When, _RoutineParts):
    name: str = Field(min_length=1, max_length=200, description="Short, like Friday team status.")
    instructions: str = Field(
        min_length=1,
        description="The outcome: what should be true after a run, complete on its own.",
    )
    every: Every = Field(default="day", description=EVERY_HELP)
    time: str = Field(
        default="08:00", pattern=CLOCK, description="24-hour HH:MM local time, like 17:00 for 5 pm."
    )
    token_limit: int = Field(default=0, ge=0, description="Most tokens per run. 0 means no limit.")
    starts: Literal["time", "mail", "check"] = Field(
        default="time",
        description="What starts it: time (every, time and the rest); mail, when new mail like "
        "mail_from, mail_subject, mail_words or mentions_me arrives; or check, a web address looked "
        "at every so often (check_url).",
    )
    mail_from: str = Field(
        default="", max_length=200, description="mail: from this address or domain."
    )
    mail_subject: str = Field(
        default="", max_length=200, description="mail: these words in the subject."
    )
    mail_words: str = Field(default="", max_length=500, description="mail: these words anywhere.")
    mentions_me: bool = Field(default=False, description="mail: only mail that names the person.")
    urgent_only: bool = Field(default=False, description="mail: only mail judged urgent.")
    check_url: str | None = Field(default=None, max_length=2000, description="check: the address.")
    check_every_minutes: int = Field(default=60, ge=5, le=1440, description="check: how often.")

    @model_validator(mode="after")
    def _needs(self) -> _NewSchedule:
        if self.starts == "check" and not self.check_url:
            raise ValueError("starts='check' needs check_url, the address to look at")
        if self.starts != "time":
            return self
        needs = {
            "once": ("date", "date='2026-12-01'"),
            "week": ("weekday", "weekday='Friday'"),
            "month": ("month_day", "month_day=1"),
            "year": ("month", "month=4, month_day=1"),
        }.get(self.every)
        if needs and getattr(self, needs[0]) is None:
            raise ValueError(f"every='{self.every}' needs {needs[0]}, such as {needs[1]}")
        if self.every == "year" and self.month_day is None:
            raise ValueError("every='year' needs month_day as well, such as month=4, month_day=1")
        return self


class _ChangeSchedule(_When, _RoutineParts):
    routine_id: int = Field(description="From list_routines.")
    name: str | None = Field(default=None, min_length=1, max_length=200)
    instructions: str | None = Field(default=None, min_length=1, description="The new outcome.")
    mail_from: str | None = Field(default=None, max_length=200)
    mail_subject: str | None = Field(default=None, max_length=200)
    mail_words: str | None = Field(default=None, max_length=500)
    mentions_me: bool | None = Field(default=None, description="mail: only mail that names them.")
    urgent_only: bool | None = Field(default=None, description="mail: only mail judged urgent.")
    check_url: str | None = Field(default=None, max_length=2000)
    check_every_minutes: int | None = Field(default=None, ge=5, le=1440)
    enabled: bool | None = Field(default=None, description="false pauses it, true resumes it.")
    skip_next: bool | None = Field(
        default=None,
        description="true leaves out only its next run, false takes that back. Give it alone.",
    )
    token_limit: int | None = Field(default=None, ge=0)


# "Remind me to drink water", "reminder: stand up". Anything with more to do than telling the
# person, such as "remind me what's due and draft the replies", is real work for a schedule.
ONLY_REMINDER = re.compile(
    r"^\s*(?:please\s+)?(?:remind(?:\s+(?:me|them|the person|him|her))?\s+(?:to|about|that)\b|reminder\s*:)",
    re.IGNORECASE,
)
MORE_WORK = re.compile(
    r"\b(?:draft|write|send|summari[sz]e|check|search|find|list|read|file|move|email|reply|prepare)\b",
    re.IGNORECASE,
)


def _only_a_reminder(instructions: str) -> bool:
    text = " ".join(instructions.split())
    return bool(ONLY_REMINDER.match(text)) and not MORE_WORK.search(text) and len(text) <= 200


class _Wait(_Call):
    mail_from: str = Field(
        default="", max_length=200, description="Wait for mail from this person or address."
    )
    mail_subject: str = Field(
        default="", max_length=200, description="mail: when they gave the subject itself."
    )
    mail_words: str = Field(
        default="",
        max_length=500,
        description="mail: what it is, in plain words, such as 'the result of the lift inspection'.",
    )
    mentions_me: bool = Field(default=False, description="mail: only mail that names the person.")
    urgent_only: bool = Field(default=False, description="mail: only mail judged urgent.")
    room: int | None = Field(
        default=None, description="Wait for a message in this room, from messages_rooms."
    )
    message_from: str = Field(
        default="", max_length=200, description="room: only from this person."
    )
    message_words: str = Field(
        default="", max_length=500, description="room: what it says, in plain words."
    )
    answer_to: int | None = Field(
        default=None, description="room: only an answer to this message, by its #number."
    )


def _wait_from(db: Any, given: dict[str, Any]) -> WaitFor | None:
    """What the call asks to wait for, or None when it names no mail and no room."""
    from nexusai.modules.agent import waits
    from nexusai.modules.messages import store

    mail = {
        "sender": given.get("mail_from") or "",
        "subject": given.get("mail_subject") or "",
        "words": given.get("mail_words") or "",
        "mentions_me": bool(given.get("mentions_me")),
        "urgent": bool(given.get("urgent_only")),
    }
    room, answers = given.get("room"), given.get("answer_to")
    message = {"sender": given.get("message_from") or "", "words": given.get("message_words") or ""}
    in_room = room is not None or answers is not None or any(message.values())
    if in_room and any(mail.values()):
        raise CommandError("wakeup.wait", "Wait for a mail or a room message, not both.", 422)
    if any(mail.values()):
        return waits.check(db, WaitFor.model_validate({"on": "mail", **mail}))
    if not in_room:
        return None
    asked = None
    if room is not None and answers is not None:
        found = store.around(db, room, answers, 0, 0)
        if not found:
            raise CommandError("wakeup.wait", f"There's no message #{answers} there.", 422)
        asked = found[0].id
    return waits.check(
        db, WaitFor.model_validate({"on": "message", "room": room, "answer_to": asked, **message})
    )


def _at_words(due: datetime | None, what: str) -> str:
    """When, for what the person approves: "on …", "when this comes: …", or both."""
    at = f"on {clock.local(due.isoformat())}" if due is not None else ""
    coming = f"when this comes: {what}" if what else ""
    return " or ".join(part for part in (at, coming) if part)


class _WakeMe(_Wait):
    title: str = Field(
        default="",
        description="Always give one. What the person sees: up to 7 words naming what you'll do, no time in it."
        " 'Report, app summary, AI trends and trivia'",
    )
    purpose: str = Field(
        min_length=1,
        max_length=1000,
        description="What to do then, complete by itself: 'Check whether Ravi sent the test plan;"
        " if not, draft a nudge.'",
    )
    when: str | None = Field(
        default=None,
        description="YYYY-MM-DDTHH:MM in the person's local time. Leave out when giving minutes,"
        " or when only something to wait for starts it.",
    )
    minutes: int | None = Field(
        default=None, ge=1, description="Minutes from now, such as 120 for 'in 2 hours'."
    )
    person_asked: bool = Field(
        default=False, description="true when the person asked for it, false when it's your idea."
    )


class _WakeUpId(_Call):
    wakeup_id: int = Field(description="From list_wakeups.")


class _ListWakeUps(_Call):
    all_chats: bool = Field(
        default=False, description="true for every chat's, false for this chat's."
    )


class _ChangeWakeUp(_Wait):
    wakeup_id: int = Field(description="From list_wakeups.")
    title: str | None = Field(
        default=None, description="Its new title, up to 7 words, if what to do changes."
    )
    purpose: str | None = Field(
        default=None, min_length=1, max_length=1000, description="What to do then, if that changes."
    )
    when: str | None = Field(
        default=None, description="Its new time: YYYY-MM-DDTHH:MM in the person's local time."
    )
    minutes: int | None = Field(default=None, ge=1, description="Or minutes from now.")
    run_now: bool = Field(
        default=False, description="true runs it now instead, such as one that was missed."
    )


class _ListRoutines(_Call):
    routine_id: int | None = Field(
        default=None, description="One routine's id, for its instructions and recent runs."
    )


class _ScheduleId(_Call):
    routine_id: int = Field(description="From list_routines.")


class _ScheduleIds(_Call):
    routine_ids: list[int] = Field(min_length=1, description="From list_routines. One or many.")


class _ListDocuments(_Call):
    query: str = Field(default="", description="Words to look for. Empty lists recent ones.")
    page: int = paging.page_field()


class _ChangeDocuments(_Call):
    keys: list[str] = Field(description="From list_documents. One or many.")
    folder: str | None = Field(default=None, description="Move them to this folder.")
    tags: list[str] | None = Field(default=None, description="Replace their tags with these.")


class _DocumentKeys(_Call):
    keys: list[str] = Field(description="From list_documents. Only uploaded ones can be removed.")


class _SavePanel(_Call):
    panel_id: str | None = Field(
        default=None, description="Change this panel instead of a new one."
    )
    title: str = Field(description="What the panel shows.")
    source: str = Field(default="threads", description="threads, documents, tasks or reminders.")
    sender: str | None = None
    subject: str | None = None
    category: str | None = None
    query: str | None = None
    unread_only: bool = False


class _PanelIds(_Call):
    panel_ids: list[str] = Field(description="From list_panels. One or many.")


def run_read_only(ctx: Context, sql: str) -> str:
    """Runs on its own connection that can't write, and can read only the listed tables."""
    if not SELECT_ONLY.match(sql) or ";" in sql.rstrip().rstrip(";"):
        return results.not_done(
            "only one SELECT statement is allowed",
            "bad_input",
            next_move="Send one SELECT, without a semicolon between statements.",
        )
    connection = connect_raw(ctx.config.database_path, ctx.config.database_key)
    began = time.monotonic()

    def authorize(action: int, first: str | None, second: str | None, *_: Any) -> int:
        if action == sqlite3.SQLITE_READ:
            return sqlite3.SQLITE_OK if first in READABLE_TABLES else sqlite3.SQLITE_DENY
        if action in {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE}:
            return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY

    try:
        connection.execute("PRAGMA query_only = ON")
        connection.set_authorizer(authorize)
        connection.set_progress_handler(
            lambda: int(time.monotonic() - began > QUERY_SECONDS), PROGRESS_STEPS
        )
        cursor = connection.execute(sql)
        names = [column[0] for column in cursor.description or []]
        rows = cursor.fetchmany(MAX_ROWS + 1)
    except Exception as error:
        return f"That query didn't run: {error}"
    finally:
        connection.close()
    more = len(rows) > MAX_ROWS
    lines = [" | ".join(names)]
    lines += [" | ".join(str(value)[:MAX_CELL] for value in row) for row in rows[:MAX_ROWS]]
    if more:
        lines.append(
            f"[Stopped at {MAX_ROWS} rows; there are more. Count them with COUNT(*), narrow it with"
            f" WHERE, or read on with LIMIT {MAX_ROWS} OFFSET {MAX_ROWS}.]"
        )
    return "\n".join(lines)


def _size(size: int) -> str:
    return f"{size / 1024**3:.1f} GB" if size >= 1024**3 else f"{max(size // 1024**2, 1)} MB"


def _pst_line(row: PstImport) -> str:
    """One import, as the card shows it, so the agent can say the same."""
    if row.status == "running" and row.stalled_since:
        step = {"opening": "opening the archive", "counting": "counting its mail"}.get(
            row.stage or "", "reading its mail"
        )
        return (
            f"{row.name}: not moving since {row.stalled_since[:16]}, while {step}. It may still be"
            " downloading from OneDrive, or be open in Outlook."
        )
    if row.status == "running" and row.stage in {"opening", "counting"}:
        so_far = f", {row.counted} so far" if row.counted else ""
        return f"{row.name}: {'opening the archive' if row.stage == 'opening' else 'counting its mail' + so_far}."
    done = (
        f"{row.position} of {row.total} read, {row.imported} added, {row.duplicates} already here"
    )
    state = {"queued": "waiting", "running": "importing", "paused": "paused", "done": "finished"}
    if row.status == "failed":
        return f"{row.name}: stopped. {row.error or ''} {done}.".replace("  ", " ")
    return f"{row.name}: {state.get(row.status, row.status)}, {done}."


def _lines(items: Iterable[str]) -> str:
    return "\n".join(f"- {item}" for item in items)


def specs(
    ctx: Context, guard: Guard, wrap_untrusted: Callable[[str], str], session: str
) -> list[Spec]:
    ctx = replace(ctx, actor="agent")
    db = ctx.bus.db
    documents = ctx.config.home / "documents"

    def _refused(checks: list[Callable[[], object]]) -> str | None:
        """Checked before anything is saved or asked, so a value the app can't use is never
        saved as if it worked. The agent hears what to use instead and can fix it."""
        for check in checks:
            try:
                check()
            except CommandError as error:
                return results.refused(error)
        return None

    # Tasks

    def _room(name: str) -> int:
        """The room a name means: the same name, or the only one that has it in its name."""
        rooms = db.fetch_all("SELECT id, name FROM chat_rooms ORDER BY archived, id")
        wanted = _room_key(name)
        same = [r for r in rooms if _room_key(r["name"]) == wanted]
        near = same or [r for r in rooms if wanted and wanted in _room_key(r["name"])]
        if len(near) == 1 or same:
            return int(near[0]["id"])
        names = ", ".join(str(r["name"]) for r in (near or rooms)[:ROOMS_NAMED]) or "none yet"
        raise CommandError(
            "todo.room",
            f"{'More than one' if near else 'No'} room fits {name!r}. Rooms: {names}.",
            422,
        )

    def _whose(change: _TaskItem | _TaskChange | _ReminderItem | _ReminderChange) -> dict[str, Any]:
        found: dict[str, Any] = {}
        if change.asked_by is not None:
            found["asked_by"] = change.asked_by.strip()
        if change.room is not None:
            found["room"] = _room(change.room) if change.room.strip() else None
        return found

    def _group(name: str) -> tuple[int | None, str, set[int], set[int]]:
        """The room or person a name means, among the rooms and whoever asked for something, and
        their tasks and reminders by id."""
        tasks = cast(TaskList, planner.list_tasks(ListTasks(include_done=True), ctx)).tasks
        reminders = cast(
            ReminderList, planner.list_reminders(ListReminders(include_done=True), ctx)
        ).reminders
        wanted = planner.person_key(name)
        items: list[Task | Reminder] = [*tasks, *reminders]
        askers = {planner.person_key(i.asked_by): i.asked_by for i in items if i.asked_by}
        askers |= {p.person: p.name for p in planner.pins(db) if p.person}
        near = [key for key in askers if wanted in key]
        person = wanted if wanted in askers else near[0] if len(near) == 1 else None
        try:
            room = _room(name) if wanted not in askers else None
        except CommandError:
            if person is None:
                known = ", ".join(sorted(askers.values())[:ROOMS_NAMED]) or "nobody yet"
                raise CommandError(
                    "todo.group",
                    f"No room or person fits {name!r}. People who asked: {known}.",
                    422,
                ) from None
            room = None

        def theirs(item: Task | Reminder) -> bool:
            if room is not None:
                return item.room == room
            return planner.person_key(item.asked_by or "") == person

        called = room_name(db, room) if room is not None else askers[person or ""]
        return (
            room,
            str(called),
            {t.id for t in tasks if theirs(t)},
            {r.id for r in reminders if theirs(r)},
        )

    def pin_todos(name: str, tool_call_id: str, pinned: bool = True) -> str:
        found: list[tuple[int | None, str, set[int], set[int]]] = []
        refused = _refused([lambda: found.append(_group(name))])
        if refused:
            return refused
        room, called, _, _ = found[0]

        def work() -> str:
            planner.pin(ctx, room, None if room is not None else called, pinned)
            return f"{'Pinned' if pinned else 'Unpinned'} {called} in Tasks."

        summary = f"{'Pin' if pinned else 'Unpin'} {called}"
        return guard(tool_call_id, "pin_todos", "data", summary, "", work)

    def create_tasks(tasks: list[_TaskItem], tool_call_id: str) -> str:
        refused = _refused(
            [partial(planner.due_of, t.due) for t in tasks] + [partial(_whose, t) for t in tasks]
        )
        if refused:
            return refused

        def work() -> str:
            made = []
            for t in tasks:
                task = planner.add_task(
                    ctx, t.title, t.due, t.thread_id, "agent", False, t.notes, **_whose(t)
                )
                made.append(f"{address('task', task)} {t.title}")
            return "Created tasks:\n" + "\n".join(made)

        titles = [task.title for task in tasks]
        summary = f"Add {brief(titles)}"
        return guard(tool_call_id, "create_tasks", "data", summary, _lines(titles), work)

    def update_tasks(changes: list[_TaskChange], tool_call_id: str) -> str:
        refused = _refused(
            [partial(planner.status_of, c.status) for c in changes if c.status is not None]
            + [partial(planner.due_of, c.due) for c in changes if c.due is not None]
            + [partial(_whose, c) for c in changes]
        )
        if refused:
            return refused

        def work() -> str:
            for change in changes:
                values: dict[str, Any] = _whose(change)
                if change.title is not None:
                    values["title"] = change.title
                if change.due is not None or change.clear_due:
                    values["due"] = None if change.clear_due else change.due
                if change.notes is not None:
                    values["notes"] = change.notes
                if change.status is not None:
                    values["status"] = change.status
                if change.accept:
                    values["proposed"] = 0
                planner.change_task(ctx, change.task_id, values)
            return f"Updated {len(changes)} tasks."

        summary = f"Change {sources.listed(ctx, sources.TASK, [c.task_id for c in changes])}"
        return guard(tool_call_id, "update_tasks", "data", summary, "", work)

    def remove_tasks(task_ids: list[int], tool_call_id: str) -> str:
        def work() -> str:
            planner.remove_tasks(ctx, task_ids)
            return f"Removed {len(task_ids)} tasks."

        titles = [str(r["title"]) for r in _rows("tasks", task_ids)]
        summary = f"Remove {brief(titles) or 'tasks'}"
        return guard(tool_call_id, "remove_tasks", "data", summary, _lines(titles), work)

    def _doing(row: Any) -> str:
        """How far one with steps is, and whether Posty is the one doing it."""
        steps = db.fetch_all("SELECT state FROM task_steps WHERE task = ?", (row["id"],))
        if not steps:
            return ""
        done = sum(step["state"] == "done" for step in steps)
        who = ", you're doing it" if row["done_by"] == "posty" else ""
        return f"{who}, {done} of {len(steps)} steps done"

    def list_tasks(
        tool_call_id: str, include_done: bool = False, page: int = 1, of: str | None = None
    ) -> str:
        found: list[tuple[int | None, str, set[int], set[int]]] = []
        if of and of.strip():
            refused = _refused([lambda: found.append(_group(of))])
            if refused:
                return refused

        def work() -> str:
            # What finished lately stays listed, marked done, so it isn't taken as still open.
            since = (datetime.now(UTC) - timedelta(days=RECENTLY_DONE_DAYS)).isoformat()
            where = (
                "" if include_done else "WHERE status NOT IN ('done', 'stopped') OR completed > ?"
            )
            rows = db.fetch_all(
                f"SELECT * FROM tasks {where} ORDER BY status IN ('done', 'stopped'), id DESC",  # noqa: S608
                () if include_done else (since,),
            )
            timed: list[str] = []
            if found:
                _, _, task_ids, reminder_ids = found[0]
                rows = [r for r in rows if r["id"] in task_ids]
                timed = [
                    _reminder_line(r)
                    for r in _rows("reminders", sorted(reminder_ids))
                    if include_done or not r["completed"] or r["completed"] > since
                ]
            shown, more = paging.window(rows, page)
            note = paging.page_note("list_tasks", page, len(shown), more, len(rows))
            pinned = ", ".join(p.name for p in planner.pins(db))
            if pinned and page == 1 and not found:
                note = "\n".join(filter(None, (note, f"Pinned: {pinned}")))
            return wrap_untrusted(
                paging.joined(
                    [
                        f"{address('task', r['id'])} {r['title']} ("
                        + (
                            f"done {(r['completed'] or r['updated'] or '')[:16]}"
                            if r["status"] == "done"
                            else f"{r['status']}{', suggested, not kept yet' if r['proposed'] else ''}"
                        )
                        + f", due {r['due']}, added {r['created'][:10]}{_doing(r)})"
                        f"{' from ' + citations.mark(citations.MAIL, r['thread']) if r['thread'] else ''}"
                        f"{planner.asked_text(db, r)}"
                        for r in shown
                    ]
                    + (timed if page == 1 else []),
                    note,
                )
                or (f"Nothing from {found[0][1]}." if found else "No tasks.")
            )

        return guard(tool_call_id, "list_tasks", "read", "Read your tasks", "", work, documents)

    def _rows(table: str, ids: list[int]) -> list[Any]:
        if not ids:
            return []
        marks = ",".join("?" * len(ids))
        return db.fetch_all(f"SELECT * FROM {table} WHERE id IN ({marks})", ids)  # noqa: S608

    # Reminders

    def _window(between: str | None) -> tuple[str | None, str | None]:
        if not between:
            return None, None
        parts = re.split(r"\s*(?:-|–|to)\s*", between.strip())
        if len(parts) != 2:
            raise CommandError(
                "reminder.window",
                f"{between!r} isn't a span of hours. Use HH:MM-HH:MM, like 10:00-20:00.",
                422,
            )
        return parts[0], parts[1]

    def _rule_for(
        repeat: str | None,
        every_minutes: int | None,
        days: list[str] | None,
        between: str | None,
        until: str | None,
    ) -> tuple[str, planner.Rule]:
        start, end = _window(between)
        return planner.rule_of(
            repeat, every_minutes, list(days) if days else None, start, end, until
        )

    def create_reminders(reminders: list[_ReminderItem], tool_call_id: str) -> str:
        def rule(item: _ReminderItem) -> tuple[str, planner.Rule]:
            return _rule_for(item.repeat, item.every_minutes, item.days, item.between, item.until)

        refused = _refused(
            [partial(rule, item) for item in reminders]
            + [partial(planner.when_of, item.when) for item in reminders]
            + [partial(_whose, item) for item in reminders]
        )
        if refused:
            return refused

        def work() -> str:
            lines = []
            for item in reminders:
                repeat, found = rule(item)
                made = planner.add_reminder(
                    ctx,
                    item.title,
                    planner.when_of(item.when),
                    repeat,
                    item.thread_id,
                    None,
                    "agent",
                    False,
                    rule=found,
                    notes=item.notes,
                    early_minutes=item.remind_before_minutes,
                    **_whose(item),
                )
                first = db.fetch_all("SELECT due_at FROM reminders WHERE id = ?", (made,))
                when = first[0]["due_at"] if first else item.when[:16]
                repeats = planner.describe_repeat(repeat, found)
                early = item.remind_before_minutes
                lines.append(
                    f"{when}: {item.title}"
                    + ("" if repeat == "none" else f", {repeats}")
                    + (f", reminds {early} minutes before" if early else "")
                )
            return "Reminders set:\n" + "\n".join(lines)

        titles = [item.title for item in reminders]
        summary = f"Remind you: {brief(titles)}"
        detail = _lines(f"{item.when[:16]}: {item.title}" for item in reminders)
        return guard(tool_call_id, "create_reminders", "data", summary, detail, work)

    def _changes_rule(change: _ReminderChange) -> bool:
        return any(
            value is not None
            for value in (
                change.repeat,
                change.every_minutes,
                change.days,
                change.between,
                change.until,
            )
        )

    def _rule_change(change: _ReminderChange) -> dict[str, Any]:
        """The new repeat and rule, with what the change leaves out kept from the reminder."""
        rows = _rows("reminders", [change.reminder_id])
        if not rows:
            raise CommandError("reminder.not_found", f"Reminder {change.reminder_id} is gone.", 404)
        now = rows[0]
        keys = now.keys()
        kept_days = now["days"].split(",") if "days" in keys and now["days"] else None
        between = change.between
        if between is None and now["window_start"] and now["window_end"]:
            between = f"{now['window_start']}-{now['window_end']}"
        repeat, rule = _rule_for(
            change.repeat if change.repeat is not None else now["repeat"],
            change.every_minutes if change.every_minutes is not None else now["every_minutes"],
            change.days if change.days is not None else kept_days,
            between,
            change.until if change.until is not None else now["until"],
        )
        every, days, start, end, until = planner.rule_columns(rule)
        return {
            "repeat": repeat, "every_minutes": every, "days": days,
            "window_start": start, "window_end": end, "until": until,
        }  # fmt: skip

    def update_reminders(changes: list[_ReminderChange], tool_call_id: str) -> str:
        refused = _refused(
            [partial(_rule_change, c) for c in changes if _changes_rule(c)]
            + [partial(planner.when_of, c.when) for c in changes if c.when is not None]
            + [partial(_whose, c) for c in changes]
        )
        if refused:
            return refused

        def work() -> str:
            for change in changes:
                values: dict[str, Any] = _whose(change)
                if change.title is not None:
                    values["title"] = change.title
                if change.when is not None:
                    values["due_at"] = change.when[:16]
                    values["fired"] = 0
                if _changes_rule(change):
                    values.update(_rule_change(change))
                if change.snooze_minutes is not None:
                    later = datetime.now(UTC).astimezone() + timedelta(
                        minutes=change.snooze_minutes
                    )
                    values["due_at"] = later.strftime("%Y-%m-%dT%H:%M")
                    values["fired"] = 0
                if change.accept:
                    values["proposed"] = 0
                if change.notes is not None:
                    values["notes"] = change.notes
                if change.remind_before_minutes is not None:
                    values["early_minutes"] = change.remind_before_minutes
                if values:
                    planner.change_reminder(ctx, change.reminder_id, values)
                if change.done is not None:
                    planner.tick_reminder(ctx, change.reminder_id, change.done)
            return f"Updated {len(changes)} reminders."

        ids = [change.reminder_id for change in changes]
        summary = f"Change {sources.listed(ctx, sources.REMINDER, ids)}"
        return guard(tool_call_id, "update_reminders", "data", summary, "", work)

    def remove_reminders(reminder_ids: list[int], tool_call_id: str) -> str:
        def work() -> str:
            planner.remove_reminders(ctx, reminder_ids)
            return f"Removed {len(reminder_ids)} reminders."

        titles = [str(r["title"]) for r in _rows("reminders", reminder_ids)]
        summary = f"Remove {brief(titles) or 'reminders'}"
        return guard(tool_call_id, "remove_reminders", "data", summary, _lines(titles), work)

    def _reminder_line(r: Any) -> str:
        return (
            f"{address('reminder', r['id'])} {r['title']} {planner.reminder_state(r)}"
            f"{', suggested, not kept yet' if r['proposed'] else ''}"
            f"{' from ' + citations.mark(citations.MAIL, r['thread']) if r['thread'] else ''}"
            f"{planner.asked_text(db, r)}"
        )

    def list_reminders(tool_call_id: str, page: int = 1) -> str:
        def work() -> str:
            since = (datetime.now(UTC) - timedelta(days=RECENTLY_DONE_DAYS)).isoformat()
            rows = db.fetch_all(
                "SELECT * FROM reminders WHERE completed IS NULL OR completed > ?"
                " ORDER BY completed IS NOT NULL, due_at",
                (since,),
            )
            shown, more = paging.window(rows, page)
            note = paging.page_note("list_reminders", page, len(shown), more, len(rows))
            return wrap_untrusted(
                paging.joined(
                    [_reminder_line(r) for r in shown],
                    note,
                )
                or "No reminders."
            )

        return guard(
            tool_call_id, "list_reminders", "read", "Read your reminders", "", work, documents
        )

    # Mail

    def list_mail(
        tool_call_id: str, folder: str = "priority", category: str | None = None, page: int = 1
    ) -> str:
        def work() -> str:
            query = ListThreads.model_validate(
                {
                    "folder": folder,
                    "category": category,
                    "offset": (max(page, 1) - 1) * paging.LIST_SIZE,
                    "limit": paging.LIST_SIZE,
                }
            )
            listed = cast(ThreadList, mail.list_threads(query, ctx))
            found = listed.threads
            more = max(page, 1) * paging.LIST_SIZE < listed.total
            note = paging.page_note("list_mail", page, len(found), more, listed.total)
            # Kept from the AI by its folder: only when the person asks, and said so.
            hidden = signals.hidden_threads(ctx, [t.id for t in found])
            if not signals.asked_by_person(ctx, session):
                found = [t for t in found if t.id not in hidden]
            return wrap_untrusted(
                "\n".join(
                    f"{citations.mark(citations.MAIL, t.id)} {t.subject} | {t.category or 'no category'}"
                    f"{' | ' + signals.HIDDEN_NOTE if t.id in hidden else ''} | {t.last_date}"
                    for t in found
                )
                + (f"\n{note}" if note and found else note)
                or "Nothing here."
            )

        return guard(
            tool_call_id,
            "list_mail",
            "read",
            f"Read the {folder} folder",
            "",
            work,
            documents,
            marks_untrusted=True,
        )

    def update_mail(
        thread_ids: list[int],
        tool_call_id: str,
        category: str | None = None,
        clear_category: bool = False,
        status: str | None = None,
        flagged: bool | None = None,
        read: bool | None = None,
        move_to: str | None = None,
    ) -> str:
        if move_to is not None and move_to not in MOVABLE:
            return results.not_done(
                "move_to can be archive or inbox",
                "bad_input",
                next_move="Use move_to=archive or move_to=inbox; to delete, use trash_mail.",
            )
        # Checked once up front, so a bad status can't stop a change halfway through the list.
        statuses = get_args(SetThreadStatus.model_fields["status"].annotation)
        if status is not None and status not in statuses:
            return results.not_done(
                f"a conversation's status can be one of: {', '.join(statuses)}", "bad_input"
            )

        def work() -> str:
            for thread in thread_ids:
                if category is not None or clear_category:
                    command = SetThreadCategory(
                        id=thread, category=None if clear_category else category
                    )
                    mail.set_category(command, ctx)
                if status is not None:
                    mail.set_status(
                        SetThreadStatus.model_validate({"id": thread, "status": status}), ctx
                    )
                if flagged is not None:
                    mail.set_flag(SetThreadFlag(id=thread, flagged=flagged), ctx)
                if read is not None:
                    mail.set_read(SetThreadRead(id=thread, read=read), ctx)
                if move_to is not None:
                    mail.move_thread(MoveThread.model_validate({"id": thread, "to": move_to}), ctx)
            return f"Updated {len(thread_ids)} conversations."

        doing = [
            f"file under {category}" if category else "",
            "take out of their category" if clear_category else "",
            f"mark {status.replace('_', ' ')}" if status else "",
            ("flag" if flagged else "unflag") if flagged is not None else "",
            ("mark read" if read else "mark unread") if read is not None else "",
            f"move to {move_to}" if move_to else "",
        ]
        action = ", ".join(item for item in doing if item) or "change"
        names = sources.titles(ctx, sources.MAIL, thread_ids)
        summary = f"{action.capitalize()}: {sources.listed(ctx, sources.MAIL, thread_ids)}"
        return guard(tool_call_id, "update_mail", "data", summary, _lines(names), work)

    def trash_mail(thread_ids: list[int], tool_call_id: str) -> str:
        def work() -> str:
            for thread in thread_ids:
                mail.move_thread(MoveThread.model_validate({"id": thread, "to": "trash"}), ctx)
            return f"Moved {len(thread_ids)} conversations to Trash."

        names = sources.titles(ctx, sources.MAIL, thread_ids)
        summary = f"Move to Trash: {sources.listed(ctx, sources.MAIL, thread_ids)}"
        return guard(tool_call_id, "trash_mail", "data", summary, _lines(names), work)

    # Categories

    def list_mail_folders(tool_call_id: str) -> str:
        def work() -> str:
            found = mail.category_rows(ctx)
            described = []
            for c in found:
                notes = [
                    f"{c.count} conversations",
                    f"made by {c.source}",
                    f"mode: {c.mode}",
                    f"description: {c.description}",
                ]
                if c.in_priority:
                    notes.append("in Priority inbox")
                if c.sender or c.subject:
                    notes.append(
                        f"exact sender: {c.sender or 'any'}; literal subject prefix: {c.subject or 'any'}"
                    )
                if c.proposed:
                    notes.append("only suggested so far")
                described.append(f"{c.name}: {', '.join(notes)}")
            return "\n".join(described) or "No categories yet."

        return guard(
            tool_call_id, "list_mail_folders", "read", "Read your categories", "", work, documents
        )

    def create_mail_folders(categories: list[_CategoryItem], tool_call_id: str) -> str:
        def work() -> str:
            filed = 0
            for item in categories:
                command = SaveCategory(
                    name=item.name,
                    in_priority=item.in_priority,
                    sender=item.sender,
                    subject=item.subject,
                    source="agent",
                    mode=item.mode,
                    description=item.description,
                )
                filed += cast(CategorySaved, mail.save_category(command, ctx)).filed
            return f"Created {len(categories)} categories. Filed {filed} existing conversations."

        names = [item.name for item in categories]
        detail = _lines(
            f"{item.name}, files mail matching “{item.sender or item.subject}”"
            if item.sender or item.subject
            else item.name
            for item in categories
        )
        summary = f"Create {brief(names)}"
        return guard(tool_call_id, "create_mail_folders", "data", summary, detail, work)

    def update_category(
        name: str,
        tool_call_id: str,
        new_name: str | None = None,
        in_priority: bool | None = None,
        sender: str | None = None,
        subject: str | None = None,
        clear_rule: bool = False,
        mode: Literal["exact", "smart"] | None = None,
        description: str | None = None,
    ) -> str:
        if not clear_rule and all(
            given is None for given in (new_name, in_priority, sender, subject, mode, description)
        ):
            return results.not_done("nothing to change was given", "bad_input")

        def work() -> str:
            command = UpdateCategory(
                name=name,
                new_name=new_name,
                in_priority=in_priority,
                **({"sender": sender} if sender is not None else {}),
                **({"subject": subject} if subject is not None else {}),
                clear_rule=clear_rule,
                mode=mode,
                description=description,
            )
            try:
                mail.update_category(command, ctx)
            except CommandError as error:
                return results.refused(
                    error, next_move="See the folders as they are with list_mail_folders."
                )
            return f"Updated {new_name or name}."

        summary = f"Rename {name} to {new_name}" if new_name else f"Change {name}"
        if in_priority is not None and not new_name:
            summary = f"{'Show' if in_priority else 'Stop showing'} {name} in the Priority inbox"
        return guard(tool_call_id, "update_mail_folders", "data", summary, "", work)

    def remove_mail_folders(names: list[str], tool_call_id: str) -> str:
        def work() -> str:
            for name in names:
                mail.remove_category(CategoryName(name=name), ctx)
            return f"Removed {len(names)} categories. Their mail stays, without the label."

        summary = f"Remove categories: {brief(names)}"
        return guard(tool_call_id, "remove_mail_folders", "data", summary, _lines(names), work)

    def merge_categories(names: list[str], into: str, tool_call_id: str) -> str:
        def work() -> str:
            mail.merge_categories(MergeCategories(names=names, into=into), ctx)
            return f"Merged into {into}."

        summary = f"Merge {brief(names)} into {into}"
        return guard(tool_call_id, "merge_mail_folders", "data", summary, "", work)

    def reorder_categories(names: list[str], tool_call_id: str) -> str:
        def work() -> str:
            mail.reorder_categories(ReorderCategories(names=names), ctx)
            return "Reordered."

        return guard(tool_call_id, "update_mail_folders", "data", "Reorder categories", "", work)

    def update_mail_folders(
        action: str,
        tool_call_id: str,
        name: str | None = None,
        new_name: str | None = None,
        in_priority: bool | None = None,
        sender: str | None = None,
        subject: str | None = None,
        clear_rule: bool = False,
        mode: Literal["exact", "smart"] | None = None,
        description: str | None = None,
        names: list[str] | None = None,
        into: str | None = None,
    ) -> str:
        """Change, merge or reorder mail folders: one tool, the action saying which, so a small
        model has one place to look (docs/TOOLS_PLAN.md §2)."""
        if action == "merge":
            if not names or not into:
                return results.not_done(
                    "merge needs names (the folders to fold in) and into", "bad_input"
                )
            return merge_categories(names, into, tool_call_id)
        if action == "reorder":
            if not names:
                return results.not_done(
                    "reorder needs names, every folder in the order to show", "bad_input"
                )
            return reorder_categories(names, tool_call_id)
        if not name:
            return results.not_done(
                "change needs name, the folder as it's called now",
                "bad_input",
                next_move="See the names with list_mail_folders.",
            )
        return update_category(
            name,
            tool_call_id,
            new_name,
            in_priority,
            sender,
            subject,
            clear_rule,
            mode,
            description,
        )

    # Rules

    def list_rules(tool_call_id: str) -> str:
        def work() -> str:
            found = mail_rules.load_rules(ctx.config.home)
            return (
                "\n".join(
                    f"{r.name} ({'on' if r.enabled else 'off'}): "
                    + " and ".join(f"{c.field} has “{c.value}”" for c in r.conditions)
                    + f" -> {r.actions.model_dump(exclude_defaults=True)}"
                    for r in found
                )
                or "No rules yet."
            )

        return guard(
            tool_call_id, "list_rules", "read", "Read your mail rules", "", work, documents
        )

    def save_rule(
        name: str,
        tool_call_id: str,
        sender: str | None = None,
        subject: str | None = None,
        body: str | None = None,
        category: str | None = None,
        mark_read: bool = False,
        skip_agent: bool = False,
        notify: bool = False,
        enabled: bool = True,
    ) -> str:
        conditions = [
            RuleCondition.model_validate({"field": field, "value": value})
            for field, value in (("sender", sender), ("subject", subject), ("body", body))
            if value
        ]
        if not conditions:
            return results.not_done("a rule needs a sender, subject or body to match", "bad_input")
        rule = MailRule(
            name=name,
            enabled=enabled,
            conditions=conditions,
            actions=RuleActions(
                category=category, mark_read=mark_read, skip_agent=skip_agent, notify=notify
            ),
        )

        def work() -> str:
            moved = mail.upsert_rule(ctx, rule)
            if not category:
                return f"Saved the rule {name}."
            return f"Saved the rule {name}. {moved} conversations already here moved to {category}."

        detail = " and ".join(f"{c.field} has “{c.value}”" for c in conditions)
        return guard(tool_call_id, "save_rule", "data", f"Save rule: {name}", detail, work)

    def set_sender_reading(
        sender: str, side: str, tool_call_id: str, folder: str | None = None
    ) -> str:
        def work() -> str:
            return mail_sorting.move_sender(ctx, sender, reads=side == "reads", folder=folder)

        where = "the AI reads it" if side == "reads" else "kept from the AI"
        detail = f"{sender}: {where}" + (f", filed in {folder}" if folder else "")
        return guard(
            tool_call_id, "set_sender_reading", "data", f"Move a sender: {sender}", detail, work
        )

    def remove_rules(names: list[str], tool_call_id: str) -> str:
        def work() -> str:
            mail.delete_rules(ctx, names)
            return f"Removed {len(names)} rules."

        summary = f"Remove rules: {brief(names)}"
        return guard(tool_call_id, "remove_rules", "data", summary, _lines(names), work)

    # Sending and drafts

    def send_mail(
        to: list[str],
        subject: str,
        body: str,
        tool_call_id: str,
        cc: list[str] | None = None,
        thread_id: int | None = None,
        draft_id: int | None = None,
    ) -> str:
        from nexusai.modules.agent import prepared

        draft = Draft(
            id=draft_id,
            to=[Recipient(name="", address=item) for item in to],
            cc=[Recipient(name="", address=item) for item in cc or []],
            subject=subject,
            body=body,
            thread_id=thread_id,
            source="agent",
        )
        if prepared.keeps(ctx, session):
            draft = prepared.in_conversation(ctx, session, draft)
        else:
            draft = mail.as_reply(ctx, draft)
        subject, thread_id = draft.subject, draft.thread_id

        def work() -> str:
            # Sent in Posty's own words, so it isn't the person changing its draft.
            drafts.remember(ctx, thread_id, body, draft_id)
            try:
                mail.send_mail(SendDraft(draft=draft), ctx)
            except CommandError as error:
                return results.refused(
                    error, next_move="Leave it as a draft and tell the person why it wasn't sent."
                )
            return "Sent."

        # The approval shows who each person is, and every link, so a recipient or link that came
        # from mail someone else wrote stands out before it's sent.
        who = signals.recipient_notes(ctx, [*to, *(cc or [])], thread_id)
        links = sorted(set(LINK.findall(body)))
        new = [note for note in who if "NEW" in note]
        detail = "\n".join(
            [
                "Recipients:",
                *(f"- {note}" for note in who),
                *(["Links in this message:", *(f"- {link}" for link in links)] if links else []),
                f"Subject: {subject}",
                "",
                body,
            ]
        )
        limit = ctx.config.team.sends_per_hour
        since = (datetime.now(UTC) - timedelta(hours=1)).isoformat()
        sent = ctx.bus.db.fetch_all(
            "SELECT COUNT(*) AS n FROM tool_calls WHERE tool = 'send_mail' AND status = 'done'"
            " AND started > ?",
            (since,),
        )[0]["n"]
        if prepared.keeps(ctx, session):
            letter = prepared.Letter(
                kind="mail",
                text=body,
                to_name=prepared.named(ctx, to),
                to=tuple(to),
                cc=tuple(cc or []),
                subject=subject,
                thread=thread_id,
                draft=draft_id,
                note=f"New to you: {', '.join(n.partition(':')[0] for n in new)}" if new else "",
            )
            # Over the limit, it waits for their Send instead.
            return prepared.write(
                ctx, session, tool_call_id, "send_mail", letter, detail, sent < limit
            )
        if sent >= limit:
            return results.not_done(
                f"agents have sent {limit} emails in the last hour, the most allowed",
                "limit",
                next_move="Save it as a draft for the person instead, and tell them.",
            )
        summary = f"Send mail to {', '.join(to)}: {subject}"
        if new:
            summary = f"Send mail to someone new ({len(new)}): {subject}"
        return guard(tool_call_id, "send_mail", "send", summary, detail, work)

    def list_drafts(tool_call_id: str) -> str:
        def work() -> str:
            rows = cast(DraftList, mail.list_drafts(ListDrafts(), ctx)).drafts
            return wrap_untrusted(
                "\n".join(
                    f"{d.id}: to {', '.join(p.address for p in d.to)} | {d.subject}" for d in rows
                )
                or "No drafts."
            )

        return guard(tool_call_id, "list_drafts", "read", "Read your drafts", "", work, documents)

    def save_draft(
        tool_call_id: str,
        draft_id: int | None = None,
        to: list[str] | None = None,
        cc: list[str] | None = None,
        subject: str = "",
        body: str = "",
        thread_id: int | None = None,
    ) -> str:
        def work() -> str:
            draft = Draft(
                id=draft_id,
                to=[Recipient(name="", address=item) for item in to or []],
                cc=[Recipient(name="", address=item) for item in cc or []],
                subject=subject,
                body=body,
                thread_id=thread_id,
                source="agent",
            )
            draft = mail.as_reply(ctx, draft)
            drafts.remember(ctx, thread_id, body, draft_id)
            mail.save_draft(draft, ctx)
            return "Saved as a draft. Nothing was sent."

        return guard(tool_call_id, "save_draft", "data", f"Save draft: {subject}", body, work)

    def remove_drafts(draft_ids: list[int], tool_call_id: str) -> str:
        def work() -> str:
            for draft in draft_ids:
                mail.remove_draft(RemoveDraftCommand(id=draft), ctx)
            return f"Removed {len(draft_ids)} drafts."

        summary = f"Remove {sources.listed(ctx, sources.DRAFT, draft_ids)}"
        return guard(tool_call_id, "remove_drafts", "data", summary, "", work)

    # PST archives

    def search_pst_files(tool_call_id: str, everywhere: bool = False) -> str:
        def work() -> str:
            found = mail.find_pst_files(ctx, everywhere, PST_SEARCH_WAIT_SECONDS)
            added = {row["path"] for row in db.fetch_all("SELECT path FROM pst_imports")}
            lines = [
                f"{item.name}, {_size(item.size)}, changed {item.modified[:10]}: {item.path}"
                + (" (already imported)" if item.path in added else "")
                for item in found.found
            ]
            if found.state == "running":
                head = (
                    f"Partly done: still looking, {len(lines)} found so far."
                    " Call search_pst_files again for the rest."
                )
            elif lines:
                head = f"Done: found {len(lines)}. Import one with import_pst and its path."
            else:
                head = "Nothing found" + (
                    " anywhere on this computer."
                    if everywhere
                    else " in the usual places. Try search_pst_files with everywhere=true."
                )
            return "\n".join([head, *lines])

        place = "the whole computer" if everywhere else "the usual places"
        return guard(
            tool_call_id, "search_pst_files", "read", f"Look for PST files in {place}", "",
            work, documents,
        )  # fmt: skip

    def import_pst(path: str, tool_call_id: str) -> str:
        def work() -> str:
            try:
                rows = cast(PstImports, mail.pst_add(AddPstImport(path=path), ctx)).imports
            except CommandError as error:
                hint = (
                    " Use search_pst_files to find it."
                    if error.code == "pst.not_found"
                    else " Use list_pst_imports to see how it's going."
                    if error.code == "pst.already_added"
                    else ""
                )
                if error.code == "pst.not_found":
                    # For the person it's a path to check; for the agent, a file to find first.
                    return results.not_done(error.message, "not_found", next_move=hint.strip())
                return results.refused(error, next_move=hint.strip() or None)
            name = rows[0].name if rows else path
            return (
                f"Done: importing {name} in the background. No AI reads it; its mail shows in"
                " Archive and search as it comes in. Use list_pst_imports to see how it's going."
            )

        name = path.replace("\\", "/").rsplit("/", 1)[-1]
        return guard(tool_call_id, "import_pst", "data", f"Import {name}", path, work)

    def list_pst_imports(tool_call_id: str) -> str:
        def work() -> str:
            rows = cast(PstImports, mail.pst_imports(GetPstImports(), ctx)).imports
            if not rows:
                return "Nothing found: no PST imports yet. Use search_pst_files to find some."
            return "\n".join(_pst_line(row) for row in rows)

        return guard(
            tool_call_id, "list_pst_imports", "read", "See your PST imports", "", work, documents
        )

    # Data

    def read_database(sql: str, tool_call_id: str) -> str:
        def work() -> str:
            return wrap_untrusted(run_read_only(ctx, sql))

        return guard(
            tool_call_id,
            "read_database",
            "read",
            "Look something up in your data",
            sql,
            work,
            documents,
            marks_untrusted=True,
        )

    def semantic_search(query: str, tool_call_id: str, scope: str = "all", page: int = 1) -> str:
        def work() -> str:
            engine = semantic.engine()
            kinds = {"mail": {"mail"}, "documents": {"document"}}.get(scope, {"mail", "document"})
            size = min(paging.wanted(page), 101)
            # It answers for search_mail or search_documents, by meaning.
            asked_as = "search_documents" if scope == "documents" else "search_mail"
            if engine is None or not engine.is_ready():
                # It wasn't offered unless it was here, so it went during this run. Words still
                # find things, and the person hears why this may miss some.
                note = (
                    "Search by meaning isn't available yet, because its model isn't on this computer."
                    " These are keyword matches, so tell the person results may be incomplete.\n"
                )
                found = cast(
                    SearchResults, mail.run_search(SearchMail(query=query, limit=size), ctx)
                ).hits
                words, more = paging.window(found, page)
                return wrap_untrusted(
                    note
                    + (
                        paging.joined(
                            [
                                f"{citations.mark(citations.MAIL, h.thread.id)} {h.thread.subject}: {h.excerpt}"
                                for h in words
                            ],
                            paging.page_note(asked_as, page, len(words), more),
                        )
                        or "Nothing found."
                    )
                )
            hits = engine.search(query, kinds, size)
            hits, more = paging.window(hits, page)
            weak = not hits and page == 1
            if weak:
                # Better to look and judge than be told there's nothing, when words may have missed it.
                hits = engine.search(query, kinds, WEAK_MATCHES_SHOWN, closest_anyway=True)
            coverage = engine.coverage(kinds)
            lines = [coverage] if coverage else []
            if weak and hits:
                lines.append(
                    "Nothing stands out as close in meaning. These are the nearest and may be"
                    " unrelated, so check them, or search by words for exact words."
                )
            seen: set[int] = set()
            for hit in hits:
                if hit.kind == "mail":
                    rows = db.fetch_all(
                        "SELECT thread_id, subject, date, from_addr FROM messages WHERE id = ?",
                        (int(hit.ref),),
                    )
                    # One conversation once, at its closest message.
                    if rows and rows[0]["thread_id"] in seen:
                        continue
                    name = (
                        f"{citations.mark(citations.MAIL, rows[0]['thread_id'])} {rows[0]['date'][:10]}"
                        f" | {rows[0]['subject']} | from {rows[0]['from_addr']}"
                        if rows
                        else hit.ref
                    )
                    if rows:
                        seen.add(rows[0]["thread_id"])
                        citations.note(db, session, citations.MAIL, str(rows[0]["thread_id"]))
                else:
                    name = citations.mark(citations.DOCUMENT, hit.ref) + (
                        f" in {hit.place}" if hit.place else ""
                    )
                    citations.note(db, session, citations.DOCUMENT, hit.ref)
                lines.append(f"{name} ({hit.score:.2f}): {hit.excerpt}")
            if not hits:
                lines.append(
                    "Nothing stands out as close in meaning. Searching by words finds exact words."
                )
            elif note := paging.page_note(asked_as, page, len(hits), more and not weak):
                lines.append(note)
            return wrap_untrusted("\n".join(lines))

        return guard(
            tool_call_id,
            "search_documents" if scope == "documents" else "search_mail",
            "read",
            f"Search by meaning: {query}",
            "",
            work,
            documents,
            marks_untrusted=True,
        )

    # Schedules

    def _schedule_problem(error: ValidationError) -> str:
        reasons = "; ".join(str(item.get("msg", "")) for item in error.errors(include_url=False))
        return results.not_done(reasons, "bad_input")

    def _when_lines(schedule: Schedule, next_run: str | None) -> str:
        zone = schedule.timezone or scheduler.system_timezone()
        lines = [f"When: {scheduler.describe(schedule)} ({zone})"]
        lines.append(
            f"Next run: {scheduler.local_time(next_run, zone)}"
            if next_run
            else "Next run: none, it's paused or finished"
        )
        if schedule.token_limit:
            lines.append(f"Token limit per run: {schedule.token_limit:,}")
        return "\n".join(lines)

    def _schedule_from(row: Any, **changes: Any) -> Schedule:
        values = {
            "id": row["id"],
            "title": row["title"],
            "prompt": row["prompt"],
            "kind": row["kind"],
            "every": row["every"],
            "time": row["time"],
            "weekday": row["weekday"],
            "month_day": row["month_day"],
            "month": row["month"],
            "date": row["date"],
            "until": row["until"],
            "enabled": bool(row["enabled"]),
            "token_limit": row["token_limit"],
            "timezone": row["timezone"] or None,
            "context_mode": row["context_mode"],
            "keep_messages": row["keep_messages"],
        }
        return Schedule.model_validate(
            {**values, **{k: v for k, v in changes.items() if v is not None}}
        )

    def _built_in(row: Any) -> str | None:
        if row["kind"] in scheduler.BUILT_IN_KINDS:
            owner = cards.name(db, "mail")
            return results.not_done(
                f"{row['title']} comes with the app",
                "not_allowed",
                next_move=f"Tell the person they turn it on, off or change its time in Settings, {owner}.",
            )
        return None

    def _same_name(name: str, other_than: int | None = None) -> Any:
        rows = db.fetch_all(
            "SELECT * FROM schedules WHERE lower(title)=lower(?) AND kind NOT IN ('mail-hourly', 'wakeup') AND id IS NOT ?",
            (name.strip(), other_than),
        )
        return rows[0] if rows else None

    def _parts(given: dict[str, Any]) -> str | None:
        """Why the skills named can't be used, if they can't."""
        names = [str(name).strip() for name in given.get("skills") or [] if str(name).strip()]
        have = {skill.name for skill in skills_module.available(ctx, "session")}
        unknown = [name for name in names if name not in have]
        if unknown:
            return results.not_done(
                f"there's no skill {', '.join(unknown)}",
                "not_found",
                next_move="See them with list_skills. Without one, ask for a skill to be made.",
            )
        return None

    def _propose(kind: str, ref: str | int, title: str, outcome: str, parts: dict[str, Any]) -> str:
        """A new routine waits for the person: it's tried once, changing nothing, and shown as a
        card in their chat with Keep it, Change and No thanks (plan §4.3, decided 2026-12-02)."""
        with ctx.bus.unit_of_work() as work:
            identifier = routines.register(
                work.tx,
                kind,
                ref,
                {**parts, "outcome": outcome},
                "proposed",
                routines.proposal_session(db, session),
            )
            routines.save_version(work.tx, db, identifier, "Proposed")
            work.emit("routines.changed", {"id": identifier}, source="agent", trace_id=ctx.trace_id)
        tried = _try(identifier)
        return (
            f"Proposed routine {identifier}: {title}. {tried} The person sees it as a card in their"
            " chat, with Keep it, Change and No thanks; nothing runs until they keep it. On a task,"
            " report this with team_close; asked directly, say it in a sentence."
        )

    def _try(identifier: int) -> str:
        from nexusai.modules.agent import checks
        from nexusai.modules.agent.module import wake_triggers

        routine = routines.get(db, identifier)
        assert routine is not None
        event = f"try-{uuid.uuid4().hex}"
        if routine.kind == "check":
            found = checks.run(ctx, int(routine.ref))
            result = "failed" if found.state == "failing" else "done"
            with ctx.bus.unit_of_work() as work:
                work.tx.execute(
                    "INSERT INTO trigger_runs (trigger, event, time, status, routine, trial, result,"
                    " summary, started) VALUES ('check', ?, ?, 'done', ?, 1, ?, ?, ?)",
                    (event, _now_iso(), identifier, result, found.last_result, _now_iso()),
                )
                work.emit(
                    "routines.changed", {"id": identifier}, source="agent", trace_id=ctx.trace_id
                )
            return f"Tried it: {found.last_result}."
        if routine.kind == "mail":
            trigger = routines.underlying(db, routine)
            from nexusai.modules.agent.waits import mail_matches
            from nexusai.modules.mail import mentions

            me = mentions.load(ctx.config.home)
            thread = next(
                (
                    row["id"]
                    for row in db.fetch_all(
                        "SELECT id FROM threads WHERE in_trash = 0 ORDER BY last_date DESC LIMIT 200"
                    )
                    if mail_matches(db, trigger, {"thread_id": row["id"]}, me)
                ),
                None,
            )
            if thread is None:
                with ctx.bus.unit_of_work() as work:
                    work.tx.execute(
                        "INSERT INTO trigger_runs (trigger, event, time, status, routine, trial,"
                        " result, summary, started) VALUES (?, ?, ?, 'done', ?, 1, 'nothing_new', ?, ?)",
                        (
                            routine.ref,
                            event,
                            _now_iso(),
                            identifier,
                            "No mail like this has come in yet, so there was nothing to try it on.",
                            _now_iso(),
                        ),
                    )
                    work.emit(
                        "routines.changed",
                        {"id": identifier},
                        source="agent",
                        trace_id=ctx.trace_id,
                    )
                return "No mail like this has come in yet, so it couldn't be tried."
            with db.transaction() as tx:
                tx.execute(
                    "INSERT INTO trigger_runs (trigger, event, time, status, thread, routine, trial)"
                    " VALUES (?, ?, ?, 'pending', ?, ?, 1)",
                    (routine.ref, event, _now_iso(), thread, identifier),
                )
            wake_triggers()
            return "It's being tried now on the latest mail like this, changing nothing."
        with db.transaction() as tx:
            tx.execute(
                "INSERT INTO trigger_runs (trigger, event, time, status, schedule, manual, routine, trial)"
                " VALUES ('schedule', ?, ?, 'pending', ?, 1, ?, 1)",
                (event, _now_iso(), int(routine.ref), identifier),
            )
        wake_triggers()
        return "It's being tried once now, changing nothing."

    def create_routine(
        name: str,
        instructions: str,
        tool_call_id: str,
        every: str = "day",
        time: str = "08:00",
        weekday: str | None = None,
        month_day: int | None = None,
        month: int | None = None,
        date: str | None = None,
        until: str | None = None,
        token_limit: int = 0,
        starts: str = "time",
        mail_from: str = "",
        mail_subject: str = "",
        mail_words: str = "",
        mentions_me: bool = False,
        urgent_only: bool = False,
        check_url: str | None = None,
        check_every_minutes: int = 60,
        skills: list[str] | None = None,
        arguments: dict[str, str] | None = None,
        deliver_to: str | None = None,
        success_check: str | None = None,
        avoid: str | None = None,
        context: str | None = None,
    ) -> str:
        from nexusai.modules.agent.module import save_check, save_schedule, save_trigger

        parts = {
            "skills": skills or [],
            "arguments": arguments or {},
            "deliver_to": deliver_to or "chat",
            "success_check": success_check or "",
            "avoid": avoid or "",
            "context": context or "since the last run",
        }
        if (refused := _parts(parts)) is not None:
            return refused
        title = name.strip()
        if (clash := _routine_named(title)) is not None:
            return results.not_done(
                f"routine {clash.id} is already called {clash.name}",
                "conflict",
                next_move="Change it with update_routine, or pick another name.",
            )
        # One tool for every kind of routine (docs/TOOLS_PLAN.md §2): on new mail, or a check.
        if starts == "mail":
            trigger = SaveTrigger(
                title=title,
                event="mail.urgent" if urgent_only else "mail.received",
                prompt=instructions,
                token_limit=token_limit,
                match_from=mail_from,
                match_subject=mail_subject,
                match_words=mail_words,
                match_me=mentions_me,
                enabled=False,
            )

            def on_mail() -> str:
                save_trigger(trigger, ctx)
                made = db.fetch_all(
                    "SELECT id FROM agent_triggers WHERE title = ? AND kind = 'custom'"
                    " ORDER BY created DESC, rowid DESC LIMIT 1",
                    (title,),
                )
                return _propose("mail", made[0]["id"], title, instructions, parts)

            return guard(
                tool_call_id, "create_routine", "data", f"Propose routine: {title}", "", on_mail
            )
        if starts == "check":
            check = SaveCheck(
                title=title, url=check_url or "", every_minutes=check_every_minutes, enabled=False
            )

            def on_check() -> str:
                save_check(check, ctx)
                made = db.fetch_all(
                    "SELECT id FROM routine_checks WHERE title = ? ORDER BY id DESC LIMIT 1",
                    (title,),
                )
                return _propose("check", made[0]["id"], title, instructions, parts)

            return guard(
                tool_call_id, "create_routine", "data", f"Propose check: {title}", "", on_check
            )

        if _only_a_reminder(instructions):
            return results.not_done(
                "this only reminds the person, which needs no agent run",
                "bad_input",
                next_move=(
                    "Use create_reminders instead. For more than once a day give repeat interval"
                    " with every_minutes, and days, between and until if asked, such as every 60"
                    " minutes, between 10:00-20:00, days weekdays."
                ),
            )
        try:
            command = Schedule.model_validate(
                {
                    "title": title,
                    "prompt": instructions,
                    "every": every,
                    "time": time,
                    "weekday": WEEKDAYS.index(cast("Weekday", weekday)) if weekday else 0,
                    "month_day": month_day or 1,
                    "month": month or 1,
                    "date": date,
                    "until": until,
                    "token_limit": token_limit,
                    "timezone": scheduler.system_timezone(),
                    "enabled": False,
                }
            )
        except ValidationError as error:
            return _schedule_problem(error)
        if scheduler.next_scheduled_run(command, datetime.now(UTC)) is None:
            return results.not_done(
                "with that end date it would never run",
                "bad_input",
                next_move="Pick a later until, or leave it out.",
            )

        def work() -> str:
            save_schedule(command, ctx)
            row = _same_name(command.title)
            assert row is not None
            return _propose("time", row["id"], title, instructions, parts)

        return guard(tool_call_id, "create_routine", "data", f"Propose routine: {title}", "", work)

    # Wake-ups

    def wake_me(
        purpose: str,
        tool_call_id: str,
        when: str | None = None,
        minutes: int | None = None,
        person_asked: bool = False,
        title: str = "",
        **waiting: Any,
    ) -> str:
        from nexusai.modules.agent import waits, wakeups

        purpose = " ".join(purpose.split())
        if not purpose:
            return results.not_done("purpose is empty", "bad_input")
        try:
            wait = _wait_from(db, waiting)
            # A reminder can't hear something come, so one that waits for that is a wake-up.
            if wait is None and _only_a_reminder(purpose):
                return results.not_done(
                    "this only reminds the person, which needs no wake-up",
                    "bad_input",
                    next_move="Use create_reminders instead.",
                )
            timed = wait is None or when is not None or minutes is not None
            due = wakeups.due_at(when, minutes) if timed else None
            wakeups.check_limits(ctx, session)
        except CommandError as error:
            return results.refused(error)
        what = waits.describe(db, wait) if wait is not None else ""

        def work() -> str:
            try:
                # Again: the person may have taken a while to say yes.
                found = wakeups.add(
                    ctx,
                    session,
                    purpose,
                    wakeups.due_at(when, minutes) if timed else None,
                    person_asked,
                    waits.check(db, wait) if wait is not None else None,
                    title,
                )
            except CommandError as error:
                return results.refused(error)
            if wait is not None and timed:
                return (
                    f"Wake-up {found.id} set: you carry on in this chat once, on"
                    f" {clock.local(found.due)} or when this comes, whichever is first: {what}."
                    " Only what comes from now on counts, so look first if it may be here already."
                    " Say both in your reply."
                )
            if wait is not None:
                return (
                    f"Wake-up {found.id} set: you carry on in this chat once this comes: {what}."
                    " Only what comes from now on counts, so look first if it may be here already."
                    " It waits until then or until it's cancelled. Say so in your reply."
                )
            return (
                f"Wake-up {found.id} set: you carry on in this chat on {clock.local(found.due)}."
                " Say when in your reply; they can ask you to cancel it."
            )

        at = _at_words(due, what)
        return guard(
            tool_call_id,
            "wake_me",
            "data",
            f"Wake up here {at}: {wakeups.short(title or purpose)}",
            purpose,
            work,
        )

    def _reachable_wakeup(identifier: int) -> tuple[Any, str | None]:
        """One of this chat's, or, in the person's own chat, any chat's. A room's chat holds other
        people's words, so it never reaches past itself."""
        from nexusai.modules.agent import delete_chat, wakeups

        found = {w.id: w for w in wakeups.listing(db, session).wakeups}
        own = delete_chat.is_own(db, session)
        if own:
            found |= {w.id: w for w in wakeups.everywhere(db).wakeups}
        if identifier in found:
            return found[identifier], None
        return None, results.not_done(
            f"there's no wake-up {identifier} here",
            "not_found",
            next_move=f"See them with list_wakeups{', all_chats true' if own else ''}.",
        )

    def list_wakeups(tool_call_id: str, all_chats: bool = False) -> str:
        from nexusai.modules.agent import delete_chat, wakeups

        if all_chats and not delete_chat.is_own(db, session):
            return results.not_done("only this chat's wake-ups can be seen here", "not_allowed")
        found = (
            wakeups.everywhere(db).wakeups
            if all_chats
            else [
                w
                for w in wakeups.listing(db, session).wakeups
                if w.status not in {"done", "cancelled"}
            ]
        )
        if not found:
            where = "no chat has" if all_chats else "this chat has no"
            return f"Nothing is waiting: {where} wake-ups to come."
        lines = "\n".join(
            f"- {w.id}: {wakeups.starts(w)}, {w.status}, set by"
            f" {'the person' if w.set_by == 'person' else 'you'}"
            + (f', in the chat "{w.chat}"' if all_chats else "")
            + f": {w.purpose}"
            for w in found
        )
        # Another chat may have read mail before it wrote its purpose.
        return wrap_untrusted(lines) if all_chats else lines

    def change_wakeup(
        wakeup_id: int,
        tool_call_id: str,
        when: str | None = None,
        minutes: int | None = None,
        run_now: bool = False,
        purpose: str | None = None,
        title: str | None = None,
        **waiting: Any,
    ) -> str:
        from nexusai.modules.agent import waits, wakeups

        found, refused = _reachable_wakeup(wakeup_id)
        if refused is not None:
            return refused
        timed = when is not None or minutes is not None
        try:
            wait = _wait_from(db, waiting)
            due = wakeups.due_at(when, minutes) if timed else None
        except CommandError as error:
            return results.refused(error)
        if run_now and (timed or wait is not None):
            return results.not_done(
                "give a new time or something to wait for, or run_now, not both", "bad_input"
            )
        if not (run_now or timed or wait is not None or purpose or title):
            return results.not_done("nothing to change was given", "bad_input")

        # One with both keeps the one that isn't given anew.
        both = found.due is not None and found.waits_for is not None
        kept_wait = found.waits_for if both and timed and wait is None else None
        kept_due = None
        if both and wait is not None and not timed:
            kept_due = datetime.fromisoformat(found.due)
            kept_due = kept_due if kept_due > datetime.now(UTC) else None

        def work() -> str:
            try:
                if purpose or title or not run_now:
                    # The time again: the person may have taken a while to say yes.
                    changed = wakeups.change(
                        ctx,
                        wakeup_id,
                        purpose,
                        wakeups.due_at(when, minutes) if timed else kept_due,
                        waits.check(db, wait) if wait is not None else kept_wait,
                        title,
                    )
                if run_now:
                    wakeups.run_now(ctx, wakeup_id)
                    return f"It runs as soon as its chat is free: {purpose or found.purpose}"
            except CommandError as error:
                return results.refused(error)
            return f"Wake-up {wakeup_id} is now: {wakeups.starts(changed)}. For: {changed.purpose}"

        moved = due is not None or wait is not None
        new_wait = wait or kept_wait
        to = (
            "now"
            if run_now
            else _at_words(due or kept_due, waits.describe(db, new_wait) if new_wait else "")
            if moved
            else "as set"
        )
        said = f"Wake up {to}: {brief([title or purpose or found.title])}"
        return guard(tool_call_id, "change_wakeup", "data", said, "", work)

    def cancel_wakeup(wakeup_id: int, tool_call_id: str) -> str:
        from nexusai.modules.agent import wakeups

        found, refused = _reachable_wakeup(wakeup_id)
        if refused is not None:
            return refused

        def work() -> str:
            try:
                wakeups.cancel(ctx, wakeup_id)
            except CommandError as error:
                return results.refused(error)
            return f"Cancelled: {found.purpose}"

        said = f"Cancel a wake-up: {brief([found.title])}"
        return guard(tool_call_id, "cancel_wakeup", "data", said, "", work)

    def _routine_named(name: str, other_than: int | None = None) -> Any:
        for routine in routines.listing(ctx).routines + [
            r for r in _proposed() if r.id != other_than
        ]:
            if routine.name.casefold() == name.casefold() and routine.id != other_than:
                return routine
        return None

    def _proposed() -> list[Any]:
        rows = db.fetch_all("SELECT * FROM routines WHERE status = 'proposed' AND use = 'routine'")
        found = [routines.row_of(db, routines._routine(row)) for row in rows]
        return [row for row in found if row is not None]

    def _routine_or_refusal(identifier: int) -> tuple[Any, str | None]:
        routine = routines.get(db, identifier)
        if routine is None or routines.underlying(db, routine) is None:
            return None, results.not_done(
                f"there's no routine {identifier}",
                "not_found",
                next_move="See them with list_routines.",
            )
        return routine, None

    def update_routine(
        routine_id: int,
        tool_call_id: str,
        name: str | None = None,
        instructions: str | None = None,
        every: str | None = None,
        time: str | None = None,
        weekday: str | None = None,
        month_day: int | None = None,
        month: int | None = None,
        date: str | None = None,
        until: str | None = None,
        enabled: bool | None = None,
        token_limit: int | None = None,
        mail_from: str | None = None,
        mail_subject: str | None = None,
        mail_words: str | None = None,
        mentions_me: bool | None = None,
        urgent_only: bool | None = None,
        check_url: str | None = None,
        check_every_minutes: int | None = None,
        skills: list[str] | None = None,
        arguments: dict[str, str] | None = None,
        deliver_to: str | None = None,
        success_check: str | None = None,
        avoid: str | None = None,
        context: str | None = None,
        skip_next: bool | None = None,
    ) -> str:
        from nexusai.modules.agent.module import (
            save_check,
            save_schedule,
            save_trigger,
            set_routine_enabled,
            skip_routine,
        )

        routine, refused = _routine_or_refusal(routine_id)
        if refused is not None:
            return refused
        row = routines.underlying(db, routine)
        if skip_next is not None:

            def skip() -> str:
                try:
                    skip_routine(SkipRoutine(id=routine_id, skip=skip_next), ctx)
                except CommandError as error:
                    return results.refused(error)
                found = routines.row_of(db, routines.get(db, routine_id))  # type: ignore[arg-type]
                following = clock.local(found.next_run) if found else ""
                return f"{'Skipped one' if skip_next else 'No longer skipped'}. Next: {following}."

            said = f"{'Skip the next' if skip_next else 'Keep the next'} run: {row['title']}"
            return guard(tool_call_id, "update_routine", "data", said, "", skip)
        if name is not None and (clash := _routine_named(name, routine_id)) is not None:
            return results.not_done(
                f"routine {clash.id} is already called {clash.name}",
                "conflict",
                next_move="Pick another name, or change that one instead.",
            )
        parts = {
            "skills": skills,
            "arguments": arguments,
            "deliver_to": deliver_to,
            "success_check": success_check,
            "avoid": avoid,
            "context": context,
        }
        if (refused := _parts(parts)) is not None:
            return refused
        changes: list[str] = []
        apply: Callable[[], None]
        if routine.kind == "time":
            try:
                before = routines.schedule_from(row)
                command = routines.schedule_from(row).model_copy(
                    update={
                        k: v
                        for k, v in {
                            "title": name.strip() if name else None,
                            "prompt": instructions,
                            "every": every,
                            "time": time,
                            "weekday": WEEKDAYS.index(cast("Weekday", weekday))
                            if weekday
                            else None,
                            "month_day": month_day,
                            "month": month,
                            "date": date,
                            "until": until,
                            "enabled": enabled,
                            "token_limit": token_limit,
                        }.items()
                        if v is not None
                    }
                )
                command = Schedule.model_validate(command.model_dump())
            except ValidationError as error:
                return _schedule_problem(error)
            if command.every == "once" and not command.date:
                return results.not_done(
                    "every='once' needs date, such as date='2026-12-01'", "bad_input"
                )
            following = (
                scheduler.next_scheduled_run(command, datetime.now(UTC))
                if command.enabled
                else None
            )
            if command.enabled and following is None:
                return results.not_done(
                    "with that end date it would never run again",
                    "bad_input",
                    next_move="Pick a later until, or pause it with enabled=false.",
                )
            if command.title != before.title:
                changes.append(f"Name: {before.title} → {command.title}")
            if scheduler.describe(command) != scheduler.describe(before):
                changes.append(
                    f"When: {scheduler.describe(before)} → {scheduler.describe(command)}"
                )
            if command.enabled != before.enabled:
                changes.append("Paused" if not command.enabled else "Resumed")
            if command.token_limit != before.token_limit:
                changes.append(f"Token limit: {before.token_limit:,} → {command.token_limit:,}")

            def apply() -> None:
                save_schedule(command, ctx)

        elif routine.kind == "mail":
            given = {
                "title": name.strip() if name else None,
                "match_from": mail_from,
                "match_subject": mail_subject,
                "match_words": mail_words,
                "match_me": None if mentions_me is None else int(mentions_me),
                "event": None
                if urgent_only is None
                else "mail.urgent"
                if urgent_only
                else "mail.received",
                "enabled": enabled,
                "token_limit": token_limit,
            }
            for key, value in given.items():
                if value is not None and value != row[key]:
                    changes.append(f"{key.replace('_', ' ').capitalize()}: {row[key]} → {value}")
            trigger = SaveTrigger(
                id=row["id"],
                title=given["title"] or row["title"],
                event=given["event"] or row["event"],
                prompt=instructions or row["prompt"],
                enabled=bool(row["enabled"]) if enabled is None else enabled,
                token_limit=row["token_limit"] if token_limit is None else token_limit,
                match_from=row["match_from"] if mail_from is None else mail_from,
                match_subject=row["match_subject"] if mail_subject is None else mail_subject,
                match_words=row["match_words"] if mail_words is None else mail_words,
                match_me=bool(row["match_me"]) if mentions_me is None else mentions_me,
                context_mode=row["context_mode"],
                keep_messages=row["keep_messages"],
            )

            def apply() -> None:
                save_trigger(trigger, ctx)

        else:
            check = SaveCheck(
                id=row["id"],
                title=name.strip() if name else row["title"],
                url=check_url or row["url"],
                every_minutes=check_every_minutes or row["every_minutes"],
                expect_status=row["expect_status"],
                enabled=bool(row["enabled"]) if enabled is None else enabled,
            )
            if check.title != row["title"]:
                changes.append(f"Name: {row['title']} → {check.title}")
            if check.url != row["url"] or check.every_minutes != row["every_minutes"]:
                changes.append(f"Checks {check.url} every {check.every_minutes} minutes")
            if check.enabled != bool(row["enabled"]):
                changes.append("Paused" if not check.enabled else "Resumed")

            def apply() -> None:
                save_check(check, ctx)

        if instructions is not None and instructions != routine.outcome:
            changes.append(f"Outcome:\n{instructions}")
        for key, part in parts.items():
            if (
                part is not None
                and part != getattr(routine, key)
                and not (key == "skills" and list(part) == list(routine.skills))
            ):
                changes.append(f"{key.replace('_', ' ').capitalize()}: {part}")
        if not changes:
            return f"Nothing to change in routine {routine_id}."

        def work() -> str:
            try:
                apply()
            except CommandError as error:
                return results.refused(error)
            if enabled is False:
                # As the person's own Pause does: what's running stops too.
                set_routine_enabled(SetRoutineEnabled(id=routine_id, enabled=False), ctx)
            routines.set_fields(
                ctx,
                routine_id,
                "; ".join(line.splitlines()[0] for line in changes),
                outcome=instructions,
                **{k: v for k, v in parts.items() if v is not None},
            )
            found = routines.row_of(db, routines.get(db, routine_id))  # type: ignore[arg-type]
            state = (
                f"next run {clock.local(found.next_run)}"
                if found and found.next_run
                else "paused"
                if found and not found.enabled
                else "runs on its trigger"
            )
            return f"Updated routine {routine_id}: {found.name if found else ''}, {state}."

        return guard(
            tool_call_id,
            "update_routine",
            "data",
            f"Change routine: {row['title']}",
            "\n".join(changes),
            work,
        )

    def run_routine(routine_id: int, tool_call_id: str) -> str:
        from nexusai.modules.agent import checks
        from nexusai.modules.agent.module import run_schedule_now

        routine, refused = _routine_or_refusal(routine_id)
        if refused is not None:
            return refused
        title = routines.title_of(db, routine)
        if routine.kind == "mail":
            return results.not_done(
                f"{title} runs when mail like it arrives",
                "not_allowed",
                next_move="Say so; it can't be run without an email.",
            )

        def work() -> str:
            if routine.kind == "check":
                found = checks.run(ctx, int(routine.ref))
                return f"Checked {title} now: {found.last_result}."
            try:
                run_schedule_now(RunSchedule(id=int(routine.ref)), ctx)
            except CommandError as error:
                return results.refused(error)
            return f"Started {title} now, in a chat of its own. Its result shows on its page; its next regular run doesn't change."

        return guard(tool_call_id, "run_routine", "data", f"Run now: {title}", "", work)

    def _one_routine(identifier: int) -> str:
        routine, refused = _routine_or_refusal(identifier)
        if refused is not None:
            return refused
        found = routines.detail(ctx, routine.id)
        row = found.routine
        state = (
            f"next {clock.local(row.next_run)}" + (", one skipped" if row.skipped else "")
            if row.next_run
            else "on"
            if row.enabled
            else "paused"
        )
        lines = [f"{row.id}: {row.name} ({row.kind}) — {row.trigger} — {state}"]
        lines += [f"Does: {row.outcome}"] if row.outcome else []
        lines += [f"Skills: {', '.join(row.skills)}, with {row.arguments}"] if row.skills else []
        lines += [f"Result goes to: {row.deliver_to}"]
        lines += [f"Done when: {row.success_check}"] if row.success_check else []
        lines += [f"Avoid: {row.avoid}"] if row.avoid else []
        lines.append("Recent runs, newest first:" if found.runs else "It hasn't run yet.")
        lines += [
            f"- {clock.local(run.time)}: {(run.result or run.status).replace('_', ' ')}."
            f" {run.summary or ''}".rstrip()
            for run in found.runs[:5]
        ]
        return wrap_untrusted("\n".join(lines))

    def list_routines(tool_call_id: str, routine_id: int | None = None) -> str:
        def work() -> str:
            if routine_id is not None:
                return _one_routine(routine_id)
            lines = []
            for found in routines.listing(ctx).routines + _proposed():
                state = (
                    "proposed, waiting for the person to keep it"
                    if found.status == "proposed"
                    else f"next {clock.local(found.next_run)}"
                    if found.next_run
                    else "paused"
                    if not found.enabled
                    else "on"
                )
                uses = f" — skill {', '.join(found.skills)}" if found.skills else ""
                last = (
                    f" — last run {found.last_run.result.replace('_', ' ')}"
                    if found.last_run and found.last_run.result
                    else ""
                )
                lines.append(
                    f"{found.id}: {found.name} ({found.kind}) — {found.trigger}{uses} — {state}{last}"
                )
            for row in db.fetch_all(
                "SELECT title, kind FROM schedules WHERE kind IN ('mail-brief', 'daily-prep')"
            ):
                lines.append(f"Built in: {row['title']} — comes with the app (changed in Settings)")
            return wrap_untrusted("\n".join(lines) or "No routines yet.")

        return guard(
            tool_call_id, "list_routines", "read", "Read your routines", "", work, documents
        )

    def remove_routines(routine_ids: list[int], tool_call_id: str) -> str:
        found = []
        for identifier in routine_ids:
            routine, refused = _routine_or_refusal(identifier)
            if refused is not None:
                return refused
            found.append(routine)
        titles = [routines.title_of(db, routine) for routine in found]

        def work() -> str:
            for routine in found:
                routines.remove(ctx, routine.id)
            return f"Removed {brief(titles)}. They won't run again."

        summary = f"Remove routines: {brief(titles)}"
        return guard(tool_call_id, "remove_routines", "data", summary, _lines(titles), work)

    # Documents

    def list_documents(tool_call_id: str, query: str = "", page: int = 1) -> str:
        def work() -> str:
            found = cast(
                Any,
                documents_module.list_documents(
                    ListDocuments(query=query, limit=min(paging.wanted(page), 500)), ctx
                ),
            ).documents
            shown, more = paging.window(found, page)
            note = paging.page_note("list_documents", page, len(shown), more)
            return wrap_untrusted(
                paging.joined(
                    [f"{d.key}: {d.name} ({d.folder or 'no folder'})" for d in shown], note
                )
                or "No documents found."
            )

        return guard(
            tool_call_id,
            "list_documents",
            "read",
            "List documents",
            "",
            work,
            documents,
            marks_untrusted=True,
        )

    def update_documents(
        keys: list[str],
        tool_call_id: str,
        folder: str | None = None,
        tags: list[str] | None = None,
    ) -> str:
        def work() -> str:
            for key in keys:
                current = next(
                    (
                        row
                        for row in cast(
                            Any,
                            documents_module.list_documents(ListDocuments(limit=500), ctx),
                        ).documents
                        if row.key == key
                    ),
                    None,
                )
                command = UpdateDocument(
                    key=key,
                    folder=folder if folder is not None else (current.folder if current else None),
                    tags=tags if tags is not None else (current.tags if current else []),
                )
                documents_module.update_document(command, ctx)
            return f"Updated {len(keys)} documents."

        names = sources.titles(ctx, sources.DOCUMENT, keys)
        summary = f"File {sources.listed(ctx, sources.DOCUMENT, keys)}"
        return guard(tool_call_id, "update_documents", "data", summary, _lines(names), work)

    def remove_documents(keys: list[str], tool_call_id: str) -> str:
        def work() -> str:
            for key in keys:
                try:
                    documents_module.remove_document(RemoveDocument(key=key), ctx)
                except CommandError as error:
                    return f"Stopped at {key}: {error.message}"
            return f"Removed {len(keys)} documents."

        names = sources.titles(ctx, sources.DOCUMENT, keys)
        summary = f"Remove {sources.listed(ctx, sources.DOCUMENT, keys)}"
        return guard(tool_call_id, "remove_documents", "data", summary, _lines(names), work)

    # Panels

    def list_panels(tool_call_id: str) -> str:
        def work() -> str:
            board = cast(PanelBoard, panels.get_board(GetPanelBoard(), ctx))
            return (
                "\n".join(f"{p.id}: {p.title} ({p.source})" for p in board.panels)
                or "No panels yet."
            )

        return guard(tool_call_id, "list_panels", "read", "Read your panels", "", work, documents)

    def save_panel(
        title: str,
        tool_call_id: str,
        panel_id: str | None = None,
        source: str = "threads",
        sender: str | None = None,
        subject: str | None = None,
        category: str | None = None,
        query: str | None = None,
        unread_only: bool = False,
    ) -> str:
        def work() -> str:
            board = cast(PanelBoard, panels.get_board(GetPanelBoard(), ctx))
            identifier = panel_id or re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:64]
            panel = Panel.model_validate(
                {
                    "id": identifier or "panel",
                    "title": title,
                    "source": source,
                    "filters": PanelFilters(
                        sender=sender,
                        subject=subject,
                        category=category,
                        query=query,
                        unread_only=unread_only,
                    ),
                }
            )
            others = [item for item in board.panels if item.id != panel.id]
            panels.save_board(PanelBoard(panels=[*others, panel]), ctx)
            return f"Saved the panel {title}."

        return guard(tool_call_id, "save_panel", "data", f"Save panel: {title}", "", work)

    def remove_panels(panel_ids: list[str], tool_call_id: str) -> str:
        def work() -> str:
            board = cast(PanelBoard, panels.get_board(GetPanelBoard(), ctx))
            kept = [item for item in board.panels if item.id not in panel_ids]
            panels.save_board(PanelBoard(panels=kept), ctx)
            return f"Removed {len(board.panels) - len(kept)} panels."

        summary = f"Remove {sources.listed(ctx, sources.PANEL, panel_ids)}"
        return guard(tool_call_id, "remove_panels", "data", summary, "", work)

    return [
        (
            create_tasks,
            _NewTasks,
            "Add tasks the person asked for, all in one call. If they didn't ask, use propose_task.",
        ),
        (
            update_tasks,
            _ChangeTasks,
            "Change tasks in one call: title, due date, notes, who asked, or status such as done.",
        ),
        (remove_tasks, _TaskIds, "Remove tasks in one call. To finish one, use update_tasks."),
        (
            list_tasks,
            _ListTasks,
            "See the person's tasks, with their IDs and due dates, or everything from one room or"
            " person with `of`. Also names the groups they pinned.",
        ),
        (
            pin_todos,
            _PinTodos,
            "Pin a messenger room or a person, so their tasks show as a group in Tasks, or take"
            " the pin off. Only when the person asks.",
        ),
        (
            create_reminders,
            _NewReminders,
            "Set reminders the person asked for, all in one call. If they didn't ask, use "
            "propose_reminder.",
        ),
        (
            update_reminders,
            _ChangeReminders,
            "Change, reschedule, snooze or tick off reminders in one call.",
        ),
        (remove_reminders, _ReminderIds, "Remove reminders in one call."),
        (
            list_reminders,
            _Page,
            "See reminders, with their IDs: those to come, and those that went off and aren't ticked yet.",
        ),
        (
            list_mail,
            _ListMail,
            "Browse conversations in a mail folder or category, newest first. To find something "
            "specific, search instead.",
        ),
        (
            update_mail,
            _ChangeMail,
            "Change conversations in one call: category, status, flag, read or archive. Use a "
            "list, so the person has one thing to approve.",
        ),
        (
            trash_mail,
            _ThreadIds,
            "Move conversations to Trash in one call, which asks first. To clear them away "
            "without deleting, archive with update_mail.",
        ),
        (
            list_mail_folders,
            _Nothing,
            "See the mail categories, their rules and how much is in each. Check this before "
            "creating one.",
        ),
        (
            create_mail_folders,
            _NewCategories,
            "Create categories in one call, optionally filing matching mail automatically. Only "
            "when none of the existing ones fit.",
        ),
        (
            update_mail_folders,
            _UpdateMailFolders,
            "Change mail folders: change one in place (rename it, its Priority setting, mode, "
            "description, or its sender or subject rule), merge several into one (moving their "
            "mail), or set their order. Prefer changing to creating a new one and moving mail.",
        ),
        (
            remove_mail_folders,
            _CategoryNames,
            "Remove categories in one call. Their mail stays, without a category.",
        ),
        (list_rules, _Nothing, "See the mail rules. They run before any agent sees the mail."),
        (
            save_rule,
            _Rule,
            "Create or replace a rule that handles matching mail with no model involved. Good for "
            "mail that's always handled the same way.",
        ),
        (
            set_sender_reading,
            _MoveSender,
            "Move one sender to the side the AI reads or the side it ignores, as the Sort page "
            "does. Its rules are replaced by one, so it never has two. Mail already filed stays.",
        ),
        (remove_rules, _RuleNames, "Remove mail rules in one call."),
        (
            send_mail,
            _SendMail,
            "Send an email. The person always sees it and approves it first. To prepare one "
            "without sending, use save_draft.",
        ),
        (list_drafts, _Nothing, "See the saved drafts, with their IDs."),
        (save_draft, _SaveDraft, "Create or change a draft. Nothing is sent."),
        (remove_drafts, _DraftIds, "Remove drafts in one call."),
        (
            semantic_search,
            _MeaningSearch,
            "Find mail and documents by what they're about, in any language, even with no shared "
            "words. Best for a topic, in a few words rather than a sentence. For an exact name or "
            "number, use search_mail.",
        ),
        (
            search_pst_files,
            _FindPst,
            "Find PST mail archives on this computer: where Outlook keeps them, Documents,"
            " Desktop and Downloads, or the whole computer. Says which are already imported.",
        ),
        (
            import_pst,
            _ImportPst,
            "Import a PST archive's old mail from its path, in the background. No AI reads it;"
            " the person's rules file it and it shows in Archive and search.",
        ),
        (
            list_pst_imports,
            _Nothing,
            "How each PST import is going: its step, how far it's got, and whether it's stuck.",
        ),
        (
            read_database,
            _Query,
            "Answer a counting or comparing question from the person's data with one SELECT. "
            "It can't change anything.",
        ),
        (
            create_routine,
            _NewSchedule,
            "Propose something that runs by itself: at set times (a Friday status), when new mail"
            " like this arrives (starts mail), or a check of a web address (starts check). It's"
            " tried once, changing nothing, and runs only once the person keeps it.",
        ),
        (
            update_routine,
            _ChangeSchedule,
            "Change a routine of any kind: name, outcome, timing, mail filters, skills, where the"
            " result goes, pause and resume it, or skip its next run. Give only what changes.",
        ),
        (run_routine, _ScheduleId, "Run a routine now, in a chat of its own."),
        (
            list_routines,
            _ListRoutines,
            "See every routine (on a time, on mail, checks) with its id, skill, state and last"
            " result; or one, by its id, with its instructions and recent runs.",
        ),
        (remove_routines, _ScheduleIds, "Remove routines in one call."),
        (
            wake_me,
            _WakeMe,
            "Carry on in this chat by yourself, once, with everything said here: at a time ('do this"
            " at 2:30', 'check again on Friday'), when a mail comes ('when Ravi's budget comes'),"
            " or when a message comes in a room ('when someone answers in #plm'). Give a time and"
            " what to wait for together to wake at whichever is first ('on Friday at 3, or as soon"
            " as Ana answers'). To only remind"
            " the person use create_reminders; for work that repeats, a routine.",
        ),
        (
            list_wakeups,
            _ListWakeUps,
            "See this chat's wake-ups, or every chat's, with their ids, times and state.",
        ),
        (
            change_wakeup,
            _ChangeWakeUp,
            "Move a wake-up to another time or another thing to wait for, change what it's for, or"
            " run it now. One with both keeps the one you leave out. Use this instead of cancelling one and"
            " setting another.",
        ),
        (cancel_wakeup, _WakeUpId, "Cancel a wake-up before it runs."),
        (
            list_documents,
            _ListDocuments,
            "List documents with their keys and folders, or filter them by a query.",
        ),
        (update_documents, _ChangeDocuments, "Move or tag documents in one call."),
        (
            remove_documents,
            _DocumentKeys,
            "Remove uploaded documents in one call. Mail attachments stay with their mail.",
        ),
        (list_panels, _Nothing, "See the panels on the Panels screen, with their IDs."),
        (save_panel, _SavePanel, "Create or change a panel, when the person asks for one."),
        (remove_panels, _PanelIds, "Remove panels in one call."),
    ]
