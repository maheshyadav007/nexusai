"""Servers NexusAI runs itself: the built-in integrations, set up with one click (2026-12-01).

A server added by address is reached over HTTP, a fresh connection per call. A built-in one is a
program NexusAI starts, talking to it over its own input and output (stdio): no port, no token,
nothing else on the computer can reach it. It has to stay running between calls, since a browser
that closed after every click would lose its sign-in and its page. So each one is held open here,
on one background event loop, started when first needed, started again if it stopped, and stopped
when NexusAI quits.

What can be added is the list below. The installer carries each server's files, so adding one
downloads nothing (a company network may block downloads); a developer's copy fetches them with
npx or uvx instead.
"""

import asyncio
import contextlib
import os
import platform
import shutil
import sys
import threading
from collections.abc import Awaitable, Callable, Coroutine
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import psutil
import structlog
from mcp import Client, StdioServerParameters

from nexusai.modules.connectors import github_commands

log = structlog.get_logger()

PREFIX = "local:"
# Where the installer puts the servers' files. Unset in a developer's copy.
BUNDLED = "NEXUSAI_INTEGRATIONS_DIR"
NODE = "NEXUSAI_NODE"
PLAYWRIGHT_MCP = "0.0.86"
WINDOWS_MCP = "0.9.0"
# Windows-MCP's tools left out: nothing the agents do needs the registry (the person, 2026-12-02).
WINDOWS_LEFT_OUT = ("--exclude-tools", "Registry")
# The first start may fetch packages in a developer's copy, which takes a while.
START_SECONDS = 300.0
# How long a server is given to stop before it's cancelled.
CLOSE_SECONDS = 20


@dataclass(frozen=True)
class BuiltIn:
    id: str
    name: str
    by: str
    description: str
    platforms: tuple[str, ...]
    note: str
    # Tools that can change anything on the computer start as Ask (with YOLO off, they ask).
    ask_first: tuple[str, ...] = ()


CATALOG = (
    BuiltIn(
        id="windows",
        name="Windows apps",
        by="Windows-MCP · open source, MIT · CursorTouch",
        description="Lets the agents see and use the apps on this PC: open an app, read a"
        " window, click and type.",
        platforms=("Windows",),
        note="Windows only",
        ask_first=("PowerShell", "FileSystem", "Process"),
    ),
    BuiltIn(
        id="github",
        name="GitHub",
        by="Your GitHub CLI (gh) · NexusAI",
        description="Lets the agents work on your GitHub, including a company server, through the"
        " gh you sign in to yourself: read issues, pull requests, diffs, checks and files; open"
        " issues and pull requests, comment, review, label. Anything that changes GitHub asks"
        " first; nothing deletes or merges.",
        platforms=("Windows", "Darwin", "Linux"),
        note="Needs the GitHub CLI (gh), signed in",
        ask_first=github_commands.WRITES,
    ),
    BuiltIn(
        id="browser",
        name="Browser",
        by="Playwright MCP · Microsoft",
        description="A browser of NexusAI's own that stays signed in: portals, courses and web"
        " forms. You sign in yourself; the agents never see a password.",
        platforms=("Windows", "Darwin"),
        note="Uses Chrome or Edge, else another Chromium",
        # Running code in a page, or sending a file from the computer to a site.
        ask_first=("browser_evaluate", "browser_run_code_unsafe", "browser_file_upload"),
    ),
)
BY_ID = {entry.id: entry for entry in CATALOG}


def available(entry: BuiltIn) -> bool:
    return platform.system() in entry.platforms


def url_of(identifier: str) -> str:
    return f"{PREFIX}{identifier}"


