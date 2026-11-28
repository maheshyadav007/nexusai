# ruff: noqa: F811
"""Every failure names its cause and the next move, never the error's own text (TOOLS_PLAN §6)."""

import sqlite3
from typing import Any

import httpx
from fastapi.testclient import TestClient

from nexusai.modules.agent import results
from nexusai.modules.agent.providers import TextChunk, ToolCall
from test_agent_work import (
    Script,
    app_config,  # noqa: F401
    client,  # noqa: F401
    fake,  # noqa: F401
    script,  # noqa: F401
)
from test_chat_engine_tools import chat, new_session, use_tool


def test_each_kind_of_error_has_a_cause_it_can_act_on() -> None:
    assert results.cause_of(TimeoutError()) == "timed_out"
    assert results.cause_of(httpx.ReadTimeout("slow")) == "timed_out"
    assert results.cause_of(FileNotFoundError("x")) == "not_found"
    assert results.cause_of(PermissionError("x")) == "not_allowed"
    assert results.cause_of(FileExistsError("x")) == "conflict"
    assert results.cause_of(ConnectionRefusedError()) == "unavailable"
    assert results.cause_of(httpx.ConnectError("down")) == "unavailable"
    assert results.cause_of(sqlite3.OperationalError("database is locked")) == "timed_out"
    assert results.cause_of(ValueError("bug")) == "broken"
    assert set(results.NEXT) == set(results.Cause.__args__)  # type: ignore[attr-defined]


def test_a_crash_passes_on_the_actual_error() -> None:
    # Decided 2026-11-28: the agent sees what really went wrong, and the run carries on.
    cause, said = results.crashed(
        "read_database", sqlite3.OperationalError("no such table: vault_keys")
    )
    assert cause == "broken"
    assert said == "Not done: read_database failed: OperationalError: no such table: vault_keys."


def test_a_tool_that_fails_tells_the_agent_the_actual_error_and_the_log_keeps_its_cause(
    client: TestClient, script: Script, monkeypatch: Any
) -> None:
    from nexusai.modules.mail import module as mail

    def down(*_: Any) -> Any:
        raise ConnectionRefusedError("10.0.0.7:445 refused")

    monkeypatch.setattr(mail, "find_pst_files", down)
    said = use_tool(client, script, ToolCall("f", "search_pst_files", {}))
    assert (
        said == "Not done: search_pst_files failed: ConnectionRefusedError: 10.0.0.7:445 refused."
    )
    db = client.app.state.bus.db  # type: ignore[attr-defined]
    rows = db.fetch_all("SELECT status, cause FROM tool_calls WHERE tool = 'search_pst_files'")
    assert [(r["status"], r["cause"]) for r in rows] == [("failed", "unavailable")]


def test_the_same_cause_twice_points_to_another_way(
    client: TestClient, script: Script, monkeypatch: Any
) -> None:
    from nexusai.modules.mail import module as mail

    def down(*_: Any) -> Any:
        raise ConnectionRefusedError("refused")

    monkeypatch.setattr(mail, "find_pst_files", down)
    session = new_session(client)
    script.replies = [
        [ToolCall("a", "search_pst_files", {})],
        [ToolCall("b", "search_pst_files", {"everywhere": True})],
        [TextChunk("Done.")],
    ]
    chat(client, session, "Find my PST files")
    first = script.requests[-2].messages[-1].text
    second = script.requests[-1].messages[-1].text
    assert "same reason" not in first
    assert "failed 2 times for the same reason" in second and "another way" in second


def test_a_declined_call_is_logged_as_declined(client: TestClient) -> None:
    from nexusai.modules.agent import tools
    from nexusai.modules.agent.module import current

    tools._log_call(  # noqa: SLF001 - the one door every call is recorded through
        current().ctx, "s", "c", "send_mail", "x", tools.DENIED, "denied", "person", 0
    )
    db = client.app.state.bus.db  # type: ignore[attr-defined]
    assert (
        db.fetch_all("SELECT cause FROM tool_calls WHERE tool_call_id = 'c'")[0]["cause"]
        == "declined"
    )


def test_a_command_refusal_is_its_own_message_and_its_cause_is_kept() -> None:
    # Bug: a tool that let a CommandError through (no such task) was told "something went wrong
    # inside NexusAI", so the agent stopped. Now it gets the app's own message.
    from nexusai.kernel.module import CommandError

    cause, said = results.crashed(
        "update_task", CommandError("task.not_found", "Task 88 is gone.", 404)
    )
    assert (cause, said) == ("not_found", "Not done: Task 88 is gone.")
    assert results.cause_of_reply(said) == "not_found"
    assert results.cause_of(CommandError("x", "Already there.", 409)) == "conflict"
    assert results.cause_of(CommandError("x", "Odd.", 500)) == "broken"


def test_only_wrong_arguments_add_guidance() -> None:
    # Decided 2026-11-28: a failure is its actual error; wrong arguments also say how to fix them.
    assert results.not_done("there's no task 88", "not_found") == "Not done: there's no task 88."
    told = results.not_done("there's no task 88", "not_found", next_move="Find it with list_tasks.")
    assert told == "Not done: there's no task 88. Find it with list_tasks."
    wrong = results.not_done("'soon' isn't a date", "bad_input")
    assert wrong == f"Not done: 'soon' isn't a date. {results.NEXT['bad_input']}"
    for cause in results.NEXT:
        assert results.cause_of_reply(results.not_done(f"case {cause}", cause)) == cause


def test_complicated_tools_can_name_the_cause_and_next_move() -> None:
    said = results.guided("Tickets didn't answer", "unavailable")
    assert said.startswith("Not done, unavailable: Tickets didn't answer. Nothing was changed.")
    assert results.cause_of_reply(said) == "unavailable"


def test_a_tools_own_failure_is_counted_by_its_cause(client: TestClient, script: Script) -> None:
    # Every failure is kept with its cause, so the most common can be found and fixed; wrong
    # arguments are for the agent to fix and don't count toward stopping the run.
    ask = {"name": "Water", "instructions": "Remind me to drink water", "every": "hour"}
    said = use_tool(client, script, ToolCall("w", "create_routine", ask))
    assert said.startswith("Not done: this only reminds the person")
    db = client.app.state.bus.db  # type: ignore[attr-defined]
    row = db.fetch_all("SELECT status, cause FROM tool_calls WHERE tool_call_id = 'w'")[0]
    assert (row["status"], row["cause"]) == ("done", "bad_input")
