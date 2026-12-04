"""Chaos: many harnesses, many orders, many mistakes. The engine must keep every rule.

A seeded "harness" drives the pull API the way real ones do and the way broken ones do: several
worker sessions claiming at once, batches of tool calls, its own tools recorded after the fact,
results with made-up cites, the same result twice, results from workers whose lease ran out,
signals mid-task, the day changing mid-task, and the whole engine restarting. The only error a
harness may ever see is `EngineError`, and the book must obey every rule after every step.
"""

from __future__ import annotations

import json
import random
import threading
import time
from pathlib import Path
from typing import Any

import pytest

from research_engine.book import Book, BookState, fold
from research_engine.budget import over
from research_engine.config import CycleLimits, EngineConfig
from research_engine.contracts import (
    Cost,
    NodeState,
    Signal,
    Steer,
    TaskAssignment,
    TaskResult,
    ToolCallSpec,
    ToolResult,
)
from research_engine.contracts.events import ToolCalled
from research_engine.engine import Engine, EngineError
from research_engine.ports import Completion
from research_engine.store import MemoryStore, SqliteStore
from research_engine.testing import CORPUS, FakeTools, FixedClock

S = NodeState
GOAL = "Find patentable ways to cut RedCap UE power while waiting for paging."
IDS = [d.id for d in CORPUS] + ["R1-0000000", "made-up"]
WORDS = ["wake-up", "signal", "paging", "radar", "timing", "beam", "cyclic", "power", "NTN", "PEI"]


def rules(st: BookState, cfg: EngineConfig, store: Any, *, settled: bool = False) -> None:
    """Every rule a book obeys after every step, mid-run included."""
    running = [n for n in st.nodes.values() if n.state is S.running]
    assert len(running) <= cfg.max_parallel, f"{len(running)} running > {cfg.max_parallel}"
    held = Cost()
    for n in st.nodes.values():
        if n.state is S.running:
            assert n.lease_until is not None, f"{n.id} runs with no lease"
            assert any(t.node_id == n.id for t in st.tasks.values()), f"{n.id} runs with no task"
        else:
            assert n.reserved == Cost(), f"{n.id} is {n.state} but still holds budget"
        held = held + n.reserved
    assert held == st.reserved, f"book holds {st.reserved}, nodes hold {held}"
    for fid, (nid, f) in st.findings.items():
        earlier = list(st.findings)[: list(st.findings).index(fid)]
        backed = {c for e in earlier for c in st.findings[e][1].cites}
        for c in f.cites:
            assert c in st.nodes[nid].sources or c in earlier or c in backed, (
                f"{fid} cites {c}, never fetched"
            )
    steps: dict[str, int] = {}
    for e in store.read(st.root_id):
        if isinstance(e.event, ToolCalled) and e.event.ok:
            steps[e.event.task_id] = steps.get(e.event.task_id, 0) + 1
    for tid, k in steps.items():
        limit = st.tasks[tid].budget.max_steps
        assert k <= limit, f"{tid} made {k} tool calls, limit {limit}"
    slack = cfg.node_budget.max_cost
    for day, spent in st.spent_by_day.items():
        cap = cfg.daily_cap
        for _ in range(cfg.max_parallel):
            cap = cap + slack
        assert not over(spent, cap + Cost(tokens=1, usd_micros=1, tool_calls=1)), f"{day} {spent}"
    again = fold(st.root_id, store.read(st.root_id))
    assert again.last_hash == st.last_hash
    per_run: dict[str | None, int] = {}
    for n in st.nodes.values():
        if n.kind == "consolidate":
            per_run[n.run_id] = per_run.get(n.run_id, 0) + 1
            assert n.run_id is not None, f"{n.id} made outside a run"
            if n.state is S.running:
                others = [m.id for m in running if m.id != n.id]
                assert not others, f"{n.id} consolidates while {others} still run"
    assert all(k == 1 for k in per_run.values()), f"more than one consolidate in a run: {per_run}"
    for cp in st.checkpoints:
        for i in cp.ideas:
            assert st.nodes[i.node_id].kind in ("thread", "probe"), f"checkpoint ranks {i.node_id}"
        assert [i.rank for i in cp.ideas] == list(range(1, len(cp.ideas) + 1))
    done = [n for n in st.nodes.values() if n.kind == "consolidate" and n.state is S.merged]
    assert len(st.checkpoints) >= len(done), "a consolidate merged without a checkpoint"
    for fid, keep in st.merged_into.items():
        assert keep not in st.merged_into, f"{fid} → {keep} is a chain"
    if settled:
        assert not running and st.reserved == Cost() and st.open_run is None


