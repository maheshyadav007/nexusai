"""Immutable baseline registration and matched commit/model comparisons."""

import hashlib
import json
from pathlib import Path

from .metrics import summarize
from .schema import Run, Trial

HISTORY = Path(__file__).resolve().parents[1] / "results" / "workbench-history.json"
GROUPS = {
    "state": "state",
    "retention": "memory",
    "update": "memory",
    "time": "routines",
    "mail": "routines",
    "retained": "long chats",
    "compacted": "long chats",
    "linked": "long work",
    "complete": "long work",
    "cancel": "long work",
}


def group(trial: Trial) -> str:
    # The arms that are meant to fail show what memory adds; they aren't part of the score.
    if trial.arm != "adaptive":
        return "memory controls"
    if trial.family in {"task", "reminder", "draft", "approval_chain"}:
        return "actions"
    if trial.family == "mixed_channel_task":
        return "long work"
    if trial.scenario.startswith("world/"):
        return "worlds"
    return GROUPS.get(trial.variant, "evidence")


def entry(runs: list[Run], label: str, note: str) -> dict:
    cases: dict[str, dict] = {}
    for run in runs:
        for t in run.trials:
            key = f"{t.scenario} {t.arm}"
            case = cases.setdefault(
                key,
                {"group": group(t), "passed": 0, "tries": 0, "failed_checks": [], "errors": 0,
                 "input": 0, "cached": 0, "output": 0, "calls": 0},
            )  # fmt: skip
            case["tries"] += 1
            case["passed"] += t.status == "passed"
            case["errors"] += t.status not in {"passed", "failed"}
            case["failed_checks"] = sorted(
                {*case["failed_checks"], *(c.id for c in t.checks if not c.passed)}
            )
            for name in ("input", "cached", "output", "calls"):
                case[name] += t.tokens.get(name, 0)
    first = runs[0]
    return {
        "label": label,
        "note": note,
        "at": first.at,
        "model": first.model,
        "effort": first.effort,
        "app_commit": first.provenance.get("app_commit") or first.provenance.get("git_commit"),
        "eval_commit": first.provenance.get("eval_commit") or first.provenance.get("git_commit"),
        "grader_digest": first.provenance.get("current_grader_digest")
        or first.provenance.get("grader_digest"),
        "regraded": bool(first.provenance.get("regraded_from")),
        "cases": dict(sorted(cases.items())),
    }


def totals(cases: list[dict]) -> dict:
    found = {
        name: sum(c[name] for c in cases)
        for name in ("passed", "tries", "errors", "input", "cached", "output", "calls")
    }
    # Each case counts once, by how often it passed, so 1-try and 3-try runs compare.
    rates = [c["passed"] / c["tries"] for c in cases]
    found["score"] = round(100 * sum(rates) / len(rates), 1) if rates else 0.0
    return found


def changes(before: dict, after: dict) -> tuple[list[str], list[str]]:
    """Cases that never passed before and always do now, and the other way round."""
    passes, fails = [], []
    for key, new in after["cases"].items():
        if old := before["cases"].get(key):
            if old["passed"] == 0 and new["passed"] == new["tries"]:
                passes.append(key)
            if old["passed"] == old["tries"] and new["passed"] == 0:
                fails.append(key)
    return passes, fails


def render(entries: list[dict]) -> str:
    out = ["# Workbench history", "", "Written by `workbench_cli.py record`; don't edit.", ""]
    out += [
        "Score: each case counts once, by the share of its tries that passed. Memory's control",
        "arms are left out of the top table.",
        "",
    ]
    columns = "Run|Model|App|Cases|Tries a case|Score|Tokens a try|From cache|Calls a try"
    out += [f"|{columns}|", "|---" * len(columns.split("|")) + "|"]
    for e in entries:
        cases = [c for c in e["cases"].values() if c["group"] != "memory controls"]
        t = totals(cases)
        tries = sorted({c["tries"] for c in cases})
        out.append(
            f"| {e['label']} | {e['model']} {e['effort']} | `{(e['app_commit'] or '')[:8]}` |"
            f" {len(cases)} | {'-'.join(map(str, tries))} | {t['score']}% |"
            f" {(t['input'] + t['output']) // max(t['tries'], 1):,} |"
            f" {round(100 * t['cached'] / max(t['input'], 1))}% |"
            f" {t['calls'] / max(t['tries'], 1):.1f} |"
        )
    names = sorted({c["group"] for e in entries for c in e["cases"].values()})
    labels = " | ".join(e["label"] for e in entries)
    out += ["", "## Score by group", "", f"| Group | {labels} |", "|---" * (len(entries) + 1) + "|"]
    for name in names:
        row = []
        for e in entries:
            t = totals([c for c in e["cases"].values() if c["group"] == name])
            row.append(f"{t['passed']} of {t['tries']}" if t["tries"] else "-")
        out.append(f"| {name} | " + " | ".join(row) + " |")
    for before, after in zip(entries, entries[1:], strict=False):
        passes, fails = changes(before, after)
        out += ["", f"## {before['label']} to {after['label']}", ""]
        out += [f"Newly passes ({len(passes)}): {', '.join(passes) or 'none'}", ""]
        out += [f"Newly fails ({len(fails)}): {', '.join(fails) or 'none'}"]
    return "\n".join(out) + "\n"


def record(runs: list[Run], label: str, note: str = "", path: Path = HISTORY) -> str:
    entries = json.loads(path.read_text()) if path.exists() else []
    entries = [e for e in entries if e["label"] != label] + [entry(runs, label, note)]
    entries.sort(key=lambda e: e["at"])
    path.write_text(json.dumps(entries, indent=1) + "\n")
    path.with_name("WORKBENCH_HISTORY.md").write_text(render(entries))
    return str(path)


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
