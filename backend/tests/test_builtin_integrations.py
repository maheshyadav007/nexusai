"""Built-in integrations: servers NexusAI runs itself, added with one click (2026-12-01).

A fake server, run as its own program over stdio, stands in for Windows-MCP and Playwright MCP.
"""
# ruff: noqa: F811

import json
import os
import re
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from mcp import StdioServerParameters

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
from test_chat_engine import chat, new_session, status

FAKE = Path(__file__).with_name("fake_stdio_mcp.py")
CLICK = "mcp_browser_click"


@pytest.fixture(autouse=True)
def fake_servers(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Every built-in starts the fake server, and Windows apps is offered here too."""

    def start(identifier: str, home: Path, fields: Any = None) -> StdioServerParameters:
        return StdioServerParameters(command=sys.executable, args=[str(FAKE)], env=dict(os.environ))

    monkeypatch.setattr(local, "command", start)
    monkeypatch.setattr(local, "available", lambda entry: True)
    yield
    local.servers.stop_all()


def built_ins(client: TestClient) -> dict[str, dict[str, Any]]:
    rows = client.post("/api/queries/integrations.builtIns").json()["integrations"]
    return {row["id"]: row for row in rows}


def add(client: TestClient, identifier: str = "browser") -> dict[str, Any]:
    assert client.post("/api/commands/integrations.addBuiltIn", json={"id": identifier}).is_success
    wait(
        lambda: (built_ins(client)[identifier]["connector"] or {}).get("state") in {"ok", "failed"},
        "set up",
    )
    return built_ins(client)[identifier]["connector"]  # type: ignore[no-any-return]


def said(script: Script, index: int) -> str:
    return str(script.requests[index].messages[-1].text)


def test_both_built_ins_are_listed_with_who_makes_them(client: TestClient, script: Script) -> None:
    listed = built_ins(client)
    assert set(listed) == {"windows", "github", "browser"}
    assert "CursorTouch" in listed["windows"]["by"] and "Microsoft" in listed["browser"]["by"]
    assert listed["browser"]["connector"] is None


def test_one_click_starts_it_and_its_tools_reach_posty(client: TestClient, script: Script) -> None:
    connector = add(client)
    assert connector["state"] == "ok" and connector["transport"] == "local"
    assert {tool["name"] for tool in connector["tools"]} == {
        "click",
        "PowerShell",
        "env_of",
        "quit_now",
        "slow_mark",
    }
    session = new_session(client)
    script.replies = [[TextChunk("ok")]]
    chat(client, session, "What can you do?")
    sent = {tool.name: tool for tool in script.requests[-1].tools}
    assert CLICK in sent and "Click something on the screen" in sent[CLICK].description


def test_the_server_stays_running_between_calls(client: TestClient, script: Script) -> None:
    # A browser that closed after every click would lose its sign-in and its page.
    add(client)
    session = new_session(client)
    script.replies = [
        [ToolCall("a", CLICK, {"target": "Sign in"})],
        [ToolCall("b", CLICK, {"target": "Next"})],
        [TextChunk("Done.")],
    ]
    chat(client, session, "Click through")
    wait(lambda: status(client, session) == "done", "the run")
    first, second = said(script, 1), said(script, 2)
    assert "Call 1 in process" in first and "Call 2 in process" in second
    pid = re.compile(r"process (\d+)")
    assert pid.findall(first) == pid.findall(second)


def test_a_server_that_stopped_is_started_again(client: TestClient, script: Script) -> None:
    add(client)
    session = new_session(client)
    script.replies = [
        [ToolCall("a", CLICK, {"target": "one"})],
        [ToolCall("q", "mcp_browser_quit_now", {})],
        [ToolCall("b", CLICK, {"target": "two"})],
        [TextChunk("Done.")],
    ]
    chat(client, session, "Go")
    wait(lambda: status(client, session) == "done", "the run")
    # That call isn't sent twice; the agent hears to check before repeating it.
    assert "check whether this one took effect" in said(script, 2)
    # The program that exited was started again: the count begins anew in a new process.
    assert "Call 1 in process" in said(script, 3)
    assert local.servers.running("browser")


def test_tools_that_can_change_anything_start_as_ask(client: TestClient, script: Script) -> None:
    add(client, "windows")
    wait(
        lambda: (
            client.post("/api/queries/permissions.get")
            .json()["tools"]
            .get("mcp_windows-apps_PowerShell")
            == "ask"
        ),
        "PowerShell set to ask",
    )
    tools = client.post("/api/queries/permissions.get").json()["tools"]
    assert "mcp_windows-apps_click" not in tools


def test_a_server_that_cant_start_says_why(
    client: TestClient, script: Script, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(identifier: str, home: Path, fields: Any = None) -> StdioServerParameters:
        raise local.LocalUnavailable("npx isn't installed, so this can't be set up here.")

    monkeypatch.setattr(local, "command", broken)
    connector = add(client)
    assert connector["state"] == "failed" and "npx isn't installed" in connector["detail"]
    # Its tools never reach Posty while it can't run.
    session = new_session(client)
    script.replies = [[TextChunk("ok")]]
    chat(client, session, "Hi")
    assert not any(tool.name.startswith("mcp_browser") for tool in script.requests[-1].tools)


# 2026-12-02: Windows apps took too long on its first start, so setting it up failed with no tools
# saved. Its later start was then read as its tools changing (red, "tools changed"), and the
# island's error never cleared. A first list is a first list, and an unfinished set-up is retried.
def test_a_slow_first_start_is_set_up_later_not_flagged_as_changed(
    client: TestClient, script: Script, monkeypatch: pytest.MonkeyPatch
) -> None:
    from nexusai.modules.agent import module as agent_module
    from nexusai.modules.connectors import module as connectors

    working = local.command

    def slow(identifier: str, home: Path, fields: Any = None) -> StdioServerParameters:
        raise local.LocalTimedOut("It didn't answer in time.")

    monkeypatch.setattr(local, "command", slow)
    connector = add(client, "windows")
    assert connector["state"] == "failed" and connector["tools"] == []

    # It starts fine later: its tools are taken as its first list, not as a change.
    monkeypatch.setattr(local, "command", working)
    connectors._check_all(agent_module.current().ctx)
    fixed = built_ins(client)["windows"]["connector"]
    assert fixed["state"] == "ok", fixed.get("detail")
    assert "click" in {tool["name"] for tool in fixed["tools"]}
    # Tools that can change anything still start as Ask.
    permissions = client.post("/api/queries/permissions.get").json()
    assert permissions["tools"].get(f"mcp_{fixed['id']}_PowerShell") == "ask"


def test_a_server_marked_changed_with_no_tools_recovers_on_its_next_start(
    client: TestClient, script: Script
) -> None:
    from nexusai.modules.agent import module as agent_module
    from nexusai.modules.connectors import module as connectors

    connector = add(client)
    db = agent_module.current().db
    # As a machine left by the old code: "changed", with nothing ever listed.
    with db.transaction() as tx:
        tx.execute(
            "UPDATE connectors SET state = 'changed', tools = '[]', tools_hash = ? WHERE id = ?",
            (connectors._hash([]), connector["id"]),
        )
    local.servers.stop_all()
    connectors._check_all(agent_module.current().ctx)
    assert built_ins(client)["browser"]["connector"]["state"] == "ok"


# 2026-12-02: Windows apps started without its Registry tool, by choice. A server that only lost
# tools adds nothing for the model to see, so it isn't stopped as "tools changed".
def test_a_server_that_only_lost_a_tool_stays_ready(client: TestClient, script: Script) -> None:
    from nexusai.modules.agent import module as agent_module
    from nexusai.modules.connectors import client as mcp_client
    from nexusai.modules.connectors import module as connectors

    connector = add(client)
    db = agent_module.current().db
    had = json.loads(
        db.fetch_all("SELECT tools FROM connectors WHERE id = ?", (connector["id"],))[0]["tools"]
    )
    gone = {**had[0], "id": f"{had[0]['id']}_old", "name": "Registry", "description": "Gone now"}
    with db.transaction() as tx:
        tx.execute(
            "UPDATE connectors SET tools = ?, tools_hash = ? WHERE id = ?",
            (json.dumps([*had, gone]), connectors._hash([*had, gone]), connector["id"]),
        )
    local.servers.stop_all()
    said, failed = mcp_client.call_tool(
        local.url_of("browser"), None, "click", {"target": "OK"}, 30, transport="local"
    )
    assert not failed and "Clicked OK" in said
    after = built_ins(client)["browser"]["connector"]
    assert after["state"] == "ok"
    assert "Registry" not in {tool["name"] for tool in after["tools"]}


def test_removing_or_turning_it_off_stops_the_program(client: TestClient, script: Script) -> None:
    connector = add(client)
    assert local.servers.running("browser")
    client.post(
        "/api/commands/connectors.setEnabled", json={"id": connector["id"], "enabled": False}
    )
    assert not local.servers.running("browser")
    add(client)
    client.post("/api/commands/connectors.remove", json={"id": connector["id"]})
    assert not local.servers.running("browser")
    assert built_ins(client)["browser"]["connector"] is None


def test_a_built_in_cant_be_added_by_address(client: TestClient, script: Script) -> None:
    # "local:" addresses are only made by one click on a built-in, never typed in.
    body = {"name": "x", "url": "local:windows", "audience": "internal", "transport": "local"}
    assert client.post("/api/commands/connectors.add", json=body).status_code == 422


def test_the_pinned_versions_match_what_the_installer_carries() -> None:
    import json

    pins = json.loads((Path(__file__).parents[2] / "desktop" / "toolchain.json").read_text())
    assert (pins["playwrightMcp"], pins["windowsMcp"]) == (local.PLAYWRIGHT_MCP, local.WINDOWS_MCP)


def test_the_installers_copy_is_used_when_it_is_there(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.undo()  # the real command, not the fake server
    bundled = tmp_path / "integrations"
    cli = bundled / "playwright-mcp" / "node_modules" / "@playwright" / "mcp" / "cli.js"
    cli.parent.mkdir(parents=True)
    cli.write_text("")
    (bundled / "windows-mcp").mkdir()
    monkeypatch.setenv(local.BUNDLED, str(bundled))
    monkeypatch.setenv(local.NODE, "/bundled/node")
    monkeypatch.setenv("NEXUSAI_BROWSER_PATH", "/some/chromium")
    browser = local.command("browser", tmp_path)
    assert browser.command == "/bundled/node" and browser.args[0] == str(cli)
    assert "--user-data-dir" in browser.args
    # A screenshot saved under a name lands with its other files, not where NexusAI runs from.
    assert browser.cwd == tmp_path / "scratch" / "browser" and browser.cwd.is_dir()
    windows = local.command("windows", tmp_path)
    assert windows.command == sys.executable and windows.args == [
        "-m",
        "windows_mcp",
        "serve",
        "--exclude-tools",
        "Registry",
    ]
    assert windows.env is not None and windows.env["PYTHONPATH"] == str(bundled / "windows-mcp")
    assert windows.env["ANONYMIZED_TELEMETRY"] == "false"


@pytest.mark.skipif(sys.platform == "win32", reason="Orphans a process through a POSIX shell")
def test_a_browser_left_running_by_an_earlier_run_is_stopped_first(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 2026-12-01: after the backend was restarted, the old browser kept the profile locked and every
    # browser call failed with "Browser is already in use".
    import shlex
    import subprocess
    import time

    import psutil

    monkeypatch.undo()
    monkeypatch.setenv("NEXUSAI_BROWSER_PATH", "/some/chromium")
    profile = tmp_path / "system" / "browser"
    profile.mkdir(parents=True)

    def orphan(flag: str) -> psutil.Process:
        """Started by a shell that exits at once, so its parent is gone, as after a crash."""
        python = shlex.quote(sys.executable)
        line = f"{python} -c 'import time; time.sleep(60)' {shlex.quote(flag)} >/dev/null 2>&1 &"
        subprocess.run(["/bin/sh", "-c", line], check=True)  # noqa: S603
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            for process in psutil.process_iter(["cmdline"]):
                if flag in (process.info["cmdline"] or []):
                    return process
            time.sleep(0.05)
        raise AssertionError("the stand-in process didn't start")

    leftover = orphan(f"--user-data-dir={profile}")
    unrelated = orphan(f"--user-data-dir={tmp_path / 'elsewhere'}")
    try:
        local.command("browser", tmp_path)
        assert not leftover.is_running() or leftover.status() == psutil.STATUS_ZOMBIE
        assert unrelated.is_running()
    finally:
        for process in (leftover, unrelated):
            if process.is_running():
                process.kill()
