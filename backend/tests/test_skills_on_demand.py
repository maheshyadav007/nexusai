# ruff: noqa: F811
"""Only the skills that fit a message sit in the prompt; find_tools finds the rest (TOOLS_PLAN §3)."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from nexusai.modules.agent import skills
from nexusai.modules.agent.providers import ToolCall
from test_agent_work import (
    Script,
    app_config,  # noqa: F401
    client,  # noqa: F401
    fake,  # noqa: F401
    script,  # noqa: F401
)
from test_chat_engine_tools import use_tool

DESCRIBED = {
    "release-notes": "Write release notes users can read",
    "brand-voice": "Keep the company's tone in drafts",
    "expense-report": "Fill the monthly expense report from receipts",
    "bug-triage": "Sort bug reports by how bad they are",
    "meeting-minutes": "Turn meeting notes into minutes",
    "travel-booking": "Plan and book work travel",
    "code-review": "Review a pull request",
    "working-with-the-team": "Hand work to another agent and follow it",
}


def made(names: list[str]) -> list[skills.Skill]:
    return [
        skills.Skill(name, DESCRIBED[name], ("all",), (), "Do it well.", {}, "test", "hash")
        for name in names
    ]


@pytest.fixture
def installed(monkeypatch: pytest.MonkeyPatch) -> list[skills.Skill]:
    found = made(list(DESCRIBED))
    monkeypatch.setattr(skills, "available", lambda *_: found)
    return found


def test_a_message_lists_only_the_skills_that_fit_and_the_ones_always_needed(
    client: TestClient, installed: list[skills.Skill]
) -> None:
    from nexusai.modules.agent.module import current

    lines = skills.index(current().ctx, "session", "Can you write the release notes for 2.4?")
    names = [line.split(":")[0] for line in lines if not line.startswith("(")]
    assert "release-notes" in names and "working-with-the-team" in names
    assert len(names) <= skills.SHOWN_AT_MOST + len(skills.ALWAYS_LISTED)
    assert "travel-booking" not in names
    assert (
        lines[-1].startswith(f"({len(installed) - len(names)} more skills")
        and "find_tools" in lines[-1]
    )


def test_with_only_a_few_skills_all_are_listed(client: TestClient, monkeypatch: Any) -> None:
    from nexusai.modules.agent.module import current

    few = made(["release-notes", "brand-voice", "code-review"])
    monkeypatch.setattr(skills, "available", lambda *_: few)
    lines = skills.index(current().ctx, "session", "anything")
    assert [line.split(":")[0] for line in lines] == ["release-notes", "brand-voice", "code-review"]


def test_find_tools_finds_a_skill_that_isnt_listed(
    client: TestClient, script: Script, installed: list[skills.Skill]
) -> None:
    found = use_tool(client, script, ToolCall("f", "find_tools", {"query": "book travel for work"}))
    assert "Skill travel-booking: Plan and book work travel" in found and "load_skill" in found
