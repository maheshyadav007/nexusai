import json
import sqlite3
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from nexusai.api.app import RUNNING_FILE, create_app
from nexusai.kernel import backups, vault
from nexusai.kernel.config import Config
from nexusai.kernel.database import Database, DatabaseDamaged, Migration, key_pragma
from nexusai.kernel.secrets import secret_store

KEY = "ab" * 32


@contextmanager
def running(config: Config) -> Iterator[TestClient]:
    with TestClient(create_app(config), base_url="http://127.0.0.1:4100") as client:
        yield client


def status(client: TestClient) -> dict[str, str]:
    result: dict[str, str] = client.post("/api/home/status").json()
    return result


def save_theme(client: TestClient) -> None:
    done = client.post("/api/commands/settings.update", json={"theme": "nexus-dark"})
    assert done.status_code == 200


def theme(client: TestClient) -> str:
    result: str = client.post("/api/queries/settings.get").json()["theme"]
    return result


def forget_key(config: Config) -> None:
    """What a new computer looks like: the Home is there, and the secure store is empty."""
    assert config.secrets_test_file
    config.secrets_test_file.unlink()


def recovery_key(client: TestClient) -> str:
    pending: str = client.post("/api/home/recovery-key").json()["pending"]
    return pending


def test_data_on_disk_is_encrypted_and_opens_again(config: Config) -> None:
    with running(config) as client:
        save_theme(client)
        client.post("/api/commands/session.create", json={})
    system = config.home / "system"
    for name in ["nexusai.db", "checkpoints.db"]:
        assert not (system / name).read_bytes().startswith(b"SQLite format 3")
    with pytest.raises(sqlite3.DatabaseError):
        sqlite3.connect(system / "nexusai.db").execute("SELECT * FROM sqlite_master").fetchall()
    with running(config) as client:
        assert theme(client) == "nexus-dark"


def test_a_new_computer_needs_the_recovery_key(config: Config) -> None:
    with running(config) as client:
        save_theme(client)
        key = vault.INITIAL_RECOVERY_KEY
    # The Home folder alone gives no way in: nothing in it holds the key in the clear.
    data_key = json.loads(Path(str(config.secrets_test_file)).read_text())
    forget_key(config)
    contents = (config.home / "system" / "vault.json").read_text()
    assert key not in contents
    assert all(value not in contents for value in data_key.values())

    with running(config) as client:
        assert status(client)["state"] == "locked"
        assert client.post("/api/queries/settings.get").status_code == 409
        wrong = client.post("/api/home/unlock", json={"recovery_key": "AAAA-BBBB"})
        assert (wrong.status_code, wrong.json()["code"]) == (422, "home.wrong_key")
        assert status(client)["state"] == "locked"
        # People retype these, so case, spaces and misread letters don't matter.
        typed = key.lower().replace("-", " ")
        assert (
            client.post("/api/home/unlock", json={"recovery_key": typed}).json()["state"] == "ready"
        )
        assert theme(client) == "nexus-dark"
    with running(config) as client:
        assert status(client)["state"] == "ready"


def test_the_default_key_is_hidden_and_a_new_one_replaces_it(config: Config) -> None:
    with running(config) as client:
        assert client.post("/api/home/recovery-key").json()["pending"] is None
        first = client.post("/api/home/recovery-key/new").json()["pending"]
        assert len(first.replace("-", "")) == vault.RECOVERY_CHARS
        client.post("/api/home/recovery-key/confirm")
        assert client.post("/api/home/recovery-key").json()["pending"] is None
        second = client.post("/api/home/recovery-key/new").json()["pending"]
        assert second != first
    forget_key(config)
    with running(config) as client:
        default = client.post("/api/home/unlock", json={"recovery_key": vault.INITIAL_RECOVERY_KEY})
        old = client.post("/api/home/unlock", json={"recovery_key": first})
        assert default.status_code == 422 and old.status_code == 422
        new = client.post("/api/home/unlock", json={"recovery_key": second})
        assert new.json()["state"] == "ready"


