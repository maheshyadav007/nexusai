"""A versioned prompt-feedback loop. Observations never become policy without approval."""

import json
import re
import uuid
from datetime import UTC, datetime
from typing import Any

from nexusai.contracts.agent import Preference, SavePreference
from nexusai.kernel.database import Migration
from nexusai.kernel.module import CommandError, Context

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


def _view(row: Any) -> Preference:
    values = dict(row)
    values["evidence"] = json.loads(values["evidence"])
    if values["status"] == "active" and values["expires_at"] and values["expires_at"] < now():
        values["status"] = "expired"
    return Preference.model_validate(values)


def listing(ctx: Context) -> list[Preference]:
    return [
        _view(row)
        for row in ctx.bus.db.fetch_all("SELECT * FROM preferences ORDER BY updated DESC, id DESC")
    ]


def save(ctx: Context, value: SavePreference, *, proposed: bool = False) -> Preference:
    with ctx.bus.unit_of_work() as work:
        old = (
            work.tx.execute("SELECT * FROM preferences WHERE id = ?", (value.id,)).fetchone()
            if value.id
            else None
        )
        if value.id and not old:
            raise CommandError("preference.not_found", "That preference no longer exists.", 404)
        if old and old["revision"] != value.revision:
            raise CommandError(
                "preference.changed", "This preference changed. Reload before saving.", 409
            )
        revision = old["revision"] + 1 if old else 1
        stamp = now()
        status = "proposed" if proposed else value.status
        fields = (
            value.purpose,
            value.account,
            value.sender.lower() if value.sender else None,
            value.topic,
            value.instruction.strip(),
            status,
            revision,
            json.dumps(value.evidence),
            value.expires_at,
            stamp,
        )
        if old:
            work.tx.execute(
                "UPDATE preferences SET purpose=?, account=?, sender=?, topic=?, instruction=?, status=?, revision=?, evidence=?, expires_at=?, updated=? WHERE id=?",
                (*fields, value.id),
            )
            identifier = int(value.id or 0)
        else:
            cursor = work.tx.execute(
                "INSERT INTO preferences(purpose,account,sender,topic,instruction,status,revision,evidence,expires_at,updated,created) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (*fields, stamp),
            )
            identifier = int(cursor.lastrowid or 0)
        row = work.tx.execute("SELECT * FROM preferences WHERE id=?", (identifier,)).fetchone()
        result = _view(row)
        work.tx.execute(
            "INSERT INTO preference_versions(preference,revision,snapshot,time) VALUES(?,?,?,?)",
            (identifier, revision, result.model_dump_json(), stamp),
        )
        work.emit("preferences.changed", {"id": identifier}, source="agent", trace_id=ctx.trace_id)
    return result


def layer(
    ctx: Context,
    agent: str,
    task: str,
    account: str | None,
    exclude_id: int | None = None,
    *,
    senders: set[str] | None = None,
) -> str:
    purpose = {
        "session": "lead",
        "mail": "mail",
        "draft-reply": "draft",
        "daily-prep": "brief",
        "interview": "mail",
    }.get(agent, "all")
    relevant = []
    for item in listing(ctx):
        if item.id == exclude_id:
            continue
        if item.status != "active" or (item.account and item.account != account):
            continue
        if agent != "session" and item.purpose not in {"all", purpose}:
            continue
        if item.sender:
            actual = (
                senders
                if senders is not None
                else set(re.findall(r"[A-Z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Z0-9.-]+", task, re.I))
            )
            if item.sender.casefold() not in {sender.casefold() for sender in actual}:
                continue
        if item.topic and item.topic.casefold() not in task.casefold():
            continue
        scope = (
            ", ".join(x for x in (item.purpose, item.account, item.sender, item.topic) if x)
            or "general"
        )
        relevant.append(
            f"[preference:{item.id} version:{item.revision}; updated:{item.updated}; {scope}] {item.instruction}"
        )
    return (
        "Approved, scoped instructions from the person, newest first. Resolve genuine conflicts by explicit scope and recency; if context does not resolve a conflict, ask rather than silently generalizing:\n"
        + "\n".join(relevant)
        if relevant
        else ""
    )


