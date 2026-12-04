"""Cycles: explore until a limit or nothing is left, then one consolidate task ranks the ideas,
merges duplicates and writes a checkpoint. Then a trigger continues, maybe with a steer."""

import json
import re
from typing import Any

import pytest

from research_engine.book import Book, fold
from research_engine.config import CycleLimits, EngineConfig
from research_engine.contracts import (
    CheckpointWritten,
    Cost,
    LedgerEntry,
    NodeState,
    ResultSubmitted,
    Steer,
    TaskAssigned,
    TaskResult,
    ThreadProposal,
    Trigger,
)
from research_engine.engine import Engine, EngineError
from research_engine.store import MemoryStore, SqliteStore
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
CONSOLIDATE = "Rank this cycle"

PLAN = report(
    summary="Three directions.",
    proposals=[
        proposal("Wake-up signal sequence design", "Can the LP-WUS sequence carry a sub-group id?"),
        proposal("Prior-art sweep", "Which patents are closest to grouped wake-up signals?"),
        proposal("Paging early indication timing", "Can PEI timing skip empty paging occasions?"),
    ],
    ratings=ratings(0.7, 0.8, 0.7, 0.7),
)


def section(prompt: str, name: str) -> list[str]:
    if f"## {name}\n" not in prompt:
        return []
    body = prompt.split(f"## {name}\n", 1)[1].split("\n## ", 1)[0]
    return [x for x in body.splitlines() if x.strip()]


def consolidator(directions: list[dict[str, str]] | None = None, reverse: bool = True) -> Any:
    """A consolidate reply built from what the prompt lists: ranks the directions (worst
    first when `reverse`, to prove the order is the consolidator's), merges the first two
    findings and names key findings."""

    def reply(prompt: str) -> str:
        ids = [re.match(r"- (\S+):", x).group(1) for x in section(prompt, "Finished directions")]  # type: ignore[union-attr]
        fids = [re.match(r"\[(\S+)\]", x).group(1) for x in section(prompt, "All findings")]  # type: ignore[union-attr]
        order = list(reversed(ids)) if reverse else ids
        cons: dict[str, Any] = {
            "ranking": [{"node_id": i, "why": f"reason for {i}"} for i in order],
            "duplicates": [{"keep": fids[0], "drop": [fids[1]], "why": "same claim"}]
            if len(fids) >= 2
            else [],
            "key_findings": fids[:2],
        }
        return report(
            summary="This cycle found two usable ideas.",
            proposals=directions or [],
            consolidation=cons,
        )

    return reply


def script(**extra: list[Any]) -> dict[str, list[Any]]:
    s: dict[str, list[Any]] = {
        "RedCap UE power": [PLAN],
        "LP-WUS sequence carry": [
            call("doc_read", id="R1-2409002"),
            report(
                findings=[finding("No proposal uses cyclic shifts.", "R1-2409002", kind="gap")],
                ratings=ratings(0.9, 0.8, 0.7, 0.9),
            ),
        ],
        "closest to grouped": [
            call("prior_art", query="wake-up signal grouping"),
            report(
                findings=[finding("A 2024 patent groups by frequency offset.", "US-2024-0001")],
                ratings=ratings(0.5, 0.6, 0.6, 0.5),
            ),
        ],
        "PEI timing skip": [
            call("doc_read", id="R1-2409003"),
            report(
                findings=[finding("LP-WUS works at -6 dB in idle mode.", "R1-2409003")],
                ratings=ratings(0.6, 0.7, 0.8, 0.6),
            ),
        ],
        CONSOLIDATE: [consolidator()],
    }
    s.update(extra)
    return s


def engine(
    s: dict[str, list[Any]], cfg: EngineConfig | None = None, clock: FixedClock | None = None
) -> tuple[Engine, ScriptedModel]:
    model = ScriptedModel(s)
    cfg = cfg or EngineConfig(consolidate=True, max_open_nodes=20)
    e = Engine(MemoryStore(), cfg, tools=FakeTools(), model=model, clock=clock or FixedClock())
    e.start("redcap", "Lower UE power in RedCap paging", GOAL)
    return e, model


def entries(e: Engine) -> list[LedgerEntry]:
    return e.store.read("redcap")


