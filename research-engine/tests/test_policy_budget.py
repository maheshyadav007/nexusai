from helpers import assign, fetched, move, new_book, propose
from research_engine.budget import left_today, reserve, settle
from research_engine.config import EngineConfig
from research_engine.contracts import Cost, NodeState, ScoreChanged, ThreadProposal
from research_engine.policy import (
    WordOverlap,
    admit,
    already_tried,
    next_to_run,
    place,
    to_expand,
)

S = NodeState
SIM = WordOverlap()


def prop(title: str, question: str = "") -> ThreadProposal:
    return ThreadProposal(title=title, question=question or f"{title}?", why="test")


# ---- placement ----------------------------------------------------------------------------


def test_root_proposes_threads_and_threads_propose_probes() -> None:
    book = new_book()
    propose(book, "t1", "redcap")
    assert place(book.state, "redcap").kind == "thread"
    p = place(book.state, "t1")
    assert (p.parent_id, p.kind) == ("t1", "probe")


def test_a_probe_proposal_goes_up_as_a_sibling_thread() -> None:
    book = new_book()
    propose(book, "t1", "redcap")
    propose(book, "p1", "t1", "probe")
    p = place(book.state, "p1")
    assert (p.parent_id, p.kind) == ("redcap", "thread")


# ---- admission ----------------------------------------------------------------------------


def test_admits_a_new_direction_with_its_novelty() -> None:
    book = new_book()
    propose(book, "t1", "redcap", title="Wake-up signal sequence design")
    a = admit(
        book.state,
        prop("Reuse NTN timing tricks"),
        place(book.state, "redcap"),
        EngineConfig(),
        SIM,
    )
    assert a.ok and a.novelty == 1.0


def test_rejects_a_near_duplicate_and_says_of_what() -> None:
    book = new_book()
    propose(book, "t1", "redcap", title="Wake-up signal sequence design")
    a = admit(
        book.state,
        prop("Wake-up signal sequence design", "Question for t1?"),
        place(book.state, "redcap"),
        EngineConfig(),
        SIM,
    )
    assert not a.ok and a.closest == "t1" and "Too close to t1" in a.reason


def test_a_rejected_or_failed_idea_still_counts_as_tried() -> None:
    book = new_book()
    propose(book, "t1", "redcap", title="Frequency offset grouping")
    move(book, "t1", S.rejected)
    a = admit(
        book.state,
        prop("Frequency offset grouping", "Question for t1?"),
        place(book.state, "redcap"),
        EngineConfig(),
        SIM,
    )
    assert not a.ok


def test_caps_children_per_parent() -> None:
    book = new_book()
    for i, t in enumerate(["alpha beam", "gamma paging", "delta timing"]):
        propose(book, f"t{i}", "redcap", title=t)
    a = admit(book.state, prop("zeta sensing"), place(book.state, "redcap"), EngineConfig(), SIM)
    assert not a.ok and "already has 3 children" in a.reason


def test_rejected_children_free_their_slot() -> None:
    book = new_book()
    for i, t in enumerate(["alpha beam", "gamma paging", "delta timing"]):
        propose(book, f"t{i}", "redcap", title=t)
    move(book, "t0", S.rejected)
    a = admit(book.state, prop("zeta sensing"), place(book.state, "redcap"), EngineConfig(), SIM)
    assert a.ok


def test_caps_open_nodes_in_the_tree() -> None:
    book = new_book()
    cfg = EngineConfig(max_open_nodes=2, max_children=5)
    propose(book, "t1", "redcap", title="alpha beam")
    propose(book, "t2", "redcap", title="gamma paging")
    a = admit(book.state, prop("zeta sensing"), place(book.state, "redcap"), cfg, SIM)
    assert not a.ok and "2 open nodes" in a.reason


def test_nothing_goes_under_a_pruned_parent() -> None:
    book = new_book()
    propose(book, "t1", "redcap")
    move(book, "t1", S.queued, S.pruned)
    a = admit(book.state, prop("zeta"), place(book.state, "t1"), EngineConfig(), SIM)
    assert not a.ok and "pruned" in a.reason


