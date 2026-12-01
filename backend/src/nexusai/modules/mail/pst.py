"""Brings PST archives in the background, with pause and resume. No model ever reads them."""

import json
import subprocess
import tempfile
import threading
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import IO

import structlog

from nexusai.kernel.database import Migration
from nexusai.kernel.module import Context
from nexusai.modules.mail import accounts, store
from nexusai.modules.mail.extract import ISOLATED_PYTHON
from nexusai.modules.mail.parse import Part, parse_message
from nexusai.modules.mail.rules import own_domain_of

log = structlog.get_logger()
MIGRATION = Migration(
    "mail_002",
    """
CREATE TABLE pst_imports (
  id INTEGER PRIMARY KEY AUTOINCREMENT, path TEXT NOT NULL, name TEXT NOT NULL, status TEXT NOT NULL,
  total INTEGER NOT NULL DEFAULT 0, position INTEGER NOT NULL DEFAULT 0, imported INTEGER NOT NULL DEFAULT 0,
  duplicates INTEGER NOT NULL DEFAULT 0, failed INTEGER NOT NULL DEFAULT 0, error TEXT);
CREATE TABLE pst_messages (message INTEGER PRIMARY KEY, import_id INTEGER NOT NULL, folder TEXT NOT NULL, item INTEGER NOT NULL);
""",
)
# Which step a running import is on, and since when it has said nothing.
STAGE_MIGRATION = Migration(
    "mail_pst_stage_001",
    "ALTER TABLE pst_imports ADD COLUMN stage TEXT;"
    " ALTER TABLE pst_imports ADD COLUMN stalled_since TEXT;"
    " ALTER TABLE pst_imports ADD COLUMN counted INTEGER NOT NULL DEFAULT 0;",
)
UID_SPACE = 10_000_000
BATCH = 200
# The first batch of a run is small, so the bar moves soon after the mail starts coming.
FIRST_BATCH = 20
# PST attachments aren't copied: this marks the part numbers that read from the PST on demand.
PST_PART_OFFSET = 100_000
_stderr_limit = 500
LOCKED_WORDS = (
    "being used by another process",
    "sharing violation",
    "permission denied",
    "access is denied",
)


def failure_message(detail: str) -> str:
    """Outlook locks the files it has open, which is the likeliest reason and the easiest to fix."""
    if any(word in detail.lower() for word in LOCKED_WORDS):
        return "Outlook has this file open. Close Outlook and try again."
    return (
        "NexusAI couldn't read this file. Check that it's a PST archive and isn't open in Outlook."
    )


def worker_command(path: str, start: int) -> list[str]:
    return [*ISOLATED_PYTHON, "-m", "nexusai.modules.mail.pst_worker", path, str(start)]


@dataclass
class _Running:
    import_id: int
    process: subprocess.Popen[str]
    pausing: bool = False
    # Stopped by the person: it leaves the list of what's running, and can be resumed later.
    stopping: bool = False
    # Stopped to start again from its saved position, as when it wasn't moving.
    restarting: bool = False


