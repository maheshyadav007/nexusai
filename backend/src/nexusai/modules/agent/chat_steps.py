"""What a chat did, read by code for saving it as a skill (docs/SKILLS_AND_ROUTINES_PLAN.md §4.2).

A small model asked to remember a ten-turn chat forgets the corrections, which are the point. So
this reads the saved turns and lays them out: the goals, the person's asks, the tools that ran,
the corrections, the final answer's shape, and the counts that decide whether a skill is worth
making. No model reads or rewrites anything here.
"""

import json
import re
from dataclasses import dataclass, field
from typing import Any

from nexusai.kernel.database import Database
from nexusai.modules.agent import ui_stream

# The person pushing back on the last answer: the same goal, and a rule for the skill.
CORRECTION = re.compile(
    r"^(?:no|nope|not|wrong|instead|rather|actually|but|don'?t|do not|leave out|skip|remove|"
    r"drop|exclude|without|only|put|make it|shorter|longer|less|fewer|fix|change|use)\b"
    r"|\b(?:instead|leave out|don'?t include|do not include|exclude|not that|that's wrong|"
    r"should be|should have|too long|too short|too many|only the|first, then|put \w+ first)\b",
    re.IGNORECASE,
)
# A short "thanks", "perfect", "looks good": the goal ended well, and nothing new was asked.
ACCEPTED = re.compile(
    r"^(?:thanks|thank you|great|perfect|good|nice|yes|ok|okay|looks good|that's it|done|cool)\b",
    re.IGNORECASE,
)
# Carrying on with the same job rather than starting another.
CONTINUES = re.compile(r"^(?:also|and|again|same|too|plus|one more)\b", re.IGNORECASE)
# The person setting how the answer should look.
FORMAT = re.compile(
    r"\b(?:bullets?|table|one line|a line|lines?|short|shorter|brief|sections?|headings?|order|"
    r"first|sorted|sort|format|numbered|list|columns?|under \d+ words|in \d+ words)\b",
    re.IGNORECASE,
)
ACCEPTED_MOST_WORDS = 6
# Tools about the chat or the agent itself, not steps of the job.
NOT_STEPS = frozenset(
    {
        "ask_user",
        "load_skill",
        "read_skill_file",
        "find_tools",
        "write_memory",
        "read_memory",
        "read_chat_steps",
        "list_skills",
        "save_skill",
        "team_inbox",
        "suggest",
        "tell",
    }
)
SHORT = 70
ARGUMENT = 40
# The chat actions that ask for a save aren't part of the job.
SAVE_ASK = re.compile(r"^\s*/save-as-(?:skill|routine)\b", re.IGNORECASE)


@dataclass
class Call:
    name: str
    arguments: str
    ok: bool


@dataclass
class Goal:
    asks: list[str] = field(default_factory=list)
    corrections: list[str] = field(default_factory=list)
    calls: list[Call] = field(default_factory=list)
    answer: str = ""
    accepted: bool = False
    format_set: bool = False

    @property
    def steps(self) -> list[str]:
        """The tools that worked, in the order first used, without the bookkeeping ones."""
        return list(
            dict.fromkeys(
                call.name for call in self.calls if call.ok and call.name not in NOT_STEPS
            )
        )

    @property
    def worth_a_skill(self) -> bool:
        return bool(self.corrections) or len(self.steps) >= 2 or self.format_set


def _short(text: str, most: int = SHORT) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= most else text[: most - 1] + "…"


def _arguments(data: Any) -> str:
    if not isinstance(data, dict):
        return ""
    shown = [
        f"{key}={_short(json.dumps(value) if not isinstance(value, str) else value, ARGUMENT)}"
        for key, value in data.items()
        if value not in (None, "", [], {}) and key != "tool_call_id"
    ]
    return ", ".join(shown[:4])


def _shape(text: str) -> str:
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines:
        return "no written answer"
    bullets = sum(1 for line in lines if re.match(r"\s*(?:[-*•]|\d+[.)])\s", line))
    headings = sum(1 for line in lines if line.lstrip().startswith("#"))
    bits = [f"{len(lines)} lines"]
    if bullets:
        bits.append(f"{bullets} as a list")
    if headings:
        bits.append(f"{headings} headings")
    return f'{", ".join(bits)}; it starts: "{_short(lines[0])}"'


