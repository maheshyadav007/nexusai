"""The kinds of thing a matter holds or links to, declared once.

Each kind says where it lives, how to read its title and date, and, if it can be finished, how
it's closed and opened again. Everything that walks a matter (closing, asking about the rest,
the AI's context, the chat's tools) reads this list, so a new kind is one entry here. Objects are
named the same way everywhere, on screen, in prompts and in links: "task:88", "doc:12".
"""

from dataclasses import dataclass

from nexusai.modules.planner import module as planner


@dataclass(frozen=True)
class Kind:
    table: str
    title: str
    when: str | None = None
    # SQL for a row that's still open, and the SET clauses that close and reopen it. A kind
    # without them, like a document, is never finished.
    still_open: str | None = None
    close: str | None = None
    reopen: str | None = None
    event: str = ""


KINDS: dict[str, Kind] = {
    "task": Kind("tasks", "title", "due", "status NOT IN ('done', 'stopped')",
                 "status = 'done', completed = ?2", "status = 'todo', completed = NULL", "tasks.changed"),
    "reminder": Kind("reminders", "title", "due_at", "completed IS NULL",
                     "fired = 1, completed = ?2, rang_at = NULL",
                     # Open again without ringing twice, when its time has passed.
                     f"completed = NULL, fired = {planner.RINGS_AT} <= strftime('%Y-%m-%dT%H:%M', 'now', 'localtime')",
                     "reminders.changed"),
    "thread": Kind("threads", "subject", "last_date"),
    "doc": Kind("documents", "name", "added"),
    "matter": Kind("matters", "title", "updated"),
}  # fmt: skip

# What can be finished, in the order a matter lists its work.
WORK = ("task", "reminder")


def ref(kind: str, identifier: int) -> str:
    return f"{kind}:{identifier}"


def address(kind: str, identifier: object) -> str:
    """How a thing is written for a model, in brackets, to open and to cite it. A conversation is
    written as mail, as citations have always named it."""
    return f"[{'mail' if kind == 'thread' else kind}:{identifier}]"


def key_of(value: str) -> str:
    """A document's key, whether it's written bare (m:12:2) or as its address ([doc:m:12:2])."""
    value = value.strip().removeprefix("[").removesuffix("]")
    return value.removeprefix("doc:").partition("#")[0]


def parse(value: object) -> tuple[str, int] | None:
    """A name like "task:88", or None for anything else, so what a model writes can't reach SQL."""
    kind, _, number = str(value or "").strip().partition(":")
    if kind not in KINDS or not number.isdigit():
        return None
    return kind, int(number)
