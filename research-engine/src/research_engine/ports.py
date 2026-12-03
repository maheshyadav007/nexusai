"""The only ways out of the engine. A harness supplies these; tests supply fakes."""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol

from research_engine.contracts.common import Cost
from research_engine.contracts.events import LedgerEntry
from research_engine.contracts.messages import ToolResult, ToolSpec


class Clock(Protocol):
    """`now()` stamps entries. A clock may also have `peek()`, read for checks that should not
    move a test clock forward (lease expiry); without it, `now()` is used."""

    def now(self) -> datetime: ...


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)


@dataclass(frozen=True)
class Completion:
    text: str
    cost: Cost = Cost()


class Model(Protocol):
    """The model: text in, text out. Only the push driver calls it."""

    def complete(self, prompt: str) -> Completion: ...


class Tools(Protocol):
    """The harness's tools, MCP-shaped. `list` says what exists; `call` runs one."""

    def list(self) -> list[ToolSpec]: ...

    def call(self, name: str, args: dict[str, Any]) -> ToolResult: ...


class Store(Protocol):
    """Keeps ledger entries. `append` must refuse a `seq` that already exists for the root."""

    def append(self, entry: LedgerEntry) -> None: ...

    def read(self, root_id: str, upto: int | None = None) -> list[LedgerEntry]: ...

    def roots(self) -> list[str]: ...
