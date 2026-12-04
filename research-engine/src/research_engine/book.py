"""The research book: an append-only, hash-chained ledger and the state folded from it.

Every write goes through `Book.append`, which checks the entry against the current state before
it is stored. So the rules below hold for every book, whoever drives the engine:

- a node's state only moves along `tree.TRANSITIONS`;
- the tree has the shape root → thread → probe, and nothing deeper;
- a finding or blocker cites only sources its own node fetched, findings already in the book,
  or the sources those findings cite;
- a run is opened before it is used and closed once;
- the hash chain is unbroken, so a changed or lost entry shows.
"""

import contextlib
import copy
import hashlib
import json
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from research_engine.contracts.common import Cost, NodeKind, NodeState
from research_engine.contracts.events import (
    Actor,
    ArtifactDrafted,
    BlockerAdded,
    BookPaused,
    BookResumed,
    BudgetRefused,
    BudgetReserved,
    BudgetSettled,
    CheckpointWritten,
    Event,
    FindingAdded,
    FindingsMerged,
    LedgerEntry,
    ModelReplied,
    NodeMoved,
    NodeProposed,
    PlanUpdated,
    ResultRefused,
    ResultSubmitted,
    RootStarted,
    RunEnded,
    RunStarted,
    ScoreChanged,
    SessionLinked,
    SignalReceived,
    SteerGiven,
    TaskAssigned,
    ToolCalled,
    UsageRecorded,
    WrapUpAsked,
)
from research_engine.contracts.messages import (
    Blocker,
    Finding,
    PlanStep,
    Profile,
    Signal,
    Steer,
    TaskAssignment,
    TaskResult,
)
from research_engine.errors import LedgerConflict, LedgerError
from research_engine.ports import Clock, Store, SystemClock
from research_engine.profiles import DEFAULT as DEFAULT_PROFILE
from research_engine.tree import CHILD_KIND, DEPTH, RESEARCH, can_move

GENESIS = "0" * 64


__all__ = ["Book", "BookState", "LedgerError", "NodeView", "apply", "fold"]


@dataclass
class NodeView:
    id: str
    kind: NodeKind
    parent_id: str | None
    title: str
    question: str
    why: str
    domain: str | None
    state: NodeState
    depth: int
    score: float | None = None
    score_parts: dict[str, float] = field(default_factory=dict)
    children: list[str] = field(default_factory=list)
    finding_ids: list[str] = field(default_factory=list)
    blocker_ids: list[str] = field(default_factory=list)
    sources: set[str] = field(default_factory=set)
    """What this node read: citable."""
    listed: set[str] = field(default_factory=set)
    """What a search showed this node without it reading it: nameable as search_results."""
    spent: Cost = field(default_factory=Cost)
    last_reason: str = ""
    spent_at_task_start: Cost = field(default_factory=Cost)
    reserved: Cost = field(default_factory=Cost)
    """Budget held for this node's current task, released when the task settles."""
    session: str | None = None
    """The worker session holding the current task."""
    engine: str | None = None
    """The engine that handed out the current task."""
    lease_until: str | None = None
    """When the current task is handed back if its worker stays silent (ISO time, UTC)."""
    lease_seconds: int | None = None
    new_signals: list[str] = field(default_factory=list)
    """Signals that touched this node since its last task. Cleared when a task is assigned."""
    run_id: str | None = None
    """The run (cycle) the node was proposed in."""
    halts: int = 0
    """Times a task of this node stopped before it finished (went silent, crashed, halted)."""


@dataclass
class RunView:
    id: str
    reason: str
    started_seq: int
    started_at: str
    ended_seq: int | None = None
    summary: str = ""
    spent: Cost = field(default_factory=Cost)
    trigger: str | None = None
    wrap_up: str | None = None
    """Set when the person asked to end this cycle's exploring."""
    tasks: int = 0
    """Tasks handed out in this run."""


