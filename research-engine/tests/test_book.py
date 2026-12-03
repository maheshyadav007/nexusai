import pytest

from helpers import assign, fetched, move, new_book, propose, run
from research_engine.book import GENESIS, Book, LedgerError, entry_hash, fold
from research_engine.contracts import (
    Blocker,
    BlockerAdded,
    BudgetReserved,
    BudgetSettled,
    Cost,
    Finding,
    FindingAdded,
    LedgerEntry,
    NodeState,
    RootStarted,
    RunEnded,
    ScoreChanged,
    Signal,
    SignalReceived,
)
from research_engine.store import MemoryStore

S = NodeState


def test_a_book_starts_with_its_root_queued() -> None:
    book = new_book()
    root = book.state.nodes["redcap"]
    assert root.kind == "root" and root.state is S.queued and root.depth == 0
    first = book.entries()[0]
    assert first.seq == 1 and first.prev_hash == GENESIS and first.actor == "person"


def test_the_tree_is_root_thread_probe_and_nothing_deeper() -> None:
    book = new_book()
    propose(book, "t1", "redcap", "thread")
    propose(book, "p1", "t1", "probe")
    assert book.state.nodes["p1"].depth == 2
    assert book.state.nodes["t1"].children == ["p1"]

    with pytest.raises(LedgerError, match="a probe can't have a probe child; propose a sibling"):
        propose(book, "deep", "p1", "probe")
    with pytest.raises(LedgerError, match="a root can't have a probe child"):
        propose(book, "p2", "redcap", "probe")
    with pytest.raises(LedgerError, match="a thread can't have a thread child"):
        propose(book, "t2", "t1", "thread")


def test_a_refused_entry_changes_nothing() -> None:
    book = new_book()
    before = book.state.last_seq
    with pytest.raises(LedgerError):
        propose(book, "x", "nope", "thread")
    assert book.state.last_seq == before
    assert len(book.entries()) == before
    assert "x" not in book.state.nodes


def test_node_ids_are_unique() -> None:
    book = new_book()
    propose(book, "t1", "redcap")
    with pytest.raises(LedgerError, match="new node id"):
        propose(book, "t1", "redcap")


def test_states_move_only_along_the_machine() -> None:
    book = new_book()
    propose(book, "t1", "redcap")
    move(book, "t1", S.queued, S.running, S.reported, S.merged)
    assert book.state.nodes["t1"].state is S.merged
    with pytest.raises(LedgerError, match="can't move from merged to running"):
        move(book, "t1", S.running)


def test_a_finding_must_cite_what_its_node_fetched() -> None:
    book = new_book()
    propose(book, "t1", "redcap")
    move(book, "t1", S.queued, S.running)
    assign(book, "t1", "task-1")
    fetched(book, "t1", "task-1", "R1-2409001")

    book.append(
        FindingAdded(
            finding_id="f1",
            finding=Finding(claim="LP-WUS uses OOK.", cites=["R1-2409001"], confidence="med"),
        ),
        node_id="t1",
    )
    with pytest.raises(LedgerError, match="cites R1-2410999, which this node never fetched"):
        book.append(
            FindingAdded(
                finding_id="f2",
                finding=Finding(claim="Saves 30%.", cites=["R1-2410999"], confidence="high"),
            ),
            node_id="t1",
        )
    assert list(book.state.findings) == ["f1"]


def test_a_source_fetched_by_a_sibling_does_not_count() -> None:
    book = new_book()
    propose(book, "t1", "redcap")
    propose(book, "t2", "redcap")
    move(book, "t1", S.queued, S.running)
    assign(book, "t1", "task-1")
    fetched(book, "t1", "task-1", "R1-1")
    with pytest.raises(LedgerError, match="never fetched"):
        book.append(
            FindingAdded(
                finding_id="f1",
                finding=Finding(claim="c", cites=["R1-1"], confidence="low"),
            ),
            node_id="t2",
        )