class Harness:
    """A seeded harness, sometimes careful, sometimes not."""

    def __init__(self, seed: int, store: Any) -> None:
        self.r = r = random.Random(seed)
        self.store = store
        self.cfg = EngineConfig(
            max_children=r.randint(1, 3),
            max_open_nodes=r.randint(2, 12),
            max_parallel=r.randint(1, 5),
            max_parallel_tools=r.randint(1, 4),
            lease_seconds=r.choice([60, 900]),
            consolidate=r.random() < 0.5,
            cycle=CycleLimits(tasks=r.choice([None, 2, 4]), tokens=r.choice([None, 6000])),
            daily_cap=Cost(
                tokens=10**8,
                usd_micros=r.choice([700_000, 1_500_000, 5_000_000]),
                tool_calls=r.choice([30, 400]),
            ),
        )
        self.clock = FixedClock()
        self.tools = FakeTools(prior_art_external=r.random() < 0.5)
        self.e = self._engine()
        self.e.start("redcap", "Lower UE power in RedCap paging", GOAL, watch_terms=["paging"])
        self.live: dict[str, TaskAssignment] = {}
        self.dead: list[TaskAssignment] = []
        self.refused = 0

    def _engine(self) -> Engine:
        return Engine(self.store, self.cfg, tools=self.tools, clock=self.clock)

    def _title(self) -> str:
        return " ".join(self.r.sample(WORDS, 3))

    def _task(self) -> TaskAssignment | None:
        r = self.r
        if self.dead and r.random() < 0.15:
            return r.choice(self.dead)  # a worker that does not know its task is over
        if not self.live:
            return None
        return self.live[r.choice(sorted(self.live))]

    def _args(self, tool: str) -> dict[str, Any]:
        r = self.r
        return {
            "doc_search": {"query": self._title()},
            "doc_read": {"id": r.choice(IDS)},
            "outcomes": {"meeting": r.choice(["RAN1#118", "RAN1#119", "RAN1#200"])},
            "prior_art": {"query": r.choice([GOAL, self._title()])},
            "web": {"q": "x"},
        }[tool]

    def _result(self, a: TaskAssignment) -> TaskResult:
        r = self.r
        st = self.e.book("redcap").state
        own = sorted(st.nodes[a.node_id].sources) if a.node_id in st.nodes else []
        pool = own if own and r.random() < 0.7 else [*IDS, *list(st.findings)[:3], "f99"]
        return TaskResult.model_validate(
            {
                "task_id": a.task_id,
                "status": r.choices(["done", "blocked", "gave_up"], [0.7, 0.2, 0.1])[0],
                "summary": "s",
                "reason": "r",
                "findings": [
                    {
                        "claim": f"{self._title()} {r.randint(0, 99)}",
                        "cites": r.sample(pool, min(len(pool), r.randint(1, 2))),
                        "confidence": "med",
                    }
                    for _ in range(r.randint(0, 3))
                ],
                "blockers": [
                    {"what_fails": self._title(), "because": "b", "try_domains": ["radar"]}
                    for _ in range(r.randint(0, 1))
                ],
                "proposals": [
                    {"title": self._title(), "question": self._title() + "?", "why": "w"}
                    for _ in range(r.randint(0, 3))
                ],
                "ratings": {
                    k: round(r.random(), 2)
                    for k in ("novelty", "fit", "feasibility", "patentability")
                },
                **self._consolidation(a),
            }
        )

    def _consolidation(self, a: TaskAssignment) -> dict[str, Any]:
        r = self.r
        if a.kind != "consolidate" and r.random() > 0.05:
            return {}
        st = self.e.book("redcap").state
        nodes = [*sorted(st.nodes), "t99"]
        fids = [*sorted(st.findings), "f99"]
        return {
            "consolidation": {
                "ranking": [
                    {"node_id": r.choice(nodes), "why": "w"} for _ in range(r.randint(0, 4))
                ],
                "duplicates": [
                    {
                        "keep": r.choice(fids),
                        "drop": r.sample(fids, min(len(fids), 2)),
                        "why": "same",
                    }
                    for _ in range(r.randint(0, 2))
                ],
                "key_findings": r.sample(fids, min(len(fids), r.randint(0, 3))),
            }
        }

    def step(self) -> str:
        r = self.r
        op = r.choices(
            [
                "claim",
                "tools",
                "own_tool",
                "submit",
                "expire",
                "day",
                "signal",
                "end_run",
                "status",
                "restart",
                "steer",
                "continue",
                "check",
            ],
            [24, 22, 10, 18, 4, 2, 4, 4, 6, 3, 3, 4, 4],
        )[0]
        try:
            self._do(op)
        except EngineError:
            self.refused += 1
        return op

    def _do(self, op: str) -> None:
        r, e = self.r, self.e
        if op == "claim":
            kinds = r.choice([None, None, ["probe"], ["thread", "probe"], ["root"]])
            a = e.next_task("redcap", session=f"s{r.randint(1, 6)}", kinds=kinds)  # type: ignore[arg-type]
            if a is not None:
                assert a.task_id not in self.live
                self.live[a.task_id] = a
        elif op == "tools":
            a = self._task()
            if a is not None:
                names = ["doc_search", "doc_read", "doc_read", "outcomes", "prior_art", "web"]
                calls = [
                    ToolCallSpec(tool=t, args=self._args(t))
                    for t in r.choices(names, k=r.randint(1, 5))
                ]
                out = e.call_tools("redcap", a.task_id, calls)
                assert len(out) == len(calls)
        elif op == "own_tool":
            a = self._task()
            if a is not None:
                args = {"id": r.choice(IDS)}
                why = e.check_tool("redcap", a.task_id, "doc_read", args)
                fake = ToolResult(ok=True, content="x", source_ids=[args["id"]])
                shown = e.record_tool("redcap", a.task_id, "doc_read", args, fake)
                if why is not None:
                    assert not shown.ok
        elif op == "submit":
            a = self._task()
            if a is not None:
                cost = Cost(tokens=2000, usd_micros=r.choice([0, 20_000]))
                out = e.submit_result("redcap", self._result(a), cost=cost)
                assert out.ready >= 0
                self.live.pop(a.task_id, None)
                self.dead.append(a)
        elif op == "expire":
            self.clock.advance(seconds=self.cfg.lease_seconds + 1)
            e.status("redcap")
            self._forget_over()
        elif op == "day":
            self.clock.advance(days=1)
        elif op == "signal":
            e.signal(
                "redcap",
                Signal(
                    signal_id=f"sig{r.randint(0, 10**6)}",
                    source="tdoc",
                    doc_id=f"R1-{r.randint(0, 9999)}",
                    title=f"paging {self._title()}",
                    published="2026-12-02",
                ),
            )
        elif op == "end_run":
            e.end_run("redcap")
        elif op == "status":
            s = e.status("redcap")
            assert s.free_slots == max(0, self.cfg.max_parallel - len(s.running))
        elif op == "steer":
            st = e.book("redcap").state
            nodes = sorted(n for n in st.nodes if n != "redcap")
            steer = Steer(
                focus=r.sample(WORDS, r.randint(0, 2)),
                avoid=r.sample(WORDS, r.randint(0, 1)),
                add_directions=[
                    {"title": self._title(), "question": self._title() + "?", "why": "w"}  # type: ignore[list-item]
                    for _ in range(r.randint(0, 2))
                ],
                drop=r.sample(nodes, min(len(nodes), r.randint(0, 1))),
                weights={"novelty": r.choice([0.0, 1.0, 2.5])} if r.random() < 0.5 else {},
                note=r.choice([None, "Stay within Rel-18."]),
            )
            out = e.steer("redcap", steer)
            st = e.book("redcap").state
            for d in out.dropped:
                assert st.nodes[d].state in (S.pruned, S.rejected)
            self._forget_over()
        elif op == "continue":
            e.continue_("redcap", r.choice(["user", "auto", "signal", "suggested", "schedule"]))
        elif op == "check":
            a = self._task()
            if a is not None:
                problems = e.check_result("redcap", self._result(a))
                assert all(isinstance(p, str) and p for p in problems)
        elif op == "restart":
            self.e = self._engine()
            self.e.open_run("redcap", "restarted")  # a fresh process recovers what was running
            self._forget_over()

    def _forget_over(self) -> None:
        st = self.e.book("redcap").state
        for tid, a in list(self.live.items()):
            n = st.nodes[a.node_id]
            latest = [t for t in st.tasks.values() if t.node_id == a.node_id][-1]
            if n.state is not S.running or latest.task_id != tid:
                self.dead.append(self.live.pop(tid))

    def finish(self) -> None:
        self.clock.advance(seconds=self.cfg.lease_seconds + 1)
        self.e.end_run("redcap")


