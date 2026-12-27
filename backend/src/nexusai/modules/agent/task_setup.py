"""Setting up a task in the chat (HAND_IT_OVER_PLAN, B2). Posty proposes it whole; code checks what
it filled in, above all who the people are: an address counts only when the person gave it, or when
just one person fits. Everything that's missing comes back in one answer, so Posty asks once."""

import re
from collections.abc import Iterable
from dataclasses import replace
from typing import Annotated, Any, Literal, cast
from zoneinfo import ZoneInfo

from langchain_core.tools import InjectedToolCallId
from pydantic import BaseModel, Field, ValidationError

from nexusai.contracts.agent import PermissionMode, WaitFor
from nexusai.contracts.mail import RecipientSuggestions, SuggestRecipients
from nexusai.contracts.planner import (
    HandTask,
    PlannerDone,
    PlanTask,
    Task,
    TaskFileInput,
    TaskMessage,
    TaskPersonInput,
    WorkStepInput,
)
from nexusai.kernel import textmatch
from nexusai.kernel.module import CommandError, Context
from nexusai.modules.agent import (
    cards,
    clock,
    policy,
    prepared,
    results,
    scheduler,
    session_lines,
    task_runs,
    tools,
    waits,
    wakeups,
)
from nexusai.modules.documents import module as documents
from nexusai.modules.mail import module as mail
from nexusai.modules.messages import store as messages_store
from nexusai.modules.planner import module as planner
from nexusai.modules.planner import work

DESCRIPTION = (
    "Plan longer work you'll do for the person, or change it: work that waits for someone or"
    " something, or takes several steps. The steps keep you from missing any. Work for later"
    " starts at start_at; the rest starts at once when nobody else gets a message. The person sees"
    " it as a card. Fill in what you can find first. One"
    " short thing at a time needs only wake_me. Not for what you can finish now, nor for what the"
    " person does themselves (create_tasks)."
)
NOT_STARTED = (
    "The person sees it as a card with Start and Change, and nothing starts before that. Don't"
    " repeat what's on the card: end with one short line."
)


class _Person(BaseModel):
    name: str = Field(description="As the person said it, such as Ravi.")
    address: str = Field(default="", description="Their mail address, only if you found it.")
    room: int | None = Field(
        default=None, description="Or the room to reach them in, from messages_rooms."
    )


class _WaitsFor(BaseModel):
    on: Literal["mail", "message", "file", "you"] = Field(
        description="you: the person has to look and say yes before you go on."
    )
    sender: str = Field(default="", description="Who it comes from.")
    words: str = Field(
        default="",
        description="What it is, in plain words, such as 'the result of the lift inspection'.",
    )
    subject: str = Field(default="", description="Mail only, when they gave the subject itself.")
    room: int | None = Field(default=None, description="Message only.")
    folder: str = Field(default="", description="File only: the folder it lands in.")


class _Step(BaseModel):
    text: str = Field(description="Short, such as 'Ravi's number'.")
    person: str = Field(default="", description="Whose answer it needs, one of people.")
    waits_for: _WaitsFor | None = Field(
        default=None, description="What must come first, when that isn't an answer from person."
    )


class _Message(BaseModel):
    person: str = Field(description="One of people.")
    subject: str = Field(default="", description="For mail.")
    text: str = Field(
        description="The whole message, ready to go. It asks only for what the step needs."
    )


