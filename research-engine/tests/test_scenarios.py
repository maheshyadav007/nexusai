"""Scenarios: whole runs through the engine with a scripted model and fake 3GPP tools.

Each one checks what a real run must get right: the tree's shape, what was written to the book
and in what order, what the model was shown, and what was spent.
"""

import pytest

from research_engine.book import Book
from research_engine.config import EngineConfig
from research_engine.contracts import Cost, NodeState, Signal, TaskResult
from research_engine.engine import Engine, EngineError
from research_engine.store import MemoryStore
from research_engine.testing import (
    FakeTools,
    FixedClock,
    ScriptedModel,
    call,
    finding,
    proposal,
    ratings,
    report,
)

S = NodeState
GOAL = "Find patentable ways to cut RedCap UE power while waiting for paging."
PLAN = report(
    summary="Three directions.",
    proposals=[
        proposal("Wake-up signal sequence design", "Can the LP-WUS sequence carry a sub-group id?"),
        proposal(
            "Reuse NTN timing tricks", "Can NTN DRX timing cut paging wake-ups on the ground?"
        ),
        proposal("Prior-art sweep", "Which patents are closest to grouped wake-up signals?"),
    ],
    ratings=ratings(0.7, 0.8, 0.7, 0.7),
)


def engine(
    script: dict, cfg: EngineConfig | None = None, **kw
) -> tuple[Engine, ScriptedModel, FakeTools]:  # type: ignore[type-arg]
    model, tools = ScriptedModel(script), FakeTools(**kw)
    e = Engine(MemoryStore(), cfg, tools=tools, model=model, clock=FixedClock())
    e.start("redcap", "Lower UE power in RedCap paging", GOAL, watch_terms=["LP-WUS"])
    return e, model, tools


def goal_of(prompt: str) -> str:
    """The goal line of a prompt: other sections now name other directions too."""
    return prompt.split("## Goal\n", 1)[1].split("\n", 1)[0] if "## Goal\n" in prompt else ""


def kinds(e: Engine) -> list[str]:
    return [x.event.kind for x in e.store.read("redcap")]


def node_by_title(e: Engine, title: str) -> str:
    return next(n.id for n in e.book("redcap").state.nodes.values() if n.title.startswith(title))


HAPPY = {
    "RedCap UE power": [PLAN],
    "LP-WUS sequence carry": [
        call("outcomes", meeting="RAN1#118"),
        call("doc_search", query="LP-WUS sub-grouping"),
        call("doc_read", id="R1-2409002"),
        report(
            summary="Sub-grouping is FFS; nobody uses cyclic shifts.",
            findings=[
                finding("Sub-grouping is FFS after RAN1#118.", "RAN1-118-report", kind="gap"),
                finding(
                    "No proposal uses cyclic shifts for sub-grouping.", "R1-2409002", kind="gap"
                ),
            ],
            proposals=[
                proposal(
                    "Cyclic-shift sub-group id",
                    "Is a cyclic-shift sub-group id detectable at -6 dB?",
                )
            ],
            ratings=ratings(0.86, 0.8, 0.7, 0.88),
        ),
    ],
    "NTN DRX timing": [
        call("doc_read", id="R2-2410005"),
        report(
            status="blocked",
            summary="NTN timing needs ephemeris.",
            blockers=[
                {
                    "what_fails": "NTN timing reuse",
                    "because": "It relies on satellite ephemeris; nothing like it on the ground.",
                    "cites": ["R2-2410005"],
                    "try_domains": ["radar", "astrology"],
                }
            ],
            reason="No ground equivalent.",
        ),
    ],
    "closest to grouped": [
        call("prior_art", query="wake-up signal grouping"),
        report(
            findings=[finding("A 2024 patent groups by frequency offset.", "US-2024-0001")],
            ratings=ratings(0.6, 0.7, 0.8, 0.5),
        ),
    ],
    "cyclic-shift sub-group id detectable": [
        call("doc_read", id="R1-2409003"),
        report(
            findings=[finding("LP-WUS works at -6 dB in idle mode.", "R1-2409003")],
            ratings=ratings(0.9, 0.85, 0.8, 0.9),
        ),
    ],
    "radar solve": [
        call("prior_art", query="duty-cycled receiver"),
        report(
            findings=[finding("Radar receivers duty-cycle to save power.", "US-2023-0002")],
            ratings=ratings(0.7, 0.5, 0.6, 0.6),
        ),
    ],
}


