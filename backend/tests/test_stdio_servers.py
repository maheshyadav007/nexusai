"""Program MCP servers (stdio): pasted settings or a plugin start a program that NexusAI runs and
keeps running, like the built-in integrations (2026-12-01). A fake server stands in."""
# ruff: noqa: F811

import json
import sys
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from nexusai.kernel.secrets import secret_store
from nexusai.modules.agent import installs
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

FAKE = str(Path(__file__).with_name("fake_stdio_mcp.py"))


@pytest.fixture(autouse=True)
def stop_servers() -> Any:
    yield
    local.servers.stop_all()


def settings(**server: Any) -> str:
    return json.dumps(
        {"mcpServers": {"Notes": {"command": sys.executable, "args": [FAKE], **server}}}
    )


def connectors(client: TestClient) -> dict[str, dict[str, Any]]:
    rows = client.post("/api/queries/connectors.list").json()["connectors"]
    return {row["id"]: row for row in rows}


def install(client: TestClient, source: str) -> Any:
    return client.post("/api/commands/plugins.install", json={"source": source})


def added(client: TestClient) -> dict[str, Any]:
    wait(lambda: connectors(client).get("notes", {}).get("state") in {"ok", "failed"}, "set up")
    return connectors(client)["notes"]


def test_pasted_settings_with_a_command_start_the_program_and_posty_gets_its_tools(
    client: TestClient, script: Script
) -> None:
    result = install(client, settings())
    assert result.is_success, result.text
    assert result.json()["servers"] == ["Notes"]
    server = added(client)
    assert server["state"] == "ok" and server["transport"] == "stdio"
    assert server["command"] == sys.executable and server["args"] == [FAKE]
    assert {tool["name"] for tool in server["tools"]} >= {"click", "env_of"}
    session = new_session(client)
    script.replies = [
        [ToolCall("a", "mcp_notes_click", {"target": "Save"})],
        [ToolCall("b", "mcp_notes_click", {"target": "Close"})],
        [TextChunk("Done.")],
    ]
    chat(client, session, "Use it")
    wait(lambda: status(client, session) == "done", "the run")
    # Held open between calls, as the built-ins are.
    assert "Call 2 in process" in str(script.requests[2].messages[-1].text)


def test_a_programs_environment_is_its_own_and_a_secret(
    client: TestClient, script: Script, monkeypatch: pytest.MonkeyPatch, app_config: Any
) -> None:
    monkeypatch.setenv("NEXUSAI_SOMETHING_PRIVATE", "backend-only")
    assert install(client, settings(env={"NOTES_TOKEN": "s3cret"})).is_success
    server = added(client)
    # Only the name is shown or saved with the rest; the value is in the secure store.
    assert server["env_names"] == ["NOTES_TOKEN"]
    assert "s3cret" not in json.dumps(connectors(client))
    stored = secret_store(app_config.secrets_test_file).get("connector-env:notes")
    assert stored is not None and json.loads(stored) == {"NOTES_TOKEN": "s3cret"}
    session = new_session(client)
    script.replies = [
        [ToolCall("a", "mcp_notes_env_of", {"name": "NOTES_TOKEN"})],
        [ToolCall("b", "mcp_notes_env_of", {"name": "NEXUSAI_SOMETHING_PRIVATE"})],
        [TextChunk("ok")],
    ]
    chat(client, session, "Check")
    wait(lambda: status(client, session) == "done", "the run")
    assert "s3cret" in str(script.requests[1].messages[-1].text)
    # NexusAI's own environment never reaches someone else's program.
    assert "(not set)" in str(script.requests[2].messages[-1].text)


def test_testing_a_program_lists_its_tools_and_leaves_nothing_running(
    client: TestClient, script: Script
) -> None:
    body = {"transport": "stdio", "command": sys.executable, "args": [FAKE]}
    found = client.post("/api/commands/connectors.test", json=body).json()
    assert found["ok"] and "click" in {tool["name"] for tool in found["tools"]}
    assert not any(key.startswith(local.STDIO) for key in local.servers.given)
    assert connectors(client).keys() == {"email"}


def test_a_program_that_wont_start_says_why(client: TestClient, script: Script) -> None:
    broken = json.dumps({"mcpServers": {"Notes": {"command": "/no/such/program"}}})
    assert install(client, broken).is_success
    server = added(client)
    assert server["state"] == "failed" and server["detail"]


def test_removing_a_program_stops_it_and_forgets_its_secrets(
    client: TestClient, script: Script, app_config: Any
) -> None:
    assert install(client, settings(env={"NOTES_TOKEN": "s3cret"})).is_success
    added(client)
    assert local.servers.running("stdio:notes")
    client.post("/api/commands/connectors.remove", json={"id": "notes"})
    assert not local.servers.running("stdio:notes")
    assert secret_store(app_config.secrets_test_file).get("connector-env:notes") is None


def test_a_program_server_cant_be_added_by_a_web_address_alone(
    client: TestClient, script: Script
) -> None:
    body = {"name": "x", "audience": "internal", "transport": "stdio"}
    assert client.post("/api/commands/connectors.add", json=body).status_code == 422


def test_a_plugins_program_asks_for_its_secrets_and_never_has_them_written_in() -> None:
    files = {
        "plugin.json": json.dumps({"name": "notes"}),
        ".mcp.json": json.dumps(
            {
                "mcpServers": {
                    "notes": {
                        "command": "npx",
                        "args": ["-y", "notes-mcp"],
                        "env": {"NOTES_TOKEN": "${user_config.NOTES_TOKEN}", "MODE": "fast"},
                    },
                    "bundled": {"command": "node", "args": ["${CLAUDE_PLUGIN_ROOT}/server.js"]},
                }
            }
        ),
    }
    _, _, servers, skipped = installs.read(files)
    assert [s.name for s in servers] == ["notes", "bundled"]
    assert servers[0].transport == "stdio" and servers[0].needs == ["NOTES_TOKEN"]
    # The plugin's own folder is filled in when its servers are added, never asked for.
    assert servers[1].needs == [] and not skipped
    filled = installs.connector_for(servers[0], {"NOTES_TOKEN": "abc"})
    assert filled.command == "npx" and filled.env == {"NOTES_TOKEN": "abc", "MODE": "fast"}
    written = json.loads(files[".mcp.json"])
    written["mcpServers"]["notes"]["env"]["NOTES_TOKEN"] = "plain-secret"
    with pytest.raises(installs.CommandError):
        installs.read({**files, ".mcp.json": json.dumps(written)})


def test_pasted_settings_naming_a_plugin_folder_are_listed_not_used(client: TestClient) -> None:
    pasted = json.dumps(
        {
            "mcpServers": {
                "bundled": {"command": "node", "args": ["${CLAUDE_PLUGIN_ROOT}/server.js"]},
                "Notes": {"command": sys.executable, "args": [FAKE]},
            }
        }
    )
    result = install(client, pasted).json()
    assert result["servers"] == ["Notes"]
    assert any("from a plugin that isn't here" in why for why in result["skipped"])
