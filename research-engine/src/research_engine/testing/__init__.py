"""Fakes for tests, shipped with the package so a harness can test its own integration too."""

from datetime import UTC, datetime, timedelta


class FixedClock:
    """A clock that only moves when told to. Starts at 2026-12-01 09:00 UTC."""

    def __init__(self, start: datetime | None = None, step: timedelta | None = None) -> None:
        self.t = start or datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
        self.step = step or timedelta(seconds=0)

    def now(self) -> datetime:
        t = self.t
        self.t = self.t + self.step
        return t

    def advance(self, **kwargs: float) -> None:
        self.t = self.t + timedelta(**kwargs)
