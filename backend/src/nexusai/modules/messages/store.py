"""The messages store: one repository, one transaction per batch, events saved with the change
(SUBAGENTS_RESEARCH_MESSAGES_PLAN C3). Ids are namespaced by source; what a source sends that
isn't modelled is kept in `meta`."""

import json
import secrets
import uuid
from collections import defaultdict
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

from nexusai.contracts.messages import (
    FoundMessage,
    Held,
    IngestBatch,
    IngestMessage,
    IngestResult,
    MessagePerson,
    MessageSource,
    MessageSummary,
    MessageTagged,
    OutgoingMessage,
    PersonRef,
    Reaction,
    Reply,
    RoomPostyRules,
    RoomRow,
    RoomView,
    ShownMessage,
    Tag,
)
from nexusai.contracts.notifications import NotificationRequested
from nexusai.kernel.database import Database, Migration
from nexusai.kernel.module import CommandError, Context
from nexusai.modules.mail import mentions
from nexusai.modules.messages import echoes
from nexusai.modules.messages import tags as tagging

MIGRATION = Migration(
    "chat_messages_001",
    """
CREATE TABLE chat_sources (
  id TEXT PRIMARY KEY, manifest TEXT NOT NULL, updated TEXT NOT NULL);
CREATE TABLE chat_rooms (
  id INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT NOT NULL, source_room_id TEXT NOT NULL,
  name TEXT NOT NULL, kind TEXT NOT NULL, topic TEXT NOT NULL DEFAULT '',
  members TEXT NOT NULL DEFAULT '[]', muted INTEGER NOT NULL DEFAULT 0,
  archived INTEGER NOT NULL DEFAULT 0, meta TEXT NOT NULL DEFAULT '{}',
  pinned INTEGER NOT NULL DEFAULT 0, ai_level TEXT NOT NULL DEFAULT 'off', reply_where TEXT,
  last_at TEXT, created TEXT NOT NULL, UNIQUE (source, source_room_id));
CREATE TABLE chat_people (
  source TEXT NOT NULL, source_person_id TEXT NOT NULL, display_name TEXT NOT NULL DEFAULT '',
  handle TEXT NOT NULL DEFAULT '', email TEXT NOT NULL DEFAULT '', phone TEXT NOT NULL DEFAULT '',
  department TEXT NOT NULL DEFAULT '', title TEXT NOT NULL DEFAULT '',
  is_bot INTEGER NOT NULL DEFAULT 0, meta TEXT NOT NULL DEFAULT '{}',
  PRIMARY KEY (source, source_person_id));
CREATE TABLE chat_messages (
  id INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT NOT NULL, source_message_id TEXT NOT NULL,
  room INTEGER NOT NULL, client_id TEXT, version TEXT NOT NULL,
  sender_id TEXT NOT NULL, sender_name TEXT NOT NULL DEFAULT '', from_me INTEGER NOT NULL,
  sent_at TEXT NOT NULL, edited_at TEXT, deleted_at TEXT, received_at TEXT NOT NULL,
  text TEXT NOT NULL DEFAULT '', raw TEXT NOT NULL DEFAULT '', format TEXT NOT NULL,
  language TEXT NOT NULL DEFAULT '', kind TEXT NOT NULL, system_event TEXT,
  reply_to TEXT, thread_root TEXT, quoted TEXT, forwarded TEXT, pinned INTEGER NOT NULL DEFAULT 0,
  mentions_all INTEGER NOT NULL DEFAULT 0, mentioned_groups TEXT NOT NULL DEFAULT '[]',
  attachments TEXT NOT NULL DEFAULT '[]', reactions TEXT NOT NULL DEFAULT '[]',
  read_by_count INTEGER, read_by_me INTEGER, links TEXT NOT NULL DEFAULT '[]', poll TEXT,
  meta TEXT NOT NULL DEFAULT '{}', tags TEXT NOT NULL DEFAULT '[]',
  seen INTEGER NOT NULL DEFAULT 0, UNIQUE (source, source_message_id));
CREATE INDEX chat_messages_room_order ON chat_messages (room, sent_at, source_message_id);
CREATE INDEX chat_messages_unseen ON chat_messages (room, seen);
CREATE TABLE chat_versions (
  id INTEGER PRIMARY KEY AUTOINCREMENT, message INTEGER NOT NULL, version TEXT NOT NULL,
  text TEXT NOT NULL, edited_at TEXT, time TEXT NOT NULL);
CREATE INDEX chat_versions_message ON chat_versions (message);
CREATE TABLE chat_mentions (
  message INTEGER NOT NULL, source TEXT NOT NULL, person TEXT NOT NULL);
CREATE INDEX chat_mentions_message ON chat_mentions (message);
CREATE TABLE chat_ingest_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT, time TEXT NOT NULL, source TEXT NOT NULL,
  batch TEXT NOT NULL, origin TEXT NOT NULL, added INTEGER NOT NULL DEFAULT 0,
  updated INTEGER NOT NULL DEFAULT 0, unchanged INTEGER NOT NULL DEFAULT 0,
  deleted INTEGER NOT NULL DEFAULT 0, error TEXT);
CREATE TABLE chat_outbox (
  id TEXT PRIMARY KEY, source TEXT NOT NULL, room INTEGER NOT NULL, text TEXT NOT NULL,
  reply_to TEXT, created TEXT NOT NULL, status TEXT NOT NULL, message INTEGER);
""",
)
SOURCE = "messages"
# Tags that set something off, saved as events; from_me only marks the message.
EVENT_TAGS: tuple[Tag, ...] = (
    "mentions_posty",
    "mentions_me",
    "to_me",
    "mentions_my_team",
    "mentions_all",
)
# Shown to the person with a marker on the room.
ROOM_RULES_MIGRATION = Migration(
    "chat_room_posty_001",
    """
ALTER TABLE chat_rooms ADD COLUMN posty_rules TEXT;
UPDATE chat_rooms
SET posty_rules = '{"on_posty":true,"on_me":false,"direct_mode":"auto","behalf_mode":"plan"}'
WHERE source IN (SELECT id FROM chat_sources WHERE json_extract(manifest, '$.settings.matrix') = 1);
""",
)


# Rooms that kept the first built-in rules weren't a choice: they follow the source's defaults.
ROOM_DEFAULTS_MIGRATION = Migration(
    "chat_room_posty_002",
    """
UPDATE chat_rooms SET posty_rules = NULL
WHERE json_extract(posty_rules, '$.on_posty') = 1 AND json_extract(posty_rules, '$.on_me') = 0
  AND json_extract(posty_rules, '$.direct_mode') = 'auto'
  AND json_extract(posty_rules, '$.behalf_mode') = 'plan';
""",
)


# When the server took a send: its echo is due from then (matrix.CONFIRM_WITHIN).
OUTBOX_WAIT_MIGRATION = Migration(
    "chat_outbox_wait_001", "ALTER TABLE chat_outbox ADD COLUMN waiting_since TEXT;"
)


