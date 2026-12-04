"""Build a task for a node: what it is asked, why, and the slice of the book it is shown."""

from typing import Literal

from research_engine.book import BookState, NodeView
from research_engine.config import EngineConfig
from research_engine.contracts.common import NodeState
from research_engine.contracts.events import ToolCalled
from research_engine.contracts.messages import (
    ContextSlice,
    FindingRef,
    PlanStep,
    SkillRef,
    TaskAssignment,
    TaskKind,
    ToolSpec,
)
from research_engine.policy import OPEN, Similarity, already_tried
from research_engine.task_profiles import TASK_PROFILES, instructions
from research_engine.tree import RESEARCH

NODE_TASK: dict[str, TaskKind] = {
    "root": "plan",
    "thread": "explore",
    "probe": "probe",
    "consolidate": "consolidate",
}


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
    order = {fid: i for i, fid in enumerate(state.findings)}
    scored = sorted(
        state.live_findings().items(),
        key=lambda kv: (-sim.score(goal, kv[1][1].claim), order[kv[0]]),
    )
    return [FindingRef(id=fid, claim=f.claim, cites=list(f.cites)) for fid, (_, f) in scored[:k]]


def _signals_since(state: BookState, n: NodeView) -> list[str]:
    return n.new_signals[-5:]


def steer_text(state: BookState) -> str | None:
    """The steer in force, as the model reads it."""
    st = state.steer
    if st is None:
        return None
    parts = []
    if st.focus:
        parts.append("Focus on: " + "; ".join(st.focus) + ".")
    if st.avoid:
        parts.append("Stay away from: " + "; ".join(st.avoid) + ".")
    if st.note:
        parts.append(st.note)
    return " ".join(parts)[:4000] or None


def _in_progress(state: BookState, node_id: str) -> list[str]:
    live = [
        n
        for n in state.research_nodes()
        if n.id != node_id and n.state in OPEN and n.state is not NodeState.proposed
    ]
    return [f"{n.title}: {n.question}"[:300] for n in live][:12]


def _coverage(state: BookState, entries: list[ToolCalled]) -> tuple[list[str], list[str]]:
    queries: list[str] = []
    sources: list[str] = []
    for ev in reversed(entries):
        if not ev.ok:
            continue
        q = ev.args.get("query")
        if isinstance(q, str) and q.strip() and q not in queries:
            queries.append(q.strip()[:300])
        for sid in ev.source_ids:
            if sid not in sources:
                sources.append(sid)
    return queries[:20], sources[:40]


def _ideas(state: BookState) -> list[str]:
    done = [n for n in state.research_nodes() if n.state is NodeState.merged]
    done.sort(key=lambda n: -(n.score or 0.0))
    lines = []
    for n in done[:30]:
        score = f"{n.score:.2f}" if n.score is not None else "no score"
        lines.append(f"{n.id}: {n.title} ({score}): {n.last_reason}"[:300])
    return lines


def build_slice(
    state: BookState,
    node_id: str,
    sim: Similarity,
    calls: list[ToolCalled] | None = None,
) -> ContextSlice:
    """`calls`: every tool call in the book, oldest first, for what was searched and read."""
    n = state.nodes[node_id]
    siblings = []
    if n.parent_id is not None:
        siblings = [
            state.nodes[c].title[:300]
            for c in state.nodes[n.parent_id].children
            if c != node_id and state.nodes[c].kind in RESEARCH
        ]
    queries, sources = _coverage(state, calls or [])
    consolidating = n.kind == "consolidate"
    open_blockers = [
        f"{b.what_fails}: {b.because}"[:300]
        for nid, b in state.blockers.values()
        if state.nodes[nid].state is NodeState.blocked
    ]
    return ContextSlice(
        root_goal=state.goal,
        parent_brief=_parent_brief(state, n),
        top_findings=[] if consolidating else _top_findings(state, n, sim),
        open_blockers=open_blockers[:5],
        already_tried=already_tried(state),
        sibling_titles=[] if consolidating else siblings[:10],
        signals_since_last_run=_signals_since(state, n),
        in_progress=[] if consolidating else _in_progress(state, node_id),
        queries_run=[] if consolidating else queries,
        sources_read=[] if consolidating else sources,
        steer=steer_text(state),
        ideas=_ideas(state) if consolidating else [],
        all_findings=(
            [
                FindingRef(id=fid, claim=f.claim, cites=list(f.cites))
                for fid, (_, f) in list(state.live_findings().items())[:40]
            ]
            if consolidating
            else []
        ),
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
    calls: list[ToolCalled] | None = None,
    reply_via: Literal["json", "mcp"] | None = None,
    tool_prefix: str | None = None,
) -> TaskAssignment:
    n = state.nodes[node_id]
    k = kind or NODE_TASK[n.kind]
    run = state.open_run
    tp = TASK_PROFILES[k]
    earlier = [t for t in state.tasks.values() if t.node_id == node_id]
    left = state.plans.get(earlier[-1].task_id) if earlier else None
    if left and any(s.status != "completed" for s in left):
        plan = [
            s.model_copy(update={"status": "pending"}) if s.status == "in_progress" else s
            for s in left
        ]
    else:
        plan = [PlanStep(content=s) for s in tp.steps]
    if k == "consolidate":
        title = f"{tp.label} · Cycle {max(1, len(state.runs))}"
    else:
        title = f"{tp.label} · {n.title}"
    return TaskAssignment(
        task_id=task_id,
        root_id=state.root_id,
        node_id=node_id,
        node_kind=n.kind,
        kind=k,
        goal=n.question,
        why=n.why,
        context=build_slice(state, node_id, sim, calls),
        instructions=instructions(k),
        skills=skills or [],
        tools=tools,
        budget=cfg.node_budget,
        profile=state.profile,
        cycle=len(state.runs) if run is not None else None,
        reply_via=reply_via,
        plan=plan if reply_via == "mcp" else [],
        title=title[:300],
        tool_prefix=tool_prefix if reply_via == "mcp" else None,
    )
