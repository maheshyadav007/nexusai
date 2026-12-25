from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest

from nexusai.contracts.agent import Permissions
from nexusai.kernel.config import Config, load_config
from nexusai.modules.agent import task_hold
from nexusai.modules.semantic import downloader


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
def no_task_check(monkeypatch: pytest.MonkeyPatch) -> None:
    """Whether a message is a task is one more question to the model for each message, which a
    script of replies doesn't expect. test_task_hold.py turns it on."""
    monkeypatch.setattr(task_hold, "CHECKS", False)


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