class TaskSetup(BaseModel):
    title: str = Field(description="The goal, such as 'Budget numbers from three people'.")
    done_when: str = Field(
        default="",
        description="What has to be true, something you can check. Needed for a new task.",
    )
    steps: list[_Step] = Field(
        default_factory=list,
        description="In order, one per answer or piece of work. Needed for a new task. For one"
        " that's going on, only new or changed ones: the others stay.",
    )
    people: list[_Person] = Field(default_factory=list, description="Who you'll write to.")
    due: str | None = Field(default=None, description="YYYY-MM-DD, if it has a date.")
    start_at: str | None = Field(
        default=None,
        description="YYYY-MM-DDTHH:MM in their time, when you begin, if they gave a time ('at 11"
        " tonight', 'tomorrow morning'). Leave out to begin now.",
    )
    remind_at: str | None = Field(
        default=None,
        description="YYYY-MM-DDTHH:MM, when quiet people are reminded. Leave out for the usual.",
    )
    files: list[str] = Field(
        default_factory=list, description="Documents it needs, by key from search_documents."
    )
    matter: int | None = Field(default=None, description="The matter it belongs to.")
    thread_id: int | None = Field(default=None, description="The mail conversation it's about.")
    notes: str = Field(default="", description="What else you need to know to do it.")
    messages: list[_Message] = Field(
        default_factory=list, description="First messages. They go out with Start."
    )
    together: bool = Field(
        default=False,
        description="true only when the person asked for one message to everyone. Usually each"
        " gets their own.",
    )
    todo: str | None = Field(
        default=None,
        description="An existing to-do to make it from, or a task to change: task:12 or reminder:5.",
    )
    remove: list[str] = Field(
        default_factory=list,
        description="When changing one that's going on: names or steps to take out. The rest stays.",
    )
    start: bool = Field(
        default=False, description="true only when the person said to start it after seeing it."
    )
    tool_call_id: Annotated[str, InjectedToolCallId]


# Who someone is


def _known(ctx: Context, name: str) -> list[tuple[str, str]]:
    """The people mail knows by this name, with their addresses."""
    parts = set(work.key_of(name).split())
    longest = max(parts, key=len, default="")
    try:
        asked = SuggestRecipients(text=longest)
        found = cast(RecipientSuggestions, mail.suggest_recipients(asked, ctx)).people
    except CommandError, ValidationError:
        return []
    return [
        (person.name or person.address, person.address.lower())
        for person in found
        if parts <= set(work.key_of(person.name).split())
    ]


def _remembered(ctx: Context, address: str, name: str) -> bool:
    """Whether a note in use says this is that person's address."""
    return any(
        address in str(row["text"]).lower() and set(name.split()) <= set(work.key_of(row["text"]).split())
        for row in ctx.bus.db.fetch_all(
            "SELECT text FROM memory WHERE status = 'active' AND LOWER(text) LIKE ?",
            (f"%{address}%",),
        )
    )  # fmt: skip


def _in_thread(ctx: Context, address: str, thread: int | None) -> bool:
    """Whether the conversation the task is about is with them."""
    return thread is not None and bool(
        ctx.bus.db.fetch_all(
            "SELECT 1 FROM messages WHERE thread_id = ? AND LOWER(from_addr) = ? LIMIT 1",
            (thread, address),
        )
    )


def _by_mail(ctx: Context, person: _Person, said: str, thread: int | None) -> TaskPersonInput | str:
    """This person with an address that's surely theirs, or what to ask."""
    given = person.address.strip().lower()
    name = work.key_of(person.name)
    # The part of the name the person used: "Ravi" when Posty wrote Ravi Kumar.
    heard = {word.strip(".-") for word in said.split()}
    spoken = " ".join(part for part in name.split() if part in heard) or name
    known = _known(ctx, spoken)
    fits = {address: shown for shown, address in known}
    in_words = [address for address in (*fits, given) if address and address in said]
    whole = [address for address, shown in fits.items() if work.key_of(shown) in said]
    if given and (
        given in in_words or _remembered(ctx, given, spoken) or _in_thread(ctx, given, thread)
    ):
        return TaskPersonInput(name=fits.get(given, person.name), address=given)
    if len(set(in_words)) == 1:
        return TaskPersonInput(name=fits.get(in_words[0], person.name), address=in_words[0])
    held = [a for a in fits if _remembered(ctx, a, spoken)]
    for only in (whole if len(spoken.split()) > 1 else [], held, list(fits)):
        if len(only) == 1 and (not given or given == only[0]):
            return TaskPersonInput(name=fits[only[0]], address=only[0])
    if len(fits) > 1:
        options = ", ".join(f"{shown} ({address})" for address, shown in fits.items())
        return f"Which {person.name}? {options}"
    if given:
        return f"Is {given} right for {person.name}? Nothing here confirms it"
    return _no_address(person.name)


