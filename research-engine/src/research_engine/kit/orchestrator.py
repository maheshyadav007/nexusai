"""The orchestrator: hands each task to a fresh session in the harness, and keeps the cycle
going by itself. Event-driven: it acts when a cycle starts, when a session submits, when a
session ends or goes silent (a timer at its lease), and when a pause is over (a timer).

    orch = Orchestrator(engine, agents=MyPort(), mcp=ResearchMcp(engine))
    orch.start("redcap", "Cut RedCap paging power", goal, profile="3gpp-patents")
    orch.run("redcap")                      # cycle 1: plan, explore, consolidate, checkpoint
    orch.run("redcap", steer=Steer(...))     # the next cycle, in a new direction

What it guarantees:

- One task, one session. The session gets the task profile, the task, its checklist and how
  to finish, in its first message, and a name ("Explore · Page-aware wake-up").
- A session that ends or goes silent before submitting is asked to continue (if the harness
  can send to it), else its task runs again in a fresh session that starts from the checklist
  as it was left. After `max_halts` stops the task fails with the reason.
- Out of tokens: the book pauses and resumes by itself when the quota is back.
- Every step is in the book (`research-engine trace`), with the harness's session ids.
"""

import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from research_engine.contracts.common import NodeState
from research_engine.contracts.events import BudgetRefused
from research_engine.contracts.messages import Steer, TaskAssignment, Trigger, TriggerKind
from research_engine.engine import Engine
from research_engine.errors import EngineError
from research_engine.kit.mcp import KitEvent, ResearchMcp, brief
from research_engine.kit.port import AgentPort, QuotaError, SessionBrief
from research_engine.task_profiles import TASK_PROFILES

log = logging.getLogger("research_engine.kit")

RETRY_SECONDS = 60.0
"""When a session could not be opened, try again this much later."""

NOT_STARTED = "Not started:"
"""How the reason starts when a session could not be opened. Not counted as a halt."""


@dataclass(frozen=True)
class ProjectEvent:
    """What a harness shows: a thread started or finished, an idea, a checkpoint, a pause."""

    kind: str
    """thread_started, plan_updated, thread_done, idea, checkpoint, run_done, paused,
    resumed, halted, stuck"""
    root_id: str
    text: str = ""
    task_id: str | None = None
    session_id: str | None = None
    node_id: str | None = None
    title: str | None = None
    score: float | None = None
    data: dict[str, Any] = field(default_factory=dict)


Timer = Callable[[float, Callable[[], None]], Any]
Spawn = Callable[[Callable[[], None]], Any]


def _thread_timer(seconds: float, fn: Callable[[], None]) -> threading.Timer:
    t = threading.Timer(max(0.0, seconds), fn)
    t.daemon = True
    t.start()
    return t


def _thread_spawn(fn: Callable[[], None]) -> threading.Thread:
    t = threading.Thread(target=fn, daemon=True)
    t.start()
    return t


@dataclass
class _Session:
    root_id: str
    task_id: str
    title: str
    nudged: bool = False


