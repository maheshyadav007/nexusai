from pathlib import Path

import pytest

from helpers import move, new_book, propose
from research_engine.book import Book
from research_engine.contracts import NodeState
from research_engine.store import LedgerConflict, MemoryStore, SqliteStore


def test_sqlite_keeps_the_book_across_opens(tmp_path: Path) -> None:
    path = tmp_path / "books.db"
    store = SqliteStore(path)
    book = new_book(store)  # type: ignore[arg-type]
    propose(book, "t1", "redcap")
    move(book, "t1", NodeState.queued)
    store.close()

    reopened = Book(SqliteStore(path), "redcap")
    assert reopened.state.nodes["t1"].state is NodeState.queued
    assert reopened.state.last_hash == book.state.last_hash
    assert SqliteStore(path).roots() == ["redcap"]


@pytest.mark.parametrize("make", [MemoryStore, lambda: SqliteStore(":memory:")])
def test_two_writers_on_one_book_conflict_instead_of_forking(make) -> None:  # type: ignore[no-untyped-def]
    store = make()
    a = new_book(store)
    b = Book(store, "redcap")
    propose(a, "t1", "redcap")
    with pytest.raises(LedgerConflict):
        propose(b, "t2", "redcap")
    assert [e.seq for e in store.read("redcap")] == [1, 2]
    # The losing writer re-reads and carries on.
    b = Book(store, "redcap")
    propose(b, "t2", "redcap")
    assert set(b.state.nodes) == {"redcap", "t1", "t2"}
