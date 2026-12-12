"""The retrieval set (IL-18) and its score, with no model: a case passes when every row it expects
is in the top 5 and no proposed row is. Recall (step 7) must score at least what today scores."""

import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

SET = json.loads((Path(__file__).parent / "fixtures" / "il_retrieval.json").read_text("utf-8"))
TOP = 5
WORD = re.compile(r"[a-z0-9]+")

Rank = Callable[[dict[str, Any], list[dict[str, Any]]], list[str]]


def score(rank: Rank) -> tuple[float, list[str]]:
    """The share of cases that pass, and the inputs of those that don't."""
    proposed = {row["id"] for row in SET["rows"] if row["status"] == "proposed"}
    missed = [
        case["input"]
        for case in SET["cases"]
        if not (
            set(case["expect"]) <= set(top := rank(case, SET["rows"])[:TOP])
            and not proposed & set(top)
        )
    ]
    return 1 - len(missed) / len(SET["cases"]), missed


def shared_words(case: dict[str, Any], rows: list[dict[str, Any]]) -> list[str]:
    """Today's ranking when meaning is off (memory.relevant): rows sharing words with the task,
    most first, with no scope and no status."""
    words = set(WORD.findall(case["input"].lower()))
    overlap = {row["id"]: len(words & set(WORD.findall(row["text"].lower()))) for row in rows}
    return [i for i in sorted(overlap, key=lambda i: -overlap[i]) if overlap[i]]
