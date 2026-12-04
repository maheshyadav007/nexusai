"""NexusAI as a harness for the research kit: the reference adapter.

The kit asks a harness for one thing: open a chat session with a first message. Here that is
a session of the Researcher agent (builtin_plugins/nexusai/agents/researcher.md), started
like any task run: it runs in the background and the call returns at once. Its research
tools (`mcp_research_*`) are the kit's MCP tools, offered in-process to Researcher sessions
only (`module._session_tools`), so they go through NexusAI's one door for tool calls.
"""

from collections.abc import Callable
from typing import Any

from research_engine.contracts import Cost
from research_engine.kit import SessionBrief

from nexusai.kernel.module import CommandError
from nexusai.modules.agent import module as agent
from nexusai.modules.agent.context import TurnRequest

RESEARCHER = "researcher"
ORIGIN = "research"
PREFIX = "mcp_research_"
"""What NexusAI calls a connector's tools: `mcp_<server>_<tool>`. The kit's tools carry the
same names, so the prompts, the permissions and the run views treat them alike."""


class NexusAgentPort:
    """Opens a research agent session per task, renames it as the task moves, continues it
    when it halts, and stops it when its task is handed back. `model`: the research setting's
    model for these sessions, else Settings'."""

    def __init__(
        self,
        model: Callable[[], str | None] = lambda: None,
        db: Callable[[], Any] | None = None,
    ) -> None:
        self.model = model
        self.db = db

    def open_session(self, brief: SessionBrief) -> str:
        rt = agent.current()
        row = rt.create(brief.title, [], RESEARCHER, model=self.model())
        rt.dispatch(TurnRequest(row.id, brief.prompt, origin=ORIGIN))
        return str(row.id)

    def stop_session(self, session_id: str) -> None:
        agent.current().stop(session_id)

    def send(self, session_id: str, message: str) -> None:
        rt = agent.current()
        try:
            rt.dispatch(TurnRequest(session_id, message, origin=ORIGIN))
        except CommandError as e:
            if e.code != "session.busy":
                raise
            rt.queue(session_id, message)  # sent when the current turn ends

    def usage(self, session_id: str) -> Cost | None:
        """Tokens the session's model calls used, as NexusAI's gateway logged them. NexusAI
        has no dollar price for a ChatGPT plan, so only tokens."""
        if self.db is None:
            return None
        rows = self.db().fetch_all(
            "SELECT COALESCE(SUM(input_tokens + output_tokens), 0) AS n FROM model_calls"
            " WHERE session = ?",
            (session_id,),
        )
        return Cost(tokens=int(rows[0]["n"])) if rows else None

    def rename_session(self, session_id: str, title: str) -> None:
        agent.current()._set(session_id, title=title[:200])
