# ruff: noqa: F811
"""An agent is its file, as in Claude Code (docs/PLUGIN_AGENTS_HOOKS_PLAN.md, 2026-12-02): its
tools in Anthropic's names, the skills it starts with, its step limit and effort. And it's offered
work only when it can do it: Posty never hands a job to an agent with no tools for it."""

import dataclasses
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from nexusai.modules.agent import cards, plugins, tools
from nexusai.modules.agent import module as agent_module
from nexusai.modules.agent.providers import TextChunk, ToolCall
from nexusai.modules.connectors.module import AgentTool
from test_agent_work import (
    Script,
    app_config,  # noqa: F401
    client,  # noqa: F401
    fake,  # noqa: F401
    script,  # noqa: F401
)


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
def front(monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, dict[str, Any]]]:
    """Changes to agent files' frontmatter, by agent, on top of the real files."""
    changes: dict[str, dict[str, Any]] = {}
    real = plugins.agent_files

    def patched() -> dict[str, plugins.AgentFile]:
        found = dict(real())
        for name, change in changes.items():
            base = found.get(name) or plugins.AgentFile("test", name, "A test agent.", {}, "", "x")
            found[name] = dataclasses.replace(base, front={**base.front, **change})
        return found

    monkeypatch.setattr(plugins, "agent_files", patched)
    yield changes


def test_anthropics_tool_names_become_ours() -> None:
    spec = tools.file_tools("computer")
    assert spec is not None and spec.allowed is not None
    assert {"server:browser", "server:windows"} <= spec.allowed
    assert {
        "read_file",
        "list_files",
        "search_files",
        "load_skill",
        "read_skill_file",
    } <= spec.allowed
    # Reporting back is always there for an agent that takes tasks.
    assert {"team_close", "team_message", "team_inbox"} <= spec.allowed
    assert spec.servers == {"browser", "windows"} and spec.unknown == ()


def test_a_file_without_tools_has_every_tool_and_disallowed_ones_go(
    front: dict[str, dict[str, Any]],
) -> None:
    front["tester"] = {"disallowedTools": ["mcp__github", "Bash", "send_mail"]}
    spec = tools.file_tools("tester")
    assert spec is not None and spec.allowed is None
    assert {"server:github", "run_command", "send_mail"} <= spec.withheld
    assert tools.allowed_for("tester", "person", False) is None
    assert {"run_command", "send_mail"} <= tools.withheld_for("tester")
    front["other"] = {"tools": ["Read", "mcp__github__status", "NoSuchTool", "triage"]}
    other = tools.file_tools("other")
    assert other is not None and other.allowed is not None
    assert "server:github:status" in other.allowed and "record_triage" in other.allowed
    assert other.unknown == ("NoSuchTool",)


def test_a_single_server_tool_or_a_withheld_server_is_honoured(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    added = [
        fake_tool("github", "status"),
        fake_tool("github", "read_file"),
        fake_tool("browser", "browser_click"),
    ]
    monkeypatch.setattr(tools.connectors, "agent_tools", lambda ctx: added)
    ctx = agent_module.current().ctx

    def names(allowed: frozenset[str] | None, withheld: frozenset[str] = frozenset()) -> set[str]:
        built = tools.build_tools(ctx, "s", tools.RunControl(), allowed, withheld)
        return {tool.name for tool in built if tool.name.startswith("mcp_")}

    assert names(frozenset({"server:github:status"})) == {"mcp_github_status"}
    assert names(None, frozenset({"server:github"})) == {"mcp_browser_browser_click"}


def test_the_computer_agent_waits_until_browser_or_windows_is_added(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    ctx = agent_module.current().ctx
    db = agent_module.current().db
    monkeypatch.setattr(tools.connectors, "agent_tools", lambda ctx: [])
    reason = tools.waiting_reason(ctx, "computer")
    assert reason and "Browser" in reason and "Windows apps" in reason
    assert "@computer" not in cards.handovers(db, "session", {"computer": reason})
    # One of the two is enough.
    monkeypatch.setattr(
        tools.connectors, "agent_tools", lambda ctx: [fake_tool("browser", "browser_click")]
    )
    assert tools.waiting_reason(ctx, "computer") is None
    assert tools.waiting_reason(ctx, "mail") is None


def test_posty_isnt_offered_and_cant_hand_work_to_a_waiting_agent(
    client: TestClient, script: Script, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(tools.connectors, "agent_tools", lambda ctx: [])
    script.replies = [
        [
            ToolCall(
                "a",
                "team_assign",
                {
                    "to": "@computer",
                    "objective": "Fill in the leave form",
                    "expected_output": "The confirmation number",
                    "done_criteria": "The form is submitted",
                },
            )
        ],
        [TextChunk("ok")],
    ]
    session = client.post("/api/commands/session.create", json={}).json()["id"]
    with client.stream(
        "POST", "/api/sessions/chat", json={"id": session, "text": "Do it"}
    ) as reply:
        assert reply.status_code == 200
        list(reply.iter_lines())
    # The hand-over table has no row for it (the team list still names everyone).
    assert "| @computer |" not in str(script.requests[0].instructions)
    said = [message.text for message in script.requests[-1].messages if message.role == "tool"]
    assert any("@computer can't work now" in text and "Browser" in text for text in said)


def test_an_agent_files_skills_come_in_from_the_start_and_its_steps_are_capped(
    client: TestClient, script: Script, front: dict[str, dict[str, Any]]
) -> None:
    front["session"] = {"skills": ["meeting-prep"], "maxTurns": 7, "effort": "low"}
    script.replies = [[TextChunk("ok")]]
    session = client.post("/api/commands/session.create", json={}).json()["id"]
    with client.stream("POST", "/api/sessions/chat", json={"id": session, "text": "Hi"}) as reply:
        list(reply.iter_lines())
    told = str(script.requests[-1].instructions)
    assert "Skill (meeting-prep)" in told and "# Meeting prep" in told
    assert agent_module.current()._steps_for(session) == 7
