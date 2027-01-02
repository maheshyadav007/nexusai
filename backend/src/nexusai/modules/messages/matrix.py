"""Local Matrix Client-Server reader. The homeserver database is never opened by NexusAI.

A handoff file supplies the loopback URL, exact owner MXID and token-file location. State,
raw events and the sync cursor survive restarts; ingestion is replay-safe before the cursor
advances. Sends go out by Matrix's own send endpoint, with the outbox id as the transaction id.
No discovery, remote media fetching or encryption.

Bridges connect by handoff files in Home/messengers/ (one per bridge), watched without polling:
a new file connects, a change reconnects with its new IDs or token, a removed one disconnects.
"""

import hashlib
import ipaddress
import json
import os
import threading
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit

import httpx
import structlog
from pydantic import BaseModel, Field
from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from nexusai.contracts.events import AppEvent
from nexusai.contracts.messages import (
    CustomRoom,
    FailedSend,
    IngestBatch,
    MessageSource,
    Messenger,
    MessengerPage,
    OutgoingMessage,
    RoomKind,
    SetMessenger,
    SourceIdentity,
)
from nexusai.kernel.database import Migration
from nexusai.kernel.module import CommandError, Context
from nexusai.modules.messages import store
from nexusai.modules.messages import tags as tagging

log = structlog.get_logger()
MIGRATION = Migration(
    "matrix_sync_001",
    """
CREATE TABLE matrix_sync (
 source TEXT PRIMARY KEY, homeserver TEXT NOT NULL, user_id TEXT NOT NULL,
 next_batch TEXT, state TEXT NOT NULL DEFAULT 'starting', error TEXT);
CREATE TABLE matrix_state (
 source TEXT NOT NULL, room TEXT NOT NULL, type TEXT NOT NULL, state_key TEXT NOT NULL,
 event TEXT NOT NULL, PRIMARY KEY(source, room, type, state_key));
CREATE TABLE matrix_events (
 id INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT NOT NULL, room TEXT NOT NULL,
 event_id TEXT NOT NULL, event TEXT NOT NULL, UNIQUE(source, event_id));
CREATE INDEX matrix_events_room ON matrix_events(source, room, id);
""",
)
# Deletions already received but not applied: a message handed back emptied, and a redaction that
# named a send of ours by the id the server answered with, which its copy didn't have.
DELETIONS_MIGRATION = Migration(
    "matrix_deletions_001",
    """
UPDATE chat_messages SET deleted_at = (
  SELECT strftime('%Y-%m-%dT%H:%M:%S+00:00', COALESCE(
    json_extract(e.event, '$.unsigned.redacted_because.origin_server_ts'),
    json_extract(e.event, '$.origin_server_ts')) / 1000, 'unixepoch')
  FROM matrix_events e
  WHERE e.source = chat_messages.source AND e.event_id = chat_messages.source_message_id)
WHERE deleted_at IS NULL AND EXISTS (
  SELECT 1 FROM matrix_events e
  WHERE e.source = chat_messages.source AND e.event_id = chat_messages.source_message_id
    AND json_extract(e.event, '$.unsigned.redacted_because') IS NOT NULL);
CREATE TEMP TABLE matrix_gone AS
SELECT source,
  COALESCE(json_extract(event, '$.redacts'), json_extract(event, '$.content.redacts')) AS target,
  strftime('%Y-%m-%dT%H:%M:%S+00:00', json_extract(event, '$.origin_server_ts') / 1000,
    'unixepoch') AS at
FROM matrix_events WHERE json_extract(event, '$.type') = 'm.room.redaction';
CREATE INDEX temp.matrix_gone_target ON matrix_gone (source, target);
UPDATE chat_messages SET deleted_at = (
  SELECT g.at FROM chat_outbox o JOIN matrix_gone g ON g.source = o.source AND g.target = o.sent_id
  WHERE o.message = chat_messages.id)
WHERE deleted_at IS NULL AND from_me = 1 AND id IN (
  SELECT o.message FROM chat_outbox o
  JOIN matrix_gone g ON g.source = o.source AND g.target = o.sent_id
  WHERE NOT EXISTS (
    SELECT 1 FROM matrix_events e WHERE e.source = o.source AND e.event_id = o.sent_id));
DROP TABLE matrix_gone;
""",
)


class Handoff(BaseModel):
    homeserver_url: str
    person_user_id: str = Field(pattern=r"^@[^:]+:.+$")
    person_access_token_file: str
    source_id: str = Field(default="matrix", pattern=r"^[a-z][a-z0-9-]{1,39}$")
    source_name: str = "Matrix"
    agent_user_ids: list[str] = Field(default_factory=list)

    @classmethod
    def read(cls, path: Path) -> Handoff:
        result = cls.model_validate_json(path.read_text(encoding="utf-8"))
        url = urlsplit(result.homeserver_url)
        try:
            local = ipaddress.ip_address(url.hostname or "").is_loopback
        except ValueError:
            local = False
        if (
            not local
            or url.scheme not in {"http", "https"}
            or url.username
            or url.password
            or url.query
            or url.fragment
            or url.path not in {"", "/"}
        ):
            raise ValueError("Matrix homeserver_url must be a loopback HTTP(S) origin")
        token = Path(result.person_access_token_file)
        if not token.is_absolute():
            result.person_access_token_file = str((path.parent / token).resolve())
        if result.person_user_id in result.agent_user_ids:
            # Posty has no account of its own: listed as an agent, every mention of the person
            # would read as an ask to Posty.
            log.warning("matrix_handoff_own_id_as_agent", file=path.name)
            result.agent_user_ids = [
                user for user in result.agent_user_ids if user != result.person_user_id
            ]
        return result