def by_title(e: Engine, title: str) -> str:
    return next(n.id for n in e.book("redcap").state.nodes.values() if n.title.startswith(title))


# ---- consolidation ------------------------------------------------------------------------------


def test_consolidation_runs_once_after_every_direction_is_done() -> None:
    e, model = engine(script())
    e.tick("redcap")
    st = e.book("redcap").state
    assigned = [x for x in entries(e) if isinstance(x.event, TaskAssigned)]
    kinds = [x.event.assignment.kind for x in assigned]  # type: ignore[union-attr]
    assert kinds[-1] == "consolidate" and kinds.count("consolidate") == 1
    last_research = max(
        x.seq for x in entries(e) if x.node_id in {n.id for n in st.research_nodes()}
    )
    first_consolidate = min(x.seq for x in entries(e) if x.node_id == assigned[-1].node_id)
    assert first_consolidate > last_research  # nothing researched once consolidation began
    assert st.open_run is None  # the cycle closed itself


@pytest.mark.parametrize("width", [2, 3])
def test_with_parallel_workers_consolidation_still_waits_for_all(width: int) -> None:
    e, _ = engine(script(), EngineConfig(consolidate=True, max_parallel=width, max_open_nodes=20))
    e.tick("redcap")
    seen_running: set[str] = set()
    st = fold("redcap", [])
    for x in entries(e):
        from research_engine.book import apply

        apply(st, x)
        running = {n.id for n in st.nodes.values() if n.state is S.running}
        cons = {n for n in running if st.nodes[n].kind == "consolidate"}
        assert not cons or running == cons, f"consolidating beside {running - cons}"
        seen_running |= running
    assert len(st.checkpoints) == 1


def test_the_checkpoint_keeps_the_consolidators_order_and_adds_what_it_left_out() -> None:
    def partial(prompt: str) -> str:
        ids = [re.match(r"- (\S+):", x).group(1) for x in section(prompt, "Finished directions")]  # type: ignore[union-attr]
        worst = ids[-1]  # the prompt lists by score, best first
        return report(
            consolidation={
                "ranking": [
                    {"node_id": worst, "why": "the consolidator likes it"},
                    {"node_id": "t99", "why": "made up"},
                ]
            },
        )

    e, _ = engine(script(**{CONSOLIDATE: [partial]}))
    e.tick("redcap")
    cp = e.book("redcap").state.checkpoints[-1]
    assert cp.by == "consolidator"
    ids = [i.node_id for i in cp.ideas]
    assert ids[0] == cp.ideas[0].node_id and cp.ideas[0].why == "the consolidator likes it"
    assert "t99" not in ids
    rest = cp.ideas[1:]
    assert [i.score for i in rest] == sorted([i.score for i in rest], reverse=True)
    assert all(i.why == "Ranked by the engine's score." for i in rest)
    assert [i.rank for i in cp.ideas] == list(range(1, len(cp.ideas) + 1))


def test_duplicates_are_merged_and_drop_out_of_later_prompts() -> None:
    e, model = engine(
        script(**{CONSOLIDATE: [consolidator([proposal("Network-side paging prediction")])]})
    )
    e.tick("redcap")
    st = e.book("redcap").state
    assert st.merged_into == {"f2": "f1"}
    assert "f2" not in st.live_findings()
    cp = st.checkpoints[-1]
    assert cp.key_findings == ["f1"]  # f2 was merged into f1, so it maps there, once
    e.continue_("redcap", "user")
    nxt = by_title(e, "Network-side paging prediction")
    a = e.start_node("redcap", nxt)
    assert a is not None
    assert "f2" not in {f.id for f in a.context.top_findings}


def test_the_consolidators_directions_queue_for_the_next_cycle() -> None:
    e, _ = engine(
        script(
            **{
                CONSOLIDATE: [
                    consolidator(
                        [
                            proposal(
                                "Network-side paging prediction",
                                "Can the network predict empty paging occasions?",
                            )
                        ]
                    )
                ],
                "network predict empty": [
                    call("doc_read", id="R1-2409003"),
                    report(
                        findings=[finding("Prediction cuts wake-ups.", "R1-2409003")],
                        ratings=ratings(),
                    ),
                ],
            }
        )
    )
    e.tick("redcap")
    st = e.book("redcap").state
    nxt = by_title(e, "Network-side paging prediction")
    assert st.nodes[nxt].state is S.queued and st.nodes[nxt].kind == "thread"
    assert st.nodes[nxt].parent_id == "redcap"
    assert st.checkpoints[-1].directions[0] == nxt
    e.continue_("redcap", "suggested")
    e.tick("redcap")
    st = e.book("redcap").state
    assert st.nodes[nxt].state is S.merged
    assert len(st.checkpoints) == 2 and st.runs[-1].trigger == "suggested"


