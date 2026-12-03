"""The parser table: model replies and the decision or exact error each must give."""

import pytest

from research_engine.contracts import AskParent, CallTool, Report, ToolSpec
from research_engine.parse import parse

TOOLS = [
    ToolSpec(name="doc_search", role="doc_search", description="Search tdocs."),
    ToolSpec(name="doc_read", role="doc_read", description="Read a tdoc."),
]
TASK = "task-1"
REPORT = (
    '{"action":"report","result":{"task_id":"task-1","status":"done","summary":"s","reason":"r"}}'
)

OK: list[tuple[str, str, type]] = [
    (
        "plain call",
        '{"action":"call_tool","tool":"doc_search","args":{"query":"LP-WUS"}}',
        CallTool,
    ),
    ("call without args", '{"action":"call_tool","tool":"doc_read"}', CallTool),
    ("plain report", REPORT, Report),
    ("ask parent", '{"action":"ask_parent","question":"Which release?"}', AskParent),
    ("json fence", f"```json\n{REPORT}\n```", Report),
    ("bare fence", f"```\n{REPORT}\n```", Report),
    ("prose before", f"Here is my answer:\n{REPORT}", Report),
    ("prose after", f"{REPORT}\nHope that helps.", Report),
    ("prose both sides", f"Sure.\n{REPORT}\nDone.", Report),
    (
        "trailing comma in object",
        '{"action":"call_tool","tool":"doc_search","args":{"query":"x",},}',
        CallTool,
    ),
    (
        "trailing comma in list",
        '{"action":"report","result":{"status":"done","summary":"s","reason":"r","blockers":[],}}',
        Report,
    ),
    (
        "comma inside a string stays",
        '{"action":"call_tool","tool":"doc_search","args":{"query":"a,}"}}',
        CallTool,
    ),
    (
        "braces inside a string",
        '{"action":"call_tool","tool":"doc_search","args":{"query":"{x}"}}',
        CallTool,
    ),
    (
        "escaped quote in string",
        '{"action":"call_tool","tool":"doc_search","args":{"query":"say \\"hi\\" }"}}',
        CallTool,
    ),
    (
        "missing task id is filled",
        '{"action":"report","result":{"status":"done","summary":"s","reason":"r"}}',
        Report,
    ),
    ("one object wrapped in a list", '[{"action":"call_tool","tool":"doc_search"}]', CallTool),
    (
        "unicode",
        '{"action":"call_tool","tool":"doc_search","args":{"query":"−6 dB · LP‑WUS"}}',
        CallTool,
    ),
    (
        "newlines and spaces",
        '\n\n  {\n "action" : "call_tool",\n "tool" : "doc_search"\n }  \n',
        CallTool,
    ),
    (
        "full report",
        '{"action":"report","result":{"task_id":"task-1","status":"blocked","summary":"s","reason":"r",'
        '"findings":[{"claim":"c","cites":["R1-1"],"confidence":"low","kind":"gap"}],'
        '"blockers":[{"what_fails":"x","because":"y","try_domains":["radar"]}],'
        '"proposals":[{"title":"t","question":"q","why":"w"}],'
        '"ratings":{"novelty":0.8,"fit":0.7,"feasibility":0.6,"patentability":0.9}}}',
        Report,
    ),
]

