import stat
import sys
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from nexusai.api.app import create_app
from nexusai.api.security import TOKEN_FILE, TOKEN_HEADER
from nexusai.contracts.settings import PRIORITY_SHOWS_DEFAULT
from nexusai.kernel.config import Config, load_config

GOOD = {"host": "127.0.0.1:4100"}


@pytest.fixture
def client(config: Config) -> Iterator[TestClient]:
    with TestClient(create_app(config), base_url="http://127.0.0.1:4100") as test_client:
        yield test_client


def test_settings_defaults_come_from_config(client: TestClient, config: Config) -> None:
    assert client.post("/api/queries/settings.get").json() == config.default_settings


def test_priority_filter_falls_back_on_the_configured_default(config: Config) -> None:
    assert config.default_settings["priority_shows"] == list(PRIORITY_SHOWS_DEFAULT)


def test_update_saves_and_emits_one_event_with_the_trace_id(client: TestClient) -> None:
    response = client.post(
        "/api/commands/settings.update", json={"theme": "nexus-dark"}, headers={"x-trace-id": "t1"}
    )
    assert response.json()["theme"] == "nexus-dark"
    assert client.post("/api/queries/settings.get").json()["theme"] == "nexus-dark"
    events = client.post("/api/events/log", json={}).json()["events"]
    assert [(e["type"], e["trace_id"], e["payload"]) for e in events] == [
        ("settings.changed", "t1", {"changed": {"theme": "nexus-dark"}})
    ]


def test_developer_options_are_off_until_turned_on(client: TestClient) -> None:
    """TODO 38: off by default, so the app stays simple; seven taps in About turn them on."""
    assert client.post("/api/queries/settings.get").json()["developer_options"] is False
    client.post("/api/commands/settings.update", json={"developer_options": True})
    assert client.post("/api/queries/settings.get").json()["developer_options"] is True


def test_letter_font_defaults_to_playpen_and_saves(client: TestClient) -> None:
    """The brief is written in a letter font the person picks in Appearance (2026-12-05)."""
    assert client.post("/api/queries/settings.get").json()["letter_font"] == "playpen"
    saved = client.post("/api/commands/settings.update", json={"letter_font": "kalam"}).json()
    assert saved["letter_font"] == "kalam"
    refused = client.post("/api/commands/settings.update", json={"letter_font": "courgette"})
    assert refused.status_code == 422


def test_update_with_no_change_emits_nothing(client: TestClient) -> None:
    client.post("/api/commands/settings.update", json={})
    assert client.post("/api/events/log", json={}).json()["events"] == []


@pytest.mark.parametrize("body", [{"density": "huge"}, {"unknown": 1}, {"theme": "../../evil"}])
def test_invalid_update_is_rejected_with_a_code(
    client: TestClient, body: dict[str, object]
) -> None:
    response = client.post("/api/commands/settings.update", json=body)
    assert response.status_code == 422
    assert response.json()["code"] == "request.invalid"


def test_unknown_command_is_a_coded_error(client: TestClient) -> None:
    response = client.post("/api/commands/nothing.here")
    assert response.status_code == 404
    assert response.json()["code"] == "contract.unknown"


def test_other_website_origin_is_refused(client: TestClient) -> None:
    response = client.post(
        "/api/commands/settings.update",
        json={"theme": "nexus-dark"},
        headers={"origin": "https://evil.example"},
    )
    assert response.status_code == 403
    assert client.post("/api/queries/settings.get").json()["theme"] != "nexus-dark"


def test_a_refused_page_gets_no_cross_origin_permission_and_a_clear_reason(
    client: TestClient,
) -> None:
    response = client.post(
        "/api/queries/settings.get", json={}, headers={"origin": "https://evil.example"}
    )
    assert response.status_code == 403
    assert "access-control-allow-origin" not in response.headers
    assert "NEXUSAI_ALLOWED_ORIGINS" in response.json()["message"]


def test_the_apps_own_origin_can_read_answers_and_errors(client: TestClient) -> None:
    origin = {"origin": "http://localhost:4000"}
    assert client.get("/api/health", headers=origin).headers["access-control-allow-origin"] == (
        "http://localhost:4000"
    )
    missing = client.post("/api/queries/no.such", json={}, headers=origin)
    assert missing.status_code == 404
    assert missing.headers["access-control-allow-origin"] == "http://localhost:4000"


