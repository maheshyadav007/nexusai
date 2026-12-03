"""Build a task for a node: what it is asked, why, and the slice of the book it is shown."""

from research_engine.book import BookState, NodeView
from research_engine.config import EngineConfig
from research_engine.contracts.common import NodeState
from research_engine.contracts.messages import (
    ContextSlice,
    FindingRef,
    SkillRef,
    TaskAssignment,
    TaskKind,
    ToolSpec,
)
from research_engine.policy import Similarity, already_tried

COMMON_INSTRUCTIONS = [
    "Cite only source ids returned by your own tool calls in this task, "
    "or finding ids listed above.",
    'If the question can\'t be answered, report status "blocked" with a blocker that says what '
    "fails, why, and up to 3 other fields to try.",
    "Propose at most 3 new threads, and only ones clearly different from those listed.",
    "Keep the summary under 120 words.",
]

KIND_INSTRUCTIONS: dict[TaskKind, list[str]] = {
    "plan": ["Propose 1 to 3 research directions as proposals. Don't research them yourself."],
    "explore": ["Research this direction and report findings with their sources."],
    "probe": ["Answer only this narrow question. Report findings with their sources."],
    "rank": ["Compare the two ideas and report which is stronger, with ratings."],
    "draft": ["Write the draft from the findings listed; cite every claim."],
}

NODE_TASK: dict[str, TaskKind] = {"root": "plan", "thread": "explore", "probe": "probe"}


def _parent_brief(state: BookState, n: NodeView) -> str:
    if n.parent_id is None:
        return "This is the root idea; there is no parent."
    p = state.nodes[n.parent_id]
    brief = f"{p.title}: {p.question}"
    if p.last_reason:
        brief += f" Latest: {p.last_reason}"
    return brief[:4000]


def _top_findings(state: BookState, n: NodeView, sim: Similarity, k: int = 8) -> list[FindingRef]:
    goal = f"{n.title}. {n.question}"
    scored = sorted(
        state.findings.items(),
        key=lambda kv: (-sim.score(goal, kv[1][1].claim), list(state.findings).index(kv[0])),
    )
    return [FindingRef(id=fid, claim=f.claim, cites=list(f.cites)) for fid, (_, f) in scored[:k]]


def _signals_since(state: BookState, n: NodeView) -> list[str]:
    if n.state is not NodeState.stale:
        return []
    return [f"{s.doc_id}: {s.title} ({s.published})"[:300] for s in state.signals[-5:]]


def build_slice(state: BookState, node_id: str, sim: Similarity) -> ContextSlice:
    n = state.nodes[node_id]
    siblings = []
    if n.parent_id is not None:
        siblings = [
            state.nodes[c].title[:300] for c in state.nodes[n.parent_id].children if c != node_id
        ]
    open_blockers = [
        f"{b.what_fails}: {b.because}"[:300]
        for nid, b in state.blockers.values()
        if state.nodes[nid].state is NodeState.blocked
    ]
    return ContextSlice(
        root_goal=state.goal,
        parent_brief=_parent_brief(state, n),
        top_findings=_top_findings(state, n, sim),
        open_blockers=open_blockers[:5],
        already_tried=already_tried(state),
        sibling_titles=siblings[:10],
        signals_since_last_run=_signals_since(state, n),
    )


def build_assignment(
    state: BookState,
    node_id: str,
    task_id: str,
    cfg: EngineConfig,
    sim: Similarity,
    tools: list[ToolSpec],
    skills: list[SkillRef] | None = None,
    kind: TaskKind | None = None,
) -> TaskAssignment:
    n = state.nodes[node_id]
    k = kind or NODE_TASK[n.kind]
    return TaskAssignment(
        task_id=task_id,
        root_id=state.root_id,
        node_id=node_id,
        node_kind=n.kind,
        kind=k,
        goal=n.question,
        why=n.why,
        context=build_slice(state, node_id, sim),
        instructions=[*KIND_INSTRUCTIONS[k], *COMMON_INSTRUCTIONS],
        skills=skills or [],
        tools=tools,
        budget=cfg.node_budget,
    )