def _kind(ask: str) -> str:
    """How an ask relates to the goal before it: correction, accepted, continues or new."""
    words = ask.split()
    if ACCEPTED.match(ask) and len(words) <= ACCEPTED_MOST_WORDS:
        return "accepted"
    if CORRECTION.search(ask):
        return "correction"
    if CONTINUES.match(ask):
        return "continues"
    return "new"


def goals(db: Database, session: str, before_turn: int | None = None) -> list[Goal]:
    """The chat's goals, oldest first, from the turns it shows (a retried answer's chosen one)."""
    rows = db.fetch_all(
        "SELECT id, text, origin FROM agent_turns WHERE session = ? AND chosen = 1"
        " AND (? IS NULL OR id < ?) ORDER BY id",
        (session, before_turn, before_turn),
    )
    found: list[Goal] = []
    for row in rows:
        ask = str(row["text"] or "").strip()
        from_person = row["origin"] == "person" and ask and not SAVE_ASK.match(ask)
        if from_person:
            kind = _kind(ask) if found else "new"
            if kind == "new":
                found.append(Goal())
            goal = found[-1]
            if kind == "accepted":
                goal.accepted = True
            else:
                goal.asks.append(ask)
                if kind == "correction":
                    goal.corrections.append(ask)
                if FORMAT.search(ask):
                    goal.format_set = True
        if not found:
            continue
        stream = [
            json.loads(part["part"])
            for part in db.fetch_all(
                "SELECT part FROM agent_parts WHERE turn = ? ORDER BY id", (row["id"],)
            )
        ]
        assembled = ui_stream.assemble_messages([{"id": row["id"], "text": "", "parts": stream}])
        parts = assembled[-1]["parts"] if assembled else []
        goal = found[-1]
        texts = []
        for part in parts:
            kind_of = str(part.get("type", ""))
            if kind_of == "text" and str(part.get("text", "")).strip():
                texts.append(str(part["text"]))
            elif kind_of.startswith("tool-"):
                goal.calls.append(
                    Call(
                        kind_of.removeprefix("tool-"),
                        _arguments(part.get("input")),
                        part.get("state") == "output-available"
                        # A tool that said it did nothing didn't work either.
                        and not str(part.get("output", "")).startswith("Not "),
                    )
                )
        if texts:
            goal.answer = texts[-1]
    return [goal for goal in found if goal.asks]


def describe(found: list[Goal]) -> str:
    """The goals as text for the agent, the latest marked, with what the counts decide."""
    if not found:
        return (
            "This chat has nothing to save yet: no request from the person before this one. "
            "Tell them to do the job in the chat first, then save it."
        )
    blocks = []
    for number, goal in enumerate(found, start=1):
        latest = " (the latest)" if number == len(found) else ""
        ended = "the person accepted it" if goal.accepted else "not confirmed"
        lines = [f"Goal {number}{latest}: {_short(goal.asks[0], 160)}", f"Ended: {ended}"]
        later = [ask for ask in goal.asks[1:] if ask not in goal.corrections]
        if later:
            lines.append("Also asked:")
            lines += [f"- {_short(ask, 160)}" for ask in later]
        if goal.corrections:
            lines.append(f"Corrections ({len(goal.corrections)}), each becomes a rule:")
            lines += [f"- {_short(ask, 160)}" for ask in goal.corrections]
        worked = [call for call in goal.calls if call.ok and call.name not in NOT_STEPS]
        if worked:
            lines.append("Tools that worked, in order:")
            lines += [f"- {call.name}({call.arguments})" for call in worked]
        failed = [call for call in goal.calls if not call.ok and call.name not in NOT_STEPS]
        if failed:
            lines.append("Tools that failed or were refused (leave these out of the steps):")
            lines += [f"- {call.name}({call.arguments})" for call in failed]
        lines.append(f"Final answer: {_shape(goal.answer)}")
        decision = "make a skill" if goal.worth_a_skill else "too simple for a skill"
        lines.append(
            f"Counts: corrections {len(goal.corrections)}, tool steps {len(goal.steps)},"
            f" format set {'yes' if goal.format_set else 'no'}. So: {decision}."
        )
        blocks.append("\n".join(lines))
    head = (
        "One goal in this chat."
        if len(found) == 1
        else f"{len(found)} goals in this chat. Ask the person which to save, the latest ticked."
    )
    return head + "\n\n" + "\n\n".join(blocks)
