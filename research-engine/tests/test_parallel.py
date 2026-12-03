"""Parallel work: several workers on one book, several tool calls in one turn, leases.

Every rule of the single-worker engine must still hold when work overlaps.
"""

import threading
import time
from typing import Any

import pytest

from research_engine.book import Book
from research_engine.config import EngineConfig
from research_engine.contracts import (
    CallTools,
    Cost,
    NodeProposed,
    NodeState,
    TaskResult,
    ToolCallSpec,
    ToolResult,
    ToolSpec,
)
from research_engine.engine import Engine, EngineError
from research_engine.parse import parse
from research_engine.store import MemoryStore, SqliteStore
from research_engine.testing import FakeTools, FixedClock, ScriptedModel, finding, report
from test_scenarios import GOAL, fresh_happy

S = NodeState
THREE = [
    {
        "title": "Wake-up signal sequence design",
        "question": "Can the LP-WUS sequence carry a sub-group id?",
        "why": "w",
    },
    {
        "title": "Reuse NTN timing tricks",
        "question": "Can NTN DRX timing cut paging wake-ups?",
        "why": "w",
    },
    {
        "title": "Prior-art sweep",
        "question": "Which patents are closest to grouped wake-up signals?",
        "why": "w",
    },
]


def planned(cfg: EngineConfig, clock: FixedClock | None = None) -> Engine:
    """A book whose root has planned three threads, ready to work on."""
    e = Engine(MemoryStore(), cfg, tools=FakeTools(), clock=clock or FixedClock())
    e.start("redcap", "Lower UE power in RedCap paging", GOAL)
    t = e.next_task("redcap", session="planner")
    assert t is not None and t.kind == "plan"
    e.submit_result(
        "redcap",
        TaskResult(task_id=t.task_id, status="done", summary="s", reason="r", proposals=THREE),
    )  # type: ignore[arg-type]
    return e


# ---- safe concurrent writes ------------------------------------------------------------------