def _browser() -> list[str]:
    """Edge is on every Windows PC. On a Mac, Chrome or Edge, whichever is there, else another
    plain Chromium."""
    if platform.system() == "Windows":
        return ["--browser", "msedge"]
    for channel, app in (
        ("chrome", "/Applications/Google Chrome.app"),
        ("msedge", "/Applications/Microsoft Edge.app"),
    ):
        if Path(app).exists():
            return ["--browser", channel]
    # A test or a developer can name a browser, such as Playwright's own Chromium.
    chosen = os.environ.get("NEXUSAI_BROWSER_PATH")
    if chosen:
        return ["--executable-path", chosen]
    # Without Chrome or Edge, another plain Chromium, or the one Playwright downloads (a Mac with
    # only Arc, Dia and Comet, 2026-12-03). Arc and the like are Chromium too, but changed enough
    # that driving them isn't dependable, so they aren't used.
    found = _other_chromium()
    if found is not None:
        return ["--executable-path", str(found)]
    raise LocalUnavailable(
        "The Browser integration needs Google Chrome or Microsoft Edge. Install either, then"
        " turn Browser off and on again."
    )


OTHER_CHROMIUM = (
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
)


def _other_chromium() -> Path | None:
    for app in OTHER_CHROMIUM:
        if Path(app).exists():
            return Path(app)
    cache = Path.home() / "Library" / "Caches" / "ms-playwright"
    builds = sorted(
        cache.glob("chromium-*/chrome-mac*/Google Chrome for Testing.app/Contents/MacOS/*"),
        key=lambda path: int(path.parts[len(cache.parts)].split("-")[-1] or 0),
    )
    return builds[-1] if builds else None


def stop_leftovers(profile: Path) -> int:
    """Stops what an earlier run left using this browser profile, and says how many there were.

    A backend that is killed or crashes doesn't stop its browser server, and the server's browser
    keeps the profile locked: every later start then fails with "Browser is already in use"
    (2026-12-01, the test copy after restarts). Only processes naming this Home's own profile are
    touched, and never the ones this backend started itself."""
    ours = {child.pid for child in psutil.Process().children(recursive=True)}
    found = []
    for process in psutil.process_iter(["pid", "cmdline"]):
        try:
            parts = process.info["cmdline"] or []
        except psutil.NoSuchProcess, psutil.AccessDenied:
            continue
        if process.pid not in ours and any(str(profile) in str(part) for part in parts):
            found.append(process)
    for process in found:
        try:
            process.terminate()
        except psutil.NoSuchProcess:
            continue
    _, alive = psutil.wait_procs(found, timeout=5)
    for process in alive:
        try:
            process.kill()
        except psutil.NoSuchProcess:
            continue
    if found:
        log.info("local_mcp_leftovers_stopped", profile=str(profile), count=len(found))
    return len(found)


def command(
    identifier: str, home: Path, fields: dict[str, str] | None = None
) -> StdioServerParameters:
    """How to start a built-in server: from the installer's copy, else fetched for a developer.
    fields are the integration's own settings, such as GitHub's server."""
    bundled = os.environ.get(BUNDLED)
    env = passed_env({"ANONYMIZED_TELEMETRY": "false"})
    if identifier == "github":
        # Ours, in Python, so it ships with the app; gh itself is the person's own.
        chosen = fields or {}
        given = {
            "GH_HOST": chosen.get("host", ""),
            "NEXUSAI_GITHUB_ORG": chosen.get("org", ""),
            "NEXUSAI_GH": chosen.get("gh_path", ""),
        }
        env.update(
            {
                # Only what's set: an empty GH_HOST isn't the same as none to gh.
                **{name: value for name, value in given.items() if value},
                # gh keeps its sign-in in the person's own folders and keyring.
                **{
                    name: os.environ[name]
                    for name in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "GH_CONFIG_DIR")
                    if name in os.environ
                },
            }
        )
        return StdioServerParameters(
            command=sys.executable, args=["-m", "nexusai.modules.connectors.github_gh"], env=env
        )
    if identifier == "browser":
        profile = home / "system" / "browser"
        profile.mkdir(parents=True, exist_ok=True)
        stop_leftovers(profile)
        # It saves a file it's given a name for in the folder it runs in.
        output = home / "scratch" / "browser"
        output.mkdir(parents=True, exist_ok=True)
        options = [
            *_browser(),
            "--user-data-dir",
            str(profile),
            "--output-dir",
            str(output),
            "--image-responses",
            "allow",
        ]
        script = Path(
            bundled or "", "playwright-mcp", "node_modules", "@playwright", "mcp", "cli.js"
        )
        if bundled and script.exists():
            return StdioServerParameters(
                command=os.environ.get(NODE) or "node",
                args=[str(script), *options],
                env=env,
                cwd=output,
            )
        return StdioServerParameters(
            command=_which("npx"),
            args=["-y", f"@playwright/mcp@{PLAYWRIGHT_MCP}", *options],
            env=env,
            cwd=output,
        )
    if identifier == "windows":
        site = Path(bundled or "", "windows-mcp")
        if bundled and site.exists():
            env["PYTHONPATH"] = str(site)
            return StdioServerParameters(
                command=sys.executable,
                args=["-m", "windows_mcp", "serve", *WINDOWS_LEFT_OUT],
                env=env,
            )
        return StdioServerParameters(
            command=_which("uvx"),
            args=[f"windows-mcp=={WINDOWS_MCP}", "serve", *WINDOWS_LEFT_OUT],
            env=env,
        )
    raise LocalUnavailable(f"There's no built-in integration called {identifier}.")