def _no_address(name: str) -> str:
    return f"What is {name}'s mail address? No mail has it"


def _in_room(ctx: Context, person: _Person, said: str, thread: int | None) -> TaskPersonInput | str:
    db = ctx.bus.db
    room = int(person.room or 0)
    try:
        view = messages_store.view(db, room, None, 1)
    except CommandError:
        return f"How to reach {person.name}? There's no room {room}"
    name = view.room.name
    if not view.room.can_send or view.room.reply_where != "source":
        # Nothing can be sent there, so mail is the way.
        return _by_mail(ctx, person, said, thread)
    if not waits.posty_on(db, messages_store.get_room(db, room)):
        return (
            f"May I be switched on in {name}, or is mail fine for {person.name}? I'm off there now"
        )
    wanted = set(work.key_of(person.name).split())
    names = [
        m.display_name for m in view.members if wanted <= set(work.key_of(m.display_name).split())
    ]
    if len(names) > 1:
        return f"Which {person.name} in {name}? {', '.join(names)}"
    if not names:
        return f"How to reach {person.name}? They aren't in {name}"
    return TaskPersonInput(name=names[0], room=room)


def _files(ctx: Context, keys: list[str]) -> tuple[list[TaskFileInput], list[str]]:
    found, missing = [], []
    for key in keys:
        key = key.strip("[] ").removeprefix("doc:")
        try:
            found.append(TaskFileInput(key=key, name=documents._find(ctx, key).name))
        except CommandError, ValueError:
            missing.append(f'Which file is "{key}"? Give its key from search_documents')
    return found, missing


# The task


def _target(ctx: Context, session: str, asked: TaskSetup) -> tuple[int | None, int | None]:
    """The task it's about, and the reminder it comes from."""
    if asked.todo:
        kind, _, number = asked.todo.strip("[] ").rpartition(":")
        if not number.isdigit() or kind not in {"", "task", "reminder"}:
            raise CommandError("task.todo", "Give todo as task:12 or reminder:5.", 422)
        if kind != "reminder":
            return work.get(ctx, int(number)).id, None
        rows = ctx.bus.db.fetch_all("SELECT task FROM reminders WHERE id = ?", (int(number),))
        if not rows:
            raise CommandError("todo.not_found", "That reminder no longer exists.", 404)
        return rows[0]["task"], int(number)
    # The same one again, changed before it started.
    for row in ctx.bus.db.fetch_all(
        "SELECT id, title FROM tasks WHERE set_up_in = ? AND started IS NULL"
        " AND status NOT IN ('done', 'stopped') ORDER BY id DESC",
        (session,),
    ):
        if row["title"] == asked.title or textmatch.same(row["title"], asked.title):
            return int(row["id"]), None
    return None, None


def _seen_before(ctx: Context, session: str, task: Task | None) -> bool:
    """Whether the person wrote something after the card was there, so a yes in it counts."""
    return task is not None and bool(
        ctx.bus.db.fetch_all(
            "SELECT 1 FROM agent_turns a JOIN tasks t ON t.id = ? WHERE a.session = ?"
            " AND a.origin = 'person' AND a.closed = 0 AND a.created > t.updated",
            (task.id, session),
        )
    )


def _changes(asked: TaskSetup, before: Task) -> bool:
    """Whether it brings anything besides the yes to start."""
    given = asked.model_dump(exclude={"title", "todo", "start", "tool_call_id"})
    return asked.title != before.title or any(given.values())