@dataclass
class BookState:
    root_id: str
    title: str = ""
    goal: str = ""
    watch_terms: list[str] = field(default_factory=list)
    profile: Profile = field(default_factory=lambda: DEFAULT_PROFILE)
    nodes: dict[str, NodeView] = field(default_factory=dict)
    findings: dict[str, tuple[str, Finding]] = field(default_factory=dict)
    blockers: dict[str, tuple[str, Blocker]] = field(default_factory=dict)
    tasks: dict[str, TaskAssignment] = field(default_factory=dict)
    runs: list[RunView] = field(default_factory=list)
    signals: list[Signal] = field(default_factory=list)
    artifacts: list[ArtifactDrafted] = field(default_factory=list)
    spent: Cost = field(default_factory=Cost)
    spent_by_day: dict[str, Cost] = field(default_factory=dict)
    reserved: Cost = field(default_factory=Cost)
    steers: list[Steer] = field(default_factory=list)
    """Every steer the person gave, oldest first. `steer` is the one in force."""
    merged_into: dict[str, str] = field(default_factory=dict)
    """Finding id → the finding it was merged into (a duplicate)."""
    checkpoints: list[CheckpointWritten] = field(default_factory=list)
    results: dict[str, TaskResult] = field(default_factory=dict)
    """Task id → the result exactly as the worker sent it."""
    sessions: dict[str, str] = field(default_factory=dict)
    """Task id → the harness session that worked on it."""
    plans: dict[str, list[PlanStep]] = field(default_factory=dict)
    """Task id → its checklist as last sent."""
    titles: dict[str, str] = field(default_factory=dict)
    """Task id → the session's latest name."""
    paused: BookPaused | None = None
    """Set while the book is paused."""
    last_seq: int = 0
    last_hash: str = GENESIS

    def task_spent(self, node_id: str) -> Cost:
        """What a node has spent on its current task so far."""
        n = self.nodes[node_id]
        a, b = n.spent, n.spent_at_task_start
        return Cost(
            tokens=a.tokens - b.tokens,
            usd_micros=a.usd_micros - b.usd_micros,
            tool_calls=a.tool_calls - b.tool_calls,
        )

    @property
    def steer(self) -> Steer | None:
        return self.steers[-1] if self.steers else None

    def live_findings(self) -> dict[str, tuple[str, Finding]]:
        """Findings not merged into another."""
        return {k: v for k, v in self.findings.items() if k not in self.merged_into}

    def research_nodes(self) -> list[NodeView]:
        return [n for n in self.nodes.values() if n.kind in RESEARCH]

    @property
    def open_run(self) -> RunView | None:
        if self.runs and self.runs[-1].ended_seq is None:
            return self.runs[-1]
        return None

    def node(self, node_id: str | None) -> NodeView:
        if node_id is None or node_id not in self.nodes:
            raise LedgerError(f"unknown node {node_id!r}")
        return self.nodes[node_id]


LATER_FIELDS = frozenset(
    {
        "in_progress",
        "queries_run",
        "sources_read",
        "steer",
        "ideas",
        "all_findings",
        "cycle",
        "reply_via",
        "trigger",
        "builds_on",
        "prior_art",
        "consolidation",
        "plan",
        "title",
        "tool_prefix",
        "listed_ids",
        "search_results",
        "consolidator_score",
    }
)
"""Fields added after books were first written. Left out of the hash while empty, so a book
written before they existed still verifies. Add every new optional field here."""


def _strip_later(v: object) -> object:
    if isinstance(v, dict):
        return {
            k: _strip_later(x)
            for k, x in v.items()
            if not (k in LATER_FIELDS and x in (None, [], {}))
        }
    if isinstance(v, list):
        return [_strip_later(x) for x in v]
    return v


def entry_hash(entry: LedgerEntry) -> str:
    """The hash of what was written: only fields the entry actually carries count. An entry
    read back from a store carries the fields its writer knew, so any optional field added
    later (anywhere, however deep) never changes an old entry's hash. A new entry carries all
    its fields (`Book._append` makes it so)."""
    body = _strip_later(entry.model_dump(mode="json", exclude={"hash"}, exclude_unset=True))
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode()).hexdigest()


def _spend(state: BookState, entry: LedgerEntry, cost: Cost) -> None:
    state.spent = state.spent + cost
    day = entry.at[:10]
    state.spent_by_day[day] = state.spent_by_day.get(day, Cost()) + cost
    if entry.node_id is not None and entry.node_id in state.nodes:
        n = state.nodes[entry.node_id]
        n.spent = n.spent + cost
    if state.open_run is not None:
        state.open_run.spent = state.open_run.spent + cost