# What a server program is given of NexusAI's own environment, beyond the safe few the MCP library
# always passes (PATH, HOME, USER and the like): a company proxy, so it can reach the web. Never the
# rest, which holds NexusAI's own settings (2026-12-01).
PASSED = ("HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY", "https_proxy", "http_proxy", "no_proxy")


def passed_env(extra: dict[str, str]) -> dict[str, str]:
    return {**{name: os.environ[name] for name in PASSED if name in os.environ}, **extra}


def _which(program: str) -> str:
    found = shutil.which(program)
    if not found:
        raise LocalUnavailable(f"{program} isn't installed, so this can't be set up here.")
    return found


class LocalUnavailable(Exception):
    """The message is shown to the person."""


class LocalTimedOut(LocalUnavailable):
    """It ran out of time: what it was doing may or may not have happened."""


Work = Callable[[Client], Awaitable[Any]]


@dataclass
class _Held:
    """One server: a task that opened its session and keeps it, taking requests in turn. The
    session must be closed by the task that opened it, so only this task ever touches it."""

    queue: asyncio.Queue[tuple[Work, asyncio.Future[Any]] | None]
    ready: asyncio.Future[None]
    task: asyncio.Task[None] | None = None


class Servers:
    """The running built-in servers, one session each, on one background loop."""

    def __init__(self) -> None:
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._held: dict[str, _Held] = {}
        self._guard = threading.Lock()
        # How each one is started, so a stopped one can be started again. Set by the module.
        self.starter: Callable[[str], StdioServerParameters] | None = None
        # Servers started from settings given now rather than saved ones: the Add form's test.
        self.given: dict[str, StdioServerParameters] = {}
        # Checks a server's tools each time it starts, before it takes any call, and raises
        # LocalUnavailable if they changed. Set by the module. Servers start when first used, not
        # when NexusAI opens, so this is where their tools are checked (review 2026-12-02).
        self.checker: Callable[[str, list[tuple[str, str, dict[str, Any]]]], None] | None = None

    def _ensure_loop(self) -> asyncio.AbstractEventLoop:
        with self._guard:
            if self._loop is None or not self._loop.is_running():
                loop = asyncio.new_event_loop()
                ready = threading.Event()

                def run() -> None:
                    asyncio.set_event_loop(loop)
                    loop.call_soon(ready.set)
                    loop.run_forever()

                self._thread = threading.Thread(target=run, daemon=True, name="local-mcp")
                self._thread.start()
                ready.wait(5)
                self._loop = loop
            return self._loop

    def _submit[T](self, work: Coroutine[Any, Any, T], seconds: float) -> T:
        future = asyncio.run_coroutine_threadsafe(work, self._ensure_loop())
        try:
            return future.result(seconds)
        except FutureTimeout as error:
            future.cancel()
            raise LocalTimedOut(f"It didn't answer within {int(seconds)} seconds.") from error

    async def _own(
        self, identifier: str, held: _Held, parameters: StdioServerParameters | None
    ) -> None:
        try:
            if parameters is None:
                if self.starter is None:
                    raise LocalUnavailable("Built-in integrations aren't ready yet.")
                # Off the loop: working out how to start can stop a browser left running, which
                # waits up to 5 seconds, and every server shares this loop (review 2026-12-02).
                parameters = await asyncio.to_thread(self.starter, identifier)
            async with Client(parameters) as client:
                if self.checker is not None:
                    found = await client.list_tools()
                    await asyncio.to_thread(self.checker, identifier, describe_tools(found))
                held.ready.set_result(None)
                log.info("local_mcp_started", integration=identifier)
                while (item := await held.queue.get()) is not None:
                    work, answer = item
                    if answer.done():
                        # Its caller gave up (timed out) before its turn came: never sent late,
                        # after the agent was told it didn't happen (review 2026-12-02).
                        continue
                    try:
                        answer.set_result(await work(client))
                    except BaseException as error:  # noqa: BLE001 - handed to whoever asked
                        if not answer.done():
                            answer.set_exception(error)
                        if not isinstance(error, Exception):
                            raise
        except BaseException as error:  # noqa: BLE001 - it failed to start or died
            if not held.ready.done():
                held.ready.set_exception(error)
            # Whoever is waiting hears it stopped, rather than waiting forever.
            while not held.queue.empty():
                item = held.queue.get_nowait()
                if item is not None and not item[1].done():
                    item[1].set_exception(ConnectionError("The server stopped."))
            if isinstance(error, asyncio.CancelledError):
                raise
        finally:
            if self._held.get(identifier) is held:
                del self._held[identifier]
            log.info("local_mcp_stopped", integration=identifier)

    async def _open(self, identifier: str) -> _Held:
        found = self._held.get(identifier)
        if found is None:
            # Held before it starts, so a second call waits for this start rather than its own.
            parameters = self.given.get(identifier)
            loop = asyncio.get_running_loop()
            found = _Held(asyncio.Queue(), loop.create_future())
            found.task = loop.create_task(self._own(identifier, found, parameters))
            self._held[identifier] = found
        await asyncio.shield(found.ready)
        return found

    async def _close(self, identifier: str, *, at_once: bool = False) -> None:
        """Stops a server: after the call it's on, or, `at_once`, in the middle of it (a call that
        ran out of time must not go on working after the agent was told it timed out)."""
        held = self._held.get(identifier)
        if held is not None:
            held.queue.put_nowait(None)
            if held.task is not None and at_once:
                held.task.cancel()
                # Its own end is the cancellation asked for, or an error already handed on.
                with contextlib.suppress(Exception, asyncio.CancelledError):
                    await asyncio.wait_for(held.task, CLOSE_SECONDS)
            elif held.task is not None:
                try:
                    await asyncio.wait_for(held.task, CLOSE_SECONDS)
                except BaseException:  # noqa: BLE001 - a server that won't stop is cancelled
                    held.task.cancel()
            self._held.pop(identifier, None)

    async def _with[T](
        self, identifier: str, work: Callable[[Client], Awaitable[T]], seconds: float
    ) -> T:
        """One try. A call is never sent twice: if the program died mid-way through clicking
        Submit, sending it again could submit twice. A program that stopped is cleared away, so
        the next call starts it fresh.

        A call that runs out of time stops its program (review 2026-12-02). Before, only the
        waiting was given up: the call still ran later, after the agent had been told it didn't
        answer (so a retry could submit twice), and a call that hung kept every later one waiting
        behind it until NexusAI restarted. Stopping is the only way to be sure it won't happen
        late, and the next call starts the program fresh."""
        try:
            async with asyncio.timeout(seconds):
                held = await self._open(identifier)
                answer: asyncio.Future[Any] = asyncio.get_running_loop().create_future()
                held.queue.put_nowait((work, answer))
                return await answer  # type: ignore[no-any-return]
        except LocalUnavailable:
            raise
        except TimeoutError as error:
            # Before the generic case below: TimeoutError is an OSError, which reads as "gone".
            log.warning("local_mcp_timed_out", integration=identifier, seconds=seconds)
            await self._close(identifier, at_once=True)
            raise LocalTimedOut(
                f"It didn't answer within {int(seconds)} seconds, so it was stopped; it starts"
                " again on the next call. It may or may not have done this one: check before"
                " repeating it."
            ) from error
        except Exception as error:  # noqa: BLE001 - its own errors arrive grouped
            cause = _flatten(error)
            if not _gone(cause) and self.running(identifier):
                # The server answered with an error (wrong arguments, say): that's the tool's
                # result. Starting it again would lose a browser's page for nothing.
                raise ConnectorError(f"{type(cause).__name__}: {cause}") from error
            log.warning(
                "local_mcp_failed", integration=identifier, error=f"{type(cause).__name__}: {cause}"
            )
            await self._close(identifier)
            raise LocalUnavailable(
                f"It stopped before answering ({type(cause).__name__}: {cause}). It starts again"
                " on the next call; check whether this one took effect before repeating it."
            ) from error

    def run[T](self, identifier: str, work: Callable[[Client], Awaitable[T]], seconds: float) -> T:
        # The call keeps its own time on the loop; the wait here is only a backstop, with room
        # for a program that won't stop (_close gives it 20 seconds).
        return self._submit(self._with(identifier, work, seconds), seconds + CLOSE_SECONDS + 10)

    def running(self, identifier: str) -> bool:
        held = self._held.get(identifier)
        return (
            held is not None
            and held.task is not None
            and held.ready.done()
            and not held.task.done()
        )

    def stop(self, identifier: str) -> None:
        if self._loop is not None and self._loop.is_running():
            self._submit(self._close(identifier), 30)

    def stop_all(self) -> None:
        loop = self._loop
        if loop is None or not loop.is_running():
            return

        async def everything() -> None:
            for identifier in list(self._held):
                await self._close(identifier)

        try:
            self._submit(everything(), 30)
        finally:
            loop.call_soon_threadsafe(loop.stop)
            if self._thread is not None:
                self._thread.join(5)
            self._loop = None

    def close(self) -> None:
        """NexusAI quitting: every server stopped, and how they start forgotten. The starter and
        checker hold the app that set them, so a call after quitting must not reach its closed
        database (review 2026-12-02; the trigger loop had the same fault, fixed 2026-12-01)."""
        try:
            self.stop_all()
        finally:
            self.starter = None
            self.checker = None