def test_a_consolidate_task_that_fails_still_leaves_a_checkpoint_ranked_by_score() -> None:
    e, _ = engine(script(**{CONSOLIDATE: []}))  # the model never answers it
    e.tick("redcap")
    st = e.book("redcap").state
    c = next(n for n in st.nodes.values() if n.kind == "consolidate")
    assert c.state is S.failed
    cp = st.checkpoints[-1]
    assert cp.by == "engine"
    scores = [i.score for i in cp.ideas]
    assert scores == sorted(scores, reverse=True) and len(scores) == 3
    assert st.open_run is None


def test_consolidation_off_behaves_as_before() -> None:
    e, _ = engine(script(), EngineConfig(max_open_nodes=20))
    e.tick("redcap")
    st = e.book("redcap").state
    assert not any(n.kind == "consolidate" for n in st.nodes.values())
    assert st.checkpoints == []


def test_a_cycle_with_no_work_has_no_consolidation() -> None:
    e, _ = engine(script())
    e.tick("redcap")
    e.continue_("redcap", "auto")
    e.tick("redcap")  # nothing is ready: the plan's directions were all done
    st = e.book("redcap").state
    assert sum(1 for n in st.nodes.values() if n.kind == "consolidate") == 1
    assert st.open_run is None and len(st.runs) == 2


# ---- cycle limits -------------------------------------------------------------------------------


def test_a_task_limit_stops_exploring_and_leaves_the_rest_queued() -> None:
    cfg = EngineConfig(consolidate=True, max_open_nodes=20, cycle=CycleLimits(tasks=2))
    e, _ = engine(script(), cfg)
    e.tick("redcap")
    st = e.book("redcap").state
    research = [a for a in st.tasks.values() if a.kind != "consolidate" and a.cycle == 1]
    assert len(research) == 2  # the plan and one direction
    c = next(n for n in st.nodes.values() if n.kind == "consolidate")
    assert "handed out its 2 tasks" in c.why
    waiting = [n.id for n in st.research_nodes() if n.state is S.queued]
    assert len(waiting) == 2 and st.checkpoints[-1].directions == waiting
    e.continue_("redcap", "user")
    e.tick("redcap")
    st = e.book("redcap").state
    assert sum(1 for a in st.tasks.values() if a.cycle == 2 and a.kind != "consolidate") == 2


def test_a_time_limit_ends_the_cycle() -> None:
    clock = FixedClock()
    cfg = EngineConfig(consolidate=True, max_open_nodes=20, cycle=CycleLimits(hours=1))
    e, _ = engine(script(), cfg, clock)
    e.open_run("redcap", "a day of research")
    a = e.next_task("redcap")
    assert a is not None and a.kind == "plan"
    e.submit_result(
        "redcap", TaskResult.model_validate({**json.loads(PLAN)["result"], "task_id": a.task_id})
    )
    clock.advance(hours=2)
    nxt = e.next_task("redcap")
    assert nxt is not None and nxt.kind == "consolidate"
    assert e.status("redcap").cycle_over == "the cycle's 1 hours are over"


def test_a_token_limit_ends_the_cycle() -> None:
    cfg = EngineConfig(consolidate=True, max_open_nodes=20, cycle=CycleLimits(tokens=2500))
    e, _ = engine(script(), cfg)  # each reply costs 1000 tokens
    e.tick("redcap")
    st = e.book("redcap").state
    research = [a for a in st.tasks.values() if a.kind != "consolidate"]
    assert len(research) < 4
    assert st.checkpoints and "tokens" in next(
        n.why for n in st.nodes.values() if n.kind == "consolidate"
    )


# ---- the pull driver ----------------------------------------------------------------------------


