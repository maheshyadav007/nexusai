"""M5 Recall: which memory rows a run is given. One function serves the run, `read_memory` and the
agent page, so the page shows exactly what a run gets (INTELLIGENCE_LAYER §10)."""

import calendar
import concurrent.futures
import math
import re
import time
from collections import Counter
from collections.abc import Collection, Sequence
from dataclasses import dataclass, field
from typing import Any

from nexusai.kernel.module import Context
from nexusai.modules.agent import plugins

WORD = re.compile(r"[a-z0-9]+")
# Words that match everything, so they rank nothing.
STOP = frozenset(
    [
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "has",
        "have",
        "i",
        "if",
        "in",
        "is",
        "it",
        "its",
        "me",
        "my",
        "of",
        "on",
        "or",
        "our",
        "so",
        "that",
        "the",
        "their",
        "them",
        "they",
        "this",
        "to",
        "was",
        "we",
        "what",
        "when",
        "who",
        "will",
        "with",
        "you",
        "your",
        "about",
        "not",
    ]
)
# Merging two rankings by place, not score (reciprocal rank fusion).
FUSION = 60
MEANING_SECONDS = 1.0
# NIGHT_SHIFT_PLAN §6. Who the person is and how they like things matter in every run, so they go
# first, within this share of the facts (600 of 2,000 characters).
BASICS = frozenset({"me", "style"})
BASICS_SHARE = 0.3
# Given only when the request is about them, what an agent found included; a habit is for offering
# a routine, never pushed.
WHEN_NAMED = frozenset({"person", "project", "found"})
# A word in more rows than this says nothing about which one is meant.
FEW = 3
NEVER_PUSHED = frozenset({"habit"})
NAME = re.compile(r"\b[A-Z][A-Za-z0-9]*")
DATES = frozenset(name.lower() for name in (*calendar.month_name, *calendar.day_name) if name)
DEFAULT_MEMORY = {"reads": ["all"], "instructions": 12, "factsChars": 2000}
# The parts of a prompt, by name, in the order an agent file lists them (decision 25: each is a
# switch). An agent whose file lists none gets these.
DEFAULT_CONTEXT = (
    "system",
    "conversation",
    "who-you-are",
    "role",
    "routine",
    "instructions",
    "about",
    "facts",
    "writing-samples",
)
LAYER_OF = {
    "system": "System prompt",
    "conversation": "Talking with the person",
    "who-you-are": "Who you are",
    "role": "Agent prompt",
    "routine": "This routine",
    "know-how": "Know-how",
    "instructions": "Your instructions",
    "about": "About the person",
    "corrections": "What you corrected",
    "top-contacts": "What the mailbox shows",
    "facts": "Memory",
    "brief-now": "The brief on Today now",
    "ask-in-passing": "Ask in passing",
}
# Parts inside the Mail agent's task rather than layers of their own.
TASK_PARTS = frozenset(
    {"addressed-alone", "names-you", "starred", "marked-important", "writing-samples"}
)


# A memory row, or anything with its fields (the retrieval set's rows): id, kind, agent, who,
# text, updated.
Row = Any


@dataclass
class Memory:
    """An agent file's `memory:`: the scopes it reads and what is pushed at most."""

    reads: list[str]
    instructions: int
    facts_chars: int

    def reads_row(self, row: Row) -> bool:
        return "*" in self.reads or row.agent in self.reads


@dataclass
class Recalled:
    instructions: list[Any] = field(default_factory=list)
    facts: list[Any] = field(default_factory=list)
    # In scope but over the file's limit: "no room", told apart from "not matched".
    cut: list[Any] = field(default_factory=list)
    matched: list[str] = field(default_factory=list)
    # Every row in scope, most relevant first: what read_memory pages through and the score reads.
    ranked: list[Any] = field(default_factory=list)
    meaning: bool = False
    seconds: float = 0.0

    @property
    def pushed(self) -> list[Any]:
        return [*self.instructions, *self.facts]


def memory_of(agent: str) -> Memory:
    """From the agent's file, or the default for an agent whose file says nothing."""
    found = plugins.agent_files().get(agent)
    raw = (found.ours.get("memory") if found else None) or {}
    merged = {**DEFAULT_MEMORY, **(raw if isinstance(raw, dict) else {})}
    reads = [str(scope) for scope in merged["reads"]]
    if "*" not in reads and agent not in reads:
        reads.append(agent)
    return Memory(reads, int(merged["instructions"]), int(merged["factsChars"]))


