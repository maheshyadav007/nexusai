"""Sending what Posty writes (HAND_IT_OVER_PLAN, B4). In the person's own chats and in a task, a
message that needs their yes is kept ready with a Send button instead of pausing the chat. Whether
one goes out at once is decided here in code: the chat's mode, or the task's own Sending, which
covers only the people named in the task."""

import json
import time
from dataclasses import dataclass, replace
from typing import Any, cast

import structlog

from nexusai.contracts.agent import PermissionMode
from nexusai.contracts.mail import Draft, MailDone, Recipient, SendDraft
from nexusai.contracts.planner import Task, TaskPerson
from nexusai.kernel.module import CommandError, Context
from nexusai.modules.agent import (
    cards,
    clock,
    delete_chat,
    drafts,
    policy,
    routines,
    task_runs,
    tools,
)
from nexusai.modules.mail import module as mail
from nexusai.modules.messages import store as messages_store
from nexusai.modules.planner import outgoing, work

log = structlog.get_logger()
READY = "Ready. It goes out when the person presses Send, so go on without waiting."
READY_IN_CHAT = (
    "Ready. The person sees it here with a Send button. Don't ask them about it and don't repeat"
    " it: say in a few words that it's ready."
)


@dataclass(frozen=True)
class Letter:
    """What a send tool was asked for."""

    kind: str
    text: str
    to_name: str
    to: tuple[str, ...] = ()
    cc: tuple[str, ...] = ()
    subject: str = ""
    room: int | None = None
    reply_to: str | None = None
    thread: int | None = None
    draft: int | None = None
    # What the person should know before they send it.
    note: str = ""


def keeps(ctx: Context, session: str) -> bool:
    """Whether a message from this chat is kept ready instead of asking: the person's own chats.
    A room's chat, a helper's and a routine's ask or refuse as before."""
    return delete_chat.is_own(ctx.bus.db, session) and routines.run_of(ctx.bus.db, session) is None


def how_it_sends(ctx: Context, session: str, mode: PermissionMode, kept: bool) -> str:
    """What send_mail and messages_reply do in this run, so Posty never says "sent" too soon."""
    if not kept:
        if mode.read_only:
            return "Do not send messages."
        return "Request confirmation before sending." if mode.confirm_actions else ""
    task = task_runs.task_of(ctx, session)
    sending = task.sending if task is not None else task_runs.sending_for(ctx.bus.db, mode)
    if task is None:
        mail_goes = (
            "send_mail sends now."
            if sending == "auto"
            else "send_mail sends nothing by itself: it keeps the message ready for the person to send."
        )
        return (
            f"Sending: {mail_goes} messages_reply goes by the chat's own setting; its answer says"
            " whether it was sent or kept ready. Use them when asked to send."
        )
    if sending == "auto":
        return "Sending: send_mail and messages_reply send now."
    return (
        "Sending: send_mail and messages_reply send nothing by themselves. They keep the message"
        " ready for the person to send, so use them when asked to send."
    )


def tagged(ctx: Context, room: int, text: str) -> str:
    """A room message as it goes out, with whose Posty wrote it. The person sees exactly that."""
    db = ctx.bus.db
    found = messages_store.get_room(db, room)
    manifest = messages_store.source_of(db, found["source"])
    # Not in a chat with the person's own bot: there every message is already Posty's.
    if manifest is None or found["kind"] == "bot" or not manifest.settings.get("posty_tag", True):
        return text
    agent = cards.name(db, "session")
    # Others in the room may have a Posty too: say whose this is.
    first = messages_store.owner_name(db, found["source"])[1].split(" ")[0]
    if first and not first.startswith("@"):
        agent = f"{first}'s {agent}"
    return messages_store.posty_tagged(text, agent)


# In a task's notes, when the person asked for one mail to everyone.
TOGETHER = "One message to all of them, as they asked."


def meant(task: Task, letter: Letter) -> list[TaskPerson]:
    """The task's people a message is for."""
    if letter.kind == "mail":
        wanted = {address.strip().lower() for address in letter.to}
        return [p for p in task.people if p.address and p.address in wanted]
    here = [p for p in task.people if p.room is not None and p.room == letter.room]
    text = work.key_of(letter.text)
    named = [p for p in here if any(part in text.split() for part in work.key_of(p.name).split())]
    return named or here