class Orchestrator:
    def __init__(
        self,
        engine: Engine,
        agents: AgentPort,
        mcp: ResearchMcp,
        *,
        auto_continue: bool = False,
        timer: Timer = _thread_timer,
        spawn: Spawn = _thread_spawn,
    ) -> None:
        """`auto_continue`: after a checkpoint, start the next cycle by itself when it left
        directions to run (spend stays within the daily cap). `timer` and `spawn` are
        replaceable so tests run without threads."""
        self.engine = engine
        self.agents = agents
        self.mcp = mcp
        self.auto_continue = auto_continue
        self.timer = timer
        self.spawn = spawn
        self.listeners: list[Callable[[ProjectEvent], None]] = []
        self.sessions: dict[str, _Session] = {}
        """Harness session id → what it works on."""
        self._by_task: dict[tuple[str, str], str] = {}
        self._locks: dict[str, threading.RLock] = {}
        self._guard = threading.Lock()
        self._checkpoints_told: dict[str, int] = {}
        self._told: set[tuple[str, str]] = set()
        self._billed: set[str] = set()
        engine.reply_via = "mcp"
        if engine.cfg.max_halts is None:
            engine.cfg = engine.cfg.model_copy(update={"max_halts": 3})
        if not engine.cfg.consolidate:
            engine.cfg = engine.cfg.model_copy(update={"consolidate": True})
        mcp.listeners.append(self._on_kit)

    # ---- the person's calls -----------------------------------------------------------------

    def start(
        self,
        root_id: str,
        title: str,
        goal: str,
        *,
        profile: Any = None,
        watch_terms: list[str] | None = None,
    ) -> None:
        self.engine.start(root_id, title, goal, watch_terms=watch_terms, profile=profile)

    def run(
        self,
        root_id: str,
        trigger: "Trigger | TriggerKind" = "user",
        steer: Steer | None = None,
        note: str = "",
    ) -> str:
        """Start (or continue) a cycle and hand out its tasks. Returns at once."""
        run_id = self.engine.continue_(root_id, trigger, steer=steer, note=note)
        self.fill(root_id)
        return run_id

    def _auto(self, root_id: str) -> None:
        self.run(root_id, "auto")

    def steer(self, root_id: str, steer: Steer) -> None:
        self.engine.steer(root_id, steer)
        self.fill(root_id)

    def pause(self, root_id: str, reason: str, until: datetime | None = None) -> None:
        iso = until.isoformat(timespec="seconds") if until else None
        self.engine.pause(root_id, reason, iso)
        self._emit(ProjectEvent("paused", root_id, reason, data={"until": iso}))
        if until is not None:
            wait = (until - self._now()).total_seconds()
            self.timer(wait + 1, lambda: self._resume_due(root_id))

    def resume(self, root_id: str) -> None:
        self.engine.resume(root_id)
        self._emit(ProjectEvent("resumed", root_id, "Resumed by the person."))
        self.fill(root_id)

    def wrap_up(self, root_id: str, reason: str = "asked by the person") -> bool:
        """End this cycle's exploring: running sessions finish, nothing new opens, then the
        consolidate session runs and the cycle closes with a checkpoint."""
        if not self.engine.wrap_up(root_id, reason):
            return False
        self._emit(ProjectEvent("paused", root_id, f"Wrapping up: {reason}"))
        self.fill(root_id)
        return True

    def stop(self, root_id: str) -> None:
        """Open no more sessions in this book; running ones may finish."""
        self.engine.pause(root_id, "Stopped by the person.")

    # ---- the harness's calls ----------------------------------------------------------------

    def session_ended(self, session_id: str, reason: str = "the session ended") -> None:
        """The harness says a session ended (finished its turn, crashed, was closed). If its
        task wasn't submitted, it continues: in the same session once, else in a new one."""
        s = self.sessions.get(session_id)
        if s is None:
            return
        if not self._running(s):
            # Its task is over. The submit may have reached the book through another server
            # process (a stdio server per session), which this orchestrator doesn't hear.
            self._finished(s.root_id, s.task_id)
            return
        self._halted(session_id, s, reason)

    # ---- filling slots ----------------------------------------------------------------------

    def fill(self, root_id: str) -> None:
        """Open a session for every task that may start now. Then, if nothing runs and
        nothing can start, close the cycle (or pause it until the budget is back)."""
        with self._lock(root_id):
            while True:
                try:
                    a = self.engine.next_task(root_id, "orchestrator", open_run=False)
                except EngineError as e:
                    self._emit(ProjectEvent("stuck", root_id, str(e)))
                    return
                if a is None:
                    break
                if not self._open(root_id, a):
                    break
            self._settle(root_id)

    def _open(self, root_id: str, a: TaskAssignment) -> bool:
        b = SessionBrief(
            root_id=root_id,
            task_id=a.task_id,
            token=self.mcp.token(root_id, a.task_id),
            title=a.title or a.task_id,
            prompt=brief(a, root_id, self.mcp.token(root_id, a.task_id)),
            kind=a.kind,
        )
        try:
            sid = self.agents.open_session(b)
        except QuotaError as e:
            self.engine.hand_back(root_id, a.task_id, f"{NOT_STARTED} out of quota ({e})")
            until = (
                self._now() + timedelta(seconds=e.retry_after)
                if e.retry_after
                else _midnight(self._now())
            )
            self.pause(root_id, f"Out of quota: {e}", until)
            return False
        except Exception as e:
            self.engine.hand_back(root_id, a.task_id, f"{NOT_STARTED} {type(e).__name__}: {e}")
            self._emit(
                ProjectEvent("stuck", root_id, f"A session could not be opened: {e}", a.task_id)
            )
            return False
        self.engine.link_session(root_id, a.task_id, sid)
        with self._guard:
            self.sessions[sid] = _Session(root_id, a.task_id, b.title)
            self._by_task[(root_id, a.task_id)] = sid
        self._emit(
            ProjectEvent(
                "thread_started",
                root_id,
                b.title,
                a.task_id,
                sid,
                a.node_id,
                b.title,
                data={"kind": a.kind},
            )
        )
        self._arm_lease(root_id)
        return True

    def _settle(self, root_id: str) -> None:
        st = self.engine.book(root_id).state
        if st.open_run is None:
            return
        status = self.engine.status(root_id)
        if status.running:
            return
        if st.paused is not None:
            return
        if self._budget_refused(root_id):
            # A task (maybe the consolidate task) waits for budget: pause, never close.
            self.pause(root_id, "Out of today's budget.", _midnight(self._now()))
            return
        if status.ready and status.cycle_over is None and not status.consolidated:
            # Work is ready but nothing started: the harness refused to open a session.
            self.timer(RETRY_SECONDS, lambda: self.fill(root_id))
            return
        run_id = st.open_run.id
        self.engine.end_run(root_id)
        st = self.engine.book(root_id).state
        told = self._checkpoints_told.get(root_id, 0)
        for cp in st.checkpoints[told:]:
            best = cp.ideas[0] if cp.ideas else None
            self._emit(
                ProjectEvent(
                    "checkpoint",
                    root_id,
                    cp.summary,
                    score=best.score if best else None,
                    title=f"Cycle {cp.cycle} checkpoint",
                    data=cp.model_dump(mode="json"),
                )
            )
        self._checkpoints_told[root_id] = len(st.checkpoints)
        run = next((r for r in st.runs if r.id == run_id), None)
        self._emit(ProjectEvent("run_done", root_id, run.summary if run else ""))
        if self.auto_continue and st.checkpoints and st.checkpoints[-1].directions:
            self.spawn(lambda: self._auto(root_id))

    # ---- what sessions do ---------------------------------------------------------------------

    def _on_kit(self, e: KitEvent) -> None:
        sid = self._by_task.get((e.root_id, e.task_id))
        if e.kind == "task_taken" and sid is None:
            return  # pull mode: nothing for the orchestrator to do
        if e.kind == "plan_updated":
            title = e.detail.get("title")
            if sid is not None and title:
                s = self.sessions[sid]
                label = s.title.split(" · ", 1)[0]
                s.title = f"{label} · {title}"
                self._rename(sid, s.title)
            self._emit(
                ProjectEvent(
                    "plan_updated",
                    e.root_id,
                    task_id=e.task_id,
                    session_id=sid,
                    data={"steps": [x.model_dump() for x in e.detail.get("steps", [])]},
                )
            )
            return
        if e.kind == "submitted":
            self._finished(e.root_id, e.task_id)

    def _finished(self, root_id: str, task_id: str) -> None:
        """A task's result is in the book: say so once, rename its session, fill the slot.
        Reads the book, so it works whichever server process took the result."""
        with self._guard:
            if (root_id, task_id) in self._told:
                return
            self._told.add((root_id, task_id))
        sid = self._by_task.get((root_id, task_id))
        if sid is not None:
            self._bill(sid, root_id, task_id)
        st = self.engine.book(root_id).state
        a = st.tasks.get(task_id)
        if a is not None:
            n = st.nodes[a.node_id]
            state, score, reason = n.state.value, n.score, n.last_reason
            if sid is not None:
                s = self.sessions[sid]
                name = s.title.split(" · ", 1)[-1]
                word = {"merged": "Done", "failed": "Failed", "blocked": "Blocked"}.get(
                    state, "Done"
                )
                self._rename(
                    sid, f"{word} · {name}" + (f" · {score:.2f}" if score is not None else "")
                )
            self._emit(
                ProjectEvent(
                    "thread_done",
                    root_id,
                    reason,
                    task_id,
                    sid,
                    a.node_id,
                    score=score,
                    data={"state": state},
                )
            )
            if score is not None and score >= self.engine.cfg.score_bar and state == "merged":
                self._emit(
                    ProjectEvent("idea", root_id, reason, task_id, sid, a.node_id, score=score)
                )
        self.spawn(lambda: self.fill(root_id))

    def _halted(self, sid: str, s: _Session, reason: str) -> None:
        port: Any = self.agents
        if not s.nudged and callable(getattr(port, "send", None)):
            s.nudged = True
            st = self.engine.book(s.root_id).state
            steps = st.plans.get(s.task_id, [])
            left = "\n".join(
                f"- [{'x' if x.status == 'completed' else ' '}] {x.content}" for x in steps
            )
            msg = (
                "You stopped before finishing this task. Continue from your steps; don't redo "
                f"ticked ones. Finish with {self.mcp.prefix}submit.\n{left}"
            )
            try:
                port.send(sid, msg)
                self._emit(
                    ProjectEvent(
                        "halted", s.root_id, f"Asked to continue: {reason}", s.task_id, sid
                    )
                )
                self._arm_lease(s.root_id)
                return
            except QuotaError as e:
                self.engine.hand_back(s.root_id, s.task_id, f"{NOT_STARTED} out of quota ({e})")
                self.pause(s.root_id, f"Out of quota: {e}", _midnight(self._now()))
                return
            except Exception:
                log.exception("could not send to session %s", sid)
        self._bill(sid, s.root_id, s.task_id)
        new = self.engine.hand_back(s.root_id, s.task_id, f"Halted: {reason}")
        self._emit(
            ProjectEvent(
                "halted",
                s.root_id,
                f"{reason}; " + ("it failed" if new is NodeState.failed else "it runs again"),
                s.task_id,
                sid,
            )
        )
        self._stop(sid)
        self.fill(s.root_id)

    # ---- timers -------------------------------------------------------------------------------

    def _arm_lease(self, root_id: str) -> None:
        self.timer(self.engine.cfg.lease_seconds + 1, lambda: self._lease_due(root_id))

    def _lease_due(self, root_id: str) -> None:
        self.engine.status(root_id)  # hands back tasks whose session went silent
        for sid, s in list(self.sessions.items()):
            if s.root_id == root_id and not self._running(s):
                st = self.engine.book(root_id).state
                if s.task_id not in st.results:
                    self._stop(sid)
        self.fill(root_id)
        if self.engine.status(root_id).running:
            self._arm_lease(root_id)

    def _resume_due(self, root_id: str) -> None:
        self.fill(root_id)  # the engine resumes the book once the pause's time has come
        if self.engine.book(root_id).state.paused is None:
            self._emit(ProjectEvent("resumed", root_id, "The pause ended."))

    # ---- helpers ------------------------------------------------------------------------------

    def _bill(self, sid: str, root_id: str, task_id: str) -> None:
        """Record what a session spent, once, when it is done with its task for good. Needs a
        port with `usage(session_id) -> Cost | None`; without one, spend stays unknown."""
        port: Any = self.agents
        if sid in self._billed or not callable(getattr(port, "usage", None)):
            return
        self._billed.add(sid)
        try:
            cost = port.usage(sid)
            if cost is not None:
                self.engine.record_usage(root_id, task_id, cost, sid)
        except Exception:
            log.exception("could not record the usage of session %s", sid)

    def _budget_refused(self, root_id: str) -> bool:
        """Was a task refused budget since the last one started?"""
        for e in reversed(self.engine.store.read(root_id)):
            if isinstance(e.event, BudgetRefused):
                return True
            if e.event.kind in ("task.assigned", "run.started", "book.resumed"):
                return False
        return False

    def _running(self, s: _Session) -> bool:
        st = self.engine.book(s.root_id).state
        a = st.tasks.get(s.task_id)
        if a is None or st.nodes[a.node_id].state is not NodeState.running:
            return False
        latest = [t for t in st.tasks.values() if t.node_id == a.node_id][-1]
        return latest.task_id == s.task_id

    def _stop(self, sid: str) -> None:
        try:
            self.agents.stop_session(sid)
        except Exception:
            log.exception("could not stop session %s", sid)

    def _rename(self, sid: str, title: str) -> None:
        port: Any = self.agents
        if callable(getattr(port, "rename_session", None)):
            try:
                port.rename_session(sid, title[:120])
            except Exception:
                log.exception("could not rename session %s", sid)

    def _lock(self, root_id: str) -> threading.RLock:
        with self._guard:
            return self._locks.setdefault(root_id, threading.RLock())

    def _now(self) -> datetime:
        return self.engine._now()

    def _emit(self, e: ProjectEvent) -> None:
        log.info(
            "research %s",
            e.kind,
            extra={"root": e.root_id, "task": e.task_id, "session": e.session_id},
        )
        for listen in list(self.listeners):
            try:
                listen(e)
            except Exception:
                log.exception("orchestrator listener failed")


def _midnight(now: datetime) -> datetime:
    n = now.astimezone(UTC)
    return datetime(n.year, n.month, n.day, tzinfo=UTC) + timedelta(days=1)


__all__ = ["NOT_STARTED", "Orchestrator", "ProjectEvent", "TASK_PROFILES"]
