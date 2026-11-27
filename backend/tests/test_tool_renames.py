# ruff: noqa: F811
"""Tools renamed on 2026-11-27 (TOOLS_PLAN §5): old names still lead to the new ones, and a
setting saved for a tool holds under its new name."""

import json

from fastapi.testclient import TestClient

from nexusai.modules.agent import policy, tools
from nexusai.modules.agent.module import current
from nexusai.modules.agent.providers import ToolCall
from nexusai.modules.agent.tool_errors import RENAMED
from test_agent_work import (
    Script,
    app_config,  # noqa: F401
    client,  # noqa: F401
    fake,  # noqa: F401
    script,  # noqa: F401
)
from test_chat_engine_tools import use_tool


def test_every_new_name_is_a_tool_and_no_old_name_is(client: TestClient) -> None:
    ctx = current().ctx
    everything = frozenset(RENAMED) | frozenset(RENAMED.values())
    built = {tool.name for tool in tools.build_tools(ctx, "s", tools.RunControl(), everything)}
    assert not set(RENAMED) & built
    assert set(RENAMED.values()) <= built


def test_an_old_name_is_answered_with_the_new_one(client: TestClient, script: Script) -> None:
    said = use_tool(client, script, ToolCall("o", "delete_tasks", {"task_ids": [1]}))
    assert said.startswith("delete_tasks is now called remove_tasks. Call remove_tasks")


def test_a_saved_setting_holds_under_the_new_name(client: TestClient) -> None:
    db = current().ctx.bus.db
    saved = policy.Permissions().model_dump()
    saved["tools"] = {"delete_file": "off", "list_schedules": "ask"}
    with db.transaction() as tx:
        tx.execute("DELETE FROM tool_permissions")
        tx.execute("INSERT INTO tool_permissions (value) VALUES (?)", (json.dumps(saved),))
    loaded = policy.load_permissions(db).tools
    assert loaded == {"remove_file": "off", "list_routines": "ask"}
