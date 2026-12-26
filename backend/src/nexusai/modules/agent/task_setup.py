"""Setting up a task in the chat (HAND_IT_OVER_PLAN, B2). Posty proposes it whole; code checks what
it filled in, above all who the people are: an address counts only when the person gave it, or when
just one person fits. Everything that's missing comes back in one answer, so Posty asks once."""

from dataclasses import replace
from typing import Annotated, Any, Literal, cast

from langchain_core.tools import InjectedToolCallId
from pydantic import BaseModel, Field, ValidationError

from nexusai.contracts.agent import WaitFor
from nexusai.contracts.mail import RecipientSuggestions, SuggestRecipients
from nexusai.contracts.planner import (
    HandTask,
    PlannerDone,
    PlanTask,
    Task,
    TaskFileInput,
    TaskPersonInput,
    WorkStepInput,
)
from nexusai.kernel import textmatch
from nexusai.kernel.module import CommandError, Context
from nexusai.modules.agent import policy, prepared, results, task_runs, tools, waits
from nexusai.modules.documents import module as documents
from nexusai.modules.mail import module as mail
from nexusai.modules.messages import store as messages_store
from nexusai.modules.planner import module as planner
from nexusai.modules.planner import work

DESCRIPTION = (
    "Set up a task you'll do for the person, or change one: work that waits for someone or"
    " something, or takes several steps over time. It's shown as a card with Start; nothing"
    " starts before that. Fill in what you can find first. Not for what you can finish now, nor"
    " for what the person does themselves (create_tasks)."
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
    on: Literal["mail", "message", "file"]
    sender: str = Field(default="", description="Who it comes from.")
    words: str = Field(default="", description="Words in it, or in the file's name.")
    subject: str = Field(default="", description="Mail only.")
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
        description="In order, one per answer or piece of work. Needed for a new task.",
    )
    people: list[_Person] = Field(default_factory=list, description="Who you'll write to.")
    due: str | None = Field(default=None, description="YYYY-MM-DD, if it has a date.")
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
    return f"What is {person.name}'s mail address? No mail has it"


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


def set_up(ctx: Context, session: str, asked: TaskSetup, words: str, call: str) -> str:
    """The propose_task tool in a chat with the person."""
    try:
        planner.due_of(asked.due)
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
    if asked.start and _seen_before(ctx, session, before):
        assert before is not None  # noqa: S101
        start(ctx, before.id)
        return (
            "Started. It works in its own chat and tells the person when it's done or needs them."
        )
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
    who = ", ".join(f"{p.name} ({p.address or p.room_name})" for p in task.people)
    said = f'Saved [task:{task.id}] "{task.title}", {len(task.steps)} steps.'
    if who:
        said += f" People: {who}."
    if task.nudge_at:
        said += f" Quiet people are reminded {task.nudge_at.replace('T', ' ')}."
    if written:
        said += f" {written} messages ready."
    if task.started:
        return f"{said} It goes on with the change. Tell the person in one line what changed."
    return f"{said} {NOT_STARTED}"


def _only_suggests(ctx: Context, session: str) -> bool:
    context, _ = tools.run_context_of(ctx, session)
    return policy.mode_for_context(ctx.bus.db, context).read_only


def _save(
    ctx: Context, session: str, asked: TaskSetup, before: Task | None,
    people: list[TaskPersonInput], files: list[TaskFileInput], renamed: dict[str, str],
) -> int:  # fmt: skip
    steps = []
    for step in asked.steps:
        wait = None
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
        context, _ = tools.run_context_of(ctx, session)
        mode = policy.mode_for_context(ctx.bus.db, context)
        given["sending"] = task_runs.sending_for(ctx.bus.db, mode)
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
        if person is None:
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
    """The person's one yes: what's ready goes out, and Posty begins. Pressed twice it's once."""
    task = work.get(ctx, identifier)
    if task.started is None:
        for message in task.messages:
            if message.state in task_runs.WAITING:
                prepared.deliver(replace(ctx, actor="person"), message.id, checked=False)
    work.hand_task(HandTask(id=identifier, to="posty"), replace(ctx, actor="person"))