def test_a_home_from_before_encryption_is_converted_with_its_data(config: Config) -> None:
    system = config.home / "system"
    system.mkdir(parents=True)
    (config.home / "home.json").write_text(json.dumps({"version": 1}))
    plain = Database(system / "nexusai.db")
    with plain.transaction() as tx:
        tx.execute("CREATE TABLE old_data (text TEXT)")
        tx.execute("INSERT INTO old_data VALUES ('kept')")
        tx.execute("CREATE VIRTUAL TABLE old_search USING fts5(body)")
        tx.execute("INSERT INTO old_search VALUES ('needle in the mail')")
    plain.close()
    assert (system / "nexusai.db").read_bytes().startswith(b"SQLite format 3")

    with running(config) as client:
        assert status(client)["state"] == "ready"
        items = client.post("/api/queries/notifications.list", json={}).json()["items"]
        assert any(item["kind"] == "recovery-key" for item in items)
        assert recovery_key(client)
    assert not (system / "nexusai.db").read_bytes().startswith(b"SQLite format 3")
    assert not list(system.glob("*.encrypting"))

    store = secret_store(config.secrets_test_file)
    converted = Database(system / "nexusai.db", vault.open_key(config.home, store))
    assert converted.fetch_all("SELECT text FROM old_data")[0][0] == "kept"
    assert len(converted.fetch_all("SELECT 1 FROM old_search WHERE old_search MATCH 'needle'")) == 1
    converted.close()


def test_a_damaged_database_can_be_restored_and_the_bad_file_is_kept(config: Config) -> None:
    with running(config) as client:
        save_theme(client)
    home = config.home
    assert backups.create(home, "daily", 3)
    database = home / "system" / "nexusai.db"
    database.write_bytes(b"\0" * 8192)
    (home / "system" / "nexusai.db-wal").unlink(missing_ok=True)
    (home / "system" / "nexusai.db-shm").unlink(missing_ok=True)

    with running(config) as client:
        assert status(client)["state"] == "damaged"
        assert client.post("/api/queries/settings.get").status_code == 409
        names = [row["name"] for row in client.post("/api/home/backups").json()["backups"]]
        assert names
        missing = client.post("/api/home/restore", json={"name": "../../evil"})
        assert missing.status_code == 404
        restored = client.post("/api/home/restore", json={"name": names[0]})
        assert restored.json()["state"] == "ready"
        assert theme(client) == "nexus-dark"
    aside = list((home / "system").glob("damaged-*/nexusai.db"))
    assert len(aside) == 1
    assert aside[0].read_bytes() == b"\0" * 8192


def test_restore_is_refused_while_the_home_is_fine(config: Config) -> None:
    with running(config) as client:
        response = client.post("/api/home/restore", json={"name": "20300101-000000-000000-daily"})
        assert response.status_code == 409


def test_an_unclean_exit_checks_the_database_and_a_clean_one_does_not(
    config: Config, monkeypatch: pytest.MonkeyPatch
) -> None:
    checks: list[int] = []
    original = Database.check
    monkeypatch.setattr(Database, "check", lambda self: (checks.append(1), original(self))[1])
    with running(config):
        assert (config.home / "system" / RUNNING_FILE).exists()
    assert not (config.home / "system" / RUNNING_FILE).exists()
    with running(config):
        pass
    assert checks == []
    (config.home / "system" / RUNNING_FILE).touch()
    with running(config) as client:
        assert status(client)["state"] == "ready"
    assert checks == [1]


def test_backups_are_taken_before_an_upgrade_and_old_ones_go(config: Config) -> None:
    with running(config):
        pass
    home = config.home
    key = vault.open_key(home, secret_store(config.secrets_test_file))
    with_key = Database(home / "system" / "nexusai.db", key)
    with with_key.transaction() as tx:
        # An older version hadn't run this one yet.
        tx.execute("DELETE FROM migrations WHERE id = 'agent_gateway_run_limits_001'")
        tx.execute("DROP TABLE model_run_limits")
    with_key.close()
    with running(config) as client:
        assert status(client)["state"] == "ready"
    assert backups.listing(home)[0].reason == "upgrade"

    for _ in range(5):
        backups.create(home, "daily", config.backups_kept)
    # Each kind keeps only its newest: the daily one replaces the last, and the copy from
    # before the upgrade stays.
    assert sorted(b.reason for b in backups.listing(home)) == ["daily", "upgrade"]


