"""Stopping the backend stops it, even with a page's live-event stream open.

Seen 2026-12-04: uvicorn waited forever for the never-ending event stream, so a stopped backend
kept running, holding its ports and the Home, and the next start ran beside it.
"""

import os
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def test_a_stop_ends_the_process_with_a_live_stream_open(tmp_path: Path) -> None:
    port = _free_port()
    env = {
        **os.environ,
        "NEXUSAI_APP_DATA": str(tmp_path / "app"),
        "NEXUSAI_HOME": str(tmp_path / "home"),
        "NEXUSAI_SECRETS_TEST_FILE": str(tmp_path / "secrets.json"),
        "NEXUSAI_PORT": str(port),
    }
    server = subprocess.Popen(
        [sys.executable, "-c", "from nexusai.api.main import run; run()"],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                    break
            except OSError:
                time.sleep(0.1)
        token = (tmp_path / "app" / "install-token").read_text(encoding="utf-8").strip()
        stream = urllib.request.urlopen(  # held open, as an open page holds it
            urllib.request.Request(
                f"http://127.0.0.1:{port}/api/events?since=0",
                headers={"x-nexusai-token": token},
            ),
            timeout=30,
        )
        assert stream.status == 200
        server.send_signal(signal.SIGTERM)
        assert server.wait(timeout=20) is not None  # before the fix: never
        stream.close()
    finally:
        if server.poll() is None:
            server.kill()