def test_already_tried_lists_newest_first_with_reasons() -> None:
    book = new_book()
    propose(book, "t1", "redcap", title="First")
    propose(book, "t2", "redcap", title="Second")
    move(book, "t1", S.rejected)
    move(book, "t2", S.queued, S.running, S.blocked)
    lines = already_tried(book.state)
    assert lines[0].startswith("Second (blocked") and lines[1].startswith("First (rejected")


# ---- order --------------------------------------------------------------------------------


def test_stale_first_then_waiting_then_best_queued() -> None:
    book = new_book()
    move(book, "redcap", S.running, S.reported, S.merged)
    propose(book, "t1", "redcap", title="a")
    propose(book, "t2", "redcap", title="b")
    for t in ("t1", "t2"):
        move(book, t, S.queued, S.running, S.reported, S.merged)
    book.append(ScoreChanged(score=0.9, parts={}, reason="r"), node_id="t1")
    book.append(ScoreChanged(score=0.3, parts={}, reason="r"), node_id="t2")
    propose(book, "low", "t2", "probe", title="c")
    propose(book, "high", "t1", "probe", title="d")
    propose(book, "w", "t2", "probe", title="e")
    propose(book, "st", "redcap", "thread", title="f")
    move(book, "low", S.queued)
    move(book, "high", S.queued)
    move(book, "w", S.queued, S.waiting)
    move(book, "st", S.queued, S.running, S.reported, S.merged, S.stale)
    assert next_to_run(book.state) == ["st", "w", "high", "low"]


def test_expand_picks_high_score_with_room() -> None:
    book = new_book()
    cfg = EngineConfig()
    move(book, "redcap", S.running, S.reported, S.merged)
    propose(book, "t1", "redcap", title="a")
    propose(book, "t2", "redcap", title="b")
    for t, s in (("t1", 0.9), ("t2", 0.4)):
        move(book, t, S.queued, S.running, S.reported, S.merged)
        book.append(ScoreChanged(score=s, parts={}, reason="r"), node_id=t)
    assert to_expand(book.state, cfg) == "t1"
    for i in range(3):
        propose(book, f"p{i}", "t1", "probe", title=f"x{i}")
    assert to_expand(book.state, cfg) != "t1"


# ---- budget -------------------------------------------------------------------------------


def test_reserve_takes_from_today_and_settle_gives_back() -> None:
    book = new_book()
    cfg = EngineConfig()
    propose(book, "t1", "redcap")
    move(book, "t1", S.queued)
    assert reserve(book, "t1", cfg)
    assert book.state.reserved == cfg.node_budget.max_cost
    left = left_today(book.state, cfg, "2026-12-01")
    assert left.usd_micros == cfg.daily_cap.usd_micros - cfg.node_budget.max_cost.usd_micros
    settle(book, "t1", cfg.node_budget.max_cost, Cost(usd_micros=1))
    assert book.state.reserved == Cost()


def test_no_budget_parks_the_node_as_waiting_with_the_reason() -> None:
    book = new_book()
    cfg = EngineConfig(daily_cap=Cost(tokens=10**9, usd_micros=700_000, tool_calls=100))
    propose(book, "t1", "redcap")
    propose(book, "t2", "redcap")
    move(book, "t1", S.queued)
    move(book, "t2", S.queued)
    assert reserve(book, "t1", cfg)
    assert not reserve(book, "t2", cfg)
    t2 = book.state.nodes["t2"]
    assert t2.state is S.waiting and "budget" in t2.last_reason
    assert book.entries()[-2].event.kind == "budget.refused"


def test_spending_counts_against_the_day_it_happened() -> None:
    book = new_book()
    cfg = EngineConfig(daily_cap=Cost(tokens=10**9, usd_micros=650_000, tool_calls=100))
    propose(book, "t1", "redcap")
    assign(book, "t1", "task-1")
    for i in range(6):
        fetched(book, "t1", "task-1", f"d{i}")  # 6 x 10,000 micros
    assert left_today(book.state, cfg, "2026-12-01").usd_micros == 590_000
    book.clock.advance(days=1)  # type: ignore[attr-defined]
    propose(book, "t2", "redcap")
    move(book, "t2", S.queued)
    assert reserve(book, "t2", cfg)  # a new day, a full cap
    assert left_today(book.state, cfg, "2026-12-02").usd_micros == 50_000
