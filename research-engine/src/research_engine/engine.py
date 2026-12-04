"""The engine: runs nodes, checks what comes back, merges it into the book.

Two drivers share one path:

- **Pull** (a harness's own agents do the thinking): `next_task` → a worker works, calling
  `record_tool` for each tool call (or `call_tool` / `call_tools`, which run the engine's
  tools) → `submit_result`. The engine never calls a model.
- **Push** (the engine runs alone, e.g. on a schedule): `tick` runs ready nodes through the
  `Model` port, one `Decision` per turn, until the run's budget or work runs out.

Either way the same checks hold: a node starts only with budget reserved; tools must be ones
the task was given, within its step limit, and idea text never goes to an external tool;
a result is merged only if every cite was fetched by that node.

Parallel work: up to `max_parallel` tasks of one book run at once, each leased to one worker
session. A worker silent for `lease_seconds` loses its task, which runs again. A worker may
make up to `max_parallel_tools` tool calls in one turn; they run at once and each is checked
and recorded on its own. Every step that reads the book and then writes holds the book's lock;
model and tool calls never do.
"""

import json
import threading
from collections.abc import Callable, Sequence
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal

from research_engine.book import Book, BookState, LedgerError, NodeView
from research_engine.budget import over, reserve, settle
from research_engine.config import EngineConfig
from research_engine.context import NODE_TASK, build_assignment
from research_engine.contracts.common import Cost, NodeState
from research_engine.contracts.events import (
    BlockerAdded,
    BookPaused,
    BookResumed,
    CheckpointIdea,
    CheckpointWritten,
    FindingAdded,
    FindingsMerged,
    LedgerEntry,
    ModelReplied,
    NodeMoved,
    NodeProposed,
    PlanUpdated,
    ResultRefused,
    ResultSubmitted,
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
    AskParent,
    CallTool,
    CallTools,
    PlanStep,
    Profile,
    Report,
    Signal,
    SkillRef,
    Steer,
    TaskAssignment,
    TaskKind,
    TaskResult,
    ThreadProposal,
    ToolCallSpec,
    ToolResult,
    ToolSpec,
    Trigger,
    TriggerKind,
)
from research_engine.errors import EngineError
from research_engine.parse import parse
from research_engine.policy import (
    Placement,
    Similarity,
    WordOverlap,
    admit,
    next_to_run,
    place,
)
from research_engine.ports import Clock, Model, Store, SystemClock, Tools
from research_engine.profiles import profile as pick_profile
from research_engine.prompts import approx_tokens, lint, with_prompt
from research_engine.tree import RESEARCH, can_move

S = NodeState


MODEL_DOWN = "The model kept failing"
"""How the reason starts when a task is handed back because its model calls raised."""


@dataclass
class Outcome:
    """What happened to one submitted result. Also written to the book, line by line."""

    node_id: str
    state: NodeState
    reason: str
    findings: list[str] = field(default_factory=list)
    blockers: list[str] = field(default_factory=list)
    admitted: list[str] = field(default_factory=list)
    rejected: list[str] = field(default_factory=list)
    score: float | None = None
    ready: int = 0
    """Tasks ready to claim right after this result, so an orchestrator refills its free slot
    on this reply instead of polling."""


@dataclass(frozen=True)
class Status:
    running: dict[str, str | None]
    """Node id → the session working on it."""
    ready: int
    free_slots: int
    max_parallel: int
    cycle: int = 0
    """The current cycle (run) number; 0 before the first."""
    phase: Literal["idle", "exploring", "consolidating"] = "idle"
    cycle_over: str | None = None
    """Why the cycle stopped exploring (a limit reached), or None."""
    consolidated: bool = False
    """This cycle's consolidate task is finished: nothing more starts in this cycle."""


@dataclass
class SteerOutcome:
    dropped: list[str] = field(default_factory=list)
    admitted: list[str] = field(default_factory=list)
    rejected: list[str] = field(default_factory=list)
    reasons: dict[str, str] = field(default_factory=dict)
    """Node id → why it was admitted or rejected."""


def amount(c: Cost) -> str:
    """Dollars, or tokens when a harness counts only tokens."""
    if c.usd_micros == 0 and c.tokens > 0:
        return f"{c.tokens / 1000:.1f}k tokens"
    return _money(c.usd_micros)


def _money(micros: int) -> str:
    return f"${micros / 1_000_000:.2f}"


