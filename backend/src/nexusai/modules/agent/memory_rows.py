"""M3 Memory: what's believed or asked, one row each, with every edit kept as a version.

A row is active only when the person is behind it, or an agent found it out itself as a plain fact
(findings.py); the caller says which. Anything else is proposed and never pushed. Every way of
deciding a proposal goes through resolve, so a decided row isn't asked about again (docs/INTELLIGENCE_LAYER.md §8)."""

import json
from collections.abc import Collection, Iterable
from contextlib import nullcontext
from datetime import UTC, datetime
from typing import Any, Literal

from nexusai.contracts.agent import MemoryRow, MemoryTopic
from nexusai.kernel import textmatch
from nexusai.kernel.database import Migration
from nexusai.kernel.event_bus import UnitOfWork
from nexusai.kernel.module import CommandError, Context
from nexusai.modules.agent import citations
from nexusai.modules.agent.prompt_data import untrusted

MIGRATION = Migration(
    "agent_memory_rows_001",
    """
CREATE TABLE memory (
 id INTEGER PRIMARY KEY, version INTEGER NOT NULL, kind TEXT NOT NULL, text TEXT NOT NULL,
 source TEXT NOT NULL, status TEXT NOT NULL, agent TEXT NOT NULL DEFAULT 'all', account TEXT,
 who TEXT NOT NULL DEFAULT '[]', evidence TEXT NOT NULL DEFAULT '[]', expires_at TEXT,
 created TEXT NOT NULL, updated TEXT NOT NULL);
CREATE TABLE memory_versions (
 memory INTEGER NOT NULL, version INTEGER NOT NULL, snapshot TEXT NOT NULL, time TEXT NOT NULL,
 PRIMARY KEY (memory, version));
""",
)
# `topic` decides what a run is always given (recall.py). `author` is who wrote each version, so
# Night shift can tell its own rows from those the person wrote or edited.
TOPIC_MIGRATION = Migration(
    "agent_memory_topic_001",
    "ALTER TABLE memory ADD COLUMN topic TEXT NOT NULL DEFAULT '';"
    "ALTER TABLE memory_versions ADD COLUMN author TEXT NOT NULL DEFAULT '';",
)
# The row Night shift kept instead of this one, when it joined two or a newer one disagreed.
REPLACED_MIGRATION = Migration(
    "agent_memory_replaced_001", "ALTER TABLE memory ADD COLUMN replaced_by INTEGER;"
)
Kind = Literal["instruction", "fact"]
Status = Literal["proposed", "active", "declined"]
Answer = Literal["yes", "rule", "edit", "no"]
PERSON = "person"
FOUND: MemoryTopic = "found"


# Every limit on memory work, counted in code in one table (IL-34). Past one, the tool says so and
# does nothing. write_memory's is raised for a chat with Posty. read_memory's is for a run judging mail (a
# chat reads as it needs); the last is how many times a day Posty asks about guesses in passing
# (asks.py).
LIMITS = {"write_memory": 3, "write_memory_chat": 10, "read_memory": 2, "asks_per_day": 1}


def now() -> str:
    return datetime.now(UTC).isoformat()


def _row(data: Any) -> MemoryRow:
    values = dict(data)
    values["who"] = json.loads(values["who"])
    values["evidence"] = json.loads(values["evidence"])
    values["expired"] = bool(values["expires_at"] and values["expires_at"] < now())
    return MemoryRow.model_validate(values)


def get(ctx: Context, identifier: int) -> MemoryRow:
    found = ctx.bus.db.fetch_all("SELECT * FROM memory WHERE id = ?", (identifier,))
    if not found:
        raise CommandError("memory.not_found", "That memory is no longer there.", 404)
    return _row(found[0])


def listing(
    ctx: Context,
    *,
    agent: str | None = None,
    status: str | None = None,
    kind: str | None = None,
) -> list[MemoryRow]:
    rows = [_row(r) for r in ctx.bus.db.fetch_all("SELECT * FROM memory ORDER BY updated DESC")]
    return [
        row
        for row in rows
        if (agent is None or row.agent in {agent, "all"})
        and (status is None or row.status == status)
        and (kind is None or row.kind == kind)
    ]


