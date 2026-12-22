"""A fake message source, for tests and as a dev tool, like fake_mail.py (SUBAGENTS_RESEARCH_
MESSAGES_PLAN C8). It speaks only the `messages.ingest` contract, over either transport: files in
Home/messages/inbox/<source>/ or a push call to the local API. Its capabilities are set per source,
so one can act like Knox (no sending) and another like Telegram (sending, threads, reactions).

    uv run python tests/fake_messages.py --home <Home> --source knox-fake --rooms 3 --messages 200
"""

import argparse
import json
import random
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

ME = {"source_person_id": "u-me", "display_name": "Mahesh Yadav", "handle": "myadav"}
ANA = {"source_person_id": "u-ana", "display_name": "Ana Kim", "handle": "ana"}
JIN = {"source_person_id": "u-jin", "display_name": "Jin Park", "handle": "jin"}
BOT = {"source_person_id": "u-bot", "display_name": "Posty", "handle": "posty_bot"}
PEOPLE = [ME, ANA, JIN, BOT]
# Earlier today, as live messages are: older than a day, they'd start nothing.
START = datetime.now(UTC).replace(microsecond=0) - timedelta(hours=12)
WORDS = [
    "BOM 확인 부탁드립니다",
    "release candidate is ready",
    "회의는 3시에 시작합니다",
    "can you check the PLM sync?",
    "로그 공유드려요 🙏",
    "```\nerror: timeout after 30s\n```",
    "LGTM, merging",
    "다음 주에 다시 이야기해요",
]


def source(
    identifier: str,
    transport: str,
    capabilities: list[str],
    name: str | None = None,
    reply_where: str = "nexusai",
) -> dict[str, Any]:
    return {
        "id": identifier,
        "name": name or identifier.replace("-", " ").title(),
        "transport": transport,
        "capabilities": capabilities,
        "identity": {
            "person_id": ME["source_person_id"],
            "display_name": ME["display_name"],
            "handles": [ME["handle"]],
        },
        "installs": ["company"] if "send" not in capabilities else ["personal"],
        "reply_where": reply_where,
    }


KNOX_LIKE = ["threads", "replies", "edits", "deletes", "reactions", "mentions", "attachments"]
TELEGRAM_LIKE = [*KNOX_LIKE, "polls", "send"]


def room(identifier: str, name: str, kind: str = "group") -> dict[str, Any]:
    return {
        "source_room_id": identifier,
        "name": name,
        "kind": kind,
        "members": [ME, ANA, JIN],
    }


def message(
    identifier: str,
    room_id: str,
    sender: dict[str, Any],
    text: str,
    minutes: float = 0,
    **extra: Any,
) -> dict[str, Any]:
    return {
        "source_message_id": identifier,
        "source_room_id": room_id,
        "sender": sender,
        "sent_at": (START + timedelta(minutes=minutes)).isoformat(),
        "text": text,
        **extra,
    }


def batch(
    source_id: str,
    rooms: list[dict[str, Any]],
    messages: list[dict[str, Any]],
    people: list[dict[str, Any]] | None = None,
    batch_id: str | None = None,
) -> dict[str, Any]:
    return {
        "source": source_id,
        "batch_id": batch_id or uuid.uuid4().hex,
        "rooms": rooms,
        "people": people if people is not None else [dict(p) for p in PEOPLE],
        "messages": messages,
    }


def write_inbox(home: Path, source_id: str, payload: dict[str, Any], name: str) -> Path:
    """As a plugin writes: a temporary name, then renamed, so it's never read half written."""
    folder = home / "messages" / "inbox" / source_id
    folder.mkdir(parents=True, exist_ok=True)
    temporary = folder / f"{name}.tmp"
    temporary.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    final = folder / f"{name}.json"
    temporary.replace(final)
    return final


def busy_room(source_id: str, room_id: str, count: int, seed: int = 7) -> list[dict[str, Any]]:
    """A large room with every kind of message: threads, replies, quotes, forwards, edits,
    deletes, reactions, polls, voice notes, attachments, links, system events."""
    rng = random.Random(seed)
    out = []
    for n in range(count):
        sender = rng.choice([ME, ANA, JIN])
        kind = rng.choices(
            ["text", "image", "voice", "file", "poll", "system"], [80, 5, 4, 5, 3, 3]
        )[0]
        extra: dict[str, Any] = {"kind": kind}
        if kind == "voice":
            extra["attachments"] = [{"name": "note.m4a", "mime": "audio/mp4", "duration": 12.5}]
        elif kind in {"image", "file"}:
            extra["attachments"] = [{"name": f"f{n}.png", "mime": "image/png", "size": 2048}]
        elif kind == "poll":
            extra["poll"] = {"question": "Lunch?", "options": ["Yes", "No"], "votes": {"Yes": 2}}
        elif kind == "system":
            extra["system_event"] = rng.choice(["joined", "left", "renamed", "pinned"])
        if n and rng.random() < 0.15:
            extra["reply_to"] = f"{room_id}-{rng.randrange(n)}"
            extra["thread_root"] = extra["reply_to"]
        if n and rng.random() < 0.05:
            extra["quoted"] = {"source_message_id": f"{room_id}-{n - 1}", "snippet": "earlier"}
        if rng.random() < 0.03:
            extra["forwarded_from"] = {"sender": ANA, "source_room_id": "elsewhere"}
        if rng.random() < 0.1:
            extra["reactions"] = [{"emoji": "👍", "by": JIN}]
        if rng.random() < 0.05:
            extra["links"] = [{"url": "https://example.com/doc", "title": "Doc"}]
        text = rng.choice(WORDS) + ("" if rng.random() < 0.9 else " " + "long " * 200)
        out.append(message(f"{room_id}-{n}", room_id, sender, text, n * 0.5, **extra))
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, required=True)
    parser.add_argument("--source", default="knox-fake")
    parser.add_argument("--rooms", type=int, default=3)
    parser.add_argument("--messages", type=int, default=200)
    args = parser.parse_args()
    rooms = [room(f"r{n}", f"Room {n}") for n in range(args.rooms)]
    for spec in rooms:
        payload = batch(
            args.source, [spec], busy_room(args.source, spec["source_room_id"], args.messages)
        )
        print(write_inbox(args.home, args.source, payload, f"export-{spec['source_room_id']}"))


if __name__ == "__main__":
    main()
