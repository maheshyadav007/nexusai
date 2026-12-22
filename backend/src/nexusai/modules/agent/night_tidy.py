"""Once a week Night shift goes over its own notes: joins those that say the same thing, retires the
older of two that disagree and what nothing has been behind for a long time (docs/NIGHT_SHIFT_PLAN.md
4.6). No model and nothing new read. A note the person wrote, edited, answered or put back is
theirs and is never touched. Nothing is deleted: a retired note expires, so its earlier version
puts it back."""

import json
from collections import Counter
from datetime import UTC, datetime, timedelta
from itertools import combinations
from typing import Any

import structlog

from nexusai.contracts.agent import MemoryRow
from nexusai.kernel.module import Context
from nexusai.modules.agent import memory_rows
from nexusai.modules.agent.night_shift import (
    AGENT,
    authors,
    close_in_meaning,
    disagree,
    part_on,
    same_facts,
    says_same,
)

log = structlog.get_logger()
EVERY = timedelta(days=7)
QUIET = timedelta(days=90)
UNANSWERED = timedelta(days=60)
# Who they are and who people are to them hold however long ago it was said.
LASTING = {"me", "person"}
Plan = dict[int, dict[str, Any]]


def due(ctx: Context) -> bool:
    """A week after the last time, or after the first night."""
    row = ctx.bus.db.fetch_all(
        "SELECT MIN(started) AS first, MAX(CASE WHEN kind = 'weekly' THEN started END) AS last"
        " FROM night_runs"
    )[0]
    since = row["last"] or row["first"]
    return bool(since) and datetime.now(UTC) - datetime.fromisoformat(since) >= EVERY


def _scope(row: MemoryRow) -> tuple[Any, ...]:
    return row.kind, row.agent, row.account, row.who


def plan(rows: list[MemoryRow]) -> tuple[Plan, Counter[str]]:
    """What changes in each note, and how many of each kind."""
    now = datetime.now(UTC)
    changes: Plan = {}
    counts: Counter[str] = Counter()
    seen = {row.id: row.updated for row in rows}
    # The one in use stays, then the first.
    rows = sorted(rows, key=lambda r: (r.status != "active", r.id))
    waiting = [row for row in rows if row.status == "proposed"]
    place = {row.id: n for n, row in enumerate(waiting)}
    close = close_in_meaning([row.text for row in waiting]) if len(waiting) > 1 else None

    def same(kept: MemoryRow, row: MemoryRow) -> bool:
        if _scope(kept) != _scope(row) or not same_facts(kept.text, row.text):
            return False
        if says_same(kept.text, row.text):
            return True
        # By meaning only between two suggestions: nothing in use changes on a likeness.
        both = kept.id in place and row.id in place
        return both and close is not None and close(place[kept.id], place[row.id])

    kept: list[MemoryRow] = []
    evidence: dict[int, list[str]] = {}
    for row in rows:
        into = next((k for k in kept if same(k, row)), None)
        if into is None:
            kept.append(row)
            continue
        evidence[into.id] = [*evidence.get(into.id, into.evidence), *row.evidence]
        changes[into.id] = {"evidence": evidence[into.id]}
        changes[row.id] = {"expires_at": now.isoformat(), "replaced_by": into.id}
        seen[into.id] = max(seen[into.id], seen[row.id])
        counts["merged"] += 1

    gone: set[int] = set()
    for pair in combinations(sorted(kept, key=lambda r: seen[r.id], reverse=True), 2):
        newer, older = pair
        if {newer.id, older.id} & gone or _scope(newer) != _scope(older):
            continue
        # A guess never retires what's in use.
        if (newer.status == "active" or older.status == "proposed") and disagree(
            newer.text, older.text
        ):
            gone.add(older.id)
            changes[older.id] = {
                **changes.get(older.id, {}),
                "expires_at": now.isoformat(),
                "replaced_by": newer.id,
            }
            counts["replaced"] += 1

    for row in kept:
        idle = now - datetime.fromisoformat(seen[row.id])
        old = (
            idle >= UNANSWERED
            if row.status == "proposed"
            else idle >= QUIET and row.kind == "fact" and row.topic not in LASTING
        )
        if old and row.id not in gone:
            changes[row.id] = {**changes.get(row.id, {}), "expires_at": now.isoformat()}
            counts["expired"] += 1
    return changes, counts


def run(ctx: Context) -> None:
    """All of it at once with its own line in night_runs, or none of it."""
    if not part_on(ctx, "tidy") or not due(ctx):
        return
    db = ctx.bus.db
    started = memory_rows.now()
    own = [
        row
        for row in memory_rows.listing(ctx)
        if row.status != "declined" and not row.expired and authors(db, row) == {AGENT}
    ]
    changes, counts = plan(own)
    versions = {row.id: row.version for row in own}
    status = {row.id: row.status for row in own}
    with ctx.bus.unit_of_work() as work:
        now = {row.id: row.version for row in memory_rows.listing(ctx)}
        if any(now.get(row) != versions[row] for row in changes):
            return  # They changed one meanwhile; tomorrow night looks again.
        for row, values in changes.items():
            memory_rows.edit(
                ctx, row, versions[row], author=AGENT, work=work, status=status[row], **values
            )
        work.tx.execute(
            "INSERT INTO night_runs (kind, state, started, finished, read, counts)"
            " VALUES ('weekly', 'done', ?, ?, ?, ?)",
            (started, memory_rows.now(), len(own), json.dumps(counts)),
        )
    log.info("night_shift_tidied", **counts)
