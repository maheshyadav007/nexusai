# ruff: noqa: F811
"""What each agent is sent, checked whole: the prompt, its tools and the run's message agree
(prompt audit, TODO 49, 2026-12-02). Model quality is out of scope; a prompt that names a tool
the run doesn't have, or hides the tools its job needs, is a bug here."""

import json
import re
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from fake_mail import FakeMail, make_mail
from nexusai.modules.agent import plugins, policy, tools
from nexusai.modules.agent.module import current
from nexusai.modules.agent.providers import ModelRequest, TextChunk
from nexusai.modules.agent.runtime import TurnRequest
from nexusai.modules.connectors.module import AgentTool
from test_agent_work import (
    Script,
    app_config,  # noqa: F401
    client,  # noqa: F401
    connect,
    fake,  # noqa: F401
    script,  # noqa: F401
    triaged,
    wait,
)

BROWSER = json.loads((Path(__file__).parent / "fixtures/servers/browser.json").read_text())["tools"]


def browser_tools(monkeypatch: pytest.MonkeyPatch) -> None:
    """The built-in Browser's real 25 tools, more than are sent in full (connector_tools_shown)."""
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


def ask_posty(client: TestClient, script: Script, text: str) -> ModelRequest:
    script.replies = [[TextChunk("ok")]]
    session = client.post("/api/commands/session.create", json={}).json()["id"]
    with client.stream("POST", "/api/sessions/chat", json={"id": session, "text": text}) as r:
        list(r.iter_lines())
    return script.requests[-1]


def names(request: ModelRequest) -> set[str]:
    return {tool.name for tool in request.tools}


def layer(request: ModelRequest, heading: str) -> str:
    found = re.search(
        rf"^# {re.escape(heading)}\n(.*?)(?=^# |\Z)", request.instructions, re.S | re.M
    )
    return found.group(1) if found else ""


def test_posty_without_the_browser_never_offers_the_computer_agent(
    client: TestClient, script: Script
) -> None:
    """B1: the hand-over table left out the waiting Computer agent, but "You may give tasks to"
    still named it, so the prompt said both."""
    sent = ask_posty(client, script, "What's on today?")
    who = layer(sent, "Who you are")
    assert (
        "You may give tasks to:" in who
        and "@computer" not in who.split("You may give tasks to:")[1].split("\n")[0]
    )
    assert "| @computer |" not in sent.instructions


def test_a_skill_file_can_be_read_from_the_first_step(client: TestClient, script: Script) -> None:
    """B3: skills say "read forms.md with read_skill_file", which had to be found first."""
    assert {"load_skill", "read_skill_file"} <= names(ask_posty(client, script, "Hello"))


def test_browser_rules_name_the_tools_as_posty_has_them_and_those_are_shown(
    client: TestClient, script: Script, monkeypatch: pytest.MonkeyPatch
) -> None:
    """B4: the rules said browser_snapshot; Posty has mcp_browser_browser_snapshot, and with 25
    browser tools none were sent, so following the rules meant a tool it couldn't see."""
    browser_tools(monkeypatch)
    sent = ask_posty(client, script, "Fill the form at example.com")
    rules = layer(sent, "How to use these tools (browser-use)")
    assert "mcp_browser_browser_snapshot" in rules
    assert not re.search(r"(?<![\w])browser_snapshot", rules)
    named = set(re.findall(r"mcp_browser_\w+", rules))
    assert named and named <= names(sent)
    # What's sent isn't listed again as "not loaded yet".
    others = layer(sent, "Your other tools")
    assert not any(re.search(rf"{name}(?!\w)", others) for name in named)


