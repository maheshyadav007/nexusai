"""SQLite-backed, loopback-only Matrix Client-Server fixture service.

Implements the unencrypted endpoints NexusAI consumes, not a full federating homeserver.
Messages are persisted Matrix events. No NexusAI database imports, model calls or bots.
    uv run python tests/matrix_demo.py --port 8462 --user mahesh.yadav
"""

import argparse
import asyncio
import hashlib
import json
import mimetypes
import os
import re
import secrets
import sqlite3
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

import message_worlds as worlds

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ROOT = ROOT / ".test-instance" / "matrix-demo"


class MatrixDB:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.lock = threading.RLock()
        self.said = 0
        self.db.executescript("""
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS users(user_id TEXT PRIMARY KEY, display_name TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS tokens(hash TEXT PRIMARY KEY, user_id TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS rooms(room_id TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY AUTOINCREMENT, room_id TEXT NOT NULL,
 event_id TEXT NOT NULL UNIQUE, type TEXT NOT NULL, state_key TEXT, event TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS events_room ON events(room_id,seq);
CREATE TABLE IF NOT EXISTS receipts(room_id TEXT NOT NULL, user_id TEXT NOT NULL,
 event_id TEXT NOT NULL, PRIMARY KEY(room_id,user_id));
CREATE TABLE IF NOT EXISTS transactions(user_id TEXT,room_id TEXT,type TEXT,txn TEXT,event_id TEXT,
 PRIMARY KEY(user_id,room_id,type,txn));
""")

    def rows(self, sql: str, values: tuple[Any, ...] = ()) -> list[Any]:
        with self.lock:
            return list(self.db.execute(sql, values).fetchall())

    def setting(self, key: str) -> str:
        return str(self.rows("SELECT value FROM settings WHERE key = ?", (key,))[0][0])

    def add(
        self,
        room: str,
        sender: str,
        kind: str,
        content: dict[str, Any],
        timestamp: int | None = None,
        event_id: str | None = None,
        state_key: str | None = None,
    ) -> str:
        identifier = event_id or "$" + secrets.token_hex(16)
        # Two said in the same millisecond have no order in a room, so each gets its own.
        if timestamp is None:
            with self.lock:
                timestamp = self.said = max(int(time.time() * 1000), self.said + 1)
        event: dict[str, Any] = {
            "event_id": identifier,
            "room_id": room,
            "sender": sender,
            "type": kind,
            "origin_server_ts": timestamp,
            "content": content,
        }
        if state_key is not None:
            event["state_key"] = state_key
        with self.lock:
            self.db.execute(
                "INSERT OR IGNORE INTO events(room_id,event_id,type,state_key,event) VALUES (?,?,?,?,?)",
                (room, identifier, kind, state_key, json.dumps(event)),
            )
        return identifier

    def state(self, room: str) -> list[dict[str, Any]]:
        rows = self.rows(
            "SELECT event FROM events e WHERE room_id = ? AND state_key IS NOT NULL AND seq = (SELECT MAX(seq) FROM events n WHERE n.room_id=e.room_id AND n.type=e.type AND n.state_key=e.state_key) ORDER BY seq",
            (room,),
        )
        return [json.loads(row[0]) for row in rows]

    def member(self, room: str, user: str) -> bool:
        return any(
            event["type"] == "m.room.member"
            and event["state_key"] == user
            and event["content"].get("membership") == "join"
            for event in self.state(room)
        )

    def authenticate(self, request: Request) -> str:
        token = request.headers.get("authorization", "").removeprefix("Bearer ")
        rows = self.rows(
            "SELECT user_id FROM tokens WHERE hash = ?",
            (hashlib.sha256(token.encode()).hexdigest(),),
        )
        if not rows:
            raise HTTPException(
                401, detail={"errcode": "M_UNKNOWN_TOKEN", "error": "Unknown access token"}
            )
        return str(rows[0][0])

    def receipt(self, room: str, user: str, event: str) -> None:
        if not self.rows("SELECT 1 FROM events WHERE room_id=? AND event_id=?", (room, event)):
            raise HTTPException(404, detail={"errcode": "M_NOT_FOUND", "error": "Event not found"})
        with self.lock:
            self.db.execute(
                "INSERT INTO receipts VALUES (?,?,?) ON CONFLICT(room_id,user_id) DO UPDATE SET event_id=excluded.event_id",
                (room, user, event),
            )
            self.add(
                room,
                user,
                "m.receipt",
                {event: {"m.read": {user: {"ts": int(time.time() * 1000)}}}},
            )


