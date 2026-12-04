"""Shared types for every contract. Plain data, no behaviour."""

from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


class Contract(BaseModel):
    """Every message is strict: unknown fields are an error, and nothing changes after creation."""

    model_config = ConfigDict(extra="forbid", frozen=True)


Id = Annotated[str, Field(min_length=1, max_length=120, pattern=r"^[A-Za-z0-9_.:\-]+$")]
"""Ids for roots, nodes, runs, findings and sources. Short, readable, safe in URLs and logs."""

Text = Annotated[str, Field(min_length=1, max_length=4000)]
ShortText = Annotated[str, Field(min_length=1, max_length=300)]
Score = Annotated[float, Field(ge=0.0, le=1.0)]
Micros = Annotated[int, Field(ge=0)]
"""Money in millionths of a US dollar, so sums never drift."""

Confidence = Literal["low", "med", "high"]
NodeKind = Literal["root", "thread", "probe", "consolidate"]
"""`consolidate`: one per cycle, under the root, made by the engine to rank and checkpoint."""


class NodeState(StrEnum):
    """Where a node is in its life. Moves between states are fixed in `tree.TRANSITIONS`."""

    proposed = "proposed"
    rejected = "rejected"
    queued = "queued"
    waiting = "waiting"
    running = "running"
    reported = "reported"
    merged = "merged"
    blocked = "blocked"
    failed = "failed"
    stale = "stale"
    pruned = "pruned"


class Cost(Contract):
    tokens: Annotated[int, Field(ge=0)] = 0
    usd_micros: Micros = 0
    tool_calls: Annotated[int, Field(ge=0)] = 0

    def __add__(self, other: "Cost") -> "Cost":
        return Cost(
            tokens=self.tokens + other.tokens,
            usd_micros=self.usd_micros + other.usd_micros,
            tool_calls=self.tool_calls + other.tool_calls,
        )
