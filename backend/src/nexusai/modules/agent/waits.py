"""What a run can wait for besides a time: a mail or a room message, looked for with no model.
Mail routines and one-time waits match here, so both mean the same by "from Ravi"."""

from typing import Any

from nexusai.contracts.agent import WaitFor
from nexusai.contracts.mail import MailMe
from nexusai.kernel.database import Database
from nexusai.kernel.module import CommandError, Context
from nexusai.modules.agent import cards
from nexusai.modules.agent.prompt_data import untrusted
from nexusai.modules.mail import mentions
from nexusai.modules.messages import store

MAIL_EVENTS = ("mail.received", "mail.urgent")
# How much of the room before the message comes with it.
BEFORE = 5


def _words(text: str) -> list[str]:
    return [word for word in text.casefold().replace(",", " ").split() if word]


def mail_matches(db: Any, trigger: Any, payload: dict[str, Any], me: MailMe | None = None) -> bool:
    """Whether the email that set the event off is what the trigger asks for: that message when
    the event names it, else its thread's newest. No model: the words are looked for as given. A
    trigger that names nothing matches everything, as before."""
    wanted = {
        key: str(trigger[key] or "").strip()
        for key in ("match_from", "match_subject", "match_words")
    }
    keys = trigger.keys() if hasattr(trigger, "keys") else trigger
    about_me = bool(trigger["match_me"]) if "match_me" in keys else False
    if not any(wanted.values()) and not about_me:
        return True
    message, thread = payload.get("message_id"), payload.get("thread_id")
    columns = "SELECT from_addr, from_name, subject, clean_text FROM messages"
    if isinstance(message, int):
        rows = db.fetch_all(f"{columns} WHERE id = ?", (message,))  # noqa: S608
    elif isinstance(thread, int):
        rows = db.fetch_all(
            f"{columns} WHERE thread_id = ? ORDER BY date DESC, id DESC LIMIT 1",  # noqa: S608
            (thread,),
        )
    else:
        return False
    if not rows:
        return False
    mail = rows[0]
    sender = f"{mail['from_addr']} {mail['from_name']}".casefold()
    subject = str(mail["subject"]).casefold()
    body = f"{subject} {mail['clean_text']}".casefold()
    if wanted["match_from"] and not any(word in sender for word in _words(wanted["match_from"])):
        return False
    if wanted["match_subject"] and not all(
        word in subject for word in _words(wanted["match_subject"])
    ):
        return False
    if wanted["match_words"] and not any(word in body for word in _words(wanted["match_words"])):
        return False
    if about_me:
        # Their own names in the email's own words (not quoted mail or a signature). With no
        # names set, nothing is about them yet.
        if me is None:
            return False
        return bool(mentions.named_in(str(mail["clean_text"]), str(mail["from_addr"]), me))
    return True


def check(db: Database, wait: WaitFor) -> WaitFor:
    """What can't be waited for is refused in words, before anything is saved."""
    wait = wait.model_copy(
        update={key: getattr(wait, key).strip() for key in ("sender", "words", "subject", "folder")}
    )
    if wait.on == "file":
        if wait.model_dump(exclude_defaults=True).keys() - {"on", "words", "folder"}:
            raise CommandError(
                "wakeup.wait", "A file is matched by its folder and words in its name.", 422
            )
        if not (wait.folder or wait.words):
            raise CommandError("wakeup.wait", "Say which folder the file comes in.", 422)
        return wait
    if wait.on == "you":
        return WaitFor(on="you")
    if wait.on == "mail":
        if wait.room is not None or wait.answer_to is not None:
            raise CommandError("wakeup.wait", "A room goes with a message, not with a mail.", 422)
        if not (wait.sender or wait.words or wait.subject or wait.mentions_me or wait.urgent):
            raise CommandError(
                "wakeup.wait", "Say which mail: who it's from, its subject or words in it.", 422
            )
        return wait
    if wait.subject or wait.mentions_me or wait.urgent:
        raise CommandError(
            "wakeup.wait",
            "A room message is matched by its room, who wrote it, its words or what it answers."
            " Being mentioned is a setting of the room.",
            422,
        )
    if wait.room is None:
        raise CommandError("wakeup.wait", "Say which room. messages_rooms lists them.", 422)
    room = store.get_room(db, wait.room)
    if not posty_on(db, room):
        raise CommandError(
            "wakeup.room_off",
            f"{cards.name(db, 'session')} is off in {room['name']}, so nothing there can wake it."
            " The person can switch it on in the room.",
            409,
        )
    if wait.answer_to is not None and not db.fetch_all(
        "SELECT 1 FROM chat_messages WHERE id = ? AND room = ?", (wait.answer_to, wait.room)
    ):
        raise CommandError("wakeup.wait", "That message isn't in that room.", 422)
    return wait


