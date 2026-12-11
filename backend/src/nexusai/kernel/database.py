import re
import sqlite3
import threading
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager, suppress
from pathlib import Path
from typing import Any, cast

from sqlcipher3 import dbapi2 as sqlcipher

# What a database that isn't encrypted starts with.
PLAIN_HEADER = b"SQLite format 3\0"
# How long closing waits for reads still in progress on other threads.
CLOSE_WAIT_SECONDS = 5
RAW_KEY = re.compile(r"^[0-9a-f]{64}$")


class DatabaseDamaged(Exception):
    """The file isn't a readable database, so it needs restoring from a backup."""


class DatabaseTooNew(Exception):
    """An older application must not open a database migrated by a newer one."""


def key_pragma(key: str) -> str:
    """SQL can't take a pragma's value as a parameter, so only an exact key shape gets through."""
    if not RAW_KEY.match(key):
        raise ValueError("Not a database key")
    return f"\"x'{key}'\""


def connect_raw(path: Path, key: str | None, **options: Any) -> sqlite3.Connection:
    """SQLCipher speaks the same API as sqlite3, so its connection is typed as one."""
    connection = sqlcipher.connect(str(path), check_same_thread=False, **options)
    if key:
        connection.execute(f"PRAGMA key = {key_pragma(key)}")
    return cast(sqlite3.Connection, connection)


class StandardErrorsConnection(sqlcipher.Connection):
    """For libraries that catch sqlite3's errors by class, which SQLCipher's aren't."""

    def execute(self, *args: Any) -> Any:
        try:
            return super().execute(*args)
        except sqlcipher.OperationalError as error:
            raise sqlite3.OperationalError(str(error)) from error


class Migration:
    def __init__(self, id: str, sql: str) -> None:
        self.id = id
        self.sql = sql


