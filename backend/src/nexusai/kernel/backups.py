"""Copies of a Home's databases.

Before an upgrade they're plain file copies while nothing has them open. The daily one is taken
while the app keeps working. Each kind keeps only its newest copy, which replaces the last one
once it's complete, so backups never pile up on a personal computer.
"""

import re
import shutil
import threading
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import structlog

from nexusai.kernel.database import connect_raw
from nexusai.kernel.files import replace_file

log = structlog.get_logger()

DATABASES = ("nexusai.db", "checkpoints.db")
NAME = re.compile(r"^\d{8}-\d{6}-\d{6}-(daily|upgrade|before-restore)$")
# Room to spare, so a backup can't be what fills the drive.
SPACE_MARGIN = 1.5
# The whole copy in one step. Copied in pieces, SQLite starts over whenever the app writes in
# between, and the app writes all the time, so a large Home's copy never finished (2026-11-30).
# In WAL mode one step reads a single snapshot and doesn't hold up the app's writes.
ONLINE_PAGES = -1
CHECK_EVERY_SECONDS = 3600.0


@dataclass(frozen=True)
class Backup:
    name: str
    reason: str
    time: datetime
    size: int


def _root(home: Path) -> Path:
    return home / "system" / "backups"


def _files(folder: Path) -> list[Path]:
    # The write-ahead log can hold the latest changes after an unclean exit.
    names = [name + suffix for name in DATABASES for suffix in ("", "-wal")]
    return [folder / name for name in names if (folder / name).exists()]


def _copy(source: Path, target: Path) -> None:
    temporary = target.with_name(target.name + ".partial")
    temporary.mkdir(parents=True)
    for file in _files(source):
        shutil.copy2(file, temporary / file.name)
    replace_file(temporary, target)


def listing(home: Path) -> list[Backup]:
    found = []
    root = _root(home)
    if not root.exists():
        return []
    for folder in root.iterdir():
        # A copy that was interrupted ends in .partial, so it's never offered.
        if folder.is_dir() and NAME.match(folder.name):
            stamp = datetime.strptime(folder.name[:22], "%Y%m%d-%H%M%S-%f").replace(tzinfo=UTC)
            size = sum(file.stat().st_size for file in folder.iterdir())
            found.append(Backup(folder.name, folder.name[23:], stamp, size))
    return sorted(found, key=lambda backup: backup.time, reverse=True)


def is_due(home: Path, hours: int) -> bool:
    latest = listing(home)
    return not latest or datetime.now(UTC) - latest[0].time >= timedelta(hours=hours)


def _has_room(system: Path) -> bool:
    size = sum(file.stat().st_size for file in _files(system))
    if not size:
        return False
    if shutil.disk_usage(system).free < size * SPACE_MARGIN:
        log.warning("backup_skipped_no_space", needed=size)
        return False
    return True


def _new_name(reason: str) -> str:
    return f"{datetime.now(UTC).strftime('%Y%m%d-%H%M%S-%f')}-{reason}"


def _finished(home: Path, name: str, keep: int) -> Backup:
    """The new copy is complete, so older ones of the same kind go: each kind keeps `keep`."""
    reason = name[23:]
    for old in [item for item in listing(home) if item.reason == reason][keep:]:
        shutil.rmtree(_root(home) / old.name, ignore_errors=True)
    found = next(item for item in listing(home) if item.name == name)
    log.info("backup_created", reason=found.reason, size=found.size)
    return found


def create(home: Path, reason: str, keep: int) -> Backup | None:
    """Only while nothing has the databases open."""
    system = home / "system"
    if not _has_room(system):
        return None
    name = _new_name(reason)
    _root(home).mkdir(parents=True, exist_ok=True)
    _copy(system, _root(home) / name)
    return _finished(home, name, keep)


def clear_unfinished(home: Path) -> None:
    """A copy cut off by a crash or a quit is never offered, and shouldn't keep taking space."""
    root = _root(home)
    if root.exists():
        for folder in root.glob("*.partial"):
            shutil.rmtree(folder, ignore_errors=True)


def create_online(home: Path, key: str, keep: int, stopping: threading.Event) -> Backup | None:
    """Safe while the app is running. Encrypted with the same key, like the original."""
    system = home / "system"
    if not _has_room(system):
        return None
    name = _new_name("daily")
    target = _root(home) / name
    temporary = target.with_name(target.name + ".partial")
    temporary.mkdir(parents=True)

    try:
        for database in DATABASES:
            if stopping.is_set():
                raise InterruptedError
            if not (system / database).exists():
                continue
            source = connect_raw(system / database, key)
            copy = connect_raw(temporary / database, key)
            try:
                source.backup(copy, pages=ONLINE_PAGES)
            finally:
                copy.close()
                source.close()
    except BaseException:
        shutil.rmtree(temporary, ignore_errors=True)
        if stopping.is_set():
            return None
        raise
    for leftover in temporary.glob("*-*"):
        leftover.unlink(missing_ok=True)
    replace_file(temporary, target)
    return _finished(home, name, keep)


class DailyBackups:
    """Runs apart from the app's work, and only when one is due."""

    def __init__(self, home: Path, key: str, keep: int, hours: int) -> None:
        self.home, self.key, self.keep, self.hours = home, key, keep, hours
        self.stopping = threading.Event()
        self.thread = threading.Thread(target=self._loop, daemon=True, name="backups")

    def start(self) -> None:
        self.thread.start()

    def request_stop(self) -> None:
        """No further database is opened for a backup. Returns at once; stop() waits for it."""
        self.stopping.set()

    def stop(self) -> None:
        self.stopping.set()
        self.thread.join(timeout=10)

    def _loop(self) -> None:
        clear_unfinished(self.home)
        while not self.stopping.is_set():
            try:
                if is_due(self.home, self.hours):
                    create_online(self.home, self.key, self.keep, self.stopping)
            except Exception:
                log.exception("backup_failed")
            self.stopping.wait(CHECK_EVERY_SECONDS)


def put_back(home: Path, name: str) -> None:
    """The copy taken before an update that failed takes the place of what it left half done.
    Moved, not copied, so it works on a full drive. Only while nothing has the databases open."""
    system, copy = home / "system", _root(home) / name
    for base in DATABASES:
        if not (copy / base).exists():
            continue
        for suffix in ("-wal", "-shm"):
            (system / (base + suffix)).unlink(missing_ok=True)
        for suffix in ("", "-wal"):
            if (copy / (base + suffix)).exists():
                replace_file(copy / (base + suffix), system / (base + suffix))
    shutil.rmtree(copy, ignore_errors=True)
    log.info("update_undone", backup=name)


def restore(home: Path, name: str) -> None:
    """The damaged files are set aside rather than deleted, in case support can use them."""
    if not NAME.match(name) or not (_root(home) / name).is_dir():
        raise FileNotFoundError(name)
    system = home / "system"
    aside = system / f"damaged-{datetime.now(UTC).strftime('%Y%m%d-%H%M%S-%f')}"
    aside.mkdir()
    for base in DATABASES:
        for suffix in ("", "-wal", "-shm"):
            file = system / (base + suffix)
            if file.exists():
                file.rename(aside / file.name)
    for file in _files(_root(home) / name):
        shutil.copy2(file, system / file.name)
