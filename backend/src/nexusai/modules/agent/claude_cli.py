"""Claude through the installed Claude Code, for a company that gives Claude through Claude Code.

The person signs in to Claude Code themselves, with the company's SSO. NexusAI runs it without its
prompt screen and never holds Anthropic's token. Claude Code's own tools, MCP servers, settings,
skills and slash commands are all switched off, so it only writes text; NexusAI's tools do the
work, read from the text as for any model without tool calling, (TODO 29).

Chosen by model name: `claude-cli` for Claude Code's own default, `claude-cli/<model>`, or one of
Anthropic's short names (`opus`, `sonnet`, `haiku`, `fable`), which is what Claude Code's own agent
files say. `NEXUSAI_CLAUDE_CLI` is the command (default `claude`).

The flags were checked against Claude Code 2.1 on 2026-12-05 (`claude --help`, and a call while
signed out, which fails before reaching the model).
"""

import json
import os
import shlex
import subprocess
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from nexusai.kernel.module import Context
from nexusai.modules.agent import cli_runs
from nexusai.modules.agent.providers import (
    DEFAULT_EFFORT,
    EFFORT_LEVELS,
    Chunk,
    ModelNotConfigured,
    ModelRateLimited,
    ModelRequest,
    ModelResponseInvalid,
    ModelServerError,
    ModelUnavailable,
    ReplyReader,
    Usage,
)

PREFIX = "claude-cli"
# Claude Code's own short names for the latest of each, as its agent files and --model take them.
ALIASES = ("opus", "sonnet", "haiku", "fable")
TIMEOUT_SECONDS = 300
STATUS_SECONDS = 15
# Nothing of Claude Code's own: no tools, MCP servers, settings files (and so no hooks), skills or
# slash commands. The chat is kept as one Claude Code session per NexusAI chat (cli_runs). Its
# sign-in, in the Keychain, is still read.
QUIET = [
    "--output-format", "stream-json", "--verbose", "--include-partial-messages", "--tools", "",
    "--strict-mcp-config", "--disable-slash-commands", "--setting-sources", "",
]  # fmt: skip
SIGN_IN_WORDS = ("authenticate", "auth", "login", "log in", "oauth", "credential", "api key")
QUOTA_WORDS = ("usage limit", "rate limit", "rate_limit", "429", "quota", "overloaded")


def wanted(model: str) -> bool:
    return model == PREFIX or model.startswith(f"{PREFIX}/") or model in ALIASES


def model_name(model: str) -> str:
    """The name Claude Code is given, or "" for its own default."""
    return model if model in ALIASES else model.partition("/")[2]


def _command() -> list[str]:
    return shlex.split(os.environ.get("NEXUSAI_CLAUDE_CLI", "claude"))


# Set by a Claude Code session (the desktop app's, or a terminal's) for what it starts. NexusAI
# started from inside one would hand them on, and Claude Code would then use that session's
# sign-in and address instead of the person's own (found 2026-12-05).
HOST_SESSION = "CLAUDE_CODE_HOST_SESSION_ID"


def _env() -> dict[str, str]:
    env = {key: value for key, value in os.environ.items() if key != "CLAUDECODE"}
    if HOST_SESSION in env:
        env = {
            key: value
            for key, value in env.items()
            if not key.startswith("CLAUDE_CODE_") and key != "ANTHROPIC_BASE_URL"
        }
    return env


