"""Signing in to Claude Code or Gemini CLI from Settings › Models, with the company's SSO.

The CLI does the sign-in and keeps it; NexusAI only starts it, shows the link it prints, passes on
a code if the CLI asks for one, and says when it's done. NexusAI never sees the token.

- **Claude Code:** `claude auth login --sso`. Checked on Claude Code 2.1 (2026-12-05): with no
  terminal it prints the link, opens the browser itself, and ends by itself once the person signs
  in; if the browser can't hand it back it reads a pasted code from standard input.
- **Gemini CLI:** it has no sign-in command; it signs in on its first request. So a small request
  is sent, which opens the browser to sign in when needed and checks it either way. Its own
  code-pasting fallback needs a real terminal, so Open Terminal starts `gemini` in one instead
  (read from its source, packages/core/src/code_assist/oauth2.ts, 2026-12-05; to try on the work
  machine).
"""

import os
import re
import subprocess
import sys
import threading
from collections.abc import Callable
from dataclasses import dataclass, field

from nexusai.kernel.module import CommandError, Context
from nexusai.modules.agent import claude_cli, gemini_cli

# Long enough to sign in with SSO and a second factor; both CLIs give up after five minutes too.
WAIT_SECONDS = 360
LINK = re.compile(r"https://\S+")
GEMINI_ASK = "Reply with the single word OK."


@dataclass
class SignIn:
    state: str = "waiting"  # waiting | done | failed
    url: str | None = None
    error: str | None = None
    process: subprocess.Popen[str] | None = field(default=None, repr=False)
    said: list[str] = field(default_factory=list, repr=False)


_lock = threading.Lock()
_current: dict[str, SignIn] = {}


def state(provider: str) -> SignIn | None:
    with _lock:
        return _current.get(provider)


def _command(ctx: Context, provider: str) -> tuple[list[str], str, dict[str, str]]:
    if provider == "claude-cli":
        return (
            [*claude_cli._command(), "auth", "login", "--sso"],
            str(claude_cli._folder(ctx)),
            claude_cli._env(),
        )
    env = dict(os.environ)
    if project := os.environ.get("NEXUSAI_GEMINI_PROJECT"):
        env["GOOGLE_CLOUD_PROJECT"] = project
    args = [*gemini_cli._command(), "--output-format", "json", "-e", "none", "-p", GEMINI_ASK]
    return args, str(gemini_cli._folder(ctx)), env


def start(ctx: Context, provider: str, finished: Callable[[], None]) -> SignIn:
    """Starts the CLI's sign-in; `finished` is called once it ends, whichever way."""
    with _lock:
        running = _current.get(provider)
        if running and running.state == "waiting":
            return running
    args, folder, env = _command(ctx, provider)
    try:
        process = subprocess.Popen(  # noqa: S603 - the person's own CLI, with no shell
            args,
            # Claude Code may ask for a pasted code. Gemini CLI reads its input as part of the
            # request, so it gets none, or it would wait for it forever.
            stdin=subprocess.PIPE if provider == "claude-cli" else subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=folder,
            env=env,
        )
    except FileNotFoundError as error:
        name = "Claude Code" if provider == "claude-cli" else "Gemini CLI"
        raise CommandError("models.cli_missing", f"{name} isn't installed here.", 409) from error
    signing = SignIn(process=process)
    with _lock:
        _current[provider] = signing
    threading.Thread(target=_watch, args=(provider, signing, finished), daemon=True).start()
    return signing


def _watch(provider: str, signing: SignIn, finished: Callable[[], None]) -> None:
    process = signing.process
    assert process is not None and process.stdout is not None
    timer = threading.Timer(WAIT_SECONDS, process.kill)
    timer.start()
    for line in process.stdout:
        signing.said.append(line.rstrip())
        found = LINK.search(line)
        if found and signing.url is None:
            signing.url = found.group(0).rstrip(".,)")
    code = process.wait()
    timer.cancel()
    with _lock:
        if signing.state == "waiting":
            if code == 0:
                signing.state = "done"
            else:
                signing.state = "failed"
                signing.error = _why(provider, signing.said, code)
    finished()


def _why(provider: str, said: list[str], code: int) -> str:
    text = " ".join(said).lower()
    if code < 0:
        return "Signing in took too long, so it was stopped. Try again."
    if provider == "gemini-cli" and ("non-interactive" in text or "manual authorization" in text):
        return "Gemini CLI wants to sign in from a terminal here. Use Open Terminal."
    last = next((line for line in reversed(said) if line.strip()), "")
    return f"Signing in didn't finish: {last[:200]}" if last else "Signing in didn't finish."


def send_code(provider: str, code: str) -> None:
    """A code the sign-in page showed, for a CLI that asks for one to be pasted."""
    with _lock:
        signing = _current.get(provider)
    if (
        not signing
        or signing.state != "waiting"
        or not signing.process
        or not signing.process.stdin
    ):
        raise CommandError("models.no_sign_in", "There's no sign-in waiting for a code.", 409)
    try:
        signing.process.stdin.write(code.strip() + "\n")
        signing.process.stdin.flush()
    except OSError as error:
        raise CommandError("models.no_sign_in", "The sign-in has already ended.", 409) from error


def cancel(provider: str) -> None:
    with _lock:
        signing = _current.pop(provider, None)
    if signing and signing.process and signing.process.poll() is None:
        signing.state = "failed"
        signing.process.kill()


def open_terminal(provider: str) -> None:
    """Opens a terminal running the CLI, for a sign-in only a real terminal can do."""
    command = " ".join(
        claude_cli._command() + ["auth", "login", "--sso"]
        if provider == "claude-cli"
        else gemini_cli._command()
    )
    try:
        if sys.platform == "darwin":
            script = f'tell application "Terminal" to do script "{command}"\nactivate application "Terminal"'
            subprocess.Popen(["osascript", "-e", script])  # noqa: S603, S607
        elif sys.platform == "win32":
            subprocess.Popen(["cmd", "/c", "start", "cmd", "/k", command])  # noqa: S603, S607
        else:
            subprocess.Popen(["x-terminal-emulator", "-e", command])  # noqa: S603, S607
    except OSError as error:
        raise CommandError(
            "models.no_terminal", f"Couldn't open a terminal. Run {command} in one.", 409
        ) from error
