# ruff: noqa: F811
"""Saving what worked in a chat as a skill (docs/SKILLS_AND_ROUTINES_PLAN.md §4.2): /save-as-skill
loads skill-creator, read_chat_steps lays the chat out by code, save_skill asks before saving."""

import threading
from typing import Any

from fastapi.testclient import TestClient

from nexusai.modules.agent import chat_steps, skills
from nexusai.modules.agent import module as agent_module
from nexusai.modules.agent.providers import TextChunk, ToolCall
from test_agent_work import (
    Script,
    app_config,  # noqa: F401
    client,  # noqa: F401
    fake,  # noqa: F401
    script,  # noqa: F401
    wait,
)
from test_chat_engine_tools import chat, last_result, new_session


def offered(request: Any) -> set[str]:
    return {tool.name for tool in request.tools}


def said(request: Any) -> str:
    return "\n".join(str(message.text) for message in request.messages)


def taught(client: TestClient, script: Script, session: str) -> None:
    """A short trial-and-error chat: an ask, a correction with a format, then thanks."""
    script.replies = [
        [ToolCall("a", "list_tasks", {})],
        [TextChunk("- Send the report\n- Book the room")],
    ]
    chat(client, session, "List what's due this week")
    script.replies = [
        [ToolCall("b", "list_tasks", {"status": "open"})],
        [ToolCall("c", "list_reminders", {})],
        [TextChunk("- Urgent: send the report\n- Book the room")],
    ]
    chat(client, session, "No, leave out the done ones and put urgent first")
    script.replies = [[TextChunk("Glad it helped.")]]
    chat(client, session, "thanks")


def test_save_as_skill_loads_the_creator_and_reads_the_chat_by_code(
    client: TestClient, script: Script
) -> None:
    session = new_session(client)
    taught(client, script, session)
    script.replies = [[ToolCall("r", "read_chat_steps", {})], [TextChunk("Saving it.")]]
    chat(client, session, "/save-as-skill")
    first = script.requests[-2]
    # Said plainly beside the message, so even a small model starts the right way.
    assert "Load skill-creator with load_skill" in said(first)
    assert "read_chat_steps" in said(first)
    result = last_result(script)
    assert "One goal in this chat." in result
    assert "List what's due this week" in result
    assert "Corrections (1)" in result and "leave out the done ones" in result
    assert "- list_tasks(" in result and "- list_reminders(" in result
    assert "the person accepted it" in result
    assert "format set yes" in result and "So: make a skill." in result
    # The save request itself isn't part of the job.
    assert "/save-as-skill" not in result.split("Goal 1", 1)[1]


def test_separate_jobs_in_one_chat_are_separate_goals(client: TestClient, script: Script) -> None:
    session = new_session(client)
    taught(client, script, session)
    script.replies = [[ToolCall("d", "list_reminders", {})], [TextChunk("Two reminders.")]]
    chat(client, session, "What reminders do I have tomorrow")
    found = chat_steps.goals(agent_module.current().db, session)
    assert len(found) == 2
    assert found[0].corrections and found[0].accepted and found[0].worth_a_skill
    assert not found[1].corrections and not found[1].worth_a_skill
    text = chat_steps.describe(found)
    assert text.startswith("2 goals in this chat. Ask the person which to save")
    assert "Goal 2 (the latest): What reminders do I have tomorrow" in text
    assert "too simple for a skill" in text


def test_an_empty_chat_has_nothing_to_save(client: TestClient) -> None:
    session = new_session(client)
    text = chat_steps.describe(chat_steps.goals(agent_module.current().db, session))
    assert "nothing to save yet" in text


def test_a_loaded_skill_brings_its_tools_into_view(client: TestClient, script: Script) -> None:
    session = new_session(client)
    script.replies = [
        [ToolCall("l", "load_skill", {"name": "skill-creator"})],
        [TextChunk("Loaded.")],
    ]
    chat(client, session, "Save this as a skill")
    before, after = script.requests[-2], script.requests[-1]
    # Hidden at first, so the lead's every call stays small, and shown once the skill is loaded.
    assert "save_skill" not in offered(before) and "read_chat_steps" not in offered(before)
    assert {"read_chat_steps", "list_skills", "save_skill"} <= offered(after)
    # Always listed, so plain words find it as surely as /save-as-skill does.
    assert "skill-creator: Turns what worked" in str(before.instructions)


SKILL = {
    "name": "listing-due-work",
    "description": "Lists what's due this week, urgent first. Use when asked what's due.",
    "instructions": "## Steps\n1. Call list_tasks.\n\n## Rules\n- Leave out done tasks.",
    "uses_tools": ["list_tasks"],
}


