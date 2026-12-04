"""The one thing a harness implements: open a chat session with a first message.

A harness is anything that runs an agent in chat sessions with tools (NexusAI, an agent API, a
CLI). Its sessions already have their tools: the research MCP server is configured on the
agent once, like any other MCP server. So the kit only asks for this:
"""

from dataclasses import dataclass
from typing import Protocol

from research_engine.contracts.common import Cost


@dataclass(frozen=True)
class SessionBrief:
    """What one session is given: one task, start to finish."""

    root_id: str
    """The book."""
    task_id: str
    """The task. The session gives it, with the token, on every research_ call."""
    token: str
    """A one-time secret for this task. A session can only touch its own task, and a session
    whose task was handed back can't write anything."""
    title: str
    """A short name for the harness's chat list, e.g. "Explore: page-aware wake-up"."""
    prompt: str
    """The whole first message: task profile, task, book slice, how to finish. Send it as is."""
    kind: str
    """plan, explore, probe or consolidate."""


class AgentPort(Protocol):
    """How the kit reaches a harness. About 20 lines for an HTTP agent API."""

    def open_session(self, brief: SessionBrief) -> str:
        """Start a fresh chat session with `brief.prompt` as its first message, and return
        the harness's session id at once. Don't wait for the work: the session reports back
        through the research MCP server (research_submit). Raise if it can't be started; the
        task then goes back to wait and runs again."""
        ...

    def stop_session(self, session_id: str) -> None:
        """Stop a session whose task was handed back (it went silent past its lease). It may
        do nothing; the session can no longer write to the book either way."""
        ...


class CanSend(Protocol):
    """Optional: put a message into a session that already exists. With it, a halted
    session is asked to continue in place instead of a fresh session being opened."""

    def send(self, session_id: str, message: str) -> None: ...


class CanRename(Protocol):
    """Optional: rename a session, so the harness's chat list shows the task's state
    ("Done · Per-PO wake-up · 0.84"). Without it, the name given at open stays."""

    def rename_session(self, session_id: str, title: str) -> None: ...


class QuotaError(Exception):
    """Raise from `open_session` or `send` when the harness is out of tokens or rate-limited.
    The book pauses and resumes by itself after `retry_after` seconds (or at the next UTC
    midnight when None)."""

    def __init__(self, message: str, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class CanReportUsage(Protocol):
    """Optional: what a session spent (tokens, and dollars if the harness knows them). With
    it, the daily cap and the cycle's token limit see the real spend."""

    def usage(self, session_id: str) -> Cost | None: ...
