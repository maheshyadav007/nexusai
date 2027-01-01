"""Resume skips scored outcomes; retrying errors is explicit and retains prior evidence."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "evals"))
from workbench.schema import Run, Trial
from workbench_resume import plan


def test_resume_only_missing_trials_and_never_retries_scored_failures() -> None:
    run = Run(
        suite_version="test",
        id="x",
        at="now",
        mode="scripted_reference",
        model="script",
        effort="light",
        repeat=2,
        arms=["adaptive"],
        planned=["a", "b"],
        catalog=[],
        provenance={},
    )
    for name, status in [("a", "failed"), ("b", "error")]:
        run.trials.append(
            Trial(
                id=name,
                scenario=name,
                family=name,
                split="development",
                variant="standard",
                sources=[],
                axes=[],
                arm="adaptive",
                repeat=0,
                seed=1,
                status=status,
            )
        )
    assert plan(run) == [("a", "adaptive", 1), ("b", "adaptive", 1)]
    assert plan(run, True) == [("b", "adaptive", 0), ("a", "adaptive", 1), ("b", "adaptive", 1)]
