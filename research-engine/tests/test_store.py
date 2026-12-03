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
def test_a_second_writer_catches_up_instead_of_forking(make) -> None:  # type: ignore[no-untyped-def]
    store = make()
    a = new_book(store)
    b = Book(store, "redcap")  # opened before a writes
    propose(a, "t1", "redcap")
    propose(b, "t2", "redcap")  # b reads a's entry first, then writes after it
    assert [e.seq for e in store.read("redcap")] == [1, 2, 3]
    assert set(b.state.nodes) == {"redcap", "t1", "t2"}
    assert Book(store, "redcap").state.last_hash == b.state.last_hash


class RacingStore(MemoryStore):
    """Another process writes in the instant between a book catching up and appending."""

    def __init__(self) -> None:
        super().__init__()
        self.race: Book | None = None

    def append(self, entry) -> None:  # type: ignore[no-untyped-def]
        if self.race is not None:
            other, self.race = self.race, None
            propose(other, "t9", "redcap")
        super().append(entry)


def test_writers_at_the_same_instant_conflict_and_the_loser_catches_up() -> None:
    store = RacingStore()
    new_book(store)  # type: ignore[arg-type]
    b = Book(store, "redcap")
    store.race = Book(store, "redcap")
    with pytest.raises(LedgerConflict, match="another process"):
        propose(b, "t2", "redcap")
    assert [e.seq for e in store.read("redcap")] == [1, 2]
    assert set(b.state.nodes) == {"redcap", "t9"}  # caught up, wrote nothing of its own
    propose(b, "t2", "redcap")  # and simply tries again
    assert set(Book(store, "redcap").state.nodes) == {"redcap", "t9", "t2"}