def propose_from_correction(
    ctx: Context, sender: str, field: str, value: str, account: str, evidence: list[str]
) -> None:
    instruction = f"For mail from {sender}, prefer {field} = {value}. Treat a clearly different request as an exception and explain it."
    existing = ctx.bus.db.fetch_all(
        "SELECT 1 FROM preferences WHERE account=? AND sender=? AND instruction=?",
        (account, sender, instruction),
    )
    if existing:
        return
    save(
        ctx,
        SavePreference(
            purpose="mail",
            account=account,
            sender=sender,
            instruction=instruction,
            evidence=evidence,
        ),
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


# Preferences step 3 (docs/PREFERENCES_PLAN.md §8): the prompt files move into the one place for
# instructions. Each agent file maps to whose instructions it holds; routines and scheduled runs
# have no group of their own yet, so their files stay where they are.
MOVED_AGENTS = {"session": "lead", "mail": "mail", "daily-prep": "brief", "draft-reply": "draft"}
ABOUT_ME = "about-me"


def instruction_blocks(text: str) -> list[str]:
    """A prompt file as separate instructions: one per paragraph, with a heading kept on the
    list or paragraph under it, since the list means nothing without it."""
    blocks: list[str] = []
    heading = ""
    for block in re.split(r"\n\s*\n", text.strip()):
        block = block.strip()
        if not block:
            continue
        lines = block.splitlines()
        if lines[0].lstrip().startswith("#"):
            title = lines[0].lstrip("# ").strip()
            rest = "\n".join(lines[1:]).strip()
            if not rest:
                heading = f"{heading}\n{title}".strip() if heading else title
                continue
            block = f"{title}\n{rest}"
        if heading:
            block = f"{heading}\n{block}"
            heading = ""
        blocks.append(block)
    if heading:
        blocks.append(heading)
    return blocks


def move_prompt_files(ctx: Context) -> int:
    """Moves the personal prompt files and the per-agent files into instructions, once, and keeps
    each file in prompts/moved/<time>/ as a backup. About me goes to Profile › About you. The
    person's words stay as they wrote them. Returns how many instructions were added."""
    from nexusai.contracts.settings import Profile
    from nexusai.modules.settings.module import load_profile, update_profile

    prompts = ctx.config.home / "prompts"
    found: list[tuple[str, Any, str]] = []  # (purpose, path, name)
    personal = prompts / "personal"
    if personal.is_dir():
        found += [("mail", path, path.stem) for path in sorted(personal.glob("*.md"))]
    agents = prompts / "agents"
    for agent, purpose in MOVED_AGENTS.items():
        path = agents / f"{agent}.md"
        if path.is_file():
            found.append((purpose, path, agent))
    if not found:
        return 0
    backup = prompts / "moved" / datetime.now(UTC).strftime("%Y-%m-%d-%H%M%S")
    known = {
        row["instruction"].strip()
        for row in ctx.bus.db.fetch_all("SELECT instruction FROM preferences")
    }
    added = 0
    for purpose, path, name in found:
        text = path.read_text("utf-8").strip()
        if text and path.parent.name == "personal" and name == ABOUT_ME:
            profile = load_profile(ctx)
            if text not in profile.about:
                about = f"{profile.about}\n\n{text}".strip()
                update_profile(
                    Profile.model_validate({**profile.model_dump(), "about": about[:8000]}), ctx
                )
        elif text:
            for block in instruction_blocks(text):
                if block in known:
                    continue
                save(ctx, SavePreference(purpose=purpose, instruction=block[:4000]))
                known.add(block)
                added += 1
        target = backup / path.parent.name / path.name
        target.parent.mkdir(parents=True, exist_ok=True)
        path.replace(target)
    with ctx.bus.unit_of_work() as work:
        work.emit("prompts.changed", {"moved": added}, source="agent", trace_id=ctx.trace_id)
    return added