def _said_in(message: TaskMessage) -> tuple[Any, ...]:
    return (*message.to, message.room, message.subject, message.text)


def set_up(ctx: Context, session: str, asked: TaskSetup, words: str, call: str) -> str:
    """The propose_task tool in a chat with the person."""
    try:
        planner.due_of(asked.due)
        if asked.start_at:
            due = wakeups.due_at(asked.start_at, None).astimezone(
                ZoneInfo(scheduler.system_timezone())
            )
            asked.start_at = f"{due:%Y-%m-%dT%H:%M}"
        target, reminder = _target(ctx, session, asked)
    except CommandError as error:
        return results.refused(error)
    before = work.find(ctx, target) if target is not None else None
    by_person = bool(
        ctx.bus.db.fetch_all(
            "SELECT 1 FROM agent_turns WHERE session = ? AND closed = 0 AND origin = 'person'",
            (session,),
        )
    )
    if before is not None and before.started and not by_person:
        return "Not done: only the person changes a task that's going on. Go on with it as it is."
    if before is not None and before.status in {"done", "stopped"}:
        return "Not done: that task is finished. Set up a new one."
    if before is not None and before.started and session not in {before.chat, before.set_up_in}:
        # Asked for again in another chat, it's that chat it comes back to as well.
        work.note(replace(ctx, actor="agent"), before.id, set_up_in=session)
        session_lines.taken_up(ctx, session, before.id)
    if before is None:
        same = ctx.bus.db.fetch_all(
            "SELECT id FROM tasks WHERE title = ? AND status NOT IN ('done', 'stopped') LIMIT 1",
            (asked.title,),
        )
        if same:
            return results.not_done(
                f"[task:{same[0]['id']}] is already on their list with this title",
                "conflict",
                next_move=f"To do that one, call this again with todo task:{same[0]['id']}.",
            )
    # Their yes covers what they saw. A change sent with it is saved below, before anything goes out.
    yes = asked.start and _seen_before(ctx, session, before)
    if yes and before is not None and not _changes(asked, before):
        start(ctx, before.id)
        return _started(ctx, before.id)
    if before is None and not asked.steps and _only_suggests(ctx, session):
        # Where nothing may change, a plain to-do for the person is suggested the same way.
        done = work.plan_task(
            PlanTask(title=asked.title, due=asked.due, thread=asked.thread_id, notes=asked.notes),
            replace(ctx, actor="agent"),
        )
        return f"Suggested [task:{cast(PlannerDone, done).id}]. The person accepts it in Tasks."
    if not (asked.steps or (before and before.steps)) or not (
        asked.done_when.strip() or (before and before.done_when)
    ):
        return "Not done: give at least one step, and done_when as something you can check."

    asked = _without_agents(ctx, asked)
    for step in asked.steps:
        if step.person and step.waits_for is not None and step.waits_for.on == "you":
            return (
                f'Not done: "{step.text}" needs an answer from {step.person}, so it can\'t also wait'
                " for the person's yes. Leave out waits_for, or make their yes a step of its own"
                " before it."
            )
    unnamed = _asks_someone(ctx, asked, before)
    if unnamed:
        return unnamed
    questions: list[str] = []
    people: list[TaskPersonInput] = []
    renamed: dict[str, str] = {}
    held = {work.key_of(p.name): p for p in (before.people if before else [])}
    for person in asked.people:
        same_one = held.get(work.key_of(person.name))
        given = person.address.strip().lower()
        found: TaskPersonInput | str
        # Their address as the task has it is them, also with a room named beside it.
        if same_one is not None and (
            (given and given == same_one.address)
            or (not given and person.room in {None, same_one.room})
        ):
            found = TaskPersonInput(
                name=same_one.name, address=same_one.address, room=same_one.room
            )
        elif person.room is not None:
            found = _in_room(ctx, person, words, asked.thread_id)
        else:
            found = _by_mail(ctx, person, words, asked.thread_id)
            if found == _no_address(person.name) and _only_awaited(asked, person.name):
                for step in asked.steps:
                    if work.key_of(step.person) == work.key_of(person.name):
                        step.person = ""
                continue
        if isinstance(found, str):
            questions.append(found)
        else:
            people.append(found)
            renamed[work.key_of(person.name)] = found.name
    files, missing = _files(ctx, asked.files)
    questions += missing
    if questions:
        return (
            "Not set up yet. Ask the person all of this in one ask_user call, with the choices as"
            " options, then call this again:\n" + "\n".join(f"- {q}." for q in questions)
        )
    if before is not None and (before.started or not people):
        # What isn't named again stays.
        kept = {work.key_of(p.name) for p in people} | {work.key_of(name) for name in asked.remove}
        people = [
            *(
                TaskPersonInput(name=p.name, address=p.address, room=p.room)
                for p in before.people
                if not any(set(k.split()) <= set(work.key_of(p.name).split()) for k in kept)
            ),
            *people,
        ]
    try:
        saved = _save(ctx, session, asked, before, people, files, renamed)
    except CommandError as error:
        return results.refused(error)
    except ValidationError as error:
        return "Not done: " + "; ".join(str(e["msg"]) for e in error.errors()[:3])
    if reminder is not None and before is None:
        with ctx.bus.unit_of_work() as change:
            change.tx.execute("UPDATE reminders SET task = ? WHERE id = ?", (saved, reminder))
            change.emit("reminders.changed", {}, source="planner", trace_id=ctx.trace_id)
    task = work.get(ctx, saved)
    written = _write(ctx, session, call, task, asked.messages, renamed)
    # As it's saved now, not as it was asked for.
    theirs = [p for p in task.people if not task_runs.let_off(task, p)]
    who = ", ".join(f"{p.name} ({p.address or p.room_name})" for p in theirs)
    said = f'Saved [task:{task.id}] "{task.title}", {len(task.steps)} steps.'
    if before is not None:
        said += " Steps now: " + "; ".join(step.text for step in task.steps) + "."
    if who:
        said += f" People: {who}."
    if task.nudge_at:
        said += f" Quiet people are reminded {task.nudge_at.replace('T', ' ')}."
    if written:
        said += f" {written} messages ready."
    if task.started:
        when = _begins(ctx, task.id) if task.start_at else None
        moved = f" It begins {when}." if when else ""
        return (
            f"{said}{moved} It goes on with the change. Tell the person in one line what changed."
        )
    shown = {_said_in(m) for m in before.messages} if before else set()
    task = work.get(ctx, saved)
    unseen = [m for m in task.messages if m.state in task_runs.WAITING and _said_in(m) not in shown]
    if yes and (task.sending == "auto" or not unseen):
        start(ctx, task.id)
        return f"{said} {_started(ctx, task.id)}"
    if by_person and _starts_itself(ctx, session, task, words):
        if _mode_here(ctx, session).confirm_actions:
            work.note(replace(ctx, actor="agent"), task.id, asks_first=1)
        start(ctx, task.id)
        return f"{said} {_started(ctx, task.id)}"
    if task.start_at:
        said += f" Once they press Start, it begins {clock.local(task_runs.utc(task.start_at).isoformat())}; until then nothing is set."
    if yes:
        said += " It hasn't started: the change wrote messages they haven't seen."
    return f"{said} {NOT_STARTED}"