def context_of(agent: str) -> list[str]:
    """The agent file's `context:`; unknown names are refused when the file is read."""
    found = plugins.agent_files().get(agent)
    listed = found.ours.get("context") if found else None
    if not isinstance(listed, list):
        return list(DEFAULT_CONTEXT)
    unknown = [part for part in listed if part not in LAYER_OF and part not in TASK_PARTS]
    if unknown:
        raise ValueError(f"{agent}'s context lists parts that don't exist: {unknown}")
    return [str(part) for part in listed]


def words(text: str) -> list[str]:
    return [w for w in WORD.findall(text.lower()) if w not in STOP]


def narrowness(row: Row) -> int:
    """Someone, then an agent, then everyone (IL-35)."""
    return 0 if row.who else 1 if row.agent != "all" else 2


def keyword(text: str, rows: Sequence[Row]) -> list[tuple[Any, float]]:
    """BM25 over the rows' text, best first; only rows sharing a word.
    shortcut: in Python over the rows in scope (a few hundred at most), not an FTS5 table; move to
    FTS5 if a Home keeps thousands of rows."""
    query = set(words(text))
    if not query or not rows:
        return []
    docs = [words(row.text) for row in rows]
    average = sum(len(d) for d in docs) / len(docs) or 1.0
    df = Counter(w for d in docs for w in set(d))
    scored = []
    for row, doc in zip(rows, docs, strict=True):
        counts = Counter(doc)
        score = 0.0
        for w in query & counts.keys():
            idf = math.log(1 + (len(docs) - df[w] + 0.5) / (df[w] + 0.5))
            tf = counts[w]
            score += idf * tf * 2.2 / (tf + 1.2 * (0.25 + 0.75 * len(doc) / average))
        if score:
            scored.append((row.id, score))
    return sorted(scored, key=lambda item: -item[1])


def named(text: str, row: Row) -> bool:
    """Whether the request names what a row is about: one of the names in it, or, in a row with
    none, any of its words."""
    names = {w.lower() for w in NAME.findall(row.text)} - DATES - STOP
    return bool(set(words(text)) & (names or set(words(row.text))))


def about_it(text: str, row: Row, common: Collection[str]) -> bool:
    """Whether the request is about a row: it names it, or uses the row's own words that few other
    rows have ("releases" for "Sam covers releases"). One word is little for a project, whose
    notes would come with everything near it, so that takes two."""
    shared = {w for w in set(words(text)) & set(words(row.text)) if len(w) > 2}
    return named(text, row) or len(shared - DATES - set(common)) >= (
        2 if _topic(row) == "project" else 1
    )


def _topic(row: Row) -> str:
    return getattr(row, "topic", "")


def fuse(*rankings: list[Any]) -> list[Any]:
    """Ids ranked by their places in each ranking."""
    total: dict[Any, float] = {}
    for ranking in rankings:
        for place, identifier in enumerate(ranking):
            total[identifier] = total.get(identifier, 0.0) + 1 / (FUSION + place)
    return sorted(total, key=lambda identifier: -total[identifier])