def only_theirs(task: Task, letter: Letter) -> bool:
    """Whether everyone it reaches is one of the task's people."""
    if letter.kind != "mail":
        return any(p.room is not None and p.room == letter.room for p in task.people)
    theirs = {p.address for p in task.people if p.address}
    return all(a.strip().lower() in theirs for a in (*letter.to, *letter.cc))


def in_conversation(ctx: Context, session: str, draft: Draft) -> Draft:
    """A mail as a reply in the conversation it belongs to: the one it names, or, on a task, the one
    the task already has with whoever it's for."""
    found = mail.as_reply(ctx, draft)
    task = task_runs.task_of(ctx, session)
    if found.reply_to_message_id is not None or task is None:
        return found
    wanted = {person.address.lower() for person in draft.to}
    people = [p.id for p in task.people if p.address in wanted]
    held = ctx.bus.db.fetch_all(
        "SELECT 0 AS answer, m.id, x.thread_id AS thread FROM task_messages m JOIN messages x ON x.message_id = m.sent_ref"
        " WHERE m.task = ?1 AND EXISTS (SELECT 1 FROM json_each(m.people)"
        " WHERE value IN (SELECT value FROM json_each(?2)))"
        " UNION ALL SELECT 1, id, thread FROM task_answers WHERE task = ?1 AND kind = 'mail'"
        " AND thread IS NOT NULL AND person IN (SELECT value FROM json_each(?2))"
        " ORDER BY answer, id",
        (task.id, json.dumps(people)),
    )
    # The answers come after what was asked, so the last is where they wrote back.
    return (
        mail.as_reply(ctx, draft.model_copy(update={"thread_id": held[-1]["thread"]}))
        if held
        else found
    )


def named(ctx: Context, to: list[str]) -> str:
    """Who a mail goes to, by the names mail gives them, else their addresses."""
    names = {
        row["address"]: row["name"]
        for row in ctx.bus.db.fetch_all(
            "SELECT LOWER(from_addr) AS address, MAX(from_name) AS name FROM messages"
            " WHERE from_name != '' AND LOWER(from_addr) IN (SELECT value FROM json_each(?))"
            " GROUP BY LOWER(from_addr)",
            (json.dumps([address.strip().lower() for address in to]),),
        )
    }
    return ", ".join(names.get(a.strip().lower()) or a.strip() for a in to)


def write(
    ctx: Context, session: str, call: str, tool: str, letter: Letter, detail: str,
    may_send: bool = True,
) -> str:  # fmt: skip
    """The send tools in the person's own chats: kept ready, or sent at once when the mode or the
    task's own setting says so."""
    started = time.monotonic()

    def said(text: str, status: str) -> str:
        ms = int((time.monotonic() - started) * 1000)
        tools._log_call(ctx, session, call, tool, detail, text, status, None, ms)
        return text

    context, moved = tools.run_context_of(ctx, session)
    if moved is not None:
        return moved
    db = ctx.bus.db
    permissions = policy.load_permissions(db)
    if letter.kind == "mail" and (
        permissions.tools.get(tool) == "off" or permissions.send == "off"
    ):
        return said("Not allowed: Sending is turned off in Settings.", "refused")
    if letter.kind == "mail":
        try:
            Draft(to=[Recipient(name="", address=a) for a in (*letter.to, *letter.cc)])
        except ValueError:
            return said("Not done: one of the addresses isn't an email address.", "failed")
    task = task_runs.task_of(ctx, session)
    reminder = False
    if task is not None:
        refused, at_once, reminder = in_task(ctx, task, letter)
        if refused is not None:
            return said(refused, "refused")
        task = asks_again(ctx, task, letter)
    elif letter.room is not None:
        from nexusai.modules.agent import rooms

        # The chat's own setting decides, checked below; only for what the person asked.
        mode = policy.mode_for_context(db, context)
        at_once = not (mode.read_only or mode.confirm_actions) and rooms.by_hand(
            db, session, letter.room
        )
    else:
        at_once = task_runs.sending_for(db, policy.mode_for_context(db, context)) == "auto"
    at_once = at_once and may_send
    if at_once and letter.room is not None:
        from nexusai.modules.agent import rooms

        at_once = rooms.sends_unasked(db, letter.room)
        if at_once and task is None:
            at_once = rooms.asked_to_send(ctx, session)
    earlier = db.fetch_all(
        "SELECT id, state FROM task_messages WHERE session = ? AND tool_call = ?", (session, call)
    )
    if not at_once or (earlier and earlier[0]["state"] != "sent"):
        # Also a call that starts over after the app closed: whether it went out isn't known.
        if not earlier:
            keep(ctx, session, call, letter, task, reminder)
        return said(READY if task is not None else READY_IN_CHAT, "prepared")
    if not earlier:
        kept = keep(ctx, session, call, letter, task, reminder)
        if letter.kind == "mail":
            # Sent in Posty's own words, so it isn't the person changing its draft.
            drafts.remember(ctx, letter.thread, letter.text, letter.draft)
        if deliver(ctx, kept, checked=False) != "sent":
            note = str(outgoing.row(ctx, kept)["note"])
            return said(
                f"Not sent: {note} It's kept, and the person can press Send again."
                " Say so, and don't send it again yourself.",
                "failed",
            )
    return said("Sent.", "done")


