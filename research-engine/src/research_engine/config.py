"""Settings for one engine. All limits the engine enforces live here, not in prompts."""

from typing import Annotated

from pydantic import Field

from research_engine.contracts.common import Contract, Cost, Score, ShortText
from research_engine.contracts.messages import NodeBudget


class EngineConfig(Contract):
    contract: str = "EngineConfig@1"
    max_children: Annotated[int, Field(ge=1, le=10)] = 3
    max_open_nodes: Annotated[int, Field(ge=1, le=200)] = 12
    duplicate_similarity: Score = 0.8
    """A proposal this similar to any node or tried idea is rejected as a duplicate."""
    daily_cap: Cost = Cost(tokens=2_000_000, usd_micros=5_000_000, tool_calls=400)
    node_budget: NodeBudget = NodeBudget(max_cost=Cost(usd_micros=600_000, tool_calls=8))
    score_bar: Score = 0.7
    """An idea at or above this score is promising (green). Twice in a row makes a draft."""
    domains: list[ShortText] = Field(
        default_factory=lambda: [
            "radar",
            "Wi-Fi 802.11",
            "coding theory",
            "NTN",
            "machine learning",
            "sensing",
            "control theory",
        ]
    )
    """Fields a blocker may be retried in, as cross-domain threads."""
    max_parse_retries: Annotated[int, Field(ge=0, le=5)] = 2
    max_parallel: Annotated[int, Field(ge=1, le=16)] = 1
    """How many tasks of one book may run at once, each with its own worker session."""
    max_parallel_tools: Annotated[int, Field(ge=1, le=10)] = 1
    """How many tool calls a worker may make in one turn. Raise it for models that can."""
    lease_seconds: Annotated[int, Field(ge=10, le=86_400)] = 900
    """A task whose worker says nothing for this long is handed back to run again."""
    prompt_token_cap: Annotated[int, Field(ge=500, le=100_000)] = 6000
    cycle: "CycleLimits" = Field(default_factory=lambda: CycleLimits())
    """When a cycle's exploring stops. Any limit reached ends it; None means no limit."""
    max_halts: Annotated[int, Field(ge=1, le=20)] | None = None
    """A node whose tasks stop unfinished this many times fails, with the reason. None: no
    limit (the push driver's default). The kit's orchestrator sets 3."""
    consolidate: bool = False
    """End each cycle with a consolidate task that merges duplicates, reranks the ideas and
    writes a checkpoint. The kit's orchestrator turns this on."""


class CycleLimits(Contract):
    tokens: Annotated[int, Field(ge=1)] | None = None
    usd_micros: Annotated[int, Field(ge=1)] | None = None
    hours: Annotated[float, Field(gt=0, le=24 * 30)] | None = None
    tasks: Annotated[int, Field(ge=1, le=1000)] | None = None
    """Research tasks handed out in the cycle (the consolidate task not counted)."""


EngineConfig.model_rebuild()
