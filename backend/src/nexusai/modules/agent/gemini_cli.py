"""Gemini through the installed Gemini CLI, for a company that gives Gemini only through Code Assist.

The person signs in to Gemini CLI themselves, the way their company does it (company SSO, then a
code to paste). NexusAI runs the CLI without its prompt screen and never holds Google's token. The
CLI's own tools are switched off, so it only writes text; NexusAI's tools do the work, read from the
text the way they are for any model without tool calling (TODO item 29).

Chosen by model name: `gemini-cli` for the CLI's own default, or `gemini-cli/<model>`, as an
agent's `model` or a chat's model. Two settings, from the environment, for machines that differ:
`NEXUSAI_GEMINI_CLI` is the command (default `gemini`), and `NEXUSAI_GEMINI_PROJECT` is passed on as
`GOOGLE_CLOUD_PROJECT`, which a Standard or Enterprise licence needs.

Written from the CLI's documentation (geminicli.com, headless mode, read 2026-11-27) without the CLI
to try, so every place it could differ says so plainly when it fails.
"""

import json
import os
import shlex
import subprocess
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from nexusai.kernel.module import Context
from nexusai.modules.agent import cli_runs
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

PREFIX = "gemini-cli"
TIMEOUT_SECONDS = 300
# The CLI's own tools, all off: it answers in text and never acts on the computer itself.
BUILT_IN_TOOLS = [
    "run_shell_command", "write_file", "replace", "read_file", "read_many_files", "list_directory",
    "glob", "search_file_content", "web_fetch", "google_web_search", "save_memory", "write_todos",
]  # fmt: skip
SETTINGS = {
    "tools": {"exclude": BUILT_IN_TOOLS},
    "general": {"defaultApprovalMode": "default"},
}
ASK = (
    "The conversation, or what's new in it, is on standard input. Reply as your instructions say."
    " You have no tools of your own here."
)
# The CLI's exit codes, from its headless documentation.
INPUT_ERROR = 42
TURN_LIMIT = 53
SIGN_IN_WORDS = ("auth", "login", "log in", "sign in", "credential", "unauthenticated", "oauth")
QUOTA_WORDS = ("quota", "rate limit", "resource_exhausted", "429", "too many requests")


