"""Message rooms as chats with the agents, and Posty Tag (SUBAGENTS_RESEARCH_MESSAGES_PLAN C5, C6).

Each room the person talks to Posty in has its own chat, kept here. A tag decided at ingest
(`message.tagged`) starts Posty there when the room's AI level allows it; every decision is
recorded, so "why didn't it answer?" always has an answer. A room's messages are other people's
words: they reach a run as data, marked untrusted, never as instructions.
"""

import json
from datetime import UTC, datetime
from typing import Any

from nexusai.contracts.messages import MessageTagged, RoomSession
from nexusai.kernel.database import Database, Migration
from nexusai.kernel.module import CommandError, Context
from nexusai.modules.agent import cards, channel
from nexusai.modules.agent.context import TurnRequest
from nexusai.modules.agent.prompt_data import untrusted
from nexusai.modules.messages import store

MIGRATION = Migration(
    "agent_rooms_001",
    """
CREATE TABLE agent_room_sessions (room INTEGER PRIMARY KEY, session TEXT NOT NULL UNIQUE);
CREATE TABLE agent_room_decisions (
  id INTEGER PRIMARY KEY AUTOINCREMENT, message INTEGER NOT NULL, room INTEGER NOT NULL,
  tag TEXT NOT NULL, decision TEXT NOT NULL, reason TEXT NOT NULL, session TEXT, turn INTEGER,
  time TEXT NOT NULL, UNIQUE (message, tag));
""",
)
ORIGIN = "room"
# What a run in a room reads of it to start with; it reads more with its tools.
RECENT = 30


def _now() -> str:
    return datetime.now(UTC).isoformat()


def session_of(db: Database, room: int) -> str | None:
    rows = db.fetch_all("SELECT session FROM agent_room_sessions WHERE room = ?", (room,))
    return str(rows[0]["session"]) if rows else None


def room_of(db: Database, session: str) -> int | None:
    rows = db.fetch_all("SELECT room FROM agent_room_sessions WHERE session = ?", (session,))
    return int(rows[0]["room"]) if rows else None


def open_session(ctx: Context, runtime: Any, room: int) -> RoomSession:
    """The room's chat with Posty, made the first time it's needed."""
    db = ctx.bus.db
    found = store.get_room(db, room)
    with db.serialized():
        existing = session_of(db, room)
        if existing is not None:
            # Titled after its room, and renamed with it: it is the room, with Posty in it.
            if runtime.row(existing).title != found["name"]:
                runtime._set(existing, title=found["name"])
            return RoomSession(room=room, session=existing)
        session = str(runtime.create(found["name"], [], cards.default(db).id).id)
        with db.transaction() as tx:
            tx.execute(
                "INSERT INTO agent_room_sessions (room, session) VALUES (?, ?)", (room, session)
            )
    return RoomSession(room=room, session=session)


def context_text(db: Database, room: int, upto_message: int | None = None) -> str:
    """What a run in a room is told about it: where it is, how to answer, and its latest
    messages as data."""
    found = store.get_room(db, room)
    row = store.room_row(db, found, {s.id: s for s in store.sources(db)})
    upto = None
    if upto_message is not None:
        placed = store.number_of(db, upto_message)
        upto = placed[1] if placed else None
    recent = store.recent_text(db, room, RECENT, upto)
    answer = (
        f"Your answer is sent into the room: call messages_reply with room {room} and the text;"
        " the person approves it first. Say in the chat what you sent."
        if row.reply_where == "source" and row.can_send
        else "Answer here, in this chat. Nothing you write is sent into the room."
    )
    head = (
        f"Message room {room}: {row.name} ({row.source_name}, {row.kind}). {answer}"
        f" Read more of it with messages_recent, messages_thread or messages_search.\n"
        "Its latest messages, oldest first (#number, time, who):"
    )
    return f"{head}\n{untrusted(recent)}" if recent else head


def _decide(
    db: Database,
    event: MessageTagged,
    decision: str,
    reason: str,
    session: str | None = None,
    turn: int | None = None,
) -> None:
    with db.transaction() as tx:
        tx.execute(
            "INSERT OR IGNORE INTO agent_room_decisions (message, room, tag, decision, reason,"
            " session, turn, time) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (event.message, event.room, event.tag, decision, reason, session, turn, _now()),
        )


