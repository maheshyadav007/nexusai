"""What the person changed after the agent judged. It's the plainest evidence of what they want."""

import json
import re
from collections import Counter
from typing import Any

from nexusai.contracts.agent import BriefReaction, CorrectionRow, FeedbackRow
from nexusai.kernel.database import Database, Migration

# The old store, left as it is on a Home that wasn't reset; nothing reads or writes it (decision 17).
MIGRATION = Migration(
    "agent_feedback_001",
    """
CREATE TABLE mail_feedback (
  id INTEGER PRIMARY KEY AUTOINCREMENT, time TEXT NOT NULL, sender TEXT NOT NULL, thread INTEGER NOT NULL,
  field TEXT NOT NULL, value TEXT NOT NULL);
CREATE INDEX mail_feedback_sender ON mail_feedback (sender);
""",
)
FIELDS = {"category", "status", "importance"}
RECENT = 200
MOST_SHOWN = 30
# The same choice this many times is a habit, so it's worth offering to make it automatic.
HABIT = 3
ADDRESS = re.compile(r"[^\s<>\"',;]+@[^\s<>\"',;]+")
WORDING = {
    ("status", "resolved"): "marked as done",
    ("status", "waiting_on_you"): "marked as waiting on them",
    ("status", "waiting_on_others"): "marked as waiting on someone else",
    ("status", "fyi"): "marked as just for information",
    ("importance", "high"): "marked as important",
    ("importance", "low"): "marked as not important",
    ("importance", "normal"): "marked as normal importance",
}


def _say(field: str, value: str) -> str:
    return f"filed under {value}" if field == "category" else WORDING.get((field, value), value)


# The person's re-marks of an email that weren't undone, from the one feedback table (IL-26).
CORRECTIONS = (
    "(SELECT f.rowid AS seq, f.id, f.time, f.account,"
    " json_extract(f.refs, '$.sender') AS sender, CAST(f.artifact_id AS INTEGER) AS thread,"
    " json_extract(f.refs, '$.field') AS field,"
    " CAST(json_extract(f.new_value, '$') AS TEXT) AS value"
    " FROM feedback f WHERE f.actor = 'person' AND f.action = 're-marked' AND f.artifact = 'thread'"
    " AND json_extract(f.refs, '$.field') IN ('category', 'status', 'importance')"
    " AND json_extract(f.refs, '$.sender') IS NOT NULL"
    " AND f.id NOT IN (SELECT undo_of FROM feedback WHERE undo_of IS NOT NULL))"
)


def sender_of(db: Database, thread: int, own: set[str]) -> str | None:
    """Who the email is from: the newest message not sent by the person."""
    rows = db.fetch_all(
        "SELECT from_addr FROM messages WHERE thread_id = ? ORDER BY date DESC", (thread,)
    )
    return next((r["from_addr"].lower() for r in rows if r["from_addr"].lower() not in own), None)


def undone(db: Database, thread: int, field: str, value: Any) -> str | None:
    """The person's last re-mark that an undo takes back, so no habit grows from it."""
    rows = db.fetch_all(
        f"SELECT id FROM {CORRECTIONS} WHERE thread = ? AND field = ? AND value = ?"
        " ORDER BY seq DESC LIMIT 1",
        (thread, field, str(value)),
    )
    return str(rows[0]["id"]) if rows else None


def latest_for_field(db: Database, account: str, field: str) -> list[Any]:
    return db.fetch_all(
        f"SELECT id, sender, value, thread FROM {CORRECTIONS} WHERE account = ? AND field = ?"
        " ORDER BY seq DESC LIMIT 200",
        (account, field),
    )


