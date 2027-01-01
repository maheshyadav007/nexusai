"""M9 Posty asks in passing (IL-30, decision 19): code picks the moment and the rows, Posty only
words the question. Never a message of its own; once a day at most, counted here."""

import json
from datetime import datetime
from typing import Any

from nexusai.contracts.agent import MemoryRow
from nexusai.kernel.module import Context
from nexusai.modules.agent import briefs, finish, memory_rows, personalization

PER_DAY = memory_rows.LIMITS["asks_per_day"]
MOST_ROWS = 2
ACTOR = "posty"


def _local_day(moment: str) -> str:
    return datetime.fromisoformat(moment).astimezone().date().isoformat()


def _asked(ctx: Context) -> list[Any]:
    return ctx.bus.db.fetch_all(
        "SELECT time, refs FROM feedback WHERE actor = ? AND action = 'asked' ORDER BY rowid DESC",
        (ACTOR,),
    )


def moment(ctx: Context) -> bool:
    """The one place the moment is decided: the first reply after today's morning brief.
    A random reply instead would be a one-line change here."""
    brief = briefs.latest(ctx)
    if (
        brief is None
        or _local_day(brief["created"]) != datetime.now().astimezone().date().isoformat()
    ):
        return False
    today = datetime.now().astimezone().date().isoformat()
    return sum(_local_day(row["time"]) == today for row in _asked(ctx)) < PER_DAY


def pick(ctx: Context) -> list[MemoryRow]:
    """Proposed rows, never asked before first, then most evidence, then newest. Declined rows
    aren't proposed, so they're never asked again.
    shortcut: evidence count stands in for how often a row would be pushed and for disagreeing
    feedback; rank by recall hits once the run record has enough of them."""
    asked = [i for row in _asked(ctx) for i in json.loads(row["refs"]).get("rows", [])]
    rows = [
        r
        for r in memory_rows.listing(ctx, status="proposed")
        if not r.expired and not finish.echoes(r.text)
    ]
    rows.sort(key=lambda r: r.updated, reverse=True)
    rows.sort(key=lambda r: (asked.count(r.id), -len(r.evidence)))
    return rows[:MOST_ROWS]


def ask(ctx: Context, session: str, turn: int | None) -> tuple[str, list[MemoryRow]]:
    """The layer for this reply and the rows asked, recorded as asked; nothing when it's not time."""
    if not moment(ctx):
        return "", []
    rows = pick(ctx)
    if not rows:
        return "", []
    personalization.observe(
        ctx,
        "asked",
        "memory",
        ",".join(str(r.id) for r in rows),
        run=turn,
        actor=ACTOR,
        origin="chat",
        refs={"rows": [r.id for r in rows], "session": session},
    )
    lines = "\n".join(f"- [memory:{r.id}] {r.text}" for r in rows)
    return (
        "After answering what they asked, end your reply with one short question, in passing, "
        "about whether these guesses are right. Say each plainly in your own words, no ids, no "
        "lists of options.\n" + lines,
        rows,
    )


def open_in(ctx: Context, session: str) -> list[MemoryRow]:
    """Rows asked about in this chat that are still waiting for an answer."""
    ids = {
        i
        for row in _asked(ctx)
        for i in json.loads(row["refs"]).get("rows", [])
        if json.loads(row["refs"]).get("session") == session
    }
    return [r for r in memory_rows.listing(ctx, status="proposed") if r.id in ids]


def waiting_layer(rows: list[MemoryRow]) -> str:
    lines = "\n".join(f"- [memory:{r.id}] {r.text}" for r in rows)
    return (
        "You asked them earlier in this chat whether these guesses are right. If their message "
        "answers, call answer_suggestions: yes, rule (keep it as a standing instruction), edit "
        "(with their words), or no. If it doesn't, leave it; don't ask again.\n" + lines
    )
