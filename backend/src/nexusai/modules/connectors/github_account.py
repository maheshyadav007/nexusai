"""Whether GitHub can work here, and signing in to it from the app (TODO item 30, 2026-12-03).

Connecting GitHub used to start its server and call it connected, without asking gh anything: a
computer with no gh, or a gh signed out, or no company server set, all looked "connected" until an
agent's first call failed. Now the integration's page asks gh first (`gh auth status --json`), and
Connect is offered only once gh is signed in to the server it will use.

Signing in runs the person's own `gh auth login --hostname <server> --web`. Without a terminal gh
asks nothing: it says a one-time code and the link to enter it at, then waits while the person
signs in through the company's SSO in their browser. The page shows the code and opens the link.
gh keeps the sign-in in its own place, so NexusAI still never sees a token.
"""

import atexit
import json
import os
import re
import subprocess
import threading
from collections.abc import Callable
from dataclasses import dataclass, field

import structlog

from nexusai.contracts.connectors import GitHubSignIn
from nexusai.modules.connectors import github_gh

log = structlog.get_logger(__name__)

DEFAULT_HOST = "github.com"
CHECK_SECONDS = 20
# How long gh's answer with the code may take: it first reaches the server.
CODE_SECONDS = 20
# A device code lasts 15 minutes; gh gives up by itself then. This is only a backstop.
SIGN_IN_SECONDS = 16 * 60
CODE = re.compile(r"\b([A-Z0-9]{4}-[A-Z0-9]{4})\b")
LINK = re.compile(r"https?://\S+")
QUIET = {"GH_PROMPT_DISABLED": "1", "NO_COLOR": "1", "GH_NO_UPDATE_NOTIFIER": "1"}
# On Windows, gh would otherwise flash a console window.
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


@dataclass(frozen=True)
class Account:
    # no_gh, signed_out, signed_in, unreachable or error
    state: str
    login: str | None = None
    detail: str = ""


def _env() -> dict[str, str]:
    # The server is always named with --hostname, so a GH_HOST left in the app's own settings
    # can't point a check somewhere else.
    return {**{k: v for k, v in os.environ.items() if k != "GH_HOST"}, **QUIET}