def recent(db: Database, account: str | None = None) -> list[CorrectionRow]:
    rows = db.fetch_all(
        "SELECT sender, field, value, COUNT(DISTINCT thread) AS times, MAX(time) AS latest FROM"
        f" (SELECT * FROM {CORRECTIONS} WHERE (? IS NULL OR account=?) ORDER BY seq DESC LIMIT ?)"
        " GROUP BY sender, field, value ORDER BY latest DESC LIMIT ?",
        (account, account, RECENT, MOST_SHOWN),
    )
    return [
        CorrectionRow(
            sender=row["sender"],
            field=row["field"],
            value=row["value"],
            said=_say(row["field"], row["value"]),
            times=row["times"],
            latest=row["latest"],
        )
        for row in rows
    ]


def layer(db: Database, account: str | None = None) -> str:
    """Their corrections, for every judgement, so the same mistake isn't made twice."""
    lines = [
        f"- Mail from {item.sender}: {item.said}, {item.times}x" for item in recent(db, account)
    ]
    if not lines:
        return ""
    return (
        "Observed corrections to specific decisions, not permanent sender rules. Use similar context, resolve conflicts by recency, and prefer approved instructions:\n"
        + "\n".join(lines)
    )


def for_sender(db: Database, sender: str, account: str | None = None) -> str:
    rows = db.fetch_all(
        f"SELECT field, value FROM {CORRECTIONS} WHERE sender=? AND (? IS NULL OR account=?)"
        " ORDER BY seq DESC LIMIT 20",
        (sender, account, account),
    )
    counted = Counter((row["field"], row["value"]) for row in rows)
    return "; ".join(f"{_say(*key)} {times}x" for key, times in counted.most_common(3))


# The old store, left as it is (decision 17).
BRIEF_MIGRATION = Migration(
    "agent_brief_feedback_001",
    """
CREATE TABLE brief_feedback (
  session TEXT NOT NULL, day TEXT NOT NULL, rating TEXT, comment TEXT NOT NULL DEFAULT '', brief TEXT NOT NULL DEFAULT '',
  time TEXT NOT NULL, PRIMARY KEY (session, day));
""",
)
BRIEFS_REMEMBERED = 10


def brief_reactions(db: Database) -> list[BriefReaction]:
    """What they wrote about recent briefs; each is also an active Brief instruction (IL-23)."""
    rows = db.fetch_all(
        "SELECT substr(time, 1, 10) AS day, json_extract(new_value, '$.comment') AS comment"
        " FROM feedback WHERE actor = 'person' AND action = 'reacted' AND artifact = 'brief'"
        " ORDER BY rowid DESC LIMIT ?",
        (BRIEFS_REMEMBERED,),
    )
    return [BriefReaction(day=r["day"], comment=r["comment"] or "") for r in rows]


def brief_comment(db: Database, artifact: int) -> str:
    rows = db.fetch_all(
        "SELECT json_extract(new_value, '$.comment') AS comment FROM feedback"
        " WHERE actor = 'person' AND action = 'reacted' AND artifact = 'brief' AND artifact_id = ?"
        " ORDER BY rowid DESC LIMIT 1",
        (str(artifact),),
    )
    return str(rows[0]["comment"] or "") if rows else ""


def listing(db: Database, action: str | None, limit: int) -> list[FeedbackRow]:
    """The person's own rows; an agent's stay in the table for Activity and aren't feedback."""
    rows = db.fetch_all(
        "SELECT * FROM feedback WHERE actor = 'person' AND (? IS NULL OR action = ?)"
        " ORDER BY rowid DESC LIMIT ?",
        (action, action, limit),
    )
    return [
        FeedbackRow(
            id=r["id"],
            time=r["time"],
            action=r["action"],
            target=r["artifact"],
            target_id=r["artifact_id"],
            old=json.loads(r["old_value"]) if r["old_value"] else None,
            new=json.loads(r["new_value"]) if r["new_value"] else None,
            refs=json.loads(r["refs"] or "{}"),
            run=r["run"],
            origin=r["origin"],
            account=r["account"],
            undo_of=r["undo_of"],
        )
        for r in rows
    ]