def fresh_happy() -> dict:  # type: ignore[type-arg]
    return {k: list(v) for k, v in HAPPY.items()}


# ---- 1. the happy path ------------------------------------------------------------------------


def test_happy_path_builds_the_tree_the_book_and_the_spend() -> None:
    e, model, tools = engine(fresh_happy())
    outs = e.tick("redcap", "daily run")
    st = e.book("redcap").state

    shape = {
        n.title: (n.kind, n.state.value, st.nodes[n.parent_id].title if n.parent_id else None)
        for n in st.nodes.values()
    }
    assert shape == {
        "Lower UE power in RedCap paging": ("root", "merged", None),
        "Wake-up signal sequence design": ("thread", "merged", "Lower UE power in RedCap paging"),
        "Reuse NTN timing tricks": ("thread", "blocked", "Lower UE power in RedCap paging"),
        "Prior-art sweep": ("thread", "merged", "Lower UE power in RedCap paging"),
        "Cyclic-shift sub-group id": ("probe", "merged", "Wake-up signal sequence design"),
        "NTN timing reuse via radar": ("probe", "merged", "Reuse NTN timing tricks"),
    }
    assert sorted(o.state.value for o in outs) == ["blocked"] + ["merged"] * 5
    # The best work goes first: the promising probe runs before the other threads.
    order = [st.nodes[o.node_id].title for o in outs]
    assert order.index("Cyclic-shift sub-group id") < order.index("Reuse NTN timing tricks")
    assert len(st.findings) == 5 and len(st.blockers) == 1
    # Only listed domains become cross-domain threads: "astrology" is not one.
    assert not any("astrology" in n.title for n in st.nodes.values())
    # The best probe outranks its thread.
    probe = node_by_title(e, "Cyclic-shift")
    assert st.nodes[probe].score == pytest.approx((0.9 + 0.85 + 0.8 + 0.9 + 1 / 3) / 5, abs=1e-3)
    # Spend: 6 tasks of model replies + tool calls, all inside today's cap, nothing left reserved.
    assert st.reserved == Cost()
    assert st.spent.tool_calls == 7 and st.spent.usd_micros == 13 * 20_000 + 7 * 5_000
    # One run, opened and closed, with an engine summary.
    assert len(st.runs) == 1 and st.runs[0].ended_seq is not None
    assert st.runs[0].summary.startswith("daily run: 5 merged, 1 blocked")
    e.book("redcap").verify()


def test_happy_path_ledger_reads_in_order() -> None:
    e, _, _ = engine(fresh_happy())
    e.tick("redcap")
    k = kinds(e)
    assert k[:2] == ["root.started", "run.started"]
    assert k[-1] == "run.ended"
    # Every task: reserve → running → assign … → settle.
    first = k.index("task.assigned")
    assert k[first - 2 : first] == ["budget.reserved", "node.moved"]
    assert k.count("task.assigned") == k.count("budget.settled") == k.count("budget.reserved") == 6


def test_what_each_node_was_shown() -> None:
    e, model, _ = engine(fresh_happy())
    e.tick("redcap")
    probe_prompt = next(
        p
        for p in model.prompts
        if "cyclic-shift sub-group id detectable" in p.split("## Goal\n")[1][:200]
    )
    # The probe sees the parent's findings with ids and cites, and the siblings by title only.
    assert "[f2] No proposal uses cyclic shifts for sub-grouping. [R1-2409002]" in probe_prompt
    assert "## Research idea\n" + GOAL in probe_prompt
    # A later node sees the blocked thread as already tried.
    radar_prompt = next(p for p in model.prompts if "Can radar solve" in p)
    assert "- Reuse NTN timing tricks (blocked: Blocked: No ground equivalent.)" in radar_prompt


# ---- 2. tree rules through the engine -----------------------------------------------------------


def test_a_probe_proposal_becomes_a_sibling_thread_under_the_root() -> None:
    script = fresh_happy()
    script["cyclic-shift sub-group id detectable"] = [
        call("doc_read", id="R1-2409003"),
        report(
            findings=[finding("Works at -6 dB.", "R1-2409003")],
            proposals=[
                proposal("Sub-group id in PEI bits", "Can PEI bits carry the sub-group id instead?")
            ],
        ),
    ]
    e, _, _ = engine(script)
    e.tick("redcap")
    st = e.book("redcap").state
    nid = node_by_title(e, "Sub-group id in PEI")
    assert st.nodes[nid].kind == "thread" and st.nodes[nid].parent_id == "redcap"