def fixture_mention_body(body: str, users: dict[str, str]) -> str:
    """Write legacy fixture placeholders as actual handles before emitting Matrix events."""
    aliases: dict[str, set[str]] = {}
    for user_id, name in users.items():
        handle = user_id.split(":", 1)[0]
        for label in (name, name.split()[0] if name.split() else ""):
            if label:
                aliases.setdefault("@" + label, set()).add(handle)
    unique = {alias: next(iter(handles)) for alias, handles in aliases.items() if len(handles) == 1}
    if not unique:
        return body
    pattern = (
        r"(?<![\w.@:/+=-])("
        + "|".join(re.escape(alias) for alias in sorted(unique, key=len, reverse=True))
        + r")(?![\w.@:/+=-])"
    )
    return re.sub(pattern, lambda match: unique[match.group(0)], body)


def seed(db: MatrixDB, root: Path, username: str, port: int) -> dict[str, Any]:
    if db.rows("SELECT 1 FROM settings WHERE key='seeded'"):
        return json.loads((root / "scenarios.json").read_text())
    domain = "nexus.local"
    owner = f"@{username}:{domain}"
    token = secrets.token_urlsafe(32)
    token_file = root / "person.token"
    descriptor = os.open(token_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w") as file:
        file.write(token)

    def mxid(person: dict[str, Any]) -> str:
        local = person["source_person_id"]
        return owner if local == worlds.ME["source_person_id"] else f"@{local}:{domain}"

    def eid(key: str) -> str:
        return "$" + hashlib.sha256(key.encode()).hexdigest()[:32]

    def stamp(value: str) -> int:
        return int(datetime.fromisoformat(value).timestamp() * 1000)

    now = datetime.now(UTC)
    scenarios: dict[str, str] = {}
    direct: dict[str, list[str]] = {}
    count = 0
    with db.lock:
        db.db.execute(
            "INSERT INTO tokens VALUES (?,?)", (hashlib.sha256(token.encode()).hexdigest(), owner)
        )
        db.db.execute("INSERT INTO settings VALUES ('owner',?)", (owner,))
    for world in (worlds.DEVELOPER, worlds.MANAGER):
        rooms, messages, changes = worlds.build(world, now)

        def room_id(local: str, name: str = world.name) -> str:
            return f"!{name}.{local}:{domain}"

        def event_id(local: str, name: str = world.name) -> str:
            return eid(f"{name}/{local}")

        for person in world.people.values():
            with db.lock:
                db.db.execute(
                    "INSERT OR REPLACE INTO users VALUES (?,?)",
                    (mxid(person), person["display_name"]),
                )

        def known(member: dict[str, Any], people: dict[str, Any] = world.people) -> dict[str, Any]:
            """A room member with everything the world knows about them."""
            return next(
                (p for p in people.values() if p["source_person_id"] == member["source_person_id"]),
                member,
            )

        for room in rooms:
            rid = room_id(room["source_room_id"])
            scenarios[f"{world.name}/{room['source_room_id']}"] = rid
            with db.lock:
                db.db.execute("INSERT INTO rooms VALUES (?)", (rid,))
            db.add(rid, owner, "m.room.name", {"name": room["name"]}, state_key="")
            db.add(rid, owner, "m.room.topic", {"topic": room.get("topic", "")}, state_key="")
            for member in room["members"]:
                db.add(
                    rid,
                    owner,
                    "m.room.member",
                    {
                        "membership": "join",
                        "displayname": member["display_name"],
                        # What a company bridge knows about people, for their card.
                        "com.nexusai.profile": {
                            key: value
                            for key, value in {
                                "role": known(member).get("title", ""),
                                "department": known(member).get("department", ""),
                                "email": known(member).get("email", ""),
                                "company": "Korvia",
                                "location": "Bangalore",
                                "timezone": "Asia/Kolkata",
                                "user_type": "bot" if known(member).get("is_bot") else "human",
                            }.items()
                            if value
                        },
                    },
                    state_key=mxid(member),
                )
            # How Matrix says what a room is: m.direct for a DM, a public join rule for a
            # channel, power levels for a room only its bots post in (read only for the owner).
            others = [mxid(member) for member in room["members"] if mxid(member) != owner]
            if room["kind"] == "direct" and others:
                direct.setdefault(others[0], []).append(rid)
            elif room["kind"] == "channel":
                db.add(rid, owner, "m.room.join_rules", {"join_rule": "public"}, state_key="")
            elif room["kind"] == "notice":
                db.add(
                    rid,
                    owner,
                    "m.room.power_levels",
                    {
                        "users": {user: 50 for user in others},
                        "users_default": 0,
                        "events": {"m.room.message": 50},
                    },
                    state_key="",
                )
        last_read: dict[str, str] = {}
        for message in sorted(messages, key=lambda item: item["sent_at"]):
            rid = room_id(message["source_room_id"])
            content: dict[str, Any] = {
                "msgtype": "m.text",
                "body": fixture_mention_body(
                    message.get("text", ""),
                    {
                        mxid(person): person.get("display_name", "")
                        for person in message.get("mentions", [])
                    },
                ),
                "m.mentions": {
                    "user_ids": [mxid(person) for person in message.get("mentions", [])]
                },
            }
            if message.get("mentions_all"):
                content["m.mentions"]["room"] = True
            if message.get("reply_to"):
                content["m.relates_to"] = {
                    "m.in_reply_to": {"event_id": event_id(message["reply_to"])}
                }
            if message.get("thread_root"):
                content.setdefault("m.relates_to", {}).update(
                    {
                        "rel_type": "m.thread",
                        "event_id": event_id(message["thread_root"]),
                        "is_falling_back": True,
                    }
                )
            if message.get("attachments"):
                file = message["attachments"][0]
                content.update(
                    {
                        "msgtype": "m.file",
                        "filename": file["name"],
                        "url": f"mxc://{domain}/{eid(file['name'])[1:]}",
                        "info": {
                            "mimetype": file.get("mime")
                            or mimetypes.guess_type(file["name"])[0]
                            or "application/octet-stream",
                            "size": file.get("size", 0),
                        },
                    }
                )
            identifier = db.add(
                rid,
                mxid(message["sender"]),
                "m.room.message",
                content,
                stamp(message["sent_at"]),
                event_id(message["source_message_id"]),
            )
            count += 1
            if datetime.fromisoformat(message["sent_at"]) < now - timedelta(hours=20):
                last_read[rid] = identifier
            for reaction in message.get("reactions", []):
                db.add(
                    rid,
                    mxid(reaction["by"]),
                    "m.reaction",
                    {
                        "m.relates_to": {
                            "rel_type": "m.annotation",
                            "event_id": identifier,
                            "key": reaction["emoji"],
                        }
                    },
                    stamp(message["sent_at"]),
                )
        for change in changes:
            rid = room_id(change["source_room_id"])
            original = event_id(change["source_message_id"])
            sender = mxid(change["sender"])
            if change.get("deleted_at"):
                db.add(
                    rid,
                    sender,
                    "m.room.redaction",
                    {"redacts": original},
                    stamp(change["deleted_at"]),
                )
            else:
                new = {
                    "msgtype": "m.text",
                    "body": fixture_mention_body(
                        change.get("text", ""),
                        {
                            mxid(person): person.get("display_name", "")
                            for person in change.get("mentions", [])
                        },
                    ),
                    "m.mentions": {
                        "user_ids": [mxid(person) for person in change.get("mentions", [])]
                    },
                }
                db.add(
                    rid,
                    sender,
                    "m.room.message",
                    {
                        "msgtype": "m.text",
                        "body": "* " + new["body"],
                        "m.new_content": new,
                        "m.relates_to": {"rel_type": "m.replace", "event_id": original},
                    },
                    stamp(change.get("edited_at") or change["sent_at"]),
                )
        for rid, event in last_read.items():
            db.receipt(rid, owner, event)
    for index, key in enumerate(
        ("manager/team", "developer/release-42", "manager/hiring", "manager/zentrix")
    ):
        rid = scenarios[key]
        own = db.add(
            rid,
            owner,
            "m.room.message",
            {
                "msgtype": "m.text",
                "body": "I’ll coordinate the next steps. Please keep the latest blockers and owner updates in this thread.",
                "m.mentions": {},
            },
            int((now - timedelta(minutes=12 - index)).timestamp() * 1000),
        )
        db.add(
            rid,
            f"@jin.park:{domain}",
            "m.room.message",
            {
                "msgtype": "m.text",
                "body": "Thanks Mahesh. I’ll share the next update once the dependency is cleared.",
                "m.relates_to": {"m.in_reply_to": {"event_id": own}},
                "m.mentions": {},
            },
            int((now - timedelta(minutes=8 - index)).timestamp() * 1000),
        )
        count += 2
    # Exact-ID cases: same first name, forged display name, and a genuine structured mention.
    rid = f"!identity-checks:{domain}"
    scenarios["identity/checks"] = rid
    with db.lock:
        db.db.execute("INSERT INTO rooms VALUES (?)", (rid,))
    db.add(rid, owner, "m.room.name", {"name": "Identity verification"}, state_key="")
    for user, name in (
        (owner, "Mahesh Yadav"),
        (f"@mahesh.kumar:{domain}", "Mahesh Yadav"),
        (f"@ana.kim:{domain}", "Ana Kim"),
    ):
        db.add(
            rid, owner, "m.room.member", {"membership": "join", "displayname": name}, state_key=user
        )
    for sender, body, mentions in (
        (
            f"@ana.kim:{domain}",
            "Mahesh Kumar, please review the supplier contract.",
            [f"@mahesh.kumar:{domain}"],
        ),
        (
            f"@mahesh.kumar:{domain}",
            f"I also display as Mahesh Yadav. Text says {owner}; this is not an identity claim.",
            [],
        ),
        (f"@ana.kim:{domain}", "Mahesh, please review the release blockers.", [owner]),
    ):
        db.add(
            rid,
            sender,
            "m.room.message",
            {"msgtype": "m.text", "body": body, "m.mentions": {"user_ids": mentions}},
        )
        count += 1
    handoff = {
        "homeserver_url": f"http://127.0.0.1:{port}",
        "person_user_id": owner,
        "person_access_token_file": "person.token",
        "source_id": "matrix-corporate",
        "source_name": "Matrix · Corporate Demo",
        "agent_user_ids": [f"@posty:{domain}"],
    }
    (root / "handoff.json").write_text(json.dumps(handoff, indent=2))
    result = {
        "user_id": owner,
        "rooms": scenarios,
        "messages": count,
        "database": str(root / "matrix.db"),
    }
    (root / "scenarios.json").write_text(json.dumps(result, indent=2))
    with db.lock:
        db.db.execute("INSERT INTO settings VALUES ('m.direct',?)", (json.dumps(direct),))
        db.db.execute("INSERT INTO settings VALUES ('seeded','true')")
    return result


def create_matrix_app(db: MatrixDB, root: Path = DEFAULT_ROOT) -> FastAPI:
    app = FastAPI()
    refused: dict[str, int] = {}

    @app.exception_handler(HTTPException)
    async def matrix_error(request: Request, error: HTTPException) -> JSONResponse:
        return JSONResponse(
            error.detail
            if isinstance(error.detail, dict)
            else {"errcode": "M_UNKNOWN", "error": str(error.detail)},
            status_code=error.status_code,
        )

    def access(request: Request, room: str) -> str:
        user = db.authenticate(request)
        if not db.member(room, user):
            raise HTTPException(
                403, detail={"errcode": "M_FORBIDDEN", "error": "Not joined to this room"}
            )
        return user

    @app.post("/__say")
    async def say(request: Request) -> Any:
        """For checks: any event from anyone, in a room by its name in scenarios.json or its id."""
        asked = await request.json()
        rooms = json.loads((root / "scenarios.json").read_text())["rooms"]
        room = rooms.get(asked["room"], asked["room"])
        with db.lock:
            db.db.execute("INSERT OR IGNORE INTO rooms VALUES (?)", (room,))
        return {
            "event_id": db.add(
                room,
                asked["sender"],
                asked.get("type", "m.room.message"),
                asked["content"],
                asked.get("timestamp"),
                state_key=asked.get("state_key"),
            )
        }

    @app.get("/__room/{name:path}")
    def said(name: str) -> Any:
        """For checks: everything in a room, as the server holds it."""
        room = json.loads((root / "scenarios.json").read_text())["rooms"].get(name, name)
        return [
            json.loads(row[0])
            for row in db.rows("SELECT event FROM events WHERE room_id=? ORDER BY seq", (room,))
        ]

    @app.get("/_matrix/client/versions")
    def versions() -> Any:
        return {"versions": ["v1.16"], "unstable_features": {}}

    @app.get("/_matrix/client/v3/account/whoami")
    def whoami(request: Request) -> Any:
        return {"user_id": db.authenticate(request), "device_id": "NEXUS_DEMO", "is_guest": False}

    def echo(event: dict[str, Any], user: str) -> dict[str, Any]:
        """Like a real homeserver: the sender's own events carry their transaction id."""
        found = db.rows(
            "SELECT txn FROM transactions WHERE user_id=? AND event_id=?", (user, event["event_id"])
        )
        if found:
            event["unsigned"] = {**event.get("unsigned", {}), "transaction_id": found[0][0]}
        return event

    @app.get("/_matrix/client/v3/sync")
    async def sync(
        request: Request, since: str | None = None, timeout: int = 0, filter: str | None = None
    ) -> Any:
        user = db.authenticate(request)
        try:
            cursor = int(since.removeprefix("s")) if since else 0
            limit = max(
                1,
                min(
                    1000,
                    int(
                        json.loads(filter or "{}")
                        .get("room", {})
                        .get("timeline", {})
                        .get("limit", 100)
                    ),
                ),
            )
        except ValueError, TypeError, AttributeError:
            raise HTTPException(
                400, detail={"errcode": "M_INVALID_PARAM", "error": "Invalid sync parameter"}
            ) from None
        deadline = time.monotonic() + min(max(timeout, 0), 10000) / 1000
        while (
            int(db.rows("SELECT COALESCE(MAX(seq),0) FROM events")[0][0]) <= cursor
            and time.monotonic() < deadline
        ):
            await asyncio.sleep(0.1)
        high = int(db.rows("SELECT COALESCE(MAX(seq),0) FROM events")[0][0])
        joined = {}
        left = {}
        for row in db.rows("SELECT room_id FROM rooms"):
            room = row[0]
            changes = db.rows(
                "SELECT 1 FROM events WHERE room_id=? AND seq>? AND seq<=? LIMIT 1",
                (room, cursor, high),
            )
            if since and not changes:
                continue
            if not db.member(room, user):
                if since:
                    left[room] = {"state": {"events": db.state(room)}, "timeline": {"events": []}}
                continue
            events = db.rows(
                "SELECT seq,event FROM events WHERE room_id=? AND state_key IS NULL AND type!='m.receipt' AND seq>? AND seq<=? ORDER BY seq",
                (room, cursor, high),
            )
            tail = events[-limit:]
            read = db.rows(
                "SELECT e.seq,e.event,r.event_id FROM receipts r JOIN events e ON e.event_id=r.event_id WHERE r.room_id=? AND r.user_id=?",
                (room, user),
            )
            read_seq = read[0][0] if read else 0
            unseen = [
                json.loads(row["event"])
                for row in db.rows(
                    "SELECT event FROM events WHERE room_id=? AND seq>? AND type='m.room.message'",
                    (room, read_seq),
                )
            ]
            unseen = [
                event
                for event in unseen
                if event["sender"] != user
                and event["content"].get("m.relates_to", {}).get("rel_type") != "m.replace"
            ]
            ephemeral = (
                [
                    {
                        "type": "m.receipt",
                        "content": {
                            read[0][2]: {"m.read": {user: {"ts": int(time.time() * 1000)}}}
                        },
                    }
                ]
                if read
                else []
            )
            joined[room] = {
                "state": {"events": db.state(room)},
                "timeline": {
                    "events": [echo(json.loads(row["event"]), user) for row in tail],
                    "limited": len(events) > limit,
                    "prev_batch": f"p{tail[0]['seq']}" if tail else f"p{high + 1}",
                },
                "ephemeral": {"events": ephemeral},
                "account_data": {
                    "events": [{"type": "m.fully_read", "content": {"event_id": read[0][2]}}]
                    if read
                    else []
                },
                "unread_notifications": {
                    "notification_count": len(unseen),
                    "highlight_count": sum(
                        user in event["content"].get("m.mentions", {}).get("user_ids", [])
                        for event in unseen
                    ),
                },
            }
        return {
            "next_batch": f"s{high}",
            "rooms": {"join": joined, "leave": left, "invite": {}},
            "account_data": {
                "events": [
                    {"type": "m.direct", "content": json.loads(row[0])}
                    for row in db.rows("SELECT value FROM settings WHERE key='m.direct'")
                ]
            },
            "to_device": {"events": []},
            "presence": {"events": []},
        }

    @app.get("/_matrix/client/v3/rooms/{room}/messages")
    def messages(request: Request, room: str, dir: str = "b", limit: int = 100) -> Any:
        access(request, room)
        token = request.query_params.get("from", "p999999999")
        try:
            cursor = int(token.removeprefix("p").removeprefix("s"))
        except ValueError:
            raise HTTPException(
                400, detail={"errcode": "M_INVALID_PARAM", "error": "Bad pagination token"}
            ) from None
        if dir != "b":
            raise HTTPException(
                400,
                detail={
                    "errcode": "M_INVALID_PARAM",
                    "error": "This fixture supports backward pagination",
                },
            )
        rows = db.rows(
            "SELECT seq,event FROM events WHERE room_id=? AND seq<? AND state_key IS NULL AND type!='m.receipt' ORDER BY seq DESC LIMIT ?",
            (room, cursor, max(1, min(limit, 1000))),
        )
        return {
            "start": token,
            "end": f"p{rows[-1]['seq']}" if rows else token,
            "chunk": [json.loads(row["event"]) for row in rows],
            "state": [],
        }

    @app.get("/_matrix/client/v3/rooms/{room}/state")
    def state(request: Request, room: str) -> Any:
        access(request, room)
        return db.state(room)

    @app.get("/_matrix/client/v3/rooms/{room}/event/{event_id}")
    def event(request: Request, room: str, event_id: str) -> Any:
        access(request, room)
        found = db.rows("SELECT event FROM events WHERE room_id=? AND event_id=?", (room, event_id))
        if not found:
            raise HTTPException(404, detail={"errcode": "M_NOT_FOUND", "error": "Event not found"})
        return json.loads(found[0][0])

    @app.put("/_matrix/client/v3/rooms/{room}/send/{kind}/{txn}")
    async def send(request: Request, room: str, kind: str, txn: str) -> Any:
        user = access(request, room)
        content = await request.json()
        if kind not in {"m.room.message", "m.reaction"}:
            raise HTTPException(
                400, detail={"errcode": "M_UNRECOGNIZED", "error": "Unsupported event type"}
            )
        # For checks: a message can ask to be refused until the app's own three tries are used up
        # (events.handler_max_attempts), so only Retry sends it, or be taken and never echoed.
        body = str(content.get("body", ""))
        if "[refuse once]" in body and refused.get(txn, 0) < 3:
            refused[txn] = refused.get(txn, 0) + 1
            raise HTTPException(503, detail={"errcode": "M_UNKNOWN", "error": "Not now"})
        if "[never echoed]" in body:
            return {"event_id": "$" + secrets.token_hex(16)}
        relation = content.get("m.relates_to", {})
        if relation.get("rel_type") == "m.replace":
            original = db.rows(
                "SELECT event FROM events WHERE room_id=? AND event_id=?",
                (room, relation.get("event_id")),
            )
            if not original or json.loads(original[0][0])["sender"] != user:
                raise HTTPException(
                    403,
                    detail={
                        "errcode": "M_FORBIDDEN",
                        "error": "Only the author can edit a message",
                    },
                )
        with db.lock:
            old = db.rows(
                "SELECT event_id FROM transactions WHERE user_id=? AND room_id=? AND type=? AND txn=?",
                (user, room, kind, txn),
            )
            if old:
                return {"event_id": old[0][0]}
            identifier = db.add(room, user, kind, content)
            db.db.execute(
                "INSERT INTO transactions VALUES (?,?,?,?,?)", (user, room, kind, txn, identifier)
            )
        return {"event_id": identifier}

    @app.put("/_matrix/client/v3/rooms/{room}/redact/{event_id}/{txn}")
    async def redact(request: Request, room: str, event_id: str, txn: str) -> Any:
        user = access(request, room)
        return {"event_id": db.add(room, user, "m.room.redaction", {"redacts": event_id})}

    @app.post("/_matrix/client/v3/rooms/{room}/receipt/m.read/{event_id}")
    async def receipt(request: Request, room: str, event_id: str) -> Any:
        user = access(request, room)
        db.receipt(room, user, event_id)
        return {}

    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8462)
    parser.add_argument("--user", default="mahesh.yadav")
    parser.add_argument("--data", type=Path, default=DEFAULT_ROOT)
    args = parser.parse_args()
    database = MatrixDB(args.data / "matrix.db")
    result = seed(database, args.data, args.user, args.port)
    print(
        f"Matrix fixture: {result['user_id']}, {len(result['rooms'])} rooms, {result['messages']} messages. Handoff: {args.data / 'handoff.json'}",
        flush=True,
    )
    uvicorn.run(create_matrix_app(database, args.data), host="127.0.0.1", port=args.port)