# What recognises a returning send (echoes.py): the id the messenger gave it, and when it was
# last tried.
OUTBOX_ECHO_MIGRATION = Migration(
    "chat_outbox_echo_001",
    """
ALTER TABLE chat_outbox ADD COLUMN sent_id TEXT;
ALTER TABLE chat_outbox ADD COLUMN tried TEXT;
UPDATE chat_outbox SET tried = COALESCE(waiting_since, created);
""",
)
# When each source was first connected. Its own table: it outlasts a source switched off and on.
# Sources from before this are long connected.
CONNECTED_MIGRATION = Migration(
    "chat_connected_001",
    """
CREATE TABLE chat_connected (source TEXT PRIMARY KEY, at TEXT NOT NULL);
INSERT INTO chat_connected (source, at)
  SELECT id, '' FROM chat_sources UNION SELECT source, '' FROM chat_rooms;
""",
)


def _rules_sql(old: str) -> str:
    """An old on/off-and-mode rule set (a JSON column or path) as Off, Ask or Auto."""

    def was(name: str, otherwise: str) -> str:
        return f"COALESCE(json_extract({old}, '$.{name}'), {otherwise})"

    me, posty = was("on_me", "0"), was("on_posty", "1")
    alone, behalf = was("direct_mode", "'auto'"), was("behalf_mode", "'plan'")
    return f"""json_object(
      'messaged', CASE WHEN {me} THEN CASE WHEN {behalf} = 'auto' THEN 'auto' ELSE 'ask' END
        ELSE 'off' END,
      'tagged', CASE WHEN {me} AND {behalf} = 'auto' THEN 'auto' WHEN {me} OR {posty} THEN 'ask'
        ELSE 'off' END,
      'posty', CASE WHEN NOT {posty} THEN 'off' WHEN {alone} IN ('confirm', 'plan') THEN 'ask'
        ELSE 'auto' END)"""


_SAVED_DEFAULTS = "json_extract(manifest, '$.settings.posty_defaults')"


_NEW_DEFAULTS = RoomPostyRules().model_dump_json()


# The "send answers to rooms" switch is gone: where it was off, Auto becomes Ask, so nothing starts
# sending by itself.
_SWITCH_GONE = f"""
UPDATE chat_rooms SET posty_rules = replace(coalesce(posty_rules,
  (SELECT {_SAVED_DEFAULTS} FROM chat_sources WHERE id = chat_rooms.source), '{_NEW_DEFAULTS}'),
  '"auto"', '"ask"')
WHERE (posty_rules IS NOT NULL OR reply_where IS NOT NULL) AND coalesce(reply_where,
  (SELECT json_extract(manifest, '$.reply_where') FROM chat_sources WHERE id = chat_rooms.source),
  'nexusai') = 'nexusai';
UPDATE chat_sources SET manifest = json_set(manifest, '$.settings.posty_defaults', json(replace(
  coalesce({_SAVED_DEFAULTS}, '{_NEW_DEFAULTS}'), '"auto"', '"ask"')))
WHERE coalesce(json_extract(manifest, '$.reply_where'), 'nexusai') = 'nexusai';
"""  # noqa: S608


# Off, Ask or Auto in place of two switches, two modes and the older AI level (2027-01-02). A chat
# that had everything off stays off. What the person sent with Reply is theirs, not Posty's.
REPLY_RULES_MIGRATION = Migration(
    "chat_reply_rules_001",
    f"""
ALTER TABLE chat_outbox ADD COLUMN by_person INTEGER NOT NULL DEFAULT 0;
ALTER TABLE chat_outbox ADD COLUMN forwarded_from TEXT;
UPDATE chat_rooms SET posty_rules = {_rules_sql("posty_rules")} WHERE posty_rules IS NOT NULL;
UPDATE chat_rooms SET posty_rules = CASE ai_level
  WHEN 'off' THEN '{{"messaged":"off","tagged":"off","posty":"off"}}'
  WHEN 'when_i_ask' THEN '{{"messaged":"off","tagged":"off","posty":"auto"}}' END
WHERE posty_rules IS NULL AND source NOT IN
  (SELECT id FROM chat_sources WHERE json_extract(manifest, '$.settings.matrix') = 1);
UPDATE chat_sources SET manifest = json_set(
  manifest, '$.settings.posty_defaults', json({_rules_sql(_SAVED_DEFAULTS)}))
WHERE json_extract(manifest, '$.settings.posty_defaults') IS NOT NULL;
{_SWITCH_GONE}""",  # noqa: S608
)


def defaults_of(manifest: MessageSource | None) -> RoomPostyRules:
    """The one place a messenger's room defaults live: its source's settings."""
    saved = manifest.settings.get("posty_defaults", {}) if manifest is not None else {}
    return RoomPostyRules.model_validate(saved)


def rules_of(db: Database, room: Any, manifest: MessageSource | None = None) -> RoomPostyRules:
    """A room's own rules if it chose them, else its messenger's defaults."""
    if room["posty_rules"]:
        return RoomPostyRules.model_validate_json(room["posty_rules"])
    return defaults_of(manifest or source_of(db, room["source"]))


def level_for(rules: RoomPostyRules, kind: str, tag: str) -> Reply:
    """What Posty does for one tag in a chat of this kind."""
    if tag == "mentions_posty":
        return rules.posty
    if kind == "direct":
        return rules.messaged if tag in ("mentions_me", "to_me") else "off"
    return rules.tagged if tag == "mentions_me" else "off"


def is_off(rules: RoomPostyRules, kind: str) -> bool:
    """Everything that applies to this kind of chat is off: Posty leaves it alone."""
    theirs = rules.messaged if kind == "direct" else rules.tagged
    return theirs == "off" and rules.posty == "off"


def off_rooms(db: Database) -> set[int]:
    """The chats work that starts by itself can't read."""
    found = {s.id: s for s in sources(db)}
    return {
        int(room["id"])
        for room in db.fetch_all("SELECT id, kind, source, posty_rules FROM chat_rooms")
        if is_off(rules_of(db, room, found.get(room["source"])), room["kind"])
    }


MARKED = ("mentions_posty", "mentions_me", "mentions_my_team", "mentions_all")


def _now() -> str:
    return datetime.now(UTC).isoformat()


def utc(value: str, field: str) -> str:
    """Times sort as text, so every one is stored as UTC ISO."""
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise CommandError("messages.bad_time", f"{field} isn't a time: {value!r}", 422) from error
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC).isoformat()


# Sources


def save_source(ctx: Context, source: MessageSource) -> None:
    with ctx.bus.unit_of_work() as work:
        work.tx.execute(
            "INSERT INTO chat_sources (id, manifest, updated) VALUES (?, ?, ?)"
            " ON CONFLICT(id) DO UPDATE SET manifest = excluded.manifest,"
            " updated = excluded.updated",
            (source.id, source.model_dump_json(), _now()),
        )
        work.tx.execute(
            "INSERT OR IGNORE INTO chat_connected (source, at) VALUES (?, ?)", (source.id, _now())
        )
        work.emit("messages.changed", {"source": source.id}, source=SOURCE, trace_id=ctx.trace_id)


def remove_source(ctx: Context, source: str) -> None:
    """Takes a source away (its plugin was turned off or removed): its rooms and messages stay to
    read, but nothing new comes in or goes out until it's back."""
    with ctx.bus.unit_of_work() as work:
        work.tx.execute("DELETE FROM chat_sources WHERE id = ?", (source,))
        work.emit("messages.changed", {"source": source}, source=SOURCE, trace_id=ctx.trace_id)


