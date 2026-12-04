"""The node state machine and the shape rules of the tree.

The tree is at most two levels below the root: root → thread → probe. A probe can't have
children; what it would open is proposed as a sibling thread under the root instead.
"""

from research_engine.contracts.common import NodeKind, NodeState

S = NodeState

TRANSITIONS: dict[NodeState, frozenset[NodeState]] = {
    S.proposed: frozenset({S.queued, S.rejected}),
    S.queued: frozenset({S.running, S.waiting, S.pruned}),
    S.waiting: frozenset({S.queued, S.pruned, S.failed}),
    S.running: frozenset({S.reported, S.failed, S.blocked, S.waiting}),
    S.reported: frozenset({S.merged, S.failed, S.waiting}),
    S.merged: frozenset({S.stale, S.pruned}),
    S.blocked: frozenset({S.stale, S.pruned}),
    S.failed: frozenset({S.queued, S.pruned}),
    S.stale: frozenset({S.queued, S.pruned}),
    S.rejected: frozenset(),
    S.pruned: frozenset(),
}
"""Allowed moves. `running → waiting` and `reported → waiting` are work cut short (by the
budget or a crash); it runs again next time. `waiting → failed`: it stopped unfinished too
often (`max_halts`)."""

TERMINAL = frozenset(s for s, nxt in TRANSITIONS.items() if not nxt)

CHILD_KIND: dict[NodeKind, NodeKind | None] = {
    "root": "thread",
    "thread": "probe",
    "probe": None,
    "consolidate": None,
}
"""The only kind a node of each kind may have as a child. A `consolidate` node also sits
under the root, but only the engine makes one (one per cycle)."""

DEPTH: dict[NodeKind, int] = {"root": 0, "thread": 1, "probe": 2, "consolidate": 1}

RESEARCH = frozenset({"thread", "probe"})
"""Kinds that do research: these count as directions, ideas and room in the tree."""


def can_move(frm: NodeState, to: NodeState) -> bool:
    return to in TRANSITIONS[frm]


def colour(state: NodeState, score: float | None, bar: float) -> str:
    """How the viewer shows a node: green, red, amber, grey or faded."""
    if state is S.running:
        return "amber"
    if state in (S.failed, S.blocked):
        return "red"
    if state is S.merged and score is not None and score >= bar:
        return "green"
    if state in (S.pruned, S.rejected):
        return "faded"
    return "grey"
