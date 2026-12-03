import ast
import json
from pathlib import Path

import pytest
from pydantic import TypeAdapter, ValidationError

from research_engine.contracts import (
    CallTool,
    Decision,
    Finding,
    NodeState,
    Report,
    TaskResult,
)
from research_engine.schemas import EXPORTED, SCHEMA_DIR, render
from research_engine.tree import TERMINAL, TRANSITIONS, colour

SRC = Path(__file__).resolve().parents[1] / "src" / "research_engine"


@pytest.mark.parametrize("name", list(EXPORTED))
def test_published_schemas_are_up_to_date(name: str) -> None:
    path = SCHEMA_DIR / f"{name}.schema.json"
    assert path.exists(), f"missing {path.name}: run make schemas"
    assert path.read_text(encoding="utf-8") == render(name), (
        f"{path.name} is stale: run make schemas"
    )


def test_every_schema_names_its_version() -> None:
    for name in EXPORTED:
        assert json.loads(render(name))["$id"] == f"research-engine/{name}@1"


def test_the_engine_imports_no_harness() -> None:
    """The package must plug into any harness, so it may not import one."""
    forbidden = {"nexusai", "langchain", "langgraph", "fastapi"}
    for file in SRC.rglob("*.py"):
        tree = ast.parse(file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            for n in names:
                assert n.split(".")[0] not in forbidden, f"{file.name} imports {n}"


def test_contracts_reject_unknown_fields() -> None:
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        Finding.model_validate({"claim": "c", "cites": ["a"], "confidence": "low", "extra": 1})


def test_a_finding_needs_at_least_one_cite() -> None:
    with pytest.raises(ValidationError, match="at least 1 item"):
        Finding(claim="c", cites=[], confidence="low")


def test_decision_picks_its_type_by_action() -> None:
    ta: TypeAdapter[CallTool | Report] = TypeAdapter(Decision)
    d = ta.validate_python({"action": "call_tool", "tool": "doc_search", "args": {"q": "LP-WUS"}})
    assert isinstance(d, CallTool)
    r = ta.validate_python(
        {
            "action": "report",
            "result": {
                "task_id": "t",
                "status": "done",
                "summary": "s",
                "reason": "r",
            },
        }
    )
    assert isinstance(r, Report) and isinstance(r.result, TaskResult)
    with pytest.raises(ValidationError):
        ta.validate_python({"action": "dance"})


def test_a_result_can_propose_at_most_three_threads() -> None:
    p = {"title": "t", "question": "q", "why": "w"}
    with pytest.raises(ValidationError, match="at most 3"):
        TaskResult(task_id="t", status="done", summary="s", reason="r", proposals=[p] * 4)  # type: ignore[list-item]


def test_every_state_is_in_the_machine_and_terminal_ones_lead_nowhere() -> None:
    assert set(TRANSITIONS) == set(NodeState)
    assert {NodeState.rejected, NodeState.pruned} == TERMINAL
    for frm, tos in TRANSITIONS.items():
        assert frm not in tos, f"{frm} moves to itself"


def test_colours_for_the_canvas() -> None:
    S = NodeState
    assert colour(S.running, None, 0.7) == "amber"
    assert colour(S.failed, 0.9, 0.7) == "red"
    assert colour(S.blocked, None, 0.7) == "red"
    assert colour(S.merged, 0.82, 0.7) == "green"
    assert colour(S.merged, 0.32, 0.7) == "grey"
    assert colour(S.pruned, None, 0.7) == "faded"
