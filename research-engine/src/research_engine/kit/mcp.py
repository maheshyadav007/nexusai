"""The research MCP server: how a session reaches the book.

Tools (each prefixed `research_`):

- `next_task`: pull mode only. Take the next task: its whole brief, with `task` and `token`.
- `read_book`: what the book knows now, for this task, read live.
- one tool per engine source (`research_search_tdocs`, `research_arxiv_search`, ...): checked,
  run and recorded by the engine, so what they fetch may be cited.
- `update_plan`: the task's checklist, whole each time, and optionally a better title.
- `submit`: the result. Checked first: a result with problems is answered with each problem,
  and nothing is kept, so the session fixes it and sends it again.

Design rules, for reliability:

- **Stateless.** Every call carries `task` ("<book>/<task id>") and `token`. Tokens are an HMAC
  of the task with a server secret, so any number of server processes (stdio or HTTP) that
  share the secret and the book's SQLite file can answer any call. No MCP session is used
  (MCP 2026-07-28 removed them).
- **Safe to send twice.** A dropped request is sent again as a new one (MCP 2026-07-28 removed
  stream resumption). So: the same plan twice changes nothing; a submit for a task already
  submitted answers what happened the first time; a write with the same `request_key` within
  this process answers from the first call.
- **Clear errors.** Every refusal says what to do next, in one sentence.

Speaks MCP 2025-11-25 (initialize) and 2026-07-28 (server/discover, resultType).
"""

import hashlib
import hmac
import json
import logging
import os
import secrets
import sys
import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from pydantic import ValidationError

from research_engine.contracts.common import NodeState
from research_engine.contracts.messages import PlanStep, TaskAssignment, TaskResult, ToolSpec
from research_engine.engine import Engine
from research_engine.errors import EngineError
from research_engine.parse import explain

log = logging.getLogger("research_engine.kit")

VERSIONS = ("2026-07-28", "2025-11-25", "2025-06-18", "2025-03-26")
"""Protocol versions this server answers, newest first."""
PREFIX = "research_"
SERVER = {"name": "research-engine", "version": "0.2.0"}
CACHE_MS = 300_000
"""How long a client may keep the tool list (it changes only when the engine's tools do)."""

_TASK = {"type": "string", "description": 'The task you were given, as "<book>/<task id>".'}
_TOKEN = {"type": "string", "description": "The token you were given with the task."}
_KEY = {
    "type": "string",
    "description": "Optional. Any string unique to this write; sending it again repeats nothing.",
}


@dataclass(frozen=True)
class KitEvent:
    """Something a session did through the server. The orchestrator listens to these."""

    kind: str
    """task_taken, plan_updated, submitted, refused"""
    root_id: str
    task_id: str
    detail: dict[str, Any] = field(default_factory=dict)


class ToolError(Exception):
    """A refusal the session can act on. Its message is shown as the tool result."""


