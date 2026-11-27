# ruff: noqa: F811
"""Every reading tool hands over a long answer in parts and says the exact next call (To do 19).

In a real run an agent could only get the first part of a file, so it called the same tool nine times
with the same arguments and got the same part each time."""

from typing import Any

from fastapi.testclient import TestClient

from nexusai.modules.agent import module as agent_module
from nexusai.modules.agent import paging, tools
from nexusai.modules.agent.providers import ToolCall
from test_agent_work import (
    Script,
    app_config,  # noqa: F401
    client,  # noqa: F401
    fake,  # noqa: F401
    script,  # noqa: F401
)
from test_chat_engine_tools import use_tool

# Tools that list or read something that can be long, and how each pages.
PAGED = {
    "search_mail": "page", "list_mail": "page", "semantic_search": "page",
    "search_documents": "page", "list_documents": "page", "list_folder": "page",
    "list_tasks": "page", "list_reminders": "page",
    "read_document": "offset", "read_file": "offset", "list_memory": "offset",
}  # fmt: skip


def test_lists_page_and_say_the_next_call() -> None:
    rows = list(range(45))
    first, more = paging.window(rows, 1)
    assert first == list(range(20)) and more
    assert paging.page_note("list_tasks", 1, 20, more, 45) == (
        "[Showing 1–20 of 45. list_tasks with page=2 for more.]"
    )
    last, more = paging.window(rows, 3)
    assert last == list(range(40, 45)) and not more
    assert (
        paging.page_note("list_tasks", 3, 5, more, 45) == "[Showing 41–45 of 45, the last of them.]"
    )
    assert paging.page_note("list_tasks", 1, 7, False, 7) == ""
    assert "past the end" in paging.page_note("list_tasks", 9, 0, False, 45)


def test_long_text_comes_in_parts_that_reach_the_end() -> None:
    text = "".join(f"line {n}\n" for n in range(10_000))
    read, offset, parts = "", 0, 0
    while True:
        answer = paging.part(text, offset, "read_file", 'path="big.txt"')
        parts += 1
        body, _, note = answer.rpartition("\n\n[")
        read += body
        if "the end" in note:
            break
        assert 'read_file with path="big.txt", offset=' in note
        offset = int(note.rsplit("offset=", 1)[1].split(" ")[0])
    assert read == text and parts == len(text) // paging.TEXT_SIZE + 1
    assert paging.part("short", 0, "read_file") == "short"


def test_every_reading_tool_takes_a_page_or_an_offset(client: TestClient) -> None:
    built = {
        t.name: t for t in tools.build_tools(agent_module.current().ctx, "s", tools.RunControl())
    }
    for name, how in PAGED.items():
        if name not in built:
            continue
        schema = built[name].args_schema
        assert isinstance(schema, type)
        assert how in schema.model_fields, f"{name} has no {how}"


def test_a_long_task_list_pages_to_its_end(client: TestClient, script: Script) -> None:
    use_tool(
        client,
        script,
        ToolCall("c", "create_tasks", {"tasks": [{"title": f"Task {n}"} for n in range(45)]}),
    )
    first = use_tool(client, script, ToolCall("l", "list_tasks", {}))
    assert first.count("Task ") == 20 and "list_tasks with page=2 for more" in first
    last = use_tool(client, script, ToolCall("l", "list_tasks", {"page": 3}))
    assert last.count("Task ") == 5 and "the last of them" in last


def test_the_same_call_with_the_same_long_answer_is_not_sent_again(
    client: TestClient, script: Script
) -> None:
    from nexusai.modules.agent.providers import TextChunk
    from test_chat_engine_tools import chat, new_session

    use_tool(
        client,
        script,
        ToolCall("c", "create_tasks", {"tasks": [{"title": f"Task {n}"} for n in range(25)]}),
    )
    session = new_session(client)
    call: dict[str, Any] = {}
    script.replies = [
        [ToolCall("a", "list_tasks", call)],
        [ToolCall("b", "list_tasks", call)],
        [TextChunk("Done.")],
    ]
    chat(client, session, "List my tasks")
    first = script.requests[-2].messages[-1].text
    second = script.requests[-1].messages[-1].text
    assert first.count("Task ") == 20
    assert second.startswith("Same answer as the last time") and "page" in second


def test_every_tool_takes_each_argument_its_schema_offers(client: TestClient) -> None:
    # delete_file shared read_file's schema, so it was offered an offset it couldn't take.
    import inspect

    for tool in tools.build_tools(agent_module.current().ctx, "s", tools.RunControl()):
        schema = tool.args_schema
        if not isinstance(schema, type) or tool.func is None:
            continue
        taken = inspect.signature(tool.func).parameters
        if any(p.kind is p.VAR_KEYWORD for p in taken.values()):
            continue
        offered = set(schema.model_fields) - set(taken)
        assert not offered, f"{tool.name} is offered {offered} but doesn't take them"