def forget_source(ctx: Context, source: str) -> None:
    """The source and everything that came from it, gone in one transaction."""
    with ctx.bus.unit_of_work() as work:
        tx = work.tx
        tx.execute(
            "DELETE FROM chat_versions WHERE message IN"
            " (SELECT id FROM chat_messages WHERE source = ?)",
            (source,),
        )
        tx.execute("DELETE FROM chat_mentions WHERE source = ?", (source,))
        for table in (
            "chat_messages",
            "chat_outbox",
            "chat_rooms",
            "chat_people",
            "chat_ingest_log",
            "chat_connected",
        ):
            tx.execute(f"DELETE FROM {table} WHERE source = ?", (source,))  # noqa: S608
        tx.execute("DELETE FROM chat_sources WHERE id = ?", (source,))
        work.emit("messages.changed", {"source": source}, source=SOURCE, trace_id=ctx.trace_id)


def sources(db: Database) -> list[MessageSource]:
    return [
        MessageSource.model_validate_json(row["manifest"])
        for row in db.fetch_all("SELECT manifest FROM chat_sources ORDER BY id")
    ]


def source_of(db: Database, source: str) -> MessageSource | None:
    rows = db.fetch_all("SELECT manifest FROM chat_sources WHERE id = ?", (source,))
    return MessageSource.model_validate_json(rows[0]["manifest"]) if rows else None


def _agent_handles(db: Database) -> set[str]:
    from nexusai.modules.agent import cards

    return {card.handle.casefold() for card in cards.all_cards(db).values() if card.enabled}


# Ingest


def too_old(ctx: Context, sent_at: str) -> bool:
    """Sent too long ago to start Posty or notify anyone (WAKEUPS_AND_TODOS_PLAN §6)."""
    limit = timedelta(hours=ctx.config.messages.wake_within_hours)
    return bool(sent_at) and sent_at < (datetime.now(UTC) - limit).isoformat()


def check(
    db: Database, batch: IngestBatch
) -> tuple[MessageSource, dict[str, tuple[str, str | None, str | None]]]:
    """What's checked before anything is written, so a bad batch changes nothing: its source is
    known and its times read. A file of several batches is checked whole first."""
    source = source_of(db, batch.source)
    if source is None:
        raise CommandError(
            "messages.unknown_source",
            f"No message source is called {batch.source}. Install its plugin first.",
            422,
        )
    times = {
        message.source_message_id: (
            utc(message.sent_at, "sent_at"),
            utc(message.edited_at, "edited_at") if message.edited_at else None,
            utc(message.deleted_at, "deleted_at") if message.deleted_at else None,
        )
        for message in batch.messages
    }
    return source, times


def ingest(ctx: Context, batch: IngestBatch, origin: str) -> IngestResult:
    """Stores a batch: the same message again is nothing, a new version updates it and keeps the
    old text, a delete marks it. Tags and their events are saved with it, in one transaction."""
    db = ctx.bus.db
    source, times = check(db, batch)
    person = tagging.who(source, mentions.load(ctx.config.home))
    handles = _agent_handles(db)
    batch_id = batch.batch_id or uuid.uuid4().hex
    counts = {"added": 0, "updated": 0, "unchanged": 0, "deleted": 0, "tagged": 0}
    received = _now()
    touched: dict[int, int] = defaultdict(int)
    tagged: list[MessageTagged] = []
    # New from other people and recent enough to start something, by room.
    fresh_in: dict[int, list[int]] = defaultdict(list)

    def held(sent_at: str) -> Held | None:
        """Why this message is only stored and tagged. A first import is what the source says is
        one, and anything sent before the source was connected, however it arrives."""
        if batch.first_import or sent_at < connected:
            return "first_import"
        return "old" if too_old(ctx, sent_at) else None

    with db.serialized(), ctx.bus.unit_of_work() as work:
        tx = work.tx
        row = tx.execute(
            "SELECT at FROM chat_connected WHERE source = ?", (batch.source,)
        ).fetchone()
        connected = row["at"] if row else ""
        for one in batch.people:
            tx.execute(
                "INSERT INTO chat_people (source, source_person_id, display_name, handle, email,"
                " phone, department, title, is_bot, meta) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
                " ON CONFLICT(source, source_person_id) DO UPDATE SET"
                " display_name = excluded.display_name, handle = excluded.handle,"
                " email = excluded.email, phone = excluded.phone,"
                " department = excluded.department, title = excluded.title,"
                " is_bot = excluded.is_bot, meta = excluded.meta",
                (
                    batch.source,
                    one.source_person_id,
                    one.display_name,
                    one.handle,
                    one.email,
                    one.phone,
                    one.department,
                    one.title,
                    int(one.is_bot),
                    json.dumps(one.meta),
                ),
            )
        for room in batch.rooms:
            tx.execute(
                "INSERT INTO chat_rooms (source, source_room_id, name, kind, topic, members,"
                " muted, archived, meta, ai_level, created)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
                " ON CONFLICT(source, source_room_id) DO UPDATE SET name = excluded.name,"
                " kind = excluded.kind, topic = excluded.topic, members = excluded.members,"
                " muted = excluded.muted, archived = excluded.archived, meta = excluded.meta",
                (
                    batch.source,
                    room.source_room_id,
                    room.name or room.source_room_id,
                    room.kind,
                    room.topic,
                    json.dumps([ref.model_dump() for ref in room.members]),
                    int(room.muted),
                    int(room.archived),
                    json.dumps(room.meta),
                    # A chat with the person's own bot is where they talk to it.
                    "when_i_ask" if room.kind == "bot" else "off",
                    received,
                ),
            )
        for message in batch.messages:
            sent_at, edited_at, deleted_at = times[message.source_message_id]
            room_row = _room_for(tx, batch.source, message.source_room_id, received)
            existing = tx.execute(
                "SELECT * FROM chat_messages WHERE source = ? AND source_message_id = ?",
                (batch.source, message.source_message_id),
            ).fetchone()
            # Before any tag: what NexusAI sent is its own, even under another sender.
            own = echoes.own_send(
                tx,
                batch.source,
                room_row["id"],
                message,
                sent_at,
                tagging.from_person(message, person),
            )
            found = tagging.tags_for(
                message,
                room_row["kind"],
                person,
                handles,
                own is not None and not _typed(tx, own),
                _answers(tx, batch.source, message.reply_to),
            )
            if existing is None:
                identifier = _insert(
                    tx, batch.source, room_row["id"], message, found, received, times
                )
                counts["added"] += 1
                touched[room_row["id"]] += 1
                if (
                    "from_me" not in found
                    and message.kind != "system"
                    and not deleted_at
                    and held(sent_at) is None
                ):
                    fresh_in[room_row["id"]].append(identifier)
                tagged += _events(
                    identifier, room_row, batch.source, message, found, sent_at, held(sent_at)
                )
            elif deleted_at and not existing["deleted_at"]:
                tx.execute(
                    # Read or not stays as it was: a deletion is never news to read.
                    "UPDATE chat_messages SET deleted_at = ? WHERE id = ?",
                    (deleted_at, existing["id"]),
                )
                counts["deleted"] += 1
                touched[room_row["id"]] += 1
            elif (
                message.version != existing["version"]
                and not existing["deleted_at"]
                and not (edited_at and existing["edited_at"] and edited_at < existing["edited_at"])
            ):
                # (An edit older than the stored one, arriving late, counts as unchanged below.)
                tx.execute(
                    "INSERT INTO chat_versions (message, version, text, edited_at, time)"
                    " VALUES (?, ?, ?, ?, ?)",
                    (
                        existing["id"],
                        existing["version"],
                        existing["text"],
                        existing["edited_at"],
                        received,
                    ),
                )
                before = set(json.loads(existing["tags"]))
                tx.execute(
                    "UPDATE chat_messages SET version = ?, text = ?, raw = ?, edited_at = ?,"
                    " reactions = ?, attachments = ?, links = ?, poll = ?, meta = ?, tags = ?,"
                    " read_by_count = ?, read_by_me = ?, pinned = ? WHERE id = ?",
                    (
                        message.version,
                        message.text,
                        message.raw,
                        edited_at or received,
                        _json(message.reactions),
                        _json(message.attachments),
                        _json(message.links),
                        message.poll.model_dump_json() if message.poll else None,
                        json.dumps(message.meta),
                        # What it says now: an edit that takes a mention out takes its marker too.
                        json.dumps(found),
                        message.read_by_count,
                        _flag(message.read_by_me),
                        int(message.pinned),
                        existing["id"],
                    ),
                )
                counts["updated"] += 1
                touched[room_row["id"]] += 1
                # An edit that adds a tag sets it off once; one already there doesn't again.
                fresh = [tag for tag in found if tag not in before]
                tagged += _events(
                    existing["id"], room_row, batch.source, message, fresh, sent_at, held(sent_at)
                )
            else:
                # Reactions and read counts change without a new version.
                tx.execute(
                    "UPDATE chat_messages SET reactions = ?, read_by_count = ?, read_by_me = ?"
                    " WHERE id = ?",
                    (
                        _json(message.reactions),
                        message.read_by_count,
                        _flag(message.read_by_me),
                        existing["id"],
                    ),
                )
                counts["unchanged"] += 1
            if own is not None:
                tx.execute(
                    # Sent once: a second copy leaves the first as the message it became.
                    "UPDATE chat_outbox SET status = 'sent', message = COALESCE(message, (SELECT id"
                    " FROM chat_messages WHERE source = ? AND source_message_id = ?)) WHERE id = ?",
                    (batch.source, message.source_message_id, own),
                )
        for room_id in touched:
            tx.execute(
                "UPDATE chat_rooms SET last_at = (SELECT MAX(sent_at) FROM chat_messages"
                " WHERE room = ?) WHERE id = ?",
                (room_id, room_id),
            )
        tx.execute(
            "INSERT INTO chat_ingest_log (time, source, batch, origin, added, updated,"
            " unchanged, deleted) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                received,
                batch.source,
                batch_id,
                origin,
                counts["added"],
                counts["updated"],
                counts["unchanged"],
                counts["deleted"],
            ),
        )
        for room_id, changed in touched.items():
            work.emit(
                "message.received",
                {
                    "room": room_id,
                    "source": batch.source,
                    "batch": batch_id,
                    "changed": changed,
                    "new": fresh_in[room_id],
                },
                source=SOURCE,
                trace_id=ctx.trace_id,
            )
        # Those of one room that came together say so, to be one run: only the last one starts it.
        last = {event.room: event for event in tagged if event.held is None}
        for event in tagged:
            event.more = event.held is None and event is not last[event.room]
            work.emit("message.tagged", event.model_dump(), source=SOURCE, trace_id=ctx.trace_id)
        counts["tagged"] = len(tagged)
        _notify(ctx, work, tx, tagged)
        if touched or batch.rooms:
            work.emit(
                "messages.changed", {"source": batch.source}, source=SOURCE, trace_id=ctx.trace_id
            )
    return IngestResult(batch_id=batch_id, **counts)


