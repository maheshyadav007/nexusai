# ruff: noqa: F811
"""Finding files by name or by what's inside them (To do 28)."""

from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from nexusai.modules.agent import file_search
from nexusai.modules.agent.providers import ToolCall
from test_agent_work import (
    Script,
    app_config,  # noqa: F401
    client,  # noqa: F401
    fake,  # noqa: F401
    script,  # noqa: F401
)
from test_chat_engine_tools import use_tool


def home(client: TestClient) -> Path:
    from nexusai.modules.agent.module import current

    return Path(current().ctx.config.home)


def test_files_are_found_by_name_and_by_text_never_in_the_system_folder(
    client: TestClient, script: Script
) -> None:
    root = home(client)
    notes = root / "documents" / "Kite"
    notes.mkdir(parents=True, exist_ok=True)
    (notes / "kite-plan.md").write_text("Launch on Friday.\nBudget is 40k.\n", "utf-8")
    (notes / "minutes.txt").write_text("Nothing about it.\nThe budget moved to Q3.\n", "utf-8")
    (notes / "photo.bin").write_bytes(b"\0budget\0")
    (root / "system" / "budget-secret.txt").write_text("budget", "utf-8")
    refused = use_tool(
        client,
        script,
        ToolCall("s", "search_files", {"query": "budget", "folder": str(root / "system")}),
    )
    assert refused.startswith("Not allowed")

    named = use_tool(client, script, ToolCall("n", "search_files", {"query": "kite"}))
    assert "kite-plan.md" in named and "minutes.txt" not in named

    inside = use_tool(
        client, script, ToolCall("t", "search_files", {"query": "budget", "by": "text"})
    )
    assert "kite-plan.md:2: Budget is 40k." in inside
    assert "minutes.txt:2: The budget moved to Q3." in inside
    assert "photo.bin" not in inside and "budget-secret" not in inside

    none = use_tool(client, script, ToolCall("x", "search_files", {"query": "nowhere"}))
    assert none.startswith("Nothing found") and "by=text" in none


def test_a_long_search_stops_and_says_it_was_partly_done(
    client: TestClient, script: Script, tmp_path: Path, monkeypatch: Any
) -> None:
    monkeypatch.setattr(file_search, "MOST_FILES", 3)
    root = home(client) / "documents" / "many"
    root.mkdir(parents=True, exist_ok=True)
    for n in range(6):
        (root / f"report-{n}.txt").write_text("x", "utf-8")
    said = use_tool(client, script, ToolCall("p", "search_files", {"query": "report"}))
    assert "Partly done: stopped after" in said and "smaller folder" in said