class PstRunner:
    """One import at a time, in order, so several large archives don't compete."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._current: _Running | None = None
        self._thread: threading.Thread | None = None
        self._stopping = False

    def kick(self, ctx: Context) -> None:
        with self._lock:
            self._stopping = False
            if self._thread and self._thread.is_alive():
                return
            self._thread = threading.Thread(
                target=self._drain, args=(ctx,), daemon=True, name="pst"
            )
            self._thread.start()

    def pause(self, import_id: int) -> bool:
        with self._lock:
            if self._current and self._current.import_id == import_id:
                self._current.pausing = True
                self._current.process.terminate()
                return True
        return False

    def stop_one(self, import_id: int) -> bool:
        """Stops this import if it's the one running. What it read stays."""
        with self._lock:
            if self._current and self._current.import_id == import_id:
                self._current.stopping = True
                self._current.process.terminate()
                return True
        return False

    def restart(self, import_id: int) -> bool:
        """Starts a running import's reader again from where it got to."""
        with self._lock:
            if self._current and self._current.import_id == import_id:
                self._current.restarting = True
                self._current.process.terminate()
                return True
        return False

    def stop(self) -> None:
        """The app is closing. The import stays marked as running, so it continues on next start."""
        with self._lock:
            self._stopping = True
            current, thread = self._current, self._thread
            if current:
                current.process.terminate()
        if thread:
            thread.join(timeout=10)

    def _drain(self, ctx: Context) -> None:
        while not self._stopping:
            rows = ctx.bus.db.fetch_all(
                "SELECT * FROM pst_imports WHERE status IN ('queued', 'running') ORDER BY id LIMIT 1"
            )
            if not rows:
                return
            try:
                self._run_one(ctx, dict(rows[0]))
            except Exception:
                log.exception("pst_import_failed", import_id=rows[0]["id"])
                # Parsing a worker record can fail before the normal process cleanup.
                # Reap it before starting another job, retaining the committed checkpoint.
                with self._lock:
                    current = self._current
                    self._current = None
                if current:
                    try:
                        if current.process.poll() is None:
                            current.process.terminate()
                            try:
                                current.process.wait(timeout=5)
                            except subprocess.TimeoutExpired:
                                current.process.kill()
                                current.process.wait(timeout=5)
                    except Exception:
                        log.exception("pst_worker_cleanup_failed")
                    finally:
                        if current.process.stdout:
                            current.process.stdout.close()
                        if current.process.stderr:
                            current.process.stderr.close()
                _set_status(
                    ctx, rows[0]["id"], "failed", "The import hit a problem. You can try again."
                )

    def _run_one(self, ctx: Context, job: dict[str, object]) -> None:
        # Its error output goes to a file, not a pipe nobody reads until the end: a full pipe
        # (a few KB on Windows) would stop the worker mid-way, and the import with it.
        with tempfile.TemporaryFile() as errors:
            self._run_with(ctx, job, errors)

    def _run_with(self, ctx: Context, job: dict[str, object], errors: IO[bytes]) -> None:
        import_id = int(str(job["id"]))
        _set_status(ctx, import_id, "running", None)
        process = subprocess.Popen(
            worker_command(str(job["path"]), int(str(job["position"]))),
            stdout=subprocess.PIPE,
            stderr=errors,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
        )
        with self._lock:
            self._current = _Running(import_id, process)
        heard = threading.Event()
        over = threading.Event()
        watch = threading.Thread(
            target=self._watch,
            args=(ctx, import_id, heard, over),
            daemon=True,
            name="pst-watch",
        )
        watch.start()
        finished = False
        batch: list[dict[str, object]] = []
        size = FIRST_BATCH
        assert process.stdout is not None
        try:
            for line in process.stdout:
                heard.set()
                record = json.loads(line)
                if "stage" in record:
                    _set_stage(ctx, import_id, str(record["stage"]))
                    continue
                if "counted" in record:
                    _set_running_field(ctx, import_id, "counted", int(record["counted"]))
                    continue
                if "total" in record:
                    with ctx.bus.db.transaction() as tx:
                        tx.execute(
                            "UPDATE pst_imports SET total = ? WHERE id = ?",
                            (record["total"], import_id),
                        )
                    _set_stage(ctx, import_id, "reading")
                    continue
                if "finished" in record:
                    finished = True
                    break
                batch.append(record)
                if len(batch) >= size:
                    _store_batch(ctx, import_id, batch)
                    batch = []
                    size = BATCH
            if batch:
                _store_batch(ctx, import_id, batch)
            process.wait()
        finally:
            over.set()
            heard.set()
        with self._lock:
            pausing = self._current.pausing if self._current else False
            stopping = self._current.stopping if self._current else False
            restarting = self._current.restarting if self._current else False
            self._current = None
        # Only its end says why it stopped, and the file can be large.
        errors.seek(max(errors.seek(0, 2) - _stderr_limit * 4, 0))
        detail = errors.read().decode("utf-8", "replace")[-_stderr_limit:]
        if self._stopping:
            return
        if stopping:
            _set_status(ctx, import_id, "stopped", None)
        elif restarting:
            # Queued again, so the runner picks it up next and reads on from its position.
            _set_status(ctx, import_id, "queued", None)
        elif pausing:
            _set_status(ctx, import_id, "paused", None)
        elif finished and process.returncode == 0:
            _set_status(ctx, import_id, "done", None)
        else:
            log.warning("pst_worker_stopped", code=process.returncode, detail=detail)
            _set_status(ctx, import_id, "failed", failure_message(detail))

    def _watch(
        self, ctx: Context, import_id: int, heard: threading.Event, over: threading.Event
    ) -> None:
        """Marks the import as not moving once the worker has been quiet too long, and clears it
        when the worker speaks again. It waits on the worker's lines, never checking in a loop."""
        quiet = ctx.config.mail.pst_stall_seconds
        stalled = False
        while not over.is_set():
            if heard.wait(quiet):
                heard.clear()
                if stalled and not over.is_set():
                    stalled = False
                    _set_stalled(ctx, import_id, None)
            elif not stalled:
                stalled = True
                log.warning("pst_import_not_moving", import_id=import_id, seconds=quiet)
                _set_stalled(ctx, import_id, datetime.now(UTC).isoformat())