def _gone(cause: BaseException) -> bool:
    """Whether the program itself stopped, rather than a call failing inside it."""
    return isinstance(cause, (ConnectionError, OSError, EOFError)) or (
        "connection closed" in str(cause).casefold()
    )


class ConnectorError(Exception):
    """A call the server itself failed; the message is its error, shown as the tool's result."""


def _flatten(error: BaseException) -> BaseException:
    while isinstance(error, BaseExceptionGroup) and error.exceptions:
        error = error.exceptions[0]
    return error


servers = Servers()

# The size a page is put back to after a run that changed it.
VIEWPORT = {"width": 1280, "height": 720}


def restore_browser() -> None:
    """A run never starts with the window size another left behind (a phone size, 2027-01-01)."""
    if not servers.running("browser"):
        return
    try:
        servers.run("browser", lambda client: client.call_tool("browser_resize", VIEWPORT), 20)
    except Exception:  # noqa: BLE001 - a browser that won't answer is started fresh next time
        log.warning("browser_restore_failed", exc_info=True)


STDIO = "stdio:"


def identifier_of(url: str) -> str | None:
    return url[len(PREFIX) :] if url.startswith(PREFIX) else None


def key_of(url: str, transport: str) -> str | None:
    """Which held server an address names: a built-in by its id, a program server by its address."""
    if transport == "local":
        return identifier_of(url)
    if transport == "stdio" and url.startswith(STDIO):
        return url
    return None


def describe_tools(found: Any) -> list[tuple[str, str, dict[str, Any]]]:
    return [
        (tool.name, tool.description or "", dict(tool.input_schema or {})) for tool in found.tools
    ]
