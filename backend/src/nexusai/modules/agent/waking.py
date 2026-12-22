"""What everything that wakes an existing chat shares (WAKEUPS_AND_TODOS_PLAN §4.2): the right chat
to wake, and waiting its turn there. Rooms and wake-ups both start through here."""

import threading
from collections.abc import Callable
from typing import Any

from nexusai.kernel.module import CommandError
from nexusai.modules.agent.context import TurnRequest

# The end of a run, a sync and the clock can all find the same work waiting: one of them starts it.
starting = threading.Lock()


def chat(runtime: Any, named: str | None, title: str, agent: str) -> tuple[str, bool]:
    """The chat named, or a new one when it's gone or archived, and whether it's new."""
    if named is not None and runtime.db.fetch_all(
        "SELECT 1 FROM agent_sessions WHERE id = ? AND archived = 0", (named,)
    ):
        return named, False
    return str(runtime.create(title, [], agent).id), True


def begin(
    runtime: Any, request: TurnRequest, prepare: Callable[[Any, int], None]
) -> tuple[bool, str | None]:
    """Starts a run in its chat. When it didn't start: why not, or None when the chat was busy, so
    it waits and goes next."""
    try:
        runtime.dispatch(request, prepare=prepare)
    except CommandError as error:
        return False, None if error.code == "session.busy" else error.message
    return True, None