class ResearchMcp:
    def __init__(
        self,
        engine: Engine,
        *,
        secret: bytes | None = None,
        pull: bool = False,
        books: Iterable[str] | None = None,
        submit_attempts: int = 3,
        prefix: str = PREFIX,
    ) -> None:
        """`secret`: shared by every server process of one deployment (env
        RESEARCH_KIT_SECRET); random if not given, which suits one process.
        `pull`: offer `research_next_task`, so any session can take work (no adapter).
        `books`: the books `next_task` takes work from (default: all in the store).
        `submit_attempts`: results refused before one is kept as it is."""
        self.engine = engine
        self.prefix = prefix
        """Tool names start with this. Set it to what sessions will see (NexusAI adds its own
        "mcp_research_" to a server's tools, so its server uses "")."""
        engine.tool_prefix = None if prefix == PREFIX else prefix
        env = os.environ.get("RESEARCH_KIT_SECRET")
        self.secret = secret or (env.encode() if env else secrets.token_bytes(32))
        self.pull = pull
        self.books = list(books) if books is not None else None
        self.submit_attempts = submit_attempts
        self.listeners: list[Callable[[KitEvent], None]] = []
        self._seen: OrderedDict[tuple[str, str], str] = OrderedDict()
        self._refusals: dict[str, int] = {}
        self._lock = threading.Lock()

    # ---- tokens -----------------------------------------------------------------------------

    def token(self, root_id: str, task_id: str) -> str:
        msg = f"{root_id}/{task_id}".encode()
        return hmac.new(self.secret, msg, hashlib.sha256).hexdigest()[:32]

    def _task(self, args: dict[str, Any]) -> tuple[str, str]:
        task, token = args.get("task"), args.get("token")
        if not isinstance(task, str) or "/" not in task:
            raise ToolError('Give task as "<book>/<task id>", exactly as you were given it.')
        root_id, task_id = task.split("/", 1)
        if not isinstance(token, str) or not hmac.compare_digest(
            token, self.token(root_id, task_id)
        ):
            raise ToolError("This task and token don't match. Use the pair you were given.")
        return root_id, task_id

    # ---- tools ------------------------------------------------------------------------------

    def tools(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        if self.pull:
            out.append(
                {
                    "name": f"{self.prefix}next_task",
                    "description": "Take the next research task. Returns its whole brief, with "
                    "the task and token to give on every research_ call. Do it, submit it, then "
                    "take the next. Nothing to do: it says when to come back.",
                    "inputSchema": {
                        "type": "object",
                        "properties": {
                            "book": {"type": "string", "description": "Optional: one book."},
                            "session": {
                                "type": "string",
                                "description": "Optional: your session's id, for the trace.",
                            },
                        },
                    },
                }
            )
        out += [
            {
                "name": f"{self.prefix}read_book",
                "description": "What the book knows now, for your task: findings, what others "
                "are working on, what was searched and read, and your steps left.",
                "inputSchema": _schema({}, []),
            },
            {
                "name": f"{self.prefix}update_plan",
                "description": "Send your whole checklist (it replaces the last): one step "
                "in_progress, a short note on what each finished step found. Optionally a "
                "better title for this session.",
                "inputSchema": _schema(
                    {
                        "steps": {
                            "type": "array",
                            "items": PlanStep.model_json_schema(),
                            "maxItems": 12,
                        },
                        "title": {"type": "string", "maxLength": 80},
                        "request_key": _KEY,
                    },
                    ["steps"],
                ),
            },
            {
                "name": f"{self.prefix}submit",
                "description": "Send your result. If it has problems, each is named and nothing "
                "is kept: fix them and submit again.",
                "inputSchema": _schema(
                    {
                        "result": {"type": "object", "description": "The report, as shown."},
                        "request_key": _KEY,
                    },
                    ["result"],
                ),
            },
        ]
        for t in self._engine_tools():
            props = dict(t.input_schema.get("properties", {}))
            out.append(
                {
                    "name": f"{self.prefix}{t.name}",
                    "description": t.description,
                    "inputSchema": _schema(
                        {**props, "request_key": _KEY}, list(t.input_schema.get("required", []))
                    ),
                }
            )
        return out

    def _engine_tools(self) -> list[ToolSpec]:
        return self.engine.tools.list() if self.engine.tools else []

    def call(self, name: str, args: dict[str, Any]) -> tuple[str, bool]:
        """Run one tool. Returns (text, is_error). Never raises for the session's mistakes."""
        started = time.monotonic()
        task = args.get("task") if isinstance(args.get("task"), str) else None
        try:
            text = self._call(name, args)
            ok = True
        except ToolError as e:
            text, ok = str(e), False
        except EngineError as e:
            text, ok = _engine_error(str(e)), False
        except ValidationError as e:
            text, ok = f"Your arguments don't fit: {explain(e)}", False
        log.info(
            "research tool %s",
            name,
            extra={
                "tool": name,
                "task": task,
                "ok": ok,
                "ms": round((time.monotonic() - started) * 1000),
                "error": None if ok else text[:300],
            },
        )
        return text, not ok

    def _call(self, name: str, args: dict[str, Any]) -> str:
        if not name.startswith(self.prefix):
            raise ToolError(f"Unknown tool {name!r}.")
        short = name[len(self.prefix) :]
        if short == "next_task":
            if not self.pull:
                raise ToolError("Tasks are handed out by the orchestrator here, not taken.")
            return self._next_task(args)
        root_id, task_id = self._task(args)
        key = args.get("request_key")
        if isinstance(key, str) and key:
            with self._lock:
                if (task_id, key) in self._seen:
                    return self._seen[(task_id, key)]
        if short == "read_book":
            text = self.engine.read_book(root_id, task_id)
        elif short == "update_plan":
            text = self._update_plan(root_id, task_id, args)
        elif short == "submit":
            text = self._submit(root_id, task_id, args)
        elif short in {t.name for t in self._engine_tools()}:
            tool_args = {k: v for k, v in args.items() if k not in ("task", "token", "request_key")}
            r = self.engine.call_tool(root_id, task_id, short, tool_args)
            if not r.ok:
                raise ToolError(f"{r.error}")
            ids = f"\n[read, you may cite: {', '.join(r.source_ids)}]" if r.source_ids else ""
            if r.listed_ids:
                ids += f"\n[listed only, not citable until read: {', '.join(r.listed_ids)}]"
            text = r.content + ids
        else:
            known = ", ".join(t["name"] for t in self.tools())
            raise ToolError(f"Unknown tool {name!r}. Tools: {known}.")
        if isinstance(key, str) and key:
            with self._lock:
                self._seen[(task_id, key)] = text
                while len(self._seen) > 2000:
                    self._seen.popitem(last=False)
        return text

    def _emit(self, kind: str, root_id: str, task_id: str, **detail: Any) -> None:
        for listen in list(self.listeners):
            try:
                listen(KitEvent(kind, root_id, task_id, detail))
            except Exception:  # a broken listener never breaks a session's call
                log.exception("kit listener failed")

    def _update_plan(self, root_id: str, task_id: str, args: dict[str, Any]) -> str:
        raw = args.get("steps")
        if not isinstance(raw, list):
            raise ToolError('steps must be a list of {"content": "...", "status": "pending"}.')
        steps = [PlanStep.model_validate(s) for s in raw]
        title = args.get("title")
        if title is not None and (not isinstance(title, str) or not 0 < len(title) <= 80):
            raise ToolError("title must be a short name, at most 80 characters.")
        kept = self.engine.update_plan(root_id, task_id, steps, title)
        self._emit("plan_updated", root_id, task_id, steps=kept, title=title)
        done = sum(1 for s in kept if s.status == "completed")
        return f"Plan kept: {done} of {len(kept)} steps done."

    def _submit(self, root_id: str, task_id: str, args: dict[str, Any]) -> str:
        raw = args.get("result")
        if isinstance(raw, str):
            try:
                raw = json.loads(raw)
            except json.JSONDecodeError as e:
                raise ToolError(f"result is not valid JSON: {e.msg}.") from e
        if not isinstance(raw, dict):
            raise ToolError("result must be an object, shaped as shown in your task.")
        raw = {**raw, "task_id": task_id}
        st = self.engine.book(root_id).state
        a = st.tasks.get(task_id)
        resent = a is not None and task_id in st.results  # the first one was kept
        if a is not None and resent and st.nodes[a.node_id].state is not NodeState.running:
            n = st.nodes[a.node_id]
            return f"Already received. {n.state.value}: {n.last_reason}"
        result = TaskResult.model_validate(raw)
        problems = self.engine.check_result(root_id, result)
        if problems:
            with self._lock:
                tries = self._refusals[task_id] = self._refusals.get(task_id, 0) + 1
            if tries < self.submit_attempts:
                self.engine.record_refusal(root_id, task_id, problems)
                self._emit("refused", root_id, task_id, problems=problems)
                raise ToolError(
                    "Not kept yet. Fix these and submit again:\n- " + "\n- ".join(problems)
                )
        out = self.engine.submit_result(root_id, result)
        self._emit(
            "submitted",
            root_id,
            task_id,
            state=out.state.value,
            reason=out.reason,
            score=out.score,
            findings=out.findings,
            admitted=out.admitted,
        )
        return f"{out.reason} Thank you: this task is done. Stop here."

    def _next_task(self, args: dict[str, Any]) -> str:
        want = args.get("book")
        books = (
            [want] if isinstance(want, str) and want else (self.books or self.engine.store.roots())
        )
        session = args.get("session") if isinstance(args.get("session"), str) else None
        for root_id in books:
            st = self.engine.book(root_id).state
            if st.open_run is None:
                continue  # no cycle running in this book
            a = self.engine.next_task(
                root_id, reason="taken by a session", session=session, open_run=False
            )
            if a is not None:
                self._emit("task_taken", root_id, a.task_id, session=session)
                return brief(a, root_id, self.token(root_id, a.task_id))
        paused = [
            f"{r} until {self.engine.book(r).state.paused.until or 'resumed'}"  # type: ignore[union-attr]
            for r in books
            if self.engine.book(r).state.paused is not None
        ]
        if paused:
            return "Nothing to do now: paused (" + "; ".join(paused) + ")."
        return "Nothing to do now. Every ready task is taken or the cycle is over."

    # ---- protocol ---------------------------------------------------------------------------

    def handle(self, msg: dict[str, Any]) -> dict[str, Any] | None:
        """Answer one JSON-RPC message. None for a notification."""
        mid, method = msg.get("id"), msg.get("method")
        params = msg.get("params") or {}
        if mid is None:
            return None
        meta = params.get("_meta") or {}
        # server/discover exists only from 2026-07-28 on, so it is always answered that way.
        stateless = (
            meta.get("io.modelcontextprotocol/protocolVersion") == VERSIONS[0]
            or method == "server/discover"
        )

        def ok(result: dict[str, Any], cacheable: bool = False) -> dict[str, Any]:
            if stateless:
                result = {"resultType": "complete", **result}
                if cacheable:  # 2026-07-28: list and discover results say how long they keep
                    result = {"ttlMs": CACHE_MS, "cacheScope": "private", **result}
            return {"jsonrpc": "2.0", "id": mid, "result": result}

        if method == "initialize":
            asked = params.get("protocolVersion")
            v = asked if asked in VERSIONS else VERSIONS[1]
            return ok(
                {
                    "protocolVersion": v,
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": SERVER,
                    "instructions": "Research tools. Give task and token on every call.",
                }
            )
        if method == "server/discover":
            return ok(
                {
                    "supportedVersions": list(VERSIONS),
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": SERVER,
                },
                cacheable=True,
            )
        if method == "ping":
            return ok({})
        if method == "tools/list":
            return ok({"tools": self.tools()}, cacheable=True)
        if method == "tools/call":
            text, is_error = self.call(str(params.get("name", "")), params.get("arguments") or {})
            return ok({"content": [{"type": "text", "text": text}], "isError": is_error})
        return {
            "jsonrpc": "2.0",
            "id": mid,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }

    # ---- transports -------------------------------------------------------------------------

    def serve_stdio(self, stdin: Any = None, stdout: Any = None) -> None:
        """One JSON-RPC message a line, until stdin closes. Logs go to stderr."""
        inp, out = stdin or sys.stdin, stdout or sys.stdout
        for raw in inp:
            raw = raw.strip()
            if not raw:
                continue
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                reply: dict[str, Any] | None = {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32700, "message": "Parse error"},
                }
            else:
                reply = self.handle(msg) if isinstance(msg, dict) else None
            if reply is not None:
                out.write(json.dumps(reply, ensure_ascii=False) + "\n")
                out.flush()

    def serve_http(self, port: int, host: str = "127.0.0.1") -> ThreadingHTTPServer:
        """Streamable HTTP, answering with plain JSON. Local only: Host and Origin checked."""
        mcp = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a: Any) -> None:
                pass

            def do_POST(self) -> None:  # noqa: N802
                if not _local(self.headers.get("Host"), self.headers.get("Origin")):
                    self.send_error(403, "Only local callers")
                    return
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                try:
                    msg = json.loads(body)
                except json.JSONDecodeError:
                    self.send_error(400, "Parse error")
                    return
                reply = mcp.handle(msg) if isinstance(msg, dict) else None
                if reply is None:
                    self.send_response(202)
                    self.end_headers()
                    return
                data = json.dumps(reply, ensure_ascii=False).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self) -> None:  # noqa: N802
                self.send_error(405, "POST JSON-RPC messages")

        httpd = ThreadingHTTPServer((host, port), Handler)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        return httpd

    def asgi_app(self) -> Callable[..., Any]:
        """An ASGI app to mount in a web framework (FastAPI, Starlette) at e.g. /mcp/research.
        The host app's own security applies; calls run in a worker thread."""
        import asyncio

        mcp = self

        async def app(scope: dict[str, Any], receive: Any, send: Any) -> None:
            if scope["type"] != "http":
                return
            if scope["method"] != "POST":
                await send({"type": "http.response.start", "status": 405, "headers": []})
                await send({"type": "http.response.body", "body": b""})
                return
            body = b""
            while True:
                m = await receive()
                body += m.get("body", b"")
                if not m.get("more_body"):
                    break
            try:
                msg = json.loads(body)
            except json.JSONDecodeError:
                msg = None
            reply = await asyncio.to_thread(mcp.handle, msg) if isinstance(msg, dict) else None
            status = 202 if reply is None else 200
            data = b"" if reply is None else json.dumps(reply, ensure_ascii=False).encode()
            await send(
                {
                    "type": "http.response.start",
                    "status": status,
                    "headers": [(b"content-type", b"application/json")],
                }
            )
            await send({"type": "http.response.body", "body": data})

        return app


def brief(a: TaskAssignment, root_id: str, token: str) -> str:
    """The first message of a session: the task's prompt, then its handle and token."""
    return (
        a.prompt
        + f"\n## Your task handle\ntask: {root_id}/{a.task_id}\ntoken: {token}\n"
        + "Give both with every research_ call.\n"
    )


def _schema(props: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {"task": _TASK, "token": _TOKEN, **props},
        "required": ["task", "token", *required],
    }


def _engine_error(msg: str) -> str:
    if "is over" in msg or "was replaced" in msg:
        return f"This task is over ({msg}). Stop working on it."
    if msg.startswith("unknown task"):
        return "No such task in this book. Use the task you were given."
    return msg[:1:].upper() + msg[1:]


def _local(host: str | None, origin: str | None) -> bool:
    ok = ("127.0.0.1", "localhost", "[::1]")
    h = (
        (host or "").rsplit(":", 1)[0]
        if host and not host.startswith("[")
        else (host or "").split("]")[0] + "]"
    )
    if h not in ok:
        return False
    if origin:
        o = origin.split("://", 1)[-1].rsplit(":", 1)[0]
        return o in ok
    return True
