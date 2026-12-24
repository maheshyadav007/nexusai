"""A conversation is the thing going on, and its tasks and reminders go with it.

Closing it closes them, opening it again brings back what that closed, and finishing its last
task finishes it. Before this, marking mail done left its task and reminder open.
"""

from collections.abc import Sequence
from datetime import UTC, datetime

from nexusai.kernel.database import Migration
from nexusai.kernel.module import Context
from nexusai.modules.agent.kinds import KINDS, WORK
from nexusai.modules.mail.store import hidden_from_ai

MIGRATION = Migration(
    "agent_conversation_closed_001",
    """
CREATE TABLE conversation_closed (
  thread INTEGER NOT NULL, kind TEXT NOT NULL, item INTEGER NOT NULL, PRIMARY KEY (kind, item));
CREATE INDEX conversation_closed_thread ON conversation_closed (thread);
""",
)
# Conversations whose open work closed because a folder now keeps them from the AI.
HIDDEN_MIGRATION = Migration(
    "agent_conversation_hidden_001",
    "CREATE TABLE conversation_hidden (thread INTEGER PRIMARY KEY);",
)
# What a conversation asked for (reply, do, decide, read) when it closed, so undo brings it back.
ASKED_MIGRATION = Migration(
    "agent_conversation_asked_001",
    "CREATE TABLE conversation_asked (thread INTEGER PRIMARY KEY, next_action TEXT NOT NULL);",
)
# What each kind of work is, and how it's closed and opened again, as kinds.py declares it.
_WORK = {
    name: (
        KINDS[name].table,
        KINDS[name].still_open or "",
        KINDS[name].close or "",
        KINDS[name].reopen or "",
    )
    for name in WORK
}
_EVENTS = {name: KINDS[name].event for name in WORK}


def _now() -> str:
    return datetime.now(UTC).isoformat()


def close_work(ctx: Context, thread: int) -> int:
    """Everything still open about the conversation, closed and remembered. Returns how many."""
    now = _now()
    closed = 0
    with ctx.bus.unit_of_work() as work:
        for kind, (table, still_open, close, _) in _WORK.items():
            ids = [
                row[0]
                for row in work.tx.execute(
                    f"SELECT id FROM {table} WHERE thread = ? AND {still_open}",  # noqa: S608
                    (thread,),
                )
            ]
            for item in ids:
                work.tx.execute(
                    f"UPDATE {table} SET {close}, updated = ?2 WHERE id = ?1",  # noqa: S608
                    (item, now),
                )
                work.tx.execute(
                    "INSERT OR REPLACE INTO conversation_closed (thread, kind, item) VALUES (?, ?, ?)",
                    (thread, kind, item),
                )
            if ids:
                work.emit(_EVENTS[kind], {}, source="agent", trace_id=ctx.trace_id)
            closed += len(ids)
    return closed


def reopen_work(ctx: Context, thread: int) -> int:
    """What closing the conversation closed, open again: undo, or the person changing their mind."""
    now = _now()
    with ctx.bus.unit_of_work() as work:
        rows = work.tx.execute(
            "SELECT kind, item FROM conversation_closed WHERE thread = ?", (thread,)
        ).fetchall()
        kinds = set()
        for kind, item in rows:
            table, _, _, reopen = _WORK[kind]
            work.tx.execute(
                f"UPDATE {table} SET {reopen}, updated = ? WHERE id = ?",  # noqa: S608
                (now, item),
            )
            kinds.add(kind)
        work.tx.execute("DELETE FROM conversation_closed WHERE thread = ?", (thread,))
        for kind in kinds:
            work.emit(_EVENTS[kind], {}, source="agent", trace_id=ctx.trace_id)
    return len(rows)


def follow_folders(ctx: Context) -> int:
    """What a folder keeps from the AI leaves the AI's work: its open tasks and reminders
    close. Moved back to where the AI reads, they open again. Returns how many
    conversations changed."""
    db = ctx.bus.db
    still_open = " UNION ".join(
        f"SELECT thread FROM {table} WHERE thread IS NOT NULL AND {open_}"  # noqa: S608
        for table, open_, _, _ in _WORK.values()
    )
    hidden = db.fetch_all(
        f"SELECT DISTINCT w.thread FROM ({still_open}) w JOIN threads t ON t.id = w.thread"  # noqa: S608
        f" WHERE {hidden_from_ai('t.category')}"
        " AND w.thread NOT IN (SELECT thread FROM conversation_hidden)"
    )
    back = db.fetch_all(
        "SELECT h.thread, t.status FROM conversation_hidden h JOIN threads t ON t.id = h.thread"  # noqa: S608
        f" WHERE NOT {hidden_from_ai('t.category')}"
    )
    for row in hidden:
        close_work(ctx, int(row["thread"]))
        with db.transaction() as tx:
            tx.execute(
                "INSERT OR IGNORE INTO conversation_hidden (thread) VALUES (?)", (row["thread"],)
            )
    for row in back:
        # Marked done meanwhile, it stays done.
        if row["status"] != "resolved":
            reopen_work(ctx, int(row["thread"]))
        with db.transaction() as tx:
            tx.execute("DELETE FROM conversation_hidden WHERE thread = ?", (row["thread"],))
    return len(hidden) + len(back)