def iso(timestamp: int | float) -> str:
    return datetime.fromtimestamp(timestamp / 1000, UTC).isoformat()


# A send the server took but whose echo never came is failed after this, so nobody waits forever.
# Long enough for a bridge that passes messages on every few seconds and syncs every minute.
CONFIRM_WITHIN = timedelta(minutes=5)
# What the bridge may put in a member event about a person (a namespaced block of its own).
PROFILE = "com.nexusai.profile"
# Matrix has no forwarding: a copy says who first wrote it.
FORWARDED = "io.nexusai.forwarded_from"
PROFILE_META = ("dept_code", "company", "location", "employee_id", "nickname")


def room_kind(
    states: list[dict[str, Any]], me: str, room: str, direct: set[str]
) -> tuple[RoomKind, bool]:
    """A room's kind and whether the person may post in it, from its state. The bridge's own
    `com.nexusai.room_kind` wins; then m.direct, then who may post, then a public join rule."""
    state = {(event["type"], event.get("state_key")): event.get("content", {}) for event in states}
    # A bridge with no way to send back marks its chats: nobody can post from here.
    one_way = ("io.nexusai.one_way", "") in state
    levels = state.get(("m.room.power_levels", ""))
    can_send = True
    if levels is not None:
        mine = levels.get("users", {}).get(me, levels.get("users_default", 0))
        need = levels.get("events", {}).get("m.room.message", levels.get("events_default", 0))
        can_send = int(mine) >= int(need)
    can_post = can_send
    can_send = can_send and not one_way
    for name in ("com.nexusai.room_kind", "io.nexusai.room_kind"):
        said = state.get((name, ""), {}).get("kind")
        if said in ("direct", "group", "channel"):
            return said, can_send
    # Bots aren't people: a bridge's own account doesn't make a DM a group.
    joined = [
        key
        for (kind, key), content in state.items()
        if kind == "m.room.member"
        and content.get("membership") == "join"
        and not str(key).split(":", 1)[0].endswith("bot")
    ]
    marked = room in direct or state.get(("m.room.member", me), {}).get("is_direct") is True
    if marked and len(joined) < 3:
        return "direct", can_send
    if not can_post or state.get(("m.room.join_rules", ""), {}).get("join_rule") == "public":
        return "channel", can_send
    if ("m.room.name", "") not in state and len(joined) == 2:
        return "direct", can_send
    return "group", can_send


