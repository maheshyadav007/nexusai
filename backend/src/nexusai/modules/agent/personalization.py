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
    origin: str = "person",
    event_id: str | None = None,
    undo_of: str | None = None,
) -> str:
    identifier_event = event_id or uuid.uuid4().hex
    with ctx.bus.db.transaction() as tx:
        tx.execute(
            "INSERT OR IGNORE INTO interaction_events VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                identifier_event,
                now(),
                ctx.actor,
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
            ),
        )
    return identifier_event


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
