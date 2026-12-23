# ruff: noqa: F811
"""Built-in plugins that bring an integration's server and the skill for using it, and the Computer
agent (docs/BUILTIN_PLUGINS_SKILLS_PLAN.md, 2026-12-02).

The skill's rules come in by themselves whenever an agent has that server's tools, so a small
model without vision never uses the browser or the desktop without them. The skills are kept true
to the servers: every tool they name is in the server's own list (tests/fixtures/servers)."""

import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from nexusai.modules.agent import module as agent_module
from nexusai.modules.agent import plugins, skills, tools
from nexusai.modules.agent.providers import TextChunk
from nexusai.modules.connectors import local
from nexusai.modules.connectors.module import AgentTool
from test_agent_work import (
    Script,
    app_config,  # noqa: F401
    client,  # noqa: F401
    fake,  # noqa: F401
    script,  # noqa: F401
)

SERVERS = Path(__file__).parent / "fixtures" / "servers"
COMPANIONS = {"browser": "browser-use", "windows": "windows-use", "github": "github-use"}


def server_tools(name: str) -> set[str]:
    return set(json.loads((SERVERS / f"{name}.json").read_text("utf-8"))["tools"])


def skill_text(name: str) -> str:
    folder = next(folder for folder in plugins.skill_folders() if folder.name == name)
    return "\n".join(skills._read_folder(folder).values())


def test_each_built_in_server_has_one_plugin_and_a_skill_that_goes_with_it() -> None:
    pointed: dict[str, str] = {}
    for plugin in plugins.built_in():
        # mcp.json, not .mcp.json: packaging can drop hidden files, as with plugin.json.
        found = plugin.root.joinpath("mcp.json")
        if not found.is_file():
            continue
        for entry in json.loads(found.read_text("utf-8"))["mcpServers"].values():
            built_in = entry["nexusai"]["builtIn"]
            assert built_in not in pointed, f"{built_in} is in two plugins"
            pointed[built_in] = plugin.name
    assert set(pointed) == set(local.BY_ID), "every built-in server, and only those, has a plugin"
    for server, skill in COMPANIONS.items():
        parsed = skills.parse(
            skills._read_folder(
                next(folder for folder in plugins.skill_folders() if folder.name == skill)
            ),
            "built_in",
        )
        assert parsed.with_servers == (server,)
        assert pointed[server] == server


def test_the_browser_skill_names_only_the_browsers_own_tools() -> None:
    named = set(re.findall(r"\bbrowser_[a-z_]+\b", skill_text("browser-use")))
    assert named and named <= server_tools("browser"), named - server_tools("browser")
    # What a model without vision works from is in the rules.
    rules = skill_text("browser-use")
    for needed in (
        "browser_snapshot",
        "browser_find",
        "browser_fill_form",
        "browser_select_option",
    ):
        assert needed in rules


def test_the_windows_skill_names_only_windows_mcps_own_tools() -> None:
    known = server_tools("windows")
    text = skill_text("windows-use")
    # Windows-MCP's tools are capitalised words; each one the skill relies on must exist.
    for needed in ("Snapshot", "Click", "Type", "Scroll", "Shortcut", "App", "PowerShell", "Wait"):
        assert needed in known and needed in text
    assert "Registry" not in known, "left out by choice (2026-12-02)"
    # The mistake that started this: Set-Volume is for disks, and the skill says so.
    assert "Set-Volume is for disks" in text
    assert "volume.ps1" in skills._read_folder(
        next(folder for folder in plugins.skill_folders() if folder.name == "windows-use")
    )


def test_the_github_skill_names_its_status_tool() -> None:
    assert "status" in server_tools("github") and "run status" in skill_text("github-use")


def fake_tool(server: str, name: str) -> AgentTool:
    return AgentTool(
        id=f"mcp_{server}_{name}",
        name=name,
        description=f"{name} on {server}",
        parameters={"type": "object", "properties": {}},
        connector=server,
        connector_name=server.title(),
        url=f"local:{server}",
        audience="internal",
        transport="local",
    )


@pytest.fixture
def servers(monkeypatch: pytest.MonkeyPatch) -> list[AgentTool]:
    """Browser and GitHub added, as their tools reach the agents."""
    added = [fake_tool("browser", "browser_snapshot"), fake_tool("github", "status")]
    monkeypatch.setattr(tools.connectors, "agent_tools", lambda ctx: added)
    return added