def _begins(ctx: Context, task: int) -> str | None:
    """Its start as it's really set, in the person's time."""
    from nexusai.modules.agent import module

    when = task_runs.starts(ctx, module.current(), task)
    return clock.local(when) if when else None


def _started(ctx: Context, task: int) -> str:
    if work.get(ctx, task).start_at is None:
        return (
            "Started. It works in its own chat and tells the person when it's done or needs them."
        )
    when = _begins(ctx, task)
    if when is None:
        return "Not done: its start couldn't be set. Say so."
    return (
        f"It's set and begins by itself {when}, in its own chat. The person sees that here and can"
        " change it. Say in one short line when it begins."
    )


# How a time is said. What's in a mail never counts: only the person's own words are looked at.
_TIMES = re.compile(
    r"\d|\b(noon|midnight|tonight|tomorrow|morning|afternoon|evening|night|later|hours?|minutes?"
    r"|monday|tuesday|wednesday|thursday|friday|saturday|sunday|week|weekend)\b"
)


def _mode_here(ctx: Context, session: str) -> PermissionMode:
    context, _ = tools.run_context_of(ctx, session)
    return policy.mode_for_context(ctx.bus.db, context)


def _starts_itself(ctx: Context, session: str, task: Task, words: str) -> bool:
    """Asking for it is their yes, when nobody else hears of it. With someone to write to, or a
    time they didn't give, Start is theirs to press. Where each change is asked about, the task
    keeps asking (asks_first), so only work set off later waits for Start there."""
    if task.people or task.messages or (task.start_at and not _TIMES.search(words)):
        return False
    mode = _mode_here(ctx, session)
    later = task.start_at or any(s.waits_for and s.waits_for.on != "you" for s in task.steps)
    return not mode.read_only and not (mode.confirm_actions and later)


