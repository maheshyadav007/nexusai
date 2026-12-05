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
from nexusai.modules.agent.providers import (
    Chunk,
    ModelNotConfigured,
    ModelRateLimited,
    ModelRequest,
    ModelResponseInvalid,
    ModelUnavailable,
    ReplyReader,
    Usage,
    _chat_messages,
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
    "Everything you need is on standard input: your instructions, then the conversation. Follow the"
    " instructions there and reply as they say. You have no tools of your own here."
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


def prompt_of(request: ModelRequest) -> str:
    """The whole request as one text: the instructions, the tools as text, then the conversation."""
    parts = []
    for message in _chat_messages(request, native_tools=False):
        role = {"system": "Instructions", "user": "User", "assistant": "Assistant"}.get(
            str(message["role"]), str(message["role"])
        )
        parts.append(f"## {role}\n\n{message['content']}")
    return "\n\n".join(parts) + "\n\n## Assistant\n"


def _usage(stats: Any) -> Usage | None:
    """Token counts, wherever the CLI puts them; none is fine."""
    if not isinstance(stats, dict):
        return None
    found = {"prompt": 0, "candidates": 0}
    models: dict[str, Any] = stats["models"] if isinstance(stats.get("models"), dict) else {}
    for model in models.values():
        tokens = model.get("tokens", {}) if isinstance(model, dict) else {}
        found["prompt"] += int(tokens.get("prompt", 0) or 0)
        found["candidates"] += int(tokens.get("candidates", 0) or 0)
    return Usage(found["prompt"], found["candidates"]) if any(found.values()) else None


class GeminiCliProvider:
    name = PREFIX

    def __init__(self, ctx: Context) -> None:
        self.ctx = ctx

    def stream(self, request: ModelRequest) -> Iterator[Chunk]:
        model = request.model.partition("/")[2]
        args = [*_command(), "--output-format", "json", "-e", "none", "-p", ASK]
        if model:
            args += ["-m", model]
        env = dict(os.environ)
        if project := os.environ.get("NEXUSAI_GEMINI_PROJECT"):
            env["GOOGLE_CLOUD_PROJECT"] = project
        try:
            done = subprocess.run(  # noqa: S603 - the person's own CLI, with no shell
                args,
                input=prompt_of(request),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                cwd=_folder(self.ctx),
                env=env,
                timeout=TIMEOUT_SECONDS,
                check=False,
            )
        except FileNotFoundError as error:
            raise ModelNotConfigured(
                "Gemini CLI isn't installed here. Install it, run gemini once to sign in, or set"
                " NEXUSAI_GEMINI_CLI to where it is."
            ) from error
        except subprocess.TimeoutExpired as error:
            raise ModelUnavailable(
                f"Gemini CLI didn't answer in {TIMEOUT_SECONDS} seconds."
            ) from error
        said = f"{done.stdout}\n{done.stderr}".lower()
        try:
            data = json.loads(done.stdout) if done.stdout.strip() else {}
        except json.JSONDecodeError:
            data = {}
        failed = data.get("error") if isinstance(data, dict) else None
        if done.returncode != 0 or failed:
            if any(word in said for word in QUOTA_WORDS):
                raise ModelRateLimited("Gemini says the quota is used up for now.", None)
            if any(word in said for word in SIGN_IN_WORDS):
                raise ModelNotConfigured(
                    "Gemini CLI isn't signed in. The person signs in with Sign in on Gemini's row"
                    " in Settings › Models (/settings?section=models); for a Code Assist licence,"
                    " NEXUSAI_GEMINI_PROJECT names the company's Google Cloud project."
                )
            if done.returncode == TURN_LIMIT:
                raise ModelUnavailable("Gemini CLI stopped at its turn limit.")
            if done.returncode == INPUT_ERROR:
                raise ModelResponseInvalid("Gemini CLI didn't take this request (input error).")
            raise ModelUnavailable(f"Gemini CLI stopped (code {done.returncode}).")
        text = data.get("response") if isinstance(data, dict) else None
        if not isinstance(text, str):
            raise ModelResponseInvalid("Gemini CLI's answer couldn't be read: no response in it.")
        if usage := _usage(data.get("stats")):
            yield usage
        reader = ReplyReader(request.tools, bool(request.tools), starts_thinking=False)
        yield from reader.feed(text)
        yield from reader.finish()