def asks_again(ctx: Context, task: Task, letter: Letter) -> Task:
    """One more question to someone who has answered opens their step again, so the task waits for
    it, reminds them of it, and can't finish before it's answered."""
    if "?" not in letter.text:
        return task
    people = {p.id for p in meant(task, letter)}
    # Theirs that are still open come first.
    people -= {s.person for s in task.steps if s.state != "done" and s.person is not None}
    last = {s.person: s.id for s in task.steps if s.person in people}
    if not last:
        return task
    work.reopen(ctx, task.id, list(last.values()))
    return work.get(ctx, task.id)


def in_task(ctx: Context, task: Task, letter: Letter) -> tuple[str | None, bool, bool]:
    """For a message written on a task: why it can't be written, whether it goes at once, and
    whether it's a reminder."""
    people = meant(task, letter)
    waiting = {p.id for p in task_runs.quiet(ctx.bus.db, task)}
    # Someone who wrote "tomorrow" and then nothing is reminded too, when the time comes.
    nudging = task_runs.nudging(ctx.bus.db, task)
    reminded = [p for p in people if p.id in waiting and (nudging or not p.answered)]
    by_hand = task_runs.by_hand(ctx.bus.db, task)
    if not by_hand:
        just = task_runs.unread_from(ctx.bus.db, task, people)
        if just:
            return f"Not done: {just} has just answered. You're woken with it.", False, False
        given = [
            p.name
            for p in people
            if (theirs := [s for s in task.steps if s.person == p.id])
            and all(s.state == "done" for s in theirs)
        ]
        # Once every answer is in, a message can still be a step of its own, such as the result.
        if given and any(s.person is not None and s.state != "done" for s in task.steps):
            return (
                f"Not done: {' and '.join(given)} already gave their answer. Take it as it came, and"
                " ask again only once everyone's is in.",
                False,
                False,
            )
        # Each is asked on their own, so nobody reads what another answered.
        asked = [
            p for p in people if any(s.person == p.id and s.state != "done" for s in task.steps)
        ]
        if letter.kind == "mail" and len(asked) > 1 and TOGETHER not in task.notes:
            names = " and ".join(p.name for p in asked)
            return (
                f"Not done: write to {names} one by one, a mail for each, with only what you need from them.",
                False,
                False,
            )
    if reminded and not by_hand:
        why = next((said for p in reminded if (said := task_runs.may_remind(task, p))), None)
        if why is not None:
            return f"Not done: {why}. Go on with something else.", False, True
    return None, task.sending == "auto" and only_theirs(task, letter), bool(reminded)


def keep(
    ctx: Context, session: str, call: str | None, letter: Letter, task: Task | None,
    reminder: bool = False,
) -> int:  # fmt: skip
    people = meant(task, letter) if task is not None else []
    step = _step_for(task, [p.id for p in people]) if task is not None else None
    names = " and ".join(p.name for p in people)
    # The task's own people were settled when it was set up.
    note = "" if task is not None and only_theirs(task, letter) else letter.note
    if task is not None and task.sending == "auto" and not only_theirs(task, letter):
        note = "Not one of the task's people."
    return outgoing.keep(
        ctx,
        outgoing.values_of(
            task=task.id if task else None, step=step, people=[p.id for p in people],
            session=session, tool_call=call, kind=letter.kind,
            to_name=names if names and letter.kind == "mail" else letter.to_name,
            to_json=list(letter.to), cc_json=list(letter.cc), room=letter.room,
            reply_to=letter.reply_to, thread=letter.thread, draft=letter.draft,
            subject=letter.subject, text=letter.text, note=note,
            reminder=int(reminder),
        ),
    )  # fmt: skip