# A step such as "Get your confirmation", when the model didn't say whose yes it is.
_THEM = ("you", "me", "the person", "the user", "user")
_THEIRS = ("your", "my", "the person's", "the user's", "user")


def is_their_yes(text: str, names: Iterable[str] = ()) -> bool:
    """Whether a step is the person's own yes, by its words. Posty may call them by name."""
    called = [name for name in names if name.strip()]
    them = "|".join(re.escape(word) for word in (*_THEM, *called))
    theirs = "|".join(re.escape(word) for word in (*_THEIRS, *(f"{name}'s" for name in called)))
    return bool(
        re.search(
            rf"\b(?:confirm|approve|check|agree)\b.*\bwith (?:{them})\b"
            rf"|\b(?:{theirs}) (?:confirmation|approval|ok|go-ahead|yes)\b"
            rf"|\b(?:ask|wait for) (?:{them})\b|\b(?:{them}) (?:to )?(?:confirms?|approves?|oks?)\b",
            text.replace("\u2019", "'"),
            re.IGNORECASE,
        )
    )


def their_names(ctx: Context) -> list[str]:
    return mail.who_am_i(ctx).names


_NAME = r"[A-Z][\w'\u2019-]*(?: [A-Z][\w'\u2019-]*)*"
_ASKS = re.compile(
    rf"\b(?P<verb>[Aa]sk|[Rr]emind|[Mm]essage|[Ee]-?mail|[Ww]rite to)"
    rf" (?P<names>{_NAME}(?:(?:, and |, | and ){_NAME})*)"
)


def _without_agents(ctx: Context, asked: TaskSetup) -> TaskSetup:
    """An agent isn't someone to write to: a small model names it, and the person was then asked
    for the Mail agent's address (2026-12-27). Nor is the person themself, unless something is
    written to them: they were asked for their own. The step stays, as work to do."""
    agents = {
        work.key_of(name)
        for one in cards.all_cards(ctx.bus.db).values()
        for name in (one.name, one.at, one.handle)
    }
    written = {work.key_of(one.person) for one in asked.messages}
    me = mail.who_am_i(ctx)
    # Their names may hold their teams too, which are others to write to: the first is their own.
    names = [work.key_of(name) for name in me.names]
    own = {name for name in names if set(name.split()) <= set(names[0].split())}
    selves = own.union(map(work.key_of, _THEM)) - written
    people = [
        p
        for p in asked.people
        if p.room is not None
        or not (
            (not p.address and work.key_of(p.name) in agents)
            or (
                ("@" not in p.address or p.address.strip().lower() in me.addresses)
                and work.key_of(p.name) in selves
            )
        )
    ]
    left_out = (agents | selves) - {work.key_of(p.name) for p in people}

    def is_left_out(name: str) -> bool:
        return work.key_of(name) in left_out

    return asked.model_copy(
        update={
            "people": people,
            "steps": [
                step.model_copy(update={"person": ""}) if is_left_out(step.person) else step
                for step in asked.steps
            ],
            "messages": [one for one in asked.messages if not is_left_out(one.person)],
        }
    )