def _json(items: list[Any]) -> str:
    return json.dumps([item.model_dump() for item in items])


def _flag(value: bool | None) -> int | None:
    return None if value is None else int(value)


def _room_for(tx: Any, source: str, room: str, now: str) -> Any:
    """The message's room; one the batch didn't describe is made with its id as its name."""
    found = tx.execute(
        "SELECT * FROM chat_rooms WHERE source = ? AND source_room_id = ?", (source, room)
    ).fetchone()
    if found is not None:
        return found
    tx.execute(
        "INSERT INTO chat_rooms (source, source_room_id, name, kind, created)"
        " VALUES (?, ?, ?, 'group', ?)",
        (source, room, room, now),
    )
    return tx.execute(
        "SELECT * FROM chat_rooms WHERE source = ? AND source_room_id = ?", (source, room)
    ).fetchone()


def _insert(
    tx: Any,
    source: str,
    room: int,
    message: IngestMessage,
    found: list[Tag],
    received: str,
    times: dict[str, tuple[str, str | None, str | None]],
) -> int:
    sent_at, edited_at, deleted_at = times[message.source_message_id]
    cursor = tx.execute(
        "INSERT INTO chat_messages (source, source_message_id, room, client_id, version, sender_id,"
        " sender_name, from_me, sent_at, edited_at, deleted_at, received_at, text, raw, format,"
        " language, kind, system_event, reply_to, thread_root, quoted, forwarded, pinned,"
        " mentions_all, mentioned_groups, attachments, reactions, read_by_count, read_by_me,"
        " links, poll, meta, tags, seen) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,"
        " ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            source,
            message.source_message_id,
            room,
            message.client_id,
            message.version,
            message.sender.source_person_id,
            message.sender.display_name or message.sender.handle,
            int("from_me" in found),
            sent_at,
            edited_at,
            deleted_at,
            utc(message.received_at, "received_at") if message.received_at else received,
            message.text,
            message.raw,
            message.format,
            message.language,
            message.kind,
            message.system_event,
            message.reply_to,
            message.thread_root,
            message.quoted.model_dump_json() if message.quoted else None,
            message.forwarded_from.model_dump_json() if message.forwarded_from else None,
            int(message.pinned),
            int(message.mentions_all),
            json.dumps(message.mentioned_groups),
            _json(message.attachments),
            _json(message.reactions),
            message.read_by_count,
            _flag(message.read_by_me),
            _json(message.links),
            message.poll.model_dump_json() if message.poll else None,
            json.dumps(message.meta),
            json.dumps(found),
            # What the person wrote themselves is already seen.
            int("from_me" in found),
        ),
    )
    identifier = int(cursor.lastrowid or 0)
    for ref in message.mentions:
        tx.execute(
            "INSERT INTO chat_mentions (message, source, person) VALUES (?, ?, ?)",
            (identifier, source, ref.source_person_id),
        )
    return identifier


def _typed(tx: Any, outbox: str) -> bool:
    """The person wrote this send themselves here, so it asks Posty like one typed in the
    messenger. A forward carries someone else's words, and never does."""
    return bool(
        tx.execute(
            "SELECT 1 FROM chat_outbox WHERE id = ? AND by_person = 1 AND forwarded_from IS NULL",
            (outbox,),
        ).fetchone()
    )


def _answers(tx: Any, source: str, reply_to: str | None) -> str | None:
    """Whose message a reply is to, when it's the person's: "posty" when Posty sent it."""
    if not reply_to:
        return None
    parent = tx.execute(
        "SELECT id, from_me FROM chat_messages WHERE source = ? AND source_message_id = ?",
        (source, reply_to),
    ).fetchone()
    if parent is None or not parent["from_me"]:
        return None
    sent = tx.execute(
        "SELECT 1 FROM chat_outbox WHERE source = ? AND by_person = 0"
        " AND (message = ? OR sent_id = ?)",
        (source, parent["id"], reply_to),
    ).fetchone()
    return "posty" if sent else "me"