class MatrixReader:
    def __init__(
        self, ctx: Context, handoff: Handoff, transport: httpx.BaseTransport | None = None
    ):
        self.ctx = ctx
        self.config = handoff
        self.source = handoff.source_id
        token = Path(handoff.person_access_token_file).read_text(encoding="utf-8").strip()
        if not token:
            raise ValueError("Matrix token file is empty")
        self.token = token
        self.http = httpx.Client(
            base_url=handoff.homeserver_url.rstrip("/"),
            headers={"Authorization": f"Bearer {token}"},
            timeout=20,
            follow_redirects=False,
            trust_env=False,
            transport=transport,
        )
        self.halt = threading.Event()
        self.thread: threading.Thread | None = None
        self.verified = False
        self.lock = threading.Lock()
        with ctx.bus.db.transaction() as tx:
            existing = tx.execute(
                "SELECT homeserver, user_id FROM matrix_sync WHERE source = ?", (self.source,)
            ).fetchone()
            if existing and (
                existing["homeserver"] != handoff.homeserver_url
                or existing["user_id"] != handoff.person_user_id
            ):
                self.http.close()
                raise ValueError("Use a new source_id when switching Matrix server or identity")
            tx.execute(
                "INSERT INTO matrix_sync(source, homeserver, user_id) VALUES (?, ?, ?) ON "
                "CONFLICT(source) DO NOTHING",
                (self.source, handoff.homeserver_url, handoff.person_user_id),
            )

    def get(self, path: str, **params: Any) -> dict[str, Any]:
        response = self.http.get(path, params=params)
        response.raise_for_status()
        return dict(response.json())

    def verify(self) -> None:
        identity = self.get("/_matrix/client/v3/account/whoami")
        if identity.get("user_id") != self.config.person_user_id:
            raise ValueError("Matrix access token does not belong to the configured person_user_id")
        # Exact source identity is established by the server, not a fixture name or app profile.
        # The person's switches (send to Matrix, the Posty tag) outlive restarts.
        kept = store.source_of(self.ctx.bus.db, self.source)
        source = MessageSource(
            id=self.source,
            name=self.config.source_name,
            transport="push",
            capabilities=[
                "threads",
                "replies",
                "edits",
                "deletes",
                "mentions",
                "reactions",
                "attachments",
                "read_receipts",
                "send",
            ],
            identity=SourceIdentity(
                person_id=identity["user_id"],
                # Learnt from the rooms (keep_owner_name); kept across restarts.
                display_name=kept.identity.display_name
                if kept and kept.identity.person_id == identity["user_id"]
                else "",
            ),
            reply_where=kept.reply_where if kept else "nexusai",
            settings={
                # The person's choices (Via line, room defaults) are kept as they are.
                **(kept.settings if kept else {}),
                "matrix": True,
                "identity_mode": "exact",
                "agent_user_ids": self.config.agent_user_ids,
            },
        )
        store.save_source(self.ctx, source)
        self.verified = True

    def sync_once(self, timeout_ms: int = 0) -> str:
        with self.lock:
            if not self.verified:
                self.verify()
            previous = self.ctx.bus.db.fetch_all(
                "SELECT next_batch FROM matrix_sync WHERE source = ?", (self.source,)
            )[0]["next_batch"]
            params: dict[str, Any] = {
                "timeout": timeout_ms,
                "filter": json.dumps({"room": {"timeline": {"limit": 100}}}),
            }
            if previous:
                params["since"] = previous
            data = self.get("/_matrix/client/v3/sync", **params)
            next_batch = data.get("next_batch")
            if not isinstance(next_batch, str) or not next_batch:
                raise ValueError("Matrix /sync did not return next_batch")
            for event in data.get("account_data", {}).get("events", []):
                if event.get("type") == "m.direct":
                    # Comes only when it changes, so it's kept like room state.
                    with self.ctx.bus.db.transaction() as tx:
                        tx.execute(
                            "INSERT INTO matrix_state VALUES (?, '', 'm.direct', '', ?) ON "
                            "CONFLICT(source, room, type, state_key) DO UPDATE SET event = "
                            "excluded.event",
                            (self.source, json.dumps(event)),
                        )
            for room_id, joined in data.get("rooms", {}).get("join", {}).items():
                timeline = joined.get("timeline", {})
                events = list(timeline.get("events", []))
                if timeline.get("limited"):
                    token = timeline.get("prev_batch")
                    seen: set[str] = set()
                    while token and token not in seen:
                        seen.add(token)
                        page = self.get(
                            f"/_matrix/client/v3/rooms/{quote(room_id, safe='')}/messages",
                            # Back to the last sync only, not to the room's first message.
                            **{"from": token, "dir": "b", "limit": 100}
                            | ({"to": previous} if previous else {}),
                        )
                        chunk = page.get("chunk", [])
                        events = list(reversed(chunk)) + events
                        end = page.get("end")
                        if not chunk or not end or end == token:
                            break
                        token = end
                # The first import is everything until a sync has gone through whole.
                self.import_room(room_id, joined, events, first_import=not previous)
            # Leaving a room removes it from the live list, retaining its local history.
            for room_id in data.get("rooms", {}).get("leave", {}):
                with self.ctx.bus.db.transaction() as tx:
                    tx.execute(
                        "UPDATE chat_rooms SET archived = 1 WHERE source = ? AND source_room_id "
                        "= ?",
                        (self.source, room_id),
                    )
            self.keep_owner_name()
            with self.ctx.bus.db.transaction() as tx:
                tx.execute(
                    "UPDATE matrix_sync SET next_batch = ?, state = 'live', error = NULL WHERE "
                    "source = ?",
                    (next_batch, self.source),
                )
            return next_batch

    def keep_owner_name(self) -> None:
        """The person's name as Matrix shows it, on the source's identity (the DM mention words)."""
        source = store.source_of(self.ctx.bus.db, self.source)
        rows = self.ctx.bus.db.fetch_all(
            "SELECT display_name FROM chat_people WHERE source = ? AND source_person_id = ?",
            (self.source, self.config.person_user_id),
        )
        name = rows[0]["display_name"] if rows else ""
        if (
            source
            and name
            and name != self.config.person_user_id
            and name != source.identity.display_name
        ):
            identity = source.identity.model_copy(update={"display_name": name[:200]})
            store.save_source(self.ctx, source.model_copy(update={"identity": identity}))

    def sent_names(self, raw: list[dict[str, Any]]) -> dict[str, str]:
        """The other name a send of ours has: the server answered with one event id, and the copy
        that came back has another. What's done to the first is done to the copy."""
        copies = {
            txn: event["event_id"]
            for event in raw
            if (txn := event.get("unsigned", {}).get("transaction_id"))
        }
        received = {event["event_id"] for event in raw}
        names = {}
        for row in self.ctx.bus.db.fetch_all(
            "SELECT o.id, o.sent_id, m.source_message_id AS copy FROM chat_outbox o"
            " LEFT JOIN chat_messages m ON m.id = o.message AND m.from_me = 1"
            " WHERE o.source = ? AND o.sent_id IS NOT NULL",
            (self.source,),
        ):
            copy = copies.get(row["id"]) or row["copy"]
            if copy and row["sent_id"] not in received:
                names[str(row["sent_id"])] = str(copy)
        return names

    def import_room(
        self,
        room: str,
        joined: dict[str, Any],
        events: list[dict[str, Any]],
        first_import: bool = False,
    ) -> None:
        db = self.ctx.bus.db
        state = joined.get("state", {}).get("events", [])
        with db.transaction() as tx:
            for event in [*state, *events]:
                if "state_key" in event:
                    tx.execute(
                        "INSERT INTO matrix_state VALUES (?, ?, ?, ?, ?) ON CONFLICT(source, "
                        "room, type, state_key) DO UPDATE SET event = excluded.event",
                        (self.source, room, event["type"], event["state_key"], json.dumps(event)),
                    )
                if event.get("event_id") and "state_key" not in event:
                    tx.execute(
                        "INSERT INTO matrix_events(source, room, event_id, event) VALUES (?, ?, "
                        "?, ?) ON CONFLICT(source, event_id) DO UPDATE SET event = excluded.event",
                        (self.source, room, event["event_id"], json.dumps(event)),
                    )
        states = [
            json.loads(row["event"])
            for row in db.fetch_all(
                "SELECT event FROM matrix_state WHERE source = ? AND room = ?", (self.source, room)
            )
        ]
        if any(event["type"] == "m.room.encryption" for event in states):
            # No decryption here: skip this room so the others still sync.
            log.warning("matrix_room_encrypted", source=self.source, room=room)
            return
        members = {
            event["state_key"]: event.get("content", {})
            for event in states
            if event["type"] == "m.room.member"
        }

        def person(user: str) -> dict[str, str]:
            return {
                "source_person_id": user,
                "display_name": str(members.get(user, {}).get("displayname", user)),
                "handle": user,
            }

        def profile(user: str) -> dict[str, Any]:
            content = members.get(user, {})
            extra = content.get(PROFILE, {})
            extra = extra if isinstance(extra, dict) else {}
            meta = {key: str(extra[key])[:200] for key in PROFILE_META if extra.get(key)}
            timezone = extra.get("timezone") or content.get("m.tz")
            if timezone:
                meta["timezone"] = str(timezone)[:100]
            return {
                **person(user),
                "email": str(extra.get("email", ""))[:300],
                "department": str(extra.get("department", ""))[:200],
                "title": str(extra.get("role", ""))[:200],
                "is_bot": extra.get("user_type") == "bot" or user in self.config.agent_user_ids,
                "meta": meta,
            }

        direct = db.fetch_all(
            "SELECT event FROM matrix_state WHERE source = ? AND room = '' AND type = 'm.direct'",
            (self.source,),
        )
        direct_rooms = {
            listed
            for rooms in (
                json.loads(direct[0]["event"]).get("content", {}) if direct else {}
            ).values()
            for listed in (rooms if isinstance(rooms, list) else [])
        }
        shape, can_send = room_kind(states, self.config.person_user_id, room, direct_rooms)

        name = (
            next(
                (
                    event.get("content", {}).get("name")
                    for event in states
                    if event["type"] == "m.room.name"
                ),
                None,
            )
            # A DM without a name is called by the other person.
            or next(
                (
                    person(user)["display_name"]
                    for user, member in members.items()
                    if shape == "direct"
                    and user != self.config.person_user_id
                    and member.get("membership") == "join"
                ),
                None,
            )
            or room
        )
        topic = next(
            (
                event.get("content", {}).get("topic", "")
                for event in states
                if event["type"] == "m.room.topic"
            ),
            "",
        )
        raw = [
            json.loads(row["event"])
            for row in db.fetch_all(
                "SELECT event FROM matrix_events WHERE source = ? AND room = ? ORDER BY id",
                (self.source, room),
            )
        ]
        by_id = {event["event_id"]: event for event in raw}
        redacted = {
            event.get("redacts", event.get("content", {}).get("redacts")): event
            for event in raw
            if event["type"] == "m.room.redaction"
        }
        # A deleted message can also come back emptied, saying so itself.
        for event in raw:
            if because := event.get("unsigned", {}).get("redacted_because"):
                at = because.get("origin_server_ts", event["origin_server_ts"])
                redacted.setdefault(event["event_id"], {"origin_server_ts": at})
        names = self.sent_names(raw)
        for sent, copy in names.items():
            if sent in redacted:
                redacted.setdefault(copy, redacted[sent])
        # One pass over the history: edits and reactions by the message they point at.
        edits: dict[str, list[dict[str, Any]]] = {}
        reacted: dict[str, list[dict[str, Any]]] = {}
        for event in raw:
            relation = event.get("content", {}).get("m.relates_to", {})
            if not relation.get("event_id"):
                continue
            if event["type"] == "m.room.message" and relation.get("rel_type") == "m.replace":
                edits.setdefault(relation["event_id"], []).append(event)
            elif event["type"] == "m.reaction":
                reacted.setdefault(relation["event_id"], []).append(event)
        # Only messages this sync touched: new ones, and what new edits, reactions and
        # redactions point at. The rest are already stored as they are.
        touched: set[str] = set()
        for event in events:
            content = event.get("content", {})
            target = event.get("redacts", content.get("redacts"))
            gone = by_id.get(target, {})
            touched |= {
                names.get(target),
                event.get("event_id"),
                content.get("m.relates_to", {}).get("event_id"),
                gone.get("event_id"),
                gone.get("content", {}).get("m.relates_to", {}).get("event_id"),
            } - {None}
        messages: list[dict[str, Any]] = []
        for original in raw:
            if (
                original["event_id"] not in touched
                or original["type"] != "m.room.message"
                or original.get("content", {}).get("m.relates_to", {}).get("rel_type")
                == "m.replace"
            ):
                continue
            event_id = original["event_id"]
            content = original.get("content", {})
            edited_at = None
            for edit in edits.get(event_id, []):
                if edit["event_id"] not in redacted and edit["sender"] == original["sender"]:
                    content = edit.get("content", {}).get("m.new_content", content)
                    edited_at = iso(edit["origin_server_ts"])
            # A redaction of an edit can restore an earlier revision, at the redaction's time.
            for edit in edits.get(event_id, []) + reacted.get(event_id, []):
                if edit["event_id"] in redacted:
                    edited_at = iso(redacted[edit["event_id"]]["origin_server_ts"])
            relation = content.get("m.relates_to", {})
            mentions = content.get("m.mentions", {})
            text = str(content.get("body", ""))
            # A thread message names one for apps without threads: that isn't a reply.
            reply_to = (
                None
                if relation.get("is_falling_back")
                else relation.get("m.in_reply_to", {}).get("event_id")
            )
            if reply_to and text.startswith("> ") and "\n\n" in text:
                text = text.split("\n\n", 1)[1]
            reactions = [
                {
                    "emoji": event.get("content", {}).get("m.relates_to", {}).get("key", ""),
                    "by": person(event["sender"]),
                }
                for event in reacted.get(event_id, [])
                if event["event_id"] not in redacted
            ]
            attachments = []
            msgtype = content.get("msgtype", "m.text")
            kind = {
                "m.file": "file",
                "m.image": "image",
                "m.video": "video",
                "m.audio": "audio",
            }.get(msgtype, "text")
            if kind != "text":
                info = content.get("info", {})
                attachments = [
                    {
                        "name": content.get("filename", content.get("body", "")),
                        "mime": info.get("mimetype", ""),
                        "size": info.get("size"),
                        "url": content.get("url", ""),
                    }
                ]
            version = hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()
            messages.append(
                {
                    "source_message_id": event_id,
                    "source_room_id": room,
                    "sender": person(original["sender"]),
                    "sent_at": iso(original["origin_server_ts"]),
                    "edited_at": edited_at,
                    "deleted_at": iso(redacted[event_id]["origin_server_ts"])
                    if event_id in redacted
                    else None,
                    "version": version,
                    "forwarded_from": {"sender": {"source_person_id": who, "display_name": who}}
                    if (who := str(content.get(FORWARDED, ""))[:200])
                    else None,
                    "text": text,
                    "raw": json.dumps(original),
                    "kind": kind,
                    "reply_to": reply_to,
                    "thread_root": relation.get("event_id")
                    if relation.get("rel_type") == "m.thread"
                    else None,
                    "mentions": [person(user) for user in mentions.get("user_ids", [])],
                    "mentions_all": mentions.get("room") is True,
                    "reactions": reactions,
                    "attachments": attachments,
                    "meta": {"matrix_sender": original["sender"], "matrix_event_id": event_id},
                    # Matrix hands our own send back with its transaction id: the outbox id.
                    "client_id": original.get("unsigned", {}).get("transaction_id"),
                }
            )
        batch = IngestBatch.model_validate(
            {
                "source": self.source,
                "first_import": first_import,
                "rooms": [
                    {
                        "source_room_id": room,
                        "name": name,
                        "kind": shape,
                        "topic": topic,
                        "members": [
                            person(user)
                            for user, member in members.items()
                            if member.get("membership") == "join"
                        ],
                        "meta": {
                            "matrix": True,
                            "matrix_unread": joined.get("unread_notifications", {}),
                            # Matrix power levels: False is a read-only room.
                            "matrix_can_send": can_send,
                        },
                    }
                ],
                "people": [profile(user) for user in members],
                "messages": messages,
            }
        )
        store.ingest(self.ctx, batch, "matrix/sync")
        read_event = next(
            (
                event.get("content", {}).get("event_id")
                for event in joined.get("account_data", {}).get("events", [])
                if event["type"] == "m.fully_read"
            ),
            None,
        )
        for event in joined.get("ephemeral", {}).get("events", []):
            if event["type"] == "m.receipt":
                for event_id, receipt in event.get("content", {}).items():
                    if self.config.person_user_id in receipt.get("m.read", {}):
                        read_event = event_id
        if read_event:
            matching = by_id.get(read_event)
            if matching:
                with db.transaction() as tx:
                    tx.execute(
                        "UPDATE chat_messages SET seen = 1 WHERE source = ? AND room = (SELECT "
                        "id FROM chat_rooms WHERE source = ? AND source_room_id = ?) AND sent_at "
                        "<= ?",
                        (self.source, self.source, room, iso(matching["origin_server_ts"])),
                    )

    def mark_read(self, room: str, event_id: str) -> None:
        response = self.http.post(
            f"/_matrix/client/v3/rooms/{quote(room, safe='')}/receipt/m.read/"
            f"{quote(event_id, safe='')}",
            json={},
        )
        response.raise_for_status()

    def send(self, outgoing: OutgoingMessage) -> str | None:
        """The event id the server gave it, which its echo comes back with."""
        content: dict[str, Any] = {"msgtype": "m.text", "body": outgoing.text}
        if outgoing.forwarded_from:
            content[FORWARDED] = outgoing.forwarded_from
        if outgoing.reply_to:
            content |= self._answers(outgoing.reply_to)
        # The outbox id as transaction id: a retry is the same message, never a second one.
        response = self.http.put(
            f"/_matrix/client/v3/rooms/{quote(outgoing.source_room_id, safe='')}/send/"
            f"m.room.message/{quote(outgoing.id, safe='')}",
            json=content,
        )
        response.raise_for_status()
        try:
            return str(response.json()["event_id"])
        except ValueError, KeyError, TypeError:
            return None  # it's sent either way; its echo is matched by its text

    def _answers(self, reply_to: str) -> dict[str, Any]:
        """A reply's links: to the message, in its thread, naming who wrote it so they're told."""
        relation: dict[str, Any] = {"m.in_reply_to": {"event_id": reply_to}}
        found = self.ctx.bus.db.fetch_all(
            "SELECT sender_id, from_me, thread_root FROM chat_messages"
            " WHERE source = ? AND source_message_id = ?",
            (self.source, reply_to),
        )
        if found and found[0]["thread_root"]:
            relation |= {
                "rel_type": "m.thread",
                "event_id": found[0]["thread_root"],
                "is_falling_back": False,
            }
        content: dict[str, Any] = {"m.relates_to": relation}
        if found and not found[0]["from_me"]:
            content["m.mentions"] = {"user_ids": [found[0]["sender_id"]]}
        return content

    def _put(self, path: str, content: dict[str, Any]) -> None:
        self.http.put(f"/_matrix/client/v3/rooms/{path}", json=content).raise_for_status()

    def edit(self, room: str, event: str, text: str) -> None:
        """Replaces the words of a message the person sent."""
        content = {
            "msgtype": "m.text",
            "body": f"* {text}",
            "m.new_content": {"msgtype": "m.text", "body": text},
            "m.relates_to": {"rel_type": "m.replace", "event_id": event},
        }
        self._put(f"{quote(room, safe='')}/send/m.room.message/{uuid.uuid4().hex}", content)

    def redact(self, room: str, event: str) -> None:
        self._put(f"{quote(room, safe='')}/redact/{quote(event, safe='')}/{uuid.uuid4().hex}", {})

    def send_file(self, room: str, content: dict[str, Any]) -> None:
        self._put(f"{quote(room, safe='')}/send/m.room.message/{uuid.uuid4().hex}", content)

    def run(self) -> None:
        while not self.halt.is_set():
            try:
                self.sync_once(10000)
            except Exception as error:
                with self.ctx.bus.db.transaction() as tx:
                    tx.execute(
                        "UPDATE matrix_sync SET state = 'error', error = ? WHERE source = ?",
                        (type(error).__name__, self.source),
                    )
                log.warning("matrix_sync_failed", source=self.source, reason=type(error).__name__)
                self.halt.wait(2)
            expire_sends(self.ctx, self.source)

    def start(self) -> None:
        self.thread = threading.Thread(
            target=self.run, name=f"matrix-sync-{self.source}", daemon=True
        )
        self.thread.start()

    def stop(self) -> None:
        self.halt.set()
        if self.thread:
            self.thread.join(timeout=22)
        self.http.close()


