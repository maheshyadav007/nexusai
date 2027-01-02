"""Things in the chat go by name: no raw ids in approvals, Activity or the trace, files made are
links that open, and empty chat folders aren't listed (docs/CHAT_AND_FILES_PLAN.md step 1)."""

import json
import re
from typing import Any
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from nexusai.contracts.agent import Permissions
from nexusai.modules.agent import app_commands, module, sources, tools
from nexusai.modules.agent.providers import TextChunk, ToolCall, Usage
from test_agent_sessions import (  # noqa: F401 - fixtures
    Script,
    app_config,
    approvals,
    client,
    new_session,
    script,
    start_turn,
    stream_parts,
    view,
    wait,
)

ID = 7654321
KEY = f"m:{ID}:0"
NOW = "2026-12-22T10:00:00+00:00"


def world(session: str) -> Any:
    """One of each thing a tool can name, all under a number that would show."""
    ctx = module.current().ctx
    with ctx.bus.db.transaction() as tx:
        tx.execute(
            "INSERT INTO threads (id, account, subject, subject_norm, last_date)"
            " VALUES (?, 'me', 'Budget review', 'budget review', ?)",
            (ID, NOW),
        )
        tx.execute(
            "INSERT INTO tasks (id, title, status, source, proposed, created)"
            " VALUES (?, 'Buy milk', 'todo', 'person', 0, ?)",
            (ID, NOW),
        )
        tx.execute(
            "INSERT INTO reminders (id, title, due_at, repeat, source, proposed, created)"
            " VALUES (?, 'Call the bank', ?, 'none', 'person', 0, ?)",
            (ID, NOW[:16], NOW),
        )
        tx.execute(
            "INSERT INTO mail_drafts (id, body, updated) VALUES (?, ?, ?)",
            (ID, json.dumps({"subject": "Re: Budget"}), NOW),
        )
        tx.execute(
            "INSERT INTO team_tasks (id, objective, expected_output, done_criteria, assigner, owner,"
            " state, budget_tokens, created, updated) VALUES (?, 'Compare the quotes', '', '',"
            " 'session', 'session', 'submitted', 1, ?, ?)",
            (ID, NOW, NOW),
        )
    return ctx


def given(tool: Any, number: int) -> dict[str, Any]:
    """Arguments for any tool: this number wherever an id goes, something harmless elsewhere."""
    ids = {
        "thread_id": number, "thread_ids": [number], "task": number, "room": number,
        "task_ids": [number], "reminder_ids": [number], "draft_id": number, "draft_ids": [number],
        "routine_id": number, "routine_ids": [number], "id": number, "panel_ids": [str(number)],
        "to": ["a@b.com"], "key": f"m:{number}:0", "keys": [f"m:{number}:0"], "address": f"[mail:{number}]",
    }  # fmt: skip
    if tool.name in {"update_tasks", "update_reminders"}:
        one = "task_id" if tool.name == "update_tasks" else "reminder_id"
        return {"changes": [{one: number, "title": "New name"}]}
    if tool.name == "run_app_command":
        return {"name": "matters.done", "input": {"id": number}}
    if tool.name == "continue_work":
        return {"task": number, "budget_tokens": 5000}
    found = {}
    for name, field in tool.args_schema.model_fields.items():
        if name == "tool_call_id":
            continue
        if name in ids:
            found[name] = ids[name]
        elif field.is_required():
            kind = str(field.annotation)
            found[name] = (
                re.findall(r"'(\w+)'", kind)[0] if "Literal" in kind
                else [] if kind.startswith("list")
                else 1 if "int" in kind
                else "notes.md"
            )  # fmt: skip
    return found


@pytest.mark.parametrize("number", [ID, 9876543], ids=["there", "gone"])
def test_no_tool_shows_a_raw_id(
    client: TestClient,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    number: int,
) -> None:
    session = new_session(client)
    ctx = world(session)
    said: dict[str, str] = {}

    def guarded(*args: Any, **_: Any) -> str:
        said[args[3]] = f"{args[6]}\n{args[7]}"
        return ""

    monkeypatch.setattr(tools, "_guarded", guarded)
    # These reach the network or plugins, or wait for the person, and take no id.
    skipped = {"ask_user", "install", "add_servers", "load_skill", "read_skill_file"}
    chips = {}
    for tool in tools.build_tools(ctx, session, tools.RunControl()):
        if tool.name in skipped or isinstance(tool.args_schema, dict):
            continue
        arguments = given(tool, number)
        call = {"name": tool.name, "args": arguments, "id": tool.name, "type": "tool_call"}
        try:
            tool.invoke(call)
        except ValidationError:
            # Only a tool that takes no id may go unchecked for wanting more than a guess.
            assert str(number) not in str(arguments), tool.name
        chips[tool.name] = sources.acts_on(ctx, session, tool.name, arguments) or ""
    raw = re.compile(rf"\d{{6,}}|m:\d+|{re.escape(session)}")
    assert not {k: v for k, v in [*said.items(), *chips.items()] if raw.search(v)}
    named = number == ID
    assert said["read_thread"].startswith(
        "Read “Budget review”" if named else "Read a conversation"
    )
    assert said["update_tasks"].startswith("Change “Buy milk”" if named else "Change a task")
    assert said["remove_drafts"].startswith("Remove “Re: Budget”" if named else "Remove a draft")
    assert said["read_file"].startswith("Read notes.md")
    assert chips["update_reminders"] == ("Call the bank" if named else "")
    assert chips["write_file"] == "notes.md"