def _only_awaited(asked: TaskSetup, name: str) -> bool:
    """Whether nothing is written to them and their mail is known by its words, so the task works
    without their address: "when the security office mails the result, tell me"."""
    key = work.key_of(name)
    steps = [step.waits_for for step in asked.steps if work.key_of(step.person) == key]
    return (
        bool(steps)
        and all(
            wait is not None and wait.on == "mail" and (wait.words or wait.subject)
            for wait in steps
        )
        and not any(work.key_of(one.person) == key for one in asked.messages)
    )


def _asks_someone(ctx: Context, asked: TaskSetup, before: Task | None) -> str | None:
    """Whether a step writes to someone the task doesn't name, or asks several at once. Without
    them it would start with nobody's yes, and one step can't hold several answers."""
    named = [p.name for p in asked.people] + [p.name for p in (before.people if before else [])]
    known = [set(work.key_of(name).split()) for name in named]
    agents = [set(work.key_of(one.name).split()) for one in cards.all_cards(ctx.bus.db).values()]
    for step in asked.steps:
        for found in _ASKS.finditer(step.text):
            names = [
                name
                for name in re.split(r", and |, | and ", found["names"])
                if not any(set(work.key_of(name).split()) <= one for one in agents)
                and not is_their_yes(f"ask {name}", their_names(ctx))
            ]
            missing = [
                n for n in names if not any(set(work.key_of(n).split()) <= one for one in known)
            ]
            if len(names) > 1 and found["verb"].lower() in {"ask", "remind"}:
                return (
                    f'Not done: "{step.text}" needs an answer from {len(names)} people. Give each of'
                    f" them ({', '.join(names)}) a step of their own with person, and name them in"
                    " people."
                )
            if missing:
                return (
                    f'Not done: "{step.text}" writes to {" and ".join(missing)}, who isn\'t in'
                    " people. Name them there, and as person on the step if it needs their answer."
                    " If it isn't someone to write to, say the step in other words."
                )
    return None


def _only_suggests(ctx: Context, session: str) -> bool:
    return _mode_here(ctx, session).read_only