def _set_status(ctx: Context, thread: int, status: str, was: str) -> bool:
    """As the person's choice, so the agent doesn't set it back on the next look."""
    with ctx.bus.unit_of_work() as work:
        if status == "resolved":
            work.tx.execute("DELETE FROM conversation_asked WHERE thread = ?", (thread,))
            work.tx.execute(
                "INSERT INTO conversation_asked SELECT id, next_action FROM threads"
                " WHERE id = ? AND status = ? AND next_action IS NOT NULL",
                (thread, was),
            )
        changed = work.tx.execute(
            "UPDATE threads SET status = ?, next_action = CASE WHEN ? = 'resolved' THEN NULL ELSE"
            " COALESCE(next_action, (SELECT a.next_action FROM conversation_asked a WHERE a.thread = threads.id)) END,"
            " follow_up_on = NULL, status_user_message = (SELECT MAX(id) FROM messages WHERE thread_id = ?)"
            " WHERE id = ? AND status = ?",
            (status, status, thread, thread, was),
        ).rowcount
        if changed:
            work.emit(
                "mail.changed",
                {"threads": 1, "reason": "status"},
                source="agent",
                trace_id=ctx.trace_id,
            )
    return bool(changed)


def set_items(ctx: Context, items: Sequence[tuple[str, int]], closed: bool) -> None:
    """These tasks and reminders closed, or open again."""
    now = _now()
    with ctx.bus.unit_of_work() as work:
        for kind, item in items:
            table, _, close, reopen = _WORK[kind]
            work.tx.execute(
                f"UPDATE {table} SET {close if closed else reopen}, updated = ?2 WHERE id = ?1",  # noqa: S608
                (item, now),
            )
        for kind in {kind for kind, _ in items}:
            work.emit(_EVENTS[kind], {}, source="agent", trace_id=ctx.trace_id)


def work_finished(ctx: Context, kind: str, item: int) -> None:
    """The last open thing in a conversation waiting on the person was what it was waiting for.
    One filed on a matter with no conversation, such as from a room, speaks for the matter's one
    waiting conversation; with several, each has an ask of its own. Suggestions never kept don't
    hold it open, unless the person was asked and left them open."""
    db = ctx.bus.db
    own = "NULL" if kind == "task" else "task"
    rows = db.fetch_all(
        f"SELECT thread, matter, {own} AS parent FROM {_WORK[kind][0]} WHERE id = ?",  # noqa: S608
        (item,),
    )
    # A reminder beside a task is only its time: the task is what's done or not.
    if not rows or rows[0]["parent"]:
        return
    thread, matter = rows[0]["thread"], rows[0]["matter"]
    inside, value = "thread = ?1", thread
    # A conversation's reminders go with its last task.
    holding = ["task"] if kind == "task" and thread else list(WORK)
    if not thread:
        inside, value = (
            "(matter = ?1 OR thread IN (SELECT thread FROM matter_threads WHERE matter = ?1))",
            matter,
        )
        waiting = db.fetch_all(
            "SELECT t.id FROM matter_threads m JOIN threads t ON t.id = m.thread"
            " WHERE m.matter = ? AND t.status = 'waiting_on_you'",
            (matter,),
        )
        if len(waiting) != 1:
            return
        thread = waiting[0]["id"]
    for name in holding:
        table, still_open, _, _ = _WORK[name]
        if db.fetch_all(
            f"SELECT 1 FROM {table} WHERE {inside} AND {still_open} AND (proposed = 0 OR"  # noqa: S608
            f" '{name}:' || id IN (SELECT item FROM matter_kept)) LIMIT 1",
            (value,),
        ):
            return
    if _set_status(ctx, thread, "resolved", "waiting_on_you"):
        close_work(ctx, thread)
        with ctx.bus.unit_of_work() as work:
            work.tx.execute(
                "INSERT OR REPLACE INTO conversation_closed (thread, kind, item) VALUES (?, ?, ?)",
                (thread, kind, item),
            )


def work_reopened(ctx: Context, kind: str, item: int) -> None:
    """Unticking what finished a conversation opens the conversation again."""
    rows = ctx.bus.db.fetch_all(
        "SELECT thread FROM conversation_closed WHERE kind = ? AND item = ?", (kind, item)
    )
    if rows and _set_status(ctx, rows[0]["thread"], "waiting_on_you", "resolved"):
        reopen_work(ctx, rows[0]["thread"])
