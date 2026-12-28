"""The Front desk's own server, on a port of its own with nothing else of the app on it. It listens
while an agent that's on has a setup, on 127.0.0.1 unless one of them allows other machines."""

import errno
import socket
import sys
import threading
import time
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
THIS_COMPUTER = "127.0.0.1"
ANY_MACHINE = "0.0.0.0"  # noqa: S104 - what the person chose
STOP_SECONDS = 1

_lock = threading.Lock()
_running: tuple[uvicorn.Server, threading.Thread, str] | None = None


def address() -> str:
    """This computer's address on its network. Nothing is sent, only the way out is looked up."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as way_out:
        try:
            way_out.connect(("10.255.255.255", 1))
            return str(way_out.getsockname()[0])
        except OSError:
            return socket.gethostname()


def is_open(host: str | None = None) -> bool:
    if _running is None or not _running[1].is_alive():
        return False
    return host is None or _running[2] == host


def _listen(host: str, port: int) -> socket.socket:
    # A Mac lets two programs share a port when one has all addresses and the other only this one.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as other:
        other.settimeout(0.3)
        if other.connect_ex((THIS_COMPUTER, port)) == 0:
            raise OSError(errno.EADDRINUSE, "another program answers there")
    listening = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    # On Windows this would let two programs share the port.
    if sys.platform != "win32":
        listening.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        listening.bind((host, port))
    except OSError:
        listening.close()
        raise
    return listening


def open_up(ctx: Context, door: Door, host: str, wait: float = 0) -> None:
    """Raises OSError when the port is still taken after `wait` seconds."""
    global _running
    with _lock:
        if is_open(host):
            return
        _close()
        until = time.monotonic() + wait
        while True:
            try:
                listening = _listen(host, ctx.config.front_desk_port)
                break
            except OSError:
                if time.monotonic() >= until:
                    raise
                time.sleep(0.2)
        desk = McpOverHttp(
            lambda: Context(bus=ctx.bus, config=ctx.config, trace_id=uuid.uuid4().hex),
            door,
            own_port=True,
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
        _running = (server, thread, host)
        log.info("front_desk_opened", port=ctx.config.front_desk_port, host=host)


def close() -> None:
    with _lock:
        _close()


def _close() -> None:
    global _running
    if _running is None:
        return
    server, thread, _ = _running
    server.should_exit = True
    thread.join(timeout=STOP_SECONDS * 5)
    _running = None
    log.info("front_desk_closed")