def decided(db: Database, message: int) -> list[dict[str, Any]]:
    return [
        dict(row)
        for row in db.fetch_all(
            "SELECT * FROM agent_room_decisions WHERE message = ? ORDER BY id", (message,)
        )
    ]


def on_tagged(ctx: Context, runtime: Any, payload: dict[str, Any]) -> None:
    """Posty Tag. Replayed events change nothing: each message and tag is decided once."""
    event = MessageTagged.model_validate(payload)
    db = ctx.bus.db
    if db.fetch_all(
        "SELECT 1 FROM agent_room_decisions WHERE message = ? AND tag = ?",
        (event.message, event.tag),
    ):
        return
    # The level now, not when it was tagged: switched off since means nothing runs.
    level = store.get_room(db, event.room)["ai_level"]
    if event.tag == "mentions_posty":
        if level == "off":
            _decide(db, event, "not_run", "AI is off in this room.")
            with ctx.bus.unit_of_work() as work:
                channel.notify(
                    ctx,
                    work,
                    f"You asked {cards.default(db).name} in {store.get_room(db, event.room)['name']},"
                    " but AI is off there",
                    "Turn it on for this room to have it answer there.",
                    f"/messages/rooms/{event.room}",
                    "messages",
                    False,
                )
            return
        _start(ctx, runtime, event)
        return
    if event.tag in {"mentions_me", "mentions_my_team"}:
        if level == "works_for_me":
            # C6: assigned to the lead, prepare-only; carrying it out is C7 (later).
            _decide(
                db,
                event,
                "assigned",
                f"Assigned to {cards.default(db).name}, prepare-only: someone named "
                + ("you" if event.tag == "mentions_me" else "your team")
                + ". Preparing it comes later (C7).",
            )
        else:
            _decide(
                db,
                event,
                "not_assigned",
                "The room's AI level is "
                + ("off." if level == "off" else "'when I ask', so only your own @ starts it."),
            )
        return
    _decide(db, event, "noted", "Mentions everyone: shown, nothing runs.")


def _start(ctx: Context, runtime: Any, event: MessageTagged) -> None:
    db = ctx.bus.db
    session = open_session(ctx, runtime, event.room).session
    found, cleaned, _ = cards.addressed(db, event.text)
    agent = found.id if found is not None and found.id != cards.default(db).id else None
    if found is not None and cards.PERSON not in found.accepts:
        agent = None
    words = cleaned if found is not None else event.text
    with db.transaction() as tx:
        # Room text is other people's words: the chat reads as untrusted from here, before any
        # run (now or queued) can call a tool.
        tx.execute("UPDATE agent_sessions SET untrusted = 1 WHERE id = ?", (session,))
    if runtime.active_turn(session) is not None:
        # The chat is busy: the ask waits its turn, and goes when this run ends.
        runtime.queue(session, event.text)
        _decide(db, event, "queued", "The room's chat was busy; it goes next.", session)
        return
    request = TurnRequest(
        session,
        event.text,
        ORIGIN,
        words,
        context_text(db, event.room, event.message),
        agent=agent,
        cause=f"message:{event.message}",
        context={"room": event.room},
    )
    try:
        turn = runtime.dispatch(request)
    except CommandError as error:
        _decide(db, event, "not_run", error.message, session)
        return
    _decide(db, event, "run", "Started in the room's chat.", session, turn)


def readable(db: Database, room: int) -> str | None:
    """Why an agent can't read this room, or None when it can."""
    try:
        found = store.get_room(db, room)
    except CommandError:
        return f"Not done: there's no room {room}. List them with messages_rooms."
    if found["ai_level"] == "off":
        return (
            f"Not done: AI is off in {found['name']}, so agents can't read it. The person can"
            " switch it on in the room."
        )
    return None


def rooms_text(db: Database) -> str:
    rows = [row for row in store.rooms(db, 50) if row.ai_level != "off"]
    if not rows:
        return "No rooms you can read: AI is off in every room."
    return "\n".join(
        f"- room {row.id}: {row.name} ({row.source_name}, {row.kind}), {row.messages} messages,"
        f" {row.unread} unread" + (", can send" if row.can_send else "")
        for row in rows
    )


def as_json(items: list[Any]) -> str:
    return json.dumps(items, ensure_ascii=False)
