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
from typing import Any

from research_engine.book import Book, BookState, LedgerError, NodeView
from research_engine.budget import over, reserve, settle
from research_engine.config import EngineConfig
from research_engine.context import NODE_TASK, build_assignment
from research_engine.contracts.common import Cost, NodeState
from research_engine.contracts.events import (
    BlockerAdded,
    FindingAdded,
    LedgerEntry,
    ModelReplied,
    NodeMoved,
    NodeProposed,
    RunEnded,
    RunStarted,
    ScoreChanged,
    SignalReceived,
    TaskAssigned,
    ToolCalled,
)
from research_engine.contracts.messages import (
    AskParent,
    CallTool,
    CallTools,
    Profile,
    Report,
    Signal,
    SkillRef,
    TaskAssignment,
    TaskKind,
    TaskResult,
    ThreadProposal,
    ToolCallSpec,
    ToolResult,
    ToolSpec,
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

    def open_run(self, root_id: str, reason: str) -> str:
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
            book.append(RunStarted(reason=reason[:300]), run_id=run_id)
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
                    gone.append(n.id)
        return gone

    def status(self, root_id: str) -> Status:
        book = self.book(root_id)
        with book.lock:
            self._expire(book)
            st = book.state
            running = {n.id: n.session for n in st.nodes.values() if n.state is S.running}
            return Status(
                running=running,
                ready=len(next_to_run(st)),
                free_slots=max(0, self.cfg.max_parallel - len(running)),
                max_parallel=self.cfg.max_parallel,
            )

    # ---- one node: start ---------------------------------------------------------------------

    def _move(self, book: Book, node_id: str, to: NodeState, reason: str) -> None:
        book.append(
            NodeMoved(to=to, reason=reason[:4000]), node_id=node_id, run_id=self._run_id(book)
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
                book.state, node_id, task_id, self.cfg, self.sim, self._tool_specs(), self.skills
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
        return parts, round(sum(parts.values()) / len(parts), 3)

    # ---- pull driver --------------------------------------------------------------------------

    def next_task(
        self,
        root_id: str,
        reason: str = "asked by a harness",
        session: str | None = None,
        kinds: Sequence[TaskKind] | None = None,
    ) -> TaskAssignment | None:
        """Claim the next task for a worker session, or None when every slot is taken (see
        `max_parallel`) or nothing is ready, of the asked kinds, or affordable today."""
        book = self.book(root_id)
        with book.lock:
            self._expire(book)
            self.open_run(root_id, reason)
            running = sum(1 for n in book.state.nodes.values() if n.state is S.running)
            if running >= self.cfg.max_parallel:
                return None
            for node_id in next_to_run(book.state):
                if kinds is not None and NODE_TASK[book.state.nodes[node_id].kind] not in kinds:
                    continue
                a = self.start_node(root_id, node_id, session)
                if a is not None:
                    return a
                break  # no budget today: the rest would be refused too
            return None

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
                ready = next_to_run(book.state)
                if not ready:
                    break
                out = self.run_node(root_id, ready[0])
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
                            ready = next_to_run(book.state)
                            if not ready:
                                break
                            a = self.start_node(root_id, ready[0], f"worker-{started % width + 1}")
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
