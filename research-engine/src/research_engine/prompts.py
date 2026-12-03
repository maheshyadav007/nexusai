"""Render a task as the exact text a model reads, and lint it.

The shape is fixed: the same sections in the same order, empty ones left out. The size is
capped; when the text is too long the book slice is trimmed (findings, then tried, then
signals), never the goal, instructions, tools or reply format.
"""

import hashlib
import json
import re
from typing import Any

from research_engine.contracts.messages import ContextSlice, Profile, TaskAssignment, ToolSpec
from research_engine.profiles import DEFAULT as DEFAULT_PROFILE

ROLE = {
    "plan": "You plan research directions for a search for {aim} in {domain}.",
    "explore": "You research one direction in a search for {aim} in {domain}.",
    "probe": "You answer one narrow question in a search for {aim} in {domain}.",
    "rank": "You compare two candidate ideas from a search for {aim} in {domain}.",
    "draft": "You draft a document from research findings in {domain}.",
}
"""Filled from the book's profile. The default reads "patentable ideas in 3GPP work"."""


def _profile(a: TaskAssignment) -> Profile:
    return a.profile or DEFAULT_PROFILE


def _role(a: TaskAssignment) -> str:
    p = _profile(a)
    return ROLE[a.kind].format(aim=p.aim, domain=p.domain)


REQUIRED = ["## Role", "## Goal", "## Why this matters", "## Instructions", "## Reply format"]


def approx_tokens(text: str) -> int:
    """About four characters a token. Good enough for a cap; no tokenizer needed."""
    return (len(text) + 3) // 4


def _args(tool: ToolSpec) -> str:
    props: dict[str, Any] = tool.input_schema.get("properties", {})
    required = set(tool.input_schema.get("required", []))
    parts = []
    for name, spec in props.items():
        t = spec.get("type", "any") if isinstance(spec, dict) else "any"
        parts.append(f"{name}{'' if name in required else '?'}: {t}")
    return ", ".join(parts)


def _reply_format(a: TaskAssignment) -> str:
    tool = a.tools[0].name if a.tools else "doc_search"
    call = {"action": "call_tool", "tool": tool, "args": {"query": "..."}}
    report: dict[str, Any] = {
        "action": "report",
        "result": {
            "task_id": a.task_id,
            "status": "done",
            "summary": "...",
            "findings": [{"claim": "...", "cites": ["<source id>"], "confidence": "med"}],
            "blockers": [],
            "proposals": [{"title": "...", "question": "...", "why": "..."}],
            "reason": "...",
            "ratings": {c.name: 0.5 for c in _profile(a).criteria},
        },
    }
    lines = [
        "Reply with exactly one JSON object and nothing else. Either call a tool:",
        json.dumps(call, ensure_ascii=False),
    ]
    if a.parallel_tools > 1:  # only shown to workers allowed to batch
        q = {"query": "..."}
        many = {"action": "call_tools", "calls": [{"tool": tool, "args": q}] * 2}
        lines += [
            f"or call up to {a.parallel_tools} tools at once; they run in parallel:",
            json.dumps(many, ensure_ascii=False),
        ]
    lines += [
        "or, when you are done, report:",
        json.dumps(report, ensure_ascii=False),
        'status is "done", "blocked" or "gave_up". confidence is "low", "med" or "high".',
        "cites: source ids you read, or the book's finding ids (f1, ...). Proposals are new "
        "directions, each exactly title, question and why; they cite nothing. Blockers are what "
        "fails, each what_fails and because, with optional cites and try_domains. Leave a list "
        "empty when you have nothing for it.",
        "ratings: each from 0 to 1. "
        + "; ".join(f"{c.name}: {c.means}" for c in _profile(a).criteria)
        + ".",
    ]
    return "\n".join(lines)


def _sections(a: TaskAssignment, c: ContextSlice) -> list[tuple[str, str]]:
    s: list[tuple[str, str]] = [
        ("Role", _role(a)),
        ("Goal", a.goal),
        ("Why this matters", a.why),
        ("Research idea", c.root_goal),
        ("Parent", c.parent_brief),
        (
            "What the book already knows",
            "\n".join(f"[{f.id}] {f.claim} [{', '.join(f.cites)}]" for f in c.top_findings),
        ),
        ("Open blockers", "\n".join(f"- {b}" for b in c.open_blockers)),
        ("Already tried (don't repeat)", "\n".join(f"- {t}" for t in c.already_tried)),
        ("Other threads here (don't duplicate)", "\n".join(f"- {t}" for t in c.sibling_titles)),
        ("New since the last run", "\n".join(f"- {t}" for t in c.signals_since_last_run)),
        ("Instructions", "\n".join(f"{i}. {t}" for i, t in enumerate(a.instructions, 1))),
        ("Skills", "\n\n".join(f"### {k.name}\n{k.text}" for k in a.skills)),
        (
            "Tools",
            "\n".join(f"- {t.name}({_args(t)}): {t.description}" for t in a.tools),
        ),
        (
            "Budget",
            f"At most {a.budget.max_steps} tool calls in this task. Report before you run out.",
        ),
        ("Reply format", _reply_format(a)),
    ]
    return [(h, body) for h, body in s if body.strip()]


def _join(sections: list[tuple[str, str]]) -> str:
    return "\n\n".join(f"## {h}\n{body}" for h, body in sections) + "\n"


def render(a: TaskAssignment, token_cap: int = 6000) -> str:
    c = a.context
    text = _join(_sections(a, c))
    # Trim the slice, least important first, until it fits.
    for field in ("top_findings", "already_tried", "signals_since_last_run", "sibling_titles"):
        while approx_tokens(text) > token_cap and getattr(c, field):
            c = c.model_copy(update={field: getattr(c, field)[:-1]})
            text = _join(_sections(a, c))
    return text


def with_prompt(a: TaskAssignment, token_cap: int = 6000) -> tuple[TaskAssignment, str]:
    """The assignment carrying its rendered prompt, and that prompt's hash for the book."""
    text = render(a, token_cap)
    return a.model_copy(update={"prompt": text}), hashlib.sha256(text.encode()).hexdigest()


_PLACEHOLDER = re.compile(r"\{[a-z_][a-z0-9_]*\}|<<[^>]*>>|\$\{[^}]*\}")


def lint(text: str, a: TaskAssignment, token_cap: int = 6000) -> list[str]:
    """Problems with a rendered prompt. An empty list means it is fit to send."""
    problems = []
    for h in REQUIRED:
        if h not in text:
            problems.append(f"missing section {h!r}")
    if _PLACEHOLDER.search(text):
        problems.append(f"unfilled placeholder {_PLACEHOLDER.search(text).group(0)!r}")  # type: ignore[union-attr]
    if re.search(r"^## [^\n]+\n(?=## |\Z)", text, flags=re.M):
        problems.append("an empty section")
    if approx_tokens(text) > token_cap:
        problems.append(f"about {approx_tokens(text)} tokens, over the cap of {token_cap}")
    if a.goal not in text:
        problems.append("the goal is not in the prompt")
    for t in a.tools:
        if f"- {t.name}(" not in text:
            problems.append(f"tool {t.name} is not listed")
    for i, ins in enumerate(a.instructions, 1):
        if f"{i}. {ins}" not in text:
            problems.append(f"instruction {i} is missing")
    if f'"task_id": "{a.task_id}"' not in text:
        problems.append("the reply format doesn't name this task id")
    return problems