def test_a_triage_run_is_offered_only_what_it_can_use(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    """T1, T2, T5: triage can't load skills, had no Smart folders to pick from, and read email
    times in UTC beside a local "Now"."""
    connect(client, fake)
    fake.state.deliver(make_mail(subject="Please review", body="Can you review it by Friday?"))
    triaged(client, "Please review")
    sent = script.requests[0]
    assert "load_skill" not in names(sent) and "load_skill" not in sent.instructions
    told = "\n".join(m.text for m in sent.messages)
    assert "Smart folders: none yet" in told
    assert "+00:00" not in told and re.search(r"on \w+day \d\d \w+ \d{4} \d\d:\d\d", told)


def test_the_brief_writer_has_every_tool_its_prompt_names(
    client: TestClient, script: Script
) -> None:
    """BR2: its prompt saves a lasting wish with save_preference, which it didn't have."""
    script.replies = [[TextChunk("Nothing needs you.")]]
    session = str(current().create("Your brief", [], "daily-prep").id)
    current().dispatch(TurnRequest(session, "Brief me", "schedule"))
    sent = wait(lambda: script.requests, "brief run")[0]
    assert "save_preference" in names(sent)


KNOWN_TOOL = re.compile(r"\b[a-z]+(?:_[a-z]+)+\b")


def tool_words(text: str) -> set[str]:
    """Words in a prompt that are written like a tool's name and that some agent has."""
    return {
        word
        for word in KNOWN_TOOL.findall(text)
        if policy.action_of(word) is not None or word.startswith(("suggest_", "create_", "list_"))
    }


@pytest.mark.parametrize(
    ("agent", "has"),
    [
        ("daily-prep", tools.BRIEF_TOOLS),
        ("routines", tools.ROUTINES_TOOLS | {"ask_user"}),
    ],
)
def test_an_agent_prompt_names_only_tools_its_runs_have(agent: str, has: frozenset[str]) -> None:
    """BR2 for every fixed tool set: a prompt naming a tool its runs don't have sends a small
    model looking for something that isn't there."""
    prompt = plugins.agent_files()[agent].body
    assert tool_words(prompt) - has - {"tool_calls"} == set()


# The Mail agent's prompt is hashed into its judgements (knowledge.decision_context_version), so
# editing it judges all mail again on the real model: left until the person decides (T3).
NAMED_BUT_MISSING = {"mail": {"suggest_category"}}


def test_no_agent_prompt_names_a_tool_that_doesnt_exist() -> None:
    """T3: mail.md tells the agent to use suggest_category, which no agent has."""
    for agent, found in plugins.agent_files().items():
        made_up = {word for word in tool_words(found.body) if policy.action_of(word) is None}
        assert made_up == NAMED_BUT_MISSING.get(agent, set()), (agent, made_up)


def test_a_skill_names_server_tools_as_the_run_has_them() -> None:
    """B4 for skill text loaded later: forms.md says browser_fill_form."""
    from langchain_core.tools import StructuredTool

    def made(name: str, meta: dict[str, Any]) -> StructuredTool:
        return StructuredTool.from_function(lambda: "", name=name, description=name, metadata=meta)

    built = [
        made(
            "mcp_browser_browser_fill_form", {"server": "browser", "tool_name": "browser_fill_form"}
        ),
        made("mcp_a_click", {"server": "a", "tool_name": "click"}),
        made("mcp_b_click", {"server": "b", "tool_name": "click"}),
        made("read_file", {}),
    ]
    text, named = tools.as_agent_names("Use browser_fill_form, then click. read_file too.", built)
    assert text == "Use mcp_browser_browser_fill_form, then click. read_file too."
    assert named == {"mcp_browser_browser_fill_form"}
    # Already written as the run has it, it stays.
    assert tools.as_agent_names(text, built)[0] == text


def test_tools_a_loaded_skill_names_are_shown_from_the_next_step() -> None:
    """B4: a skill file read mid-run names tools that weren't sent; they're sent after it."""
    from langchain_core.messages import AIMessage, ToolMessage

    from nexusai.modules.agent.context import ToolSearch

    class Tool:
        def __init__(self, name: str) -> None:
            self.name = name

    seen: list[list[str]] = []

    class Request:
        def __init__(self, messages: list[Any]) -> None:
            self.tools = [
                Tool("find_tools"),
                Tool("read_skill_file"),
                Tool("mcp_browser_browser_type"),
            ]
            self.messages = messages

        def override(self, **kw: Any) -> Any:
            seen.append([t.name for t in kw["tools"]])
            return self

    search = ToolSearch(frozenset({"read_skill_file"}))
    asked = AIMessage(content="", tool_calls=[{"name": "read_skill_file", "args": {}, "id": "1"}])
    read = ToolMessage(
        content="Type with mcp_browser_browser_type.", name="read_skill_file", tool_call_id="1"
    )
    search.wrap_model_call(Request([]), lambda r: r)  # type: ignore[arg-type]
    search.wrap_model_call(Request([asked, read]), lambda r: r)  # type: ignore[arg-type]
    assert "mcp_browser_browser_type" not in seen[0] and "mcp_browser_browser_type" in seen[1]