def _run(seed: int, store: Any, steps: int = 160) -> Harness:
    h = Harness(seed, store)
    for _ in range(steps):
        h.step()
        rules(h.e.book("redcap").state, h.cfg, store)
    h.finish()
    rules(h.e.book("redcap").state, h.cfg, store, settled=True)
    Book(store, "redcap").verify()
    return h


@pytest.mark.parametrize("seed", range(150))
def test_random_harness_never_breaks_the_rules(seed: int) -> None:
    _run(seed, MemoryStore())


@pytest.mark.parametrize("seed", range(25))
def test_random_harness_on_sqlite(seed: int, tmp_path: Path) -> None:
    store = SqliteStore(tmp_path / "books.db")
    h = _run(1000 + seed, store)
    again = SqliteStore(tmp_path / "books.db")  # a later process reads the same book
    assert fold("redcap", again.read("redcap")).last_hash == h.e.book("redcap").state.last_hash


def test_the_random_harness_exercises_every_path() -> None:
    """Guard against a harness too tame to test anything."""
    seen: dict[str, int] = {}
    refused = 0
    for seed in range(40):
        store = MemoryStore()
        h = _run(seed, store, steps=120)
        refused += h.refused
        for x in store.read("redcap"):
            ev = x.event
            key = ev.kind
            if ev.kind == "node.moved":
                key = f"moved:{ev.to}"  # type: ignore[union-attr]
                for word in ("Unverified cite", "went silent", "Interrupted", "budget"):
                    if word in ev.reason:  # type: ignore[union-attr]
                        key = word
            if ev.kind == "tool.called" and not ev.ok:  # type: ignore[union-attr]
                key = "tool refused or failed"
            seen[key] = seen.get(key, 0) + 1
    for want in (
        "moved:merged",
        "moved:failed",
        "moved:blocked",
        "moved:stale",
        "moved:rejected",
        "Unverified cite",
        "went silent",
        "Interrupted",
        "budget",
        "tool refused or failed",
        "signal.received",
        "finding.added",
        "run.ended",
        "result.submitted",
        "steer.given",
        "checkpoint.written",
        "moved:pruned",
    ):
        assert seen.get(want, 0) > 0, f"never saw {want}: {sorted(seen)}"
    assert refused > 50