def rank(
    rows: Sequence[Row],
    text: str,
    senders: Collection[str] | None,
    memory: Memory,
    meaning: list[Any] | None = None,
    close: Collection[Any] = (),
) -> Recalled:
    """The pure part: rows already active and unexpired. Scope is exact: the file's scopes, and a
    row about someone only when the run is about them (a chat, with no senders, holds none back).
    Instructions are always pushed up to the limit; facts are ranked into what's left, the basics
    first. `close` are the rows whose meaning stands out for this text, not merely the nearest."""
    wanted = {s.casefold() for s in senders} if senders is not None else None
    scoped = [
        row
        for row in rows
        if memory.reads_row(row) and (not row.who or wanted is None or bool(wanted & set(row.who)))
    ]
    ordered = sorted(sorted(scoped, key=lambda r: r.updated, reverse=True), key=narrowness)
    told = [row for row in ordered if row.kind == "instruction"]
    found = Recalled(instructions=told[: memory.instructions], cut=told[memory.instructions :])
    by_id = {row.id: row for row in ordered}
    keyed = keyword(text, ordered)
    # A row about this sender is the most relevant there is.
    about = [row.id for row in ordered if row.who and wanted]
    ids = fuse(about, [i for i, _ in keyed], [i for i in meaning or [] if i in by_id])
    found.ranked = [by_id[i] for i in ids]
    spent = 0
    for row in sorted(ordered, key=lambda r: r.updated, reverse=True):
        fits = spent + len(row.text) <= memory.facts_chars * BASICS_SHARE
        if fits and row.kind == "fact" and _topic(row) in BASICS:
            spent += len(row.text)
            found.facts.append(row)
    given = {row.id for row in found.facts}
    query = set(words(text))
    rows_with = Counter(w for row in ordered for w in set(words(row.text)) & query)
    common = {w for w, count in rows_with.items() if count > FEW}
    # Matched facts first, then the newest of the rest while there's room: a small memory is
    # sent whole, and a large one keeps what fits the input.
    rest = [row for row in ordered if row.id not in set(ids)]
    for row in found.ranked + sorted(rest, key=lambda r: r.updated, reverse=True):
        if row.kind != "fact" or row.id in given or _topic(row) in NEVER_PUSHED:
            continue
        if _topic(row) in WHEN_NAMED and not (
            row.id in about or row.id in close or about_it(text, row, common)
        ):
            continue
        if spent + len(row.text) > memory.facts_chars:
            continue
        spent += len(row.text)
        found.facts.append(row)
    found.matched = sorted(
        {*(w for row in found.facts for w in set(words(row.text)) & query)}
        | {f"sender {who}" for row in found.pushed for who in row.who if wanted and who in wanted}
    )
    found.meaning = bool(meaning)
    return found


def meaning(text: str, limit: int, *, stands_out: bool = False) -> list[Any] | None:
    """Row ids nearest in meaning, or only those that stand out from what this text usually gets;
    None if the index isn't ready in time (keyword alone)."""
    from nexusai.modules.semantic import module as semantic

    engine = semantic.engine()
    try:
        if engine is None or not engine.is_ready() or not text.strip():
            return None
    except Exception:  # noqa: BLE001 - an index closing as the run starts
        return None
    pool = concurrent.futures.ThreadPoolExecutor(max_workers=1)
    try:
        hits = pool.submit(engine.search, text, {"memory"}, limit, closest_anyway=not stands_out)
        return [int(hit.ref.split(".")[0]) for hit in hits.result(timeout=MEANING_SECONDS)]
    except Exception:  # noqa: BLE001 - a slow or failed index falls back to keyword
        return None
    finally:
        pool.shutdown(wait=False)


def recall(
    ctx: Context,
    agent: str,
    text: str,
    *,
    account: str | None,
    senders: Collection[str] | None = None,
    exclude: int | None = None,
) -> Recalled:
    from nexusai.modules.agent import memory_rows

    started = time.monotonic()
    rows = [
        row
        for row in memory_rows.listing(ctx, status="active")
        if not row.expired
        and row.id != exclude
        and (not row.account or not account or row.account == account)
    ]
    near = meaning(text, 20)
    # Nearest alone would bring every project into every chat, so those need to stand out.
    topical = near and any(row.topic in WHEN_NAMED for row in rows)
    close = (meaning(text, 20, stands_out=True) or []) if topical else []
    found = rank(rows, text, senders, memory_of(agent), near, close)
    found.seconds = round(time.monotonic() - started, 3)
    return found


def header(found: Recalled) -> str:
    """What the agent reads above its pushed rows."""
    counts = f"{len(found.instructions)} instructions, {len(found.facts)} facts"
    why = f" (matched on {', '.join(found.matched[:6])})" if found.matched else ""
    cut = f" {len(found.cut)} more instructions were left out for room." if found.cut else ""
    return f"Searched for this run: {counts}{why}. Other words may find more: read_memory.{cut}"


def record(found: Recalled) -> dict[str, Any]:
    """What a run's record keeps: the rows pushed and cut, with their versions."""
    return {
        "pushed": [{"id": r.id, "version": getattr(r, "version", None)} for r in found.pushed],
        "cut": [{"id": r.id, "version": getattr(r, "version", None)} for r in found.cut],
        "matched": found.matched,
        "meaning": found.meaning,
        "seconds": found.seconds,
    }