def test_save_skill_asks_then_saves_it_on(client: TestClient, script: Script) -> None:
    session = new_session(client)
    script.replies = [[ToolCall("s", "save_skill", SKILL)], [TextChunk("Saved.")]]
    threading.Thread(target=chat, args=(client, session, "Save it"), daemon=True).start()
    cards = wait(lambda: client.post("/api/queries/approvals.list").json()["approvals"], "a card")
    card = cards[0]
    assert card["summary"] == "Add skill listing-due-work"
    assert "Leave out done tasks." in card["detail"]
    client.post("/api/commands/approvals.decide", json={"id": card["id"], "choice": "once"})
    listed = wait(
        lambda: [
            s
            for s in client.post("/api/queries/skills.list").json()["skills"]
            if s["name"] == "listing-due-work"
        ],
        "the skill saved",
    )
    assert listed[0]["active"] and listed[0]["origin"] == "yours"
    assert listed[0]["needs_tools"] == ["list_tasks"]
    ctx = agent_module.current().ctx
    assert "Leave out done tasks." in skills.load(ctx, session, "session", "listing-due-work")


def test_save_skill_refuses_unknown_tools_and_built_in_names(
    client: TestClient, script: Script
) -> None:
    session = new_session(client)
    script.replies = [
        [ToolCall("u", "save_skill", {**SKILL, "uses_tools": ["no_such_tool"]})],
        [TextChunk("ok")],
    ]
    chat(client, session, "Save it")
    assert "no tool called no_such_tool" in last_result(script)
    script.replies = [
        [ToolCall("b", "save_skill", {**SKILL, "name": "meeting-prep"})],
        [TextChunk("ok")],
    ]
    chat(client, session, "Save it")
    assert "comes with the app" in last_result(script)
    assert not client.post("/api/queries/approvals.list").json()["approvals"]


def test_list_skills_shows_built_in_ones(client: TestClient, script: Script) -> None:
    session = new_session(client)
    script.replies = [[ToolCall("k", "list_skills", {})], [TextChunk("ok")]]
    chat(client, session, "Which skills are there")
    result = last_result(script)
    assert "- skill-creator [built in]:" in result and "- drafting-replies [built in]:" in result


def test_the_chat_offers_save_as_skill(client: TestClient) -> None:
    entries = client.post("/api/queries/chat.entries").json()
    names = {entry["name"] for entry in entries["slash"] if entry["kind"] == "action"}
    assert "save-as-skill" in names


def ids_match(request: Any) -> list[str]:
    """Tool results the model is sent whose call it never made (a server refuses these)."""
    made = {call.id for m in request.messages for call in m.tool_calls}
    return [
        m.tool_call_id for m in request.messages if m.role == "tool" and m.tool_call_id not in made
    ]


def test_saving_a_skill_after_a_question_sends_the_model_only_its_own_call_ids(
    client: TestClient, script: Script
) -> None:
    """Real run 2026-12-02: save_skill's approval stopped the chat with "No tool invocation found
    for tool call ID …#skill": the approval was announced under its stored id, which the chat
    can't match to a tool. The chat must hear the call itself."""
    session = new_session(client)
    script.replies = [
        [ToolCall("q", "ask_user", {"question": "Which one?", "options": ["A", "B"]})],
        [ToolCall("s", "save_skill", SKILL)],
        [TextChunk("Saved.")],
    ]
    threading.Thread(target=chat, args=(client, session, "Save it"), daemon=True).start()
    ask = wait(lambda: client.post("/api/queries/channel.list").json()["messages"], "ask")[0]
    wait(
        lambda: (
            client.post("/api/queries/session.get", json={"id": session}).json()["session"][
                "status"
            ]
            == "waiting"
        ),
        "waiting",
    )
    client.post("/api/commands/channel.respond", json={"id": ask["id"], "answer": "A"})
    cards = wait(lambda: client.post("/api/queries/approvals.list").json()["approvals"], "a card")
    client.post("/api/commands/approvals.decide", json={"id": cards[0]["id"], "choice": "once"})
    wait(lambda: len(script.requests) >= 3, "the reply after saving")
    assert [ids_match(request) for request in script.requests] == [[], [], []]
    import json as json_lib

    parts = [
        json_lib.loads(row["part"])
        for row in agent_module.current().db.fetch_all("SELECT part FROM agent_parts")
    ]
    approvals = [p for p in parts if str(p.get("type", "")).startswith("tool-approval")]
    assert approvals and {p["toolCallId"] for p in approvals} == {"s"}


def test_an_approval_saved_with_its_stored_id_is_sent_under_the_call() -> None:
    """Parts saved before the fix still say "<call>#skill"; the chat gets the call itself."""
    import json as json_lib

    from nexusai.modules.agent.runtime import shown_part

    stored = json_lib.dumps(
        {"type": "tool-approval-request", "approvalId": "7", "toolCallId": "c1#skill"}
    )
    assert json_lib.loads(shown_part(stored))["toolCallId"] == "c1"
    plain = json_lib.dumps({"type": "text-delta", "delta": "a #hash"})
    assert shown_part(plain) == plain
