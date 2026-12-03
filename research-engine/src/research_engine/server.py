"""The read side over HTTP, plus live updates over SSE. Standard library only.

    GET  /                               the viewer
    GET  /docs                           the docs
    GET  /api/books                      shelf cards
    GET  /api/books/{id}?at=SEQ          the canvas as it was after entry SEQ (default: now)
    GET  /api/books/{id}/pages           the book, page by page
    GET  /api/books/{id}/story           the book as research: thesis, directions, findings
    GET  /api/books/{id}/nodes/{node}    one node: task, exact prompt, replies, tool calls
    GET  /api/events                     SSE: one message per new ledger entry
    POST /api/books/{id}/run             Run now (needs an engine with a model)

Binds to 127.0.0.1 only. Nothing polls: the viewer reloads data when an event arrives.
"""

import json
import queue
import re
import threading
from collections.abc import Callable
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from typing import Any
from urllib.parse import parse_qs, urlparse

from research_engine.contracts.events import LedgerEntry
from research_engine.engine import Engine
from research_engine.views import canvas, node_detail, pages, shelf_card, story

FONT_FILE = re.compile(r"[A-Za-z0-9_-]+\.(css|woff2)")
"""Only plain names from the bundled fonts folder; no paths."""
FONT_TYPES = {"css": "text/css; charset=utf-8", "woff2": "font/woff2"}


class Hub:
    """Fans each new entry out to every open SSE stream."""

    def __init__(self) -> None:
        self._clients: list[queue.Queue[str]] = []
        self._lock = threading.Lock()

    def publish(self, entry: LedgerEntry) -> None:
        msg = json.dumps({"root_id": entry.root_id, "seq": entry.seq, "kind": entry.event.kind})
        with self._lock:
            for q in self._clients:
                q.put(msg)

    def join(self) -> "queue.Queue[str]":
        q: queue.Queue[str] = queue.Queue()
        with self._lock:
            self._clients.append(q)
        return q

    def leave(self, q: "queue.Queue[str]") -> None:
        with self._lock:
            if q in self._clients:
                self._clients.remove(q)


def make_handler(
    engine: Engine, hub: Hub, on_run: Callable[[str], None] | None = None
) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        server_version = "research-engine"

        def _local(self) -> bool:
            """Only this machine's own pages: the Host must be this server (no DNS
            rebinding), and a browser's Origin, when sent, must be too (no other site)."""
            port = self.server.server_address[1]  # type: ignore[index]
            mine = {f"127.0.0.1:{port}", f"localhost:{port}"}
            origin = self.headers.get("Origin")
            if self.headers.get("Host") not in mine:
                return False
            return origin is None or origin.split("://", 1)[-1] in mine

        def log_message(self, format: str, *args: Any) -> None:  # quiet
            return

        def _json(self, data: Any, status: int = 200) -> None:
            body = json.dumps(data, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _error(self, status: int, message: str) -> None:
            self._json({"error": message}, status)

        def _entries(self, root_id: str) -> list[LedgerEntry] | None:
            entries = engine.store.read(root_id)
            if not entries:
                self._error(HTTPStatus.NOT_FOUND, f"no book {root_id!r}")
                return None
            return entries

        def do_GET(self) -> None:  # noqa: N802
            if not self._local():
                return self._error(HTTPStatus.FORBIDDEN, "only this computer's own pages")
            url = urlparse(self.path)
            parts = [p for p in url.path.split("/") if p]
            q = parse_qs(url.query)
            page = {(): "index.html", ("index.html",): "index.html", ("docs",): "docs.html"}
            if tuple(parts) in page:
                name = page[tuple(parts)]
                html = resources.files("research_engine").joinpath(f"viewer/{name}").read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(html)))
                self.end_headers()
                self.wfile.write(html)
                return
            if len(parts) == 2 and parts[0] == "fonts" and FONT_FILE.fullmatch(parts[1]):
                f = resources.files("research_engine").joinpath(f"viewer/fonts/{parts[1]}")
                if not f.is_file():
                    return self._error(HTTPStatus.NOT_FOUND, "not found")
                body = f.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", FONT_TYPES[parts[1].rsplit(".", 1)[1]])
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "max-age=86400")
                self.end_headers()
                self.wfile.write(body)
                return
            if parts[:1] != ["api"]:
                return self._error(HTTPStatus.NOT_FOUND, "not found")
            if parts == ["api", "events"]:
                return self._events()
            if parts == ["api", "books"]:
                cards = [shelf_card(engine.store.read(r), engine.cfg) for r in engine.store.roots()]
                return self._json(cards)
            if len(parts) >= 3 and parts[1] == "books":
                entries = self._entries(parts[2])
                if entries is None:
                    return
                try:
                    if len(parts) == 3:
                        at = int(q["at"][0]) if "at" in q else None
                        return self._json(canvas(entries, engine.cfg, at))
                    if parts[3:] == ["pages"]:
                        return self._json(pages(entries))
                    if parts[3:] == ["story"]:
                        return self._json(story(entries, engine.cfg))
                    if len(parts) == 5 and parts[3] == "nodes":
                        return self._json(node_detail(entries, engine.cfg, parts[4]))
                except (ValueError, KeyError) as e:
                    return self._error(HTTPStatus.BAD_REQUEST, str(e))
            return self._error(HTTPStatus.NOT_FOUND, "not found")

        def do_POST(self) -> None:  # noqa: N802
            if not self._local():
                return self._error(HTTPStatus.FORBIDDEN, "only this computer's own pages")
            parts = [p for p in urlparse(self.path).path.split("/") if p]
            if len(parts) == 4 and parts[:2] == ["api", "books"] and parts[3] == "run":
                if engine.model is None:
                    return self._error(HTTPStatus.CONFLICT, "this engine has no model to run with")
                root_id = parts[2]
                if on_run is not None:
                    on_run(root_id)
                else:
                    threading.Thread(
                        target=engine.tick,
                        args=(root_id, "run now, asked in the viewer"),
                        daemon=True,
                    ).start()
                return self._json({"started": True}, HTTPStatus.ACCEPTED)
            return self._error(HTTPStatus.NOT_FOUND, "not found")

        def _events(self) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            q = hub.join()
            try:
                self.wfile.write(b": connected\n\n")
                self.wfile.flush()
                while True:
                    try:
                        msg = q.get(timeout=20)
                        self.wfile.write(f"data: {msg}\n\n".encode())
                    except queue.Empty:  # a keep-alive comment so proxies don't close it
                        self.wfile.write(b": keep-alive\n\n")
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                pass
            finally:
                hub.leave(q)

    return Handler


def serve(
    engine: Engine, port: int = 4200, on_run: Callable[[str], None] | None = None
) -> ThreadingHTTPServer:
    """Start serving in a background thread and return the server (call .shutdown() to stop).
    `on_run`: what Run now does; by default a tick in a new thread. A harness passes its own
    to keep one run per book or to run it its own way."""
    hub = Hub()
    engine.listeners.append(hub.publish)
    httpd = ThreadingHTTPServer(("127.0.0.1", port), make_handler(engine, hub, on_run))
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd
