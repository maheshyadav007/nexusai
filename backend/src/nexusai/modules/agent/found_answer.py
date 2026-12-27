"""Keeps what Posty had to look for, so the next chat starts from it (IL-53).

Small models rarely call write_memory for what they found (0 of 4 on GPT-6 Luna, 2026-12-26), so
the app does it: when a question was answered from what a tool showed, one tiny question to the same
model says whether that lasts, and puts it as a note. Code checks the note holds only what was shown.
Night shift goes over the rest."""

import json
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import structlog

from nexusai.kernel.module import Context
from nexusai.modules.agent import (
    cards,
    citations,
    findings,
    gateway,
    memory_rows,
    night_shift,
    policy,
    ui_stream,
)
from nexusai.modules.agent.chat_steps import NOT_STEPS
from nexusai.modules.agent.gateway import Layer
from nexusai.modules.agent.prompt_data import untrusted
from nexusai.modules.agent.prompts_builder import packaged
from nexusai.modules.agent.providers import Message

log = structlog.get_logger()
# A longer answer is a summary or a list, not one fact.
ANSWER_CHARS = 700
QUESTION_CHARS = 600
NOTE_CHARS = 400
# How long the end of a reply waits for the note.
SECONDS = 10.0
AGENT = "note-check"
_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix=AGENT)


def write(ctx: Context, question: str, answer: str, model: str | None) -> str:
    """The answer as a note, by the model, or nothing when it won't last."""
    result = gateway.call_model(
        ctx,
        agent=AGENT,
        session=None,
        layers=[Layer("Worth a note", packaged("worth-a-note.md"))],
        messages=[Message("user", untrusted(f"Asked: {question}\n\nAnswered: {answer}"))],
        model_override=model,
        effort="low",
    )
    note = " ".join(citations.MARKER.sub("", result.text).split())
    return "" if note.strip(".*\"'` ").upper() == "NONE" else note


def holds(note: str, question: str, shown: str) -> bool:
    """Whether every name, number and link in it is one a tool showed or the person wrote, so
    nothing the model made up is kept, and it says more than was asked. Never an order."""
    there = night_shift.tokens(shown)
    added = night_shift.content(note) - night_shift.content(question)
    backed = {word for word in added if night_shift.backed(word, there)}
    return (
        bool(backed)
        and len(note) <= NOTE_CHARS
        and not findings.ORDER.search(note)
        and night_shift.held(note, f"{shown}\n{question}")
    )


def parts(
    ctx: Context, session: str, turn: int, last: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Saves it, and gives what the chat shows for it: the same as when Posty saves one itself,
    so it's Noted there with Undo. `last` is the turn's parts not written yet."""
    try:
        return _parts(ctx, session, turn, last)
    except Exception:
        # The answer is what matters; Night shift reads this chat later anyway.
        log.exception("found_answer_failed", turn=turn)
        return []


def _is_a_job(tool: str) -> bool:
    """Whether it changed something in the app, or saved a note itself. What the person's own
    servers do isn't known, and most of it is looking things up."""
    return (
        tool != "ask_user"
        and not tool.startswith(policy.CONNECTOR_PREFIX)
        and policy.changes_something(tool)
    )


def _parts(
    ctx: Context, session: str, turn: int, last: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    db = ctx.bus.db
    [row] = db.fetch_all(
        "SELECT t.text, t.origin, s.agent, s.model FROM agent_turns t JOIN agent_sessions s"
        " ON s.id = t.session WHERE t.id = ?",
        (turn,),
    )
    if row["origin"] != "person" or cards.engine(db, row["agent"] or "session") != "session":
        return []
    stream = [
        json.loads(part["part"])
        for part in db.fetch_all("SELECT part FROM agent_parts WHERE turn = ? ORDER BY id", (turn,))
    ]
    if not any("toolName" in part for part in stream):
        return []
    shown = ui_stream.assemble_messages([{"id": turn, "text": "", "parts": [*stream, *last]}])
    outputs, answer, sources = [], "", list[str]()
    for part in shown[-1]["parts"]:
        kind = str(part.get("type", ""))
        tool = kind.removeprefix("tool-")
        if kind == "text":
            answer = str(part.get("text", "")).strip() or answer
        elif kind == "data-sources":
            sources = [citations.mark(one["kind"], one["ref"]) for one in part["data"]["sources"]]
        elif tool != kind and _is_a_job(tool):
            return []
        elif tool != kind and tool not in NOT_STEPS and part.get("state") == "output-available":
            outputs.append(str(part.get("output") or ""))
    question, seen = " ".join(row["text"].split()), "\n".join(outputs)
    if (
        not outputs
        or not answer
        or len(answer) > ANSWER_CHARS
        or len(question) > QUESTION_CHARS
        or night_shift.others_speak(db, session)
        or night_shift.read_hidden_mail(db, session)
    ):
        return []
    chosen = row["model"] or cards.model_of(db, row["agent"] or "session")
    fact = _pool.submit(write, ctx, question, answer, chosen).result(SECONDS)
    if not fact or not holds(fact, question, seen) or _held_already(ctx, fact, question, seen):
        return []
    if not sources:
        # Not cited, so its source is known only when one thing was read.
        read = {m.group(1, 2) for m in citations.MARKER.finditer(seen)}
        sources = [citations.mark(*one) for one in read] if len(read) == 1 else []
    asked = question[:80]
    kept = findings.keep(
        ctx,
        fact,
        source=cards.name(db, "session"),
        agent="session",
        evidence=[f"chat:{session}#{turn} {asked}", *sources],
    )
    if kept.outcome != "kept" or kept.row is None:
        return []
    call = f"app-found-{uuid.uuid4().hex}"
    return [
        {
            "type": "tool-input-available",
            "toolCallId": call,
            "toolName": "write_memory",
            "input": {"text": fact, "kind": "fact", "topic": memory_rows.FOUND},
        },
        {
            "type": "tool-output-available",
            "toolCallId": call,
            "output": f"Noted as memory {kept.row.id}, used from the next chat.",
        },
    ]


def _held_already(ctx: Context, fact: str, question: str, shown: str) -> bool:
    """Whether a note in use already gives this answer, asked in other words."""
    # A sentence's first word has a capital whatever it is, so a name is one in what was read.
    names = night_shift.names_in(fact) & night_shift.names_in(shown)
    told = names - night_shift.names_in(question)
    return bool(told) and any(
        told <= set(night_shift.tokens(row.text))
        for row in memory_rows.listing(ctx)
        if row.kind == "fact" and row.status == "active" and not row.expired
    )
