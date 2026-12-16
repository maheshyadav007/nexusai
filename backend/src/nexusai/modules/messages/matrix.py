"""Local Matrix Client-Server reader. The homeserver database is never opened by NexusAI.

A handoff file supplies the loopback URL, exact owner MXID and token-file location. State,
raw events and the sync cursor survive restarts; ingestion is replay-safe before the cursor
advances. No discovery, remote media fetching, encryption or source-messenger sending.
"""

import hashlib
import ipaddress
import json
import os
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit

import httpx
import structlog
from pydantic import BaseModel, Field

from nexusai.contracts.messages import IngestBatch, MessageSource, SourceIdentity
from nexusai.kernel.database import Migration
from nexusai.kernel.module import Context
from nexusai.modules.messages import store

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
        return result


def iso(timestamp: int | float) -> str:
    return datetime.fromtimestamp(timestamp / 1000, UTC).isoformat()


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
            ],
            identity=SourceIdentity(person_id=identity["user_id"]),
            reply_where="nexusai",
            settings={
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
                            **{"from": token, "dir": "b", "limit": 100},
                        )
                        chunk = page.get("chunk", [])
                        events = list(reversed(chunk)) + events
                        end = page.get("end")
                        if not chunk or not end or end == token:
                            break
                        token = end
                self.import_room(room_id, joined, events)
            # Leaving a room removes it from the live list, retaining its local history.
            for room_id in data.get("rooms", {}).get("leave", {}):
                with self.ctx.bus.db.transaction() as tx:
                    tx.execute(
                        "UPDATE chat_rooms SET archived = 1 WHERE source = ? AND source_room_id "
                        "= ?",
                        (self.source, room_id),
                    )
            with self.ctx.bus.db.transaction() as tx:
                tx.execute(
                    "UPDATE matrix_sync SET next_batch = ?, state = 'live', error = NULL WHERE "
                    "source = ?",
                    (next_batch, self.source),
                )
            return next_batch

    def import_room(self, room: str, joined: dict[str, Any], events: list[dict[str, Any]]) -> None:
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
            raise ValueError(
                "Encrypted Matrix rooms require a decrypting client; "
                "no plaintext import was attempted"
            )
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

        name = (
            next(
                (
                    event.get("content", {}).get("name")
                    for event in states
                    if event["type"] == "m.room.name"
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
        redacted = {
            event.get("redacts", event.get("content", {}).get("redacts")): event
            for event in raw
            if event["type"] == "m.room.redaction"
        }
        messages: list[dict[str, Any]] = []
        for original in raw:
            if (
                original["type"] != "m.room.message"
                or original.get("content", {}).get("m.relates_to", {}).get("rel_type")
                == "m.replace"
            ):
                continue
            event_id = original["event_id"]
            content = original.get("content", {})
            edited_at = None
            for edit in raw:
                relation = edit.get("content", {}).get("m.relates_to", {})
                if (
                    edit["event_id"] not in redacted
                    and edit["type"] == "m.room.message"
                    and relation.get("rel_type") == "m.replace"
                    and relation.get("event_id") == event_id
                    and edit["sender"] == original["sender"]
                ):
                    content = edit.get("content", {}).get("m.new_content", content)
                    edited_at = iso(edit["origin_server_ts"])
            # A redaction of an edit can restore an earlier revision, at the redaction's time.
            for edit in raw:
                if (
                    edit["event_id"] in redacted
                    and edit.get("content", {}).get("m.relates_to", {}).get("event_id") == event_id
                ):
                    edited_at = iso(redacted[edit["event_id"]]["origin_server_ts"])
            relation = content.get("m.relates_to", {})
            mentions = content.get("m.mentions", {})
            text = str(content.get("body", ""))
            reply_to = relation.get("m.in_reply_to", {}).get("event_id")
            if reply_to and text.startswith("> ") and "\n\n" in text:
                text = text.split("\n\n", 1)[1]
            reactions = [
                {
                    "emoji": event.get("content", {}).get("m.relates_to", {}).get("key", ""),
                    "by": person(event["sender"]),
                }
                for event in raw
                if event["type"] == "m.reaction"
                and event["event_id"] not in redacted
                and event.get("content", {}).get("m.relates_to", {}).get("event_id") == event_id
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
                }
            )
        batch = IngestBatch.model_validate(
            {
                "source": self.source,
                "rooms": [
                    {
                        "source_room_id": room,
                        "name": name,
                        "topic": topic,
                        "members": [
                            person(user)
                            for user, member in members.items()
                            if member.get("membership") == "join"
                        ],
                        "meta": {
                            "matrix": True,
                            "matrix_unread": joined.get("unread_notifications", {}),
                        },
                    }
                ],
                "people": [person(user) for user in members],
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
            matching = next((event for event in raw if event["event_id"] == read_event), None)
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

    def start(self) -> None:
        self.thread = threading.Thread(target=self.run, name="matrix-sync", daemon=True)
        self.thread.start()

    def stop(self) -> None:
        self.halt.set()
        if self.thread:
            self.thread.join(timeout=22)
        self.http.close()


_reader: MatrixReader | None = None


def start(ctx: Context) -> None:
    global _reader
    path = os.environ.get("NEXUSAI_MATRIX_HANDOFF")
    if path:
        _reader = MatrixReader(ctx, Handoff.read(Path(path)))
        _reader.start()


def stop() -> None:
    global _reader
    if _reader:
        _reader.stop()
        _reader = None


def mark_read(ctx: Context, room_id: int) -> None:
    if _reader is None:
        return
    rows = ctx.bus.db.fetch_all(
        "SELECT source, source_room_id FROM chat_rooms WHERE id = ?", (room_id,)
    )
    if rows and rows[0]["source"] == _reader.source:
        messages = ctx.bus.db.fetch_all(
            "SELECT source_message_id FROM chat_messages WHERE room = ? ORDER BY sent_at DESC, "
            "id DESC LIMIT 1",
            (room_id,),
        )
        if messages:
            _reader.mark_read(rows[0]["source_room_id"], messages[0]["source_message_id"])


def active_reader() -> MatrixReader | None:
    return _reader
