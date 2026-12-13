"""A versioned prompt-feedback loop. Observations never become policy without approval."""

import json
import uuid
from datetime import UTC, datetime
from typing import Any

from nexusai.kernel.database import Migration
from nexusai.kernel.module import Context

MIGRATION = Migration(
    "agent_personalization_001",
    """
ALTER TABLE mail_feedback ADD COLUMN event_id TEXT;
ALTER TABLE mail_feedback ADD COLUMN old_value TEXT;
CREATE UNIQUE INDEX mail_feedback_event ON mail_feedback(event_id);
CREATE TABLE interaction_events (
 id TEXT PRIMARY KEY, time TEXT NOT NULL, actor TEXT NOT NULL, action TEXT NOT NULL,
 account TEXT, artifact TEXT NOT NULL, artifact_id TEXT NOT NULL, version TEXT,
 run INTEGER, old_value TEXT, new_value TEXT, origin TEXT NOT NULL, undo_of TEXT);
CREATE INDEX interaction_artifact ON interaction_events(artifact,artifact_id,time);
CREATE TABLE preferences (
 id INTEGER PRIMARY KEY, purpose TEXT NOT NULL, account TEXT, sender TEXT, topic TEXT,
 instruction TEXT NOT NULL, status TEXT NOT NULL, revision INTEGER NOT NULL,
 evidence TEXT NOT NULL, expires_at TEXT, created TEXT NOT NULL, updated TEXT NOT NULL);
CREATE TABLE preference_versions (
 id INTEGER PRIMARY KEY, preference INTEGER NOT NULL, revision INTEGER NOT NULL,
 snapshot TEXT NOT NULL, time TEXT NOT NULL, UNIQUE(preference,revision));
CREATE TABLE prompt_versions (
 id INTEGER PRIMARY KEY, kind TEXT NOT NULL, name TEXT NOT NULL, content TEXT NOT NULL,
 time TEXT NOT NULL);
""",
)


# What you did, one append-only row per action (IL-26). Rows an agent wrote stay for Activity and
# are never read as feedback; nothing is copied from the old feedback tables (decision 17).
FEEDBACK_MIGRATION = Migration(
    "agent_feedback_table_001",
    """
ALTER TABLE interaction_events RENAME TO feedback;
ALTER TABLE feedback ADD COLUMN refs TEXT NOT NULL DEFAULT '{}';
""",
)
# Only these are things the person did; reading or opening mail is silence (IL-14).
THREAD_ACTIONS = {
    "category": "re-marked",
    "status": "re-marked",
    "importance": "re-marked",
    "flagged": "re-marked",
    "folder": "moved",
}


def now() -> str:
    return datetime.now(UTC).isoformat()


def observe(
    ctx: Context,
    action: str,
    artifact: str,
    identifier: str,
    *,
    account: str | None = None,
    version: str | None = None,
    run: int | None = None,
    old: Any = None,
    new: Any = None,
    origin: str = "app",
    event_id: str | None = None,
    undo_of: str | None = None,
    refs: dict[str, Any] | None = None,
    actor: str | None = None,
) -> str:
    """One feedback row. The app calls it for what the person did, never for silence."""
    identifier_event = event_id or uuid.uuid4().hex
    with ctx.bus.unit_of_work() as work:
        tx = work.tx
        tx.execute(
            "INSERT OR IGNORE INTO feedback (id, time, actor, action, account, artifact,"
            " artifact_id, version, run, old_value, new_value, origin, undo_of, refs)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                identifier_event,
                now(),
                actor or ctx.actor,
                action,
                account,
                artifact,
                identifier,
                version,
                run,
                json.dumps(old),
                json.dumps(new),
                origin,
                undo_of,
                json.dumps(refs or {}),
            ),
        )
        # The Feedback page refreshes on it (IL-39).
        work.emit(
            "feedback.recorded",
            {"id": identifier_event, "action": action},
            source="agent",
            trace_id=ctx.trace_id,
        )
    return identifier_event


def last_turn(ctx: Context, thread: int) -> int | None:
    """The run that last decided this email."""
    rows = ctx.bus.db.fetch_all(
        "SELECT turn FROM triage_runs WHERE thread = ? AND turn IS NOT NULL ORDER BY id DESC LIMIT 1",
        (thread,),
    )
    return int(rows[0]["turn"]) if rows else None


def propose_from_correction(
    ctx: Context, sender: str, field: str, value: str, account: str, evidence: list[str]
) -> None:
    """Three corrections of one field for one sender propose a Mail instruction; Posty asks.
    shortcut: a fixed rule, until the round-2 consolidator passes its check (decision 15)."""
    from nexusai.modules.agent import cards, memory_rows

    memory_rows.write(
        ctx,
        text=f"For mail from {sender}, prefer {field} = {value}. Treat a clearly different request as an exception and explain it.",
        kind="instruction",
        source=cards.name(ctx.bus.db, "mail"),
        status="proposed",
        agent="mail",
        account=account,
        who=[sender],
        evidence=evidence,
    )


def save_prompt_version(ctx: Context, kind: str, name: str, content: str) -> None:
    with ctx.bus.db.transaction() as tx:
        last = tx.execute(
            "SELECT content FROM prompt_versions WHERE kind=? AND name=? ORDER BY id DESC LIMIT 1",
            (kind, name),
        ).fetchone()
        if not last or last["content"] != content:
            tx.execute(
                "INSERT INTO prompt_versions(kind,name,content,time) VALUES(?,?,?,?)",
                (kind, name, content, now()),
            )