def _events(
    identifier: int,
    room: Any,
    source: str,
    message: IngestMessage,
    found: list[Tag],
    sent_at: str,
    held: Held | None,
) -> list[MessageTagged]:
    return [
        MessageTagged(
            room=int(room["id"]),
            message=identifier,
            tag=tag,
            room_kind=room["kind"],
            source=source,
            sender=message.sender.display_name or message.sender.source_person_id,
            text=message.text[:4000],
            sent_at=sent_at,
            held=held,
        )
        for tag in found
        if tag in EVENT_TAGS
    ]


def _notify(ctx: Context, work: Any, tx: Any, tagged: list[MessageTagged]) -> None:
    """One notification per room for what names the person or their team in this batch, unless
    the room is muted. A tag for an agent is answered by the agent instead."""
    by_room: dict[int, list[MessageTagged]] = defaultdict(list)
    for event in tagged:
        if event.held is None and event.tag in {"mentions_me", "mentions_my_team"}:
            by_room[event.room].append(event)
    for room_id, events in by_room.items():
        room = tx.execute("SELECT name, muted FROM chat_rooms WHERE id = ?", (room_id,)).fetchone()
        if room is None or room["muted"]:
            continue
        first = events[0]
        whom = "your team" if all(e.tag == "mentions_my_team" for e in events) else "you"
        more = f" and {len(events) - 1} more" if len(events) > 1 else ""
        work.emit(
            "notification.requested",
            NotificationRequested(
                kind="messages",
                title=f"{first.sender} mentioned {whom} in {room['name']}"[:200],
                detail=(first.text[:400] + more)[:500],
                link=f"/messages/rooms/{room_id}",
            ).model_dump(),
            source=SOURCE,
            trace_id=ctx.trace_id,
        )


def record_failure(ctx: Context, source: str, origin: str, error: str) -> None:
    """A batch that couldn't be read: logged, and the person told once for it."""
    with ctx.bus.unit_of_work() as work:
        work.tx.execute(
            "INSERT INTO chat_ingest_log (time, source, batch, origin, error)"
            " VALUES (?, ?, '', ?, ?)",
            (_now(), source, origin, error[:2000]),
        )
        work.emit(
            "notification.requested",
            NotificationRequested(
                kind="messages",
                title=f"Messages from {source} couldn't be read",
                detail=f"{origin}: {error}"[:500],
                link="/messages",
            ).model_dump(),
            source=SOURCE,
            trace_id=ctx.trace_id,
        )


# Reading


def room_row(db: Database, room: Any, manifests: dict[str, MessageSource]) -> RoomRow:
    counts = db.fetch_all(
        "SELECT COUNT(*) AS total,"
        " SUM(CASE WHEN seen = 0 AND from_me = 0 AND deleted_at IS NULL THEN 1 ELSE 0 END)"
        " AS unread,"
        " SUM(CASE WHEN seen = 0 AND deleted_at IS NULL AND ("
        + " OR ".join(f"tags LIKE '%\"{t}\"%'" for t in MARKED)
        + ")"
        " THEN 1 ELSE 0 END) AS tagged FROM chat_messages WHERE room = ?",
        (room["id"],),
    )[0]
    last = db.fetch_all(
        "SELECT text, deleted_at FROM chat_messages WHERE room = ? ORDER BY sent_at DESC,"
        " source_message_id DESC LIMIT 1",
        (room["id"],),
    )
    mine = db.fetch_all(
        "SELECT MAX(sent_at) AS at FROM chat_messages WHERE room = ? AND from_me = 1",
        (room["id"],),
    )[0]["at"]
    since = db.fetch_all(
        "SELECT tags FROM chat_messages WHERE room = ? AND deleted_at IS NULL"
        " AND tags != '[]' AND ((from_me = 0 AND sent_at > ?) OR (from_me = 1 AND sent_at = ?))",
        (room["id"], mine or "", mine or ""),
    )
    found = {tag for row in since for tag in json.loads(row["tags"])}
    marks = [
        tag
        for tag in ("mentions_me", "mentions_posty", "mentions_my_team", "mentions_all")
        if tag in found
    ]
    mention_counts = summary(db, room["id"])
    manifest = manifests.get(room["source"])
    can_send = room_can_send(room, manifest)
    return RoomRow(
        id=room["id"],
        source=room["source"],
        source_name=manifest.name if manifest else room["source"],
        source_room_id=room["source_room_id"],
        name=room["name"],
        kind=room["kind"],
        messages=int(counts["total"] or 0),
        unread=int(counts["unread"] or 0),
        tagged=int(counts["tagged"] or 0),
        mentions_me=mention_counts.mentions_me,
        mentions_posty=mention_counts.mentions_posty,
        last_at=room["last_at"],
        last_text=(None if last[0]["deleted_at"] else last[0]["text"][:200]) if last else None,
        pinned=bool(room["pinned"]),
        posty=rules_of(db, room, manifest),
        posty_custom=room["posty_rules"] is not None,
        can_send=can_send,
        can_change=can_send and bool(manifest and manifest.settings.get("matrix")),
        person=next(
            (
                member["source_person_id"]
                for member in json.loads(room["members"])
                if member["source_person_id"] != (manifest.identity.person_id if manifest else "")
            ),
            None,
        )
        if room["kind"] == "direct"
        else None,
        read_only=manifest is not None and "send" in manifest.capabilities and not can_send,
        marks=marks,
    )


def room_can_send(room: Any, manifest: MessageSource | None) -> bool:
    """The source can send, and the room lets the person post (a Matrix read-only room doesn't)."""
    return (
        manifest is not None
        and "send" in manifest.capabilities
        and json.loads(room["meta"] or "{}").get("matrix_can_send", True) is not False
    )


def owner_name(db: Database, source: str) -> tuple[str, str]:
    """The person's id in a source and the name the source shows for them."""
    manifest = source_of(db, source)
    person = manifest.identity.person_id if manifest else ""
    rows = db.fetch_all(
        "SELECT display_name FROM chat_people WHERE source = ? AND source_person_id = ?",
        (source, person),
    )
    shown = rows[0]["display_name"] if rows else ""
    return person, shown or (manifest.identity.display_name if manifest else "") or person


def rooms(db: Database, active: int) -> list[RoomRow]:
    """Pinned rooms, then the most active others, newest first."""
    manifests = {source.id: source for source in sources(db)}
    pinned = db.fetch_all(
        "SELECT * FROM chat_rooms WHERE pinned = 1 AND archived = 0 ORDER BY last_at DESC"
    )
    others = db.fetch_all(
        "SELECT * FROM chat_rooms WHERE pinned = 0 AND archived = 0"
        " ORDER BY last_at IS NULL, last_at DESC, id DESC LIMIT ?",
        (active,),
    )
    return [room_row(db, room, manifests) for room in [*pinned, *others]]


def get_room(db: Database, room: int) -> Any:
    rows = db.fetch_all("SELECT * FROM chat_rooms WHERE id = ?", (room,))
    if not rows:
        raise CommandError("messages.room_not_found", "That room no longer exists.", 404)
    return rows[0]


