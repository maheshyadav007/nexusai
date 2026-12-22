"""A message NexusAI sent, recognised when its messenger hands it back (TODO 75).

Posty sends as the person, so its reply comes back looking like something they wrote, or, when a
bridge passes it round, like something said to them. It must never start Posty. So before any
tag is decided, a message is matched to what was sent: by the ids both sides know, else by its
text. Never by the Via line: that can be switched off, and a person can quote it.
"""

from datetime import datetime, timedelta
from typing import Any

from nexusai.contracts.messages import IngestMessage

# The messenger's clock may run behind ours by this much.
SKEW = timedelta(minutes=5)
# A copy of a message already confirmed (or given up on) is one only this soon after the send:
# later, the same words are the person's own. An unconfirmed send has no such end.
COPY_WITHIN = timedelta(minutes=10)
# How far back a quote on top of a reply is looked for.
QUOTED = 50
# Shorter text than this has to stand on lines of its own to count as contained.
LONG = 40


def _lines(text: str) -> list[str]:
    """Its words by line, without quote marks, blank lines or spacing."""
    found = (" ".join(line.lstrip(" \t>").split()) for line in text.splitlines())
    return [line for line in found if line]


def _contains(said: list[str], sent: list[str]) -> bool:
    whole = any(said[n : n + len(sent)] == sent for n in range(len(said) - len(sent) + 1))
    joined = " ".join(sent)
    return whole or (len(joined) >= LONG and joined in " ".join(said))


def _is_quote(head: str, earlier: list[str]) -> bool:
    """Whether what stands above the sent text is an earlier message of the room (perhaps cut
    short, perhaps under a name and time) rather than new words of someone's."""
    start = head.rstrip("….\"' ")
    return any(
        text
        and ((text in head and len(text) * 2 >= len(head)) or (start and text.startswith(start)))
        for text in earlier
    )


def own_send(tx: Any, source: str, room: int, message: IngestMessage, sent_at: str) -> str | None:
    """The outbox id of the send this message is, whoever its sender seems to be, or None."""
    known = tx.execute(
        "SELECT id FROM chat_outbox WHERE source = ? AND (id = ? OR sent_id = ? OR message ="
        " (SELECT id FROM chat_messages WHERE source = ? AND source_message_id = ?)) LIMIT 1",
        (
            source,
            message.client_id,
            message.source_message_id,
            source,
            message.source_message_id,
        ),
    ).fetchone()
    if known is not None:
        return str(known["id"])
    said = _lines(message.text)
    if not said:
        return None
    at = datetime.fromisoformat(sent_at)
    rows = tx.execute(
        # Unconfirmed first, oldest first: two sends of the same words each get their own echo.
        "SELECT id, text, status, tried FROM chat_outbox WHERE source = ? AND room = ?"
        " AND created <= ? AND (status = 'waiting' OR tried >= ?) ORDER BY status = 'sent', tried",
        (source, room, (at + SKEW).isoformat(), (at - COPY_WITHIN).isoformat()),
    ).fetchall()
    sends = [(row, _lines(row["text"])) for row in rows]
    whole = " ".join(said)
    for row, sent in sends:
        if whole == " ".join(sent):
            return str(row["id"])
    earlier: list[str] | None = None
    for row, sent in sends:
        tail = " ".join(sent)
        if not tail or not whole.endswith(f" {tail}"):
            continue
        if earlier is None:
            earlier = [
                " ".join(_lines(found["text"]))
                for found in tx.execute(
                    "SELECT text FROM chat_messages WHERE room = ? AND sent_at <= ?"
                    " ORDER BY sent_at DESC LIMIT ?",
                    (room, sent_at, QUOTED),
                ).fetchall()
            ]
        if _is_quote(whole.removesuffix(tail).strip(), earlier):
            return str(row["id"])
    for row, sent in sends:
        if row["status"] != "sent" and sent and _contains(said, sent):
            return str(row["id"])
    return None