def test_a_duplicate_proposal_is_rejected_and_then_shown_as_tried() -> None:
    script = fresh_happy()
    script["LP-WUS sequence carry"][-1] = report(
        findings=[finding("Sub-grouping is FFS.", "RAN1-118-report")],
        proposals=[
            proposal(
                "Reuse NTN timing tricks", "Can NTN DRX timing cut paging wake-ups on the ground?"
            )
        ],
    )
    e, model, _ = engine(script)
    e.tick("redcap")
    st = e.book("redcap").state
    rejected = [n for n in st.nodes.values() if n.state is S.rejected]
    assert len(rejected) == 1 and "Too close to" in rejected[0].last_reason
    later = model.prompts[-1]
    assert "- Reuse NTN timing tricks (rejected: Too close to" in later


# ---- 3. checks on what comes back ---------------------------------------------------------------


def test_an_unverified_cite_fails_the_node_and_keeps_nothing() -> None:
    script = fresh_happy()
    script["closest to grouped"] = [
        call("doc_search", query="wake-up power"),  # lists ids, fetches nothing
        report(findings=[finding("WUS saves 30%.", "R1-2408001")], ratings=ratings()),
    ]
    e, _, _ = engine(script)
    e.tick("redcap")
    st = e.book("redcap").state
    sweep = st.nodes[node_by_title(e, "Prior-art sweep")]
    assert sweep.state is S.failed
    assert (
        sweep.last_reason
        == "Unverified cite: R1-2408001 was never fetched by this node. Nothing was kept."
    )
    assert sweep.finding_ids == []


def test_bad_replies_are_explained_then_the_node_fails() -> None:
    script = fresh_happy()
    script["closest to grouped"] = [
        "Sure, let me look.",
        "{'action': 'report'}",
        '{"action":"dance"}',
    ]
    e, model, _ = engine(script)
    e.tick("redcap")
    sweep = e.book("redcap").state.nodes[node_by_title(e, "Prior-art sweep")]
    assert sweep.state is S.failed
    assert (
        sweep.last_reason
        == 'Reply could not be used: action must be "call_tool", "call_tools", "report" or "ask_parent".'
    )
    shown = [p for p in model.prompts if "closest to grouped" in goal_of(p)][-1]
    assert "- Your last reply was not usable: No JSON object found." in shown
    assert "- Your last reply was not usable: The JSON is not valid:" in shown


def test_a_tool_error_is_passed_back_as_is_and_the_node_recovers() -> None:
    script = fresh_happy()
    script["closest to grouped"] = [
        call("doc_read", id="R1-9999999"),
        call("prior_art", query="wake-up signal grouping"),
        report(
            findings=[finding("A patent groups by frequency offset.", "US-2024-0001")],
            ratings=ratings(),
        ),
    ]
    e, model, _ = engine(script)
    e.tick("redcap")
    shown = [p for p in model.prompts if "closest to grouped" in goal_of(p)][1]
    assert "→ ERROR: No document 'R1-9999999'." in shown
    assert e.book("redcap").state.nodes[node_by_title(e, "Prior-art sweep")].state is S.merged


def test_an_unknown_tool_is_refused_with_the_list() -> None:
    script = fresh_happy()
    script["closest to grouped"] = [
        '{"action":"call_tool","tool":"google","args":{"q":"x"}}',
        call("prior_art", query="wake-up signal grouping"),
        report(findings=[finding("Close patent.", "US-2024-0001")]),
    ]
    e, model, tools = engine(script)
    e.tick("redcap")
    shown = [p for p in model.prompts if "closest to grouped" in goal_of(p)][1]
    assert (
        "Unknown tool 'google'. Tools you can use: doc_search, doc_read, outcomes, prior_art."
        in shown
    )
    assert ("google", {"q": "x"}) not in tools.calls