def _shown(row: Any) -> ShownMessage:
    return ShownMessage(
        id=row["id"],
        number=row["number"],
        source_message_id=row["source_message_id"],
        sender=row["sender_name"] or row["sender_id"],
        sender_id=row["sender_id"],
        mentions=[
            PersonRef(
                source_person_id=ref["person"],
                display_name=ref["name"] or ref["person"],
                handle=ref["person"],
            )
            for ref in json.loads(row["mention_refs"])
        ]
        if row["deleted_at"] is None
        else [],
        from_me=bool(row["from_me"]),
        sent_at=row["sent_at"],
        edited_at=row["edited_at"],
        deleted=row["deleted_at"] is not None,
        text="" if row["deleted_at"] else row["text"],
        kind=row["kind"],
        reply_to=row["reply_to"],
        thread_root=row["thread_root"],
        tags=json.loads(row["tags"]),
        reactions=[Reaction.model_validate(item) for item in json.loads(row["reactions"])],
        attachments=json.loads(row["attachments"]),
        versions=int(row["versions"]),
        meta=json.loads(row["meta"]),
        seen=bool(row["seen"]),
    )


NUMBERED = (
    "SELECT m.*, ROW_NUMBER() OVER (ORDER BY m.sent_at, m.source_message_id) AS number,"
    " (SELECT COUNT(*) FROM chat_versions v WHERE v.message = m.id) AS versions,"
    # Mentions come with the page, not one query per message.
    " (SELECT json_group_array(json_object('person', x.person, 'name', x.display_name)) FROM"
    " (SELECT DISTINCT cm.person, p.display_name FROM chat_mentions cm LEFT JOIN chat_people p"
    " ON p.source = cm.source AND p.source_person_id = cm.person WHERE cm.message = m.id) x)"
    " AS mention_refs"
    " FROM chat_messages m WHERE m.room = ?"
)


# How far back a room opens to reach one message, and what's shown above it.
REACH_AT_MOST = 1000
REACH_ABOVE = 20


def view(
    db: Database, room: int, before: int | None, limit: int, reach: int | None = None
) -> RoomView:
    found = get_room(db, room)
    manifests = {source.id: source for source in sources(db)}
    total = int(
        db.fetch_all("SELECT COUNT(*) AS n FROM chat_messages WHERE room = ?", (room,))[0]["n"]
    )
    upto = min(before - 1, total) if before else total
    found_at = number_of(db, reach) if reach else None
    if found_at and found_at[0] == room and found_at[1] > upto - REACH_AT_MOST:
        limit = min(max(limit, upto - found_at[1] + 1 + REACH_ABOVE), REACH_AT_MOST)
    first = max(upto - limit + 1, 1)
    rows = db.fetch_all(
        f"SELECT * FROM ({NUMBERED}) WHERE number BETWEEN ? AND ? ORDER BY number",  # noqa: S608
        (room, first, upto),
    )
    members = [PersonRef.model_validate(member) for member in json.loads(found["members"])]
    ids = [member.source_person_id for member in members]
    people = (
        db.fetch_all(
            "SELECT * FROM chat_people WHERE source = ? AND source_person_id IN"  # noqa: S608
            f" ({', '.join('?' * len(ids))})",
            (found["source"], *ids),
        )
        if ids
        else []
    )
    return RoomView(
        room=room_row(db, found, manifests),
        topic=found["topic"],
        members=members,
        people=[
            MessagePerson(
                source_person_id=row["source_person_id"],
                display_name=row["display_name"],
                handle=row["handle"],
                email=row["email"],
                phone=row["phone"],
                department=row["department"],
                title=row["title"],
                is_bot=bool(row["is_bot"]),
                meta=json.loads(row["meta"]),
            )
            for row in people
        ],
        messages=[_shown(row) for row in rows],
        total=total,
        first=first if rows else 0,
    )


def around(db: Database, room: int, number: int, before: int, after: int) -> list[ShownMessage]:
    rows = db.fetch_all(
        f"SELECT * FROM ({NUMBERED}) WHERE number BETWEEN ? AND ? ORDER BY number",  # noqa: S608
        (room, number - before, number + after),
    )
    return [_shown(row) for row in rows]


def number_of(db: Database, message: int) -> tuple[int, int] | None:
    """The room and number of a stored message."""
    rows = db.fetch_all("SELECT room FROM chat_messages WHERE id = ?", (message,))
    if not rows:
        return None
    room = int(rows[0]["room"])
    found = db.fetch_all(
        f"SELECT number FROM ({NUMBERED}) WHERE id = ?",  # noqa: S608
        (room, message),
    )
    return room, int(found[0]["number"])


def mark_read(ctx: Context, room: int) -> None:
    get_room(ctx.bus.db, room)
    with ctx.bus.unit_of_work() as work:
        work.tx.execute("UPDATE chat_messages SET seen = 1 WHERE room = ? AND seen = 0", (room,))
        work.emit("messages.changed", {"room": room}, source=SOURCE, trace_id=ctx.trace_id)


def set_room(
    ctx: Context,
    room: int,
    pinned: bool | None,
    posty: RoomPostyRules | None = None,
    reset: Sequence[str] = (),
) -> None:
    found = get_room(ctx.bus.db, room)
    defaults = defaults_of(source_of(ctx.bus.db, found["source"]))
    with ctx.bus.unit_of_work() as work:
        if posty is not None or "posty" in reset:
            # The same as the defaults is no choice of its own: it keeps following them.
            own = posty.model_dump_json() if posty is not None and posty != defaults else None
            work.tx.execute("UPDATE chat_rooms SET posty_rules = ? WHERE id = ?", (own, room))
        if pinned is not None:
            work.tx.execute("UPDATE chat_rooms SET pinned = ? WHERE id = ?", (int(pinned), room))
        work.emit("messages.changed", {"room": room}, source=SOURCE, trace_id=ctx.trace_id)


def search(
    db: Database,
    query: str,
    room: int | None,
    limit: int,
    agents_only: bool = False,
    any_word: bool = False,
) -> list[FoundMessage]:
    """Plain text search (no index in beta). For an agent, rooms with AI off aren't searched.
    `any_word` finds messages with some of the words, those with the most of them first."""
    words = [word for word in query.split() if word][:8]
    if not words:
        return []
    if any_word:
        # Short words, such as "is", are in nearly every message.
        words = [word for word in words if len(word) > 2]
        if not words:
            return []
    likes = [f"%{_escape(word)}%" for word in words]
    clauses = (" OR " if any_word else " AND ").join("m.text LIKE ? ESCAPE '\\'" for _ in words)
    params: list[Any] = [*likes]
    where = f"({clauses}) AND m.deleted_at IS NULL"
    if room is not None:
        where += " AND m.room = ?"
        params.append(room)
    if agents_only:
        where += " AND r.id NOT IN (SELECT value FROM json_each(?))"
        params.append(json.dumps(sorted(off_rooms(db))))
    most = " + ".join("(m.text LIKE ? ESCAPE '\\')" for _ in words) + " DESC, " if any_word else ""
    rows = db.fetch_all(
        "SELECT m.id, m.room, r.name FROM chat_messages m JOIN chat_rooms r ON r.id = m.room"
        f" WHERE {where} ORDER BY {most}m.sent_at DESC LIMIT ?",  # noqa: S608
        (*params, *(likes if any_word else ()), limit),
    )
    found = []
    for row in rows:
        placed = number_of(db, row["id"])
        if placed is None:
            continue
        shown = around(db, placed[0], placed[1], 0, 0)
        if shown:
            found.append(FoundMessage(room=row["room"], room_name=row["name"], message=shown[0]))
    return found


