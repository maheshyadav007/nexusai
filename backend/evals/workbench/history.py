"""Immutable baseline registration and matched commit/model comparisons."""

import hashlib
import json
from pathlib import Path

from .metrics import summarize
from .schema import Run


def register(run_path: Path, destination: Path, label: str) -> None:
    run = Run.model_validate_json(run_path.read_text())
    if not summarize(run)["complete_selection"]:
        raise ValueError("Cannot baseline an incomplete run")
    if destination.exists():
        raise ValueError("Baseline already exists; choose a new versioned name")
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(
            {
                "label": label,
                "run": str(run_path.resolve()),
                "sha256": hashlib.sha256(run_path.read_bytes()).hexdigest(),
                "commit": run.provenance.get("git_commit"),
                "dirty": run.provenance.get("dirty"),
                "code_digest": run.provenance.get("code_digest"),
            },
            indent=2,
        )
        + "\n"
    )


def compare(baseline: Run, candidate: Run) -> dict:
    reasons = []
    for field in ("mode", "effort", "repeat", "arms"):
        if getattr(baseline, field) != getattr(candidate, field):
            reasons.append(field + " changed")
    for field in (
        "selected_case_digest",
        "grader_digest",
        "agent_artifact_digest",
        "background_learning",
    ):
        if baseline.provenance.get(field) != candidate.provenance.get(field):
            reasons.append(field + " changed")
    if not baseline.provenance.get("selected_case_digest"):
        reasons.append("legacy run lacks selected-case fingerprint")
    a = {(t.scenario, t.arm, t.repeat, t.seed): t for t in baseline.trials}
    b = {(t.scenario, t.arm, t.repeat, t.seed): t for t in candidate.trials}
    if set(a) != set(b) or len(a) != len(baseline.trials) or len(b) != len(candidate.trials):
        reasons.append("trial matrix changed or duplicated")
    if (
        not summarize(baseline)["complete_selection"]
        or not summarize(candidate)["complete_selection"]
    ):
        reasons.append("incomplete run")
    if any(t.status not in {"passed", "failed"} for t in [*a.values(), *b.values()]):
        reasons.append("execution/provider errors require review")
    paired = [(a[k], b[k]) for k in sorted(a.keys() & b.keys())]
    return {
        "comparable": not reasons,
        "reasons": reasons,
        "baseline_commit": baseline.provenance.get("git_commit"),
        "candidate_commit": candidate.provenance.get("git_commit"),
        "baseline_model": baseline.model,
        "candidate_model": candidate.model,
        "comparison_kind": "model_and_harness" if baseline.model != candidate.model else "harness",
        "paired_trials": len(paired),
        "gain_pp": round(
            100
            * sum((y.status == "passed") - (x.status == "passed") for x, y in paired)
            / len(paired),
            2,
        )
        if paired and not reasons
        else None,
        "regressions": [y.id for x, y in paired if x.status == "passed" and y.status != "passed"],
        "improvements": [y.id for x, y in paired if x.status != "passed" and y.status == "passed"],
        "baseline_scores": summarize(baseline),
        "candidate_scores": summarize(candidate),
    }
