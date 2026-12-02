# ruff: noqa: F811
"""What an agent is sent when work is handed to it (prompt audit, TODO 49, 2026-12-02)."""

import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from nexusai.modules.agent import cards, installs, tools
from nexusai.modules.agent import module as agent
from nexusai.modules.agent.providers import ModelRequest, TextChunk, ToolCall
from nexusai.modules.connectors.module import AgentTool
from test_agent_work import wait
from test_team import (
    TeamScript,
    chat,
    client,  # noqa: F401
    lead,
    post,
    script,  # noqa: F401
)

BROWSER = json.loads((Path(__file__).parent / "fixtures/servers/browser.json").read_text())["tools"]
ASSIGN = {
    "objective": "Fill in the leave form on the HR portal for 3 to 5 January",
    "expected_output": "The confirmation number",
    "done_criteria": "The form is submitted",
}


def browser_tools(monkeypatch: pytest.MonkeyPatch) -> None:
    added = [
        AgentTool(
            id=f"mcp_browser_{n}",
            name=n,
            description=f"{n} tool",
            parameters={"type": "object", "properties": {}},
            connector="browser",
            connector_name="Browser",
            url="local:browser",
            audience="internal",
            transport="local",
        )
        for n in BROWSER
    ]
    monkeypatch.setattr(tools.connectors, "agent_tools", lambda ctx: added)


def handed(
    client: TestClient, script: TeamScript, to: str, speaker: str, text: str
) -> ModelRequest:
    """The first request the agent `to` gets after Posty gives it a task."""
    session = post(client, "session.create")["id"]
    script.say(
        lead(),
        [ToolCall("a", "team_assign", {**ASSIGN, "to": to})],
        [TextChunk("Asked.")],
        [TextChunk("Done.")],
    )
    script.say(speaker, [TextChunk("Working on it.")])
    chat(client, session, text)
    return wait(lambda: [r for s, r in script.requests if s == speaker], speaker, 20)[0]


def names(request: ModelRequest) -> set[str]:
    return {tool.name for tool in request.tools}


def test_the_computer_agent_starts_with_its_browser_tools(
    client: TestClient, script: TeamScript, monkeypatch: pytest.MonkeyPatch
) -> None:
    """B5: it was given the lead's starting set, so it began with 6 tools and none of the
    browser's, though that's its whole job. B8: the due time was UTC with microseconds."""
    browser_tools(monkeypatch)
    sent = handed(client, script, "@computer", "Computer agent", "Apply for leave 3-5 Jan")
    assert {f"mcp_browser_{n}" for n in BROWSER} <= names(sent)
    assert {"read_skill_file", "load_skill", "team_close"} <= names(sent)
    assert "Your other tools" not in sent.instructions
    contract = next(m.text for m in sent.messages if "Objective:" in m.text)
    due = re.search(r"Due: (.+)\.", contract)
    assert (
        due
        and "+00:00" not in due.group(1)
        and re.match(r"\w+day \d\d \w+ \d{4} \d\d:\d\d", due.group(1))
    )


REVIEWER = """---
name: reviewer
description: Reviews contracts for missing dates and risky clauses.
tools: Read, Grep
---
You review contracts.
"""


def test_an_installed_agent_has_what_its_file_lists_and_what_the_team_needs(
    client: TestClient, script: TeamScript
) -> None:
    """B6: an agent file's tools list dropped find_tools and load_skill, so it couldn't load the
    tools it was told were \"not loaded yet\", nor the skill its prompt offered."""
    installs.propose_files(
        agent.current().ctx,
        {
            ".claude-plugin/plugin.json": json.dumps({"name": "legal", "version": "1.0.0"}),
            "agents/reviewer.md": REVIEWER,
        },
        "a folder",
        "person",
    )
    wait(lambda: cards.card(agent.current().db, "legal:reviewer"), "card")
    sent = handed(client, script, "@legal-reviewer", "Reviewer", "Review the contract")
    assert {"read_file", "search_files", "load_skill", "team_close"} <= names(sent)
    assert "Your other tools" not in sent.instructions
    assert "working-with-the-team" in sent.instructions


def test_a_switched_off_agent_is_not_on_anyones_team(
    client: TestClient, script: TeamScript
) -> None:
    """B1: who_you_are listed every card, switched off or not."""
    db = agent.current().db
    post(client, "agents.setEnabled", {"id": "routines", "enabled": False})
    who = cards.who_you_are(db, "session")
    assert "Routines agent (@routines)" not in who
    assert "@routines" not in who.split("You may give tasks to:")[1].split("\n")[0]
    # B10: its job is still named, as off, so Posty says so rather than hand it over.
    assert "@routines's, which the person switched off" in who
    on = cards.who_you_are(db, "session", waiting={"computer": "it needs Browser"})
    assert "@computer" not in on.split("You may give tasks to:")[1].split("\n")[0]