def _save(
    ctx: Context,
    row_id: int | None,
    values: dict[str, Any],
    *,
    reason: str,
    author: str = PERSON,
    work: UnitOfWork | None = None,
) -> MemoryRow:
    """One write: the row, its version, and memory.changed, in one transaction (`work`'s, when
    it's part of a larger change)."""
    stamp = now()
    columns = (
        "kind",
        "text",
        "source",
        "status",
        "agent",
        "account",
        "who",
        "evidence",
        "topic",
        "expires_at",
        "replaced_by",
    )
    stored = {
        "expires_at": None,
        "replaced_by": None,
        **values,
        "who": json.dumps(sorted({w.casefold() for w in values["who"]})),
        "evidence": json.dumps(list(dict.fromkeys(values["evidence"]))),
    }
    with nullcontext(work) if work else ctx.bus.unit_of_work() as work:
        if row_id is None:
            cursor = work.tx.execute(
                "INSERT INTO memory (version, kind, text, source, status, agent, account, who,"
                " evidence, topic, expires_at, replaced_by, created, updated)"
                " VALUES (1,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (*(stored[c] for c in columns), stamp, stamp),
            )
            row_id = int(cursor.lastrowid or 0)
        else:
            work.tx.execute(
                "UPDATE memory SET version = version + 1, kind=?, text=?, source=?, status=?,"
                " agent=?, account=?, who=?, evidence=?, topic=?, expires_at=?, replaced_by=?,"
                " updated=? WHERE id=?",
                (*(stored[c] for c in columns), stamp, row_id),
            )
        data = work.tx.execute("SELECT * FROM memory WHERE id = ?", (row_id,)).fetchone()
        row = _row(data)
        work.tx.execute(
            "INSERT INTO memory_versions (memory, version, snapshot, time, author)"
            " VALUES (?,?,?,?,?)",
            (row_id, row.version, row.model_dump_json(), stamp, author),
        )
        work.emit(
            "memory.changed",
            {"id": row_id, "reason": reason},
            source="agent",
            trace_id=ctx.trace_id,
        )
    return row


def write(
    ctx: Context,
    *,
    text: str,
    kind: Kind,
    source: str,
    status: Status,
    agent: str = "all",
    account: str | None = None,
    who: Iterable[str] = (),
    evidence: Iterable[str] = (),
    expires_at: str | None = None,
    topic: MemoryTopic = "",
    merge: bool = True,
    author: str | None = None,
    work: UnitOfWork | None = None,
) -> tuple[MemoryRow, bool]:
    """Saves a row, or (`merge`) adds to the one that already says it. Returns the row and whether
    it's new. The same text again adds its evidence; the person's say-so makes a proposed row active;
    a declined row stays declined, so it isn't raised again. Said again, one that expired is back
    in use, though a guess never brings back a row that was active."""
    text = text.strip()
    if not text:
        raise CommandError("memory.empty", "There's nothing to save.", 422)
    who = sorted({w.strip().casefold() for w in who if w.strip()})
    evidence = list(evidence)
    author = author or (PERSON if source == "You" else source)
    for row in sorted(listing(ctx, kind=kind), key=lambda r: r.expired) if merge else ():
        if row.agent != agent or row.who != who or not textmatch.same(row.text, text):
            continue
        if row.status == "declined" and status != "active":
            return row, False
        if row.expired and row.status == "active" != status:
            continue
        merged = {
            **row.model_dump(),
            "evidence": [*row.evidence, *evidence],
            "status": "active" if status == "active" else row.status,
            "topic": row.topic or topic,
            **({"expires_at": expires_at, "replaced_by": None} if row.expired else {}),
        }
        # Nothing behind it and nothing changed, so no new version. The same words said again do
        # count, as does the person's own say-so, which makes the row theirs.
        if not evidence and author != PERSON and merged == row.model_dump():
            return row, False
        return _save(ctx, row.id, merged, reason="evidence", author=author, work=work), False
    values = {
        "kind": kind,
        "text": text,
        "source": source,
        "status": status,
        "agent": agent,
        "account": account,
        "who": who,
        "evidence": evidence,
        "expires_at": expires_at,
        "topic": topic,
    }
    return _save(ctx, None, values, reason="new", author=author, work=work), True


def _used(row: MemoryRow, values: dict[str, Any]) -> dict[str, Any]:
    """The person's say-so: one that had expired is in use again."""
    if row.expired and values["status"] == "active" and values["expires_at"] == row.expires_at:
        return {**values, "expires_at": None, "replaced_by": None}
    return values


def edit(
    ctx: Context,
    identifier: int,
    version: int,
    *,
    author: str = PERSON,
    work: UnitOfWork | None = None,
    **changes: Any,
) -> MemoryRow:
    """The person's own edit, on the Memory page: it's theirs, so it's active unless they set it
    declined. Night shift edits as itself and says the status."""
    row = get(ctx, identifier)
    if row.version != version:
        raise CommandError("memory.changed", "This memory changed. Reload before saving.", 409)
    values = {**row.model_dump(), **changes}
    values.setdefault("status", "active")
    if "status" not in changes:
        values["status"] = "active"
    if author == PERSON:
        values = _used(row, values)
    return _save(ctx, identifier, values, reason="edited", author=author, work=work)