def test_pull_workers_get_the_consolidate_task_only_when_all_are_done() -> None:
    e, _ = engine(script(), EngineConfig(consolidate=True, max_parallel=3, max_open_nodes=20))
    plan = e.next_task("redcap", session="w1")
    assert plan is not None
    e.submit_result(
        "redcap", TaskResult.model_validate({**json.loads(PLAN)["result"], "task_id": plan.task_id})
    )
    a1, a2, a3 = (e.next_task("redcap", session=f"w{i}") for i in (1, 2, 3))
    assert a1 and a2 and a3 and {a1.kind, a2.kind, a3.kind} == {"explore"}
    assert e.next_task("redcap", session="w4") is None
    for a in (a1, a2):
        e.submit_result(
            "redcap", TaskResult(task_id=a.task_id, status="done", summary="s", reason="r")
        )
        assert e.next_task("redcap", session="w5") is None  # a3 still runs
    assert e.status("redcap").phase == "exploring"
    e.submit_result(
        "redcap", TaskResult(task_id=a3.task_id, status="done", summary="s", reason="r")
    )
    c = e.next_task("redcap", session="w6")
    assert c is not None and c.kind == "consolidate"
    assert e.status("redcap").phase == "consolidating"
    assert e.next_task("redcap", session="w7") is None


def test_workers_that_ask_only_for_research_never_get_the_consolidate_task() -> None:
    e, _ = engine(script())
    plan = e.next_task("redcap")
    assert plan is not None
    e.submit_result(
        "redcap", TaskResult.model_validate({**json.loads(PLAN)["result"], "task_id": plan.task_id})
    )
    while (a := e.next_task("redcap", kinds=["explore"])) is not None:
        e.submit_result(
            "redcap", TaskResult(task_id=a.task_id, status="done", summary="s", reason="r")
        )
    assert e.next_task("redcap", kinds=["explore", "probe"]) is None
    c = e.next_task("redcap", kinds=["consolidate"])
    assert c is not None and c.kind == "consolidate"


# ---- steering -----------------------------------------------------------------------------------


def _planned(cfg: EngineConfig | None = None) -> Engine:
    e, _ = engine(script(), cfg)
    plan = e.next_task("redcap")
    assert plan is not None
    e.submit_result(
        "redcap", TaskResult.model_validate({**json.loads(PLAN)["result"], "task_id": plan.task_id})
    )
    return e


def test_focus_runs_matching_directions_first() -> None:
    e = _planned()
    st = e.book("redcap").state
    last = [n.id for n in st.research_nodes()][-1]
    e.steer("redcap", Steer(focus=["PEI timing"]))
    a = e.next_task("redcap")
    assert a is not None and a.node_id == last


def test_avoid_refuses_matching_proposals_with_the_reason() -> None:
    e = _planned()
    out = e.steer(
        "redcap",
        Steer(
            avoid=["UE-side machine learning"],
            add_directions=[
                ThreadProposal(title="UE-side machine learning wake-up", question="?", why="w"),
            ],
        ),
    )
    assert out.rejected and "avoid 'UE-side machine learning'" in out.reasons[out.rejected[0]]
    a = e.next_task("redcap")
    assert a is not None and a.kind == "explore"
    bad = TaskResult(
        task_id=a.task_id,
        status="done",
        summary="s",
        reason="r",
        proposals=[
            ThreadProposal(title="UE-side machine learning for paging", question="?", why="w")
        ],
    )
    o = e.submit_result("redcap", bad)
    assert o.rejected and not o.admitted


def test_drop_prunes_a_direction_and_everything_under_it() -> None:
    e = _planned()
    st = e.book("redcap").state
    t = [n.id for n in st.research_nodes()][0]
    out = e.steer("redcap", Steer(drop=[t], note="Not this one."))
    assert out.dropped == [t]
    assert e.book("redcap").state.nodes[t].state is S.pruned


def test_dropping_a_running_direction_is_refused_and_writes_nothing() -> None:
    e = _planned()
    a = e.next_task("redcap")
    assert a is not None
    before = e.book("redcap").state.last_seq
    with pytest.raises(EngineError, match="running now"):
        e.steer("redcap", Steer(drop=[a.node_id]))
    assert e.book("redcap").state.last_seq == before