# One reader per connected bridge, by source; and which handoff file started each.
_readers: dict[str, MatrixReader] = {}
_files: dict[Path, str] = {}
_lock = threading.RLock()
_observer: Any = None
# Tests pass a transport into the fake homeserver; the app uses real HTTP.
_transport: httpx.BaseTransport | None = None


def handoff_folder(ctx: Context) -> Path:
    return ctx.config.home / "messengers"


def connect(ctx: Context, path: Path) -> None:
    """Connects the bridge a handoff file names, or reconnects it when the file or its token
    changed. A bad file is logged and leaves that bridge disconnected; the others carry on."""
    path = path.resolve()
    with _lock:
        try:
            handoff = Handoff.read(path)
            token = Path(handoff.person_access_token_file).read_text(encoding="utf-8").strip()
        except (OSError, ValueError) as error:
            log.warning("matrix_handoff_failed", file=path.name, reason=str(error)[:200])
            disconnect(path)
            return
        current = _readers.get(_files.get(path, ""))
        if current and current.config == handoff and current.token == token:
            return  # the same file written again: nothing to do
        disconnect(path)
        if handoff.source_id in _readers:
            log.warning("matrix_handoff_failed", file=path.name, reason="source_id in use")
            return
        try:
            reader = MatrixReader(ctx, handoff, _transport)
        except (OSError, ValueError) as error:
            log.warning("matrix_handoff_failed", file=path.name, reason=str(error)[:200])
            return
        _readers[reader.source] = reader
        _files[path] = reader.source
        reader.start()
        log.info("matrix_connected", source=reader.source, file=path.name)


