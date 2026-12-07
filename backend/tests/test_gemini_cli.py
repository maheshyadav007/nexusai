# ruff: noqa: F811
"""Gemini through the installed Gemini CLI (To do 29), with the CLI faked."""

import json
import sys
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from nexusai.modules.agent import gateway, gemini_cli
from nexusai.modules.agent.module import current
from nexusai.modules.agent.providers import (
    Message,
    ModelNotConfigured,
    ModelRateLimited,
    ModelRequest,
    ModelResponseInvalid,
    TextChunk,
    ToolCall,
    ToolSpec,
    Usage,
)
from test_agent_work import (
    app_config,  # noqa: F401
    client,  # noqa: F401
    fake,  # noqa: F401
    script,  # noqa: F401
)

FAKE = Path(__file__).with_name("fake_gemini.py")
TASKS = ToolSpec("list_tasks", "See the person's tasks.", {"type": "object", "properties": {}})


@pytest.fixture
def recorded(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    monkeypatch.setenv("NEXUSAI_GEMINI_CLI", f"{sys.executable} {FAKE}")
    monkeypatch.setenv("NEXUSAI_GEMINI_PROJECT", "company-project")
    record = tmp_path / "call.json"
    monkeypatch.setenv("FAKE_GEMINI_RECORD", str(record))
    return record


def ask(model: str = "gemini-cli/gemini-2.5-pro", tools: list[ToolSpec] | None = None) -> list[Any]:
    request = ModelRequest(model, "Be brief.", [Message("user", "Hi")], tools or [])
    return list(gemini_cli.GeminiCliProvider(current().ctx).stream(request))


def test_it_answers_through_the_cli_with_its_own_tools_off(
    client: TestClient, recorded: Path
) -> None:
    chunks = ask()
    assert Usage(120, 8) in chunks
    assert "".join(c.text for c in chunks if isinstance(c, TextChunk)) == "Hello from Gemini."
    call = json.loads(recorded.read_text())
    assert call["args"][:6] == [
        "--output-format",
        "stream-json",
        "-e",
        "none",
        "-p",
        gemini_cli.ASK,
    ]
    assert call["args"][-2:] == ["-m", "gemini-2.5-pro"]
    assert call["project"] == "company-project"
    assert call["system"] == "Be brief." and call["prompt"] == "## User\n\nHi\n\n## Assistant\n"
    settings = json.loads((Path(call["cwd"]) / ".gemini" / "settings.json").read_text())
    assert "run_shell_command" in settings["tools"]["exclude"]


def test_a_written_tool_call_becomes_a_tool_call(
    client: TestClient, recorded: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_GEMINI_MODE", "tool")
    chunks = ask(tools=[TASKS])
    assert [c.name for c in chunks if isinstance(c, ToolCall)] == ["list_tasks"]
    assert "Available tools" in json.loads(recorded.read_text())["system"]


def test_the_answer_streams_in_pieces(client: TestClient, recorded: Path) -> None:
    """Bug 2026-12-07: Gemini's answer showed only once it was all written."""
    pieces = [c.text for c in ask() if isinstance(c, TextChunk)]
    assert len(pieces) > 1 and "".join(pieces) == "Hello from Gemini."


def test_one_chat_is_one_gemini_session(
    client: TestClient, recorded: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Bug 2026-12-07: every call started a new Gemini CLI session with the whole chat."""
    provider = gemini_cli.GeminiCliProvider(current().ctx)
    first = [Message("user", "Hi")]
    list(provider.stream(ModelRequest("gemini-cli", "Be brief.", first, thread="s1/session")))
    assert "--resume" not in json.loads(recorded.read_text())["args"]

    later = [*first, Message("assistant", "Hello from Gemini."), Message("user", "And now?")]
    list(provider.stream(ModelRequest("gemini-cli", "Be brief.", later, thread="s1/session")))
    resumed = json.loads(recorded.read_text())
    assert "--resume" in resumed["args"]
    assert resumed["prompt"] == "## User\n\nAnd now?\n\n## Assistant\n"
    assert resumed["system"] == "Be brief."

    # A session Gemini cleared away starts again, with the whole chat.
    monkeypatch.setenv("FAKE_GEMINI_MODE", "resume-gone")
    again = [*later, Message("assistant", "Hello from Gemini."), Message("user", "Still there?")]
    chunks = list(
        provider.stream(ModelRequest("gemini-cli", "Be brief.", again, thread="s1/session"))
    )
    assert "".join(c.text for c in chunks if isinstance(c, TextChunk)) == "Hello from Gemini."
    fresh = json.loads(recorded.read_text())
    assert "--resume" not in fresh["args"] and "## User\n\nHi" in fresh["prompt"]


@pytest.mark.parametrize(
    ("mode", "error", "words"),
    [
        ("signed-out", ModelNotConfigured, "isn't signed in"),
        ("quota", ModelRateLimited, "quota"),
        ("garbled", ModelResponseInvalid, "couldn't be read"),
    ],
)
def test_each_failure_says_what_to_do(
    client: TestClient,
    recorded: Path,
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
    error: type,
    words: str,
) -> None:
    monkeypatch.setenv("FAKE_GEMINI_MODE", mode)
    with pytest.raises(error, match=words):
        ask()


def test_no_cli_installed_says_so(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NEXUSAI_GEMINI_CLI", "/no/such/gemini")
    with pytest.raises(ModelNotConfigured, match="isn't installed"):
        ask()


def test_a_gemini_model_goes_to_the_cli_whatever_settings_chose(
    client: TestClient, recorded: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def settings_provider(_: Any) -> Any:
        raise AssertionError("the provider in Settings must not be asked")

    monkeypatch.setattr(gateway, "resolve_provider", settings_provider)
    done = gateway.call_model(
        current().ctx, agent="eval", session=None, layers=[], messages=[Message("user", "Hi")],
        model_override="gemini-cli",
    )  # fmt: skip
    assert done.text == "Hello from Gemini."
    assert "-m" not in json.loads(recorded.read_text())["args"]