def test_the_step_limit_stops_tool_calls_then_fails_a_node_that_wont_report() -> None:
    cfg = EngineConfig(
        node_budget={"max_cost": {"usd_micros": 600_000, "tool_calls": 8}, "max_steps": 2}
    )  # type: ignore[arg-type]
    script = fresh_happy()
    script["closest to grouped"] = [call("doc_search", query=f"q{i}") for i in range(6)]
    e, model, tools = engine(script, cfg)
    e.tick("redcap")
    sweep = e.book("redcap").state.nodes[node_by_title(e, "Prior-art sweep")]
    assert (
        sweep.state is S.failed and sweep.last_reason == "Used every tool call and did not report."
    )
    ran = [
        a for n, a in tools.calls if n == "doc_search" and str(a.get("query", "")).startswith("q")
    ]
    assert len(ran) == 2  # the real tool ran twice only
    assert "No tool calls left (2 used). Report now." in model.prompts[-1]


def test_asking_the_parent_gets_an_answer_and_the_task_goes_on() -> None:
    script = fresh_happy()
    script["closest to grouped"].insert(0, '{"action":"ask_parent","question":"Which release?"}')
    e, model, _ = engine(script)
    e.tick("redcap")
    assert (
        "- You asked: Which release?\n  Answer: decide yourself"
        in [p for p in model.prompts if "closest to grouped" in goal_of(p)][1]
    )
    assert e.book("redcap").state.nodes[node_by_title(e, "Prior-art sweep")].state is S.merged


def test_idea_text_never_goes_to_an_external_tool() -> None:
    script = fresh_happy()
    script["closest to grouped"] = [
        call("prior_art", query=GOAL),
        call("prior_art", query="wake-up signal grouping"),
        report(findings=[finding("Close patent.", "US-2024-0001")]),
    ]
    e, model, tools = engine(script, prior_art_external=True)
    e.tick("redcap")
    assert ("prior_art", {"query": GOAL}) not in tools.calls
    assert ("prior_art", {"query": "wake-up signal grouping"}) in tools.calls
    shown = [p for p in model.prompts if "closest to grouped" in goal_of(p)][1]
    assert "sends its arguments outside the company, and these contain the idea" in shown


# ---- 4. budget, days and signals ----------------------------------------------------------------


def test_out_of_budget_waits_and_goes_first_the_next_day() -> None:
    cap = Cost(tokens=10**9, usd_micros=750_000, tool_calls=400)
    e, _, _ = engine(fresh_happy(), EngineConfig(daily_cap=cap))
    e.tick("redcap", "day 1")
    st = e.book("redcap").state
    waiting = [n.id for n in st.nodes.values() if n.state is S.waiting]
    assert waiting, "something should have run out of budget"
    assert "budget.refused" in kinds(e)
    assert st.runs[0].ended_seq is not None

    e.clock.advance(days=1)  # type: ignore[attr-defined]
    outs = e.tick("redcap", "day 2")
    assert outs[0].node_id == waiting[0]
    assert all(n.state is not S.waiting for n in e.book("redcap").state.nodes.values())


def test_a_signal_marks_matching_work_stale_and_it_reruns_first_knowing_why() -> None:
    script = fresh_happy()
    e, model, _ = engine(script)
    e.tick("redcap")
    thread = node_by_title(e, "Wake-up signal")
    sig = Signal(
        signal_id="s1",
        source="tdoc",
        doc_id="R1-2411777",
        title="LP-WUS sub-group id by cyclic shift",
        published="2026-12-02",
        terms=["LP-WUS"],
    )
    matched = e.signal("redcap", sig)
    assert thread in matched
    assert e.book("redcap").state.nodes[thread].state is S.stale

    script["LP-WUS sequence carry"] = [
        report(findings=[finding("Still a gap.", "f2")], ratings=ratings())
    ]
    script["cyclic-shift sub-group id detectable"] = [
        report(findings=[finding("Still detectable.", "f5")])
    ]
    outs = e.tick("redcap", "signal")
    assert outs[0].node_id in matched
    rerun = [p for p in model.prompts if "LP-WUS sequence carry" in goal_of(p)][-1]
    assert (
        "## New since the last run\n- R1-2411777: LP-WUS sub-group id by cyclic shift (2026-12-02)"
        in rerun
    )