def disconnect(path: Path) -> None:
    """Stops a bridge's reader. Its rooms and history stay."""
    with _lock:
        source = _files.pop(path.resolve(), None)
        reader = _readers.pop(source, None) if source else None
    if reader:
        reader.stop()


def changed(ctx: Context, path: Path) -> None:
    """A file in the handoff folder was added, changed or removed."""
    path = path.resolve()
    if path.suffix == ".json":
        if path.exists():
            connect(ctx, path)
        else:
            disconnect(path)
        return
    # A token file: reconnect whichever handoff points at it.
    for handoff, source in list(_files.items()):
        reader = _readers.get(source)
        if reader and Path(reader.config.person_access_token_file).resolve() == path:
            connect(ctx, handoff)


class HandoffWatcher(FileSystemEventHandler):
    def __init__(self, ctx: Context) -> None:
        self.ctx = ctx

    def on_any_event(self, event: FileSystemEvent) -> None:
        if event.is_directory or event.event_type in ("opened", "closed", "closed_no_write"):
            return
        for raw in (event.src_path, getattr(event, "dest_path", "")):
            if raw:
                changed(self.ctx, Path(os.fsdecode(raw)))


def start(ctx: Context) -> None:
    global _observer
    folder = handoff_folder(ctx)
    folder.mkdir(parents=True, exist_ok=True)
    # The older single handoff, kept so existing setups still connect.
    path = os.environ.get("NEXUSAI_MATRIX_HANDOFF")
    if path:
        connect(ctx, Path(path))
    for found in sorted(folder.glob("*.json")):
        connect(ctx, found)
    _observer = Observer()
    _observer.schedule(HandoffWatcher(ctx), str(folder), recursive=False)
    _observer.daemon = True
    _observer.start()


