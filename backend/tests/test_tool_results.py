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


def test_a_crash_never_passes_on_the_errors_own_words() -> None:
    cause, said = results.crashed(
        "read_database", sqlite3.OperationalError("no such table: vault_keys")
    )
    assert cause == "broken" and "vault_keys" not in said
    assert said.startswith("Not done: read_database failed because")
    assert results.NEXT["broken"] in said
    assert results.cause_of_reply(said) == "broken"


def test_a_tool_that_fails_tells_the_agent_why_and_what_next_and_the_log_keeps_it(
    client: TestClient, script: Script, monkeypatch: Any
) -> None:
    from nexusai.modules.mail import module as mail

    def down(*_: Any) -> Any:
        raise ConnectionRefusedError("10.0.0.7:445 refused")

    monkeypatch.setattr(mail, "find_pst_files", down)
    said = use_tool(client, script, ToolCall("f", "search_pst_files", {}))
    assert said.startswith("Not done: search_pst_files failed because a server or service")
    assert "10.0.0.7" not in said and results.NEXT["unavailable"] in said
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


def test_a_command_refusal_is_its_cause_not_a_fault() -> None:
    # Bug: a tool that let a CommandError through (no such task, already exists) was told
    # "something went wrong inside NexusAI", so the agent stopped instead of looking it up.
    from nexusai.kernel.module import CommandError

    cause, said = results.crashed(
        "update_task", CommandError("task.not_found", "Task 88 is gone.", 404)
    )
    assert cause == "not_found"
    assert said.startswith("Not done, not found: Task 88 is gone.")
    assert results.NEXT["not_found"] in said
    assert results.cause_of_reply(said) == "not_found"
    assert results.cause_of(CommandError("x", "Already there.", 409)) == "conflict"
    assert results.cause_of(CommandError("x", "Bad date.", 422)) == "bad_input"
    assert results.cause_of(CommandError("x", "Odd.", 500)) == "broken"


def test_every_failure_reads_the_same_and_its_cause_reads_back() -> None:
    for cause in results.NEXT:
        said = results.not_done("there's no task 88.", cause)
        assert said.startswith(f"Not done, {results.LABEL[cause]}: there's no task 88. ")
        assert results.cause_of_reply(said) == cause
    told = results.not_done("there's no task 88", "not_found", next_move="Find it with list_tasks.")
    assert (
        told
        == "Not done, not found: there's no task 88. Nothing was changed. Find it with list_tasks."
    )


def test_a_tools_own_failure_is_counted_by_its_cause(client: TestClient, script: Script) -> None:
    # Every failure is kept with its cause, so the most common can be found and fixed; wrong
    # arguments are for the agent to fix and don't count toward stopping the run.
    ask = {"name": "Water", "instructions": "Remind me to drink water", "every": "hour"}
    said = use_tool(client, script, ToolCall("w", "create_routine", ask))
    assert said.startswith("Not done, wrong arguments:")
    db = client.app.state.bus.db  # type: ignore[attr-defined]
    row = db.fetch_all("SELECT status, cause FROM tool_calls WHERE tool_call_id = 'w'")[0]
    assert (row["status"], row["cause"]) == ("done", "bad_input")


def test_a_refusal_label_never_contradicts_the_apps_own_words() -> None:
    # Bug: every 409 was labelled "already there", so "Connect a mail account first" and "still
    # working" read as if the thing already existed. 409 covers many states, so its label is
    # neutral and its move is to look before acting.
    from nexusai.kernel.module import CommandError

    for message in (
        "Connect a mail account first.",
        "This session is still working.",
        "A folder called Kite already exists.",
    ):
        said = results.crashed("t", CommandError("x", message, 409))[1]
        assert said.startswith(f"Not done, not possible now: {message}")
        assert "already there" not in said and results.cause_of_reply(said) == "conflict"
    # A server's own failure isn't claimed to be the agent's wrong arguments.
    told = results.not_done("Tickets said this call failed", "failed_there")
    assert (
        told.startswith("Not done, failed on its side:")
        and results.cause_of_reply(told) == "failed_there"
    )