def _older(config: Config) -> None:
    """The Home as a version before the To do page left it."""
    key = vault.open_key(config.home, secret_store(config.secrets_test_file))
    db = Database(config.home / "system" / "nexusai.db", key)
    with db.transaction() as tx:
        tx.execute("DELETE FROM migrations WHERE id = 'planner_todo_001'")
        tx.execute("DROP TABLE todo_pins")
        tx.execute("DROP INDEX reminders_open")
        for column in ("completed", "rang_at", "notes", "early_minutes", "source_message"):
            tx.execute(f"ALTER TABLE reminders DROP COLUMN {column}")
        tx.execute(
            "INSERT INTO tasks (title, status, source, created) VALUES ('Kept', 'todo', 'user', '')"
        )
    db.close()


def test_a_failed_update_puts_the_data_back_and_can_be_tried_again(
    config: Config, monkeypatch: pytest.MonkeyPatch
) -> None:
    with running(config):
        pass
    _older(config)
    from nexusai.api import app as api

    broken = Migration("broken_001", "CREATE TABLE half_done (id INTEGER); SELECT nothing;")
    later = api.MODULES[-1]
    monkeypatch.setattr(later, "migrations", [*later.migrations, broken])
    with running(config) as client:
        assert status(client)["state"] == "update_failed"
        # Twice gives the same answer, and the only good copy isn't replaced by a half done one.
        assert client.post("/api/home/retry").json()["state"] == "update_failed"
        key = vault.open_key(config.home, secret_store(config.secrets_test_file))
        db = Database(config.home / "system" / "nexusai.db", key)
        applied = {row["id"] for row in db.fetch_all("SELECT id FROM migrations")}
        assert not {"planner_todo_001", "broken_001"} & applied
        db.close()
        monkeypatch.setattr(later, "migrations", later.migrations[:-1])
        assert client.post("/api/home/retry").json()["state"] == "ready"
        tasks = client.post("/api/queries/tasks.list", json={}).json()["tasks"]
        assert [task["title"] for task in tasks] == ["Kept"]
        assert client.post("/api/home/retry").status_code == 409


def test_an_update_waits_for_room_for_its_copy(
    config: Config, monkeypatch: pytest.MonkeyPatch
) -> None:
    with running(config):
        pass
    _older(config)
    monkeypatch.setattr(backups, "_has_room", lambda _: False)
    with running(config) as client:
        assert status(client)["state"] == "no_space"
        monkeypatch.setattr(backups, "_has_room", lambda _: True)
        assert client.post("/api/home/retry").json()["state"] == "ready"
        assert client.post("/api/queries/tasks.list", json={}).json()["tasks"]


def test_the_daily_backup_finishes_while_the_app_keeps_writing(config: Config) -> None:
    """Copied in pieces, SQLite started over at every write and a busy Home never got one."""
    with running(config):
        pass
    home = config.home
    key = vault.open_key(home, secret_store(config.secrets_test_file))
    db = Database(home / "system" / "nexusai.db", key)
    with db.transaction() as tx:
        # Larger than one old piece of 2,000 pages, so it can't finish in one go by luck.
        tx.execute("CREATE TABLE filler (data BLOB)")
        tx.execute(
            "WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM n WHERE i < 3000)"
            " INSERT INTO filler SELECT randomblob(4000) FROM n"
        )
    done = threading.Event()

    def write() -> None:
        while not done.is_set():
            with db.transaction() as tx:
                tx.execute("INSERT INTO filler VALUES (randomblob(10))")
            time.sleep(0.005)

    writer = threading.Thread(target=write, daemon=True)
    writer.start()
    made: list[backups.Backup | None] = []
    stop = threading.Event()
    copier = threading.Thread(
        target=lambda: made.extend(backups.create_online(home, key, 1, stop) for _ in range(2)),
        daemon=True,
    )
    copier.start()
    copier.join(20)
    finished = not copier.is_alive()
    stop.set()
    done.set()
    writer.join()
    copier.join(10)
    db.close()
    assert finished, "the daily backup never finished"
    first, second = made
    assert first and second
    # The second replaced the first: one daily copy is kept.
    assert [b.name for b in backups.listing(home)] == [second.name]