def stop() -> None:
    global _observer
    if _observer is not None:
        _observer.stop()
        _observer.join(timeout=5)
        _observer = None
    for path in list(_files):
        disconnect(path)


def reader_of(source: str) -> MatrixReader | None:
    return _readers.get(source)


def mark_read(ctx: Context, room_id: int) -> None:
    rows = ctx.bus.db.fetch_all(
        "SELECT source, source_room_id FROM chat_rooms WHERE id = ?", (room_id,)
    )
    reader = reader_of(rows[0]["source"]) if rows else None
    if reader is None:
        return
    messages = ctx.bus.db.fetch_all(
        "SELECT source_message_id FROM chat_messages WHERE room = ? ORDER BY sent_at DESC, "
        "id DESC LIMIT 1",
        (room_id,),
    )
    if messages:
        reader.mark_read(rows[0]["source_room_id"], messages[0]["source_message_id"])


def deliver(ctx: Context, event: AppEvent) -> None:
    """Sends an outbox message of a Matrix source. Its echo in the next sync marks it sent."""
    outgoing = OutgoingMessage.model_validate(event.payload)
    source = store.source_of(ctx.bus.db, outgoing.source)
    if source is None or not source.settings.get("matrix"):
        return
    try:
        reader = reader_of(outgoing.source)
        if reader is None:
            raise RuntimeError("Matrix isn't connected")
        sent_id = reader.send(outgoing)
    except Exception:
        store.set_outbox_status(ctx, outgoing.id, "failed")
        raise
    store.handed_over(ctx, outgoing.id, sent_id)