def test_a_signal_twice_changes_nothing_more() -> None:
    e, _, _ = engine(fresh_happy())
    e.tick("redcap")
    sig = Signal(
        signal_id="s1", source="tdoc", doc_id="R1-1", title="LP-WUS news", published="2026-12-02"
    )
    e.signal("redcap", sig)
    from research_engine.book import LedgerError

    with pytest.raises(LedgerError, match="already received"):
        e.signal("redcap", sig)


# ---- 5. the pull driver -------------------------------------------------------------------------


def test_pull_driver_gives_the_same_book_as_push() -> None:
    push, _, _ = engine(fresh_happy())
    push.tick("redcap", "daily run")

    script = fresh_happy()
    tools = FakeTools()
    pull = Engine(MemoryStore(), tools=tools, clock=FixedClock())
    pull.start("redcap", "Lower UE power in RedCap paging", GOAL, watch_terms=["LP-WUS"])
    from research_engine.parse import parse

    driver = ScriptedModel(script)
    while (task := pull.next_task("redcap", "daily run")) is not None:
        # An outside agent: its own model, the engine's tools through call_tool.
        steps = ""
        while True:
            reply = driver.complete(task.prompt + steps).text
            d = parse(reply, task.tools, task.task_id).decision
            if d.action == "report":
                pull.submit_result("redcap", d.result, Cost(tokens=1000, usd_micros=20_000))
                break
            r = pull.call_tool("redcap", task.task_id, d.tool, d.args)
            steps += f"\n{r.content}"
    pull.end_run("redcap")

    a, b = push.book("redcap").state, pull.book("redcap").state
    assert {n.title: n.state for n in a.nodes.values()} == {
        n.title: n.state for n in b.nodes.values()
    }
    assert [f.claim for _, f in a.findings.values()] == [f.claim for _, f in b.findings.values()]


def test_pull_driver_refuses_out_of_order_calls() -> None:
    e = Engine(MemoryStore(), tools=FakeTools(), clock=FixedClock())
    e.start("redcap", "Lower UE power in RedCap paging", GOAL)
    task = e.next_task("redcap")
    assert task is not None and task.kind == "plan" and task.prompt
    # One slot (max_parallel=1) and it is taken: no second task, and the reason is in status.
    assert e.next_task("redcap") is None
    assert e.status("redcap").free_slots == 0
    with pytest.raises(EngineError, match="unknown task"):
        e.submit_result(
            "redcap", TaskResult(task_id="task-999", status="done", summary="s", reason="r")
        )
    e.submit_result(
        "redcap", TaskResult(task_id=task.task_id, status="done", summary="s", reason="r")
    )
    with pytest.raises(EngineError, match="is over"):
        e.submit_result(
            "redcap", TaskResult(task_id=task.task_id, status="done", summary="s", reason="r")
        )


def test_a_harness_can_record_its_own_tool_calls() -> None:
    from research_engine.contracts import ToolResult, ToolSpec

    class OwnTools:
        def list(self) -> list[ToolSpec]:
            return [
                ToolSpec(name="internal-3gpp.get_tdoc", role="doc_read", description="Read a tdoc.")
            ]

        def call(self, name, args):  # type: ignore[no-untyped-def]
            raise AssertionError("the harness calls its own tools")

    e = Engine(MemoryStore(), tools=OwnTools(), clock=FixedClock())
    e.start("redcap", "Lower UE power in RedCap paging", GOAL)
    t = e.next_task("redcap")
    assert t is not None
    e.record_tool(
        "redcap",
        t.task_id,
        "internal-3gpp.get_tdoc",
        {"id": "R1-1"},
        ToolResult(ok=True, content="...", source_ids=["R1-1"]),
    )
    out = e.submit_result(
        "redcap",
        TaskResult(
            task_id=t.task_id,
            status="done",
            summary="s",
            reason="r",
            findings=[{"claim": "c", "cites": ["R1-1"], "confidence": "low"}],
        ),  # type: ignore[list-item]
    )
    assert out.state is S.merged and out.findings == ["f1"]


# ---- 6. replay ----------------------------------------------------------------------------------


def test_the_whole_run_replays_from_the_store() -> None:
    e, _, _ = engine(fresh_happy())
    e.tick("redcap")
    again = Book(e.store, "redcap")
    assert again.state.last_hash == e.book("redcap").state.last_hash
    for seq in range(1, again.state.last_seq + 1, 7):
        again.state_at(seq)  # every prefix folds cleanly
