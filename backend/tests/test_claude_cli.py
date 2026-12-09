# ruff: noqa: F811
"""Claude through the installed Claude Code, and each agent on its own provider (To do 29), with
Claude Code and Gemini CLI faked."""

import json
import sys
import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from nexusai.modules.agent import cards, claude_cli, gateway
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
    active_provider,
)
from test_agent_work import (
    app_config,  # noqa: F401
    client,  # noqa: F401
    fake,  # noqa: F401
    script,  # noqa: F401
)

FAKE = Path(__file__).with_name("fake_claude.py")
FAKE_GEMINI = Path(__file__).with_name("fake_gemini.py")
TASKS = ToolSpec("list_tasks", "See the person's tasks.", {"type": "object", "properties": {}})


@pytest.fixture
def recorded(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    monkeypatch.setenv("NEXUSAI_CLAUDE_CLI", f"{sys.executable} {FAKE}")
    monkeypatch.setenv("NEXUSAI_GEMINI_CLI", f"{sys.executable} {FAKE_GEMINI}")
    monkeypatch.setenv("CLAUDECODE", "1")
    record = tmp_path / "call.json"
    monkeypatch.setenv("FAKE_CLAUDE_RECORD", str(record))
    return record


def ask(model: str = "claude-cli/opus", tools: list[ToolSpec] | None = None) -> list[Any]:
    request = ModelRequest(model, "Be brief.", [Message("user", "Hi")], tools or [])
    return list(claude_cli.ClaudeCliProvider(current().ctx).stream(request))


def post(client: TestClient, kind: str, name: str, body: dict[str, Any]) -> Any:
    response = client.post(f"/api/{kind}/{name}", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def test_it_answers_through_claude_code_with_everything_of_its_own_off(
    client: TestClient, recorded: Path
) -> None:
    chunks = ask()
    assert Usage(120, 9) in chunks
    assert "".join(c.text for c in chunks if isinstance(c, TextChunk)) == "Hello from Claude."
    call = json.loads(recorded.read_text())
    assert call["args"][0] == "-p"
    for flag in ("--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence"):
        assert flag in call["args"]
    assert call["args"][call["args"].index("--tools") + 1] == ""
    assert call["args"][call["args"].index("--setting-sources") + 1] == ""
    assert call["args"][-2:] == ["--model", "opus"]
    # Started from inside a Claude Code session, it still runs as its own.
    assert call["nested"] is False
    assert call["system"] == "Be brief." and call["prompt"] == "## User\n\nHi\n\n## Assistant\n"
    # The instructions file is gone once the answer is in.
    assert list(Path(call["cwd"]).iterdir()) == []


def test_the_answer_streams_in_pieces(client: TestClient, recorded: Path) -> None:
    """Bug 2026-12-07: Claude's answer showed only once it was all written."""
    pieces = [c.text for c in ask() if isinstance(c, TextChunk)]
    assert len(pieces) > 1 and "".join(pieces) == "Hello from Claude."


def test_one_chat_is_one_claude_code_session(
    client: TestClient, recorded: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Bug 2026-12-07: every call started a new Claude Code session with the whole chat."""
    provider = claude_cli.ClaudeCliProvider(current().ctx)
    first = [Message("user", "Hi")]
    list(provider.stream(ModelRequest("claude-cli", "Be brief.", first, thread="s1/session")))
    started = json.loads(recorded.read_text())
    session = started["args"][started["args"].index("--session-id") + 1]
    assert "--resume" not in started["args"] and "--no-session-persistence" not in started["args"]

    later = [*first, Message("assistant", "Hello from Claude."), Message("user", "And now?")]
    list(provider.stream(ModelRequest("claude-cli", "Be brief.", later, thread="s1/session")))
    resumed = json.loads(recorded.read_text())
    assert resumed["args"][resumed["args"].index("--resume") + 1] == session
    assert resumed["prompt"] == "## User\n\nAnd now?\n\n## Assistant\n"

    # Another chat gets its own session.
    list(provider.stream(ModelRequest("claude-cli", "Be brief.", first, thread="s2/session")))
    other = json.loads(recorded.read_text())
    assert other["args"][other["args"].index("--session-id") + 1] != session

    # A session Claude Code no longer has starts again, with the whole chat.
    monkeypatch.setenv("FAKE_CLAUDE_MODE", "resume-gone")
    again = [*later, Message("assistant", "Hello from Claude."), Message("user", "Still there?")]
    chunks = list(
        provider.stream(ModelRequest("claude-cli", "Be brief.", again, thread="s1/session"))
    )
    assert "".join(c.text for c in chunks if isinstance(c, TextChunk)) == "Hello from Claude."
    fresh = json.loads(recorded.read_text())
    assert "--session-id" in fresh["args"] and "## User\n\nHi" in fresh["prompt"]


def test_anthropic_short_names_and_the_cli_default_go_to_claude_code(
    client: TestClient, recorded: Path
) -> None:
    ask("sonnet")
    assert json.loads(recorded.read_text())["args"][-2:] == ["--model", "sonnet"]
    ask("claude-cli")
    assert "--model" not in json.loads(recorded.read_text())["args"]


def test_a_written_tool_call_becomes_a_tool_call(
    client: TestClient, recorded: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_CLAUDE_MODE", "tool")
    chunks = ask(tools=[TASKS])
    assert [c.name for c in chunks if isinstance(c, ToolCall)] == ["list_tasks"]


@pytest.mark.parametrize(
    ("mode", "error", "words"),
    [
        ("signed-out", ModelNotConfigured, "isn't signed in"),
        ("limit", ModelRateLimited, "usage limit"),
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
    monkeypatch.setenv("FAKE_CLAUDE_MODE", mode)
    with pytest.raises(error, match=words):
        ask()


def test_no_claude_code_installed_says_so(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("NEXUSAI_CLAUDE_CLI", "/no/such/claude")
    with pytest.raises(ModelNotConfigured, match="isn't installed"):
        ask()
    assert claude_cli.sign_in_state(current().ctx) == ("missing", None)


def test_an_agent_set_to_claude_uses_it_and_the_rest_use_the_default(
    client: TestClient, recorded: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def settings_provider(_: Any) -> Any:
        raise AssertionError("the default must not be asked for an agent set to Claude")

    db = current().ctx.bus.db
    lead = cards.default(db).id
    post(client, "commands", "agent.setModel", {"id": lead, "model": "claude-cli/sonnet"})
    assert cards.model_of(db, lead) == "claude-cli/sonnet"
    monkeypatch.setattr(gateway, "resolve_provider", settings_provider)
    # The runtime passes the agent's own model to the gateway (runtime.py), as here.
    done = gateway.call_model(
        current().ctx, agent=lead, session=None, layers=[], messages=[Message("user", "Hi")],
        model_override=cards.model_of(db, lead),
    )  # fmt: skip
    assert done.text == "Hello from Claude."
    assert json.loads(recorded.read_text())["args"][-2:] == ["--model", "sonnet"]
    # Back to the default, and a rename doesn't bring the choice back or lose it.
    listed = post(client, "commands", "agent.setModel", {"id": lead, "model": None})
    assert next(c for c in listed["cards"] if c["id"] == lead)["model_chosen"] is False
    assert cards.model_of(db, lead) is None


def test_settings_lists_every_provider_and_a_cli_can_be_the_default(
    client: TestClient, recorded: Path
) -> None:
    listed = post(client, "queries", "models.providers", {})
    rows = {row["id"]: row for row in listed["providers"]}
    assert list(rows) == ["chatgpt", "claude-cli", "gemini-cli", "litellm"]
    assert rows["claude-cli"]["state"] == "ready" and rows["claude-cli"]["detail"] == "team"
    assert {"id": "claude-cli/opus", "name": "Opus", "efforts": ["low", "medium", "high"]} in rows[
        "claude-cli"
    ]["models"]
    assert rows["gemini-cli"]["state"] == "installed" and rows["gemini-cli"]["detail"] == "0.9.0"
    assert rows["litellm"]["state"] == "not_set_up"

    saved = post(
        client, "commands", "models.default.save", {"provider": "claude-cli", "model": "opus"}
    )
    assert saved["default_provider"] == "claude-cli"
    assert saved["default_model"] == "claude-cli/opus"
    # The default the agents' door looks up is now Claude Code (the test harness scripts the
    # door's default, so it's asked directly).
    provider, model = active_provider(current().ctx)
    assert isinstance(provider, claude_cli.ClaudeCliProvider) and model == "claude-cli/opus"
    tested = post(client, "commands", "models.test", {"prompt": "Hi", "model": "gemini-cli"})
    assert tested["text"] == "Hello from Gemini."


def test_a_signed_out_claude_code_shows_as_signed_out(
    client: TestClient, recorded: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_CLAUDE_MODE", "signed-out")
    rows = {row["id"]: row for row in post(client, "queries", "models.providers", {})["providers"]}
    assert rows["claude-cli"]["state"] == "signed_out"
    assert rows["claude-cli"]["models"] == []


def test_a_claude_code_session_it_was_started_from_isnt_handed_on(
    client: TestClient, recorded: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Bug 2026-12-05: NexusAI started from a Claude desktop session passed that session's address
    and settings to Claude Code, which then didn't use the person's own sign-in."""
    monkeypatch.setenv("CLAUDE_CODE_HOST_SESSION_ID", "local_1")
    monkeypatch.setenv("CLAUDE_CODE_ENTRYPOINT", "claude-desktop")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://desktop-proxy.invalid")
    env = claude_cli._env()
    assert not any(key.startswith("CLAUDE_CODE_") for key in env)
    assert "ANTHROPIC_BASE_URL" not in env and "CLAUDECODE" not in env
    # A company's own address is kept when NexusAI wasn't started from a session.
    monkeypatch.delenv("CLAUDE_CODE_HOST_SESSION_ID")
    assert claude_cli._env()["ANTHROPIC_BASE_URL"] == "https://desktop-proxy.invalid"


def _wait_for(client: TestClient, provider: str) -> dict[str, Any]:
    for _ in range(100):
        rows = post(client, "queries", "models.providers", {})["providers"]
        row = next(r for r in rows if r["id"] == provider)
        if row["sign_in"] and row["sign_in"]["state"] != "waiting":
            return row
        time.sleep(0.05)
    raise AssertionError("the sign-in never ended")


def test_claude_code_signs_in_with_sso_from_settings(client: TestClient, recorded: Path) -> None:
    started = post(client, "commands", "models.cli.signIn", {"provider": "claude-cli"})
    assert any(r["id"] == "claude-cli" for r in started["providers"])
    row = _wait_for(client, "claude-cli")
    assert row["sign_in"]["state"] == "done"
    assert row["sign_in"]["url"] == "https://claude.ai/oauth/authorize?code=true&login_method=sso"


def test_a_pasted_code_reaches_claude_code_and_a_wrong_one_says_so(
    client: TestClient, recorded: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_CLAUDE_MODE", "login-code")
    post(client, "commands", "models.cli.signIn", {"provider": "claude-cli"})
    post(client, "commands", "models.cli.code", {"provider": "claude-cli", "code": " GOOD-CODE "})
    assert _wait_for(client, "claude-cli")["sign_in"]["state"] == "done"
    post(client, "commands", "models.cli.signIn", {"provider": "claude-cli"})
    post(client, "commands", "models.cli.code", {"provider": "claude-cli", "code": "WRONG"})
    failed = _wait_for(client, "claude-cli")["sign_in"]
    assert failed["state"] == "failed" and "Invalid code" in failed["error"]


def test_gemini_signs_in_with_its_first_request_and_is_then_ready(
    client: TestClient, recorded: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("FAKE_GEMINI_RECORD", str(tmp_path / "gemini.json"))
    post(client, "commands", "models.cli.signIn", {"provider": "gemini-cli"})
    row = _wait_for(client, "gemini-cli")
    assert row["sign_in"]["state"] == "done" and row["state"] == "ready"
    # Newer CLIs stop in a folder they don't trust; sign-in must trust ours like model calls do.
    assert json.loads((tmp_path / "gemini.json").read_text())["trust"] == "true"
    assert {
        "id": "gemini-cli/gemini-3.1-pro-preview",
        "name": "gemini-3.1-pro-preview",
        "efforts": ["low", "medium", "high"],
    } in row["models"]
