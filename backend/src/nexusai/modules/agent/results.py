"""What a tool says happened, in one shape, so the agent can always find another way.

Every answer starts with its outcome (Done, Partly done, Nothing found, Not done). A failure names
its cause, says whether anything changed, and gives the next move. With the right cause a small
model tries something else instead of stopping or making the same call again (docs/TOOLS_PLAN.md §6).
"""

import errno
import socket
import sqlite3
from typing import Literal

import httpx

from nexusai.kernel.module import CommandError

Cause = Literal[
    "bad_input", "not_found", "nothing_found", "not_allowed", "declined", "conflict",
    "unavailable", "timed_out", "limit", "too_big", "partly_done", "broken", "failed_there",
]  # fmt: skip

# The move each cause points to, when the tool itself doesn't name a better one.
NEXT: dict[Cause, str] = {
    "bad_input": "Fix the arguments as the message says, then call it again.",
    "not_found": "Look it up first with a search or list tool, then call again with what it found.",
    "nothing_found": "Widen it: other words, by meaning, a longer date range or another folder.",
    "not_allowed": "Find another way that's allowed, or tell the person which setting would allow it.",
    "declined": "Don't make this call again in this run. Ask what they'd like instead, or stop.",
    # The app says "not now" for many states (already exists, changed, busy, not ready, already
    # decided), so the move is to look at how things are, not to assume which one.
    "conflict": "Look at how things are now with a list or read tool, then use what's there, change it, or wait.",
    "unavailable": "Use a tool that works without it, or tell the person what's unavailable and stop.",
    "timed_out": "Ask for less (a filter, fewer rows), or try once more later.",
    "limit": "Stop and tell the person; it resets later. Don't try again now.",
    "too_big": "Read it in parts with the page or offset the answer gave.",
    "partly_done": "Redo only the parts that didn't work.",
    "broken": "This is a fault in NexusAI, not your call. Don't try the same way again; tell the person.",
    "failed_there": "Read what it said; fix the arguments if it says how, or try another way.",
}

# The cause in a few plain words, written after "Not done," so a small model reads why first and
# the middleware can read the cause back without guessing from the rest of the sentence.
LABEL: dict[Cause, str] = {
    "bad_input": "wrong arguments",
    "not_found": "not found",
    "nothing_found": "nothing found",
    "not_allowed": "not allowed",
    "declined": "declined",
    "conflict": "not possible now",
    "unavailable": "unavailable",
    "timed_out": "timed out",
    "limit": "limit reached",
    "too_big": "too big",
    "partly_done": "partly done",
    "broken": "a fault in NexusAI",
    "failed_there": "failed on its side",
}
_BY_LABEL = {label: cause for cause, label in LABEL.items()}

NOTHING_CHANGED = "Nothing was changed."


def not_done(
    said: str, cause: Cause, *, changed: str = NOTHING_CHANGED, next_move: str | None = None
) -> str:
    """A failure in the one shape (TOOLS_PLAN §6): outcome and cause, what happened, what changed,
    and the next move. `next_move` names a better move than the cause's own, by tool and argument."""
    said = said.strip().rstrip(".")
    parts = (f"Not done, {LABEL[cause]}: {said}.", changed, next_move or NEXT[cause])
    return " ".join(part for part in parts if part)


def refused(
    error: CommandError, *, changed: str = NOTHING_CHANGED, next_move: str | None = None
) -> str:
    """A command the app refused, in the one shape: its own message, written for people."""
    return not_done(error.message, cause_of(error), changed=changed, next_move=next_move)


# A command's status says what kind of failure it is; its message is written for people.
_BY_STATUS: dict[int, Cause] = {
    400: "bad_input", 422: "bad_input", 403: "not_allowed", 404: "not_found", 409: "conflict",
    413: "too_big", 429: "limit", 408: "timed_out", 504: "timed_out", 502: "unavailable",
    503: "unavailable",
}  # fmt: skip


# How a tool's own reply says what happened, for tools that write their outcome as words.
_STARTS: tuple[tuple[str, Cause], ...] = (
    ("The person declined", "declined"),
    ("Not allowed", "not_allowed"),
    ("Nothing found", "nothing_found"),
    ("Nothing has these words", "nothing_found"),
    ("Partly done", "partly_done"),
)


def cause_of(error: BaseException) -> Cause:
    """What kind of failure an exception is, so the agent hears a cause it can act on."""
    if isinstance(error, CommandError):
        return _BY_STATUS.get(error.status, "broken")
    if isinstance(error, (TimeoutError, socket.timeout, httpx.TimeoutException)):
        return "timed_out"
    if isinstance(error, FileNotFoundError | NotADirectoryError | IsADirectoryError):
        return "not_found"
    if isinstance(error, PermissionError):
        return "not_allowed"
    if isinstance(error, FileExistsError):
        return "conflict"
    if isinstance(error, (ConnectionError, httpx.TransportError)):
        return "unavailable"
    if isinstance(error, sqlite3.OperationalError) and "locked" in str(error).lower():
        return "timed_out"
    if isinstance(error, OSError) and error.errno in {errno.ENOSPC, errno.EDQUOT}:
        return "limit"
    return "broken"


def cause_of_reply(text: str) -> Cause | None:
    """The cause a tool's own reply names, if it names one."""
    if text.startswith("Not done, "):
        label = text[len("Not done, ") :].split(":", 1)[0]
        if label in _BY_LABEL:
            return _BY_LABEL[label]
    for start, cause in _STARTS:
        if text.startswith(start):
            return cause
    if text.startswith("Not done:"):
        # Every failure ends with its cause's next move, whoever wrote it.
        for cause, move in NEXT.items():
            if move in text:
                return cause
    return None


# Said in plain words, without the exception's own text, which can hold paths, SQL or internals.
_SAID: dict[Cause, str] = {
    "timed_out": "it took too long and was stopped",
    "not_found": "the file or folder it needed isn't there",
    "not_allowed": "this computer didn't allow it",
    "conflict": "something with that name is already there",
    "unavailable": "a server or service it needs didn't answer",
    "limit": "the disk is full",
    "broken": "something went wrong inside NexusAI",
}


_MAYBE_CHANGED = "Anything it did before this stays as it is, so check with a list or read tool."


def crashed(tool: str, error: BaseException) -> tuple[Cause, str]:
    """The cause and what the agent is told when a tool raised instead of answering."""
    cause = cause_of(error)
    if isinstance(error, CommandError) and cause != "broken":
        # The app refused it for a reason it states for people; the agent can act on the same words.
        return cause, not_done(error.message, cause, changed=_MAYBE_CHANGED)
    said = _SAID.get(cause, _SAID["broken"])
    return cause, (
        f"Not done: {tool} failed because {said}. It may have finished part of the work, so check"
        f" with a list or read tool before trying again. {NEXT[cause]}"
    )