def _check_cites(state: BookState, node: NodeView, cites: list[str], what: str) -> None:
    backed = {c for _, f in state.findings.values() for c in f.cites}
    unknown = [
        c for c in cites if c not in node.sources and c not in state.findings and c not in backed
    ]
    if unknown:
        raise LedgerError(
            f"{what} on {node.id} cites {', '.join(unknown)}, which this node never fetched"
        )


def apply(state: BookState, entry: LedgerEntry) -> None:
    """Fold one entry into the state. Checks everything first and changes nothing on failure."""
    if entry.root_id != state.root_id:
        raise LedgerError(f"entry for {entry.root_id} given to book {state.root_id}")
    if entry.seq != state.last_seq + 1:
        raise LedgerError(f"expected seq {state.last_seq + 1}, got {entry.seq}")
    if entry.prev_hash != state.last_hash:
        raise LedgerError(f"entry {entry.seq} does not follow entry {state.last_seq}")
    if entry.hash != entry_hash(entry):
        raise LedgerError(f"entry {entry.seq} has a wrong hash")
    if entry.seq == 1 and not isinstance(entry.event, RootStarted):
        raise LedgerError("a book starts with root.started")
    if entry.run_id is not None:
        run = state.open_run
        if (run is None or run.id != entry.run_id) and not isinstance(entry.event, RunStarted):
            raise LedgerError(f"run {entry.run_id} is not open")

    _apply_event(state, entry, entry.event)
    state.last_seq = entry.seq
    state.last_hash = entry.hash


