from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class SearchLogs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    level: str | None = Field(default=None, pattern=r"^[a-z]+$", max_length=16)
    text: str | None = Field(default=None, max_length=200)


class LogLines(BaseModel):
    lines: list[dict[str, Any]]


class GetTrace(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trace_id: str = Field(min_length=1, max_length=64)


class TraceView(BaseModel):
    """Everything that happened under one trace ID, oldest first."""

    events: list[dict[str, Any]]
    lines: list[dict[str, Any]]


class GetDiagnostics(BaseModel):
    pass


class Diagnostics(BaseModel):
    version: str
    platform: str
    python: str
    home: str
    free_bytes: int
    database_bytes: int
    # Everything in the Home folder: mail, documents, indexes (ST-7).
    used_bytes: int = 0
    proxy: str | None
    event_count: int
    failed_events: int
    report: str


class CheckNetwork(BaseModel):
    pass


class NetworkCheck(BaseModel):
    name: str
    host: str
    ok: bool
    detail: str


class NetworkChecks(BaseModel):
    checks: list[NetworkCheck]


class ExportData(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ExportStarted(BaseModel):
    """Where the export goes. Each part (mail, documents, tasks, instructions and memory) writes
    itself there and says when it's done."""

    folder: str


class GetResources(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ResourcePart(BaseModel):
    # What the part is, in a word the person knows: backend, pst, reader, other.
    part: str
    memory_bytes: int


class Resources(BaseModel):
    """What the app costs the computer, measured exactly, by part. The desktop windows measure
    themselves and add their own part."""

    parts: list[ResourcePart]
    memory_bytes: int
    # Share of one processor core over the moment measured, and processor time since it started.
    cpu_percent: float
    cpu_seconds: float
    started: str
