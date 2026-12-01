"""Connector tools past a handful are listed by name and found with find_tools (TODO item 42).

Every connector tool's schema used to go with every model call: the Browser integration alone
brings 25. A fake program server (4 tools) stands in, with the limit set to 2.
"""
# ruff: noqa: F811

import json
import sys
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from nexusai.api.app import create_app
from nexusai.kernel.config import Config
from nexusai.modules.agent.providers import TextChunk, ToolCall
from nexusai.modules.connectors import local
from test_agent_work import Script, fake, script, wait  # noqa: F401
from test_agent_work import app_config as base_config  # noqa: F401
from test_chat_engine import chat, new_session, status

FAKE = str(Path(__file__).with_name("fake_stdio_mcp.py"))
CLICK = "mcp_notes_click"


@pytest.fixture
def app_config(base_config: Config) -> Config:
    return replace(base_config, agent=replace(base_config.agent, connector_tools_shown=2))


@pytest.fixture
def client(app_config: Config, script: Script) -> Iterator[TestClient]:
    with TestClient(create_app(app_config), base_url="http://127.0.0.1:4100") as test:
        settings = {"mcpServers": {"Notes": {"command": sys.executable, "args": [FAKE]}}}
        assert test.post(
            "/api/commands/plugins.install", json={"source": json.dumps(settings)}
        ).is_success
        wait(
            lambda: next(
                c for c in test.post("/api/queries/connectors.list").json()["connectors"]
                if c["id"] == "notes"
            )["state"]
            == "ok",
            "the server",
        )  # fmt: skip
        yield test
    local.servers.stop_all()


def sent_names(script: Script, index: int) -> set[str]:
    return {tool.name for tool in script.requests[index].tools}


def layers(client: TestClient, session: str) -> dict[str, Any]:
    call = client.post("/api/queries/modelCall.get", json={"session": session}).json()
    return {layer["name"]: layer["real"] for layer in call["layers"]}


def test_past_the_limit_connector_tools_are_listed_by_name_not_sent(
    client: TestClient, script: Script
) -> None:
    session = new_session(client)
    script.replies = [[TextChunk("ok")]]
    chat(client, session, "Hi")
    wait(lambda: status(client, session) == "done", "the run")
    assert not any(name.startswith("mcp_") for name in sent_names(script, 0))
    others = layers(client, session)["Your other tools"]
    line = next(line for line in others.splitlines() if line.startswith("- Notes (connector):"))
    assert CLICK in line and "mcp_notes_env_of" in line


def test_find_tools_brings_one_in_and_it_stays(client: TestClient, script: Script) -> None:
    session = new_session(client)
    script.replies = [
        [ToolCall("f", "find_tools", {"query": "click something on the screen"})],
        [ToolCall("c", CLICK, {"target": "Save"})],
        [TextChunk("Done.")],
    ]
    chat(client, session, "Click save")
    wait(lambda: status(client, session) == "done", "the run")
    assert CLICK in str(script.requests[1].messages[-1].text)
    # Found, so sent from the next call on; the others stay out.
    assert CLICK in sent_names(script, 1) and "mcp_notes_env_of" not in sent_names(script, 1)
    assert "Clicked Save" in str(script.requests[2].messages[-1].text)
    assert CLICK in sent_names(script, 2)


def test_within_the_limit_they_are_all_sent_as_before(
    client: TestClient, script: Script, app_config: Config
) -> None:
    # The same server, with room for its 4 tools.
    roomy = replace(app_config, agent=replace(app_config.agent, connector_tools_shown=15))
    local.servers.stop_all()
    with TestClient(create_app(roomy), base_url="http://127.0.0.1:4100") as test:
        session = new_session(test)
        script.replies = [[TextChunk("ok")]]
        chat(test, session, "Hi")
        wait(lambda: status(test, session) == "done", "the run")
        assert {CLICK, "mcp_notes_env_of"} <= sent_names(script, len(script.requests) - 1)
        others = layers(test, session).get("Your other tools", "")
        assert "(connector)" not in others
