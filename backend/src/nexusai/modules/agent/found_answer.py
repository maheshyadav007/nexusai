"""Keeps what Posty had to look for, so the next chat starts from it (IL-53).

Small models rarely call write_memory for what they found (0 of 4 on GPT-6 Luna, 2026-12-26), so
code does it, with no model call: when the person asked where, who, which or how, and the answer
came from what a tool showed, its sentence is saved with the question it answers. Night shift goes
over the rest."""

import json
import re
import uuid
from typing import Any

import structlog

from nexusai.kernel.module import Context
from nexusai.modules.agent import (
    cards,
    citations,
    findings,
    first_look,
    memory_rows,
    night_shift,
    recall,
    ui_stream,
)
from nexusai.modules.agent.chat_steps import NOT_STEPS

log = structlog.get_logger()
QUESTION_CHARS = 200
SENTENCE_CHARS = 240
# A longer answer is a summary or a list, not one fact.
ANSWER_CHARS = 700
# Asked again some day: where something is, who does it, how it's done.
LASTING = re.compile(
    r"\b(?:where|who|whom|whose|which|how (?:do|does|can|to|should)"
    r"|what(?:'s|’s| is| are) (?:the|our|its))\b",
    re.I,
)
# About one email, or how things stand now, so it's soon wrong or never asked again.
PASSING = re.compile(
    r"\b(?:today|tonight|tomorrow|yesterday|now|currently|latest|last|recent\w*|newest|next|new"
    r"|unread|yet|still|this|status of|e-?mails?|mails?|mailed|messages?|inbox|sent|said|says|say"
    r"|replied|reply|repl(?:y|ies)|wrote|write|asked|waiting|need(?:s|ed)? (?:me|my|an? (?:answer|reply))"
    r"|overdue|due|agenda|calendar|meetings?)\b",
    re.I,
)
# In the answer: not found, unsure, about the search itself, or true only for now.
NO_FACT = re.compile(
    r"^\W*(?:i\b|i['’]|here\b|let me|would you|do you|want me|sorry|yes\b|no\b)|\?\s*$"
    r"|\b(?:could|did|do|does|can)(?:n['’]t| not)\b|\bcannot\b|\bno (?:mail|email|document|record|mention)"
    r"|\b(?:not (?:found|mentioned|listed|clear|sure)|nothing|unclear|maybe|perhaps|probably|might|seems?"
    r"|appears?|likely|today|tonight|tomorrow|yesterday|right now|currently)\b",
    re.I,
)
NUMBERED = re.compile(r"\s*\[\d+\]\(#cite-\d+\)")
ADVICE = re.compile(
    r"^(?:you(?:['’]ll| will)? (?:should|need to|have to|can|must)|please)\s+", re.I
)


def plain(text: str) -> str:
    """The answer's words, without markers, bold or bullets."""
    text = NUMBERED.sub("", citations.MARKER.sub("", text))
    text = re.sub(r"\*\*|__|`", "", text)
    return re.sub(r"\s+([.,;:])", r"\1", text).strip()


def _sentences(answer: str) -> list[str]:
    lines = [re.sub(r"^\s*(?:[-*•]|\d+[.)])\s+", "", line) for line in answer.splitlines()]
    return [
        " ".join(part.split())
        for line in lines
        for part in re.split(r"(?<=[.!?])\s+", line)
        if part.strip()
    ]


def fact_in(question: str, answer: str, shown: str) -> str | None:
    """The sentence worth keeping, or None. Every name, number and link in it is one a tool
    showed or the person wrote, so nothing the model made up is kept."""
    question = " ".join(question.split())
    if len(question) > QUESTION_CHARS or not LASTING.search(question) or PASSING.search(question):
        return None
    answer = plain(answer)
    if not answer or len(answer) > ANSWER_CHARS:
        return None
    asked = night_shift.content(question) - first_look.ASKING - recall.STOP
    best: tuple[int, str] | None = None
    for sentence in _sentences(answer):
        if len(sentence) > SENTENCE_CHARS or NO_FACT.search(sentence):
            continue
        if not night_shift.held(sentence, f"{shown}\n{question}"):
            continue
        # What it adds to the question is the answer; a sentence that only repeats it isn't one.
        added = night_shift.content(sentence) - asked
        backed = {w for w in added if night_shift.backed(w, night_shift.tokens(shown))}
        if not backed or 2 * len(backed) < len(added):
            continue
        score = len(backed) + 3 * bool(night_shift.LINK.search(sentence))
        if best is None or score > best[0]:
            best = (score, sentence)
    if best is None:
        return None
    sentence = best[1]
    if asked <= night_shift.content(sentence):
        return sentence
    # "Priya signs it off" says nothing alone, so it's kept with what was asked.
    told = ADVICE.sub("", sentence)
    return f"{question.rstrip(' ?')}? {told[:1].upper()}{told[1:]}"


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


def _parts(
    ctx: Context, session: str, turn: int, last: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    db = ctx.bus.db
    [row] = db.fetch_all(
        "SELECT t.text, t.origin, s.agent FROM agent_turns t JOIN agent_sessions s"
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
        elif tool == "write_memory":
            return []
        elif tool != kind and tool not in NOT_STEPS and part.get("state") == "output-available":
            outputs.append(str(part.get("output") or ""))
    if not outputs:
        return []
    fact = fact_in(row["text"], answer, "\n".join(outputs))
    if (
        fact is None
        or night_shift.others_speak(db, session)
        or night_shift.read_hidden_mail(db, session)
        or _held_already(ctx, fact, row["text"])
    ):
        return []
    asked = " ".join(row["text"].split())[:80]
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


def _held_already(ctx: Context, fact: str, question: str) -> bool:
    """Whether a note in use already gives this answer, asked in other words."""
    told = night_shift.names_in(fact) - night_shift.names_in(question)
    return bool(told) and any(
        told <= set(night_shift.tokens(row.text))
        for row in memory_rows.listing(ctx)
        if row.kind == "fact" and row.status == "active" and not row.expired
    )