def installed_state(ctx: Context) -> tuple[str, str | None]:
    """("installed" | "missing", its version). Whether it's signed in needs a call to the model,
    which the person starts with Check."""
    try:
        done = subprocess.run(  # noqa: S603 - the person's own CLI, with no shell
            [*_command(), "--version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=_folder(ctx),
            timeout=15,
            check=False,
        )
    except FileNotFoundError:
        return "missing", None
    except subprocess.TimeoutExpired:
        return "installed", None
    version = done.stdout.strip().splitlines()[0] if done.stdout.strip() else None
    return ("installed", version) if done.returncode == 0 else ("missing", None)


def wanted(model: str) -> bool:
    return model == PREFIX or model.startswith(f"{PREFIX}/")


def _command() -> list[str]:
    return shlex.split(os.environ.get("NEXUSAI_GEMINI_CLI", "gemini"))


def _folder(ctx: Context) -> Path:
    """An empty folder of its own, so the CLI reads no project files and runs with our settings."""
    folder = ctx.config.home / "scratch" / "gemini-cli"
    settings = folder / ".gemini" / "settings.json"
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_text(json.dumps(SETTINGS, indent=1), "utf-8")
    return folder


def _usage(stats: Any) -> Usage | None:
    """Token counts from the result's stats; none is fine."""
    if not isinstance(stats, dict):
        return None
    read, wrote = int(stats.get("input_tokens") or 0), int(stats.get("output_tokens") or 0)
    return Usage(read, wrote) if read or wrote else None


class GeminiCliProvider:
    name = PREFIX

    def __init__(self, ctx: Context) -> None:
        self.ctx = ctx

    def stream(self, request: ModelRequest) -> Iterator[Chunk]:
        instructions, turns = cli_runs.conversation(request)
        chosen = cli_runs.plan(self.ctx, request.thread, PREFIX, turns)
        try:
            yield from self._run(request, instructions, turns, chosen)
        except _ResumeFailed:
            # Its saved session is gone (Gemini clears old ones): start again with everything.
            cli_runs.forget(self.ctx, request.thread)
            yield from self._run(request, instructions, turns, cli_runs.Plan(None, turns))

    def _run(
        self,
        request: ModelRequest,
        instructions: str,
        turns: list[cli_runs.Turn],
        chosen: cli_runs.Plan,
    ) -> Iterator[Chunk]:
        model = request.model.partition("/")[2]
        args = [*_command(), "--output-format", "stream-json", "-e", "none"]
        if chosen.resume:
            args += ["--resume", chosen.resume]
        args += ["-p", ASK]
        if model:
            args += ["-m", model]
        folder = _folder(self.ctx)
        system = cli_runs.instructions_file(folder, instructions)
        env = dict(os.environ)
        # The instructions replace Gemini CLI's own (its tools are off), every call, so a resumed
        # session follows this run's instructions and they never pile up in its history.
        env["GEMINI_SYSTEM_MD"] = str(system)
        if project := os.environ.get("NEXUSAI_GEMINI_PROJECT"):
            env["GOOGLE_CLOUD_PROJECT"] = project
        run = cli_runs.Run(args, cli_runs.as_text(chosen.send), folder, env, TIMEOUT_SECONDS)
        reader = ReplyReader(request.tools, bool(request.tools), starts_thinking=False)
        session: str | None = None
        result: dict[str, Any] | None = None
        errors: list[str] = []
        wrote = False
        try:
            for event in run.lines():
                kind = event.get("type")
                if kind == "init" and isinstance(event.get("session_id"), str):
                    session = event["session_id"]
                elif kind == "message" and event.get("role") == "assistant":
                    text = event.get("content")
                    if isinstance(text, str) and text:
                        wrote = True
                        yield from reader.feed(text)
                elif kind == "error" and event.get("severity") == "error":
                    errors.append(str(event.get("message", "")))
                elif kind == "result":
                    result = event
        except FileNotFoundError as error:
            raise ModelNotConfigured(
                "Gemini CLI isn't installed here. Install it, run gemini once to sign in, or set"
                " NEXUSAI_GEMINI_CLI to where it is."
            ) from error
        finally:
            system.unlink(missing_ok=True)
        if run.timed_out:
            raise ModelUnavailable(f"Gemini CLI didn't answer in {TIMEOUT_SECONDS} seconds.")
        failure = result.get("error") if result else None
        failed = run.returncode != 0 or (result is not None and result.get("status") == "error")
        if failed:
            said = f"{json.dumps(failure)}\n{' '.join(errors)}\n{run.stderr}".lower()
            if chosen.resume and not wrote and "session" in said:
                raise _ResumeFailed
            if any(word in said for word in QUOTA_WORDS):
                raise ModelRateLimited("Gemini says the quota is used up for now.", None)
            if any(word in said for word in SIGN_IN_WORDS):
                raise ModelNotConfigured(
                    "Gemini CLI isn't signed in. The person signs in with Sign in on Gemini's row"
                    " in Settings › Models (/settings?section=models); for a Code Assist licence,"
                    " NEXUSAI_GEMINI_PROJECT names the company's Google Cloud project."
                )
            if run.returncode == TURN_LIMIT:
                raise ModelUnavailable("Gemini CLI stopped at its turn limit.")
            if run.returncode == INPUT_ERROR:
                raise ModelResponseInvalid("Gemini CLI didn't take this request (input error).")
            raise ModelUnavailable(f"Gemini CLI stopped (code {run.returncode}).")
        if result is None and not wrote:
            raise ModelResponseInvalid("Gemini CLI's answer couldn't be read: no response in it.")
        if usage := _usage(result.get("stats") if result else None):
            yield usage
        yield from reader.finish()
        cli_runs.remember(self.ctx, request.thread, PREFIX, session or chosen.resume, turns)


class _ResumeFailed(Exception):
    """The CLI couldn't open the session it was asked to resume."""