def test_what_has_no_name_is_still_counted_on_the_card(client: TestClient) -> None:  # noqa: F811
    ctx = world(new_session(client))
    asked = {"close": [f"mail:{ID}", "mail:9876543", "task:9876544"]}
    assert sources.fields(ctx, asked) == "close: Budget review; 2 without a name"
    assert sources.fields(ctx, {"id": 9876543}, "matter") == "it: 1 without a name"
    with ctx.bus.db.transaction() as tx:
        columns = {row["name"]: row for row in tx.execute("PRAGMA table_info(pst_imports)")}
        needed = {
            name: 0 if "INT" in row["type"] else ""
            for name, row in columns.items()
            if row["notnull"] and row["dflt_value"] is None
        } | {"id": ID, "name": "old-mail.pst"}
        tx.execute(
            f"INSERT INTO pst_imports ({', '.join(needed)}) VALUES ({','.join('?' * len(needed))})",  # noqa: S608
            tuple(needed.values()),
        )
    about = app_commands.ABOUT["pst"]
    assert sources.fields(ctx, {"id": ID}, about) == "it: old-mail.pst"


def test_files_are_named_by_where_they_are(client: TestClient) -> None:  # noqa: F811
    session, other = new_session(client), new_session(client)
    ctx = module.current().ctx
    client.post("/api/commands/session.rename", json={"id": other, "title": "Trip"})
    home = ctx.config.home

    def place(path: Any) -> str:
        return sources.place(ctx, session, path)

    assert place(home / "scratch" / other / "plan.md") == "Trip/plan.md"
    assert place(home / "scratch" / "0000" / "plan.md") == "another chat/plan.md"
    assert place(home / "artifacts" / "a.csv") == "artifacts/a.csv"
    assert place(".") == "its own files"
    # What's outside Home is approved by its whole path.
    outside = home.parent / "elsewhere.txt"
    assert place(outside) == str(outside.resolve())


def test_a_file_made_is_linked_in_the_answer_and_opens(
    client: TestClient,  # noqa: F811
    script: Script,  # noqa: F811
) -> None:
    session = new_session(client)
    script.replies = [
        [ToolCall("c1", "write_file", {"path": "my [plan].md", "content": "# Go"}), Usage(5, 1)]
    ]
    stream_parts(client, session, "write it")
    told = next(m.text for m in script.requests[-1].messages if m.role == "tool")
    link = re.search(r"\[my .*\]\(\S+\)", told)
    assert link, told
    # The system prompt says to copy it, so the answer has it as the tool gave it.
    assert "copying the link the tool gave" in script.requests[-1].instructions
    script.replies = [[TextChunk(f"Here it is: {link[0]}"), Usage(5, 1)]]
    stream_parts(client, session, "where is it?")
    message = view(client, session)["messages"][-1]
    text = next(p["text"] for p in message["parts"] if p["type"] == "text")
    href = re.search(r"\((/documents/view\?path=\S+)\)", text)
    assert href
    path = parse_qs(urlparse(href[1]).query)["path"][0]
    opened = client.post("/api/queries/documents.read", json={"path": path}).json()
    assert (opened["name"], opened["text"]) == ("my [plan].md", "# Go")


def test_a_file_a_command_made_is_linked(client: TestClient, script: Script) -> None:  # noqa: F811
    body = Permissions(command="ask").model_dump()
    client.post("/api/commands/permissions.save", json=body)
    session = new_session(client)
    script.replies = [
        [ToolCall("c1", "run_command", {"command": "echo hi > made.txt"}), Usage(5, 1)]
    ]
    start_turn(client, session, "make it")
    approval = wait(lambda: approvals(client), "the approval")[0]
    client.post("/api/commands/approvals.decide", json={"id": approval["id"], "choice": "once"})
    wait(lambda: len(script.requests) > 1, "the answer")
    told = next(m.text for m in script.requests[-1].messages if m.role == "tool")
    assert f"[made.txt](/documents/view?path=scratch/{session}/made.txt)" in told


def test_a_finished_chat_names_what_each_tool_acted_on(
    client: TestClient,  # noqa: F811
    script: Script,  # noqa: F811
) -> None:
    session = new_session(client)
    world(session)
    script.replies = [[ToolCall("c1", "read_thread", {"thread_ids": [ID]}), Usage(5, 1)]]
    live = stream_parts(client, session, "read it")
    assert [p["title"] for p in live if p["type"] == "tool-input-available"] == ["Budget review"]
    parts = view(client, session)["messages"][-1]["parts"]
    assert next(p for p in parts if p["type"] == "tool-read_thread")["title"] == "Budget review"


def test_only_chats_with_files_are_listed_in_scratch(client: TestClient) -> None:  # noqa: F811
    empty, noted = new_session(client), new_session(client)
    client.post("/api/commands/session.rename", json={"id": noted, "title": "Offsite"})
    scratch = module.current().ctx.config.home / "scratch"
    (scratch / empty / "results").mkdir(parents=True)
    (scratch / noted / "notes").mkdir(parents=True)
    (scratch / noted / "notes" / "a.md").write_text("hi", "utf-8")
    found = client.post("/api/queries/homeFiles.list", json={"path": "scratch"}).json()["entries"]
    assert [entry["label"] for entry in found] == ["Offsite"]