def test_dropping_the_root_or_an_unknown_node_is_refused() -> None:
    e = _planned()
    with pytest.raises(EngineError, match="only directions"):
        e.steer("redcap", Steer(drop=["redcap"]))
    with pytest.raises(EngineError, match="no node"):
        e.steer("redcap", Steer(drop=["t42"]))


def test_added_directions_open_as_threads_under_the_root() -> None:
    e = _planned(EngineConfig(consolidate=True, max_children=4, max_open_nodes=20))
    out = e.steer(
        "redcap",
        Steer(
            add_directions=[
                ThreadProposal(title="Reuse eDRX windows", question="Can eDRX PTW shrink?", why="w")
            ]
        ),
    )
    st = e.book("redcap").state
    (nid,) = out.admitted
    assert st.nodes[nid].parent_id == "redcap" and st.nodes[nid].state is S.queued


def test_the_steer_reaches_every_later_prompt() -> None:
    e = _planned()
    e.steer("redcap", Steer(focus=["eDRX"], avoid=["UE-side ML"], note="Stay within Rel-18."))
    a = e.next_task("redcap")
    assert a is not None
    body = section(a.prompt, "Direction from the person")
    assert body == ["Focus on: eDRX. Stay away from: UE-side ML. Stay within Rel-18."]


def test_weights_change_the_score() -> None:
    def scored(weights: dict[str, float]) -> float:
        e = _planned()
        e.steer("redcap", Steer(weights=weights))
        a = e.next_task("redcap")
        assert a is not None
        e.call_tool("redcap", a.task_id, "doc_read", {"id": "R1-2409002"})
        o = e.submit_result(
            "redcap",
            TaskResult(
                task_id=a.task_id,
                status="done",
                summary="s",
                reason="r",
                ratings={"novelty": 1.0, "fit": 0.0, "feasibility": 0.0, "patentability": 0.0},
            ),
        )
        assert o.score is not None
        return o.score

    assert scored({"novelty": 3.0}) > scored({}) > scored({"novelty": 0.0})


# ---- continuing ---------------------------------------------------------------------------------


def test_continue_records_its_trigger_and_an_open_cycle_just_goes_on() -> None:
    e = _planned()
    st = e.book("redcap").state
    open_id = st.open_run.id  # type: ignore[union-attr]
    assert e.continue_("redcap", "user") == open_id  # still open: it continues
    e.tick("redcap")
    rid = e.continue_("redcap", Trigger(kind="signal", note="RAN1#119 tdocs are out"))
    st = e.book("redcap").state
    assert rid != open_id and st.runs[-1].trigger == "signal"
    assert st.runs[-1].reason == "signal: RAN1#119 tdocs are out"


def test_continue_with_a_steer_records_the_steer_first() -> None:
    e = _planned()
    e.tick("redcap")
    e.continue_("redcap", "user", steer=Steer(note="Look at eDRX now."))
    kinds = [x.event.kind for x in entries(e)][-2:]
    assert kinds == ["steer.given", "run.started"]


# ---- checking a result before it is sent ---------------------------------------------------------


def test_check_result_names_every_problem_a_model_can_fix() -> None:
    e = _planned()
    a = e.next_task("redcap")
    assert a is not None
    r = TaskResult.model_validate(
        {
            "task_id": a.task_id,
            "status": "done",
            "summary": "s",
            "reason": "r",
            "findings": [{"claim": "c", "cites": ["R9-0000"], "confidence": "med"}],
            "prior_art": [{"source": "US-9", "how_differs": "d"}],
            "consolidation": {"ranking": []},
            "ratings": {"novelty": 0.5},
        }
    )
    problems = e.check_result("redcap", r)
    text = " | ".join(problems)
    assert "Unverified cite: R9-0000" in text
    assert "prior_art names US-9" in text
    assert "Only a consolidate task fills consolidation" in text
    assert "ratings is missing fit, feasibility, patentability" in text
    assert e.book("redcap").state.nodes[a.node_id].state is S.running  # checking changes nothing


