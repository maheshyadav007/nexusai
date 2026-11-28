# ruff: noqa: F811
"""Changes no tool covers go through the app's own commands, never straight to the database."""

from fastapi.testclient import TestClient

from nexusai.modules.agent import app_commands, results
from nexusai.modules.agent.providers import ToolCall
from test_agent_work import (
    Script,
    app_config,  # noqa: F401
    client,  # noqa: F401
    fake,  # noqa: F401
    script,  # noqa: F401
)
from test_chat_engine_tools import new_session, use_tool


def test_every_allowed_command_exists(client: TestClient) -> None:
    # A typo would quietly drop one from what the agent can do.
    assert set(app_commands.available()) == set(app_commands.ALLOWED)


def test_nothing_that_changes_rules_access_or_sending_is_allowed() -> None:
    never = ("permissions.", "approvals.", "guard.", "models.", "mail.accounts.", "settings.",
             "connectors.", "plugins.", "skills.", "prompts.", "usage.", "onboarding.", "mail.send",
             "mail.hide", "mail.sort.", "semantic.")  # fmt: skip
    assert not [name for name in app_commands.ALLOWED if name.startswith(never)]


def test_a_command_runs_like_a_click_and_says_what_it_did(
    client: TestClient, script: Script
) -> None:
    session = new_session(client)
    said = use_tool(
        client,
        script,
        ToolCall(
            "r",
            "run_app_command",
            {"name": "session.rename", "input": {"id": session, "title": "Kite"}},
        ),
    )
    assert said.startswith("Done: rename a chat (session.rename).")
    titles = [
        s["title"] for s in client.post("/api/queries/sessions.list", json={}).json()["sessions"]
    ]
    assert "Kite" in titles


def test_a_command_not_allowed_or_filled_wrong_says_what_to_do(
    client: TestClient, script: Script
) -> None:
    blocked = use_tool(
        client, script, ToolCall("p", "run_app_command", {"name": "permissions.save", "input": {}})
    )
    assert blocked.startswith(
        "Not done, wrong arguments: there's no command called permissions.save"
    )
    wrong = use_tool(
        client, script, ToolCall("w", "run_app_command", {"name": "matters.done", "input": {}})
    )
    assert wrong.startswith("Not done, wrong arguments: matters.done takes {'id': 'integer'}")
    assert results.cause_of_reply(wrong) == "bad_input"
    missing = use_tool(
        client,
        script,
        ToolCall("m", "run_app_command", {"name": "matters.done", "input": {"id": 999}}),
    )
    # Closing a matter that isn't there fails nothing, so the answer shows that nothing closed.
    assert '"closed":0' in missing or '"closed":false' in missing