def test_a_finding_may_cite_another_finding() -> None:
    book = new_book()
    propose(book, "t1", "redcap")
    assign(book, "t1", "task-1")
    fetched(book, "t1", "task-1", "R1-1")
    book.append(
        FindingAdded(finding_id="f1", finding=Finding(claim="c", cites=["R1-1"], confidence="low")),
        node_id="t1",
    )
    book.append(
        FindingAdded(
            finding_id="f-root", finding=Finding(claim="sum", cites=["f1"], confidence="med")
        ),
        node_id="redcap",
    )
    assert book.state.findings["f-root"][0] == "redcap"


def test_blockers_follow_the_same_cite_rule() -> None:
    book = new_book()
    propose(book, "t1", "redcap")
    book.append(
        BlockerAdded(
            blocker_id="b1",
            blocker=Blocker(
                what_fails="NTN timing", because="needs ephemeris", try_domains=["radar"]
            ),
        ),
        node_id="t1",
    )
    with pytest.raises(LedgerError, match="never fetched"):
        book.append(
            BlockerAdded(
                blocker_id="b2",
                blocker=Blocker(what_fails="x", because="y", cites=["R1-404"]),
            ),
            node_id="t1",
        )


def test_tool_calls_must_belong_to_a_task_of_the_same_node() -> None:
    book = new_book()
    propose(book, "t1", "redcap")
    propose(book, "t2", "redcap")
    assign(book, "t1", "task-1")
    with pytest.raises(LedgerError, match="task task-1 belongs to t1, not t2"):
        fetched(book, "t2", "task-1", "R1-1")
    with pytest.raises(LedgerError, match="unknown task"):
        fetched(book, "t1", "task-9", "R1-1")


def test_prompt_hash_must_match_the_prompt() -> None:
    import hashlib

    from research_engine.contracts import TaskAssigned

    book = new_book()
    propose(book, "t1", "redcap")
    assign(book, "t1", "task-1", prompt="hello")
    a = book.state.tasks["task-1"].model_copy(update={"task_id": "task-2"})
    with pytest.raises(LedgerError, match="prompt_hash"):
        book.append(
            TaskAssigned(assignment=a, prompt_hash=hashlib.sha256(b"other").hexdigest()),
            node_id="t1",
        )


def test_runs_open_and_close_once_and_not_while_a_node_runs() -> None:
    book = new_book()
    rid = run(book)
    with pytest.raises(LedgerError, match="still open"):
        run(book, "run-2")
    propose(book, "t1", "redcap")
    move(book, "t1", S.queued, S.running)
    with pytest.raises(LedgerError, match="while t1 is running"):
        book.append(RunEnded(summary="done"), run_id=rid)
    move(book, "t1", S.failed)
    book.append(RunEnded(summary="One failure."), run_id=rid)
    assert book.state.runs[0].summary == "One failure."
    with pytest.raises(LedgerError, match="run run-1 is not open"):
        propose_in_run(book)


def propose_in_run(book: Book) -> None:
    from research_engine.contracts import NodeProposed

    book.append(
        NodeProposed(node_kind="thread", parent_id="redcap", title="t", question="q", why="w"),
        node_id="late",
        run_id="run-1",
    )


def test_spend_is_counted_per_node_run_and_day() -> None:
    book = new_book()
    run(book)
    propose(book, "t1", "redcap")
    assign(book, "t1", "task-1")
    fetched(book, "t1", "task-1", "a")
    fetched(book, "t1", "task-1", "b")
    st = book.state
    assert st.spent == Cost(tool_calls=2, usd_micros=20_000)
    assert st.nodes["t1"].spent == st.spent
    assert st.runs[0].spent == st.spent
    assert st.spent_by_day == {"2026-12-01": st.spent}


