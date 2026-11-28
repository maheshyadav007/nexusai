"""Mail's part of exporting the person's data: one .eml file per message, by folder, from the
original bytes kept for each message. Runs in a thread of its own, since a big mailbox would hold
up every event if it ran on the bus, and says how far it got as it goes."""

import re
import threading
import time
import zlib
from dataclasses import dataclass
from pathlib import Path

from nexusai.kernel.module import Context

# How often progress is told, so a big export isn't a flood of events.
NOTICE_SECONDS = 2.0
BATCH = 500


@dataclass
class Progress:
    done: int = 0
    total: int = 0
    running: bool = False


progress = Progress()
_lock = threading.Lock()


def _safe(name: str) -> str:
    """A folder or file name that works on every system."""
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .") or "mail"


def start(ctx: Context, folder: Path) -> None:
    with _lock:
        if progress.running:
            return
        progress.running = True
    threading.Thread(target=_run, args=(ctx, folder), daemon=True, name="mail-export").start()


def _run(ctx: Context, folder: Path) -> None:
    db = ctx.bus.db
    try:
        progress.done = 0
        progress.total = int(db.fetch_all("SELECT COUNT(*) AS n FROM message_raw")[0]["n"])
        last = 0.0
        after = 0
        while True:
            rows = db.fetch_all(
                "SELECT r.message, r.data, m.folder FROM message_raw r JOIN messages m"
                " ON m.id = r.message WHERE r.message > ? ORDER BY r.message LIMIT ?",
                (after, BATCH),
            )
            if not rows:
                break
            for row in rows:
                place = folder / "mail" / _safe(row["folder"])
                place.mkdir(parents=True, exist_ok=True)
                # Kept compressed; written out as the message itself.
                (place / f"{row['message']}.eml").write_bytes(zlib.decompress(row["data"]))
                after = row["message"]
                progress.done += 1
            if time.monotonic() - last >= NOTICE_SECONDS:
                last = time.monotonic()
                _tell(ctx, "data.exportProgress", {"part": "mail", "done": progress.done})
        _tell(ctx, "data.exported", {"part": "mail", "count": progress.done})
    finally:
        progress.running = False


def _tell(ctx: Context, kind: str, payload: dict[str, object]) -> None:
    with ctx.bus.unit_of_work() as work:
        work.emit(kind, payload, source="mail", trace_id=ctx.trace_id)