def expire_sends(ctx: Context, source: str) -> None:
    """Sends the server took but never echoed back within CONFIRM_WITHIN are failed (Retry)."""
    cutoff = (datetime.now(UTC) - CONFIRM_WITHIN).isoformat()
    for row in ctx.bus.db.fetch_all(
        "SELECT id FROM chat_outbox WHERE source = ? AND status = 'waiting'"
        " AND waiting_since IS NOT NULL AND waiting_since < ?",
        (source, cutoff),
    ):
        store.set_outbox_status(ctx, row["id"], "failed")


def active_reader() -> MatrixReader | None:
    """Any connected reader (the demo scripts connect one)."""
    return next(iter(_readers.values()), None)


def messenger_source(db: Any) -> MessageSource | None:
    return next((source for source in store.sources(db) if source.settings.get("matrix")), None)


def page(db: Any) -> MessengerPage:
    """Settings › Messenger, read from where each thing lives: the source for the switches and
    room defaults, the rooms for their own choices, the outbox for what didn't send."""
    found = messenger_source(db)
    if found is None:
        return MessengerPage()
    sync = db.fetch_all("SELECT state, error FROM matrix_sync WHERE source = ?", (found.id,))
    rooms = db.fetch_all(
        "SELECT id, name, posty_rules FROM chat_rooms"
        " WHERE source = ? AND archived = 0 ORDER BY name COLLATE NOCASE",
        (found.id,),
    )
    failed = db.fetch_all(
        "SELECT o.id, o.room, r.name, o.text, o.created, o.waiting_since FROM chat_outbox o"
        " JOIN chat_rooms r ON r.id = o.room WHERE o.source = ? AND o.status = 'failed'"
        " ORDER BY o.created",
        (found.id,),
    )
    defaults = store.defaults_of(found)
    return MessengerPage(
        messenger=Messenger(
            source=found.id,
            name=found.name,
            person_id=found.identity.person_id,
            state=sync[0]["state"] if sync else "starting",
            error=sync[0]["error"] if sync else None,
            rooms=len(rooms),
            posty_tag=bool(found.settings.get("posty_tag", True)),
            posty_words=list(found.settings.get("posty_words", tagging.POSTY_WORDS)),
            defaults=defaults,
            custom_rooms=[
                CustomRoom(id=row["id"], name=row["name"])
                for row in rooms
                if row["posty_rules"] is not None
            ],
            failed=[
                FailedSend(
                    id=row["id"],
                    room=row["room"],
                    room_name=row["name"],
                    text=row["text"],
                    created=row["created"],
                    unconfirmed=row["waiting_since"] is not None,
                )
                for row in failed
            ],
        )
    )