def _set_status(ctx: Context, import_id: int, status: str, error: str | None) -> None:
    # Stage and not moving only mean something while it runs, so a new state clears them.
    with ctx.bus.unit_of_work() as work:
        work.tx.execute(
            "UPDATE pst_imports SET status = ?, error = ?, stage = NULL, stalled_since = NULL,"
            " counted = 0"
            " WHERE id = ?",
            (status, error, import_id),
        )
        work.emit(
            "pst.progress",
            {"id": import_id, "status": status},
            source="mail",
            trace_id=ctx.trace_id,
        )


def _set_stage(ctx: Context, import_id: int, stage: str) -> None:
    _set_running_field(ctx, import_id, "stage", stage)


def _set_stalled(ctx: Context, import_id: int, since: str | None) -> None:
    _set_running_field(ctx, import_id, "stalled_since", since)


def _set_running_field(ctx: Context, import_id: int, column: str, value: str | int | None) -> None:
    with ctx.bus.unit_of_work() as work:
        work.tx.execute(
            f"UPDATE pst_imports SET {column} = ? WHERE id = ? AND status = 'running'",  # noqa: S608
            (value, import_id),
        )
        work.emit(
            "pst.progress",
            {"id": import_id, "status": "running"},
            source="mail",
            trace_id=ctx.trace_id,
        )


def _store_batch(ctx: Context, import_id: int, batch: list[dict[str, object]]) -> None:
    account = accounts.current_account(ctx.config)
    _, profiles = accounts.read_accounts(ctx.config)
    profile = profiles.get(account)
    domain = own_domain_of(profile.address or profile.auth.user) if profile else None
    from nexusai.modules.mail.module import rule_engine

    engine = rule_engine(ctx, domain)
    prepared = []
    failed = 0
    for record in batch:
        if "raw" not in record:
            failed += 1
            continue
        try:
            raw = bytes.fromhex(str(record["raw"]))
            parsed = parse_message(raw)
        except Exception:
            failed += 1
            continue
        for attachment in record.get("attachments") or []:  # type: ignore[attr-defined]
            parsed.parts.append(
                Part(
                    index=PST_PART_OFFSET + int(attachment["index"]),
                    filename=str(attachment["name"]),
                    content_type="application/octet-stream",
                    size=int(attachment["size"]),
                    content_id=None,
                    disposition="attachment",
                    sha256="",
                )
            )
        prepared.append((record, raw, parsed))
    decisions = engine.decide([parsed for _, _, parsed in prepared])
    imported = duplicates = 0
    with ctx.bus.unit_of_work() as work:
        for (record, raw, parsed), decision in zip(prepared, decisions, strict=True):
            # Mail already here from the server stays as it is. The archive only adds what's missing.
            exists = work.tx.execute(
                "SELECT 1 FROM messages WHERE account = ? AND message_id = ? LIMIT 1",
                (account, parsed.message_id),
            ).fetchone()
            if exists:
                duplicates += 1
                continue
            stored = store.store_message(
                work.tx,
                account=account,
                folder=f"pst:{import_id}:{record['folder']}",
                role="archive",
                uid=import_id * UID_SPACE + int(str(record["seq"])),
                raw=raw,
                read=True,
                flagged=False,
                parsed=parsed,
                decision=decision,
                config=ctx.config.mail,
            )
            if stored:
                imported += 1
                work.tx.execute(
                    "INSERT INTO pst_messages (message, import_id, folder, item) VALUES (?, ?, ?, ?)",
                    (stored.message, import_id, record["folder"], record["index"]),
                )
        # The position saves with the mail, so a stop at any moment resumes exactly here.
        work.tx.execute(
            "UPDATE pst_imports SET position = ?, imported = imported + ?, duplicates = duplicates + ?,"
            " failed = failed + ? WHERE id = ?",
            (int(str(batch[-1]["seq"])) + 1, imported, duplicates, failed, import_id),
        )
        work.emit(
            "pst.progress",
            {"id": import_id, "status": "running"},
            source="mail",
            trace_id=ctx.trace_id,
        )
        if imported:
            work.emit(
                "mail.changed",
                {"threads": imported, "reason": "archive"},
                source="mail",
                trace_id=ctx.trace_id,
            )


runner = PstRunner()