def test_a_browsers_question_first_is_answered_but_only_for_allowed_origins(
    config: Config,
) -> None:
    secured = replace(config, require_install_token=True)
    asking = {"access-control-request-method": "POST"}
    with TestClient(create_app(secured), base_url="http://127.0.0.1:4100") as client:
        allowed = client.options(
            "/api/queries/settings.get", headers={**asking, "origin": "http://127.0.0.1:4000"}
        )
        assert allowed.status_code == 204
        assert allowed.headers["access-control-allow-origin"] == "http://127.0.0.1:4000"
        assert "x-nexusai-token" in allowed.headers["access-control-allow-headers"]
        refused = client.options(
            "/api/queries/settings.get", headers={**asking, "origin": "https://evil.example"}
        )
        assert refused.status_code == 403
        # Being allowed to ask isn't being let in: the token still decides.
        real = client.post(
            "/api/queries/settings.get", json={}, headers={"origin": "http://127.0.0.1:4000"}
        )
        assert real.status_code == 401


def test_another_address_can_be_named_but_never_opened_to_everything(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("NEXUSAI_ALLOWED_ORIGINS", "http://mybox.local:4000/, https://work.example")
    named = load_config()
    assert {"http://mybox.local:4000", "https://work.example"} <= named.allowed_origins
    assert "mybox.local:4000" in named.allowed_hosts
    assert "*" not in named.allowed_origins


@pytest.mark.parametrize("ip", ["10.1.2.3", "192.168.1.5", "172.16.0.9", "100.70.1.2"])
def test_the_app_can_be_opened_by_ip_from_another_machine(client: TestClient, ip: str) -> None:
    answer = client.post(
        "/api/queries/settings.get",
        json={},
        headers={"host": f"{ip}:4100", "origin": f"http://{ip}:4000"},
    )
    assert answer.status_code == 200
    assert answer.headers["access-control-allow-origin"] == f"http://{ip}:4000"


@pytest.mark.parametrize("origin", ["http://8.8.8.8", "https://evil.example", "http://10.evil.io"])
def test_websites_stay_refused(client: TestClient, origin: str) -> None:
    assert (
        client.post("/api/queries/settings.get", json={}, headers={"origin": origin}).status_code
        == 403
    )


def test_dns_rebinding_host_is_refused(client: TestClient) -> None:
    assert client.get("/api/health", headers={"host": "evil.example:4100"}).status_code == 403


def test_app_origin_is_allowed(client: TestClient) -> None:
    response = client.get("/api/health", headers={"origin": "http://localhost:4000"})
    assert response.status_code == 200


def test_requests_need_this_install_s_token(config: Config, tmp_path: Path) -> None:
    secured = replace(config, require_install_token=True)
    with TestClient(create_app(secured), base_url="http://127.0.0.1:4100") as client:
        token_file = tmp_path / "app-data" / TOKEN_FILE
        token = token_file.read_text()
        assert len(token) >= 40
        if sys.platform != "win32":
            assert stat.S_IMODE(token_file.stat().st_mode) == 0o600

        # Whatever starts the app needs to know it's up, and learns nothing else.
        assert client.get("/api/health").status_code == 200
        for path in [
            "/api/queries/settings.get",
            "/api/home/status",
            "/api/commands/settings.update",
        ]:
            assert client.post(path, json={}).status_code == 401
        wrong = client.post("/api/queries/settings.get", headers={TOKEN_HEADER: "wrong"})
        assert (wrong.status_code, wrong.json()["code"]) == (401, "request.unauthorized")
        # A header that isn't plain text is refused, not a crash.
        odd = client.post(
            "/api/queries/settings.get", headers={TOKEN_HEADER: "caf\u00e9".encode("latin-1")}
        )
        assert odd.status_code == 401
        right = client.post("/api/home/status", headers={TOKEN_HEADER: token})
        assert right.status_code == 200

    # It stays the same across restarts, so the app doesn't have to be told again.
    with TestClient(create_app(secured), base_url="http://127.0.0.1:4100") as client:
        assert client.post("/api/home/status", headers={TOKEN_HEADER: token}).status_code == 200
        assert token_file.read_text() == token


def test_backups_open_nothing_more_once_quitting_starts(
    config: Config, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A backup opening a database while a module closed its connection to the same file left
    both waiting in SQLCipher, and shutting down never finished (seen in the test run 2026-12-01).
    Waiting for the backup comes after the modules stop, so agents don't start work meanwhile."""
    from nexusai.api import app as app_module
    from nexusai.kernel import backups

    order: list[str] = []
    request, stop = backups.DailyBackups.request_stop, backups.DailyBackups.stop

    def requested(self: backups.DailyBackups) -> None:
        order.append("backups told")
        request(self)

    def stopped(self: backups.DailyBackups) -> None:
        order.append("backups waited for")
        stop(self)

    monkeypatch.setattr(backups.DailyBackups, "request_stop", requested)
    monkeypatch.setattr(backups.DailyBackups, "stop", stopped)
    first = app_module.MODULES[0]
    monkeypatch.setattr(first, "on_stop", [*first.on_stop, lambda: order.append("modules")])
    with TestClient(create_app(config), base_url="http://127.0.0.1:4100"):
        pass
    assert order == ["backups told", "modules", "backups waited for"]