def _apply_event(state: BookState, entry: LedgerEntry, ev: Event) -> None:  # noqa: C901
    match ev:
        case RootStarted():
            if entry.seq != 1:
                raise LedgerError("root.started can only be the first entry")
            if entry.node_id != state.root_id:
                raise LedgerError("root.started must name the root as its node")
            state.title, state.goal, state.watch_terms = ev.title, ev.goal, list(ev.watch_terms)
            state.profile = ev.profile or DEFAULT_PROFILE
            state.nodes[state.root_id] = NodeView(
                id=state.root_id,
                kind="root",
                parent_id=None,
                title=ev.title,
                question=ev.goal,
                why=f"Started by {ev.started_by}",
                domain=None,
                state=NodeState.queued,
                depth=0,
            )

        case RunStarted():
            if entry.run_id is None:
                raise LedgerError("run.started needs a run_id")
            if state.open_run is not None:
                raise LedgerError(f"run {state.open_run.id} is still open")
            if any(r.id == entry.run_id for r in state.runs):
                raise LedgerError(f"run {entry.run_id} already exists")
            state.runs.append(
                RunView(
                    entry.run_id,
                    ev.reason,
                    entry.seq,
                    entry.at,
                    trigger=ev.trigger.kind if ev.trigger else None,
                )
            )

        case RunEnded():
            run = state.open_run
            if run is None or entry.run_id != run.id:
                raise LedgerError("run.ended needs the open run's id")
            running = [n.id for n in state.nodes.values() if n.state is NodeState.running]
            if running:
                raise LedgerError(f"run can't end while {', '.join(running)} is running")
            run.ended_seq, run.summary = entry.seq, ev.summary

        case NodeProposed():
            nid = entry.node_id
            if nid is None or nid in state.nodes:
                raise LedgerError(f"node.proposed needs a new node id, got {nid!r}")
            parent = state.node(ev.parent_id)
            allowed = CHILD_KIND[parent.kind]
            if ev.node_kind == "consolidate":
                if parent.kind != "root":
                    raise LedgerError("a consolidate node sits under the root")
                if entry.actor != "engine":
                    raise LedgerError("only the engine makes a consolidate node")
            elif allowed != ev.node_kind:
                raise LedgerError(
                    f"a {parent.kind} can't have a {ev.node_kind} child"
                    + (
                        "; propose a sibling thread under the root instead"
                        if allowed is None
                        else ""
                    )
                )
            state.nodes[nid] = NodeView(
                id=nid,
                kind=ev.node_kind,
                parent_id=parent.id,
                title=ev.title,
                question=ev.question,
                why=ev.why,
                domain=ev.domain,
                state=NodeState.proposed,
                depth=DEPTH[ev.node_kind],
                run_id=entry.run_id,
            )
            parent.children.append(nid)

        case NodeMoved():
            node = state.node(entry.node_id)
            if not can_move(node.state, ev.to):
                raise LedgerError(f"{node.id} can't move from {node.state} to {ev.to}")
            if (
                node.state is NodeState.running
                and ev.to is NodeState.waiting
                and not ev.reason.startswith("Not started:")  # the session never opened
            ):
                node.halts += 1
            node.state, node.last_reason = ev.to, ev.reason

        case TaskAssigned():
            node = state.node(entry.node_id)
            a = ev.assignment
            if a.node_id != node.id or a.root_id != state.root_id or a.node_kind != node.kind:
                raise LedgerError("task.assigned must match its node and root")
            if a.task_id in state.tasks:
                raise LedgerError(f"task {a.task_id} already exists")
            if hashlib.sha256(a.prompt.encode()).hexdigest() != ev.prompt_hash:
                raise LedgerError("prompt_hash does not match the prompt")
            state.tasks[a.task_id] = a
            node.new_signals = []
            node.spent_at_task_start = node.spent
            node.session, node.lease_seconds = ev.session, ev.lease_seconds
            node.engine = ev.engine
            node.lease_until = _later(entry.at, ev.lease_seconds)
            if state.open_run is not None:
                state.open_run.tasks += 1
            if a.title:
                state.titles[a.task_id] = a.title
            if a.plan:
                state.plans[a.task_id] = list(a.plan)

        case ModelReplied():
            node = _task_of(state, entry, ev.task_id)
            _spend(state, entry, ev.cost)
            node.lease_until = _later(entry.at, node.lease_seconds)  # the worker is alive

        case ToolCalled():
            node = _task_of(state, entry, ev.task_id)
            node.sources.update(ev.source_ids)
            node.listed.update(ev.listed_ids)
            _spend(state, entry, ev.cost)
            node.lease_until = _later(entry.at, node.lease_seconds)  # the worker is alive

        case FindingAdded():
            node = state.node(entry.node_id)
            if ev.finding_id in state.findings:
                raise LedgerError(f"finding {ev.finding_id} already exists")
            _check_cites(state, node, ev.finding.cites, "finding")
            seen = (
                node.listed
                | node.sources
                | {c for _, f in state.findings.values() for c in f.cites}
            )
            unseen = [s for s in ev.finding.search_results if s not in seen]
            if unseen:
                raise LedgerError(
                    f"finding on {node.id} names search results {', '.join(unseen)} it never saw"
                )
            state.findings[ev.finding_id] = (node.id, ev.finding)
            node.finding_ids.append(ev.finding_id)

        case BlockerAdded():
            node = state.node(entry.node_id)
            if ev.blocker_id in state.blockers:
                raise LedgerError(f"blocker {ev.blocker_id} already exists")
            _check_cites(state, node, ev.blocker.cites, "blocker")
            state.blockers[ev.blocker_id] = (node.id, ev.blocker)
            node.blocker_ids.append(ev.blocker_id)

        case ScoreChanged():
            node = state.node(entry.node_id)
            node.score, node.score_parts = ev.score, dict(ev.parts)

        case SignalReceived():
            missing = [m for m in ev.matched if m not in state.nodes]
            if missing:
                raise LedgerError(f"signal matched unknown nodes {', '.join(missing)}")
            if any(s.signal_id == ev.signal.signal_id for s in state.signals):
                raise LedgerError(f"signal {ev.signal.signal_id} was already received")
            state.signals.append(ev.signal)
            line = f"{ev.signal.doc_id}: {ev.signal.title} ({ev.signal.published})"[:300]
            for m in ev.matched:
                state.nodes[m].new_signals.append(line)

        case BudgetReserved():
            node = state.node(entry.node_id)
            if node.reserved != Cost():
                raise LedgerError(f"{node.id} already holds a reservation")
            node.reserved = ev.cost
            state.reserved = state.reserved + ev.cost

        case BudgetSettled():
            node = state.node(entry.node_id)
            if ev.reserved != node.reserved:
                raise LedgerError(
                    f"budget.settled releases {ev.reserved}, but {node.id} holds {node.reserved}"
                )
            r = state.reserved
            state.reserved = Cost(
                tokens=r.tokens - ev.reserved.tokens,
                usd_micros=r.usd_micros - ev.reserved.usd_micros,
                tool_calls=r.tool_calls - ev.reserved.tool_calls,
            )
            node.reserved = Cost()

        case BudgetRefused():
            state.node(entry.node_id)

        case ArtifactDrafted():
            state.node(entry.node_id)
            state.artifacts.append(ev)

        case PlanUpdated():
            node = _task_of(state, entry, ev.task_id)
            if sum(1 for s in ev.steps if s.status == "in_progress") > 1:
                raise LedgerError("a plan has at most one step in progress")
            state.plans[ev.task_id] = list(ev.steps)
            if ev.title:
                state.titles[ev.task_id] = ev.title
            node.lease_until = _later(entry.at, node.lease_seconds)  # the worker is alive

        case ResultRefused():
            node = _task_of(state, entry, ev.task_id)
            node.lease_until = _later(entry.at, node.lease_seconds)  # the worker is alive

        case UsageRecorded():
            _task_of(state, entry, ev.task_id)
            _spend(state, entry, ev.cost)

        case WrapUpAsked():
            if state.open_run is None:
                raise LedgerError("wrapup.asked needs an open cycle")
            state.open_run.wrap_up = ev.reason

        case BookPaused():
            state.paused = ev

        case BookResumed():
            if state.paused is None:
                raise LedgerError("book.resumed, but the book is not paused")
            state.paused = None

        case SessionLinked():
            node = _task_of(state, entry, ev.task_id)
            state.sessions[ev.task_id] = ev.session
            node.session = ev.session

        case ResultSubmitted():
            _task_of(state, entry, ev.task_id)
            if ev.result.task_id != ev.task_id:
                raise LedgerError("result.submitted must carry its own task's result")
            state.results[ev.task_id] = ev.result

        case SteerGiven():
            if entry.actor not in ("person", "harness"):
                raise LedgerError("a steer comes from a person or the harness")
            unknown = [d for d in ev.steer.drop if d not in state.nodes]
            if unknown:
                raise LedgerError(f"steer drops unknown nodes {', '.join(unknown)}")
            state.steers.append(ev.steer)

        case FindingsMerged():
            for fid in [ev.keep, *ev.dropped]:
                if fid not in state.findings:
                    raise LedgerError(f"findings.merged names unknown finding {fid}")
            if ev.keep in ev.dropped:
                raise LedgerError("a finding can't be merged into itself")
            if ev.keep in state.merged_into:
                raise LedgerError(f"{ev.keep} was already merged into another finding")
            for fid in ev.dropped:
                state.merged_into[fid] = ev.keep
                for k, v in list(state.merged_into.items()):  # chains stay one step long
                    if v == fid:
                        state.merged_into[k] = ev.keep

        case CheckpointWritten():
            unknown = [i.node_id for i in ev.ideas if i.node_id not in state.nodes]
            unknown += [d for d in ev.directions if d not in state.nodes]
            unknown += [f for f in ev.key_findings if f not in state.findings]
            if unknown:
                raise LedgerError(f"checkpoint names unknown ids {', '.join(unknown)}")
            state.checkpoints.append(ev)


