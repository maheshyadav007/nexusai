"""The Front desk's own server for other machines. The app itself stays on 127.0.0.1: this one
listens only while a connection allows other machines, and has only the Front desk on it."""

import socket
import sys
import threading
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
import uvicorn
from starlette.applications import Starlette
from starlette.routing import Route

from nexusai.kernel.module import Context
from nexusai.modules.mcp_server.http import Door, McpOverHttp
from nexusai.modules.mcp_server.setup import HTTP_PATH

log = structlog.get_logger()
# Beside the app's own port, so each app on a computer has one of its own and a setup keeps working.
PORT_STEP = 100
STOP_SECONDS = 1

_lock = threading.Lock()
_running: tuple[uvicorn.Server, threading.Thread] | None = None


def port(ctx: Context) -> int:
    return ctx.config.port + PORT_STEP


def address() -> str:
    """This computer's address on its network. Nothing is sent, only the way out is looked up."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as way_out:
        try:
            way_out.connect(("10.255.255.255", 1))
            return str(way_out.getsockname()[0])
        except OSError:
            return socket.gethostname()


def is_open() -> bool:
    return _running is not None and _running[1].is_alive()


def open_up(ctx: Context, door: Door) -> None:
    """Raises OSError when the port is taken."""
    global _running
    with _lock:
        if is_open():
            return
        listening = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        # On Windows this would let two programs share the port.
        if sys.platform != "win32":
            listening.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            listening.bind(("0.0.0.0", port(ctx)))  # noqa: S104 - what the person chose
        except OSError:
            listening.close()
            raise
        desk = McpOverHttp(
            lambda: Context(bus=ctx.bus, config=ctx.config, trace_id=uuid.uuid4().hex),
            door,
            network=True,
        )

        @asynccontextmanager
        async def lifespan(_: Starlette) -> AsyncIterator[None]:
            async with desk.running():
                yield

        app = Starlette(routes=[Route(HTTP_PATH, desk, methods=["POST"])], lifespan=lifespan)
        server = uvicorn.Server(
            uvicorn.Config(
                app, log_config=None, access_log=False, timeout_graceful_shutdown=STOP_SECONDS
            )
        )

        def serve() -> None:
            with listening:
                server.run(sockets=[listening])

        thread = threading.Thread(target=serve, daemon=True, name="front-desk")
        thread.start()
        _running = (server, thread)
        log.info("front_desk_opened", port=port(ctx))


def close() -> None:
    global _running
    with _lock:
        if _running is None:
            return
        server, thread = _running
        server.should_exit = True
        thread.join(timeout=STOP_SECONDS * 5)
        _running = None
        log.info("front_desk_closed")