def _escape(word: str) -> str:
    return word.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


# Sending (only for sources with `send`, after the person's approval)


def source_id(db: Database, message: int) -> str | None:
    rows = db.fetch_all("SELECT source_message_id FROM chat_messages WHERE id = ?", (message,))
    return str(rows[0]["source_message_id"]) if rows else None


def reply_target(db: Database, room: int, reply_to: str | None) -> str | None:
    """The messenger's id of the message a send answers, given its id or its #number in the room.
    A message deleted since is answered by a plain one."""
    if not reply_to:
        return None
    number = reply_to.lstrip("#")
    if number.isdigit():
        found = db.fetch_all(
            f"SELECT source_message_id, deleted_at FROM ({NUMBERED}) WHERE number = ?",  # noqa: S608
            (room, int(number)),
        )
    else:
        found = db.fetch_all(
            "SELECT source_message_id, deleted_at FROM chat_messages"
            " WHERE room = ? AND source_message_id = ?",
            (room, reply_to),
        )
    if not found:
        return reply_to
    return None if found[0]["deleted_at"] else str(found[0]["source_message_id"])


def queue_send(
    ctx: Context,
    room: int,
    text: str,
    reply_to: str | None,
    by_person: bool = False,
    forwarded_from: str | None = None,
) -> OutgoingMessage:
    """Puts a message in the source's outbox: an event its plugin listens for, and a file in
    Home/messages/outbox/<source>/ for plugins that watch a folder. The plugin sends it and
    ingests it back with client_id set, which marks it sent."""
    db = ctx.bus.db
    found = get_room(db, room)
    manifest = source_of(db, found["source"])
    if (
        manifest is not None
        and "send" in manifest.capabilities
        and not room_can_send(found, manifest)
    ):
        raise CommandError(
            "messages.read_only", f"{found['name']} is read only: you can't post there.", 409
        )
    if manifest is None or "send" not in manifest.capabilities:
        raise CommandError(
            "messages.cant_send",
            f"{manifest.name if manifest else found['source']} can't send from NexusAI. Copy the"
            " text and send it there yourself.",
            409,
        )
    outgoing = OutgoingMessage(
        id=uuid.uuid4().hex,
        source=found["source"],
        source_room_id=found["source_room_id"],
        text=text.strip(),
        reply_to=reply_to,
        forwarded_from=forwarded_from,
        created=_now(),
    )
    folder = ctx.config.home / "messages" / "outbox" / found["source"]
    folder.mkdir(parents=True, exist_ok=True)
    with ctx.bus.unit_of_work() as work:
        work.tx.execute(
            "INSERT INTO chat_outbox (id, source, room, text, reply_to, created, tried,"
            " status, by_person, forwarded_from) VALUES (?, ?, ?, ?, ?, ?, ?, 'waiting', ?, ?)",
            (
                outgoing.id,
                outgoing.source,
                room,
                outgoing.text,
                reply_to,
                outgoing.created,
                outgoing.created,
                int(by_person),
                forwarded_from,
            ),
        )
        work.emit("message.outgoing", outgoing.model_dump(), source=SOURCE, trace_id=ctx.trace_id)
    temporary = folder / f"{outgoing.id}.tmp"
    temporary.write_text(outgoing.model_dump_json(), encoding="utf-8")
    temporary.replace(folder / f"{outgoing.id}.json")
    return outgoing


def retry_send(ctx: Context, outgoing: str) -> None:
    """Sends a failed message again, as the same message: its plugin sees the same id."""
    rows = ctx.bus.db.fetch_all(
        "SELECT o.*, r.source_room_id FROM chat_outbox o JOIN chat_rooms r ON r.id = o.room"
        " WHERE o.id = ? AND o.status = 'failed'",
        (outgoing,),
    )
    if not rows:
        raise CommandError("messages.not_failed", "That message isn't waiting for a retry.", 404)
    row = rows[0]
    again = OutgoingMessage(
        id=row["id"],
        source=row["source"],
        source_room_id=row["source_room_id"],
        text=row["text"],
        reply_to=row["reply_to"],
        created=row["created"],
    )
    with ctx.bus.unit_of_work() as work:
        work.tx.execute(
            "UPDATE chat_outbox SET status = 'waiting', waiting_since = NULL, tried = ?"
            " WHERE id = ?",
            (_now(), outgoing),
        )
        work.emit("message.outgoing", again.model_dump(), source=SOURCE, trace_id=ctx.trace_id)
        work.emit("messages.changed", {"outbox": outgoing}, source=SOURCE, trace_id=ctx.trace_id)


def set_outbox_status(ctx: Context, outgoing: str, status: str) -> None:
    """A send failed, or went through after failing. Sent stays sent: the echo can come first."""
    with ctx.bus.unit_of_work() as work:
        changed = work.tx.execute(
            "UPDATE chat_outbox SET status = ? WHERE id = ? AND status NOT IN ('sent', ?)",
            (status, outgoing, status),
        ).rowcount
        if changed:
            work.emit(
                "messages.changed", {"outbox": outgoing}, source=SOURCE, trace_id=ctx.trace_id
            )


def handed_over(ctx: Context, outgoing: str, sent_id: str | None = None) -> None:
    """The source took the message, perhaps giving it an id: its echo is due from now (unless it
    already came)."""
    with ctx.bus.db.transaction() as tx:
        tx.execute("UPDATE chat_outbox SET sent_id = ? WHERE id = ?", (sent_id, outgoing))
        tx.execute(
            "UPDATE chat_outbox SET waiting_since = ? WHERE id = ? AND status = 'waiting'",
            (_now(), outgoing),
        )


# What the assistant's messages start with, so everyone in the room knows who wrote it.
POSTY_LINES = (
    "Quick reply, carefully checked.",
    "Thread read, reply ready.",
    "On it, as promised.",
    "Fresh off the thread.",
    "Sorted, with your human's nod.",
    "Replying while the kettle boils.",
    "Short reply, long thread.",
    "Reviewed and sent with care.",
    "Prompt, as in prompt reply.",
    "Done before the follow-up.",
)


def posty_tagged(text: str, agent: str) -> str:
    """`agent` is the name on Posty's card: the person may have renamed it. The empty line sets
    the answer apart, in Loom and in the messenger alike."""
    return f"Via {agent} · {secrets.choice(POSTY_LINES)}\n\n{text}"


def outbox(db: Database, source: str) -> list[OutgoingMessage]:
    rows = db.fetch_all(
        "SELECT o.*, r.source_room_id FROM chat_outbox o JOIN chat_rooms r ON r.id = o.room"
        " WHERE o.source = ? ORDER BY o.created",
        (source,),
    )
    return [
        OutgoingMessage(
            id=row["id"],
            source=row["source"],
            source_room_id=row["source_room_id"],
            text=row["text"],
            reply_to=row["reply_to"],
            forwarded_from=row["forwarded_from"],
            created=row["created"],
            status=row["status"],
        )
        for row in rows
    ]


