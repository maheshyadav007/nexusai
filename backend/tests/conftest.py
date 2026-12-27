import os
import shutil
import sys
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest

from nexusai.api import app
from nexusai.contracts.agent import Permissions
from nexusai.kernel.config import Config, load_config
from nexusai.kernel.database import Database, connect_raw, key_pragma
from nexusai.modules.agent import finish, found_answer, wait_checks
from nexusai.modules.semantic import downloader

TEMPLATE_KEY = "0" * 64


def pytest_xdist_auto_num_workers() -> int:
    """For `pytest -n auto`: tests mostly wait for the app, so two fit on each processor. On Windows
    opening the app keeps the processor busy, and two on each are slower than one."""
    return (1 if sys.platform == "win32" else 2) * (os.cpu_count() or 1)


@pytest.fixture(scope="session")
def ready_databases(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    """Where this run keeps its ready-made databases, one for each set of migrations."""
    folder = tmp_path_factory.mktemp("ready-databases")
    yield folder
    shutil.rmtree(folder, ignore_errors=True)


@pytest.fixture(autouse=True)
def start_from_a_ready_database(ready_databases: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """An app's new database is a copy of one with every migration done, because running them all
    took a quarter of a second in each test. A database that's already there opens as it is, so
    tests of upgrades and backups still run the app's own steps."""

    def opened(path: Path, key: str) -> Database:
        if not path.exists():
            migrations = [
                *app.BUS_MIGRATIONS,
                *(m for module in app.MODULES for m in module.migrations),
            ]
            # A test can swap the modules, and then gets a database made for those.
            name = f"{abs(hash(tuple((m.id, m.sql) for m in migrations)))}.db"
            ready = ready_databases / name
            if not ready.exists():
                making = Database(ready_databases / f"making-{name}", TEMPLATE_KEY)
                making.migrate(migrations)
                making.close()
                (ready_databases / f"making-{name}").rename(ready)
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ready, path)
            copy = connect_raw(path, TEMPLATE_KEY, isolation_level=None)
            # The rekey rewrites the pages, so it's kept out of the log the app opens with.
            copy.execute("PRAGMA journal_mode=DELETE")
            copy.execute(f"PRAGMA rekey = {key_pragma(key)}")
            copy.close()
        return Database(path, key)

    monkeypatch.setattr(app, "Database", opened)


@pytest.fixture(autouse=True)
def isolated_app_data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Tests must never read the real pointer file or saved mail accounts."""
    monkeypatch.setenv("NEXUSAI_APP_DATA", str(tmp_path / "app-data"))
    # A developer's own .env must not point tests at a real server.
    monkeypatch.setenv("NEXUSAI_ENV_FILE", str(tmp_path / "no.env"))
    # Reading past mail is tested on its own. Elsewhere it would add runs tests don't expect.
    monkeypatch.setenv("NEXUSAI_LEARN_EMAILS", "0")


@pytest.fixture(autouse=True)
def no_model_downloads(monkeypatch: pytest.MonkeyPatch) -> None:
    """Searching fetches the model on demand, and tests must never reach the internet."""

    def blocked(*_: object, **__: object) -> None:
        raise downloader.DownloadFailed("Downloads are off in tests.")

    monkeypatch.setattr(downloader, "download", blocked)


@pytest.fixture(autouse=True)
def no_request_check(monkeypatch: pytest.MonkeyPatch) -> None:
    """What the person wants, and whether an answer is worth a note, are small questions of their
    own to the model, which a script of replies doesn't expect. test_finish.py and
    test_il_findings.py ask them."""
    monkeypatch.setattr(finish, "CHECKS", False)
    monkeypatch.setattr(found_answer, "write", lambda *_: "")


@pytest.fixture(autouse=True)
def arrivals_judged_by_words(monkeypatch: pytest.MonkeyPatch) -> None:
    """Whether what came is what was waited for is a question to the model too, which a script of
    replies doesn't expect. Here a word of the description settles it. test_wait_checks.py asks."""

    def by_words(
        ctx: object, waiting: list[wait_checks.Waiting], items: list[wait_checks.Item]
    ) -> list[set[int] | None]:
        return [
            {
                place
                for place, one in enumerate(waiting)
                if (not one.wait.sender or wait_checks._is_from(item, one.wait.sender))
                and any(
                    word in f"{item.title} {item.text}".casefold()
                    for word in f"{one.wait.subject} {one.wait.words}".casefold().split()
                )
            }
            for item in items
        ]

    monkeypatch.setattr(wait_checks, "judge", by_words)


@pytest.fixture(autouse=True)
def yolo_off_in_tests() -> Iterator[None]:
    """The app ships with YOLO on (2026-12-01), so nothing asks. Most tests check the asking
    itself, which is what a person gets with YOLO off, so tests start with it off. The tests named
    for YOLO turn it on, and one checks the app's own default."""
    field = Permissions.model_fields["yolo"]
    shipped = field.default
    field.default = False
    Permissions.model_rebuild(force=True)
    try:
        yield
    finally:
        field.default = shipped
        Permissions.model_rebuild(force=True)


@pytest.fixture
def config(tmp_path: Path) -> Config:
    # The test file keeps tests away from the real Keychain.
    loaded = load_config(tmp_path)
    # Default categories are tested on their own. Elsewhere they'd crowd what tests count.
    return replace(
        loaded,
        mail=replace(loaded.mail, starter_categories=()),
        handler_retry_delay_seconds=0,
        secrets_test_file=tmp_path / "secrets.json",
        require_install_token=False,
        # Most team tests follow a task step by step; tests of waiting turn it on themselves.
        team=replace(loaded.team, assign_wait_seconds=0),
    )