# ---- a model that throws, tools that misbehave -------------------------------------------------


class FlakyModel:
    """Answers with a valid report, but raises on some calls, like a real API on a bad day."""

    def __init__(self, fail_every: int) -> None:
        self.n = 0
        self.fail_every = fail_every
        self.lock = threading.Lock()

    def complete(self, prompt: str) -> Completion:
        import re

        with self.lock:
            self.n += 1
            n = self.n
        if n % self.fail_every == 0:
            raise TimeoutError("model API timed out")
        task = re.search(r'"task_id": "(task-\d+)"', prompt)
        tid = task.group(1) if task else "task-0"
        result = {
            "task_id": tid,
            "status": "done",
            "summary": "ok",
            "reason": "r",
            "proposals": [{"title": f"paging {n}", "question": f"q{n}?", "why": "w"}],
            "ratings": {"novelty": 0.8, "fit": 0.8, "feasibility": 0.8, "patentability": 0.8},
        }
        body = json.dumps({"action": "report", "result": result})
        return Completion(text=body, cost=Cost(tokens=100, usd_micros=1000))


@pytest.mark.parametrize("parallel", [1, 3])
def test_a_model_that_sometimes_throws_is_retried(parallel: int) -> None:
    store = MemoryStore()
    cfg = EngineConfig(max_parallel=parallel, max_open_nodes=20, max_children=3)
    e = Engine(store, cfg, tools=FakeTools(), model=FlakyModel(3), clock=FixedClock())
    e.start("redcap", "Lower UE power in RedCap paging", GOAL)
    outs = e.tick("redcap", max_nodes=9)
    assert len(outs) >= 5 and all(o.state is S.merged for o in outs)
    errors = [x.event for x in store.read("redcap") if getattr(x.event, "error", None)]
    assert errors and all("TimeoutError" in e.error for e in errors)  # type: ignore[union-attr]
    rules(e.book("redcap").state, cfg, store, settled=True)


