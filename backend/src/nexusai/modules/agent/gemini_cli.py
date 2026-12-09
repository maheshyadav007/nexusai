"""Gemini through the installed Gemini CLI, for a company that gives Gemini only through Code Assist.

The person signs in to Gemini CLI themselves, the way their company does it (company SSO, then a
code to paste). NexusAI never holds Google's token.

How it's driven (2026-12-08): Gemini CLI calls tools natively, and only its own or MCP ones, so
NexusAI's tools reach it as an MCP server inside the backend (`mcp_bridge`), and the CLI runs in its
Agent Client Protocol mode (`gemini --acp`): a long-running process that streams thinking, answer
and tool calls as they come. Only NexusAI's tools are declared (`tools.core`), so the CLI's own
(shell, files, topics, plans) never come up. A tool call ends the model's step like any provider's;
the CLI waits on the MCP call until the runtime's result comes back in the next step, so a turn
with tools costs one CLI prompt, not one process per step.

A few processes are kept warm and each serves one turn at a time, because the instructions
(`GEMINI_SYSTEM_MD`) belong to the process. Effort is set per folder, through the CLI's model
config overrides. The models are the CLI's own list (`gemini models list`).

Chosen by model name: `gemini-cli` for the CLI's own default, or `gemini-cli/<model>`.
`NEXUSAI_GEMINI_CLI` is the command (default `gemini`), and `NEXUSAI_GEMINI_PROJECT` is passed on
as `GOOGLE_CLOUD_PROJECT`, which a Standard or Enterprise licence needs.
"""

import contextlib
import hashlib
import json
import os
import queue
import re
import secrets
import shlex
import shutil
import subprocess
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from nexusai.kernel.module import Context
from nexusai.modules.agent import mcp_bridge
from nexusai.modules.agent.providers import (
    DEFAULT_EFFORT,
    Chunk,
    ModelNotConfigured,
    ModelRateLimited,
    ModelRequest,
    ModelUnavailable,
    ReasoningChunk,
    TextChunk,
    ToolCall,
    Usage,
)

PREFIX = "gemini-cli"
TIMEOUT_SECONDS = 300
START_SECONDS = 60
# Calls the model makes together reach the MCP server a moment apart.
SAME_STEP_SECONDS = 0.1
KEEP_WARM = 2
# Gemini CLI gives up on an MCP call after 10 minutes; a result later than this (an approval that
# waited) goes to a new prompt with the whole conversation instead.
HOLD_SECONDS = 9 * 60
# Only NexusAI's tools are declared; the CLI's own never are, whatever its version adds.
SETTINGS: dict[str, Any] = {"tools": {"core": ["mcp_nexusai_*"]}, "mcp": {"allowed": ["nexusai"]}}
SIGN_IN_WORDS = ("auth", "login", "log in", "sign in", "credential", "unauthenticated", "oauth")
QUOTA_WORDS = ("quota", "rate limit", "resource_exhausted", "429", "too many requests")
# Gemini 3 takes a thinking level, 2.5 a budget in tokens.
LEVELS = {
    "minimal": "MINIMAL",
    "low": "LOW",
    "medium": "MEDIUM",
    "high": "HIGH",
    "xhigh": "HIGH",
}
BUDGETS = {"minimal": 512, "low": 1024, "medium": 8192, "high": 24576, "xhigh": 32768}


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


_models: list[tuple[str, str]] | None = None


def chosen_default(ctx: Context) -> str | None:
    """The first model NEXUSAI_GEMINI_MODELS names, which "Gemini's default" then means."""
    return ctx.config.gemini_models[0] if ctx.config.gemini_models else None


def chosen_models(ctx: Context) -> list[tuple[str, str]] | None:
    """The models .env names, the first as the default (""); None when it names none."""
    names = ctx.config.gemini_models
    return [("", names[0]), *((name, name) for name in names[1:])] if names else None