def test_check_result_on_a_consolidate_task() -> None:
    e = _planned()
    while (a := e.next_task("redcap")) is not None and a.kind != "consolidate":
        e.submit_result(
            "redcap", TaskResult(task_id=a.task_id, status="done", summary="s", reason="r")
        )
    c = a
    assert c is not None and c.kind == "consolidate"
    bad = TaskResult(task_id=c.task_id, status="done", summary="s", reason="r")
    assert e.check_result("redcap", bad) == ["A consolidate task must fill consolidation."]
    wrong = TaskResult.model_validate(
        {
            "task_id": c.task_id,
            "status": "done",
            "summary": "s",
            "reason": "r",
            "consolidation": {"ranking": [{"node_id": "t99", "why": "w"}], "key_findings": ["f99"]},
        }
    )
    text = " | ".join(e.check_result("redcap", wrong))
    assert "ranking names t99" in text and "f99 is not in All findings" in text


def test_a_plan_without_directions_is_named() -> None:
    e, _ = engine(script())
    a = e.next_task("redcap")
    assert a is not None and a.kind == "plan"
    r = TaskResult(task_id=a.task_id, status="done", summary="s", reason="r", ratings={})
    assert "A plan task must propose 1 to 3 directions." in e.check_result("redcap", r)


# ---- every result is in the book ----------------------------------------------------------------


def test_every_result_is_recorded_as_sent_even_one_that_fails() -> None:
    e = _planned()
    a = e.next_task("redcap")
    assert a is not None
    bad = TaskResult.model_validate(
        {
            "task_id": a.task_id,
            "status": "done",
            "summary": "s",
            "reason": "r",
            "findings": [{"claim": "c", "cites": ["R9-0000"], "confidence": "med"}],
        }
    )
    o = e.submit_result("redcap", bad)
    assert o.state is S.failed
    sent = [x.event for x in entries(e) if isinstance(x.event, ResultSubmitted)]
    assert sent[-1].result == bad


def test_builds_on_keeps_only_real_findings_and_follows_merges() -> None:
    e, _ = engine(script(**{CONSOLIDATE: [consolidator()]}))
    e.tick("redcap")
    e.steer(
        "redcap",
        Steer(
            add_directions=[
                ThreadProposal(title="Reuse eDRX windows", question="Can eDRX PTW shrink?", why="w")
            ]
        ),
    )
    e.continue_("redcap", "user")
    a = e.next_task("redcap")
    assert a is not None
    e.call_tool("redcap", a.task_id, "doc_read", {"id": "R1-2409002"})
    r = TaskResult.model_validate(
        {
            "task_id": a.task_id,
            "status": "done",
            "summary": "s",
            "reason": "r",
            "findings": [
                {
                    "claim": "eDRX PTW can shrink.",
                    "cites": ["R1-2409002"],
                    "confidence": "med",
                    "builds_on": ["f2", "f1", "f77"],
                }
            ],
            "ratings": ratings(),
        }
    )
    o = e.submit_result("redcap", r)
    st = e.book("redcap").state
    (fid,) = o.findings
    assert st.findings[fid][1].builds_on == ["f1"]  # f2 → f1, f77 unknown


def test_a_session_link_is_recorded_against_its_task() -> None:
    e = _planned()
    a = e.next_task("redcap")
    assert a is not None
    e.link_session("redcap", a.task_id, "chat-123")
    st = e.book("redcap").state
    assert st.sessions[a.task_id] == "chat-123" and st.nodes[a.node_id].session == "chat-123"


# ---- what a task is shown ------------------------------------------------------------------------


def test_a_task_sees_searches_run_sources_read_and_work_in_progress() -> None:
    e = _planned(EngineConfig(consolidate=True, max_parallel=3, max_open_nodes=20))
    a1 = e.next_task("redcap")
    assert a1 is not None
    e.call_tool("redcap", a1.task_id, "doc_search", {"query": "LP-WUS sub-grouping"})
    e.call_tool("redcap", a1.task_id, "doc_read", {"id": "R1-2409002"})
    a2 = e.next_task("redcap")
    assert a2 is not None
    assert a2.context.queries_run == ["LP-WUS sub-grouping"]
    assert a2.context.sources_read == ["R1-2409002"]
    titles = e.book("redcap").state.nodes
    assert any(titles[a1.node_id].title in x for x in a2.context.in_progress)
    assert "## Searches already run\n- LP-WUS sub-grouping" in a2.prompt


