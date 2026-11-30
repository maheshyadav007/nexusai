import pytest

from nexusai.kernel.config import Config
from nexusai.kernel.database import Database


def test_a_failed_commit_leaves_the_database_writable(config: Config) -> None:
    """A COMMIT that failed kept its transaction open, so every later write was refused."""
    db = Database(config.database_path)
    with db.transaction() as tx:
        tx.execute("CREATE TABLE parent (id INTEGER PRIMARY KEY)")
        tx.execute(
            "CREATE TABLE child (parent INTEGER REFERENCES parent(id) DEFERRABLE INITIALLY DEFERRED)"
        )
    # The constraint is checked at COMMIT, so it's the COMMIT that fails, as a full disk would.
    with pytest.raises(Exception, match="FOREIGN KEY"), db.transaction() as tx:
        tx.execute("INSERT INTO child VALUES (42)")
    with db.transaction() as tx:
        tx.execute("INSERT INTO parent VALUES (1)")
    assert db.fetch_all("SELECT COUNT(*) FROM child")[0][0] == 0
    assert db.fetch_all("SELECT COUNT(*) FROM parent")[0][0] == 1
    db.close()


def test_closing_waits_for_a_read_in_progress_on_another_thread(config: Config) -> None:
    """Closing a read connection while another thread read on it crashed the process (the test
    run 2026-12-01: the search index closed while an agent run counted what it held)."""
    import threading
    from typing import Any

    db = Database(config.database_path)
    db.fetch_all("SELECT 1")
    started, release = threading.Event(), threading.Event()
    reader: Any = None
    events: list[str] = []

    class Slow:
        def __init__(self, conn: Any) -> None:
            self.conn = conn

        def execute(self, *args: Any) -> Any:
            started.set()
            release.wait(5)
            events.append("read done")
            return self.conn.execute(*args)

    real = db._reader

    def slow_reader() -> Any:
        nonlocal reader
        reader = real()
        return Slow(reader)

    db._reader = slow_reader  # type: ignore[method-assign]
    worker = threading.Thread(target=lambda: db.fetch_all("SELECT 1"))
    worker.start()
    assert started.wait(5)
    closer = threading.Thread(target=lambda: (db.close(), events.append("closed")))
    closer.start()
    closer.join(0.3)
    # Still reading, so it isn't closed under the reader.
    assert closer.is_alive() and events == []
    release.set()
    worker.join(5)
    closer.join(5)
    assert events == ["read done", "closed"]
