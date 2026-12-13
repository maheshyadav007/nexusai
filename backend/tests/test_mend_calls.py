"""A tool call with no result breaks every later turn of a chat (2026-12-14: Posty's team_assign
was still waiting when the person wrote "@stark what are you doing?", and every message after
failed with "No tool output found for function call")."""

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from nexusai.modules.agent.context import UNFINISHED, mend


def test_a_call_left_without_a_result_gets_a_stand_in_right_after_it() -> None:
    call = {"id": "c1", "name": "team_assign", "args": {}}
    done = {"id": "c2", "name": "search_mail", "args": {}}
    messages = [
        HumanMessage("ask stark"),
        AIMessage("", tool_calls=[call, done]),
        ToolMessage("found", tool_call_id="c2", name="search_mail"),
        HumanMessage("@stark what are you doing?"),
    ]
    mended = mend(messages)
    assert [type(m).__name__ for m in mended] == [
        "HumanMessage",
        "AIMessage",
        "ToolMessage",
        "ToolMessage",
        "HumanMessage",
    ]
    assert mended[2].tool_call_id == "c1" and mended[2].content == UNFINISHED
    # A chat where every call has its result is sent as it is.
    assert mend(mended) == mended