def test_reservations_are_released_when_settled() -> None:
    book = new_book()
    propose(book, "t1", "redcap")
    c = Cost(usd_micros=400_000, tool_calls=8)
    book.append(BudgetReserved(cost=c), node_id="t1")
    assert book.state.reserved == c
    book.append(BudgetSettled(reserved=c, spent=Cost(usd_micros=120_000)), node_id="t1")
    assert book.state.reserved == Cost()
    with pytest.raises(LedgerError, match="more than is reserved"):
        book.append(BudgetSettled(reserved=c, spent=Cost()), node_id="t1")


def test_signals_are_received_once_and_match_known_nodes() -> None:
    book = new_book()
    sig = Signal(
        signal_id="sig-1",
        source="tdoc",
        doc_id="R1-2411001",
        title="LP-WUS",
        published="2026-12-02",
    )
    book.append(SignalReceived(signal=sig, matched=["redcap"]))
    with pytest.raises(LedgerError, match="already received"):
        book.append(SignalReceived(signal=sig, matched=[]))
    sig2 = sig.model_copy(update={"signal_id": "sig-2"})
    with pytest.raises(LedgerError, match="unknown nodes ghost"):
        book.append(SignalReceived(signal=sig2, matched=["ghost"]))


def test_score_is_kept_with_its_parts() -> None:
    book = new_book()
    propose(book, "t1", "redcap")
    book.append(
        ScoreChanged(score=0.78, parts={"novelty": 0.8, "fit": 0.76}, reason="rubric"),
        node_id="t1",
    )
    assert book.state.nodes["t1"].score == 0.78


def test_replay_from_the_store_gives_the_same_state() -> None:
    store = MemoryStore()
    book = new_book(store)
    propose(book, "t1", "redcap")
    move(book, "t1", S.queued, S.running)
    again = Book(store, "redcap")
    assert again.state.nodes["t1"].state is S.running
    assert again.state.last_hash == book.state.last_hash


def test_state_at_steps_back_in_time() -> None:
    book = new_book()
    propose(book, "t1", "redcap")
    move(book, "t1", S.queued, S.running)
    assert book.state_at(1).nodes.keys() == {"redcap"}
    assert book.state_at(2).nodes["t1"].state is S.proposed
    assert book.state_at(4).nodes["t1"].state is S.running


def test_a_changed_entry_breaks_the_chain() -> None:
    book = new_book()
    propose(book, "t1", "redcap", title="Original")
    entries = book.entries()
    tampered_event = entries[1].event.model_copy(update={"title": "Changed"})
    tampered = entries[1].model_copy(update={"event": tampered_event})
    with pytest.raises(LedgerError, match="wrong hash"):
        fold("redcap", [entries[0], tampered])
    # Recomputing that entry's hash doesn't help: the next entry no longer follows it.
    propose(book, "t2", "redcap")
    entries = book.entries()
    rehashed = tampered.model_copy(update={"hash": entry_hash(tampered)})
    with pytest.raises(LedgerError, match="does not follow"):
        fold("redcap", [entries[0], rehashed, entries[2]])


def test_a_lost_entry_shows() -> None:
    book = new_book()
    propose(book, "t1", "redcap")
    propose(book, "t2", "redcap")
    e = book.entries()
    with pytest.raises(LedgerError, match="expected seq 2"):
        fold("redcap", [e[0], e[2]])


def test_a_book_starts_only_once_and_only_with_root_started() -> None:
    store = MemoryStore()
    new_book(store)
    with pytest.raises(LedgerError, match="already exists"):
        new_book(store)
    other = Book(store, "other")
    with pytest.raises(LedgerError, match="starts with root.started"):
        propose(other, "t1", "other")
    with pytest.raises(LedgerError, match="must name the root"):
        other.append(RootStarted(title="t", goal="g"), node_id="wrong")


def test_entries_round_trip_through_json() -> None:
    book = new_book()
    propose(book, "t1", "redcap")
    for e in book.entries():
        assert LedgerEntry.model_validate_json(e.model_dump_json()) == e