@pytest.mark.parametrize("parallel", [1, 3])
def test_a_dead_model_parks_the_work_and_stops_the_run(parallel: int) -> None:
    store = MemoryStore()
    cfg = EngineConfig(max_parallel=parallel, max_open_nodes=20, max_children=3)
    e = Engine(store, cfg, tools=FakeTools(), model=FlakyModel(1), clock=FixedClock())
    e.start("redcap", "Lower UE power in RedCap paging", GOAL)
    outs = e.tick("redcap", max_nodes=9)
    assert outs and len(outs) <= parallel
    assert all(o.state is S.waiting and "TimeoutError" in o.reason for o in outs)
    rules(e.book("redcap").state, cfg, store, settled=True)
    e.model = FlakyModel(1000)  # the model is back: the parked work runs and merges
    outs = e.tick("redcap", max_nodes=1)
    assert outs[0].state is S.merged and outs[0].node_id == "redcap"
    rules(e.book("redcap").state, cfg, store, settled=True)


class WeirdTools(FakeTools):
    def call(self, name: str, args: dict[str, Any]) -> ToolResult:
        if name == "doc_search":
            return "not a ToolResult"  # type: ignore[return-value]
        if name == "outcomes":
            raise RuntimeError("server said 500")
        return super().call(name, args)


def test_tools_that_misbehave_are_recorded_as_errors() -> None:
    store = MemoryStore()
    cfg = EngineConfig(max_parallel_tools=3)
    e = Engine(store, cfg, tools=WeirdTools(), clock=FixedClock())
    e.start("redcap", "Lower UE power in RedCap paging", GOAL)
    a = e.next_task("redcap")
    assert a is not None
    out = e.call_tools(
        "redcap",
        a.task_id,
        [
            ToolCallSpec(tool="doc_search", args={"query": "paging"}),
            ToolCallSpec(tool="outcomes", args={"meeting": "RAN1#118"}),
            ToolCallSpec(tool="doc_read", args={"id": "R1-2411004"}),
        ],
    )
    assert [o.ok for o in out] == [False, False, True]
    assert "ToolResult" in (out[0].error or "")
    assert "server said 500" in (out[1].error or "")


def test_arguments_that_are_not_json_are_refused_clearly() -> None:
    store = MemoryStore()
    e = Engine(store, tools=FakeTools(), clock=FixedClock())
    e.start("redcap", "Lower UE power in RedCap paging", GOAL)
    a = e.next_task("redcap")
    assert a is not None
    with pytest.raises(EngineError, match="JSON"):
        e.record_tool(
            "redcap", a.task_id, "doc_read", {"id": object()}, ToolResult(ok=True, content="x")
        )
    rules(e.book("redcap").state, e.cfg, store)


# ---- threads -----------------------------------------------------------------------------------


class SlowTools(FakeTools):
    def call(self, name: str, args: dict[str, Any]) -> ToolResult:
        time.sleep(0.01)
        return super().call(name, args)


