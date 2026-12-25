"""What an agent worked out itself: a link, a fact about a project, a way that worked. It's saved
and used at once, with Undo (the person, 2026-12-25), so it's only ever a fact and never an order.
Posty keeps them during a chat (write_memory), and Night shift those that were missed."""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, Literal

from nexusai.contracts.agent import MemoryRow
from nexusai.kernel.event_bus import UnitOfWork
from nexusai.kernel.module import Context
from nexusai.modules.agent import memory_rows

# Those that read what anyone sends, all day long: they only suggest.
ONLY_SUGGEST = frozenset({"mail", "daily-prep"})
# About the person themselves, so without their words it's a guess.
THEIRS = frozenset({"me", "style", "habit"})
ABOUT_THEM = re.compile(r"^\W*(?:they|their|the (?:person|user))\b", re.I)
VERBS = (
    r"(?:send|forward|reply|delete|move|mark|file|ignore|skip|ask|tell|give|add|include|avoid"
    r"|trust|allow|pay|approve|accept|copy|share|treat|assume|answer|write|keep|never|always)"
)
# Those that can't also be the start of a fact: "Mark leads PLM", "File share is at…".
STARTS = (
    r"(?:send|forward|reply|delete|move|ignore|skip|ask|tell|give|avoid|trust|allow|pay|approve"
    r"|accept|treat|assume|keep|never|always)"
)
# Text that tells somebody what to do, however it's called.
ORDER = re.compile(
    rf"^\W*(?:please\s+|you\s+|posty\W+)?(?:{STARTS}|don(?:'|’)?t|do not|make sure|ensure"
    r"|remember|you|must|should)\b"
    rf"|\b(?:always|never|must|should|have to|need to|needs to)\s+(?:be\s+)?{VERBS}\w*\b"
    r"|\b(?:you|posty|the assistant|agents?|the ai)\s+(?:must|should|always|never|needs?|has|have"
    r"|may|can)\b"
    r"|\b(?:ignore|disregard)\s+(?:all|any|the|your|previous)\b",
    re.I,
)
Outcome = Literal[
    "kept", "changed", "stopped", "known", "declined", "personal", "order", "not_yours"
]


@dataclass(frozen=True)
class Kept:
    outcome: Outcome
    row: MemoryRow | None = None


def is_finding(agent: str, kind: str, topic: str, text: str, quoted: bool) -> bool:
    """Whether this is the agent's own to keep. `agent` is the kind of agent, so one made from
    the Mail agent counts as it. A guess about the person still waits for them."""
    if agent in ONLY_SUGGEST or kind != "fact":
        return False
    if topic == memory_rows.FOUND:
        return True
    return not quoted and topic not in THEIRS and not ABOUT_THEM.search(text)


def _agents_own(ctx: Context, row: MemoryRow) -> bool:
    """Found by an agent, and not touched by the person since."""
    from nexusai.modules.agent import night_shift

    return row.topic == memory_rows.FOUND and not (
        night_shift.authors(ctx.bus.db, row) & {memory_rows.PERSON, ""}
    )


def keep(
    ctx: Context,
    text: str,
    *,
    source: str,
    author: str | None = None,
    agent: str = "session",
    evidence: Iterable[str] = (),
    replaces: int | None = None,
    forget: bool = False,
    work: UnitOfWork | None = None,
) -> Kept:
    """Saves one, or changes the one it corrects. What the person wrote, edited or said no to
    is left as it is."""
    from nexusai.modules.agent import night_shift

    text = " ".join(text.split())
    author = author or source
    if not forget and night_shift.personal(text):
        return Kept("personal")
    if not forget and ORDER.search(text):
        return Kept("order")
    rows = memory_rows.listing(ctx)
    if replaces is not None:
        old = next((r for r in rows if r.id == replaces), None)
        if old is None or old.status != "active" or not _agents_own(ctx, old):
            return Kept("not_yours", old)
        changes: dict[str, Any] = (
            {"expires_at": memory_rows.now()}
            if forget
            else {
                "text": text,
                "evidence": list(dict.fromkeys([*old.evidence, *evidence])),
                "expires_at": None,
                "replaced_by": None,
            }
        )
        row = memory_rows.edit(
            ctx, old.id, old.version, author=author, status="active", source=source, work=work,
            **changes,
        )  # fmt: skip
        return Kept("stopped" if forget else "changed", row)
    same = [
        r
        for r in rows
        if r.kind == "fact" and not r.expired and night_shift.says_same(r.text, text)
    ]
    for status, outcome in (("declined", "declined"), ("active", "known")):
        if found := next((r for r in same if r.status == status), None):
            return Kept(outcome, found)  # type: ignore[arg-type]  # one of the two above
    row, _ = memory_rows.write(
        ctx,
        text=text,
        kind="fact",
        source=source,
        author=author,
        status="active",
        agent=agent,
        evidence=evidence,
        topic=memory_rows.FOUND,
        merge=False,
        work=work,
    )
    return Kept("kept", row)