def _step_for(task: Task, people: list[int]) -> int | None:
    left = [step for step in task.steps if step.state != "done"]
    theirs = [step for step in left if step.person in people]
    # Without one of its own, what's being worked on, or what comes next that needs nobody.
    alone = [step for step in left if step.person is None]
    now = [step for step in alone if step.state == "in_progress"]
    found = theirs or now or alone
    return found[0].id if found else None


def send(ctx: Context, letter: Letter) -> str:
    """Sends one, and gives the address its answers name."""
    if letter.kind == "mail":
        done = mail.send_mail(
            SendDraft(
                draft=mail.as_reply(
                    ctx,
                    Draft(
                        id=letter.draft,
                        to=[Recipient(name="", address=a) for a in letter.to],
                        cc=[Recipient(name="", address=a) for a in letter.cc],
                        subject=letter.subject,
                        body=letter.text,
                        thread_id=letter.thread,
                        source="agent",
                    ),
                )
            ),
            ctx,
        )
        return cast(MailDone, done).message_id or ""
    assert letter.room is not None  # noqa: S101
    return messages_store.queue_send(ctx, letter.room, letter.text, letter.reply_to).id


def deliver(ctx: Context, identifier: int, *, checked: bool = True) -> str:
    """The person pressed Send, or the task may send by itself: the state it's in after. Pressed
    twice it goes once. Someone who answered since it was written isn't written to: Posty looks
    again, and the person can still send it then."""
    before = outgoing.claim(ctx, identifier)
    if before is None:
        return str(outgoing.row(ctx, identifier)["state"])
    row = outgoing.row(ctx, identifier)
    if checked and before != "held" and row["task"] is not None:
        names = task_runs.answered_since(
            ctx.bus.db, row["task"], json.loads(row["people"]), row["created"]
        )
        if names:
            outgoing.settle(ctx, identifier, "held", f"{' and '.join(names)} answered meanwhile.")
            return "held"
    letter = Letter(
        kind=row["kind"], text=row["text"], to_name=row["to_name"],
        to=tuple(json.loads(row["to_json"])), cc=tuple(json.loads(row["cc_json"])),
        subject=row["subject"], room=row["room"], reply_to=row["reply_to"],
        thread=row["thread"], draft=row["draft"],
    )  # fmt: skip
    try:
        ref = send(ctx, letter)
    except CommandError as error:
        outgoing.settle(ctx, identifier, "failed", error.message)
        return "failed"
    except Exception:
        # Whatever went wrong, it never stays "being sent".
        log.exception("prepared_not_sent", message=identifier)
        outgoing.settle(ctx, identifier, "failed", "It couldn't be sent.")
        return "failed"
    outgoing.settle(ctx, identifier, "sent", ref=ref)
    return "sent"


def send_many(ctx: Context, runtime: Any, identifiers: list[int]) -> None:
    """Each on its own, so one that fails doesn't hold the others. Then their tasks go on."""
    tasks = {}
    for identifier in identifiers:
        row = outgoing.row(ctx, identifier)
        if deliver(replace(ctx, actor="person"), identifier) == "held":
            tasks[row["task"]] = task_runs.HELD
        elif row["task"] is not None:
            tasks.setdefault(row["task"], task_runs.SENT)
    for task, why in tasks.items():
        if task is not None:
            task_runs.went_out(ctx, runtime, task, why)


def layer(ctx: Context, session: str) -> str | None:
    """How the messages written in this chat went, since the person may have pressed Send."""
    rows = ctx.bus.db.fetch_all(
        "SELECT * FROM task_messages WHERE session = ? AND task IS NULL ORDER BY id DESC LIMIT 5",
        (session,),
    )
    if not rows:
        return None
    said = {
        "ready": "waits for the person's Send",
        "sending": "is being sent",
        "held": "waits for the person's Send",
        "dropped": "wasn't sent: the person chose not to",
    }
    lines = []
    for row in reversed(rows):
        state = (
            f"was sent {clock.local(row['sent'])}"
            if row["state"] == "sent"
            else f"couldn't be sent: {row['note']}"
            if row["state"] == "failed"
            else said[row["state"]]
        )
        lines.append(f'- To {row["to_name"]}, "{row["subject"] or row["text"][:60]}": {state}')
    return "Messages you wrote in this chat:\n" + "\n".join(lines)
