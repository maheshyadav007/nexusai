"""Claude through the installed Claude Code, for a company that gives Claude through Claude Code.

The person signs in to Claude Code themselves, with the company's SSO. NexusAI runs it without its
prompt screen and never holds Anthropic's token. Claude Code's own tools, MCP servers, settings,
skills and slash commands are all switched off, so it only writes text; NexusAI's tools do the
work, read from the text as for any model without tool calling, the same as Gemini CLI (TODO 29).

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
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from nexusai.kernel.module import Context
from nexusai.modules.agent.gemini_cli import prompt_of
from nexusai.modules.agent.providers import (
    Chunk,
    ModelNotConfigured,
    ModelRateLimited,
    ModelRequest,
    ModelResponseInvalid,
    ModelUnavailable,
    ReplyReader,
    Usage,
)

PREFIX = "claude-cli"
# Claude Code's own short names for the latest of each, as its agent files and --model take them.
ALIASES = ("opus", "sonnet", "haiku", "fable")
TIMEOUT_SECONDS = 300
STATUS_SECONDS = 15
ASK = (
    "Everything you need is on standard input: your instructions, then the conversation. Follow the"
    " instructions there and reply as they say. You have no tools of your own here."
)
# Nothing of Claude Code's own: no tools, MCP servers, settings files (and so no hooks), skills or
# slash commands, and the chat isn't kept. Its sign-in, in the Keychain, is still read.
QUIET = [
    "--output-format", "json", "--tools", "", "--strict-mcp-config", "--disable-slash-commands",
    "--no-session-persistence", "--setting-sources", "",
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
    return Usage(read, wrote) if read or wrote else None


class ClaudeCliProvider:
    name = PREFIX

    def __init__(self, ctx: Context) -> None:
        self.ctx = ctx

    def stream(self, request: ModelRequest) -> Iterator[Chunk]:
        args = [*_command(), "-p", *QUIET, "--system-prompt", ASK]
        if model := model_name(request.model):
            args += ["--model", model]
        try:
            done = subprocess.run(  # noqa: S603 - the person's own CLI, with no shell
                args,
                input=prompt_of(request),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                cwd=_folder(self.ctx),
                env=_env(),
                timeout=TIMEOUT_SECONDS,
                check=False,
            )
        except FileNotFoundError as error:
            raise ModelNotConfigured(
                "Claude Code isn't installed here. Install it, run claude once to sign in, or set"
                " NEXUSAI_CLAUDE_CLI to where it is."
            ) from error
        except subprocess.TimeoutExpired as error:
            raise ModelUnavailable(
                f"Claude Code didn't answer in {TIMEOUT_SECONDS} seconds."
            ) from error
        try:
            data = json.loads(done.stdout) if done.stdout.strip() else {}
        except json.JSONDecodeError:
            data = {}
        if not isinstance(data, dict):
            data = {}
        said = f"{data.get('result', '')}\n{done.stderr}".lower()
        if done.returncode != 0 or data.get("is_error"):
            if data.get("api_error_status") == 429 or any(word in said for word in QUOTA_WORDS):
                raise ModelRateLimited("Claude says the usage limit is reached for now.", None)
            if any(word in said for word in SIGN_IN_WORDS):
                raise ModelNotConfigured(
                    "Claude Code isn't signed in. The person signs in with Sign in on Claude's row"
                    " in Settings › Models (/settings?section=models)."
                )
            raise ModelUnavailable(f"Claude Code stopped (code {done.returncode}).")
        text = data.get("result")
        if not isinstance(text, str):
            raise ModelResponseInvalid("Claude Code's answer couldn't be read: no result in it.")
        if usage := _usage(data.get("usage")):
            yield usage
        reader = ReplyReader(request.tools, bool(request.tools), starts_thinking=False)
        yield from reader.feed(text)
        yield from reader.finish()