class Database:
    """One writer connection, behind a lock, so every change goes through one door. Reads that
    aren't part of a change get a connection of their own for each thread: the database is in
    WAL mode, so they read the last committed state at once instead of queueing behind every
    other read and write (measured 2026-11-29: a Today page waited ~0.6 s on the one lock)."""

    def __init__(self, path: Path, key: str | None = None) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._path = path
        self._key = key
        self._conn = connect_raw(path, key, isolation_level=None)
        self._conn.row_factory = cast(Any, sqlcipher.Row)
        self._lock = threading.RLock()
        # Which threads are inside the writer's lock right now, and how deep: their reads stay on
        # the writer, so a change can read what it hasn't committed yet.
        self._holding = threading.local()
        self._readers_local = threading.local()
        self._readers: list[Any] = []
        self._readers_lock = threading.Lock()
        # SQL functions a module gave every connection: (arguments, function) by name.
        self._functions: dict[str, tuple[int, Callable[..., int | float | str | None]]] = {}
        self._closed = False
        # Reads in progress on their own connections. Closing waits for them: a connection closed
        # while another thread reads on it crashes the process (seen in the test run 2026-12-01).
        self._reading = 0
        self._reads_done = threading.Condition()
        try:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA foreign_keys=ON")
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS migrations ("
                "id TEXT PRIMARY KEY, applied_at TEXT DEFAULT (datetime('now')))"
            )
        except sqlcipher.OperationalError:
            self._conn.close()
            raise
        except sqlcipher.DatabaseError as error:
            self._conn.close()
            raise DatabaseDamaged(str(error)) from error

    def check(self) -> None:
        """Slow on a large database, so it's for after an unclean exit."""
        try:
            result = self.fetch_all("PRAGMA quick_check(1)")[0][0]
        except sqlcipher.OperationalError:
            raise
        except sqlcipher.DatabaseError as error:
            raise DatabaseDamaged(str(error)) from error
        if result != "ok":
            raise DatabaseDamaged(str(result))

    def pending(self, migrations: Sequence[Migration]) -> bool:
        """Whether this database has data that an upgrade is about to change."""
        applied = {row["id"] for row in self.fetch_all("SELECT id FROM migrations")}
        return bool(applied) and any(migration.id not in applied for migration in migrations)

    def require_compatible(
        self, migrations: Sequence[Migration], markers: Sequence[str] = ()
    ) -> None:
        known = {migration.id for migration in migrations} | set(markers)
        applied = {row["id"] for row in self.fetch_all("SELECT id FROM migrations")}
        if applied - known:
            raise DatabaseTooNew(
                "This workspace was updated by a newer NexusAI. Install that version or newer "
                "to open it. Your data has not been migrated or reset."
            )

    @contextmanager
    def _writer(self) -> Iterator[None]:
        """The writer's lock, remembering that this thread holds it."""
        with self._lock:
            self._holding.depth = getattr(self._holding, "depth", 0) + 1
            try:
                yield
            finally:
                self._holding.depth -= 1

    def _reader(self) -> Any:
        """This thread's own read connection, opened the first time it reads."""
        found = getattr(self._readers_local, "conn", None)
        if found is None:
            found = connect_raw(self._path, self._key, isolation_level=None)
            found.row_factory = cast(Any, sqlcipher.Row)
            found.execute("PRAGMA query_only=ON")
            with self._readers_lock:
                for name, (count, function) in self._functions.items():
                    found.create_function(name, count, function, deterministic=True)
                self._readers.append(found)
            self._readers_local.conn = found
        return found

    def add_function(
        self, name: str, count: int, function: Callable[..., int | float | str | None]
    ) -> None:
        """A SQL function every connection has, the open ones and those opened later. Giving the
        same name again changes nothing, so a module can ask each time it needs it."""
        with self._readers_lock:
            if name in self._functions:
                return
            self._functions[name] = (count, function)
            connections = [self._conn, *self._readers]
        for connection in connections:
            connection.create_function(name, count, function, deterministic=True)

    def migrate(self, migrations: Sequence[Migration]) -> None:
        with self._writer():
            applied = {row["id"] for row in self._conn.execute("SELECT id FROM migrations")}
            for migration in migrations:
                if migration.id not in applied:
                    with self.transaction() as tx:
                        statement = ""
                        for fragment in migration.sql.split(";"):
                            statement += fragment + ";"
                            if sqlite3.complete_statement(statement):
                                if statement.strip("; \n\t"):
                                    tx.execute(statement)
                                statement = ""
                        if statement.strip("; \n\t"):
                            tx.execute(statement)
                        tx.execute("INSERT INTO migrations (id) VALUES (?)", (migration.id,))

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        with self._writer():
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                yield self._conn
                self._conn.execute("COMMIT")
            except BaseException:
                # A COMMIT that fails (a full disk, a deferred constraint) leaves the transaction
                # open, and every later write was refused until restart. SQLite may also have
                # rolled back already, so the original error is the one raised.
                if self._conn.in_transaction:
                    with suppress(sqlcipher.Error):
                        self._conn.execute("ROLLBACK")
                raise

    @contextmanager
    def serialized(self) -> Iterator[None]:
        """Keep a read/validate/write sequence together across existing transactions."""
        with self._writer():
            yield

    def fetch_all(self, sql: str, params: Sequence[object] = ()) -> list[sqlite3.Row]:
        # Inside a change (a transaction or a serialized sequence) it reads through the writer, so
        # it sees what that change hasn't committed yet. Otherwise it reads on its own.
        if not getattr(self._holding, "depth", 0):
            with self._reads_done:
                reading = not self._closed
                if reading:
                    self._reading += 1
            if reading:
                try:
                    rows: list[sqlite3.Row] = self._reader().execute(sql, params).fetchall()
                    return rows
                finally:
                    with self._reads_done:
                        self._reading -= 1
                        self._reads_done.notify_all()
        with self._writer():
            return self._conn.execute(sql, params).fetchall()

    def close(self) -> None:
        with self._writer():
            with self._reads_done:
                self._closed = True
                # A read takes milliseconds; one that hangs mustn't stop quitting for good.
                self._reads_done.wait_for(lambda: self._reading == 0, timeout=CLOSE_WAIT_SECONDS)
            with self._readers_lock:
                for reader in self._readers:
                    reader.close()
                self._readers.clear()
            self._conn.close()