def test_two_batches_at_once_on_one_task_keep_the_step_limit() -> None:
    """Two threads of one worker firing batches together must not both pass the step check."""
    store = MemoryStore()
    cfg = EngineConfig(max_parallel_tools=5)
    e = Engine(store, cfg, tools=SlowTools(), clock=FixedClock())
    e.start("redcap", "Lower UE power in RedCap paging", GOAL)
    a = e.next_task("redcap")
    assert a is not None
    limit = a.budget.max_steps
    batch = [ToolCallSpec(tool="doc_read", args={"id": "R1-2411004"})] * 5
    threads = [
        threading.Thread(target=e.call_tools, args=("redcap", a.task_id, batch)) for _ in range(4)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    ok = [
        x
        for x in store.read("redcap")
        if isinstance(x.event, ToolCalled) and x.event.task_id == a.task_id and x.event.ok
    ]
    assert len(ok) == limit
    rules(e.book("redcap").state, cfg, store)


def test_many_books_many_threads_one_sqlite_file(tmp_path: Path) -> None:
    store = SqliteStore(tmp_path / "books.db")
    cfg = EngineConfig(max_parallel=3, max_parallel_tools=2)
    e = Engine(store, cfg, tools=FakeTools(), model=FlakyModel(1000), clock=FixedClock())
    roots = [f"book{i}" for i in range(6)]
    for root in roots:
        e.start(root, f"Book {root}", GOAL)
    errors: list[BaseException] = []

    def work(root: str) -> None:
        try:
            for day in range(2):
                e.tick(root, f"day {day}", max_nodes=6)
        except BaseException as x:  # noqa: BLE001 - any error at all fails the test below
            errors.append(x)

    threads = [threading.Thread(target=work, args=(root,)) for root in roots]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors
    for root in roots:
        rules(e.book(root).state, cfg, store, settled=True)
        Book(store, root).verify()


# ---- processes that share a store --------------------------------------------------------------


def test_a_second_engine_sees_what_the_first_wrote(tmp_path: Path) -> None:
    """A viewer or another process opens the same file: it must not read a stale book."""
    clock = FixedClock()
    writer = Engine(SqliteStore(tmp_path / "b.db"), tools=FakeTools(), clock=clock)
    reader = Engine(SqliteStore(tmp_path / "b.db"), tools=FakeTools(), clock=clock)
    writer.start("redcap", "Lower UE power in RedCap paging", GOAL)
    assert reader.book("redcap").state.last_seq == writer.book("redcap").state.last_seq
    a = writer.next_task("redcap", session="w1")
    assert a is not None
    writer.call_tool("redcap", a.task_id, "doc_read", {"id": "R1-2411004"})
    assert reader.status("redcap").running == {a.node_id: "w1"}
    assert reader.book("redcap").state.last_seq == writer.book("redcap").state.last_seq


def test_two_engines_writing_one_book_never_corrupt_it(tmp_path: Path) -> None:
    """Two processes claim from one book. Each write sees the other's; none is lost or forked."""
    clock = FixedClock()
    cfg = EngineConfig(max_parallel=4)
    a_eng = Engine(SqliteStore(tmp_path / "b.db"), cfg, tools=FakeTools(), clock=clock, name="a")
    b_eng = Engine(SqliteStore(tmp_path / "b.db"), cfg, tools=FakeTools(), clock=clock, name="b")
    a_eng.start("redcap", "Lower UE power in RedCap paging", GOAL)
    t1 = a_eng.next_task("redcap", session="a")
    assert t1 is not None
    a_eng.submit_result(
        "redcap",
        TaskResult.model_validate(
            {
                "task_id": t1.task_id,
                "status": "done",
                "summary": "s",
                "reason": "r",
                "proposals": [
                    {"title": f"paging idea {k}", "question": f"q{k}?", "why": "w"} for k in "xyz"
                ],
            }
        ),
    )
    t2 = b_eng.next_task("redcap", session="b")
    t3 = a_eng.next_task("redcap", session="a")
    assert t2 is not None and t3 is not None and t2.node_id != t3.node_id
    b_eng.call_tool("redcap", t2.task_id, "doc_read", {"id": "R1-2411004"})
    a_eng.call_tool("redcap", t3.task_id, "doc_read", {"id": "R1-2408001"})
    Book(SqliteStore(tmp_path / "b.db"), "redcap").verify()
    st = fold("redcap", SqliteStore(tmp_path / "b.db").read("redcap"))
    assert {n for n, x in st.nodes.items() if x.state is S.running} == {t2.node_id, t3.node_id}
    # a restarts: its own task went with it, b's keeps running
    a_again = Engine(SqliteStore(tmp_path / "b.db"), cfg, tools=FakeTools(), clock=clock, name="a")
    a_again.open_run("redcap", "restarted")
    running = a_again.status("redcap").running
    assert running == {t2.node_id: "b"}
    b_eng.call_tool("redcap", t2.task_id, "doc_read", {"id": "R1-2409002"})  # b never noticed


# ---- time ---------------------------------------------------------------------------------------


def test_a_task_that_runs_over_midnight_is_charged_and_released() -> None:
    store = MemoryStore()
    clock = FixedClock()
    clock.advance(hours=14, minutes=55)  # 23:55
    cfg = EngineConfig(lease_seconds=3600)
    e = Engine(store, cfg, tools=FakeTools(), clock=clock)
    e.start("redcap", "Lower UE power in RedCap paging", GOAL)
    a = e.next_task("redcap")
    assert a is not None
    clock.advance(minutes=10)  # 00:05 the next day
    e.call_tool("redcap", a.task_id, "doc_read", {"id": "R1-2411004"})
    e.submit_result(
        "redcap",
        TaskResult.model_validate(
            {"task_id": a.task_id, "status": "done", "summary": "s", "reason": "r"}
        ),
    )
    e.end_run("redcap")
    st = e.book("redcap").state
    rules(st, cfg, store, settled=True)
    assert sum(s.usd_micros for s in st.spent_by_day.values()) > 0


def test_starting_a_book_twice_is_refused() -> None:
    e = Engine(MemoryStore(), clock=FixedClock())
    e.start("redcap", "Lower UE power in RedCap paging", GOAL)
    with pytest.raises(EngineError):
        e.start("redcap", "Again", GOAL)


# ---- push mode, many workers ------------------------------------------------------------------


@pytest.mark.parametrize("seed", range(60))
def test_random_replies_with_parallel_workers_keep_the_rules(seed: int) -> None:
    from test_invariants import RandomModel

    r = random.Random(seed)
    cfg = EngineConfig(
        max_children=r.randint(1, 3),
        max_open_nodes=r.randint(3, 12),
        max_parallel=r.randint(2, 6),
        max_parallel_tools=r.randint(1, 4),
        daily_cap=Cost(tokens=10**8, usd_micros=r.choice([700_000, 3_000_000]), tool_calls=200),
    )
    store, clock = MemoryStore(), FixedClock()
    e = Engine(store, cfg, tools=SlowTools(), model=RandomModel(seed), clock=clock)
    e.start("redcap", "Lower UE power in RedCap paging", GOAL, watch_terms=["paging"])
    for day in range(2):
        e.tick("redcap", f"day {day + 1}", max_nodes=8)
        rules(e.book("redcap").state, cfg, store, settled=True)
        e.signal(
            "redcap",
            Signal(
                signal_id=f"s{day}",
                source="tdoc",
                doc_id=f"R1-9{day}",
                title="paging power",
                published="2026-12-02",
            ),
        )
        clock.advance(days=1)
    Book(store, "redcap").verify()


def test_a_nearly_right_report_after_the_budget_is_spent_gets_its_retries() -> None:
    """Seen on a real model: every tool call used, then a report with one wrong field. The node
    failed at once and the whole task was lost. Now the bad report is retried and merged."""
    from research_engine.testing import ScriptedModel, call, finding, report

    reads = [call("doc_read", id="R1-2411004")] * 8
    bad = json.dumps(
        {
            "action": "report",
            "result": {
                "status": "done",
                "summary": "s",
                "reason": "r",
                "findings": [{"id": "f1", "text": "x"}],
            },
        }
    )
    good = report(findings=[finding("LP-WUS sub-grouping is FFS", "R1-2411004")])
    model = ScriptedModel({"": [*reads, bad, good]})
    e = Engine(MemoryStore(), tools=FakeTools(), model=model, clock=FixedClock())
    e.start("redcap", "Lower UE power in RedCap paging", GOAL)
    out = e.run_node("redcap", "redcap")
    assert out is not None and out.state is S.merged and out.findings == ["f1"], out
    assert "fix the report and send it now" in model.prompts[-1]


def test_a_thread_may_cite_the_sources_behind_the_books_findings() -> None:
    """Seen on a real model: a thread cited the paper behind its parent's finding by its id.
    That paper was fetched and verified by the book, so it may be cited; one never verified
    still may not."""
    e = Engine(MemoryStore(), tools=FakeTools(), clock=FixedClock())
    e.start("redcap", "Lower UE power in RedCap paging", GOAL)
    a = e.next_task("redcap")
    assert a is not None
    e.call_tool("redcap", a.task_id, "doc_read", {"id": "R1-2411004"})

    def result(task: str, cite: str, proposals: int = 0) -> TaskResult:
        return TaskResult.model_validate(
            {
                "task_id": task,
                "status": "done",
                "summary": "s",
                "reason": "r",
                "findings": [{"claim": f"claim {cite}", "cites": [cite], "confidence": "med"}],
                "proposals": [
                    {"title": f"paging idea {k}", "question": f"q{k}?", "why": "w"}
                    for k in range(proposals)
                ],
            }
        )

    e.submit_result("redcap", result(a.task_id, "R1-2411004", proposals=2))
    t = e.next_task("redcap")
    assert t is not None
    assert e.submit_result("redcap", result(t.task_id, "R1-2411004")).state is S.merged
    u = e.next_task("redcap")
    assert u is not None
    assert e.submit_result("redcap", result(u.task_id, "R1-2408001")).state is S.failed