@pytest.mark.parametrize("make", [MemoryStore, lambda: SqliteStore(":memory:")])
def test_many_threads_writing_one_book_lose_nothing(make) -> None:  # type: ignore[no-untyped-def]
    store = make()
    book = Book.start(store, "redcap", "t", "g", clock=FixedClock())
    errors: list[Exception] = []

    def writer(w: int) -> None:
        try:
            for i in range(25):
                book.append(
                    NodeProposed(
                        node_kind="thread",
                        parent_id="redcap",
                        title=f"w{w} {i}",
                        question="q",
                        why="w",
                    ),
                    node_id=f"t{w}x{i}",
                )
        except Exception as e:  # pragma: no cover - would fail the test below
            errors.append(e)

    threads = [threading.Thread(target=writer, args=(w,)) for w in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
    entries = store.read("redcap")
    assert [e.seq for e in entries] == list(range(1, 202))
    Book(store, "redcap").verify()  # the hash chain is unbroken


# ---- several workers on one book -------------------------------------------------------------


def test_three_workers_get_three_different_tasks_and_a_fourth_waits() -> None:
    e = planned(EngineConfig(max_parallel=3))
    tasks = [e.next_task("redcap", session=f"w{i}") for i in range(3)]
    assert all(tasks) and len({t.node_id for t in tasks if t}) == 3
    assert e.next_task("redcap", session="w4") is None
    st = e.status("redcap")
    assert st.free_slots == 0 and set(st.running.values()) == {"w0", "w1", "w2"}
    # Who works on what is in the book.
    nodes = e.book("redcap").state.nodes
    assert {nodes[t.node_id].session for t in tasks if t} == {"w0", "w1", "w2"}


def test_a_result_frees_a_slot_and_says_how_many_are_ready() -> None:
    e = planned(EngineConfig(max_parallel=2))
    a = e.next_task("redcap", session="w1")
    b = e.next_task("redcap", session="w2")
    assert a and b and e.next_task("redcap", session="w3") is None
    out = e.submit_result(
        "redcap", TaskResult(task_id=a.task_id, status="done", summary="s", reason="r")
    )
    assert out.ready == 1  # the third thread is still waiting to be claimed
    c = e.next_task("redcap", session="w3")
    assert c is not None and c.node_id not in (a.node_id, b.node_id)


def test_workers_can_ask_for_kinds_of_task() -> None:
    e = planned(EngineConfig(max_parallel=3))
    assert e.next_task("redcap", session="prober", kinds=["probe"]) is None  # only threads exist
    t = e.next_task("redcap", session="explorer", kinds=["explore"])
    assert t is not None and t.kind == "explore"


def test_budget_caps_how_many_run_at_once() -> None:
    cap = Cost(tokens=10**9, usd_micros=1_300_000, tool_calls=400)  # two reservations of $0.60
    e = planned(EngineConfig(max_parallel=3, daily_cap=cap))
    got = [e.next_task("redcap", session=f"w{i}") for i in range(3)]
    assert sum(1 for t in got if t) == 2
    waiting = [n for n in e.book("redcap").state.nodes.values() if n.state is S.waiting]
    assert len(waiting) == 1 and "budget" in waiting[0].last_reason


# ---- leases ------------------------------------------------------------------------------------


def test_a_silent_worker_loses_its_task_and_it_runs_again() -> None:
    clock = FixedClock()
    e = planned(EngineConfig(lease_seconds=600), clock)
    t = e.next_task("redcap", session="w1")
    assert t is not None
    clock.advance(minutes=11)
    again = e.next_task("redcap", session="w2")  # touching the book hands the task back
    st = e.book("redcap").state
    handed_back = [
        x
        for x in e.store.read("redcap")
        if x.event.kind == "node.moved" and "went silent" in x.event.reason  # type: ignore[union-attr]
    ]
    assert [x.node_id for x in handed_back] == [t.node_id]
    assert "(w1)" in handed_back[0].event.reason  # type: ignore[union-attr]
    # Waiting work goes first, so the new worker takes the very same node, with a fresh budget.
    assert again is not None and again.node_id == t.node_id and again.task_id != t.task_id
    assert st.nodes[t.node_id].session == "w2"
    settled = [
        x
        for x in e.store.read("redcap")
        if x.event.kind == "budget.settled" and x.node_id == t.node_id
    ]
    assert len(settled) == 1  # the silent worker's reservation was released before the new one
    with pytest.raises(EngineError, match="is over|was replaced"):  # the late result is refused
        e.submit_result(
            "redcap", TaskResult(task_id=t.task_id, status="done", summary="s", reason="r")
        )


def test_working_keeps_the_lease_alive() -> None:
    clock = FixedClock()
    e = planned(EngineConfig(lease_seconds=600), clock)
    t = e.next_task("redcap", session="w1")
    assert t is not None
    for _ in range(3):
        clock.advance(minutes=8)
        e.call_tool("redcap", t.task_id, "doc_read", {"id": "R1-2409002"})
    assert e.book("redcap").state.nodes[t.node_id].state is S.running  # 24 minutes, still alive
    out = e.submit_result(
        "redcap",
        TaskResult(
            task_id=t.task_id,
            status="done",
            summary="s",
            reason="r",
            findings=[{"claim": "c", "cites": ["R1-2409002"], "confidence": "low"}],
        ),  # type: ignore[list-item]
    )
    assert out.state is S.merged


# ---- several tool calls in one turn ----------------------------------------------------------


class SlowTools(FakeTools):
    """FakeTools that take a moment and remember how many calls overlapped."""

    def __init__(self) -> None:
        super().__init__()
        self.now = 0
        self.most = 0
        self._lock = threading.Lock()

    def call(self, name: str, args: dict[str, Any]) -> ToolResult:
        with self._lock:
            self.now += 1
            self.most = max(self.most, self.now)
        time.sleep(0.05)
        try:
            return super().call(name, args)
        finally:
            with self._lock:
                self.now -= 1


def test_a_batch_of_tool_calls_runs_at_once_and_each_is_recorded() -> None:
    tools = SlowTools()
    e = Engine(MemoryStore(), EngineConfig(max_parallel_tools=3), tools=tools, clock=FixedClock())
    e.start("redcap", "Lower UE power in RedCap paging", GOAL)
    t = e.next_task("redcap")
    assert t is not None and t.parallel_tools == 3
    ids = ["R1-2408001", "R1-2409002", "R1-2409003"]
    results = e.call_tools(
        "redcap", t.task_id, [ToolCallSpec(tool="doc_read", args={"id": i}) for i in ids]
    )
    assert tools.most == 3  # they really overlapped
    assert [r.source_ids for r in results] == [[i] for i in ids]  # in the order asked
    assert set(ids) <= e.book("redcap").state.nodes["redcap"].sources  # all citable


def test_a_batch_beyond_the_limit_or_the_steps_is_partly_refused() -> None:
    cfg = EngineConfig(
        max_parallel_tools=2,
        node_budget={"max_cost": {"usd_micros": 600_000, "tool_calls": 20}, "max_steps": 5},
    )  # type: ignore[arg-type]
    e = Engine(MemoryStore(), cfg, tools=FakeTools(), clock=FixedClock())
    e.start("redcap", "Lower UE power in RedCap paging", GOAL)
    t = e.next_task("redcap")
    assert t is not None
    rs = e.call_tools(
        "redcap", t.task_id, [ToolCallSpec(tool="doc_read", args={"id": "R1-2408001"})] * 3
    )
    assert [r.ok for r in rs] == [True, True, False]
    assert rs[2].error == "At most 2 tool calls at once. Make this one in your next turn."
    # 3 calls recorded (the refused one counts too); one more leaves exactly one step.
    e.call_tool("redcap", t.task_id, "doc_search", {"query": "x"})
    rs = e.call_tools(
        "redcap", t.task_id, [ToolCallSpec(tool="doc_search", args={"query": "y"})] * 2
    )
    assert rs[0].ok and rs[1].error == "No tool calls left (5 used). Report now."


def test_the_model_can_batch_tool_calls_in_push_mode() -> None:
    import json

    batch = json.dumps(
        {
            "action": "call_tools",
            "calls": [
                {"tool": "doc_read", "args": {"id": "R1-2408001"}},
                {"tool": "doc_read", "args": {"id": "R1-2409002"}},
            ],
        }
    )
    script = {
        "RedCap UE power": [
            batch,
            report(findings=[finding("Two sources agree.", "R1-2408001", "R1-2409002")]),
        ],
    }
    model = ScriptedModel(script)
    e = Engine(
        MemoryStore(),
        EngineConfig(max_parallel_tools=4),
        tools=FakeTools(),
        model=model,
        clock=FixedClock(),
    )
    e.start("redcap", "Lower UE power in RedCap paging", GOAL)
    outs = e.tick("redcap")
    assert outs[0].state is S.merged and outs[0].findings == ["f1"]
    assert "or call up to 4 tools at once" in model.prompts[0]
    shown = model.prompts[1]
    assert (
        "doc_read" in shown
        and "[sources: R1-2408001]" in shown
        and "[sources: R1-2409002]" in shown
    )


def test_batches_are_parsed_like_single_calls() -> None:
    tools = [ToolSpec(name="doc_read", role="doc_read", description="d")]
    ok = parse(
        '{"action":"call_tools","calls":[{"tool":"doc_read","args":{"id":"a"}},{"tool":"doc_read"}]}',
        tools,
        "t",
    )
    assert isinstance(ok.decision, CallTools) and len(ok.decision.calls) == 2
    bad = parse(
        '{"action":"call_tools","calls":[{"tool":"doc_read"},{"tool":"google"}]}', tools, "t"
    )
    assert bad.error == "Unknown tool 'google'. Tools you can use: doc_read."
    empty = parse('{"action":"call_tools","calls":[]}', tools, "t")
    assert empty.error == "calls: List should have at least 1 item after validation, not 0."


def test_the_batch_form_is_shown_only_to_workers_allowed_to_use_it() -> None:
    from research_engine.prompts import lint

    for n, shown in ((1, False), (3, True)):
        e = Engine(
            MemoryStore(), EngineConfig(max_parallel_tools=n), tools=FakeTools(), clock=FixedClock()
        )
        e.start("redcap", "Lower UE power in RedCap paging", GOAL)
        t = e.next_task("redcap")
        assert t is not None and lint(t.prompt, t) == []
        assert ('"action": "call_tools"' in t.prompt) is shown


# ---- parallel push mode ------------------------------------------------------------------------


def _shape(e: Engine) -> tuple[dict[str, str], set[str]]:
    st = e.book("redcap").state
    nodes = {n.title: n.state.value for n in st.nodes.values() if n.state is not S.rejected}
    return nodes, {f.claim for _, f in st.findings.values()}


def test_parallel_tick_reaches_the_same_research_as_one_worker() -> None:
    def run(parallel: int) -> Engine:
        e = Engine(
            MemoryStore(),
            EngineConfig(max_parallel=parallel),
            tools=FakeTools(),
            model=ScriptedModel(fresh_happy()),
            clock=FixedClock(),
        )
        e.start("redcap", "Lower UE power in RedCap paging", GOAL, watch_terms=["LP-WUS"])
        e.tick("redcap", "daily run")
        return e

    one, three = run(1), run(3)
    assert _shape(three) == _shape(one)
    st = three.book("redcap").state
    assert st.reserved == Cost() and st.open_run is None
    sessions = {
        e.event.session for e in three.store.read("redcap") if e.event.kind == "task.assigned"
    }
    assert len(sessions - {None}) >= 2  # more than one worker really took part
    Book(three.store, "redcap").verify()


def test_parallel_tick_with_random_replies_keeps_every_rule() -> None:
    from test_invariants import RandomModel, check

    for seed in range(15):
        cfg = EngineConfig(max_parallel=3, max_parallel_tools=2)
        store = MemoryStore()
        e = Engine(
            store,
            cfg,
            tools=FakeTools(prior_art_external=True),
            model=RandomModel(seed),
            clock=FixedClock(),
        )
        e.start("redcap", "Lower UE power in RedCap paging", GOAL)
        e.tick("redcap", max_nodes=8)
        check(e.book("redcap").state, cfg, store)
