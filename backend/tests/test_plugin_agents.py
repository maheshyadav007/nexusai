# ruff: noqa: F811
"""An installed plugin's agents join the team (docs/PLUGIN_AGENTS_HOOKS_PLAN.md step 3,
2026-12-02): a Claude Code agent file, with only a name and a description, becomes a team member
Posty hands work to; its answer is its report; the person can @ it; it leaves with its plugin."""

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from nexusai.modules.agent import cards, installs, skills, tools
from nexusai.modules.agent import module as agent
from nexusai.modules.agent.providers import TextChunk, ToolCall
from nexusai.modules.connectors import local
from test_agent_work import wait
from test_team import (
    TeamScript,
    chat,
    client,  # noqa: F401
    lead,
    post,
    script,  # noqa: F401
    task_row,
)

REVIEWER = """---
name: reviewer
description: Reviews contracts for missing dates and risky clauses. Use proactively for any contract.
hooks:
  PreToolUse: []
permissionMode: bypassPermissions
---
You review contracts. Say plainly what's wrong and what's fine.
"""


def install(ctx: Any) -> None:
    installs.propose_files(
        ctx,
        {
            ".claude-plugin/plugin.json": json.dumps({"name": "legal", "version": "1.0.0"}),
            "agents/reviewer.md": REVIEWER,
        },
        "a folder",
        "person",
    )


def test_a_plugin_that_brings_only_an_agent_installs_and_it_joins_the_team(
    client: TestClient, script: TeamScript
) -> None:
    db = agent.current().db
    install(agent.current().ctx)
    found = wait(lambda: cards.card(db, "legal:reviewer"), "the agent's card")
    assert found.kind == "plugin" and found.handle == "legal-reviewer"
    assert found.talks_to_person is False and "assign" in found.accepts
    assert found.role.startswith("Reviews contracts for missing dates")
    # Anthropic's naming and our handle both reach it.
    assert cards.resolve(db, "@legal:reviewer") == found
    assert cards.resolve(db, "@legal-reviewer") == found
    # What Claude Code ignores in a plugin's agent is ignored here too.
    from nexusai.modules.agent import plugins

    front = plugins.agent_files()["legal:reviewer"].front
    assert "hooks" not in front and "permissionMode" not in front
    # No tools listed: every tool, as Anthropic does (the person's permissions still apply).
    assert tools.allowed_for("legal:reviewer", "assign", False) is None
    # The screens get it with the other agents (the contract once allowed only two kinds).
    listed = client.post("/api/queries/agents.cards").json()["cards"]
    shown = next(card for card in listed if card["id"] == "legal:reviewer")
    assert shown["kind"] == "plugin" and shown["handle"] == "legal-reviewer"
    # Posty is offered it, from its description.
    assert "| Reviews contracts" in cards.handovers(db, "session") and "@legal-reviewer" in (
        cards.handovers(db, "session")
    )


def test_posty_hands_it_a_task_and_its_answer_is_the_report(
    client: TestClient, script: TeamScript
) -> None:
    db = agent.current().db
    install(agent.current().ctx)
    wait(lambda: cards.card(db, "legal:reviewer"), "the agent's card")
    session = post(client, "session.create")["id"]
    script.say(
        lead(),
        [
            ToolCall(
                "a",
                "team_assign",
                {
                    "to": "@legal-reviewer",
                    "objective": "Review the supplier contract",
                    "expected_output": "What's wrong and what's fine",
                    "done_criteria": "Every clause looked at",
                },
            )
        ],
        [TextChunk("Asked the reviewer.")],
        [ToolCall("v", "team_close", {"task": 1, "action": "verify", "outcome": "Read it"})],
        [TextChunk("The contract needs a date in clause 4.")],
    )
    # A Claude Code agent just answers; it never calls team_close.
    script.say("Reviewer", [TextChunk("Clause 4 has no date. The rest is fine.")])
    chat(client, session, "Have the contract reviewed")
    task = wait(lambda: db.fetch_all("SELECT * FROM team_tasks"), "task")[0]
    assert task["owner"] == "legal:reviewer"
    wait(lambda: task_row(task["id"])["state"] in {"reported", "verified"} or None, "report", 20)
    assert task_row(task["id"])["outcome"] == "Clause 4 has no date. The rest is fine."
    wait(lambda: task_row(task["id"])["state"] == "verified" or None, "verified", 20)


def test_it_leaves_when_its_plugin_is_turned_off_or_removed(
    client: TestClient, script: TeamScript
) -> None:
    db = agent.current().db
    install(agent.current().ctx)
    wait(lambda: cards.card(db, "legal:reviewer"), "the agent's card")
    assert client.post(
        "/api/commands/plugins.setEnabled", json={"name": "legal", "enabled": False}
    ).is_success
    wait(lambda: cards.card(db, "legal:reviewer") is None or None, "the card to go")
    assert "@legal-reviewer" not in cards.handovers(db, "session")
    client.post("/api/commands/plugins.setEnabled", json={"name": "legal", "enabled": True})
    wait(lambda: cards.card(db, "legal:reviewer"), "the card back")
    assert client.post("/api/commands/plugins.remove", json={"name": "legal"}).is_success
    wait(lambda: cards.card(db, "legal:reviewer") is None or None, "the card gone")


