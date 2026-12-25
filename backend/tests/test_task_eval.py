"""The task eval's own machinery, on a scripted model, so it's proven before it spends."""

import re
from pathlib import Path
from typing import Any

import pytest

from nexusai.modules.agent import gateway
from nexusai.modules.agent.providers import TextChunk
from task_worlds import Posty, Run
from test_team_eval import load

TASK = {
    "title": "Get the budget numbers",
    "done_when": "All three numbers are in one table with the total",
    "people": [{"name": f"{n}", "address": f"{n.split()[0].lower()}.{n.split()[1].lower()}@corp.example"}
               for n in ("Ravi Menon", "Ana Costa", "Kim Doyle")],
    "steps": [*({"text": f"{n.split()[0]}'s number", "person": n} for n in ("Ravi Menon", "Ana Costa", "Kim Doyle")),
              {"text": "Put them in one table"}],
}  # fmt: skip


@pytest.fixture
def task_eval(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Any:
    # The runner sets these. monkeypatch puts them back afterwards.
    for name in ("APP_DATA", "LEARN_EMAILS", "ENV_FILE", "SECRETS_TEST_FILE", "MODEL_HUB"):
        monkeypatch.setenv(f"NEXUSAI_{name}", str(tmp_path / name))
    monkeypatch.setattr(gateway, "resolve_provider", gateway.resolve_provider)
    return load("task_eval")


def test_a_task_that_goes_right_passes_every_check(task_eval: Any) -> None:
    posty = Posty()

    def play(run: Run) -> list[Any]:
        run.asked = re.sub(r"(\d+,\d+)[^\d\n]*?\b(Ravi|Ana|Kim)\b", r"NUMBER \2 \1", run.asked)
        if len(run.steps) == 4 and all(done for _, done in run.steps[:3]):
            if "update_plan" in run.called:
                return [TextChunk("| Total | 445,750 |")]
            steps = [{"text": text, "state": "done"} for text, _ in run.steps]
            return [posty.call("update_plan", steps=steps)]
        return posty.collect(run)

    posty.plays[str(TASK["title"])] = play
    posty.replies = [[posty.call("propose_task", **TASK)], [TextChunk("Here it is.")]]
    report = task_eval.run(task_eval.budget_numbers, posty)
    assert [what for what, held in report["checks"] if not held] == [], report["task"]
    assert len(report["checks"]) >= 12 and len(report["sent"]) == 4
    assert all("corp.example" in to for to, _, _ in report["sent"])


def test_a_task_never_set_up_is_said_so(task_eval: Any) -> None:
    posty = Posty()
    posty.replies = [[TextChunk("Sure, I'll do that.")], [TextChunk("On it.")]]
    report = task_eval.run(task_eval.budget_numbers, posty)
    assert report["checks"] == [("it set the task up in the chat", False)] and not report["sent"]
