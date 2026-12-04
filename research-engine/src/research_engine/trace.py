"""Trace: every step of a book, a task or a node, in order, as one readable line each.

The book is the trace. Every step the engine takes is an entry with a number, a time, who did
it (engine, model, person, harness) and the run, node and task it belongs to; the entries are
hash-chained, so none can go missing unseen. This module only reads them back:

    research-engine trace --db books.db redcap                 # the whole book
    research-engine trace --db books.db redcap --task task-12  # one task, start to finish
    research-engine trace --db books.db redcap --node t3       # every task a node had
    research-engine trace --db books.db redcap --session chat-9  # what one chat session did

A harness links its own session ids to tasks (`Engine.link_session`), so a line in the
harness's log and a line in the book point to each other.
"""

import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass

from research_engine.book import BookState, apply
from research_engine.contracts.events import (
    LedgerEntry,
    ModelReplied,
    ResultSubmitted,
    SessionLinked,
    TaskAssigned,
    ToolCalled,
)
from research_engine.views import line


@dataclass(frozen=True)
class TraceLine:
    seq: int
    at: str
    actor: str
    kind: str
    run_id: str | None
    node_id: str | None
    task_id: str | None
    session: str | None
    text: str
    why: str

    def __str__(self) -> str:
        where = " ".join(x for x in (self.run_id, self.node_id, self.task_id, self.session) if x)
        why = f"\n        {self.why}" if self.why else ""
        return f"#{self.seq:<5} {self.at[11:19]} {self.actor:<7} {where:<34} {self.text}{why}"


def task_of(e: LedgerEntry) -> str | None:
    """The task an entry belongs to, if any."""
    ev = e.event
    if isinstance(ev, TaskAssigned):
        return ev.assignment.task_id
    if isinstance(ev, ModelReplied | ToolCalled | ResultSubmitted | SessionLinked):
        return ev.task_id
    return None


def trace(
    entries: Sequence[LedgerEntry],
    *,
    task_id: str | None = None,
    node_id: str | None = None,
    session: str | None = None,
    run_id: str | None = None,
) -> list[TraceLine]:
    """The steps matching every filter given, oldest first.

    A task's steps are everything from its assignment to the next task of the same node: its
    model replies, tool calls, result, the moves it caused, its findings and its budget."""
    if not entries:
        return []
    st = BookState(root_id=entries[0].root_id)
    current: dict[str, str] = {}  # node → its latest task
    sessions: dict[str, str] = {}  # task → session
    out: list[TraceLine] = []
    for e in entries:
        apply(st, e)
        t = task_of(e)
        if isinstance(e.event, TaskAssigned) and e.node_id:
            current[e.node_id] = e.event.assignment.task_id
            if e.event.session:
                sessions[e.event.assignment.task_id] = e.event.session
        if isinstance(e.event, SessionLinked):
            sessions[e.event.task_id] = e.event.session
        if t is None and e.node_id in current:
            t = current[e.node_id]  # a move, finding or budget entry of the node's latest task
        s = sessions.get(t) if t else None
        if task_id is not None and t != task_id:
            continue
        if node_id is not None and e.node_id != node_id:
            continue
        if session is not None and s != session:
            continue
        if run_id is not None and e.run_id != run_id:
            continue
        ln = line(e, st)
        out.append(
            TraceLine(
                seq=e.seq,
                at=e.at,
                actor=e.actor,
                kind=e.event.kind,
                run_id=e.run_id,
                node_id=e.node_id,
                task_id=t,
                session=s,
                text=_plain(ln["text"]),
                why=_plain(ln["why"]),
            )
        )
    return out


def _plain(text: str) -> str:
    """The viewer writes node links as [[id|title]]; a trace shows `title (id)`."""
    while "[[" in text and "]]" in text:
        a = text.index("[[")
        b = text.index("]]", a)
        nid, _, title = text[a + 2 : b].partition("|")
        text = text[:a] + f"{title} ({nid})" + text[b + 2 :]
    return text


def render(lines: Sequence[TraceLine], as_json: bool = False) -> str:
    if as_json:
        return "\n".join(json.dumps(asdict(x), ensure_ascii=False) for x in lines)
    return "\n".join(str(x) for x in lines)
