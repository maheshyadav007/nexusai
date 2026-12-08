"""NexusAI's tools as an MCP server, for a CLI model provider that calls tools only through MCP.

It runs inside the backend, on 127.0.0.1, so a CLI reaches it with no extra process. Each model turn
gets its own token, and only the tools that turn offers. A tool call isn't run here: it's handed to
the turn (`Turn.events`), which gives it to the runtime like any model's tool call, through the one
door for tools (permissions, approvals). The CLI's request waits until the runtime's result comes
back with `Call.answer`. Streamable HTTP, answered as plain JSON.
"""

import json
import queue
import secrets
import threading
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from nexusai.modules.agent.providers import ToolSpec

# Longer than the CLI waits on a call (10 minutes).
CALL_WAIT_SECONDS = 15 * 60


@dataclass
class Call:
    id: str
    name: str
    arguments: dict[str, Any]
    _result: queue.Queue[tuple[str, bool]] = field(default_factory=lambda: queue.Queue(1))

    def answer(self, text: str, failed: bool = False) -> None:
        self._result.put((text, failed))


@dataclass
class Turn:
    """One model turn's tools, and where its tool calls go."""

    tools: list[ToolSpec]
    events: queue.Queue[tuple[str, Any]] = field(default_factory=queue.Queue)
    token: str = field(default_factory=lambda: secrets.token_urlsafe(32))


_turns: dict[str, Turn] = {}
_lock = threading.Lock()
_server: ThreadingHTTPServer | None = None


def url() -> str:
    global _server
    with _lock:
        if _server is None:
            _server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
            _server.daemon_threads = True
            threading.Thread(target=_server.serve_forever, daemon=True).start()
        return f"http://127.0.0.1:{_server.server_address[1]}/mcp"


def open_turn(tools: list[ToolSpec]) -> Turn:
    turn = Turn(tools)
    with _lock:
        _turns[turn.token] = turn
    return turn


def close_turn(turn: Turn) -> None:
    with _lock:
        _turns.pop(turn.token, None)


def _listing(turn: Turn) -> dict[str, Any]:
    return {
        "tools": [
            {
                "name": tool.name,
                "description": tool.description,
                "inputSchema": tool.parameters or {"type": "object", "properties": {}},
            }
            for tool in turn.tools
        ]
    }


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_: Any) -> None:
        pass

    def do_GET(self) -> None:  # noqa: N802 - no server-sent stream of its own
        self._send(405, b"")

    def do_DELETE(self) -> None:  # noqa: N802
        self._send(200, b"")

    def do_POST(self) -> None:  # noqa: N802
        token = self.headers.get("Authorization", "").removeprefix("Bearer ")
        with _lock:
            turn = _turns.get(token)
        if turn is None:
            return self._send(401, b"")
        try:
            message = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
        except ValueError:
            return self._send(400, b"")
        if not isinstance(message, dict) or "id" not in message:
            return self._send(202, b"")  # a notification
        method, params = message.get("method"), message.get("params") or {}
        if method == "initialize":
            result: dict[str, Any] = {
                "protocolVersion": params.get("protocolVersion", "2025-06-18"),
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "nexusai", "version": "1"},
            }
        elif method == "tools/list":
            result = _listing(turn)
        elif method == "tools/call":
            return self._call(turn, message["id"], params)
        elif method == "ping":
            result = {}
        else:
            return self._json(
                {"jsonrpc": "2.0", "id": message["id"], "error": {"code": -32601, "message": "?"}}
            )
        self._json({"jsonrpc": "2.0", "id": message["id"], "result": result})

    def _call(self, turn: Turn, request_id: Any, params: dict[str, Any]) -> None:
        arguments = params.get("arguments")
        call = Call(
            f"gemini-{secrets.token_hex(6)}",
            str(params.get("name", "")),
            arguments if isinstance(arguments, dict) else {},
        )
        turn.events.put(("call", call))
        try:
            text, failed = call._result.get(timeout=CALL_WAIT_SECONDS)
        except queue.Empty:
            text, failed = "No result came back in time.", True
        self._json(
            {
                "jsonrpc": "2.0",
                "id": request_id,
                "result": {"content": [{"type": "text", "text": text}], "isError": failed},
            }
        )

    def _json(self, value: dict[str, Any]) -> None:
        body = json.dumps(value).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send(self, status: int, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
