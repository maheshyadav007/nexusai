"""Crash at every write, then resume: the research must come out the same as a run that was
never interrupted (apart from duplicates the re-run proposes again, which are rejected)."""

import pytest

from research_engine.book import Book
from research_engine.contracts import Cost, LedgerEntry, NodeState
from research_engine.engine import Engine
from research_engine.store import MemoryStore
from research_engine.testing import FakeTools, FixedClock, ScriptedModel
from test_scenarios import GOAL, fresh_happy

S = NodeState


class Crash(Exception):
    pass


class CrashingStore(MemoryStore):
    """Stops the process (raises) on the n-th write. Everything before it is kept."""

    def __init__(self, crash_at: int) -> None:
        super().__init__()
        self.crash_at = crash_at
        self.writes = 0

    def append(self, entry: LedgerEntry) -> None:
        self.writes += 1
        if self.writes == self.crash_at:
            raise Crash(f"crash at write {self.writes}")
        super().append(entry)


def outcome(store: MemoryStore) -> tuple[set[tuple[str, str]], set[str]]:
    st = Book(store, "redcap").state
    nodes = {(n.title, n.state.value) for n in st.nodes.values() if n.state is not S.rejected}
    return nodes, {f.claim for _, f in st.findings.values()}


def run_to_end(store: MemoryStore) -> None:
    e = Engine(store, tools=FakeTools(), model=ScriptedModel(fresh_happy()), clock=FixedClock())
    if not store.read("redcap", upto=1):
        e.start("redcap", "Lower UE power in RedCap paging", GOAL, watch_terms=["LP-WUS"])
    for _ in range(3):
        e.tick("redcap", "resume")


def clean() -> tuple[MemoryStore, int]:
    store = MemoryStore()
    run_to_end(store)
    return store, len(store.read("redcap"))


CLEAN_STORE, TOTAL = clean()
CLEAN = outcome(CLEAN_STORE)


@pytest.mark.parametrize("crash_at", range(2, TOTAL + 1))
def test_crash_anywhere_then_resume_gives_the_same_research(crash_at: int) -> None:
    store = CrashingStore(crash_at)
    with pytest.raises(Crash):
        run_to_end(store)
    store.crash_at = -1  # the restarted process doesn't crash
    run_to_end(store)
    st = Book(store, "redcap").state
    assert st.open_run is None and st.reserved == Cost()
    assert all(n.state is not S.running for n in st.nodes.values())
    assert outcome(store) == CLEAN
    Book(store, "redcap").verify()


def test_recovery_says_what_happened() -> None:
    store = CrashingStore(30)
    with pytest.raises(Crash):
        run_to_end(store)
    store.crash_at = -1
    e = Engine(store, tools=FakeTools(), model=ScriptedModel(fresh_happy()), clock=FixedClock())
    again = e.recover("redcap")
    st = e.book("redcap").state
    assert st.runs[-1].summary == f"Interrupted. {len(again)} to run again."
    for nid in again:
        assert st.nodes[nid].state is S.waiting
        assert st.nodes[nid].last_reason == "Interrupted; it runs again next time."
