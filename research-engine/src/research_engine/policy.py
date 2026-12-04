"""What gets admitted to the tree and what runs next. No model involved: plain rules on the book.

- Admission: the right place in the tree, room under the parent, room in the tree, and not a
  near-duplicate of any node or tried idea.
- Order: stale nodes first (a signal touched them), then work that waited for budget, then the
  most promising: the parent's score times a bonus for parents with fewer children.
"""

import re
from dataclasses import dataclass
from typing import Protocol

from research_engine.book import BookState, NodeView
from research_engine.config import EngineConfig
from research_engine.contracts.common import NodeKind, NodeState
from research_engine.contracts.messages import ThreadProposal
from research_engine.tree import CHILD_KIND, RESEARCH

S = NodeState
OPEN = frozenset({S.proposed, S.queued, S.waiting, S.running, S.reported, S.stale})


class Similarity(Protocol):
    def score(self, a: str, b: str) -> float: ...


_STOP = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "can",
        "for",
        "from",
        "how",
        "in",
        "is",
        "it",
        "of",
        "on",
        "or",
        "the",
        "to",
        "via",
        "what",
        "with",
        "without",
        "this",
        "that",
        "does",
        "do",
        "using",
        "use",
    }
)


class WordOverlap:
    """Default similarity: overlap of meaningful words (Jaccard). A harness can pass embeddings."""

    def _words(self, text: str) -> set[str]:
        return {w for w in re.findall(r"[a-z0-9][a-z0-9\-]*", text.lower()) if w not in _STOP}

    def score(self, a: str, b: str) -> float:
        wa, wb = self._words(a), self._words(b)
        if not wa or not wb:
            return 0.0
        return len(wa & wb) / len(wa | wb)


@dataclass(frozen=True)
class Placement:
    parent_id: str
    kind: NodeKind


def place(state: BookState, proposer_id: str) -> Placement:
    """Where a node's proposal goes. A probe's proposal becomes a sibling thread under the root."""
    proposer = state.nodes[proposer_id]
    child = CHILD_KIND[proposer.kind]
    if child is None:
        return Placement(parent_id=state.root_id, kind="thread")
    return Placement(parent_id=proposer.id, kind=child)


@dataclass(frozen=True)
class Admission:
    ok: bool
    reason: str
    novelty: float
    closest: str | None = None


def _text(n: NodeView) -> str:
    return f"{n.title}. {n.question}"


def admit(
    state: BookState,
    proposal: ThreadProposal,
    placement: Placement,
    cfg: EngineConfig,
    sim: Similarity,
    exclude: str | None = None,
) -> Admission:
    """`exclude` is a node already in the book being admitted late (after a crash).

    The root's children are counted only while open, so later cycles can open new directions
    under it; a thread's children are counted for good, which keeps each thread narrow."""
    parent = state.nodes[placement.parent_id]
    if parent.state in (S.rejected, S.pruned):
        return Admission(False, f"Its parent {parent.id} is {parent.state}.", 0.0)
    text = f"{proposal.title}. {proposal.question}"
    avoided = avoids(state, text)
    if avoided is not None:
        return Admission(False, f"The person asked to avoid {avoided!r}.", 0.0)
    live_children = [
        c
        for c in parent.children
        if c != exclude
        and state.nodes[c].state is not S.rejected
        and state.nodes[c].kind in RESEARCH
        and (parent.kind != "root" or state.nodes[c].state in OPEN)
    ]
    if len(live_children) >= cfg.max_children:
        what = "open directions" if parent.kind == "root" else "children"
        return Admission(False, f"{parent.id} already has {cfg.max_children} {what}.", 0.0)
    open_nodes = [
        n
        for n in state.nodes.values()
        if n.state in OPEN and n.id != exclude and n.kind in RESEARCH
    ]
    if len(open_nodes) >= cfg.max_open_nodes:
        return Admission(False, f"The tree already has {cfg.max_open_nodes} open nodes.", 0.0)

    best, closest = 0.0, None
    for n in state.nodes.values():
        if n.kind not in RESEARCH or n.id == exclude:
            continue
        s = sim.score(text, _text(n))
        if s > best:
            best, closest = s, n.id
    novelty = round(1.0 - best, 3)
    if closest is not None and best >= cfg.duplicate_similarity:
        return Admission(
            False,
            f"Too close to {closest} ({best:.2f} similar). Already tried or in progress.",
            novelty,
            closest,
        )
    return Admission(
        True, f"Novelty {novelty:.2f} against everything tried so far.", novelty, closest
    )


def _mentions(text: str, term: str) -> bool:
    words = WordOverlap()._words(term)
    have = WordOverlap()._words(text)
    return bool(words) and words <= have


def avoids(state: BookState, text: str) -> str | None:
    """The steer's avoid term this text is about, or None."""
    st = state.steer
    if st is None:
        return None
    return next((t for t in st.avoid if _mentions(text, t)), None)


def focused(state: BookState, n: NodeView) -> bool:
    st = state.steer
    return st is not None and any(_mentions(_text(n), t) for t in st.focus)


def already_tried(state: BookState, limit: int = 10) -> list[str]:
    """One line per rejected, failed, blocked or pruned node, newest first, for the prompt."""
    done = [
        n for n in state.research_nodes() if n.state in (S.rejected, S.failed, S.blocked, S.pruned)
    ]
    lines = [f"{n.title} ({n.state}: {n.last_reason})"[:300] for n in reversed(done)]
    return lines[:limit]


def _parent_score(state: BookState, n: NodeView) -> float:
    if n.parent_id is None:
        return 1.0
    p = state.nodes[n.parent_id]
    return p.score if p.score is not None else 0.5


def priority(state: BookState, n: NodeView) -> float:
    parent = state.nodes[n.parent_id] if n.parent_id else None
    siblings = len(parent.children) if parent else 1
    p = _parent_score(state, n) / (1.0 + 0.25 * (siblings - 1))
    return p * 1.5 if focused(state, n) else p


def next_to_run(state: BookState) -> list[str]:
    """Nodes ready to run, best first. Ties keep tree order, so the result is deterministic."""
    order = {nid: i for i, nid in enumerate(state.nodes)}
    ready = [
        n
        for n in state.nodes.values()
        if n.state in (S.queued, S.stale, S.waiting) and n.kind != "consolidate"
    ]

    def key(n: NodeView) -> tuple[int, float, int]:
        band = {S.stale: 0, S.waiting: 1, S.queued: 2}[n.state]
        return (band, -priority(state, n), order[n.id])

    return [n.id for n in sorted(ready, key=key)]


def to_expand(state: BookState, cfg: EngineConfig) -> str | None:
    """The merged root or thread most worth a new plan: high score, room for children, fewest."""
    best: tuple[float, int, str] | None = None
    for i, n in enumerate(state.nodes.values()):
        if n.kind in ("probe", "consolidate") or n.state is not S.merged:
            continue
        live = [
            c
            for c in n.children
            if state.nodes[c].state is not S.rejected and state.nodes[c].kind in RESEARCH
        ]
        if len(live) >= cfg.max_children:
            continue
        value = (n.score if n.score is not None else 0.5) / (1.0 + len(live))
        cand = (value, -i, n.id)
        if best is None or cand > best:
            best = cand
    return best[2] if best else None