def _folder(ctx: Context) -> Path:
    """An empty folder of its own, so Claude Code reads no project files or CLAUDE.md."""
    folder = ctx.config.home / "scratch" / "claude-cli"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def sign_in_state(ctx: Context) -> tuple[str, str | None]:
    """("ready" | "signed_out" | "missing", detail), from `claude auth status`, which costs nothing."""
    try:
        done = subprocess.run(  # noqa: S603 - the person's own CLI, with no shell
            [*_command(), "auth", "status", "--json"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=_folder(ctx),
            env=_env(),
            timeout=STATUS_SECONDS,
            check=False,
        )
    except FileNotFoundError:
        return "missing", None
    except subprocess.TimeoutExpired:
        return "signed_out", "Claude Code didn't say whether it's signed in."
    try:
        data = json.loads(done.stdout)
    except json.JSONDecodeError:
        return "signed_out", "Claude Code's sign-in couldn't be read."
    if not isinstance(data, dict) or not data.get("loggedIn"):
        return "signed_out", None
    plan = data.get("subscriptionType")
    return "ready", str(plan) if isinstance(plan, str) and plan else None


def _usage(raw: Any) -> Usage | None:
    if not isinstance(raw, dict):
        return None
    read = sum(
        int(raw.get(key) or 0)
        for key in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
    )
    wrote = int(raw.get("output_tokens") or 0)
    return Usage(read, wrote, raw.get("cache_read_input_tokens")) if read or wrote else None


class ClaudeCliProvider:
    name = PREFIX
    sees = True

    def __init__(self, ctx: Context) -> None:
        self.ctx = ctx

    def stream(self, request: ModelRequest) -> Iterator[Chunk]:
        # Claude Code can't be told which tool to use, so a forced call offers only what fits.
        request = request.narrowed()
        instructions, turns = cli_runs.conversation(request)
        chosen = cli_runs.plan(self.ctx, request.thread, PREFIX, turns)
        try:
            yield from self._run(request, instructions, turns, chosen)
        except _ResumeFailed:
            # Its saved session is gone: start again with the whole conversation.
            cli_runs.forget(self.ctx, request.thread)
            yield from self._run(request, instructions, turns, cli_runs.Plan(None, turns))

    def _run(
        self,
        request: ModelRequest,
        instructions: str,
        turns: list[cli_runs.Turn],
        chosen: cli_runs.Plan,
    ) -> Iterator[Chunk]:
        folder = _folder(self.ctx)
        system = cli_runs.instructions_file(folder, instructions)
        args = [*_command(), "-p", *QUIET, "--system-prompt-file", str(system)]
        session = chosen.resume
        if chosen.resume:
            args += ["--resume", chosen.resume]
        elif request.thread:
            session = str(uuid.uuid4())
            args += ["--session-id", session]
        else:
            # A one-off call (a test, a summary) keeps nothing.
            args.append("--no-session-persistence")
        effort = request.effort if request.effort in EFFORT_LEVELS["claude-cli"] else DEFAULT_EFFORT
        args += ["--effort", effort]
        if model := model_name(request.model):
            args += ["--model", model]
        said_to_it = cli_runs.as_text(chosen.send)
        if any(turn.get("pictures") for turn in chosen.send):
            args += ["--input-format", "stream-json"]
            said_to_it = cli_runs.as_stream_json(chosen.send)
        run = cli_runs.Run(args, said_to_it, folder, _env(), TIMEOUT_SECONDS)
        reader = ReplyReader(request.tools, bool(request.tools), starts_thinking=False)
        result: dict[str, Any] = {}
        wrote = False
        try:
            for event in run.lines():
                kind = event.get("type")
                if kind == "stream_event":
                    inner = event.get("event") or {}
                    delta = inner.get("delta") or {} if isinstance(inner, dict) else {}
                    if isinstance(delta, dict) and delta.get("type") == "text_delta":
                        text = delta.get("text")
                        if isinstance(text, str) and text:
                            wrote = True
                            yield from reader.feed(text)
                elif kind == "result":
                    result = event
        except FileNotFoundError as error:
            raise ModelNotConfigured(
                "Claude Code isn't installed here. Install it, run claude once to sign in, or set"
                " NEXUSAI_CLAUDE_CLI to where it is."
            ) from error
        finally:
            system.unlink(missing_ok=True)
        if run.timed_out:
            raise ModelUnavailable(f"Claude Code didn't answer in {TIMEOUT_SECONDS} seconds.")
        said = f"{result.get('result', '')}\n{run.stderr}".lower()
        if run.returncode != 0 or result.get("is_error"):
            if chosen.resume and not wrote and "session" in said:
                raise _ResumeFailed
            if result.get("api_error_status") == 429 or any(word in said for word in QUOTA_WORDS):
                raise ModelRateLimited("Claude says the usage limit is reached for now.", None)
            if any(word in said for word in SIGN_IN_WORDS):
                raise ModelNotConfigured(
                    "Claude Code isn't signed in. The person signs in with Sign in on Claude's row"
                    " in Settings › Models (/settings?section=models)."
                )
            # Refused (4xx), the same call is refused again. Anything else is its server or its
            # connection, or Claude Code itself ended.
            status = int(result.get("api_error_status") or 0)
            failed = ModelUnavailable if 400 <= status < 500 else ModelServerError
            raise failed(f"Claude Code stopped (code {run.returncode}).")
        text = result.get("result")
        if not wrote:
            # Nothing came in pieces: the whole answer is in the result.
            if not isinstance(text, str):
                raise ModelResponseInvalid(
                    "Claude Code's answer couldn't be read: no result in it."
                )
            yield from reader.feed(text)
        if usage := _usage(result.get("usage")):
            yield usage
        yield from reader.finish()
        cli_runs.remember(self.ctx, request.thread, PREFIX, session, turns)


class _ResumeFailed(Exception):
    """Claude Code couldn't open the session it was asked to resume."""
