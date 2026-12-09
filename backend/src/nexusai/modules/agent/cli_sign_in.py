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
- **Gemini directly** (`NEXUSAI_GEMINI_MODE=api`): no CLI. The link is Google's sign-in, its page
  shows a code, and the code pasted here becomes NexusAI's own sign-in (`gemini_api`).
"""

import re
import subprocess
import sys
import threading
from collections.abc import Callable
from dataclasses import dataclass, field

from nexusai.kernel.module import CommandError, Context
from nexusai.modules.agent import claude_cli, gemini_api, gemini_cli
from nexusai.modules.agent.providers import ModelNotConfigured, ModelUnavailable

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
    # Gemini directly: the sign-in waits for the code its page shows.
    pending: gemini_api.Pending | None = field(default=None, repr=False)
    finished: Callable[[], None] | None = field(default=None, repr=False)
    provider_asks_code: bool = False

    @property
    def asks_code(self) -> bool:
        return self.provider_asks_code or self.pending is not None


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
    args = [*gemini_cli._command(), "--output-format", "json", "-e", "none", "-p", GEMINI_ASK]
    return args, str(gemini_cli._folder(ctx)), gemini_cli._env(ctx.config.gemini_project)


def start(ctx: Context, provider: str, finished: Callable[[], None]) -> SignIn:
    """Starts the CLI's sign-in; `finished` is called once it ends, whichever way."""
    with _lock:
        running = _current.get(provider)
        if running and running.state == "waiting":
            return running
    if provider == "gemini-cli" and gemini_api.on(ctx):
        try:
            pending = gemini_api.sign_in_link(ctx)
        except ModelNotConfigured as error:
            raise CommandError("models.not_set_up", str(error), 409) from error
        signing = SignIn(pending=pending, finished=finished)
        signing.url = signing.pending.url if signing.pending else None
        with _lock:
            _current[provider] = signing
        return signing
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
    signing = SignIn(process=process, provider_asks_code=provider == "claude-cli")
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
                gemini_cli.forget_models()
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


def send_code(ctx: Context, provider: str, code: str) -> None:
    """A code the sign-in page showed, for a CLI that asks for one to be pasted."""
    with _lock:
        signing = _current.get(provider)
    if signing and signing.state == "waiting" and signing.pending:
        _finish_direct(ctx, signing, code)
        return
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


def _finish_direct(ctx: Context, signing: SignIn, code: str) -> None:
    assert signing.pending is not None
    try:
        gemini_api.finish_sign_in(ctx, signing.pending, code)
    except ModelNotConfigured as error:
        # A wrong or half-copied code can be pasted again; Google's other refusals end it.
        if "didn't accept that code" in str(error):
            raise CommandError("models.bad_code", str(error), 422) from error
        signing.state, signing.error = "failed", str(error)
    except (ModelUnavailable, OSError) as error:
        raise CommandError("models.unavailable", f"Couldn't reach Google: {error}", 502) from error
    else:
        signing.state = "done"
    if signing.finished:
        signing.finished()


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
