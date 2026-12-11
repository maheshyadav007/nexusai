import contextlib
import os
import platform
import shutil
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlparse

import httpx
import psutil

from nexusai import __version__
from nexusai.contracts.system import (
    CheckNetwork,
    Diagnostics,
    ExportData,
    ExportStarted,
    GetDiagnostics,
    GetResources,
    GetTrace,
    LogLines,
    NetworkCheck,
    NetworkChecks,
    ResourcePart,
    Resources,
    SearchLogs,
    TraceView,
)
from nexusai.kernel.logging import sink
from nexusai.kernel.module import Context, Module

system_module = Module(name="system")
PROXY_VARIABLES = ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy", "ALL_PROXY")


def _proxy_host() -> str | None:
    """The proxy's host only, because the full value can hold a username and password."""
    for name in PROXY_VARIABLES:
        if value := os.environ.get(name):
            return urlparse(value).hostname or "set"
    return None


@system_module.query("logs.search")
def search_logs(query: SearchLogs, ctx: Context) -> LogLines:
    return LogLines(
        lines=sink.search(level=query.level, text=query.text, limit=ctx.config.log_page_size)
    )


@system_module.query("trace.get")
def get_trace(query: GetTrace, ctx: Context) -> TraceView:
    rows = ctx.bus.db.fetch_all("SELECT seq FROM events WHERE trace_id = ?", (query.trace_id,))
    seqs = {row["seq"] for row in rows}
    first = min(seqs, default=None)
    events = [
        event.model_dump(mode="json")
        for event in (ctx.bus.events_since(first - 1) if first else [])
        if event.seq in seqs
    ]
    lines = sink.search(trace_id=query.trace_id, limit=ctx.config.log_page_size)
    return TraceView(events=events, lines=list(reversed(lines)))


def _folder_bytes(folder: Path) -> int:
    """shortcut: walks the whole Home on each ask; cache it if Settings ever opens slowly."""
    total = 0
    for root, _dirs, files in os.walk(folder):
        for name in files:
            try:
                total += (Path(root) / name).lstat().st_size
            except OSError:
                continue  # Gone between listing and asking.
    return total


@system_module.query("diagnostics.get")
def get_diagnostics(query: GetDiagnostics, ctx: Context) -> Diagnostics:
    home = ctx.config.home
    database = ctx.config.database_path
    size = database.stat().st_size if database.exists() else 0
    free = shutil.disk_usage(home).free
    used = _folder_bytes(home)
    count = int(ctx.bus.db.fetch_all("SELECT COUNT(*) AS n FROM events")[0]["n"])
    failed = len(ctx.bus.failed_events())
    proxy = _proxy_host()
    system = f"{platform.system()} {platform.release()} {platform.machine()}"
    # Safe to paste into a support ticket: no secrets, addresses or mail.
    report = "\n".join(
        [
            f"NexusAI {__version__}",
            f"System: {system}",
            f"Python: {platform.python_version()}",
            f"Free space: {free // 1024**3} GB",
            f"Database: {size // 1024} KB",
            f"Proxy: {'yes' if proxy else 'no'}",
            f"Events: {count}, failed listeners: {failed}",
        ]
    )
    return Diagnostics(
        version=__version__,
        platform=system,
        python=platform.python_version(),
        home=str(home),
        free_bytes=free,
        database_bytes=size,
        used_bytes=used,
        proxy=proxy,
        event_count=count,
        failed_events=failed,
        report=report,
    )


@system_module.command("network.check")
def check_network(command: CheckNetwork, ctx: Context) -> NetworkChecks:
    checks = []
    targets = [
        ("OpenAI sign-in", ctx.config.chatgpt.issuer),
        ("ChatGPT", ctx.config.chatgpt.base_url),
    ]
    with httpx.Client(timeout=ctx.config.network_check_timeout_seconds) as client:
        for name, url in targets:
            host = urlparse(url).netloc
            try:
                # Any answer means the path is open; a login page's error status doesn't matter.
                response = client.get(url)
                checks.append(
                    NetworkCheck(
                        name=name, host=host, ok=True, detail=f"HTTP {response.status_code}"
                    )
                )
            except httpx.ProxyError:
                checks.append(
                    NetworkCheck(
                        name=name, host=host, ok=False, detail="The proxy refused the connection."
                    )
                )
            except httpx.HTTPError:
                checks.append(
                    NetworkCheck(name=name, host=host, ok=False, detail="Couldn't connect.")
                )
    return NetworkChecks(checks=checks)


# Children the backend starts, named by what's in their command line.
CHILD_PARTS = (("pst", "pst"), ("extract", "reader"), ("reader", "reader"))
# How long the processor is watched for the share shown now.
CPU_SAMPLE_SECONDS = 0.2


def _part(process: psutil.Process) -> str:
    with contextlib.suppress(psutil.Error):
        line = " ".join(process.cmdline()).casefold()
        return next((part for word, part in CHILD_PARTS if word in line), "other")
    return "other"


@system_module.query("system.resources")
def get_resources(query: GetResources, ctx: Context) -> Resources:
    """Memory and processor for the backend and everything it started, measured when asked."""
    me = psutil.Process()
    family = [me, *me.children(recursive=True)]
    memory: dict[str, int] = {}
    for index, process in enumerate(family):
        with contextlib.suppress(psutil.Error):
            name = "backend" if index == 0 else _part(process)
            memory[name] = memory.get(name, 0) + process.memory_info().rss
    for process in family:
        with contextlib.suppress(psutil.Error):
            process.cpu_percent(None)
    time.sleep(CPU_SAMPLE_SECONDS)
    cpu = 0.0
    seconds = 0.0
    for process in family:
        with contextlib.suppress(psutil.Error):
            cpu += process.cpu_percent(None)
            times = process.cpu_times()
            seconds += times.user + times.system
    return Resources(
        parts=[
            ResourcePart(part=name, memory_bytes=size)
            for name, size in sorted(memory.items(), key=lambda item: -item[1])
        ],
        memory_bytes=sum(memory.values()),
        cpu_percent=round(cpu, 1),
        cpu_seconds=round(seconds, 1),
        started=datetime.fromtimestamp(me.create_time(), UTC).isoformat(),
    )


@system_module.command("data.export")
def export_data(command: ExportData, ctx: Context) -> ExportStarted:
    """Everything that's the person's, in open formats, in a new folder in their Home. One event
    asks for it; each module writes its own part, so none reads another's tables."""
    folder = ctx.config.home / "exports" / datetime.now().strftime("%Y-%m-%d-%H%M%S")
    folder.mkdir(parents=True, exist_ok=True)
    with ctx.bus.unit_of_work() as work:
        work.emit(
            "data.exportRequested", {"folder": str(folder)}, source="system", trace_id=ctx.trace_id
        )
    return ExportStarted(folder=str(folder))
