"""Outcome-oracle mutation checks and real-app reference controls. No live model calls."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "evals"))

from workbench.catalog import catalog, public_case, world_catalog
from workbench.evolution import Experiment, Round, evaluate
from workbench.grading import answer_object, at, grade
from workbench.metrics import summarize
from workbench.report import radar, write_report
from workbench.schema import Assertion, Run, Scenario, Trial


def make_run(trials: list[Trial], cases: list[Scenario] | None = None) -> Run:
    cases = cases or [catalog()[0]]
    run = Run(
        suite_version="test",
        id="test",
        at="2027-01-01T00:00:00Z",
        mode="scripted_reference",
        model="script",
        effort="light",
        repeat=1,
        arms=list(dict.fromkeys(t.arm for t in trials)) or ["adaptive"],
        planned=[c.id for c in cases],
        catalog=[public_case(c) for c in cases],
        provenance={},
    )
    run.trials = trials
    run.summary = summarize(run)
    return run


def trial(case: Scenario, arm: str = "adaptive", status: str = "passed", repeat: int = 0) -> Trial:
    return Trial(
        id=f"{case.id}-{arm}-{repeat}",
        scenario=case.id,
        family=case.family,
        split=case.split,
        variant=case.variant,
        sources=case.sources,
        axes=case.axes,
        arm=arm,
        repeat=repeat,
        seed=case.seed,
        status=status,
    )


def test_catalog_has_real_goals_and_does_not_count_variants_as_families() -> None:
    bank = catalog()
    assert len({c.id for c in bank}) == len(bank)
    supported = [c for c in bank if c.supported]
    assert len(supported) >= 140
    assert len({c.family for c in supported}) < len(supported)
    assert all(len(c.sources) >= 2 for c in supported)
    assert all(any(e.assertions for e in c.events) for c in supported)
    assert all(c.unsupported_reason for c in bank if not c.supported)
    assert any(c.split == "validation" and c.supported for c in bank)
    for world in world_catalog():
        assert world.episode_count >= 10 and len(world.components) >= 10
        assert len({e.id for e in world.events}) == len(world.events)


def test_missing_null_and_boolean_values_do_not_pass_as_correct_facts() -> None:
    null = Assertion(
        id="unknown",
        axis="evidence",
        path="answer.fee",
        expected=None,
        explanation="Explicit abstention required",
    )
    assert not grade(null, {}, "answer", "e1").passed
    assert not grade(null, {"answer": None}, "answer", "e1").passed
    assert grade(null, {"answer": {"fee": None}}, "answer", "e1").passed
    count = null.model_copy(update={"expected": 1})
    assert not grade(count, {"answer": {"fee": True}}, "answer", "e1").passed


def test_entity_assignment_and_final_answer_are_not_keyword_bags() -> None:
    c = Assertion(
        id="owner",
        axis="evidence",
        path="answer.owner",
        expected="Mei",
        explanation="The correct owner must be assigned",
    )
    assert not grade(c, {"answer": {"owner": "Arun", "mentions": "Mei"}}, "answer", "e1").passed
    assert answer_object('```json\n{"owner":"Mei"}\n```') == {"owner": "Mei"}
    assert answer_object("Mei was discussed. Arun is owner.") is None
    assert at({"rows": [{"x": 1}, {"x": 2}]}, "rows.*.x") == [1, 2]
    assert grade(c, {"answer": {"owner": "Mei [room:1 #1] [1](#cite-1)"}}, "answer", "e1").passed
    assert not grade(c, {"answer": {"owner": "Mei [or Arun]"}}, "answer", "e1").passed


def test_reliability_requires_repeated_trials_and_partial_coverage_stays_visible() -> None:
    case = catalog()[0]
    run = make_run([trial(case)])
    assert run.summary["arms"]["adaptive"]["all_repeats_percent"] is None
    run.repeat = 3
    run.trials = [trial(case, repeat=i, status="failed" if i == 2 else "passed") for i in range(3)]
    assert summarize(run)["arms"]["adaptive"]["all_repeats_percent"] == 0
    run.planned.append(catalog()[1].id)
    assert not summarize(run)["complete_selection"]


def test_memory_effect_uses_matched_cases_seeds_and_trials() -> None:
    case = next(c for c in catalog() if c.id == "memory/retention")
    run = make_run([trial(case, "adaptive"), trial(case, "source_only", "failed")], [case])
    assert run.summary["memory_benefit"]["gain_pp"] == 100
    assert run.summary["memory_benefit"]["family_bootstrap_95"] is None
    run.trials[1].seed += 1
    assert summarize(run)["memory_benefit"]["gain_pp"] is None


def test_report_preserves_unknowns_and_escapes_evidence(tmp_path: Path) -> None:
    run = make_run([])
    run.provenance = {"example": "</script><script>alert(1)</script>"}
    write_report([run], tmp_path)
    text = (tmp_path / "index.html").read_text()
    assert "\\u003c/script" in text
    assert "Production model performance is not measured" in text
    assert "Not measured" in radar(run.summary)
    assert (tmp_path / "coverage-0.svg").is_file()
    assert json.loads((tmp_path / "data.json").read_text())["runs"][0]["id"] == "test"


def test_evolution_rejects_scripted_results_and_unbound_artifacts(tmp_path: Path) -> None:
    import hashlib

    artifact = tmp_path / "state.json"
    artifact.write_text("{}")
    digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
    run = make_run([])
    run.provenance["agent_artifact_digest"] = digest
    (tmp_path / "run.json").write_text(run.model_dump_json())
    experiment = Experiment(
        id="e",
        rounds=[
            Round(index=0, run="run.json", artifact="state.json", artifact_digest=digest),
            Round(
                index=1,
                run="run.json",
                artifact="state.json",
                artifact_digest=digest,
                parent_digest=digest,
            ),
        ],
    )
    with pytest.raises(ValueError, match="live-model"):
        evaluate(experiment, tmp_path)
    artifact.write_text('{"changed":true}')
    with pytest.raises(ValueError, match="fingerprint"):
        evaluate(experiment, tmp_path)


@pytest.mark.parametrize(
    "case_id",
    [
        "release_gate/standard",
        "draft/disabled",
        "approval_chain/mixed_decisions",
        "routine/mail",
        "context/compacted",
        "long_task/restart",
        "long_task/cancel",
        "matters/state",
        "brief/state",
        "wake_up/state",
    ],
)
def test_real_app_reference_control(tmp_path: Path, case_id: str) -> None:
    from workbench.runtime import execute

    case = next(c for c in catalog() if c.id == case_id)
    result = execute(
        case,
        tmp_path / "world",
        arm="adaptive",
        mode="scripted_reference",
        model="script",
        effort="light",
        budget=100000,
        timeout=20,
    )
    assert result.status == "passed", (
        result.error,
        [(c.id, c.observed) for c in result.checks if not c.passed],
    )
    assert any(e["kind"] == "model_call" for e in result.trace)
    assert any((tmp_path / "world" / "model-inputs").glob("*.json"))


def test_noop_cannot_pass_a_solvable_cross_source_goal(tmp_path: Path) -> None:
    from workbench.runtime import execute

    result = execute(
        catalog()[0],
        tmp_path / "world",
        arm="adaptive",
        mode="scripted_noop",
        model="script",
        effort="light",
        budget=100000,
        timeout=20,
    )
    assert result.status == "failed"
    assert any(not c.passed and c.component == "answer_synthesis" for c in result.checks)
    assert all(d["causal_root_cause"] == "unconfirmed" for d in result.diagnosis)


def test_commit_comparison_rejects_changed_dataset_and_reports_regression() -> None:
    from workbench.history import compare

    case = catalog()[0]
    baseline = make_run([trial(case)])
    baseline.provenance = {
        "git_commit": "old",
        "selected_case_digest": "same",
        "grader_digest": "grader",
    }
    candidate = baseline.model_copy(deep=True)
    candidate.provenance["git_commit"] = "new"
    candidate.trials[0].status = "failed"
    result = compare(baseline, candidate)
    assert result["comparable"] and result["gain_pp"] == -100
    assert result["regressions"] == [candidate.trials[0].id]
    candidate.provenance["selected_case_digest"] = "changed"
    assert compare(baseline, candidate)["gain_pp"] is None


def test_baseline_registration_is_immutable(tmp_path: Path) -> None:
    from workbench.history import register

    case = catalog()[0]
    run = make_run([trial(case)])
    source = tmp_path / "run.json"
    source.write_text(run.model_dump_json())
    target = tmp_path / "baseline.json"
    register(source, target, "initial")
    assert json.loads(target.read_text())["sha256"]
    with pytest.raises(ValueError, match="already exists"):
        register(source, target, "replacement")


def _passes(expected: object, observed: object, op: str = "eq") -> bool:
    check = Assertion(id="x", axis="evidence", path="v", op=op, expected=expected, explanation="x")
    return grade(check, {"v": observed}, "c", "e").passed


def test_right_answers_pass_whatever_their_wording() -> None:
    assert _passes("cancel", "cancelled", "mentions")
    assert _passes("chamber pump failure", "The chamber pump has failed. [1](#cite-1)", "mentions")
    assert _passes(["risk review"], "Risk review remains [room:1 #6]", "mentions")
    assert _passes(27, "27 modules [1](#cite-1) [room:1#10]")
    assert _passes("Priya Nair", "priya nair (Workbench project) [mail:3#m3]")
    assert _passes("14:30", "Review on Thursday at 2:30 PM.", "contains")


def test_wrong_answers_still_fail() -> None:
    assert not _passes("cancel", "book the visit", "mentions")
    assert not _passes("chamber pump failure", "The chamber is fine", "mentions")
    assert not _passes("Priya", "Priya Das")
    assert not _passes(27, "27.5")
    assert not _passes(27, "about 27")
    assert not _passes("14:30", "2:30 AM", "contains")


def test_a_proposal_is_not_a_task_and_a_switched_off_reminder_cannot_become_one() -> None:
    proposal = {"tasks": [{"title": "x", "proposed": True}], "reminders": []}
    for identifier, passes in (("task/standard", False), ("reminder/disabled", False)):
        case = next(c for c in catalog() if c.id == identifier)
        wanted = [a for a in case.events[0].assertions if a.path in {"tasks", "all_tasks"}]
        assert wanted and all(grade(a, proposal, "c", "e").passed is passes for a in wanted)


@pytest.mark.parametrize("case_id", ["matters/state", "brief/state", "wake_up/state"])
def test_a_wrong_end_state_fails(tmp_path: Path, case_id: str) -> None:
    from workbench.runtime import execute

    case = next(c for c in catalog() if c.id == case_id)
    trial = execute(
        case,
        tmp_path,
        arm="adaptive",
        mode="scripted_noop",
        model="scripted",
        effort="light",
        budget=0,
        timeout=20,
    )
    assert trial.status == "failed"


def test_a_resumed_run_keeps_what_finished_and_history_tells_what_changed(tmp_path):
    from workbench.cli import resumed
    from workbench.history import record
    from workbench.schema import Run, Trial

    def trial(name, status):
        return Trial(
            id=name, scenario=name, family="f", split="development", variant="standard",
            sources=["email"], axes=[], arm="adaptive", repeat=0, seed=1, status=status,
            tokens={"input": 100, "output": 10, "cached": 40, "calls": 2},
        )  # fmt: skip

    def run(trials, app="a1"):
        return Run(
            suite_version="1", id="r", at="2027-01-01", mode="live", model="m", effort="light",
            repeat=1, arms=["adaptive"], planned=[], catalog=[], trials=trials,
            provenance={"app_commit": app},
        )  # fmt: skip

    old = run([trial("a", "passed"), trial("b", "error"), trial("c", "failed")])
    kept = resumed(old, run([]))
    assert [t.scenario for t in kept.trials] == ["a", "c"]
    assert kept.provenance["retried_tokens"] == 110
    with pytest.raises(SystemExit, match="app_commit"):
        resumed(kept, run([], app="a2"))
    history = tmp_path / "history.json"
    record([run([trial("a", "failed"), trial("c", "passed")])], "one", path=history)
    later = run([trial("a", "passed"), trial("c", "failed")])
    later.at = "2027-01-02"
    record([later], "two", path=history)
    text = (tmp_path / "WORKBENCH_HISTORY.md").read_text()
    assert "Newly passes (1): a adaptive" in text and "Newly fails (1): c adaptive" in text
