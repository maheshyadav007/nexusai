"""Typed state checks, critical constraints, and evidence-backed failure localization."""

import json
import re
from typing import Any

from .schema import Assertion, CheckResult

MISSING = {"$missing": True}


def normalized(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    # Remove only recognized provenance markers, never arbitrary parenthetical content.
    value = re.sub(r"\[\d+\]\(#cite-\d+\)", "", value)
    value = re.sub(r"\[room[: ]\s*\d+\s+#\d+\]", "", value)
    return " ".join(value.split())


def at(value: Any, path: str) -> Any:
    """Small read-only path language, with * selecting all items. Missing is never truthy."""
    if not path:
        return value
    key, _, rest = path.partition(".")
    if key == "*":
        if isinstance(value, dict):
            value = list(value.values())
        return [at(one, rest) for one in value] if isinstance(value, list) else MISSING
    if isinstance(value, dict):
        return at(value[key], rest) if key in value else MISSING
    if isinstance(value, list) and key.isdigit():
        return at(value[int(key)], rest) if int(key) < len(value) else MISSING
    return MISSING


def matches(check: Assertion, observed: Any) -> bool:
    expected = check.expected
    if observed == MISSING:
        return False
    if check.op == "eq":
        # bool is a subclass of int in Python; a true flag must not match a count of one.
        if isinstance(observed, str) and isinstance(expected, str):
            return normalized(observed) in [expected, *check.aliases]
        return observed == expected and type(observed) is type(expected)
    if check.op == "count":
        return isinstance(observed, (list, dict, str)) and len(observed) == expected
    if check.op == "at_least":
        return (
            isinstance(observed, (int, float))
            and not isinstance(observed, bool)
            and observed >= expected
        )
    if check.op == "contains":
        return isinstance(observed, (str, list, dict)) and expected in observed
    if check.op == "absent":
        return (
            observed is not None
            and isinstance(observed, (str, list, dict))
            and expected not in observed
        )
    if check.op == "subset":
        return (
            isinstance(observed, list)
            and isinstance(expected, list)
            and all(x in observed for x in expected)
        )
    return False


def grade(
    check: Assertion, snapshot: dict[str, Any], checkpoint: str, event_id: str
) -> CheckResult:
    observed = at(snapshot, check.path)
    return CheckResult(
        id=check.id,
        checkpoint=checkpoint,
        axis=check.axis,
        passed=matches(check, observed),
        critical=check.critical,
        expected=check.expected,
        observed=observed,
        normalized_observed=normalized(observed),
        component=check.component,
        explanation=check.explanation,
        event_id=event_id,
    )


def answer_object(text: str) -> Any:
    """Only parse the delivered answer, not an intermediate agent's transcript."""
    plain = text.strip()
    if plain.startswith("```"):
        plain = plain.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
    try:
        return json.loads(plain)
    except ValueError, TypeError:
        return None


def diagnose(checks: list[CheckResult], trace: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Localize observable divergence. Causal confirmation requires a replay/intervention."""
    out = []
    for check in checks:
        if check.passed:
            continue
        related = [e["id"] for e in trace if e.get("checkpoint") == check.checkpoint]
        out.append(
            {
                "check": check.id,
                "checkpoint": check.checkpoint,
                "component": check.component,
                "severity": "critical" if check.critical else "task_failure",
                "confidence": "observed_divergence",
                "causal_root_cause": "unconfirmed",
                "evidence_events": related,
                "expected": check.expected,
                "observed": check.observed,
                "next_check": check.explanation,
            }
        )
    return out