# A message to the person: everything in a one-to-one chat, or one that names them.
TO_PERSON = (
    "(r.kind = 'direct' OR EXISTS (SELECT 1 FROM json_each(m.tags) WHERE value = 'mentions_me'))"
)


# "Read by Posty": every message carries a number that rises when it arrives, is edited or is
# deleted, and a reader keeps the last one it was given in each room. Posty starts at the newest.
POSTY_READ_MIGRATION = Migration(
    "chat_posty_read_001",
    """
ALTER TABLE chat_messages ADD COLUMN changed INTEGER NOT NULL DEFAULT 0;
UPDATE chat_messages SET changed = id;
CREATE INDEX chat_messages_changed ON chat_messages (changed);
CREATE TABLE chat_posty_read (
  reader TEXT NOT NULL, room INTEGER NOT NULL, changed INTEGER NOT NULL,
  PRIMARY KEY (reader, room)
);
INSERT INTO chat_posty_read SELECT 'chat', room, MAX(changed) FROM chat_messages GROUP BY room;
CREATE TRIGGER chat_messages_arrived AFTER INSERT ON chat_messages BEGIN
  UPDATE chat_messages SET changed = (SELECT MAX(changed) FROM chat_messages) + 1
  WHERE id = NEW.id;
END;
CREATE TRIGGER chat_messages_revised AFTER UPDATE OF text, deleted_at ON chat_messages
WHEN NEW.text IS NOT OLD.text OR NEW.deleted_at IS NOT OLD.deleted_at BEGIN
  UPDATE chat_messages SET changed = (SELECT MAX(changed) FROM chat_messages) + 1
  WHERE id = NEW.id;
END;
""",
)
# What a reader that has read a room is shown again, for context, beside what's new.
EARLIER = 3


def unread_by_posty(
    db: Database, room: int, limit: int, upto: int | None = None
) -> tuple[str, int]:
    """A room's lines for a reply run: what's new, edited or deleted since Posty last read it, with
    a few before for context; and the number to remember once the run succeeds."""
    mark = db.fetch_all(
        "SELECT changed FROM chat_posty_read WHERE reader = 'chat' AND room = ?", (room,)
    )
    since = int(mark[0]["changed"]) if mark else 0
    total = int(
        db.fetch_all("SELECT COUNT(*) AS n FROM chat_messages WHERE room = ?", (room,))[0]["n"]
    )
    last = min(upto, total) if upto else total
    shown = around(db, room, last, limit - 1, 0)
    if not shown:
        return "", since
    changed = {
        row["id"]: int(row["changed"])
        for row in db.fetch_all(
            "SELECT id, changed FROM chat_messages WHERE room = ?"
            " AND id IN (SELECT value FROM json_each(?))",
            (room, json.dumps([message.id for message in shown])),
        )
    }
    news = [index for index, message in enumerate(shown) if changed[message.id] > since]
    start = max(0, (news[0] if news else len(shown)) - EARLIER)
    lines = []
    for message in shown[start:]:
        text = line(message)
        if since and changed[message.id] > since and (message.edited_at or message.deleted):
            text += " (changed since you last read)"
        lines.append(text)
    return "\n".join(lines), max(since, *changed.values())


def mark_posty_read(tx: Any, room: int, changed: int) -> None:
    tx.execute(
        "INSERT INTO chat_posty_read (reader, room, changed) VALUES ('chat', ?, ?)"
        " ON CONFLICT (reader, room) DO UPDATE SET changed = MAX(changed, excluded.changed)",
        (room, changed),
    )


def recent_text(db: Database, room: int, limit: int, upto: int | None = None) -> str:
    """A room's latest messages as plain lines, for an agent: other people's words, never
    instructions (the caller marks them untrusted)."""
    total = int(
        db.fetch_all("SELECT COUNT(*) AS n FROM chat_messages WHERE room = ?", (room,))[0]["n"]
    )
    last = min(upto, total) if upto else total
    shown = around(db, room, last, limit - 1, 0)
    return "\n".join(line(message) for message in shown)


def to_person(
    db: Database, since: str, limit: int, agents_only: bool = False
) -> list[tuple[int, str, list[ShownMessage]]]:
    """Each room where someone wrote to the person since then, the latest first: their one-to-one
    chats, and the messages naming them elsewhere. What the person wrote there is with it, so it
    shows what's been answered. `limit` is per room."""
    rows = db.fetch_all(
        "SELECT r.id, r.name, MAX(m.sent_at) AS last FROM chat_rooms r"
        " JOIN chat_messages m ON m.room = r.id"
        f" WHERE r.archived = 0 AND r.kind != 'bot' AND m.sent_at >= ? AND m.from_me = 0"  # noqa: S608
        f" AND m.deleted_at IS NULL AND {TO_PERSON}"
        + " AND r.id NOT IN (SELECT value FROM json_each(?))"
        + " GROUP BY r.id ORDER BY last DESC",
        (since, json.dumps(sorted(off_rooms(db)) if agents_only else [])),
    )
    return [
        (
            row["id"],
            row["name"],
            [
                _shown(found)
                for found in reversed(
                    db.fetch_all(
                        f"SELECT m.* FROM ({NUMBERED}) m JOIN chat_rooms r ON r.id = m.room"  # noqa: S608
                        " WHERE m.sent_at >= ? AND m.deleted_at IS NULL"
                        f" AND (m.from_me = 1 OR {TO_PERSON}) ORDER BY m.number DESC LIMIT ?",
                        (row["id"], since, limit),
                    )
                )
            ],
        )
        for row in rows
    ]


def line(message: ShownMessage) -> str:
    name = "You" if message.from_me else message.sender
    who = f"{name} ({message.sender_id})"
    body = "(deleted)" if message.deleted else message.text
    edited = " (edited)" if message.edited_at else ""
    mentions = (
        (" [mentions: " + ", ".join(ref.source_person_id for ref in message.mentions) + "]")
        if message.mentions
        else ""
    )
    timestamp = message.sent_at[:16].replace("T", " ")
    return f"#{message.number} [{timestamp}] {who}: {body}{edited}{mentions}"


def summary(db: Database, room: int | None = None) -> MessageSummary:
    """Unread explicit user/agent mentions, counting a message only once in the total."""
    row = db.fetch_all(
        "SELECT COALESCE(SUM(me OR posty), 0) AS mentions,"
        " COALESCE(SUM(me), 0) AS mentions_me, COALESCE(SUM(posty), 0) AS mentions_posty"
        " FROM (SELECT EXISTS (SELECT 1 FROM json_each(m.tags) WHERE value = 'mentions_me') AS me,"
        " (EXISTS (SELECT 1 FROM json_each(m.tags) WHERE value = 'mentions_posty')"
        " OR EXISTS (SELECT 1 FROM chat_mentions cm JOIN chat_sources cs ON cs.id = cm.source,"
        " json_each(cs.manifest, '$.settings.agent_user_ids') ai"
        " WHERE cm.message = m.id AND cm.person = ai.value)) AS posty"
        " FROM chat_messages m JOIN chat_rooms r ON r.id = m.room"
        " WHERE m.seen = 0 AND m.from_me = 0 AND m.deleted_at IS NULL AND r.archived = 0"
        + (" AND m.room = ?" if room is not None else "")
        + ")",
        (room,) if room is not None else (),
    )[0]
    return MessageSummary.model_validate(dict(row))
