# ruff: noqa: F811
"""The NexusAI guide (TODO item 14): pages on how the app works, shipped as the built-in skill
`nexusai-guide`, that Posty and the Routines agent read to answer "how do I…" and to find another
way when a tool fails.

The guide is only worth having while it's true, so these tests tie it to the code: every agent
tool has a line in it, and every tool, argument, app command and Settings section it names exists.
A tool added or renamed without its line fails here."""

import json
import re
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from nexusai.modules.agent import app_commands, skills, tools
from nexusai.modules.agent import module as agent_module
from nexusai.modules.agent.providers import TextChunk, ToolCall
from test_agent_work import (
    app_config,  # noqa: F401
    client,  # noqa: F401
    fake,  # noqa: F401
    script,  # noqa: F401
)

ROOT = Path(__file__).resolve().parents[2]
GUIDE = ROOT / "backend/src/nexusai/modules/agent/builtin_plugins/nexusai/skills/nexusai-guide"
PAGES = sorted((GUIDE / "pages").glob("*.md"))
TICKED = re.compile(r"`([^`\n]+)`")
TOOL_LIKE = re.compile(r"^[a-z]+(?:_[a-z]+)+$")
COMMAND_LIKE = re.compile(r"^[a-z]+\.[a-zA-Z]+(?:\.[a-zA-Z]+)?$")
SETTINGS_PLACE = re.compile(r"(?:Settings|Back office) › (.{1,60})")


def _every_tool() -> dict[str, Any]:
    """Every tool any agent can be given, as the permissions test finds them."""
    ctx = agent_module.current().ctx
    control = tools.RunControl()
    found = {tool.name: tool for tool in tools.build_tools(ctx, "s", control)}
    only = frozenset(tools.MAIL_AGENT_ONLY | tools.BRIEF_AGENT_ONLY | tools.BRIEF_TOOLS)
    found |= {tool.name: tool for tool in tools.build_tools(ctx, "s", control, allowed=only)}
    return found


def _arguments(found: dict[str, Any]) -> set[str]:
    names: set[str] = set()
    for tool in found.values():
        if tool.args_schema is not None:
            names |= set(tool.args_schema.model_json_schema().get("properties") or {})
    return names


def _text(path: Path) -> str:
    return path.read_text("utf-8")


def test_every_page_is_listed_and_every_listed_page_is_there() -> None:
    listed = set(re.findall(r"`(pages/[a-z-]+\.md)`", _text(GUIDE / "SKILL.md")))
    shipped = {f"pages/{page.name}" for page in PAGES}
    assert listed == shipped, (
        f"Listed but missing: {listed - shipped}; not listed: {shipped - listed}"
    )


def test_each_page_says_what_it_is_and_reads_as_written() -> None:
    for page in PAGES:
        text = _text(page)
        assert re.match(r"---\ntitle: .+\ndescription: .+\n---\n# ", text), page.name


def test_every_agent_tool_has_a_line_in_the_guide(client: TestClient) -> None:
    named = set(TICKED.findall(_text(GUIDE / "pages/tools.md")))
    missing = sorted(set(_every_tool()) - named)
    assert not missing, f"Add these to pages/tools.md: {missing}"


def test_every_name_the_guide_gives_exists(client: TestClient) -> None:
    found = _every_tool()
    known = set(found) | _arguments(found)
    strings = json.loads((ROOT / "frontend/ui/strings/en.json").read_text("utf-8")).values()
    # Labels the app shows, short enough to be a section's name.
    labels = {s for s in strings if s[:1].isupper() and len(s.split()) <= 4 and "{" not in s}
    # A section named after the lead agent ("How {agent} thinks") is written with its name.
    labels |= {s.replace("{agent}", "{{agent.session.name}}") for s in strings if "{agent}" in s}
    wrong: list[str] = []
    for path in [GUIDE / "SKILL.md", *PAGES]:
        text = _text(path)
        for name in TICKED.findall(text):
            if TOOL_LIKE.match(name) and name not in known:
                wrong.append(f"{path.name}: tool or argument {name}")
            if COMMAND_LIKE.match(name) and name not in app_commands.ALLOWED:
                wrong.append(f"{path.name}: app command {name}")
        # "Settings › Privacy › Tool permissions": the section's label starts it. Back office's
        # places are checked the same way (2026-12 look).
        for rest in SETTINGS_PLACE.findall(text):
            if not any(re.match(re.escape(label) + r"(?![\w&])", rest) for label in labels):
                wrong.append(f"{path.name}: Settings section in {rest!r}")
    assert not wrong, "The guide names things that don't exist:\n" + "\n".join(wrong)


def test_posty_and_the_routines_agent_always_see_the_guide(client: TestClient) -> None:
    ctx = agent_module.current().ctx
    for agent in ("session", "routines"):
        lines = skills.index(ctx, agent, "what's the weather")
        assert any(line.startswith(f"{skills.GUIDE}:") for line in lines), agent
    # The Mail agent judges one email at a time on a small model; it isn't given the guide.
    assert not any(line.startswith(skills.GUIDE) for line in skills.index(ctx, "mail", ""))


def test_asked_how_to_make_a_routine_posty_reads_the_page(client: TestClient, script: Any) -> None:
    script.replies = [
        [ToolCall("g", "load_skill", {"name": skills.GUIDE})],
        [
            ToolCall(
                "p",
                "read_skill_file",
                {"name": skills.GUIDE, "path": "pages/tasks-reminders-routines.md"},
            )
        ],
        [TextChunk("The Routines agent sets them up.")],
    ]
    session = client.post("/api/commands/session.create", json={}).json()["id"]
    with client.stream(
        "POST", "/api/sessions/chat", json={"id": session, "text": "How do I make a routine?"}
    ) as response:
        assert response.status_code == 200
        list(response.iter_lines())
    results = [m.text for m in script.requests[-1].messages if m.role == "tool"]
    assert f"Skill {skills.GUIDE} loaded" in results[0]
    assert "pages/tasks-reminders-routines.md" in results[0]
    # Agents' names are filled in from their cards, as in SKILL.md.
    assert "The **Routines agent** sets them up" in results[1] and "{{" not in results[1]


def test_questions_about_the_app_are_pointed_at_the_guide_not_the_persons_documents(
    client: TestClient,
) -> None:
    """2026-12-02: asked about the guide, Posty searched the person's documents first. Its prompt
    and search_documents both say where questions about NexusAI go."""
    from nexusai.modules.agent import prompts_builder

    assert skills.GUIDE in prompts_builder.agent_base("session")
    described = _every_tool()["search_documents"].description
    assert "person's own" in described and skills.GUIDE in described