def chat_once(client: TestClient, script: Script, text: str = "Hi") -> str:
    script.replies = [[TextChunk("ok")]]
    session = client.post("/api/commands/session.create", json={}).json()["id"]
    with client.stream("POST", "/api/sessions/chat", json={"id": session, "text": text}) as reply:
        assert reply.status_code == 200
        list(reply.iter_lines())
    return str(script.requests[-1].instructions)


def test_a_servers_rules_come_in_with_its_tools_without_load_skill(
    client: TestClient, script: Script, servers: list[AgentTool]
) -> None:
    told = chat_once(client, script)
    assert "How to use these tools (browser-use)" in told
    assert (
        "You read the page as text" in told
        and "browser_take_screenshot" in told
        and "forms.md" in told
    )
    assert "How to use these tools (github-use)" in told
    # Windows apps isn't added, so its rules aren't there; companions aren't in the skill list.
    assert "windows-use" not in told
    listed = told.split("Skills you can load", 1)[-1]
    assert "browser-use:" not in listed
    loads = {s["name"]: s for s in client.post("/api/queries/skills.list").json()["skills"]}
    assert loads["browser-use"]["loads"] == 1


def test_no_server_no_rules_and_a_skill_turned_off_stays_out(
    client: TestClient, script: Script, servers: list[AgentTool], monkeypatch: pytest.MonkeyPatch
) -> None:
    skills.set_enabled(agent_module.current().ctx, "browser-use", False)
    told = chat_once(client, script)
    assert "browser-use" not in told and "github-use" in told
    monkeypatch.setattr(tools.connectors, "agent_tools", lambda ctx: [])
    assert "How to use these tools" not in chat_once(client, script)


def test_the_computer_agent_gets_the_browser_and_desktop_only(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    added = [
        fake_tool("browser", "browser_click"),
        fake_tool("windows", "Snapshot"),
        fake_tool("github", "status"),
    ]
    monkeypatch.setattr(tools.connectors, "agent_tools", lambda ctx: added)
    allowed = tools.allowed_for("computer", "person", False)
    assert allowed is not None
    built = {
        tool.name
        for tool in tools.build_tools(agent_module.current().ctx, "s", tools.RunControl(), allowed)
    }
    assert {"mcp_browser_browser_click", "mcp_windows_Snapshot"} <= built
    assert "mcp_github_status" not in built
    # Nothing of the person's mail or work: it does browser and desktop jobs, and reports.
    assert not built & {"search_mail", "update_mail", "send_mail", "create_tasks"}
    assert {"ask_user", "team_close", "read_skill_file"} <= built


def test_posty_can_hand_the_computer_agent_longer_jobs(client: TestClient) -> None:
    from nexusai.modules.agent import cards

    db = agent_module.current().db
    assert "computer" in cards.card(db, "session").may_assign_to  # type: ignore[union-attr]
    table = cards.handovers(db, "session")
    assert "@computer" in table and "web form" in table


def test_posty_is_told_it_can_give_parallel_work_to_itself(client: TestClient) -> None:
    """Asked for two subagents, Posty gave a document review to @mail and @computer (2026-12-13):
    its table named only the specialists. The last row is now itself, for anything else."""
    from nexusai.modules.agent import cards

    db = agent_module.current().db
    last = cards.handovers(db, "session").splitlines()[-1]
    assert "subagents" in last and last.endswith("| @posty |")
    assert "subagents" not in cards.handovers(db, "computer")


def test_without_chrome_or_edge_the_browser_uses_another_chromium(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A Mac with only Arc, Dia and Comet couldn't start Browser at all (2026-12-03). It now uses
    plain Chromium or Brave, else the Chromium Playwright downloads; else it says what to install."""
    from nexusai.modules.connectors import local

    monkeypatch.setattr(local.platform, "system", lambda: "Darwin")
    monkeypatch.delenv("NEXUSAI_BROWSER_PATH", raising=False)
    monkeypatch.setattr(local.Path, "home", lambda: tmp_path)
    apps = {
        "/Applications/Google Chrome.app",
        "/Applications/Microsoft Edge.app",
        *local.OTHER_CHROMIUM,
    }
    real_exists = local.Path.exists
    monkeypatch.setattr(
        local.Path, "exists", lambda self: False if str(self) in apps else real_exists(self)
    )
    with pytest.raises(local.LocalUnavailable, match="Install either"):
        local._browser()
    for build in ("chromium-1208", "chromium-1248"):
        app = tmp_path / "Library/Caches/ms-playwright" / build / "chrome-mac-arm64"
        binary = app / "Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing"
        binary.parent.mkdir(parents=True)
        binary.write_text("")
    chosen = local._browser()
    assert chosen[0] == "--executable-path" and "chromium-1248" in chosen[1]