def _save(
    ctx: Context, session: str, asked: TaskSetup, before: Task | None,
    people: list[TaskPersonInput], files: list[TaskFileInput], renamed: dict[str, str],
) -> int:  # fmt: skip
    steps = []
    names = their_names(ctx)
    for step in asked.steps:
        theirs = not step.person and step.waits_for is None and is_their_yes(step.text, names)
        wait = WaitFor(on="you") if theirs else None
        if step.waits_for is not None:
            wait = waits.check(
                ctx.bus.db, WaitFor.model_validate(step.waits_for.model_dump(exclude_defaults=True))
            )
        steps.append(
            WorkStepInput(
                text=step.text,
                person=renamed.get(work.key_of(step.person), step.person),
                waits_for=wait,
                waits_text=waits.describe(ctx.bus.db, wait) if wait else "",
            )
        )
    if before is not None and (before.started or not steps):
        steps = _with_kept(before, steps, asked.remove)
    given: dict[str, Any] = {"steps": steps, "people": people}
    # Made from a to-do of the person's own, it keeps their name for it.
    theirs = before is not None and before.set_up_in is None and not before.started
    if not theirs:
        given["title"] = asked.title
    if asked.done_when.strip():
        given["done_when"] = asked.done_when
    if files or before is None:
        given["files"] = files
    # Left out of a change, what it had stays.
    if asked.due is not None or before is None:
        given["due"] = asked.due
    notes = "\n".join([asked.notes, *([prepared.TOGETHER] if asked.together else [])]).strip()
    if notes or before is None:
        mine = f"{before.notes}\n\n" if before and theirs and before.notes else ""
        given["notes"] = mine + notes
    if asked.matter is not None:
        given["matter"] = asked.matter
    due = given.get("due", before.due if before else None)
    # One that has begun has no start left to move.
    if asked.start_at and (before is None or not before.started or before.start_at):
        given["start_at"] = asked.start_at
    if asked.remind_at:
        given["nudge_at"] = asked.remind_at
    elif not people:
        given["nudge_at"] = None
    elif before is None or before.nudge_at is None or before.due != due:
        given["nudge_at"] = task_runs.first_nudge(due)
    if before is None:
        given["thread"] = asked.thread_id
    if before is None or not before.started:
        given["set_up_in"] = session
    if before is None or not before.done_when:
        # What it does with messages starts as this chat's mode has it.
        given["sending"] = task_runs.sending_for(ctx.bus.db, _mode_here(ctx, session))
    done = work.plan_task(
        PlanTask.model_validate({"id": before.id if before else None, **given}),
        replace(ctx, actor="agent"),
    )
    return int(cast(PlannerDone, done).id or 0)


def _with_kept(before: Task, given: list[WorkStepInput], out: list[str]) -> list[WorkStepInput]:
    """The steps of a task that's going on, with those given changed or added, and none lost."""
    names = {p.id: p.name for p in before.people}
    left = list(given)
    kept: list[WorkStepInput] = []
    for step in before.steps:
        same = next(
            (g for g in left if work.key_of(g.text) == work.key_of(step.text)
             or textmatch.same(g.text, step.text)),
            None,
        )  # fmt: skip
        if same is not None:
            left.remove(same)
            kept.append(same.model_copy(update={"id": step.id}))
        elif step.state == "done" or not any(
            work.key_of(name)
            in {work.key_of(step.text), work.key_of(names.get(step.person or 0, ""))}
            or textmatch.same(name, step.text)
            for name in out
        ):
            kept.append(
                WorkStepInput(id=step.id, text=step.text, person=names.get(step.person or 0, ""))
            )
    return [*kept, *left]


def _write(
    ctx: Context, session: str, call: str, task: Task, messages: list[_Message],
    renamed: dict[str, str],
) -> int:  # fmt: skip
    """The first messages, kept until Start."""
    count = 0
    for number, message in enumerate(messages):
        name = renamed.get(work.key_of(message.person), message.person)
        person = next((p for p in task.people if work.key_of(p.name) == work.key_of(name)), None)
        # Someone this task has written to isn't sent their first message again.
        if person is None or any(m.sent and person.id in m.people for m in task.messages):
            continue
        letter = (
            prepared.Letter(kind="mail", text=message.text, to_name=person.name,
                            to=(person.address,), subject=message.subject or task.title)
            if person.address
            else prepared.Letter(kind="room", text=prepared.tagged(ctx, person.room or 0, message.text),
                                 to_name=person.room_name or "", room=person.room)
        )  # fmt: skip
        prepared.keep(ctx, session, f"{call}:{number}", letter, task)
        count += 1
    return count


def start(ctx: Context, identifier: int) -> None:
    """The person's one yes: what's ready goes out, and Posty begins. Pressed twice it's once.
    With a time of its own, both wait for that (task_runs.begin)."""
    task = work.get(ctx, identifier)
    if task.started is None and not task.start_at:
        for message in task.messages:
            if message.state in task_runs.WAITING:
                prepared.deliver(replace(ctx, actor="person"), message.id, checked=False)
    work.hand_task(HandTask(id=identifier, to="posty"), replace(ctx, actor="person"))
