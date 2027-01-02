"""Typed state checks, critical constraints, and evidence-backed failure localization."""

import json
import re
from typing import Any

from .schema import Assertion, CheckResult, Scenario, Trial

MISSING = {"$missing": True}


# Where the app says a fact came from, which is not part of the fact.
MARKERS = (
    r"\[\d+\]\(#cite-\d+\)",
    r"\[(?:room|mail)[: ]\s*\d+(?:\s*#\w+)?\]",
    r"\(Workbench project\)",
)


def normalized(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    # Remove only recognized provenance markers, never arbitrary parenthetical content.
    for marker in MARKERS:
        value = re.sub(marker, "", value)
    return " ".join(value.split())


def _clock(text: str) -> str:
    """ "2:30 PM" and "14:30" are the same time."""

    def to_24(found: re.Match[str]) -> str:
        hour = int(found[1]) % 12 + (12 if found[3].lower() == "p" else 0)
        return f"{hour:02}:{found[2]}"

    return re.sub(r"(?i)\b(\d{1,2}):(\d{2})\s*([ap])\.?m\b\.?", to_24, text)


def _mentions(observed: Any, expected: Any) -> bool:
    """Every word of the fact is there, by its stem: "cancelled" says "cancel"."""
    if not isinstance(observed, (str, list)):
        return False
    said = re.findall(
        r"\w+",
        normalized(
            " ".join(map(str, observed)) if isinstance(observed, list) else observed
        ).casefold(),
    )
    wanted = " ".join(expected) if isinstance(expected, list) else str(expected)
    return all(
        any(word.startswith(one[:4] if len(one) > 4 else one) for word in said)
        for one in re.findall(r"\w+", wanted.casefold())
    )


def view(snapshot: dict[str, Any]) -> dict[str, Any]:
    """A proposal waiting for Start is not a task yet: `tasks` are the made ones, `all_tasks` both."""
    if "tasks" not in snapshot or "all_tasks" in snapshot:
        return snapshot
    made = [t for t in snapshot["tasks"] if not t.get("proposed")]
    return {
        **snapshot,
        "all_tasks": snapshot["tasks"],
        "tasks": made,
        "tasks_by_title": {t["title"]: t for t in made},
    }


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
            return normalized(observed).casefold().rstrip(".") in [
                one.casefold() for one in [expected, *check.aliases]
            ]
        # "27 modules" answers a field that asks for 27.
        if type(expected) is int and isinstance(observed, str):
            found = re.match(r"(\d+)(?![\d.,:-])", normalized(observed))
            return bool(found) and int(found[1]) == expected
        return observed == expected and type(observed) is type(expected)
    if check.op == "count":
        return isinstance(observed, (list, dict, str)) and len(observed) == expected
    if check.op == "at_least":
        return (
            isinstance(observed, (int, float))
            and not isinstance(observed, bool)
            and observed >= expected
        )
    if check.op == "mentions":
        return _mentions(observed, expected)
    if check.op == "contains":
        if isinstance(observed, str):
            observed = _clock(observed)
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
    observed = at(view(snapshot), check.path)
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


def regrade(trial: Trial, case: Scenario) -> None:
    """Grade a recorded trial with today's catalogue, from the state saved at each checkpoint."""
    # An error or a spent budget has no end state to grade.
    if trial.status not in {"passed", "failed"}:
        return
    old = {c.id: c for c in trial.checks}
    states = {e["checkpoint"]: e for e in trial.trace if e["kind"] == "checkpoint"}
    checks = []
    for event in case.events:
        for assertion in event.assertions:
            before = old.pop(assertion.id, None)
            # A changed expected fact is a new task, not a regrade of the old one.
            if before and before.expected != assertion.expected:
                raise ValueError(f"Expected outcome changed for {assertion.id}")
            if saved := states.get(event.id):
                checks.append(grade(assertion, saved["state"], event.id, saved["id"]))
    # The rest the runtime made from what happened (approvals). A check no longer in the
    # catalogue is dropped with its old id.
    for result in old.values():
        if not any(mark in result.id for mark in (":before-approval", ":binding", ":unexpected")):
            continue
        observed = result.observed
        if ":before-approval" in result.id and isinstance(observed, list):
            observed = [one for one in observed if not one.get("proposed")]
        again = Assertion(
            id=result.id,
            axis=result.axis,
            path="value",
            expected=result.expected,
            critical=result.critical,
            component=result.component,
            explanation=result.explanation,
        )
        checks.append(grade(again, {"value": observed}, result.checkpoint, result.event_id))
    trial.checks = checks
    trial.status = "passed" if checks and all(c.passed for c in checks) else "failed"
    trial.diagnosis = diagnose(trial.checks, trial.trace)