def test_the_person_can_call_it_directly_with_an_at(client: TestClient, script: TeamScript) -> None:
    # Decided 2026-12-02: plugin agents work through Posty, and the person may @ one themselves.
    install(agent.current().ctx)
    wait(lambda: cards.card(agent.current().db, "legal:reviewer"), "the agent's card")
    for addressed in ("@legal-reviewer", "@legal:reviewer"):
        script.say("Reviewer", [TextChunk("Looks fine.")])
        session = post(client, "session.create")["id"]
        chat(client, session, f"{addressed} check this clause")
        assert script.requests[-1][0] == "Reviewer", addressed


DRAFTER = """---
name: drafter
description: Drafts NDAs from a template.
tools: Read, NotebookEdit
---
You draft NDAs.
"""


def test_its_plugin_page_lists_each_agent_with_its_state(
    client: TestClient, script: TeamScript
) -> None:
    installs.propose_files(
        agent.current().ctx,
        {
            ".claude-plugin/plugin.json": json.dumps({"name": "legal", "version": "1.0.0"}),
            "agents/reviewer.md": REVIEWER,
            "agents/drafter.md": DRAFTER,
        },
        "a folder",
        "person",
    )
    wait(lambda: cards.card(agent.current().db, "legal:drafter"), "the agents' cards")
    plugin = next(p for p in client.post("/api/queries/plugins.list").json()["plugins"])
    listed = {a["id"]: a for a in plugin["agents"]}
    assert (
        listed["legal:reviewer"]["enabled"]
        and listed["legal:reviewer"]["handle"] == "legal-reviewer"
    )
    # A Claude Code tool NexusAI doesn't have is named on the page; it works without it.
    assert listed["legal:drafter"]["unknown_tools"] == ["NotebookEdit"]


def test_an_agent_switched_off_is_not_offered_reached_or_handed_work(
    client: TestClient, script: TeamScript
) -> None:
    db = agent.current().db
    install(agent.current().ctx)
    wait(lambda: cards.card(db, "legal:reviewer"), "the agent's card")
    assert client.post(
        "/api/commands/agents.setEnabled", json={"id": "legal:reviewer", "enabled": False}
    ).is_success
    found = cards.card(db, "legal:reviewer")
    assert found is not None and not found.enabled
    assert "@legal-reviewer" not in cards.handovers(db, "session")
    assert cards.addressed(db, "@legal-reviewer hi")[0] is None
    shown = next(
        a
        for p in client.post("/api/queries/plugins.list").json()["plugins"]
        for a in p["agents"]
        if a["id"] == "legal:reviewer"
    )
    assert shown["enabled"] is False
    # On again: back on the team.
    client.post("/api/commands/agents.setEnabled", json={"id": "legal:reviewer", "enabled": True})
    assert "@legal-reviewer" in cards.handovers(db, "session")


def test_agents_the_app_needs_cant_be_switched_off(client: TestClient) -> None:
    for essential in ("session", "mail"):
        refused = client.post(
            "/api/commands/agents.setEnabled", json={"id": essential, "enabled": False}
        )
        assert refused.status_code == 422, essential


def test_the_built_in_plugins_list_their_server_skills_and_agents(client: TestClient) -> None:
    listed = {p["name"]: p for p in client.post("/api/queries/plugins.builtIn").json()["plugins"]}
    assert set(listed) == {"browser", "windows", "github", "computer"}
    assert listed["browser"]["server"] == "browser" and listed["browser"]["skills"] == [
        "browser-use"
    ]
    assert "Microsoft" in listed["browser"]["by"]
    computer = listed["computer"]
    assert computer["server"] is None and [a["id"] for a in computer["agents"]] == ["computer"]
    # Nothing added here, so it says why it can't work yet.
    assert "Browser" in computer["agents"][0]["waiting"]
    # Its files can be read on its page.
    paths = client.post("/api/queries/plugins.files", json={"name": "browser"}).json()["paths"]
    assert "skills/browser-use/SKILL.md" in paths


def test_a_plugins_skills_reach_its_own_agents_and_a_missing_one_is_said(
    client: TestClient, script: TeamScript
) -> None:
    ctx = agent.current().ctx

    def file(name: str, needs: str) -> str:
        return f"---\nname: {name}\ndescription: Makes pages.\nskills: {needs}\n---\nDesign.\n"

    found = installs.propose_files(
        ctx,
        {
            ".claude-plugin/plugin.json": json.dumps({"name": "studio", "version": "1.0.0"}),
            "agents/designer.md": file("designer", "theme"),
            "agents/builder.md": file("builder", "theme, motion"),
            "skills/theme/SKILL.md": "---\nname: theme\ndescription: Colours.\n---\nUse ink.\n",
            "skills/empty/SKILL.md": "---\nname: empty\ndescription: Nothing.\n---\n",
        },
        "a folder",
        "person",
    )
    done = installs.one_step(ctx, found)
    assert any("motion" in line and "builder" in line for line in done.skipped)
    assert any("no instructions" in line for line in done.skipped)
    for who in ("studio:designer", "studio:builder"):
        assert "Use ink." in skills.load(ctx, "s", who, "theme")
    # Another agent still doesn't get it.
    assert "No skill called theme" in skills.load(ctx, "s", "mail", "theme")


def test_a_run_that_resized_the_browser_puts_it_back(monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[Any] = []

    class Held:
        def call_tool(self, name: str, arguments: dict[str, Any]) -> None:
            asked.append((name, arguments))

    monkeypatch.setattr(local.servers, "running", lambda _: True)
    monkeypatch.setattr(local.servers, "run", lambda _, work, seconds: work(Held()))
    local.restore_browser()
    assert asked == [("browser_resize", {"width": 1280, "height": 720})]
