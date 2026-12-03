"""The only ways out of the engine. A harness supplies these; tests supply fakes."""

from datetime import UTC, datetime
from typing import Protocol

from research_engine.contracts.events import LedgerEntry


class Clock(Protocol):
    def now(self) -> datetime: ...


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)


class Store(Protocol):
    """Keeps ledger entries. `append` must refuse a `seq` that already exists for the root."""

    def append(self, entry: LedgerEntry) -> None: ...

    def read(self, root_id: str, upto: int | None = None) -> list[LedgerEntry]: ...

    def roots(self) -> list[str]: ...