def test_a_backup_cut_off_by_a_crash_is_cleared_away(config: Config) -> None:
    with running(config):
        pass
    left = config.home / "system" / "backups" / "20260101-000000-000000-daily.partial"
    left.mkdir(parents=True)
    (left / "nexusai.db").write_bytes(b"x" * 100)
    backups.clear_unfinished(config.home)
    assert not left.exists()


def test_the_daily_backup_runs_while_the_app_works_and_can_be_restored(config: Config) -> None:
    with running(config) as client:
        save_theme(client)
        home = config.home
        store = secret_store(config.secrets_test_file)
        key = vault.open_key(home, store)
        made = backups.create_online(home, key, 3, threading.Event())
        assert made
        # The app kept working with the copy being taken, and the copy is encrypted too.
        save_theme(client)
    folder = home / "system" / "backups" / made.name
    assert not (folder / "nexusai.db").read_bytes().startswith(b"SQLite format 3")
    assert not list(folder.glob("*-wal"))
    copy = Database(folder / "nexusai.db", key)
    assert copy.fetch_all("SELECT COUNT(*) FROM migrations")[0][0] > 0
    copy.close()

    (home / "system" / "nexusai.db").write_bytes(b"\0" * 8192)
    (home / "system" / "nexusai.db-wal").unlink(missing_ok=True)
    (home / "system" / "nexusai.db-shm").unlink(missing_ok=True)
    with running(config) as client:
        assert status(client)["state"] == "damaged"
        assert client.post("/api/home/restore", json={"name": made.name}).json()["state"] == "ready"
        assert theme(client) == "nexus-dark"


def test_an_interrupted_daily_backup_leaves_nothing_behind(config: Config) -> None:
    with running(config):
        pass
    key = vault.open_key(config.home, secret_store(config.secrets_test_file))
    stopped = threading.Event()
    stopped.set()
    assert backups.create_online(config.home, key, 3, stopped) is None
    root = config.home / "system" / "backups"
    assert not list(root.glob("*.partial"))


def test_a_backup_is_skipped_when_the_drive_is_nearly_full(
    config: Config, monkeypatch: pytest.MonkeyPatch
) -> None:
    with running(config):
        pass
    usage = type("Usage", (), {"free": 0})
    monkeypatch.setattr(backups.shutil, "disk_usage", lambda _: usage)
    assert backups.create(config.home, "daily", 3) is None


def test_a_wrong_or_unsafe_key_never_reaches_sql(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="Not a database key"):
        key_pragma("x'; DROP TABLE y; --")
    Database(tmp_path / "a.db", KEY).close()
    with pytest.raises(DatabaseDamaged):
        Database(tmp_path / "a.db", "cd" * 32)


def test_config_never_prints_the_key(config: Config) -> None:
    assert KEY not in repr(replace(config, database_key=KEY))


def test_a_home_key_left_in_the_keyring_is_carried_over(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Homes made before secrets moved to secrets.json kept their key in the keyring (bug: 2026-12-10)."""
    from nexusai.kernel import secrets

    keychain = {("NexusAI", "home-key:abc"): "the-key", ("NexusAI", "chatgpt"): "token"}
    monkeypatch.setattr(
        secrets.keyring, "get_password", lambda service, name: keychain.get((service, name))
    )
    store = secrets.FileStore(tmp_path / "secrets.json", older=secrets.KeyringStore())
    assert store.get("home-key:abc") == "the-key"
    assert json.loads((tmp_path / "secrets.json").read_text()) == {"home-key:abc": "the-key"}
    # Left in the keyring, and only Home keys are looked for there.
    assert keychain[("NexusAI", "home-key:abc")] == "the-key"
    assert store.get("chatgpt") is None

    def broken(service: str, name: str) -> str:
        raise RuntimeError("keyring locked")

    monkeypatch.setattr(secrets.keyring, "get_password", broken)
    assert store.get("home-key:other") is None