def models(ctx: Context) -> list[tuple[str, str]]:
    """(id, name) of each model the CLI offers this person, its own default ("") first. Asked once
    per run of the backend; none when the CLI can't say (not signed in yet)."""
    if chosen := chosen_models(ctx):
        return chosen
    global _models
    if _models is not None:
        return _models
    try:
        done = subprocess.run(  # noqa: S603 - the person's own CLI, with no shell
            [*_command(), "models", "list", "-o", "json"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=_folder(ctx),
            env=_env(ctx.config.gemini_project),
            timeout=30,
            check=False,
        )
        listed = json.loads(done.stdout) if done.returncode == 0 else None
    except OSError, subprocess.TimeoutExpired, ValueError:
        listed = None
    if not isinstance(listed, list):
        return [("", "Gemini CLI's default")]
    found = [("", "Gemini CLI's default")]
    for model in listed:
        if isinstance(model, dict) and model.get("id") and model["id"] != "auto":
            found.append((str(model["id"]), str(model.get("displayName") or model["id"])))
    _models = found
    return found


def forget_models() -> None:
    """After a sign-in, the list may differ."""
    global _models
    _models = None


def wanted(model: str) -> bool:
    return model == PREFIX or model.startswith(f"{PREFIX}/")


def _command() -> list[str]:
    return shlex.split(os.environ.get("NEXUSAI_GEMINI_CLI", "gemini"))


def _env(project: str | None = None) -> dict[str, str]:
    """What every headless run needs, model call or sign-in. The project comes from .env (the
    settings) or, failing that, the environment."""
    env = dict(os.environ)
    # The CLI reads our folder's settings only in a trusted folder; untrusted, headless runs stop.
    env["GEMINI_CLI_TRUST_WORKSPACE"] = "true"
    if project := project or os.environ.get("NEXUSAI_GEMINI_PROJECT"):
        env["GOOGLE_CLOUD_PROJECT"] = project
    return env


def _folder(ctx: Context) -> Path:
    """An empty folder of its own, so the CLI reads no project files and runs with our settings."""
    folder = ctx.config.home / "scratch" / "gemini-cli"
    _write_settings(folder, SETTINGS)
    return folder


def _write_settings(folder: Path, settings: dict[str, Any]) -> None:
    path = folder / ".gemini" / "settings.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(settings, indent=1), "utf-8")


def _turn_settings(ctx: Context, tools: list[str], effort: str | None) -> dict[str, Any]:
    """The settings for one turn: its tools allowed, and its effort."""
    settings: dict[str, Any] = {
        # `tools.core` rules don't apply in the CLI's ACP mode (0.72), so it would ask before each
        # call, and its own check then refuses; allowed by exact name, our tools just run.
        "tools": {
            **SETTINGS["tools"],
            "allowed": [re.sub(r"[^a-zA-Z0-9_\-.:]", "_", f"mcp_nexusai_{name}") for name in tools],
        },
        "mcp": SETTINGS["mcp"],
    }
    if effort in LEVELS:
        # Every chat model inherits one of these, so it holds for whichever model `auto` picks;
        # the listed names are for any model that doesn't.
        listed = {name for model, label in models(ctx) for name in (model, label) if name}
        names = ["chat-base-3", "chat-base-2.5", *sorted(listed)]
        settings["modelConfigs"] = {"customOverrides": [_effort(n, effort) for n in names]}
    return settings


def levels_of(model: str) -> tuple[str, ...]:
    """The thinking levels a Gemini model takes, as Google lists them: 3 Pro only low and high,
    3.1 Pro no minimal, Flash all four. 2.5 takes a budget, so any level works."""
    if model.startswith("gemini-3-pro"):
        return ("low", "high")
    if model.startswith("gemini-3") and "-pro" in model:
        return ("low", "medium", "high")
    return ("minimal", "low", "medium", "high")


def fit(model: str, effort: str) -> str:
    """The level nearest to `effort` that `model` takes, so a default never gets a call refused."""
    levels = levels_of(model)
    if effort in levels or effort not in LEVELS:
        return effort
    order = list(LEVELS)
    return min(levels, key=lambda level: abs(order.index(level) - order.index(effort)))


def _effort(model: str, effort: str) -> dict[str, Any]:
    thinking: dict[str, Any] = (
        {"thinkingBudget": BUDGETS[effort]}
        if model.startswith("gemini-2") or model == "chat-base-2.5"
        else {"thinkingLevel": LEVELS[fit(model, effort)]}
    )
    return {
        "match": {"model": model},
        "modelConfig": {"generateContentConfig": {"thinkingConfig": thinking}},
    }


class _Acp:
    """One `gemini --acp` process. Replies to our requests go to whoever waits on them; a
    session's updates go to that session's queue."""

    def __init__(self, folder: Path, project: str | None = None) -> None:
        # Its own folder: each turn's settings, and its instructions.
        self.place = folder / f"run-{secrets.token_hex(4)}"
        self.place.mkdir(parents=True)
        self.system = self.place / "instructions.md"
        self.system.write_text("", "utf-8")
        env = _env(project)
        env["GEMINI_SYSTEM_MD"] = str(self.system)
        self.process = subprocess.Popen(  # noqa: S603 - the person's own CLI, with no shell
            [*_command(), "--acp", "-e", "none"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=folder,
            env=env,
            bufsize=1,
        )
        self.lock = threading.Lock()
        self.next_id = 0
        self.waiting: dict[int, queue.Queue[tuple[str, Any]]] = {}
        self.sessions: dict[str, queue.Queue[tuple[str, Any]]] = {}
        self.said: list[str] = []
        threading.Thread(target=self._read, daemon=True).start()
        threading.Thread(target=self._read_errors, daemon=True).start()
        self.request(
            "initialize",
            {"protocolVersion": 1, "clientCapabilities": {}},
            START_SECONDS,
        )

    def alive(self) -> bool:
        return self.process.poll() is None

    def stop(self) -> None:
        self.process.kill()
        with contextlib.suppress(OSError):
            assert self.process.stdin is not None
            self.process.stdin.close()
        shutil.rmtree(self.place, ignore_errors=True)

    def last_words(self) -> str:
        lines = [line for line in "".join(self.said).splitlines() if line.strip()]
        return lines[-1].strip() if lines else ""

    def _write(self, message: dict[str, Any]) -> None:
        assert self.process.stdin is not None
        with self.lock:
            self.process.stdin.write(json.dumps({"jsonrpc": "2.0", **message}) + "\n")
            self.process.stdin.flush()

    def send(self, method: str, params: dict[str, Any], to: queue.Queue[tuple[str, Any]]) -> None:
        """A request whose reply goes to `to` as ("reply", message)."""
        with self.lock:
            self.next_id += 1
            number = self.next_id
            self.waiting[number] = to
        try:
            self._write({"id": number, "method": method, "params": params})
        except OSError:
            to.put(("gone", self.last_words()))

    def notify(self, method: str, params: dict[str, Any]) -> None:
        with contextlib.suppress(OSError):
            self._write({"method": method, "params": params})

    def request(self, method: str, params: dict[str, Any], timeout: float) -> dict[str, Any]:
        replies: queue.Queue[tuple[str, Any]] = queue.Queue()
        self.send(method, params, replies)
        try:
            kind, message = replies.get(timeout=timeout)
        except queue.Empty:
            raise ModelUnavailable(
                f"Gemini CLI didn't answer {method} in {timeout:.0f}s."
            ) from None
        if kind == "gone":
            raise _failure(str(message) or "Gemini CLI stopped.")
        if "error" in message:
            raise _failure(_error_text(message["error"]))
        result = message.get("result")
        return result if isinstance(result, dict) else {}

    def _read(self) -> None:
        assert self.process.stdout is not None
        for line in self.process.stdout:
            try:
                message = json.loads(line)
            except ValueError:
                continue
            if not isinstance(message, dict):
                continue
            method = message.get("method")
            if method is None and "id" in message:
                with self.lock:
                    to = self.waiting.pop(message["id"], None)
                if to is not None:
                    to.put(("reply", message))
            elif method == "session/update":
                params = message.get("params") or {}
                found = self.sessions.get(str(params.get("sessionId")))
                if found is not None:
                    found.put(("update", params.get("update") or {}))
            elif method == "session/request_permission":
                # NexusAI decides on its own tools when the call reaches it (approvals, policy).
                options = (message.get("params") or {}).get("options") or []
                allow = next((o for o in options if o.get("kind") == "allow_once"), None)
                outcome = (
                    {"outcome": "selected", "optionId": allow["optionId"]}
                    if allow
                    else {"outcome": "cancelled"}
                )
                self._write({"id": message.get("id"), "result": {"outcome": outcome}})
            elif "id" in message:
                self._write(
                    {"id": message["id"], "error": {"code": -32601, "message": "not offered"}}
                )
        words = self.last_words()
        with self.lock:
            everyone = [*self.waiting.values(), *self.sessions.values()]
            self.waiting.clear()
        for to in everyone:
            to.put(("gone", words))

    def _read_errors(self) -> None:
        assert self.process.stderr is not None
        for line in self.process.stderr:
            self.said = [*self.said[-40:], line]


_idle: list[_Acp] = []
_idle_lock = threading.Lock()
_swept = False


def _take(ctx: Context) -> _Acp:
    global _swept
    with _idle_lock:
        while _idle:
            acp = _idle.pop()
            if acp.alive():
                return acp
        folder = _folder(ctx)
        if not _swept:
            # Folders left by processes of an earlier run of the backend.
            for old in folder.glob("run-*"):
                shutil.rmtree(old, ignore_errors=True)
            _swept = True
    try:
        return _Acp(folder, ctx.config.gemini_project)
    except FileNotFoundError as error:
        raise ModelNotConfigured(
            "Gemini CLI isn't installed here. Install it, run gemini once to sign in, or set"
            " NEXUSAI_GEMINI_CLI to where it is."
        ) from error


def _give_back(acp: _Acp) -> None:
    with _idle_lock:
        if acp.alive() and len(_idle) < KEEP_WARM:
            _idle.append(acp)
            return
    acp.stop()


def reset() -> None:
    """Stops every process and forgets the model list (tests, or a changed CLI)."""
    global _models
    with _turns_lock:
        held = list(_turns.values())
        _turns.clear()
    for turn in held:
        _end(turn, stop=True)
    with _idle_lock:
        idle = list(_idle)
        _idle.clear()
    for acp in idle:
        acp.stop()
    _models = None


@dataclass
class _Turn:
    """A prompt the CLI is still working on, waiting on tool results."""

    acp: _Acp
    session: str
    tools: mcp_bridge.Turn
    pending: dict[str, mcp_bridge.Call] = field(default_factory=dict)
    held: list[tuple[str, Any]] = field(default_factory=list)
    since: float = 0.0
    ended: bool = False


_turns: dict[str, _Turn] = {}
_turns_lock = threading.Lock()


def _key(request: ModelRequest) -> str:
    if request.thread:
        return request.thread
    first = request.messages[0].text if request.messages else ""
    return hashlib.sha256(f"{request.instructions}\n{first}".encode()).hexdigest()


def _results(request: ModelRequest) -> dict[str, str]:
    """The tool results the request ends with, by call."""
    found: dict[str, str] = {}
    for message in reversed(request.messages):
        if message.role != "tool":
            break
        if message.tool_call_id:
            found[message.tool_call_id] = message.text
    return found


def _transcript(request: ModelRequest) -> str:
    """The conversation as the one message the CLI is sent: a lone message as it is, a longer
    one in sections. Earlier tool calls are told, not written as calls, so they're not copied."""
    if len(request.messages) == 1 and request.messages[0].role == "user":
        return request.messages[0].text
    parts = []
    for message in request.messages:
        if message.role == "tool":
            parts.append(f"## Tool result\n\n{message.text}")
            continue
        text = message.text
        for call in message.tool_calls:
            text += f"\n(used {call.name} with {json.dumps(call.arguments, ensure_ascii=False)})"
        parts.append(f"## {message.role.capitalize()}\n\n{text.strip()}")
    return "The conversation so far:\n\n" + "\n\n".join(parts)


def _error_text(error: Any) -> str:
    if not isinstance(error, dict):
        return str(error)
    data = error.get("data")
    detail = data.get("details") if isinstance(data, dict) else data
    return " ".join(str(part) for part in (error.get("message"), detail) if part)


def _failure(said: str) -> Exception:
    lower = said.lower()
    if any(word in lower for word in QUOTA_WORDS):
        return ModelRateLimited(f"Gemini says the quota is used up for now: {said}", None)
    if any(word in lower for word in SIGN_IN_WORDS):
        return ModelNotConfigured(
            "Gemini CLI isn't signed in. The person signs in with Sign in on Gemini's row in"
            " Settings › Models (/settings?section=models); for a Code Assist licence,"
            f" NEXUSAI_GEMINI_PROJECT names the company's Google Cloud project. ({said})"
        )
    return ModelUnavailable(f"Gemini CLI: {said}")


class GeminiCliProvider:
    name = PREFIX

    def __init__(self, ctx: Context) -> None:
        self.ctx = ctx

    def stream(self, request: ModelRequest) -> Iterator[Chunk]:
        key = _key(request)
        with _turns_lock:
            turn = _turns.pop(key, None)
            stale = [k for k, t in _turns.items() if time.monotonic() - t.since > HOLD_SECONDS]
            ended = [_turns.pop(k) for k in stale]
        for old in ended:
            _end(old, stop=True)
        results = _results(request)
        fresh = turn is not None and time.monotonic() - turn.since < HOLD_SECONDS
        # The CLI's tools are fixed for a prompt: new ones (find_tools) need a new prompt.
        same_tools = turn is not None and turn.tools.tools == list(request.tools)
        if turn is not None and fresh and same_tools and set(turn.pending) <= set(results):
            for call_id in list(turn.pending):
                turn.pending.pop(call_id).answer(results[call_id])
        else:
            if turn is not None:
                _end(turn, stop=True)
            turn = self._start(request)
        finished = False
        try:
            yield from self._follow(key, turn)
            finished = True
        finally:
            # Stopped part way (the person pressed Stop, or the reader failed): free the process.
            if not finished:
                _end(turn, stop=True)

    def _start(self, request: ModelRequest) -> _Turn:
        acp = _take(self.ctx)
        tools = mcp_bridge.open_turn(list(request.tools))
        try:
            # The process is this turn's alone, so its instructions and settings are too.
            acp.system.write_text(request.instructions, "utf-8")
            effort = (
                (request.effort or "").lower() or self.ctx.config.gemini_effort or DEFAULT_EFFORT
            )
            names = [tool.name for tool in request.tools]
            _write_settings(acp.place, _turn_settings(self.ctx, names, effort))
            server = {
                "type": "http",
                "name": "nexusai",
                "url": mcp_bridge.url(),
                "headers": [{"name": "Authorization", "value": f"Bearer {tools.token}"}],
            }
            made = acp.request(
                "session/new", {"cwd": str(acp.place), "mcpServers": [server]}, START_SECONDS
            )
            session = str(made.get("sessionId"))
            if model := request.model.partition("/")[2] or chosen_default(self.ctx):
                acp.request("session/set_model", {"sessionId": session, "modelId": model}, 30)
        except Exception:
            mcp_bridge.close_turn(tools)
            acp.stop()
            raise
        turn = _Turn(acp, session, tools)
        acp.sessions[session] = tools.events
        prompt = [{"type": "text", "text": _transcript(request)}]
        acp.send("session/prompt", {"sessionId": session, "prompt": prompt}, tools.events)
        return turn

    def _follow(self, key: str, turn: _Turn) -> Iterator[Chunk]:
        """What the CLI says, until it finishes or waits on tool calls."""
        while True:
            kind, value = self._next(turn, TIMEOUT_SECONDS)
            if kind == "update":
                content = value.get("content")
                text = str(content.get("text") or "") if isinstance(content, dict) else ""
                if value.get("sessionUpdate") == "agent_message_chunk" and text:
                    yield TextChunk(text)
                # The CLI's own notes on retrying a busy server come as thinking.
                elif (
                    value.get("sessionUpdate") == "agent_thought_chunk"
                    and text
                    and not text.startswith("[Retry")
                ):
                    yield ReasoningChunk(text)
            elif kind == "call":
                calls = [value]
                while True:
                    try:
                        more = self._next(turn, SAME_STEP_SECONDS)
                    except _Quiet:
                        break
                    if more[0] != "call":
                        turn.held.append(more)
                        break
                    calls.append(more[1])
                for call in calls:
                    turn.pending[call.id] = call
                    yield ToolCall(call.id, call.name, call.arguments)
                turn.since = time.monotonic()
                with _turns_lock:
                    _turns[key] = turn
                return
            elif kind == "gone":
                _end(turn, stop=False)
                raise _failure(str(value) or "Gemini CLI stopped.")
            elif kind == "reply":
                _end(turn, stop=False)
                if "error" in value:
                    raise _failure(_error_text(value["error"]))
                result = value.get("result") or {}
                if result.get("stopReason") == "cancelled":
                    raise ModelUnavailable("Gemini CLI stopped this answer.")
                usage = result.get("usage") or {}
                read = int(usage.get("inputTokens") or 0)
                # Thinking is billed as output, and counts toward the allowance like it.
                wrote = int(usage.get("outputTokens") or 0) + int(usage.get("thoughtTokens") or 0)
                if read or wrote:
                    yield Usage(read, wrote)
                return

    def _next(self, turn: _Turn, timeout: float) -> tuple[str, Any]:
        if turn.held:
            return turn.held.pop(0)
        try:
            return turn.tools.events.get(timeout=timeout)
        except queue.Empty:
            if timeout < TIMEOUT_SECONDS:
                raise _Quiet from None
            _end(turn, stop=True)
            raise ModelUnavailable(
                f"Gemini CLI didn't answer in {TIMEOUT_SECONDS} seconds."
            ) from None


def _end(turn: _Turn, stop: bool) -> None:
    """The turn is over: stop the CLI's prompt if it's still going, and free the process."""
    if turn.ended:
        return
    turn.ended = True
    if stop:
        turn.acp.notify("session/cancel", {"sessionId": turn.session})
        for call in turn.pending.values():
            call.answer("Stopped: the conversation moved on.", failed=True)
    turn.acp.sessions.pop(turn.session, None)
    turn.acp.send("session/close", {"sessionId": turn.session}, queue.Queue())
    mcp_bridge.close_turn(turn.tools)
    _give_back(turn.acp)


class _Quiet(Exception):
    """Nothing more came in the moment waited for."""
