"""Servers NexusAI holds open (built-ins and program servers): a call that runs out of time, when
they start, and checking their tools when they do (review 2026-12-02)."""
# ruff: noqa: F811

import os
import re
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from mcp import StdioServerParameters

from nexusai.api.app import create_app
from nexusai.kernel.config import Config
from nexusai.modules.agent.providers import TextChunk, ToolCall
from nexusai.modules.connectors import local
from test_agent_work import (  # noqa: F401
    Script,
    app_config,
    client,
    fake,
    script,
    wait,
)
from test_builtin_integrations import add, built_ins, said
from test_chat_engine import chat, new_session, status

FAKE = Path(__file__).with_name("fake_stdio_mcp.py")


@pytest.fixture(autouse=True)
def fake_servers(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    def start(identifier: str, home: Path, fields: Any = None) -> StdioServerParameters:
        # The environment is read when the program starts, so a test can change its tools.
        return StdioServerParameters(command=sys.executable, args=[str(FAKE)], env=dict(os.environ))

    monkeypatch.setattr(local, "command", start)
    monkeypatch.setattr(local, "available", lambda entry: True)
    yield
    local.servers.stop_all()


def _servers() -> local.Servers:
    found = local.Servers()
    found.given["stdio:fake"] = StdioServerParameters(
        command=sys.executable, args=[str(FAKE)], env=dict(os.environ)
    )
    return found


def _text(answer: Any) -> str:
    return str(answer.content[0].text)


def test_a_call_that_runs_out_of_time_stops_its_server_and_never_happens_late(
    tmp_path: Path,
) -> None:
    """Before, the agent heard "didn't answer" and the call still ran a moment later; a hung call
    kept every later one waiting. Now the server is stopped, so it can't act late, and the next
    call starts it fresh."""
    servers = _servers()
    mark = tmp_path / "mark"
    try:
        first = _text(
            servers.run("stdio:fake", lambda c: c.call_tool("click", {"target": "a"}), 30)
        )
        with pytest.raises(local.LocalTimedOut, match="may or may not have done this one"):
            servers.run(
                "stdio:fake",
                lambda c: c.call_tool("slow_mark", {"path": str(mark), "seconds": 8}),
                1,
            )
        assert not servers.running("stdio:fake")
        time.sleep(8.5)
        assert not mark.exists(), "the timed-out call ran after the agent was told it didn't"
        after = _text(
            servers.run("stdio:fake", lambda c: c.call_tool("click", {"target": "b"}), 30)
        )
        pid = re.compile(r"process (\d+)")
        assert "Call 1 in process" in after
        assert pid.findall(first) != pid.findall(after)
    finally:
        servers.stop_all()


def test_a_timeout_reaches_the_agent_as_timed_out_with_its_outcome_unknown(
    app_config: Config, script: Script, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It read as "unavailable" and "Nothing was changed" before, though the call may have run."""
    from nexusai.modules.connectors import module as connectors

    monkeypatch.setattr(connectors, "LOCAL_CALL_SECONDS", 1)
    with TestClient(create_app(app_config), base_url="http://127.0.0.1:4100") as client:
        add(client)
        session = new_session(client)
        script.replies = [
            [ToolCall("a", "mcp_browser_slow_mark", {"path": str(tmp_path / "m"), "seconds": 3})],
            [TextChunk("Ok.")],
        ]
        chat(client, session, "Mark it")
        wait(lambda: status(client, session) == "done", "the run")
        answer = said(script, 1)
        assert "didn't answer within 1 seconds" in answer
        assert "may or may not have done this one" in answer
        assert "Nothing was changed" not in answer


def test_a_held_servers_timeout_is_classed_as_timed_out(
    app_config: Config, monkeypatch: pytest.MonkeyPatch
) -> None:
    from types import SimpleNamespace

    from nexusai.modules.connectors import client as connector_client
    from nexusai.modules.connectors import module as connectors

    def slow(*_: Any, **__: Any) -> Any:
        raise connector_client.ConnectorUnavailable("It didn't answer.", timed_out=True)

    monkeypatch.setattr(connector_client, "call_tool", slow)
    tool = connectors.AgentTool(
        id="mcp_browser_click", name="click", description="", parameters={}, connector="browser",
        connector_name="Browser", url="local:browser", audience="internal", transport="local",
    )  # fmt: skip
    answer = connectors.call(SimpleNamespace(config=app_config), tool, {})  # type: ignore[arg-type]
    assert answer.failed == "timed_out"


def test_opening_nexusai_starts_no_held_server_until_one_is_used(
    app_config: Config, script: Script
) -> None:
    with TestClient(create_app(app_config), base_url="http://127.0.0.1:4100") as first:
        add(first)
    local.servers.stop_all()
    with TestClient(create_app(app_config), base_url="http://127.0.0.1:4100") as second:
        time.sleep(1.0)
        assert not local.servers.running("browser")
        assert built_ins(second)["browser"]["connector"]["state"] == "ok"
        session = new_session(second)
        script.replies = [
            [ToolCall("a", "mcp_browser_click", {"target": "Go"})],
            [TextChunk("Ok.")],
        ]
        chat(second, session, "Click Go")
        wait(lambda: status(second, session) == "done", "the run")
        assert "Call 1 in process" in said(script, 1)
        assert local.servers.running("browser")


def test_a_held_server_whose_tools_changed_takes_no_call_until_checked(
    client: TestClient, script: Script, monkeypatch: pytest.MonkeyPatch
) -> None:
    add(client)
    local.servers.stop_all()
    monkeypatch.setenv("FAKE_EXTRA_TOOL", "1")
    session = new_session(client)
    script.replies = [[ToolCall("a", "mcp_browser_click", {"target": "Go"})], [TextChunk("Ok.")]]
    chat(client, session, "Click Go")
    wait(lambda: status(client, session) == "done", "the run")
    assert "tools have changed" in said(script, 1)
    assert "Clicked" not in said(script, 1)
    connector = built_ins(client)["browser"]["connector"]
    assert connector["state"] == "changed"
    # What it has now is shown for the person to check.
    assert "extra" in {tool["name"] for tool in connector["tools"]}


def test_quitting_forgets_how_servers_start(app_config: Config, script: Script) -> None:
    # Review 2026-12-02: the module-wide holder kept the closed app's database after quitting.
    with TestClient(create_app(app_config), base_url="http://127.0.0.1:4100"):
        assert local.servers.starter is not None and local.servers.checker is not None
    assert local.servers.starter is None and local.servers.checker is None