def posty_on(db: Database, room: Any) -> bool:
    """Whether the room lets anything there start Posty: its own rules, or its AI level."""
    rules = store.rules_of(db, room)
    if rules is not None:
        return rules.on_posty or rules.on_me
    return bool(room["ai_level"] != "off")


def describe(db: Database, wait: WaitFor) -> str:
    """ "Mail from Ravi", "An answer in plm-core"."""
    if wait.on == "mail":
        said = "Urgent mail" if wait.urgent else "Mail"
        said += f" from {wait.sender}" if wait.sender else ""
        said += " that mentions you" if wait.mentions_me else ""
        said += f" about {wait.subject}" if wait.subject else ""
    elif wait.on == "you":
        said = "Your OK"
    elif wait.on == "file":
        said = "A file" + (f" in {wait.folder}" if wait.folder else "")
    else:
        rows = db.fetch_all("SELECT name FROM chat_rooms WHERE id = ?", (wait.room,))
        said = "An answer" if wait.answer_to is not None else "A message"
        said += f" from {wait.sender}" if wait.sender else ""
        said += f" in {rows[0]['name']}" if rows else " in a room that's gone"
    return said + (f" with {wait.words}" if wait.words else "")


def mail_waited_for(
    db: Database, wait: WaitFor, event: str, payload: dict[str, Any], me: MailMe | None
) -> bool:
    if wait.on != "mail" or event != MAIL_EVENTS[wait.urgent]:
        return False
    return mail_matches(
        db,
        {
            "match_from": wait.sender,
            "match_subject": wait.subject,
            "match_words": wait.words,
            "match_me": wait.mentions_me,
        },
        payload,
        me,
    )


def mail_may_be_it(
    db: Database, wait: WaitFor, event: str, payload: dict[str, Any], me: MailMe | None
) -> bool:
    """For a task's step, which waits on when it wasn't the one: rather a look too many than a mail
    missed. Any mail from who it's from; with nobody named, any of the wordings, wherever they are.
    "Penetration test results" as the subject missed "Pen test: result" (2026-12-27)."""
    if wait.sender:
        tries = [wait.model_copy(update={"subject": "", "words": ""})]
    else:
        named = [part.strip() for part in wait.subject.split(",") if part.strip()]
        tries = [wait.model_copy(update={"subject": part, "words": ""}) for part in named]
        if wait.words or not named:
            tries.append(wait.model_copy(update={"subject": ""}))
    return any(mail_waited_for(db, one, event, payload, me) for one in tries)


def message_waited_for(db: Database, wait: WaitFor, message: Any) -> bool:
    if wait.on != "message" or wait.room != message["room"]:
        return False
    if not posty_on(db, store.get_room(db, message["room"])):
        return False
    sender = f"{message['sender_name']} {message['sender_id']}".casefold()
    if wait.sender and not any(word in sender for word in _words(wait.sender)):
        return False
    text = str(message["text"]).casefold()
    if wait.words and not any(word in text for word in _words(wait.words)):
        return False
    if wait.answer_to is not None:
        asked = db.fetch_all(
            "SELECT source_message_id AS id FROM chat_messages WHERE id = ?", (wait.answer_to,)
        )
        return bool(asked) and asked[0]["id"] in (message["reply_to"], message["thread_root"])
    return True


def arrived_text(ctx: Context, arrived: dict[str, Any]) -> str:
    """What came, as data for the run it set off."""
    from nexusai.modules.agent import mail_agent

    db = ctx.bus.db
    if "thread" in arrived:
        agent = ctx.config.agent
        subject, _, text = mail_agent._thread_text(
            ctx, arrived["thread"], agent.max_recent_thread_messages, agent.max_thread_chars
        )
        if not text:
            return "The mail it waited for came, and is no longer there."
        return "This came:\n" + untrusted(
            f"Conversation {arrived['thread']}\nSubject: {subject}\n\n{text}"
        )
    placed = store.number_of(db, arrived["message"])
    if placed is None:
        return "The message it waited for came, and is no longer there."
    room = store.get_room(db, placed[0])
    if not posty_on(db, room):
        return (
            f"The message it waited for came. {cards.name(db, 'session')} was switched off in"
            " that room since."
        )
    lines = "\n".join(store.line(m) for m in store.around(db, placed[0], placed[1], BEFORE, 0))
    return (
        f"Message #{placed[1]} came in room {placed[0]}, the last of these (#number, time, who):\n"
        + untrusted(f"{room['name']}\n{lines}")
    )
