"""The kit: plug the research engine into any agent harness that speaks MCP.

Two ways, one engine and one MCP server:

- **Push**: the `Orchestrator` opens a session per task through your `AgentPort` (one method,
  `open_session`). Use it when your harness has an API to start a session with a message.
- **Pull**: no adapter at all. Run `ResearchMcp(engine, pull=True)` (stdio or HTTP); any
  session calls `research_next_task`, does it, calls `research_submit`, and takes the next.

See docs/KIT_GUIDE.md.
"""

from research_engine.kit.mcp import KitEvent, ResearchMcp, brief
from research_engine.kit.orchestrator import Orchestrator, ProjectEvent
from research_engine.kit.port import (
    AgentPort,
    CanRename,
    CanReportUsage,
    CanSend,
    QuotaError,
    SessionBrief,
)

__all__ = [
    "AgentPort",
    "CanRename",
    "CanReportUsage",
    "CanSend",
    "KitEvent",
    "Orchestrator",
    "ProjectEvent",
    "QuotaError",
    "ResearchMcp",
    "SessionBrief",
    "brief",
]
