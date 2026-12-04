"""Turn a model's reply into one `Decision`, or say exactly what is wrong with it.

Forgiving about wrapping (code fences, a sentence before or after, a trailing comma), strict
about content (one object, a known action, known tools, the right fields). The error text is
sent back to the model as is, so it names the problem and the fix in one line.
"""

import json
import re
from dataclasses import dataclass
from typing import Any

from pydantic import TypeAdapter, ValidationError

from research_engine.contracts.messages import CallTool, CallTools, Decision, Report, ToolSpec

_DECISION: TypeAdapter[Any] = TypeAdapter(Decision)


@dataclass(frozen=True)
class Parsed:
    decision: Any | None
    error: str | None
    raw_json: dict[str, Any] | None = None
    note: str | None = None
    """Something the model should hear although the reply was used (it sent extra)."""

    @property
    def ok(self) -> bool:
        return self.decision is not None


def _objects(text: str) -> tuple[list[str], bool]:
    """Top-level {...} spans, skipping braces inside strings. Second value: one left open."""
    spans, depth, start, in_str, esc = [], 0, -1, False, False
    for i, ch in enumerate(text):
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"' and depth > 0:
            in_str = True
        elif ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}" and depth > 0:
            depth -= 1
            if depth == 0:
                spans.append(text[start : i + 1])
    return spans, depth > 0


_TRAILING_COMMA = re.compile(r",(\s*[}\]])")


def _drop_trailing_commas(s: str) -> str:
    out, in_str, esc, i = [], False, False, 0
    while i < len(s):
        ch = s[i]
        if in_str:
            out.append(ch)
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            i += 1
            continue
        if ch == '"':
            in_str = True
            out.append(ch)
            i += 1
            continue
        m = _TRAILING_COMMA.match(s, i)
        if m:
            out.append(m.group(1))
            i = m.end()
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _where(loc: tuple[Any, ...]) -> str:
    parts = [str(p) for p in loc if p not in ("call_tool", "call_tools", "report", "ask_parent")]
    return ".".join(parts) or "the object"


SHAPES = {
    "findings": 'each finding is {"claim": "...", "cites": ["<source id>"], "confidence": "med"}',
    "blockers": 'each blocker is {"what_fails": "...", "because": "..."}, '
    'optionally "cites" and "try_domains"',
    "proposals": 'each proposal is {"title": "...", "question": "...", "why": "..."}',
    "calls": 'each call is {"tool": "<name>", "args": {...}}',
    "prior_art": 'each prior_art item is {"source": "<source id>", "how_differs": "..."}',
    "ranking": 'each ranking item is {"node_id": "<direction id>", "why": "..."}',
    "duplicates": 'each duplicates item is {"keep": "<finding id>", "drop": ["<finding id>"], '
    '"why": "..."}',
}


def _shape(loc: tuple[Any, ...]) -> str:
    """The shape of the list item an error is in, so the model can fix it in one go."""
    for part in loc:
        if part in SHAPES:
            return f" ({SHAPES[part]})"
    return ""


def explain(e: ValidationError) -> str:
    """The first problem of a validation error, as one sentence a model can act on."""
    return _explain(e)


def _explain(e: ValidationError) -> str:
    err = e.errors()[0]
    where, kind = _where(tuple(err["loc"])), err["type"]
    if kind in ("missing", "extra_forbidden"):
        return _explain_field(where, kind) + _shape(tuple(err["loc"]))
    if kind == "union_tag_invalid" or kind == "union_tag_not_found":
        return 'action must be "call_tool", "call_tools", "report" or "ask_parent".'
    if kind == "literal_error":
        return f"{where} must be {err['ctx']['expected']}."
    return f"{where}: {err['msg']}."


def _explain_field(where: str, kind: str) -> str:
    if kind == "missing":
        return f"field {where} is missing."
    return f"field {where} is not allowed; remove it."


def parse(text: str, tools: list[ToolSpec], task_id: str) -> Parsed:
    if not text.strip():
        return Parsed(None, "The reply was empty. Reply with one JSON object.")
    objs, unclosed = _objects(text)
    if not objs:
        if unclosed:
            return Parsed(None, "The JSON object is not closed; the reply may have been cut off.")
        return Parsed(None, "No JSON object found. Reply with exactly one JSON object.")
    note = None
    if len(objs) > 1:
        # Seen on real models: the same call twice, or a call followed by a report written
        # before any result came back. The first object is the only one made on what the
        # model actually knew, so it is used and the rest are ignored, out loud.
        note = (
            f"You sent {len(objs)} JSON objects; only the first was used. "
            "Send one per reply and wait for its result."
        )
    try:
        data = json.loads(_drop_trailing_commas(objs[0]))
    except json.JSONDecodeError as e:
        return Parsed(None, f"The JSON is not valid: {e.msg} (line {e.lineno}, column {e.colno}).")
    if not isinstance(data, dict):
        return Parsed(None, "Reply with one JSON object, not a list or a value.")

    # The one gap filled for the model: a report without its task id.
    result = data.get("result")
    if data.get("action") == "report" and isinstance(result, dict):
        result.setdefault("task_id", task_id)

    try:
        decision = _DECISION.validate_python(data)
    except ValidationError as e:
        return Parsed(None, _explain(e), data)

    names = [t.name for t in tools]
    asked = [decision.tool] if isinstance(decision, CallTool) else []
    if isinstance(decision, CallTools):  # every tool of a batch is checked, like a single call
        asked = [c.tool for c in decision.calls]
    for name in asked:
        if name not in names:
            known = ", ".join(names) or "none"
            return Parsed(None, f"Unknown tool {name!r}. Tools you can use: {known}.", data)
    if isinstance(decision, Report) and decision.result.task_id != task_id:
        return Parsed(None, f"result.task_id must be {task_id!r}.", data)
    return Parsed(decision, None, data, note)
