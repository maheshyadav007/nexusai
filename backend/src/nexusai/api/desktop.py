"""Packaged desktop entry point; the ordinary web server has no desktop control routes."""

import asyncio
import os
import secrets
import sys
import threading
from typing import Any

import uvicorn
from starlette.responses import JSONResponse

from nexusai.api.app import create_app
from nexusai.api.main import KEEP_ALIVE_SECONDS, _speak_utf8
from nexusai.kernel.config import load_config


class DesktopControl:
    """Refuse a restart while work is active, unless the person chose to stop it, then stop
    accepting new UI requests.

    Uvicorn drains HTTP work and the existing app lifespan closes workers and databases. Work that
    was stopped this way resumes on the next start: imports stay marked running and carry on from
    their saved position, and chats that were running are picked up again.
    The supervisor waits for a clean process exit; it never force-kills an update into place.
    """

    def __init__(self, app: Any, token: str) -> None:
        self.app = app
        self.token = token
        self.active = 0
        self.draining = False
        self.server: uvicorn.Server | None = None
        self._prepare_lock = asyncio.Lock()

    def busy(self) -> dict[str, Any] | None:
        """What's still working, so the desktop can name it when it asks to stop it."""
        work: dict[str, Any] = {"requests": self.active, "imports": [], "chats": 0}
        bus = getattr(self.app.state, "bus", None)
        if bus is not None:
            work["imports"] = [
                row["name"]
                for row in bus.db.fetch_all(
                    "SELECT name FROM pst_imports WHERE status IN ('running', 'queued') ORDER BY id"
                )
            ]
            work["chats"] = bus.db.fetch_all(
                "SELECT COUNT(*) AS n FROM agent_sessions WHERE status IN ('running', 'queued')"
            )[0]["n"]
        return work if work["requests"] or work["imports"] or work["chats"] else None

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        if scope["path"] == "/__desktop__/prepare-exit":
            headers = dict(scope["headers"])
            supplied = headers.get(b"x-nexusai-desktop", b"").decode("latin-1")
            if scope["method"] != "POST" or not secrets.compare_digest(supplied, self.token):
                await JSONResponse({"error": "Not found"}, status_code=404)(scope, receive, send)
                return
            async with self._prepare_lock:
                committed = False
                self.draining = True
                try:
                    if self.server is None:
                        await JSONResponse({"error": "Exit control is not ready"}, status_code=503)(
                            scope, receive, send
                        )
                        return
                    # The person said to stop what's running (or the computer is shutting down).
                    stop_work = b"stop_work=1" in scope.get("query_string", b"").split(b"&")
                    working = None if stop_work else await asyncio.to_thread(self.busy)
                    if not self.server.should_exit and working:
                        await JSONResponse({"busy": True, **working}, status_code=409)(
                            scope, receive, send
                        )
                        return
                    await JSONResponse({"stopping": True})(scope, receive, send)
                    self.server.should_exit = True
                    committed = True
                finally:
                    # A failed check or disconnected control request must not lock out the UI.
                    if not committed and not (self.server and self.server.should_exit):
                        self.draining = False
            return
        if self.draining:
            await JSONResponse({"error": "App is closing"}, status_code=503)(scope, receive, send)
            return
        tracked = scope["method"] not in {"GET", "HEAD", "OPTIONS"}
        if tracked:
            self.active += 1
        try:
            await self.app(scope, receive, send)
        finally:
            if tracked:
                self.active -= 1


def run() -> None:
    _speak_utf8()
    token = os.environ.pop("NEXUSAI_DESKTOP_CONTROL_TOKEN")
    config = load_config()
    controlled = DesktopControl(create_app(config), token)
    server = uvicorn.Server(
        uvicorn.Config(
            controlled,
            host=config.host,
            port=config.port,
            log_config=None,
            timeout_keep_alive=KEEP_ALIVE_SECONDS,
        )
    )
    controlled.server = server

    def parent_watch() -> None:
        # Closing the supervisor closes this pipe. This also handles a crashed Electron main.
        # No forced timeout: active HTTP work and lifespan shutdown must finish safely.
        sys.stdin.read()
        server.should_exit = True

    threading.Thread(target=parent_watch, daemon=True, name="desktop-parent").start()
    server.run()


if __name__ == "__main__":
    run()