class Engine:
    def __init__(
        self,
        store: Store,
        cfg: EngineConfig | None = None,
        *,
        tools: Tools | None = None,
        model: Model | None = None,
        sim: Similarity | None = None,
        clock: Clock | None = None,
        skills: list[SkillRef] | None = None,
        name: str = "engine",
    ) -> None:
        self.name = name
        """Who this engine is. Give each process that writes to one store its own name; a
        restarted process keeps its name, so it knows which unfinished tasks were its own."""
        self.store = store
        self.cfg = cfg or EngineConfig()
        self.tools = tools
        self.model = model
        self.sim = sim or WordOverlap()
        self.clock = clock or SystemClock()
        self.skills = skills or []
        self._books: dict[str, Book] = {}
        self._books_lock = threading.Lock()
        self._live_runs: set[tuple[str, str]] = set()
        self._inflight: dict[str, int] = {}
        """Tool calls of a task that passed the check and are running now, not yet recorded."""
        self.reply_via: Literal["json", "mcp"] | None = None
        """How workers report. The kit sets "mcp": prompts then name the research_ tools."""
        self.tool_prefix: str | None = None
        """The research tools' prefix as sessions see them, when not "research_"."""
        self.listeners: list[Callable[[LedgerEntry], None]] = []
        """Hear every entry written through this engine (for live views and harness buses)."""

    # ---- books ------------------------------------------------------------------------------

    def start(
        self,
        root_id: str,
        title: str,
        goal: str,
        watch_terms: list[str] | None = None,
        profile: "str | Profile | None" = None,
    ) -> Book:
        """Start a book. `profile`: what kind of research, by id (see `profiles.PROFILES`) or
        your own `Profile`; the default is 3GPP patents."""
        try:
            chosen = pick_profile(profile)
        except ValueError as e:
            raise EngineError(str(e)) from e
        if self.store.read(root_id, upto=1):
            raise EngineError(f"book {root_id!r} already exists")
        with self._books_lock:
            book = Book(self.store, root_id, self.clock)
            book.listeners = self.listeners
            self._books[root_id] = book
        book.start_here(title, goal, watch_terms=watch_terms, profile=chosen)
        return book

    def book(self, root_id: str) -> Book:
        with self._books_lock:
            if root_id not in self._books:
                if not self.store.read(root_id, upto=1):
                    raise EngineError(f"no book {root_id!r}")
                book = Book(self.store, root_id, self.clock)
                book.listeners = self.listeners
                self._books[root_id] = book
            book = self._books[root_id]
        book.sync()  # another process may have written since we last looked
        return book

    def _tool_specs(self) -> list[ToolSpec]:
        return self.tools.list() if self.tools else []

    # ---- runs -------------------------------------------------------------------------------

    def open_run(self, root_id: str, reason: str, trigger: Trigger | None = None) -> str:
        book = self.book(root_id)
        with book.lock:
            run = book.state.open_run
            if run is not None and (root_id, run.id) in self._live_runs:
                return run.id
            if run is not None:
                self._expire(book)
                others = [
                    n
                    for n in book.state.nodes.values()
                    if n.state is S.running and n.engine not in (None, self.name)
                ]
                if others:
                    # Another engine is working in this run now: join it. Our own unfinished
                    # tasks died with our last process, so they go back at once; the other
                    # engine's go back only if its leases run out.
                    for n in list(book.state.nodes.values()):
                        if n.state is S.running and n.engine in (None, self.name):
                            self._move(book, n.id, S.waiting, "Interrupted; it runs again.")
                            settle(book, n.id, run.id)
                    self._live_runs.add((root_id, run.id))
                    return run.id
                self.recover(root_id)  # left open by a process that stopped: close it cleanly
            run_id = f"run-{len(book.state.runs) + 1}"
            book.append(RunStarted(reason=reason[:300], trigger=trigger), run_id=run_id)
            self._live_runs.add((root_id, run_id))
            return run_id

    def recover(self, root_id: str) -> list[str]:
        """After a crash: running work goes back to waiting, reservations are released, and the
        open run is closed as interrupted. Returns the nodes that will run again."""
        book = self.book(root_id)
        with book.lock:
            rid = self._run_id(book)
            again = []
            for n in list(book.state.nodes.values()):
                if n.state in (S.running, S.reported):
                    self._move(book, n.id, S.waiting, "Interrupted; it runs again next time.")
                    again.append(n.id)
                elif n.state is S.proposed and n.kind == "consolidate":
                    self._move(book, n.id, S.queued, "Ready to consolidate.")
                elif n.state is S.proposed:  # stopped between proposing and deciding: decide now
                    p = ThreadProposal(
                        title=n.title, question=n.question, why=n.why, domain=n.domain
                    )
                    pl = Placement(parent_id=n.parent_id or book.state.root_id, kind=n.kind)
                    v = admit(book.state, p, pl, self.cfg, self.sim, exclude=n.id)
                    self._move(book, n.id, S.queued if v.ok else S.rejected, v.reason)
            for n in list(book.state.nodes.values()):
                settle(book, n.id, rid)
            if rid is not None:
                book.append(
                    RunEnded(summary=f"Interrupted. {len(again)} to run again."), run_id=rid
                )
            return again

    def end_run(self, root_id: str, summary: str = "") -> None:
        book = self.book(root_id)
        with book.lock:
            self._expire(book)
            run = book.state.open_run
            if run is None:
                return
            if any(n.state is S.running for n in book.state.nodes.values()):
                return  # workers are still on it; the run ends when the last one is done
            book.append(RunEnded(summary=summary or self._summary(book.state)), run_id=run.id)
            self._live_runs.discard((root_id, run.id))

    def _summary(self, st: BookState) -> str:
        run = st.open_run
        assert run is not None
        moved: dict[str, int] = {}
        for e in self.store.read(st.root_id)[run.started_seq :]:
            if isinstance(e.event, NodeMoved):
                moved[e.event.to] = moved.get(e.event.to, 0) + 1
        parts = [f"{n} {s}" for s, n in moved.items() if s in ("merged", "failed", "blocked")]
        did = ", ".join(parts) if parts else "nothing finished"
        return f"{run.reason}: {did}. Spent {amount(run.spent)}."

    def _run_id(self, book: Book) -> str | None:
        return book.state.open_run.id if book.state.open_run else None

    # ---- leases -----------------------------------------------------------------------------

    def _expire(self, book: Book) -> list[str]:
        """Hand back tasks whose worker went silent. Checked whenever the book is touched, so
        nothing polls; an abandoned task never blocks the book for longer than its lease."""
        peek = getattr(self.clock, "peek", None)  # read the time without moving a test clock
        now = (peek() if callable(peek) else self.clock.now()).isoformat(timespec="seconds")
        gone = []
        with book.lock:
            for n in list(book.state.nodes.values()):
                if n.state is S.running and n.lease_until is not None and n.lease_until < now:
                    who = f" ({n.session})" if n.session else ""
                    self._move(
                        book,
                        n.id,
                        S.waiting,
                        f"Its worker{who} went silent; the task was handed back and runs again.",
                    )
                    settle(book, n.id, self._run_id(book))
                    self._halted(book, n.id, "its worker went silent")
                    gone.append(n.id)
        return gone

    def status(self, root_id: str) -> Status:
        book = self.book(root_id)
        with book.lock:
            self._expire(book)
            st = book.state
            running = {n.id: n.session for n in st.nodes.values() if n.state is S.running}
            c = self._cycle_consolidate(st)
            phase: Literal["idle", "exploring", "consolidating"] = (
                "idle"
                if st.open_run is None
                else "consolidating"
                if c is not None and c.state not in (S.merged, S.failed)
                else "exploring"
            )
            return Status(
                running=running,
                ready=len(next_to_run(st)),
                free_slots=max(0, self.cfg.max_parallel - len(running)),
                max_parallel=self.cfg.max_parallel,
                cycle=len(st.runs),
                phase=phase,
                cycle_over=self._cycle_over(st),
                consolidated=c is not None and c.state in (S.merged, S.failed),
            )

    # ---- cycles -------------------------------------------------------------------------------

    def _now(self) -> datetime:
        peek = getattr(self.clock, "peek", None)
        return peek() if callable(peek) else self.clock.now()

    def _cycle_over(self, st: BookState) -> str | None:
        """Why this cycle may start no more research tasks, or None."""
        run, lim = st.open_run, self.cfg.cycle
        if run is None:
            return None
        if run.wrap_up:
            return f"the person asked to wrap up ({run.wrap_up})"
        if lim.tokens is not None and run.spent.tokens >= lim.tokens:
            return f"the cycle used its {lim.tokens} tokens"
        if lim.usd_micros is not None and run.spent.usd_micros >= lim.usd_micros:
            return f"the cycle used its {_money(lim.usd_micros)}"
        research = run.tasks - (1 if self._cycle_consolidate(st) else 0)
        if lim.tasks is not None and research >= lim.tasks:
            return f"the cycle handed out its {lim.tasks} tasks"
        if lim.hours is not None:
            started = datetime.fromisoformat(run.started_at)
            if (self._now() - started).total_seconds() >= lim.hours * 3600:
                return f"the cycle's {lim.hours:g} hours are over"
        return None

    def _cycle_consolidate(self, st: BookState) -> NodeView | None:
        """This cycle's consolidate node, if it has one, or an earlier cycle's that never
        ran (it waited for budget when its cycle closed): that one runs first."""
        run = st.open_run
        if run is None:
            return None
        cons = [n for n in st.nodes.values() if n.kind == "consolidate"]
        own = next((n for n in cons if n.run_id == run.id), None)
        if own is not None:
            return own
        unfinished = (S.queued, S.waiting, S.stale, S.running, S.reported)
        return next((n for n in cons if n.state in unfinished), None)

    def _pick(self, book: Book, kinds: Sequence[TaskKind] | None = None) -> str | None:
        """The node to start next in this cycle, or None. Holds the book's lock.

        Exploring runs until a cycle limit is reached or nothing is ready. Then, with
        `consolidate` on and once every running task is done, one consolidate task runs."""
        st = book.state
        if st.paused is not None:
            until = st.paused.until
            if until is None or until > self._now().isoformat(timespec="seconds"):
                return None
            book.append(BookResumed(reason="The pause ended."), run_id=self._run_id(book))
            st = book.state
        running = [n for n in st.nodes.values() if n.state is S.running]
        if len(running) >= self.cfg.max_parallel:
            return None
        if self.cfg.consolidate:
            c = self._cycle_consolidate(st)
            if c is not None:
                startable = c.state in (S.queued, S.waiting, S.stale) and not running
                ok = kinds is None or "consolidate" in kinds
                return c.id if startable and ok else None
        over = self._cycle_over(st)
        ready = [] if over else next_to_run(st)
        if kinds is not None:
            ready = [r for r in ready if NODE_TASK[st.nodes[r].kind] in kinds]
        if ready:
            return ready[0]
        if (
            not self.cfg.consolidate
            or running
            or (kinds is not None and "consolidate" not in kinds)
        ):
            return None
        run = st.open_run
        if run is None or run.tasks == 0:
            return None  # nothing was researched this cycle: nothing to consolidate
        return self._new_consolidate(book, over or "every ready direction was explored")

    def _new_consolidate(self, book: Book, why: str) -> str:
        st = book.state
        nid = f"c{len(st.nodes)}"
        cycle = len(st.runs)
        rid = self._run_id(book)
        book.append(
            NodeProposed(
                node_kind="consolidate",
                parent_id=st.root_id,
                title=f"Cycle {cycle} checkpoint",
                question="Rank this cycle's directions, merge duplicate findings and choose the "
                "next directions.",
                why=f"The cycle stopped exploring: {why}."[:4000],
            ),
            node_id=nid,
            run_id=rid,
        )
        book.append(NodeMoved(to=S.queued, reason="Ready to consolidate."), node_id=nid, run_id=rid)
        return nid

    def _checkpoint(
        self,
        book: Book,
        by: Literal["consolidator", "engine"],
        summary: str,
        ranking: Sequence[tuple[str, str]] = (),
        key_findings: Sequence[str] = (),
        directions: Sequence[str] | None = None,
        node_id: str | None = None,
        scores: dict[str, float] | None = None,
    ) -> CheckpointWritten:
        """Write where this cycle left the book. Ideas the ranking leaves out follow it, by
        score; directions default to what is queued to run next."""
        st = book.state
        done = [n for n in st.research_nodes() if n.state is S.merged]
        ids = {n.id for n in done}
        ordered: list[tuple[str, str]] = []
        for nid, why in ranking:
            if nid in ids and nid not in {o for o, _ in ordered}:
                ordered.append((nid, why))
        rest = sorted(
            (n for n in done if n.id not in {o for o, _ in ordered}),
            key=lambda n: -(n.score or 0.0),
        )
        ordered += [(n.id, "Ranked by the engine's score.") for n in rest]
        ideas = [
            CheckpointIdea(
                node_id=nid,
                title=st.nodes[nid].title,
                rank=i,
                score=st.nodes[nid].score,
                why=why[:300],
                consolidator_score=(scores or {}).get(nid),
            )
            for i, (nid, why) in enumerate(ordered[:30], 1)
        ]
        if directions is None:
            directions = [d for d in next_to_run(st) if st.nodes[d].kind in RESEARCH][:10]
        calls = self._calls(book)
        run = st.open_run
        cp = CheckpointWritten(
            cycle=max(1, len(st.runs)),
            summary=(summary or "No summary.")[:1200],
            ideas=ideas,
            key_findings=[f for f in key_findings if f in st.findings][:12],
            directions=list(directions),
            coverage={
                "directions_tried": sum(
                    1 for n in st.research_nodes() if n.state not in (S.proposed, S.queued)
                ),
                "merged": len(done),
                "findings": len(st.live_findings()),
                "sources_read": len({s for c in calls for s in c.source_ids}),
                "searches_run": sum(1 for c in calls if "query" in c.args),
            },
            spent=run.spent if run is not None else Cost(),
            by=by,
        )
        book.append(cp, node_id=node_id or st.root_id, run_id=self._run_id(book))
        return cp

    def _calls(self, book: Book) -> list[ToolCalled]:
        return [e.event for e in self.store.read(book.root_id) if isinstance(e.event, ToolCalled)]

    # ---- steering and continuing --------------------------------------------------------------

    def steer(
        self, root_id: str, steer: Steer, actor: Literal["person", "harness"] = "person"
    ) -> SteerOutcome:
        """Record the person's direction, prune what it drops and open what it adds. Later
        tasks read it, proposals that match `avoid` are refused, `focus` runs first and
        `weights` change the score."""
        book = self.book(root_id)
        with book.lock:
            st = book.state
            out = SteerOutcome()
            prune: list[str] = []
            for d in steer.drop:
                if d not in st.nodes:
                    raise EngineError(f"no node {d!r} to drop")
                if st.nodes[d].kind not in RESEARCH:
                    raise EngineError(
                        f"{d} is the {st.nodes[d].kind}; only directions can be dropped"
                    )
                stack = [d]
                while stack:
                    x = stack.pop()
                    if x not in prune:
                        prune.append(x)
                        stack.extend(st.nodes[x].children)
            busy = [x for x in prune if st.nodes[x].state in (S.running, S.reported)]
            if busy:
                raise EngineError(
                    f"{', '.join(busy)} {'is' if len(busy) == 1 else 'are'} running now; "
                    "drop it once its task is done"
                )
            book.append(SteerGiven(steer=steer), actor=actor, run_id=self._run_id(book))
            for x in prune:
                n = book.state.nodes[x]
                if n.state is S.proposed:
                    self._move(book, x, S.rejected, "Dropped by the person.")
                elif can_move(n.state, S.pruned):
                    self._move(book, x, S.pruned, "Dropped by the person.")
                else:
                    continue
                settle(book, x, self._run_id(book))
                out.dropped.append(x)
            o = Outcome(node_id=st.root_id, state=book.state.nodes[st.root_id].state, reason="")
            for p in steer.add_directions:
                self._propose(book, st.root_id, p, o)
            out.admitted, out.rejected = o.admitted, o.rejected
            for nid in [*o.admitted, *o.rejected]:
                out.reasons[nid] = book.state.nodes[nid].last_reason
            return out

    def continue_(
        self,
        root_id: str,
        trigger: "Trigger | TriggerKind" = "user",
        steer: Steer | None = None,
        note: str = "",
    ) -> str:
        """Start the next cycle: by the person, automatically, on a signal, from a suggested
        direction or on a schedule. A steer, if given, is recorded first. Returns the run id;
        an open cycle is returned as is (it continues)."""
        t = trigger if isinstance(trigger, Trigger) else Trigger(kind=trigger, note=note)
        if steer is not None:
            self.steer(root_id, steer)
        reason = (
            f"{t.kind}: {t.note}"
            if t.note
            else {
                "user": "continued by the person",
                "auto": "continued automatically",
                "signal": "something new arrived",
                "suggested": "a suggested direction was accepted",
                "schedule": "scheduled",
            }[t.kind]
        )
        return self.open_run(root_id, reason, trigger=t)

    def hand_back(self, root_id: str, task_id: str, reason: str) -> NodeState | None:
        """Give a running task back: it waits and runs again, picking up its checklist where
        the session left it. Its budget is released. After `max_halts` such stops the node
        fails instead. Returns the node's new state; None if the task was already over."""
        book = self.book(root_id)
        with book.lock:
            try:
                _, n = self._running_task(book, task_id)
            except EngineError:
                return None
            self._move(book, n.id, S.waiting, reason)
            settle(book, n.id, self._run_id(book))
            return self._halted(book, n.id, reason)

    def _halted(self, book: Book, node_id: str, reason: str) -> NodeState:
        """After a task went back to waiting: fail the node if it stopped too often."""
        n = book.state.nodes[node_id]
        if self.cfg.max_halts is not None and n.halts >= self.cfg.max_halts:
            self._move(book, node_id, S.failed, f"It stopped unfinished {n.halts} times: {reason}")
            return S.failed
        return S.waiting

    def update_plan(
        self,
        root_id: str,
        task_id: str,
        steps: Sequence[PlanStep],
        title: str | None = None,
    ) -> list[PlanStep]:
        """Record a task's checklist (whole, replacing the last). The last step is always a
        Submit step; one is added if missing. Sending the same plan again changes nothing.
        Returns the checklist as kept."""
        if not steps:
            raise EngineError("Send at least one step.")
        if len(steps) > 12:
            raise EngineError("At most 12 steps; merge some.")
        if sum(1 for s in steps if s.status == "in_progress") > 1:
            raise EngineError("Only one step may be in_progress at a time.")
        kept = list(steps)
        if not kept[-1].content.lower().startswith("submit"):
            if len(kept) == 12:
                raise EngineError("The last step must be Submit; there is no room to add it.")
            kept.append(PlanStep(content="Submit"))
        book = self.book(root_id)
        with book.lock:
            a, n = self._running_task(book, task_id)
            st = book.state
            if st.plans.get(task_id) == kept and (title is None or st.titles.get(task_id) == title):
                return kept  # a resend: nothing new
            book.append(
                PlanUpdated(task_id=task_id, steps=kept, title=title),
                node_id=n.id,
                run_id=self._run_id(book),
                actor="model",
            )
            return kept

    def pause(self, root_id: str, reason: str, until: str | None = None) -> None:
        """Start no new task until `until` (ISO time; it then resumes by itself) or `resume`.
        Tasks already running may finish."""
        book = self.book(root_id)
        with book.lock:
            if book.state.paused is not None and book.state.paused.until == until:
                return
            book.append(BookPaused(reason=reason[:300], until=until), run_id=self._run_id(book))

    def resume(self, root_id: str, reason: str = "Resumed by the person.") -> None:
        book = self.book(root_id)
        with book.lock:
            if book.state.paused is None:
                return
            book.append(BookResumed(reason=reason[:300]), run_id=self._run_id(book))

    def read_book(self, root_id: str, task_id: str) -> str:
        """What a running task should know now, read live: the book's best findings for it,
        what others are working on this minute, what was searched and read, the person's
        direction and the steps it has left."""
        from research_engine.context import build_slice

        book = self.book(root_id)
        with book.lock:
            a, n = self._running_task(book, task_id)
            st = book.state
            c = build_slice(st, n.id, self.sim, self._calls(book))
            left = a.budget.max_steps - self._steps_used(book, task_id)
            parts = [
                f"## Your task ({a.kind}, {task_id})\n{a.goal}",
                f"## Direction from the person\n{c.steer}" if c.steer else "",
                "## What the book knows\n"
                + "\n".join(f"[{f.id}] {f.claim} [{', '.join(f.cites)}]" for f in c.top_findings)
                if c.top_findings
                else "",
                "## Being explored now (don't duplicate)\n"
                + "\n".join(f"- {x}" for x in c.in_progress)
                if c.in_progress
                else "",
                "## Already tried\n" + "\n".join(f"- {x}" for x in c.already_tried)
                if c.already_tried
                else "",
                "## Open blockers\n" + "\n".join(f"- {x}" for x in c.open_blockers)
                if c.open_blockers
                else "",
                "## Searches already run\n" + "\n".join(f"- {q}" for q in c.queries_run)
                if c.queries_run
                else "",
                "## Sources already read\n" + ", ".join(c.sources_read) if c.sources_read else "",
                "## Finished directions\n" + "\n".join(f"- {x}" for x in c.ideas)
                if c.ideas
                else "",
                "## All findings\n"
                + "\n".join(f"[{f.id}] {f.claim} [{', '.join(f.cites)}]" for f in c.all_findings)
                if c.all_findings
                else "",
                f"## Steps left\n{left} of {a.budget.max_steps} tool calls. Submit before they run "
                "out.",
            ]
            return "\n\n".join(p for p in parts if p)

    def link_session(self, root_id: str, task_id: str, session: str) -> None:
        """Record which harness session works on a task, so its logs and the book line up."""
        book = self.book(root_id)
        with book.lock:
            a, n = self._running_task(book, task_id)
            book.append(
                SessionLinked(task_id=task_id, session=session),
                node_id=n.id,
                run_id=self._run_id(book),
                actor="harness",
            )

    # ---- one node: start ---------------------------------------------------------------------

    def _move(self, book: Book, node_id: str, to: NodeState, reason: str) -> None:
        book.append(
            NodeMoved(to=to, reason=reason[:4000]), node_id=node_id, run_id=self._run_id(book)
        )
        if to is S.failed and book.state.nodes[node_id].kind == "consolidate":
            # The cycle still ends with a checkpoint: the engine ranks by score alone.
            self._checkpoint(
                book,
                "engine",
                f"The consolidate task failed ({reason[:200]}), so the engine ranked the "
                "ideas by score.",
                node_id=node_id,
            )

    def start_node(
        self, root_id: str, node_id: str, session: str | None = None
    ) -> TaskAssignment | None:
        """Reserve budget, mark running and assign the task. None when there is no budget."""
        book = self.book(root_id)
        with book.lock:
            n = book.state.node(node_id)
            if n.state in (S.stale, S.waiting):
                self._move(book, node_id, S.queued, "Ready to run again.")
            elif n.state is not S.queued:
                raise EngineError(f"{node_id} is {n.state}, not ready to run")
            if not reserve(book, node_id, self.cfg, self._run_id(book)):
                return None
            self._move(book, node_id, S.running, f"Started{f' by {session}' if session else ''}.")
            task_id = f"task-{book.state.last_seq + 1}"
            a = build_assignment(
                book.state,
                node_id,
                task_id,
                self.cfg,
                self.sim,
                self._tool_specs(),
                self.skills,
                calls=self._calls(book),
                reply_via=self.reply_via,
                tool_prefix=self.tool_prefix,
            )
            a = a.model_copy(update={"parallel_tools": self.cfg.max_parallel_tools})
            a, h = with_prompt(a, self.cfg.prompt_token_cap)
            problems = lint(a.prompt, a, self.cfg.prompt_token_cap)
            if problems:  # an engine bug, never the model's fault: stop loudly
                raise EngineError(f"prompt for {node_id} failed the lint: {'; '.join(problems)}")
            book.append(
                TaskAssigned(
                    assignment=a,
                    prompt_hash=h,
                    session=session,
                    engine=self.name,
                    lease_seconds=self.cfg.lease_seconds,
                ),
                node_id=node_id,
                run_id=self._run_id(book),
            )
            return a

    def _running_task(self, book: Book, task_id: str) -> tuple[TaskAssignment, NodeView]:
        self._expire(book)
        a = book.state.tasks.get(task_id)
        if a is None:
            raise EngineError(f"unknown task {task_id!r}")
        n = book.state.nodes[a.node_id]
        if n.state is not S.running:
            raise EngineError(f"task {task_id} is over: {a.node_id} is {n.state}")
        latest = [t for t in book.state.tasks.values() if t.node_id == a.node_id][-1]
        if latest.task_id != task_id:
            raise EngineError(f"task {task_id} was replaced by {latest.task_id}")
        return a, n

    # ---- one node: tools ---------------------------------------------------------------------

    def _steps_used(self, book: Book, task_id: str) -> int:
        return sum(
            1
            for e in self.store.read(book.root_id)
            if isinstance(e.event, ToolCalled) and e.event.task_id == task_id
        )

    def _leaks_idea(self, book: Book, n: NodeView, args: dict[str, Any]) -> bool:
        if not book.state.profile.confidential:
            return False  # public research: its text may go to outside tools
        texts = [book.state.goal, book.state.title, n.question]
        flat = json.dumps(args, ensure_ascii=False).lower()
        for t in texts:
            if t and t.lower()[:60] in flat:
                return True
        return any(self.sim.score(flat, t) >= 0.5 for t in texts if t)

    def _refusal(
        self,
        book: Book,
        a: TaskAssignment,
        n: NodeView,
        name: str,
        args: dict[str, Any],
        already: int = 0,
    ) -> str | None:
        """Why this tool call may not run, or None. Checked before any tool is called.
        `already`: calls of the same batch let through before this one."""
        spec = next((t for t in a.tools if t.name == name), None)
        if spec is None:
            known = ", ".join(t.name for t in a.tools) or "none"
            return f"Unknown tool {name!r}. Tools you can use: {known}."
        if self._steps_used(book, a.task_id) + already >= a.budget.max_steps:
            return f"No tool calls left ({a.budget.max_steps} used). Report now."
        if over(book.state.task_spent(n.id), a.budget.max_cost):
            return "This task's budget is used up. Report now with what you have."
        if spec.external and self._leaks_idea(book, n, args):
            return (
                f"{name} sends its arguments outside the company, and these contain the idea. "
                "Search with general keywords only."
            )
        return None

    def _record(
        self,
        book: Book,
        a: TaskAssignment,
        n: NodeView,
        name: str,
        args: dict[str, Any],
        result: ToolResult,
        error: str | None,
    ) -> ToolResult:
        if error is not None:
            result = ToolResult(ok=False, error=error)
        spec = next((t for t in a.tools if t.name == name), None)
        book.append(
            ToolCalled(
                task_id=a.task_id,
                tool=name,
                role=spec.role if spec else "unknown",
                args=args,
                ok=result.ok,
                summary=result.content[:500],
                source_ids=result.source_ids if result.ok else [],
                listed_ids=result.listed_ids if result.ok else [],
                error=result.error,
                cost=result.cost + Cost(tool_calls=1),
            ),
            node_id=n.id,
            run_id=self._run_id(book),
        )
        return result

    def record_tool(
        self, root_id: str, task_id: str, name: str, args: dict[str, Any], result: ToolResult
    ) -> ToolResult:
        """Record one tool call a harness made. Returns what to show the model (maybe an error).

        A harness that calls its own tools should ask `check_tool` (or `check_tools`) first:
        a call refused here is recorded as refused even if the harness already ran it.
        """
        _json_args(args)
        book = self.book(root_id)
        with book.lock:
            a, n = self._running_task(book, task_id)
            why = self._refusal(book, a, n, name, args, self._inflight.get(task_id, 0))
            return self._record(book, a, n, name, args, result, why)

    def check_tool(self, root_id: str, task_id: str, name: str, args: dict[str, Any]) -> str | None:
        """For a harness with its own tools: why a call may not run, or None if it may."""
        return self.check_tools(root_id, task_id, [ToolCallSpec(tool=name, args=args)])[0]

    def check_tools(
        self, root_id: str, task_id: str, calls: Sequence[ToolCallSpec]
    ) -> list[str | None]:
        """Why each call of a batch may not run (None where it may), counting the batch itself
        against the step limit and refusing calls beyond `max_parallel_tools`."""
        return self._check(root_id, task_id, calls, hold=False)

    def _check(
        self, root_id: str, task_id: str, calls: Sequence[ToolCallSpec], hold: bool
    ) -> list[str | None]:
        """`hold`: count the allowed calls as in flight until they are recorded, so two batches
        of one task running at once cannot both pass the step limit."""
        for c in calls:
            _json_args(c.args)
        book = self.book(root_id)
        with book.lock:
            a, n = self._running_task(book, task_id)
            out: list[str | None] = []
            allowed = self._inflight.get(task_id, 0)
            for i, c in enumerate(calls):
                if i >= a.parallel_tools:
                    out.append(
                        f"At most {a.parallel_tools} tool call{'s' if a.parallel_tools > 1 else ''}"
                        " at once. Make this one in your next turn."
                    )
                    continue
                why = self._refusal(book, a, n, c.tool, c.args, already=allowed)
                out.append(why)
                if why is None:
                    allowed += 1
            if hold:
                self._inflight[task_id] = allowed
            return out

    def call_tool(self, root_id: str, task_id: str, name: str, args: dict[str, Any]) -> ToolResult:
        """Run one of the engine's tools for a task and record it."""
        return self.call_tools(root_id, task_id, [ToolCallSpec(tool=name, args=args)])[0]

    def call_tools(
        self, root_id: str, task_id: str, calls: Sequence[ToolCallSpec]
    ) -> list[ToolResult]:
        """Run several of the engine's tools at once for a task. Each call is checked before it
        runs and recorded on its own, in the order given; refused calls never reach a tool."""
        if self.tools is None:
            raise EngineError("this engine has no tools; record the calls with record_tool")
        tools = self.tools
        book = self.book(root_id)
        refusals = self._check(root_id, task_id, calls, hold=True)
        to_run = [c for c, why in zip(calls, refusals, strict=True) if why is None]
        try:
            if len(to_run) > 1:
                with ThreadPoolExecutor(max_workers=len(to_run)) as pool:
                    ran = iter(list(pool.map(lambda c: _run_tool(tools, c), to_run)))
            else:
                ran = iter([_run_tool(tools, c) for c in to_run])
            results = []
            with book.lock:
                a, n = self._running_task(book, task_id)
                for c, why in zip(calls, refusals, strict=True):
                    r = next(ran) if why is None else ToolResult(ok=False)
                    results.append(self._record(book, a, n, c.tool, c.args, r, why))
            return results
        finally:
            with book.lock:
                left = self._inflight.get(task_id, 0) - len(to_run)
                if left > 0:
                    self._inflight[task_id] = left
                else:
                    self._inflight.pop(task_id, None)

    # ---- one node: result --------------------------------------------------------------------

    def submit_result(self, root_id: str, result: TaskResult, cost: Cost | None = None) -> Outcome:
        """Check a result and merge it. Unverified cites fail the node and add nothing."""
        book = self.book(root_id)
        with book.lock:
            out = self._submit(book, result, cost)
            out.ready = len(next_to_run(book.state))
            return out

    def _submit(self, book: Book, result: TaskResult, cost: Cost | None) -> Outcome:
        a, n = self._running_task(book, result.task_id)
        rid = self._run_id(book)

        def finish(state: NodeState, reason: str, outcome: Outcome) -> Outcome:
            settle(book, n.id, rid)
            outcome.state, outcome.reason = state, reason
            return outcome

        book.append(
            ResultSubmitted(task_id=a.task_id, result=result),
            node_id=n.id,
            run_id=rid,
            actor="model",
        )
        result = self._tidy(book, result)
        if cost is not None:  # pull driver: the harness's own model spent this
            book.append(
                ModelReplied(
                    task_id=a.task_id,
                    raw="(reply from the harness's model)",
                    parsed=result.model_dump(mode="json"),
                    cost=cost,
                ),
                node_id=n.id,
                run_id=rid,
            )
        out = Outcome(node_id=n.id, state=n.state, reason="")
        # Citable: what this node fetched, the book's findings, and the sources behind
        # them (fetched and verified by the node that found them).
        backed = {c for _, f in book.state.findings.values() for c in f.cites}
        known = book.state.nodes[n.id].sources | set(book.state.findings) | backed
        bad = sorted(
            {c for f in result.findings for c in f.cites if c not in known}
            | {c for b in result.blockers for c in b.cites if c not in known}
        )
        if bad:
            reason = (
                f"Unverified cite: {', '.join(bad)} "
                f"{'was' if len(bad) == 1 else 'were'} never fetched by this node. "
                "Nothing was kept."
            )
            self._move(book, n.id, S.failed, reason)
            return finish(S.failed, reason, out)

        if result.status == "gave_up":
            reason = f"Gave up: {result.reason}"
            self._move(book, n.id, S.failed, reason)
            return finish(S.failed, reason, out)

        if n.kind == "consolidate":
            self._move(book, n.id, S.reported, result.summary)
            return finish(S.merged, self._consolidate(book, n, result, out), out)

        if result.status == "done":
            self._move(book, n.id, S.reported, result.summary)

        for f in result.findings:
            dup = next(
                (
                    fid
                    for fid, (_, g) in book.state.findings.items()
                    if self.sim.score(f.claim, g.claim) >= 0.85
                ),
                None,
            )
            if dup is not None:
                continue
            fid = f"f{len(book.state.findings) + 1}"
            book.append(FindingAdded(finding_id=fid, finding=f), node_id=n.id, run_id=rid)
            out.findings.append(fid)

        cross: list[ThreadProposal] = []
        for b in result.blockers:
            bid = f"b{len(book.state.blockers) + 1}"
            book.append(BlockerAdded(blocker_id=bid, blocker=b), node_id=n.id, run_id=rid)
            out.blockers.append(bid)
            wanted = {d.lower() for d in b.try_domains}
            for d in self.cfg.domains:
                if d.lower() in wanted:
                    cross.append(
                        ThreadProposal(
                            title=f"{b.what_fails} via {d}"[:300],
                            question=f"Can {d} solve this: {b.what_fails}? It fails because "
                            f"{b.because}"[:4000],
                            why=f"Cross-domain try from a blocker in {n.title}."[:4000],
                            domain=d,
                        )
                    )

        for p in [*result.proposals, *cross]:
            self._propose(book, n.id, p, out)

        if result.status == "blocked":
            reason = f"Blocked: {result.reason}"
            self._move(book, n.id, S.blocked, reason)
            return finish(S.blocked, reason, out)

        score = self._score(book.state, n.id, result.ratings)
        if score is not None:
            parts, value = score
            book.append(
                ScoreChanged(score=value, parts=parts, reason="ratings and verified evidence"),
                node_id=n.id,
                run_id=rid,
            )
            out.score = value
        k = len(out.findings)
        reason = f"Merged {k} finding{'' if k == 1 else 's'}" + (
            f", score {out.score:.2f}." if out.score is not None else "."
        )
        self._move(book, n.id, S.merged, reason)
        return finish(S.merged, reason, out)

    def _tidy(self, book: Book, result: TaskResult) -> TaskResult:
        """Drop what can't be kept but isn't worth failing a task for: `builds_on` ids that
        aren't findings (a merged one points to the finding it was merged into)."""
        st = book.state
        a = st.tasks.get(result.task_id)
        n = st.nodes[a.node_id] if a is not None else None
        backed = {c for _, f in st.findings.values() for c in f.cites}
        read = (n.sources if n else set()) | set(st.findings) | backed
        listed = n.listed if n else set()
        findings = []
        for f in result.findings:
            keep = []
            for b in f.builds_on:
                b = st.merged_into.get(b, b)
                if b in st.findings and b not in keep:
                    keep.append(b)
            # A cite only listed by a search is kept as a search result, not a cite.
            moved = [c for c in f.cites if c not in read and c in listed]
            cites = [c for c in f.cites if c not in moved]
            seen = [s for s in [*f.search_results, *moved] if s in listed | read]
            if not cites:
                continue  # nothing it read backs it: not a finding
            findings.append(
                f.model_copy(
                    update={
                        "builds_on": keep,
                        "cites": cites,
                        "search_results": list(dict.fromkeys(seen))[:10],
                    }
                )
            )
        return result.model_copy(update={"findings": findings})

    def check_result(self, root_id: str, result: TaskResult) -> list[str]:
        """What is wrong with a result before it is submitted, each as a sentence a model can
        act on. Empty when it would be kept. The kit answers research_submit with these, so a
        session fixes its report instead of losing it."""
        book = self.book(root_id)
        with book.lock:
            a, n = self._running_task(book, result.task_id)
            st = book.state
            problems: list[str] = []
            backed = {c for _, f in st.findings.values() for c in f.cites}
            known = n.sources | set(st.findings) | backed
            bad = sorted(
                {c for f in result.findings for c in f.cites if c not in known}
                | {c for b in result.blockers for c in b.cites if c not in known}
            )
            only_listed = [c for c in bad if c in n.listed]
            never = [c for c in bad if c not in n.listed]
            if only_listed:
                problems.append(
                    f"{', '.join(only_listed)} {'was' if len(only_listed) == 1 else 'were'} only "
                    "seen in a search listing. Read it to cite it, or move it to that finding's "
                    "search_results."
                )
            if never:
                problems.append(
                    f"Unverified cite: {', '.join(never)} {'was' if len(never) == 1 else 'were'} "
                    "never read in this task or the book. Read it first, or drop it."
                )
            unseen = sorted(
                {s for f in result.findings for s in f.search_results} - (known | n.listed)
            )
            if unseen:
                problems.append(
                    f"search_results names {', '.join(unseen)}, which no search showed you."
                )
            art = [p.source for p in result.prior_art if p.source not in known]
            if art:
                problems.append(
                    f"prior_art names {', '.join(art)}, which you never read. Name sources you "
                    "read."
                )
            if n.kind == "consolidate":
                c = result.consolidation
                if c is None:
                    problems.append("A consolidate task must fill consolidation.")
                else:
                    merged = {x.id for x in st.research_nodes() if x.state is S.merged}
                    wrong = [r.node_id for r in c.ranking if r.node_id not in merged]
                    if wrong:
                        problems.append(
                            f"ranking names {', '.join(wrong)}, which are not finished "
                            "directions. Use ids from Finished directions."
                        )
                    live = set(st.live_findings())
                    ids = [d.keep for d in c.duplicates] + [x for d in c.duplicates for x in d.drop]
                    ids += list(c.key_findings)
                    unknown = sorted({x for x in ids if x not in live})
                    if unknown:
                        problems.append(
                            f"{', '.join(unknown)} {'is' if len(unknown) == 1 else 'are'} not in "
                            "All findings."
                        )
            elif result.consolidation is not None:
                problems.append("Only a consolidate task fills consolidation; leave it out.")
            if result.status == "done" and n.kind in RESEARCH:
                missing = [
                    c.name
                    for c in st.profile.criteria
                    if not result.ratings or c.name not in result.ratings
                ]
                if missing:
                    problems.append(f"ratings is missing {', '.join(missing)} (each 0 to 1).")
            if a.kind == "plan" and not result.proposals:
                problems.append("A plan task must propose 1 to 3 directions.")
            return problems

    def record_refusal(self, root_id: str, task_id: str, problems: Sequence[str]) -> None:
        """Keep a result the checks sent back in the book, with what was wrong."""
        book = self.book(root_id)
        with book.lock:
            _, n = self._running_task(book, task_id)
            book.append(
                ResultRefused(task_id=task_id, problems=[p[:1000] for p in problems]),
                node_id=n.id,
                run_id=self._run_id(book),
                actor="engine",
            )

    def record_usage(
        self, root_id: str, task_id: str, cost: Cost, session: str | None = None
    ) -> None:
        """What a harness session spent on a task (the task may be over by now). It counts
        toward the daily cap and the cycle's token limit like any spend."""
        if cost == Cost():
            return
        book = self.book(root_id)
        with book.lock:
            a = book.state.tasks.get(task_id)
            if a is None:
                raise EngineError(f"unknown task {task_id!r}")
            book.append(
                UsageRecorded(task_id=task_id, session=session, cost=cost),
                node_id=a.node_id,
                run_id=self._run_id(book),
                actor="harness",
            )

    def wrap_up(self, root_id: str, reason: str = "asked by the person") -> bool:
        """End this cycle's exploring: running tasks finish, nothing new starts, then the
        consolidate task runs. False when no cycle is open."""
        book = self.book(root_id)
        with book.lock:
            run = book.state.open_run
            if run is None:
                return False
            if not run.wrap_up:
                book.append(WrapUpAsked(reason=reason[:300]), run_id=run.id, actor="person")
            return True

    def _consolidate(self, book: Book, n: NodeView, result: TaskResult, out: Outcome) -> str:
        """Apply a consolidate task's result: merge duplicates, queue the next directions,
        and write the checkpoint. Ids it gets wrong are skipped, never fatal."""
        # book.state is replaced on every write: read it fresh after each one.
        rid = self._run_id(book)
        c = result.consolidation
        ranking: list[tuple[str, str]] = []
        scores: dict[str, float] = {}
        key: list[str] = []
        if c is not None:
            for d in c.duplicates:
                live = book.state.live_findings()
                drop = [x for x in d.drop if x in live and x != d.keep]
                if d.keep in live and drop:
                    book.append(
                        FindingsMerged(keep=d.keep, dropped=drop, why=d.why),
                        node_id=n.id,
                        run_id=rid,
                    )
            ranking = [(r.node_id, r.why) for r in c.ranking]
            scores = {r.node_id: r.score for r in c.ranking if r.score is not None}
            st = book.state
            key = [st.merged_into.get(f, f) for f in c.key_findings]
            key = [f for i, f in enumerate(key) if f in st.findings and f not in key[:i]]
        for p in result.proposals:
            self._propose(book, n.id, p, out)
        st = book.state
        directions = out.admitted + [
            d for d in next_to_run(st) if st.nodes[d].kind in RESEARCH and d not in out.admitted
        ]
        cp = self._checkpoint(
            book,
            "consolidator",
            result.summary,
            ranking,
            key,
            directions[:10],
            node_id=n.id,
            scores=scores,
        )
        reason = f"Checkpoint for cycle {cp.cycle}: {len(cp.ideas)} ideas ranked."
        self._move(book, n.id, S.merged, reason)
        return reason

    def _propose(self, book: Book, from_id: str, p: ThreadProposal, out: Outcome) -> None:
        pl = place(book.state, from_id)
        verdict = admit(book.state, p, pl, self.cfg, self.sim)
        nid = f"{pl.kind[0]}{len(book.state.nodes)}"
        rid = self._run_id(book)
        book.append(
            NodeProposed(
                node_kind=pl.kind,
                parent_id=pl.parent_id,
                title=p.title,
                question=p.question,
                why=p.why,
                domain=p.domain,
            ),
            node_id=nid,
            run_id=rid,
        )
        to = S.queued if verdict.ok else S.rejected
        book.append(NodeMoved(to=to, reason=verdict.reason), node_id=nid, run_id=rid)
        (out.admitted if verdict.ok else out.rejected).append(nid)

    def _score(
        self, st: BookState, node_id: str, r: dict[str, float] | None
    ) -> tuple[dict[str, float], float] | None:
        """The model's ratings on the profile's criteria (others ignored), plus evidence."""
        n = st.nodes[node_id]
        cited = [fid for fid in n.finding_ids if st.findings[fid][1].cites]
        evidence = min(1.0, len(cited) / 3)
        given = {c.name: r[c.name] for c in st.profile.criteria if r and c.name in r}
        if not given:
            return None
        parts = {**given, "evidence": round(evidence, 3)}
        w = st.steer.weights if st.steer else {}
        weights = {k: w.get(k, 1.0) for k in parts}
        total = sum(weights.values())
        if total == 0:
            return parts, 0.0
        return parts, round(sum(v * weights[k] for k, v in parts.items()) / total, 3)

    # ---- pull driver --------------------------------------------------------------------------

    def next_task(
        self,
        root_id: str,
        reason: str = "asked by a harness",
        session: str | None = None,
        kinds: Sequence[TaskKind] | None = None,
        open_run: bool = True,
    ) -> TaskAssignment | None:
        """Claim the next task for a worker session, or None when every slot is taken (see
        `max_parallel`) or nothing is ready, of the asked kinds, or affordable today."""
        book = self.book(root_id)
        with book.lock:
            self._expire(book)
            if open_run:
                self.open_run(root_id, reason)
            elif book.state.open_run is None:
                return None  # no cycle running: only a trigger starts one
            node_id = self._pick(book, kinds)
            if node_id is None:
                return None
            return self.start_node(root_id, node_id, session)  # None: no budget today

    # ---- push driver --------------------------------------------------------------------------

    def run_node(self, root_id: str, node_id: str, session: str | None = None) -> Outcome | None:
        if self.model is None:
            raise EngineError("this engine has no model; use the pull driver")
        a = self.start_node(root_id, node_id, session)
        if a is None:
            return None
        return self._work(root_id, a)

    def _work(self, root_id: str, a: TaskAssignment) -> Outcome:
        """One task through the model, turn by turn. Model and tool calls hold no lock."""
        assert self.model is not None
        book, node_id = self.book(root_id), a.node_id
        transcript: list[str] = []
        bad_replies = 0
        max_turns = a.budget.max_steps + self.cfg.max_parse_retries + 3
        for _ in range(max_turns):
            prompt = a.prompt + (
                "\n## Your steps so far\n" + "\n".join(transcript) if transcript else ""
            )
            try:
                reply = self.model.complete(prompt)
            except (
                Exception
            ) as e:  # the model's own failure (timeout, 500, quota): retry, then park
                bad_replies += 1
                err = f"{type(e).__name__}: {e}"[:2000]
                with book.lock:
                    try:
                        self._running_task(book, a.task_id)
                    except EngineError:
                        return Outcome(
                            node_id=node_id,
                            state=book.state.nodes[node_id].state,
                            reason="The task was handed back before it finished.",
                        )
                    book.append(
                        ModelReplied(task_id=a.task_id, raw="", error=f"Model call failed: {err}"),
                        node_id=node_id,
                        run_id=self._run_id(book),
                    )
                    if bad_replies > self.cfg.max_parse_retries:
                        reason = f"{MODEL_DOWN} ({err}); it runs again next run."
                        self._move(book, node_id, S.waiting, reason)
                        settle(book, node_id, self._run_id(book))
                        return Outcome(node_id=node_id, state=S.waiting, reason=reason)
                continue
            cost = (
                reply.cost
                if reply.cost != Cost()
                else Cost(tokens=approx_tokens(prompt + reply.text))
            )
            p = parse(reply.text, a.tools, a.task_id)
            with book.lock:
                try:
                    self._running_task(book, a.task_id)
                except EngineError:  # handed back meanwhile (lease expired): stop quietly
                    return Outcome(
                        node_id=node_id,
                        state=book.state.nodes[node_id].state,
                        reason="The task was handed back before it finished.",
                    )
                book.append(
                    ModelReplied(
                        task_id=a.task_id,
                        raw=reply.text,
                        parsed=p.raw_json,
                        error=p.error,
                        cost=cost,
                    ),
                    node_id=node_id,
                    run_id=self._run_id(book),
                )
                used_up = over(book.state.task_spent(node_id), a.budget.max_cost)
                if used_up and p.error is None and not isinstance(p.decision, Report):
                    spent = book.state.task_spent(node_id)
                    return self._fail_running(
                        book,
                        node_id,
                        f"Used its whole budget ({amount(spent)}) without reporting.",
                    )
            if p.error is not None:
                bad_replies += 1
                if bad_replies > self.cfg.max_parse_retries:
                    return self._fail_running(book, node_id, f"Reply could not be used: {p.error}")
                transcript.append(f"- Your last reply was not usable: {p.error}")
                if used_up:  # a report that was nearly right gets its retries, nothing more
                    transcript.append("- Your budget is used up: fix the report and send it now.")
                continue
            bad_replies = 0
            if p.note:
                transcript.append(f"- Note: {p.note}")
            d = p.decision
            if isinstance(d, Report):
                try:
                    return self.submit_result(root_id, d.result)
                except LedgerError as e:  # should not happen; keep the book consistent
                    return self._fail_running(book, node_id, f"Result could not be merged: {e}")
            if isinstance(d, AskParent):
                transcript.append(
                    f"- You asked: {d.question}\n  Answer: decide yourself from the parent brief "
                    "and the book above, then continue."
                )
                continue
            calls = [ToolCallSpec(tool=d.tool, args=d.args)] if isinstance(d, CallTool) else []
            if isinstance(d, CallTools):
                calls = list(d.calls)
            out_of_steps = self._steps_used(book, a.task_id) >= a.budget.max_steps
            if out_of_steps and any("No tool calls left" in t for t in transcript):
                return self._fail_running(book, node_id, "Used every tool call and did not report.")
            for c, r in zip(calls, self.call_tools(root_id, a.task_id, calls), strict=True):
                shown = r.content[:2000] if r.ok else f"ERROR: {r.error}"
                ids = f" [sources: {', '.join(r.source_ids)}]" if r.ok and r.source_ids else ""
                transcript.append(
                    f"- {c.tool}({json.dumps(c.args, ensure_ascii=False)}) → {shown}{ids}"
                )
        return self._fail_running(book, node_id, f"Did not report within {max_turns} turns.")

    def _fail_running(self, book: Book, node_id: str, reason: str) -> Outcome:
        with book.lock:
            self._move(book, node_id, S.failed, reason)
            settle(book, node_id, self._run_id(book))
        return Outcome(node_id=node_id, state=S.failed, reason=reason)

    def tick(
        self,
        root_id: str,
        reason: str = "daily run",
        max_nodes: int = 20,
        parallel: int | None = None,
    ) -> list[Outcome]:
        """One run: work through ready nodes until none is ready, affordable or allowed.
        With `parallel` > 1 (default: `max_parallel`), that many nodes run at once."""
        book = self.book(root_id)
        self.open_run(root_id, reason)
        width = max(1, parallel or self.cfg.max_parallel)
        outcomes: list[Outcome] = []
        if width == 1:
            for _ in range(max_nodes):
                with book.lock:
                    pick = self._pick(book)
                if pick is None:
                    break
                out = self.run_node(root_id, pick)
                if out is None:  # out of budget for today
                    break
                outcomes.append(out)
                if out.reason.startswith(MODEL_DOWN):  # don't burn the day on a dead model
                    break
        else:
            started, stop = 0, False
            with ThreadPoolExecutor(max_workers=width) as pool:
                busy: set[Future[Outcome]] = set()
                while True:
                    while not stop and len(busy) < width and started < max_nodes:
                        with book.lock:
                            pick = self._pick(book)
                            if pick is None:
                                break
                            a = self.start_node(root_id, pick, f"worker-{started % width + 1}")
                        if a is None:  # out of budget for today
                            stop = True
                            break
                        started += 1
                        busy.add(pool.submit(self._work, root_id, a))
                    if not busy:
                        break
                    done, busy = wait(busy, return_when=FIRST_COMPLETED)
                    for f in done:
                        outcomes.append(f.result())
                        stop = stop or f.result().reason.startswith(MODEL_DOWN)
        self.end_run(root_id)
        return outcomes

    # ---- signals ------------------------------------------------------------------------------

    def signal(self, root_id: str, sig: Signal) -> list[str]:
        """Record a new document and mark the nodes it touches stale. Returns their ids."""
        book = self.book(root_id)
        with book.lock:
            text = f"{sig.title} {sig.text} {' '.join(sig.terms)}".lower()
            watched = any(w.lower() in text for w in book.state.watch_terms)
            matched = []
            for n in book.state.nodes.values():
                if n.state not in (S.merged, S.blocked):
                    continue
                close = self.sim.score(text, f"{n.title} {n.question}") >= 0.2
                if close or (
                    watched and n.kind != "root" and _shares_term(n, book.state.watch_terms, text)
                ):
                    matched.append(n.id)
            book.append(SignalReceived(signal=sig, matched=matched), run_id=self._run_id(book))
            for nid in matched:
                self._move(book, nid, S.stale, f"New: {sig.doc_id} {sig.title}")
            return matched


def _json_args(args: dict[str, Any]) -> None:
    try:
        json.dumps(args)
    except (TypeError, ValueError) as e:
        raise EngineError(f"Tool arguments must be JSON: {e}") from e


def _run_tool(tools: Tools, c: ToolCallSpec) -> ToolResult:
    """Call one tool. Its own failure, or an answer that is not a ToolResult, becomes an error
    result the model can read, never an exception."""
    try:
        r: object = tools.call(c.tool, c.args)
    except Exception as e:
        return ToolResult(ok=False, error=f"{type(e).__name__}: {e}"[:2000])
    if isinstance(r, ToolResult):
        return r
    try:
        return ToolResult.model_validate(r)
    except Exception:
        return ToolResult(
            ok=False, error=f"The tool returned {type(r).__name__}, not a ToolResult."
        )


def _shares_term(n: NodeView, terms: list[str], text: str) -> bool:
    own = f"{n.title} {n.question}".lower()
    return any(t.lower() in own and t.lower() in text for t in terms)
