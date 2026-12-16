"""The populated demo uses real storage and runtime, with no live model provider."""

import json
import time
from typing import Any

import pytest
from fastapi.testclient import TestClient

import messenger_demo as demo
from nexusai.api.app import create_app
from nexusai.kernel.config import Config
from nexusai.modules.agent import gateway
from nexusai.modules.agent import module as agent
from test_matrix import matrix_fixture, reader_for  # noqa: F401


def test_corporate_demo_persists_owner_messages_and_real_run_states(
    config: Config,
    monkeypatch: pytest.MonkeyPatch,
    request: pytest.FixtureRequest,
) -> None:
    matrix_service = request.getfixturevalue("matrix_fixture")
    provider = demo.DemoProvider()
    request.addfinalizer(provider.shutdown.set)
    monkeypatch.setattr(gateway, "resolve_provider", lambda _: (provider, "messenger-demo-script"))
    monkeypatch.setattr(demo, "DEMO", config.home)
    with TestClient(create_app(config), base_url="http://127.0.0.1:4100") as client:
        reader = reader_for(config, matrix_service)
        request.addfinalizer(reader.http.close)
        result = demo.seed(provider, reader, matrix_service[1])
        runtime = agent.current()
        assert len(result["rooms"]) == 22
        assert result["message_count"] == 1099
        counts = runtime.db.fetch_all(
            "SELECT COUNT(*) AS total, SUM(from_me) AS mine FROM chat_messages"
        )[0]
        assert counts["total"] == 1099
        assert counts["mine"] > 100
        expected = {
            "manager/team": "done",
            "developer/release-42": "done",
            "manager/hiring": "waiting",
            "manager/zentrix": "running",
        }
        deadline = time.monotonic() + 10
        states: dict[str, Any] = {}
        while time.monotonic() < deadline:
            states = {key: runtime.row(value).status for key, value in result["sessions"].items()}
            if states == expected:
                break
            time.sleep(0.05)
        assert states == expected
        room_sessions = client.post("/api/queries/messages.roomSessions", json={}).json()["items"]
        by_session = {item["session"]: item for item in room_sessions}
        for key, status in expected.items():
            entry = by_session[result["sessions"][key]]
            assert entry["status"] == status
            assert entry["running"] is (status in {"waiting", "running"})
        parts = [
            json.loads(row["part"]) for row in runtime.db.fetch_all("SELECT part FROM agent_parts")
        ]
        calls = {part["toolName"] for part in parts if part["type"] == "tool-input-available"}
        assert calls == {"messages_recent", "ask_user"}
        provider.shutdown.set()
        for session in result["sessions"].values():
            if runtime.active_turn(session):
                runtime.stop(session)


def test_live_workspace_imports_data_without_scripted_runs(
    config: Config,
    request: pytest.FixtureRequest,
) -> None:
    matrix_service = request.getfixturevalue("matrix_fixture")
    with TestClient(create_app(config), base_url="http://127.0.0.1:4100"):
        reader = reader_for(config, matrix_service)
        request.addfinalizer(reader.http.close)
        resolver = gateway.resolve_provider
        result = demo.seed(None, reader, matrix_service[1])
        assert result["scripted"] is False
        assert result["sessions"] == {}
        assert result["message_count"] == 1099
        assert gateway.resolve_provider is resolver
        assert not agent.current().db.fetch_all("SELECT id FROM model_calls")
