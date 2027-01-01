# ruff: noqa: E501
"""Transparent denominators, family-level scores and paired memory effects."""

import random
from collections import Counter, defaultdict
from statistics import mean
from typing import Any

from .schema import AXES, Run, Trial

ATTEMPTED = {"passed", "failed", "error", "budget_exhausted"}


def percent(values: list[bool | float]) -> float | None:
    return round(100 * mean(values), 2) if values else None


def clustered_interval(rows: list[tuple[str, float]], seed: int = 31) -> list[float] | None:
    """Percentile bootstrap over families. A single family cannot establish uncertainty."""
    grouped: dict[str, list[float]] = defaultdict(list)
    for family, value in rows:
        grouped[family].append(value)
    families = list(grouped)
    if len(families) < 2:
        return None
    rng = random.Random(seed)
    samples = sorted(
        mean(mean(grouped[rng.choice(families)]) for _ in families) for _ in range(1000)
    )
    return [round(100 * samples[25], 2), round(100 * samples[974], 2)]


def paired_effect(trials: list[Trial], left: str, right: str) -> dict[str, Any]:
    keyed: dict[tuple[str, int, int], dict[str, Trial]] = defaultdict(dict)
    for t in trials:
        if t.status in ATTEMPTED and ("memory" in t.axes or "learning" in t.axes):
            keyed[(t.scenario, t.seed, t.repeat)][t.arm] = t
    pairs = [(v[left], v[right]) for v in keyed.values() if left in v and right in v]
    differences = [
        (a.family, float(a.status == "passed") - float(b.status == "passed")) for a, b in pairs
    ]
    return {
        "left": left,
        "right": right,
        "pairs": len(pairs),
        "families": len({a.family for a, _ in pairs}),
        "gain_pp": percent([v for _, v in differences]),
        "family_bootstrap_95": clustered_interval(differences),
        "claim": "measured_system_effect" if pairs else "not_measured",
        "limitations": "Paired scripted controls validate the experiment; they do not measure a production model. Small or related families limit generalization.",
    }


def summarize(run: Run) -> dict[str, Any]:
    all_cases = {c["id"]: c for c in run.catalog}
    attempted = [t for t in run.trials if t.status in ATTEMPTED]
    supported = [c for c in run.catalog if c["supported"]]
    finished_ids = {t.scenario for t in attempted}
    scored_ids = {t.scenario for t in attempted if t.status in {"passed", "failed"}}
    primary_arm = "adaptive" if "adaptive" in run.arms else run.arms[0]
    primary = [t for t in attempted if t.arm == primary_arm]
    groups: dict[str, list[Trial]] = defaultdict(list)
    for t in primary:
        groups[t.family].append(t)
    axes = {}
    for axis in AXES:
        declared = [c for c in run.catalog if axis in c["axes"]]
        measured = {
            t.scenario for t in attempted if axis in t.axes and t.status in {"passed", "failed"}
        }
        checks = [c for t in attempted for c in t.checks if c.axis == axis]
        applicable = [t for t in attempted if axis in t.axes]
        axes[axis] = {
            "declared_cases": len(declared),
            "executable_cases": sum(c["supported"] for c in declared),
            "scored_cases": len(measured),
            "coverage_percent": round(100 * len(measured) / len(declared), 2) if declared else None,
            "task_success_percent": percent([t.status == "passed" for t in applicable]),
            "criterion_success_percent": percent([c.passed for c in checks]),
            "assertions": len(checks),
        }
    arms = {}
    for arm in run.arms:
        these = [t for t in attempted if t.arm == arm]
        axes_by_arm = {
            axis: percent([t.status == "passed" for t in these if axis in t.axes]) for axis in AXES
        }
        by_scenario: dict[str, list[Trial]] = defaultdict(list)
        for t in these:
            by_scenario[t.scenario].append(t)
        eligible = [
            rows for rows in by_scenario.values() if len(rows) == run.repeat and run.repeat >= 3
        ]
        arms[arm] = {
            "attempted": len(these),
            "passed": sum(t.status == "passed" for t in these),
            "success_percent": percent([t.status == "passed" for t in these]),
            "axes": axes_by_arm,
            "all_repeats_percent": percent(
                [all(t.status == "passed" for t in rows) for rows in eligible]
            ),
            "reliability_cases": len(eligible),
        }
    failures = Counter(d["component"] for t in run.trials for d in t.diagnosis)
    return {
        "primary_arm": primary_arm,
        "evidence_type": run.mode,
        "is_production_measurement": run.mode == "live",
        "catalog_cases": len(all_cases),
        "catalog_families": len({c["family"] for c in run.catalog}),
        "executable_cases": len(supported),
        "planned_selection": len(run.planned),
        "selected_cases_attempted": len(finished_ids),
        "selected_cases_scored": len(scored_ids),
        "planned_trial_count": len(run.planned) * len(run.arms) * run.repeat,
        "attempted_trials": len(attempted),
        "status_counts": dict(Counter(t.status for t in run.trials)),
        "complete_selection": len(attempted) == len(run.planned) * len(run.arms) * run.repeat
        and not run.stopped,
        "complete_executable_catalog": set(run.planned) == {c["id"] for c in supported}
        and not run.stopped
        and len(attempted) == len(run.planned) * len(run.arms) * run.repeat,
        "family_macro_success": percent(
            [mean(t.status == "passed" for t in rows) for rows in groups.values()]
        ),
        "cross_source_success": percent(
            [t.status == "passed" for t in primary if len(t.sources) >= 2]
        ),
        "critical_violations": sum(
            not c.passed and c.critical for t in run.trials for c in t.checks
        ),
        "axes": axes,
        "arms": arms,
        "failure_components": dict(failures),
        "memory_benefit": paired_effect(run.trials, "adaptive", "source_only"),
        "learning_benefit": paired_effect(run.trials, "adaptive", "frozen"),
        "recursive_improvement": {
            "score": None,
            "status": "not_measured",
            "reason": "Requires comparable held-out runs and an agent-derived parent/candidate artifact lineage; memory growth alone is insufficient.",
        },
        "tokens": {
            key: sum(t.tokens.get(key, 0) for t in attempted)
            for key in ("input", "output", "cached", "calls")
        },
        "seconds": round(sum(t.seconds for t in attempted), 2),
    }