BAD: list[tuple[str, str, str]] = [
    ("empty", "", "The reply was empty. Reply with one JSON object."),
    ("only spaces", "   \n ", "The reply was empty. Reply with one JSON object."),
    (
        "only prose",
        "I think we should search for LP-WUS.",
        "No JSON object found. Reply with exactly one JSON object.",
    ),
    (
        "cut off",
        '{"action":"call_tool","tool":"doc_se',
        "The JSON object is not closed; the reply may have been cut off.",
    ),
    (
        "single quotes",
        "{'action':'call_tool','tool':'doc_search'}",
        "The JSON is not valid: Expecting property name enclosed in double quotes (line 1, column 2).",
    ),
    (
        "unquoted key",
        '{action:"call_tool"}',
        "The JSON is not valid: Expecting property name enclosed in double quotes (line 1, column 2).",
    ),
    (
        "missing comma",
        '{"action":"call_tool" "tool":"doc_search"}',
        "The JSON is not valid: Expecting ',' delimiter (line 1, column 23).",
    ),
    (
        "no action",
        '{"tool":"doc_search"}',
        'action must be "call_tool", "call_tools", "report" or "ask_parent".',
    ),
    (
        "unknown action",
        '{"action":"search","tool":"doc_search"}',
        'action must be "call_tool", "call_tools", "report" or "ask_parent".',
    ),
    (
        "unknown tool",
        '{"action":"call_tool","tool":"google"}',
        "Unknown tool 'google'. Tools you can use: doc_search, doc_read.",
    ),
    ("tool missing", '{"action":"call_tool","args":{}}', "field tool is missing."),
    (
        "args not an object",
        '{"action":"call_tool","tool":"doc_search","args":"LP-WUS"}',
        "args: Input should be a valid dictionary.",
    ),
    (
        "extra field on call",
        '{"action":"call_tool","tool":"doc_search","why":"x"}',
        "field why is not allowed; remove it.",
    ),
    ("report without result", '{"action":"report"}', "field result is missing."),
    (
        "summary missing",
        '{"action":"report","result":{"status":"done","reason":"r"}}',
        "field result.summary is missing.",
    ),
    (
        "reason missing",
        '{"action":"report","result":{"status":"done","summary":"s"}}',
        "field result.reason is missing.",
    ),
    (
        "bad status",
        '{"action":"report","result":{"status":"finished","summary":"s","reason":"r"}}',
        "result.status must be 'done', 'blocked' or 'gave_up'.",
    ),
    (
        "bad confidence",
        '{"action":"report","result":{"status":"done","summary":"s","reason":"r","findings":[{"claim":"c","cites":["a"],"confidence":"very"}]}}',
        "result.findings.0.confidence must be 'low', 'med' or 'high'.",
    ),
    (
        "finding without cites",
        '{"action":"report","result":{"status":"done","summary":"s","reason":"r","findings":[{"claim":"c","cites":[],"confidence":"low"}]}}',
        "result.findings.0.cites: List should have at least 1 item after validation, not 0.",
    ),
    (
        "four proposals",
        '{"action":"report","result":{"status":"done","summary":"s","reason":"r","proposals":['
        + ",".join(['{"title":"t","question":"q","why":"w"}'] * 4)
        + "]}}",
        "result.proposals: List should have at most 3 items after validation, not 4.",
    ),
    (
        "rating over 1",
        '{"action":"report","result":{"status":"done","summary":"s","reason":"r","ratings":{"novelty":1.5,"fit":0.5,"feasibility":0.5,"patentability":0.5}}}',
        "result.ratings.novelty: Input should be less than or equal to 1.",
    ),
    (
        "wrong task id",
        '{"action":"report","result":{"task_id":"task-9","status":"done","summary":"s","reason":"r"}}',
        "result.task_id must be 'task-1'.",
    ),
    (
        "wrong contract version",
        '{"action":"report","result":{"contract":"TaskResult@2","status":"done","summary":"s","reason":"r"}}',
        "result.contract must be 'TaskResult@1'.",
    ),
    (
        "model fills spent",
        '{"action":"report","result":{"status":"done","summary":"s","reason":"r","spent":1}}',
        "field result.spent is not allowed; remove it.",
    ),
    (
        "a bare value",
        '"call doc_search"',
        "No JSON object found. Reply with exactly one JSON object.",
    ),
    ("empty object", "{}", 'action must be "call_tool", "call_tools", "report" or "ask_parent".'),
    (
        "question empty",
        '{"action":"ask_parent","question":""}',
        "question: String should have at least 1 character.",
    ),
]


@pytest.mark.parametrize(("name", "reply", "kind"), OK, ids=[c[0] for c in OK])
def test_accepts(name: str, reply: str, kind: type) -> None:
    p = parse(reply, TOOLS, TASK)
    assert p.error is None, p.error
    assert isinstance(p.decision, kind)


@pytest.mark.parametrize(("name", "reply", "error"), BAD, ids=[c[0] for c in BAD])
def test_refuses_with_the_exact_error(name: str, reply: str, error: str) -> None:
    p = parse(reply, TOOLS, TASK)
    assert p.decision is None
    assert p.error == error


def test_a_filled_task_id_is_this_task() -> None:
    p = parse(
        '{"action":"report","result":{"status":"done","summary":"s","reason":"r"}}', TOOLS, TASK
    )
    assert isinstance(p.decision, Report) and p.decision.result.task_id == TASK


def test_two_objects_use_the_first_and_say_so() -> None:
    """Seen on real models: the same call twice, and a call followed by a report guessed before
    any result came back. Only the first was made on what the model knew."""
    twice = parse(REPORT + "\n" + REPORT, TOOLS, "task-1")
    guessed = parse(
        '{"action":"call_tool","tool":"doc_search","args":{}} ' + REPORT, TOOLS, "task-1"
    )
    assert type(twice.decision).__name__ == "Report"
    assert type(guessed.decision).__name__ == "CallTool"  # the guessed report is dropped
    for p in (twice, guessed):
        assert p.error is None
        assert p.note == (
            "You sent 2 JSON objects; only the first was used. "
            "Send one per reply and wait for its result."
        )


def test_a_wrong_list_item_names_the_shape_it_needs() -> None:
    bad = (
        '{"action":"report","result":{"status":"done","summary":"s","reason":"r",'
        '"blockers":[{"what_fails":"x"}]}}'
    )
    assert parse(bad, TOOLS, "task-1").error == (
        "field result.blockers.0.because is missing. (each blocker is "
        '{"what_fails": "...", "because": "..."}, optionally "cites" and "try_domains")'
    )