def _later(at: str, seconds: int | None) -> str | None:
    if seconds is None:
        return None
    t = datetime.fromisoformat(at) + timedelta(seconds=seconds)
    return t.isoformat(timespec="seconds")


def _task_of(state: BookState, entry: LedgerEntry, task_id: str) -> NodeView:
    task = state.tasks.get(task_id)
    if task is None:
        raise LedgerError(f"unknown task {task_id}")
    if task.node_id != entry.node_id:
        raise LedgerError(f"task {task_id} belongs to {task.node_id}, not {entry.node_id}")
    return state.node(task.node_id)


def fold(root_id: str, entries: list[LedgerEntry]) -> BookState:
    state = BookState(root_id=root_id)
    for e in entries:
        apply(state, e)
    return state


class Book:
    """One research book. Reads its entries from a store and writes only through `append`."""

    def __init__(self, store: Store, root_id: str, clock: Clock | None = None) -> None:
        self.store = store
        self.root_id = root_id
        self.clock = clock or SystemClock()
        self._state = fold(root_id, store.read(root_id))
        self.listeners: list[Callable[[LedgerEntry], None]] = []
        """Called after each entry is stored. This is how live views hear of changes."""
        self.lock = _CatchUpLock(self)
        """Held for each write, and by the engine around steps that read and then write, so
        several workers on one book queue for a moment instead of colliding. Taking it first
        catches the book up with entries another process wrote to the same store."""

    def sync(self) -> int:
        """Fold in entries written to the store by anyone else. Returns how many."""
        with self.lock:
            return self._sync()

    def _sync(self) -> int:
        after = getattr(self.store, "read_after", None)
        seq = self._state.last_seq
        new = after(self.root_id, seq) if callable(after) else self.store.read(self.root_id)[seq:]
        if not new:
            return 0
        trial = copy.deepcopy(self._state)
        for entry in new:
            apply(trial, entry)
        self._state = trial
        for entry in new:
            for listen in list(self.listeners):
                with contextlib.suppress(Exception):
                    listen(entry)
        return len(new)

    @classmethod
    def start(
        cls,
        store: Store,
        root_id: str,
        title: str,
        goal: str,
        *,
        clock: Clock | None = None,
        started_by: str = "person",
        watch_terms: list[str] | None = None,
    ) -> "Book":
        book = cls(store, root_id, clock)
        book.start_here(title, goal, started_by=started_by, watch_terms=watch_terms)
        return book

    def start_here(
        self,
        title: str,
        goal: str,
        *,
        started_by: str = "person",
        watch_terms: list[str] | None = None,
        profile: Profile | None = None,
    ) -> None:
        """Write the first entry of this (empty) book."""
        if self.store.read(self.root_id, upto=1):
            raise LedgerError(f"book {self.root_id} already exists")
        self.append(
            RootStarted(
                title=title,
                goal=goal,
                started_by=started_by,
                watch_terms=watch_terms or [],
                profile=profile,
            ),
            node_id=self.root_id,
            actor="person" if started_by == "person" else "harness",
        )

    @property
    def state(self) -> BookState:
        return self._state

    def append(
        self,
        event: Event,
        *,
        node_id: str | None = None,
        run_id: str | None = None,
        actor: Actor = "engine",
    ) -> LedgerEntry:
        with self.lock:
            return self._append(event, node_id=node_id, run_id=run_id, actor=actor)

    def _append(
        self, event: Event, *, node_id: str | None, run_id: str | None, actor: Actor
    ) -> LedgerEntry:
        draft = LedgerEntry.model_construct(
            root_id=self.root_id,
            seq=self._state.last_seq + 1,
            at=_iso(self.clock.now()),
            node_id=node_id,
            run_id=run_id,
            actor=actor,
            event=event,
            prev_hash=self._state.last_hash,
            hash=GENESIS,
            contract="LedgerEntry@1",
        )
        # Every field set, as it will be stored, before hashing (see entry_hash).
        full = LedgerEntry.model_validate(draft.model_dump(mode="json"))
        entry = LedgerEntry.model_validate(
            {**full.model_dump(mode="json"), "hash": entry_hash(full)}
        )
        # Check on a copy first, so a refused entry leaves the state untouched.
        trial = copy.deepcopy(self._state)
        apply(trial, entry)
        try:
            self.store.append(entry)
        except LedgerConflict as e:
            self._sync()
            raise LedgerConflict(
                f"The book changed in another process ({e}); this step stopped before entry "
                f"{entry.seq}. Try it again."
            ) from e
        self._state = trial
        for listen in list(self.listeners):
            with contextlib.suppress(Exception):  # a broken listener never blocks a write
                listen(entry)
        return entry

    def entries(self, upto: int | None = None) -> list[LedgerEntry]:
        return self.store.read(self.root_id, upto)

    def state_at(self, seq: int) -> BookState:
        """The book as it was right after entry `seq`. Used to replay the canvas."""
        return fold(self.root_id, self.store.read(self.root_id, upto=seq))

    def verify(self) -> None:
        """Re-fold every entry from the store. Raises `LedgerError` on any break."""
        fold(self.root_id, self.store.read(self.root_id))


class _CatchUpLock:
    """A re-entrant lock that catches the book up with the store when first taken, so every
    step reads the latest book even when another process writes to the same store."""

    def __init__(self, book: "Book") -> None:
        self._lock = threading.RLock()
        self._book = book
        self._depth = 0  # only the owning thread touches this

    def __enter__(self) -> "_CatchUpLock":
        self._lock.acquire()
        self._depth += 1
        if self._depth == 1:
            try:
                self._book._sync()
            except BaseException:
                self._depth -= 1
                self._lock.release()
                raise
        return self

    def __exit__(self, *exc: object) -> None:
        self._depth -= 1
        self._lock.release()


def _iso(t: datetime) -> str:
    return t.isoformat(timespec="seconds")