def check(server: str, gh_path: str = "") -> Account:
    """Asks gh who is signed in to server (empty: github.com). Never prompts, never waits long."""
    host = server or DEFAULT_HOST
    try:
        program = github_gh.find_gh(gh_path)
    except github_gh.GhProblem as problem:
        return Account("no_gh", detail=str(problem))
    try:
        done = subprocess.run(  # noqa: S603 - the person's gh, fixed arguments, no shell
            [program, "auth", "status", "--hostname", host, "--json", "hosts"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=CHECK_SECONDS,
            env=_env(),
            stdin=subprocess.DEVNULL,
            check=False,
            creationflags=NO_WINDOW,
        )
    except subprocess.TimeoutExpired:
        return Account(
            "unreachable",
            detail=f"gh didn't answer within {CHECK_SECONDS} seconds. {host} may be unreachable"
            " from here: check the VPN or proxy.",
        )
    except OSError as error:
        return Account("error", detail=f"gh couldn't be started: {error}")
    said = (done.stderr or "").strip()
    try:
        hosts = json.loads(done.stdout)["hosts"]
    except ValueError, KeyError, TypeError:
        return _from_words(host, done.returncode, f"{done.stdout}\n{said}".strip())
    entries = hosts.get(host) or []
    active = next(
        (entry for entry in entries if entry.get("active")), entries[0] if entries else None
    )
    if active is None:
        return Account("signed_out", detail=f"gh isn't signed in to {host}.")
    if active.get("state") == "success":
        return Account("signed_in", login=active.get("login") or None)
    said_by_gh = str(active.get("error") or "")
    if active.get("state") == "timeout":
        return Account(
            "unreachable",
            detail=f"{host} didn't answer. Check the VPN or proxy. {said_by_gh}".strip(),
        )
    # A sign-in that has run out or been taken back: signing in again puts it right.
    return Account(
        "signed_out",
        login=active.get("login") or None,
        detail=f"gh's sign-in to {host} no longer works. {said_by_gh}".strip(),
    )


def _from_words(host: str, code: int, said: str) -> Account:
    """An older gh without --json: its words and how it ended."""
    if "unknown flag" in said and "--json" in said:
        return Account(
            "error",
            detail="This gh is too old to be checked from here. Update it (gh 2.60 or newer).",
        )
    if code == 0:
        found = re.search(r"account (\S+)|as (\S+)", said)
        return Account(
            "signed_in", login=next((g for g in found.groups() if g), None) if found else None
        )
    return Account("signed_out", detail=f"gh isn't signed in to {host}. gh said: {said[:300]}")


@dataclass
class _Run:
    process: subprocess.Popen[str]
    host: str
    code_seen: threading.Event = field(default_factory=threading.Event)
    cancelled: bool = False
    lines: list[str] = field(default_factory=list)


class SignIns:
    """The one sign-in that can be going at a time, and what the page shows of it."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._run: _Run | None = None
        self._state = GitHubSignIn()

    def state(self) -> GitHubSignIn:
        with self._lock:
            return self._state.model_copy()

    def start(self, server: str, gh_path: str, finished: Callable[[bool], None]) -> GitHubSignIn:
        """Starts gh's web sign-in and waits for its one-time code. finished(True) is called once
        gh says it's signed in, finished(False) when it fails or is cancelled."""
        host = server or DEFAULT_HOST
        with self._lock:
            if self._run is not None and self._run.process.poll() is None:
                if self._run.host == host:
                    return self._state.model_copy()
                self._stop_locked()
        try:
            program = github_gh.find_gh(gh_path)
            process = subprocess.Popen(  # noqa: S603 - the person's gh, fixed arguments, no shell
                # No --git-protocol: gh then leaves the person's git settings as they are.
                [program, "auth", "login", "--hostname", host, "--web", "--skip-ssh-key"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=_env(),
                creationflags=NO_WINDOW,
            )
        except (github_gh.GhProblem, OSError) as error:
            with self._lock:
                self._state = GitHubSignIn(state="failed", error=str(error))
            return self.state()
        run = _Run(process, host)
        with self._lock:
            self._run = run
            self._state = GitHubSignIn(state="waiting")
        threading.Thread(
            target=self._follow, args=(run, finished), daemon=True, name="github-sign-in"
        ).start()
        threading.Timer(SIGN_IN_SECONDS, self._stop_if, args=(run,)).start()
        run.code_seen.wait(CODE_SECONDS)
        return self.state()

    def _follow(self, run: _Run, finished: Callable[[bool], None]) -> None:
        assert run.process.stdout is not None
        for line in run.process.stdout:
            run.lines.append(line.rstrip())
            code, link = CODE.search(line), LINK.search(line)
            with self._lock:
                if self._run is not run:
                    continue
                if code and not self._state.user_code:
                    self._state = self._state.model_copy(update={"user_code": code.group(1)})
                if link and not self._state.verification_url:
                    self._state = self._state.model_copy(
                        update={"verification_url": link.group(0).rstrip(".")}
                    )
                if self._state.user_code and self._state.verification_url:
                    run.code_seen.set()
        ended = run.process.wait()
        run.code_seen.set()
        worked = ended == 0 and not run.cancelled
        with self._lock:
            if self._run is run:
                self._run = None
                if worked or run.cancelled:
                    self._state = GitHubSignIn()
                else:
                    said = " ".join(line for line in run.lines[-4:] if line).strip()
                    self._state = GitHubSignIn(
                        state="failed", error=f"Signing in didn't finish. gh said: {said[:400]}"
                    )
        log.info("github_sign_in_ended", host=run.host, worked=worked, cancelled=run.cancelled)
        finished(worked)

    def cancel(self) -> GitHubSignIn:
        with self._lock:
            self._stop_locked()
            self._state = GitHubSignIn()
        return self.state()

    def _stop_if(self, run: _Run) -> None:
        with self._lock:
            if self._run is run:
                self._stop_locked()

    def _stop_locked(self) -> None:
        run, self._run = self._run, None
        if run is not None and run.process.poll() is None:
            run.cancelled = True
            run.process.terminate()

    def close(self) -> None:
        with self._lock:
            self._stop_locked()
            self._state = GitHubSignIn()


sign_ins = SignIns()
atexit.register(sign_ins.close)