def set_messenger(ctx: Context, command: SetMessenger) -> None:
    found = store.source_of(ctx.bus.db, command.source)
    if found is None or not found.settings.get("matrix"):
        raise CommandError("messages.no_messenger", "That messenger isn't connected.", 404)
    settings = dict(found.settings)
    if command.posty_tag is not None:
        settings["posty_tag"] = command.posty_tag
    if command.posty_words is not None:
        settings["posty_words"] = [word.strip() for word in command.posty_words if word.strip()]
    if command.defaults is not None:
        settings["posty_defaults"] = command.defaults.model_dump()
    store.save_source(ctx, found.model_copy(update={"settings": settings}))


def _message(ctx: Context, identifier: int) -> Any:
    rows = ctx.bus.db.fetch_all(
        "SELECT m.*, r.source_room_id, r.source FROM chat_messages m"
        " JOIN chat_rooms r ON r.id = m.room WHERE m.id = ? AND m.deleted_at IS NULL",
        (identifier,),
    )
    if not rows:
        raise CommandError("messages.gone", "That message isn't there any more.", 404)
    return rows[0]


def _own(ctx: Context, identifier: int) -> tuple[Any, MatrixReader]:
    """A message the person wrote, in a chat they can post in, and the way to change it."""
    row = _message(ctx, identifier)
    found = store.get_room(ctx.bus.db, row["room"])
    manifest = store.source_of(ctx.bus.db, row["source"])
    reader = _readers.get(row["source"])
    if not row["from_me"] or not store.room_can_send(found, manifest):
        raise CommandError("messages.not_yours", "You can't change that message.", 409)
    if reader is None:
        raise CommandError("messages.offline", "The messenger isn't connected.", 409)
    return row, reader


def change(ctx: Context, identifier: int, text: str | None) -> None:
    """Edits the person's message, or deletes it when there are no new words."""
    row, reader = _own(ctx, identifier)
    try:
        if text is None:
            reader.redact(row["source_room_id"], row["source_message_id"])
        else:
            reader.edit(row["source_room_id"], row["source_message_id"], text.strip())
    except httpx.HTTPError as error:
        raise CommandError(
            "messages.change_failed", "The messenger didn't take the change. Try again.", 502
        ) from error


def forward(ctx: Context, identifier: int, room: int, line: str) -> None:
    """A copy of a message in another chat, saying who first wrote it. Files go along within the
    same messenger."""
    row = _message(ctx, identifier)
    target = store.get_room(ctx.bus.db, room)
    who = str(
        store.owner_name(ctx.bus.db, row["source"])[1]
        if row["from_me"]
        else row["sender_name"] or row["sender_id"]
    )
    content = json.loads(row["raw"] or "{}").get("content", {})
    reader = _readers.get(target["source"])
    carries = (
        row["kind"] != "text" and row["source"] == target["source"] and reader is not None
    ) and bool(content.get("url"))
    said = [f"Forwarded from {who}", "" if carries else row["text"], line.strip()]
    store.queue_send(
        ctx, room, "\n".join(filter(None, said)), None, by_person=True, forwarded_from=who
    )
    if carries and reader is not None:
        copy = {k: v for k, v in content.items() if k not in ("m.relates_to", "m.mentions")}
        try:
            reader.send_file(target["source_room_id"], copy | {FORWARDED: who})
        except httpx.HTTPError as error:
            raise CommandError(
                "messages.change_failed", "The file didn't go. Try again.", 502
            ) from error
