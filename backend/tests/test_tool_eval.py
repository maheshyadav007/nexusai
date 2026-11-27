# ruff: noqa: F811
"""The tool-choice eval's runner, proven with a scripted model before it spends anything."""

import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from nexusai.modules.agent import gateway, tools
from nexusai.modules.agent.module import current
from nexusai.modules.agent.providers import ToolCall
from test_agent_work import (
    app_config,  # noqa: F401
    client,  # noqa: F401
    fake,  # noqa: F401
    script,  # noqa: F401
)

EVALS = Path(__file__).parents[1] / "evals"
sys.path.insert(0, str(EVALS))
spec = importlib.util.spec_from_file_location("tool_eval", EVALS / "tool_eval.py")
assert spec and spec.loader
tool_eval = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool_eval)


def test_every_case_names_a_tool_that_exists(client: TestClient) -> None:
    names = {tool.name for tool in tools.build_tools(current().ctx, "s", tools.RunControl())}
    cases = json.loads(tool_eval.CASES.read_text())["cases"]
    missing = [case["id"] for case in cases if not set(case["expect"]) & names]
    assert not missing, f"These cases name no tool the lead has: {missing}"


def test_a_look_up_is_followed_to_the_tool_it_found(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    replies = iter(
        [
            [ToolCall("1", "find_tools", {"query": "delete a task"})],
            [ToolCall("2", "delete_tasks", {"task_ids": [1]})],
        ]
    )
    offered: list[list[str]] = []

    def scripted(*_: Any, tools: Any, **__: Any) -> Any:
        offered.append([spec.name for spec in tools])
        return SimpleNamespace(tool_calls=next(replies))

    monkeypatch.setattr(gateway, "call_model", scripted)
    picked = tool_eval.pick(current().ctx, "Delete my task")
    assert picked == ["find_tools", "delete_tasks"]
    assert "delete_tasks" not in offered[0] and "delete_tasks" in offered[1]
    assert tool_eval.graded(picked, ["delete_tasks", "remove_tasks"])
    assert not tool_eval.graded(["find_tools", "list_mail"], ["delete_tasks"])