def resolve(
    ctx: Context,
    identifier: int,
    answer: Answer,
    text: str | None = None,
    *,
    actor: str | None = None,
    origin: str = "app",
) -> MemoryRow:
    """The one way a proposal is decided: Posty's question, or an edit on the Memory page.
    Each answer is one feedback row."""
    from nexusai.modules.agent import personalization

    row = get(ctx, identifier)
    changes: dict[str, Any] = {
        "yes": {"status": "active"},
        "rule": {"status": "active", "kind": "instruction"},
        "edit": {"status": "active", "text": (text or "").strip() or row.text},
        "no": {"status": "declined"},
    }[answer]
    values = _used(row, {**row.model_dump(), **changes})
    saved = _save(ctx, identifier, values, reason="resolved")
    personalization.observe(
        ctx,
        "answered",
        "memory",
        str(identifier),
        old=row.status,
        new=saved.status,
        version=str(saved.version),
        actor=actor,
        origin=origin,
    )
    return saved


def history(ctx: Context, identifier: int) -> list[MemoryRow]:
    return [
        MemoryRow.model_validate_json(r["snapshot"])
        for r in ctx.bus.db.fetch_all(
            "SELECT snapshot FROM memory_versions WHERE memory = ? ORDER BY version DESC",
            (identifier,),
        )
    ]


def restore(ctx: Context, identifier: int, version: int, to_version: int) -> MemoryRow:
    """Undo: a new version with an earlier one's content, so nothing is lost."""
    row = get(ctx, identifier)
    if row.version != version:
        raise CommandError("memory.changed", "This memory changed. Reload before saving.", 409)
    found = [old for old in history(ctx, identifier) if old.version == to_version]
    if not found:
        raise CommandError("memory.not_found", "That version is no longer there.", 404)
    return _save(ctx, identifier, found[0].model_dump(), reason="restored")


def in_scope(
    ctx: Context,
    agent: str,
    account: str | None,
    senders: Collection[str] | None,
    *,
    reads_all: bool = False,
) -> list[MemoryRow]:
    """Active, unexpired rows this run may be given: its agent's and everyone's, this account's
    or any account's, and a row about someone only when the run is about them. With no senders
    (a chat), rows about someone aren't held back. Proposed rows are never here."""
    wanted = {s.casefold() for s in senders} if senders is not None else None
    return [
        row
        for row in listing(ctx, status="active")
        if not row.expired
        and (reads_all or row.agent in {agent, "all"})
        and (not row.account or not account or row.account == account)
        and (not row.who or wanted is None or bool(wanted & set(row.who)))
    ]


def _narrowness(row: MemoryRow) -> int:
    """Someone, then an agent, then everyone."""
    return 0 if row.who else 1 if row.agent != "all" else 2


def line(row: MemoryRow) -> str:
    about = f" (about {', '.join(row.who)})" if row.who else ""
    return f"- [memory:{row.id}]{about} {row.text}"


def sources_in(evidence: Iterable[str]) -> list[str]:
    """The mail or documents a note was read in, as they're cited."""
    named = (m for item in evidence for m in citations.MARKER.finditer(item))
    return list(dict.fromkeys(citations.mark(m.group(1), m.group(2)) for m in named))[:2]


def found_line(row: MemoryRow) -> str:
    """With its source, or an agent that must cite what it says goes looking for one again."""
    came_from = sources_in(row.evidence)
    return line(row) + (f" (read in {', '.join(came_from)})" if came_from else "")


def parts(instructions: list[MemoryRow], facts: list[MemoryRow], head: str) -> tuple[str, str]:
    """The pushed rows as the agent reads them, in recall's order: the instructions with which
    wins said once, then the header and the facts."""
    told = (
        "What the person told you, narrowest first. If two disagree, the earlier one wins.\n"
        + "\n".join(line(r) for r in instructions)
        if instructions
        else ""
    )
    known = "\n".join([head, *(line(r) for r in facts if r.topic != FOUND)])
    if found := [found_line(r) for r in facts if r.topic == FOUND]:
        # It may retell mail or a page, so it never carries the person's authority.
        known += (
            "\nFound by an agent in an earlier chat. Answer from these, citing where each was read,"
            " instead of searching again; one that turns out wrong is corrected with write_memory and replaces.\n"
            + untrusted("\n".join(found))
        )
    return told, known


def layer(rows: list[MemoryRow]) -> str:
    """Rows as one text, for a run's task rather than its prompt; narrowest first, newest first."""
    rows = sorted(sorted(rows, key=lambda r: r.updated, reverse=True), key=_narrowness)
    return "\n".join(line(r) for r in rows)


def signature(ctx: Context, account: str) -> list[dict[str, Any]]:
    """What a judgement's context hash reads: the active instructions for this account."""
    return [
        {"id": r.id, "version": r.version}
        for r in listing(ctx, status="active", kind="instruction")
        if not r.account or r.account == account
    ]
