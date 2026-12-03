"""Two stores: in memory (tests, short scripts) and SQLite (the default for a harness)."""

import sqlite3
import threading
from pathlib import Path

from research_engine.contracts.events import LedgerEntry
from research_engine.errors import LedgerConflict

__all__ = ["LedgerConflict", "MemoryStore", "SqliteStore"]


class MemoryStore:
    def __init__(self) -> None:
        self._entries: dict[str, list[LedgerEntry]] = {}
        self._lock = threading.Lock()

    def append(self, entry: LedgerEntry) -> None:
        with self._lock:
            rows = self._entries.setdefault(entry.root_id, [])
            if entry.seq != len(rows) + 1:
                raise LedgerConflict(
                    f"{entry.root_id}: expected seq {len(rows) + 1}, got {entry.seq}"
                )
            rows.append(entry)

    def read(self, root_id: str, upto: int | None = None) -> list[LedgerEntry]:
        with self._lock:
            rows = self._entries.get(root_id, [])
            return list(rows if upto is None else rows[:upto])

    def read_after(self, root_id: str, seq: int) -> list[LedgerEntry]:
        """Entries after `seq`, so a book can catch up without reading everything."""
        with self._lock:
            return list(self._entries.get(root_id, [])[seq:])

    def roots(self) -> list[str]:
        return list(self._entries)


_SCHEMA = """
CREATE TABLE IF NOT EXISTS entries (
    root_id TEXT NOT NULL,
    seq INTEGER NOT NULL,
    entry TEXT NOT NULL,
    PRIMARY KEY (root_id, seq)
) WITHOUT ROWID;
"""


class SqliteStore:
    def __init__(self, path: str | Path) -> None:
        self._db = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.executescript(_SCHEMA)
        self._lock = threading.Lock()

    def append(self, entry: LedgerEntry) -> None:
        with self._lock:
            (last,) = self._db.execute(
                "SELECT COALESCE(MAX(seq), 0) FROM entries WHERE root_id = ?", (entry.root_id,)
            ).fetchone()
            if entry.seq != last + 1:
                raise LedgerConflict(f"{entry.root_id}: expected seq {last + 1}, got {entry.seq}")
            try:
                self._db.execute(
                    "INSERT INTO entries (root_id, seq, entry) VALUES (?, ?, ?)",
                    (entry.root_id, entry.seq, entry.model_dump_json()),
                )
            except sqlite3.IntegrityError as e:
                raise LedgerConflict(str(e)) from e

    def read(self, root_id: str, upto: int | None = None) -> list[LedgerEntry]:
        with self._lock:  # one connection, shared by threads: one statement at a time
            rows = self._db.execute(
                "SELECT entry FROM entries WHERE root_id = ? AND seq <= ? ORDER BY seq",
                (root_id, upto if upto is not None else 2**62),
            ).fetchall()
        return [LedgerEntry.model_validate_json(r[0]) for r in rows]

    def read_after(self, root_id: str, seq: int) -> list[LedgerEntry]:
        """Entries after `seq`, so a book can catch up without reading everything."""
        with self._lock:
            rows = self._db.execute(
                "SELECT entry FROM entries WHERE root_id = ? AND seq > ? ORDER BY seq",
                (root_id, seq),
            ).fetchall()
        return [LedgerEntry.model_validate_json(r[0]) for r in rows]

    def roots(self) -> list[str]:
        rows = self._db.execute("SELECT DISTINCT root_id FROM entries ORDER BY root_id").fetchall()
        return [r[0] for r in rows]

    def close(self) -> None:
        self._db.close()