def test_a_consolidate_prompt_lists_directions_and_findings_and_passes_the_lint() -> None:
    e, model = engine(script())
    e.tick("redcap")
    p = next(x for x in model.prompts if "## Finished directions" in x)
    assert len(section(p, "Finished directions")) == 3
    assert len(section(p, "All findings")) == 3
    assert "## Being explored now" not in p and "## Searches already run" not in p
    assert '"consolidation"' in p


# ---- books stay readable -------------------------------------------------------------------------


def test_books_written_before_cycles_still_verify() -> None:
    from pathlib import Path

    lines = (Path(__file__).parent / "golden" / "ledger_v1.jsonl").read_text().splitlines()
    es = [LedgerEntry.model_validate_json(x) for x in lines]
    for root in {x.root_id for x in es}:
        st = fold(root, [x for x in es if x.root_id == root])
        assert st.last_seq > 50


def test_a_book_with_every_new_entry_survives_sqlite_and_a_reload(tmp_path: Any) -> None:
    store = SqliteStore(tmp_path / "b.db")
    model = ScriptedModel(script(**{CONSOLIDATE: [consolidator()]}))
    e = Engine(
        store,
        EngineConfig(consolidate=True, max_open_nodes=20),
        tools=FakeTools(),
        model=model,
        clock=FixedClock(),
    )
    e.start("redcap", "Lower UE power in RedCap paging", GOAL)
    e.tick("redcap")
    e.continue_("redcap", "user", steer=Steer(focus=["PEI"], weights={"novelty": 2.0}))
    kinds = {x.event.kind for x in store.read("redcap")}
    assert {"checkpoint.written", "findings.merged", "steer.given", "result.submitted"} <= kinds
    again = SqliteStore(tmp_path / "b.db")
    Book(again, "redcap").verify()
    assert isinstance(
        [x.event for x in again.read("redcap") if x.event.kind == "checkpoint.written"][0],
        CheckpointWritten,
    )


def test_a_consolidate_task_refused_budget_runs_first_next_cycle() -> None:
    cfg = EngineConfig(
        consolidate=True,
        max_open_nodes=20,
        daily_cap=Cost(tokens=10**9, usd_micros=10**9, tool_calls=10),
    )
    e, _ = engine(script(), cfg)
    e.tick("redcap")  # the cap runs out before the consolidate task can start
    st = e.book("redcap").state
    c = next(n for n in st.nodes.values() if n.kind == "consolidate")
    assert c.state is S.waiting and not st.checkpoints
    e.clock.advance(days=1)  # type: ignore[attr-defined]
    e.continue_("redcap", "schedule")
    a = e.next_task("redcap")
    assert a is not None and a.node_id == c.id


NEWER_KEYS = {
    "score": "ranking",
    "listed_ids": None,
    "search_results": None,
    "consolidator_score": None,
}


def _as_older_writer(d: Any, parent: str | None = None) -> Any:
    """What an older engine wrote: the same entry without the fields added since."""
    if isinstance(d, dict):
        out = {}
        for k, v in d.items():
            if k in NEWER_KEYS and (NEWER_KEYS[k] is None or NEWER_KEYS[k] == parent):
                continue
            out[k] = _as_older_writer(v, k if isinstance(v, list) else parent)
        return out
    if isinstance(d, list):
        return [_as_older_writer(x, parent) for x in d]
    return d


def test_a_book_written_before_any_optional_field_existed_still_verifies() -> None:
    """Found on a real run: adding RankedIdea.score broke the hash of an older consolidate
    result. Any optional field added later must leave old entries' hashes alone."""
    import hashlib

    from research_engine.book import _strip_later

    e, _ = engine(script(**{CONSOLIDATE: [consolidator()]}))
    e.tick("redcap")
    old: list[dict[str, Any]] = []
    prev = "0" * 64
    for x in e.store.read("redcap"):
        d = _as_older_writer(x.model_dump(mode="json"))
        d["prev_hash"] = prev
        body = _strip_later({k: v for k, v in d.items() if k != "hash"})
        canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        d["hash"] = prev = hashlib.sha256(canonical.encode()).hexdigest()
        old.append(d)
    assert any("ranking" in json.dumps(d) for d in old)
    entries = [LedgerEntry.model_validate_json(json.dumps(d)) for d in old]
    st = fold("redcap", entries)
    assert st.checkpoints and st.last_hash == prev
