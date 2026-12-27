"""Messages Posty wrote that wait for the person's Send, for a task's step or a chat. Kept here, so
one waiting never pauses a chat; the agents send them (agent/prepared.py)."""

import json
from typing import Any

from nexusai.contracts.planner import (
    ChangeMessage,
    ListPrepared,
    MessageAction,
    PlannerDone,
    PreparedMessage,
    PreparedMessages,
)
from nexusai.kernel.module import CommandError, Context
from nexusai.modules.planner import parts
from nexusai.modules.planner.work import _changed, _edited, work_module

WAITING = "state IN ('ready', 'held', 'failed')"
UNSENT = "You didn't send it."
ANSWERED = "They answered before it went out."


def keep(ctx: Context, values: dict[str, Any]) -> int:
    """A new message, ready to go. The same tool call twice is one message, and a new one
    for a task takes the place of what still waits for the same people."""
    with ctx.bus.unit_of_work() as work:
        call = work.tx.execute(
            "SELECT id FROM task_messages WHERE session = ? AND tool_call = ?",
            (values["session"], values["tool_call"]),
        ).fetchone()
        if call is not None and values["tool_call"] is not None:
            return int(call["id"])
        if values["task"] is not None:
            work.tx.execute(
                f"UPDATE task_messages SET state = 'dropped' WHERE task = ? AND {WAITING}"  # noqa: S608
                " AND to_json = ? AND room IS ? AND people = ?",
                (values["task"], values["to_json"], values["room"], values["people"]),
            )
        found = work.tx.execute(
            f"INSERT INTO task_messages ({', '.join(values)}, created)"  # noqa: S608
            f" VALUES ({', '.join('?' * len(values))}, ?)",
            (*values.values(), parts.now()),
        ).lastrowid
        _said(ctx, work, values["task"])
    return int(found or 0)


def row(ctx: Context, identifier: int) -> Any:
    rows = ctx.bus.db.fetch_all("SELECT * FROM task_messages WHERE id = ?", (identifier,))
    if not rows:
        raise CommandError("message.not_found", "That message no longer exists.", 404)
    return rows[0]


def claim(ctx: Context, identifier: int) -> str | None:
    """Takes a waiting message to send it, once: the state it was in, or None when it's gone,
    already sent or being sent."""
    with ctx.bus.unit_of_work() as work:
        before = work.tx.execute(
            f"SELECT state, task FROM task_messages WHERE id = ? AND {WAITING}",  # noqa: S608
            (identifier,),
        ).fetchone()
        if before is None:
            return None
        work.tx.execute(
            "UPDATE task_messages SET state = 'sending', note = '' WHERE id = ?", (identifier,)
        )
        _said(ctx, work, before["task"])
    return str(before["state"])


def settle(ctx: Context, identifier: int, state: str, note: str = "", ref: str = "") -> None:
    """How sending one went: sent, failed or held back."""
    with ctx.bus.unit_of_work() as work:
        work.tx.execute(
            "UPDATE task_messages SET state = ?, note = ?, sent_ref = COALESCE(?, sent_ref),"
            " sent = CASE WHEN ? = 'sent' THEN ? ELSE sent END WHERE id = ?",
            (state, note, ref or None, state, parts.now(), identifier),
        )
        found = work.tx.execute(
            "SELECT task FROM task_messages WHERE id = ?", (identifier,)
        ).fetchone()
        _said(ctx, work, found["task"] if found else None)


def interrupted(ctx: Context) -> None:
    """The app closed in the middle of sending. Whether it went out isn't known, so it isn't sent
    again without the person."""
    with ctx.bus.db.transaction() as tx:
        tx.execute(
            "UPDATE task_messages SET state = 'failed', note = ? WHERE state = 'sending'",
            ("The app closed while this was being sent. Look in Sent first.",),
        )


def _said(ctx: Context, work: Any, task: int | None) -> None:
    if task is not None:
        _changed(ctx, work, task)
    else:
        work.emit("tasks.changed", {}, source="planner", trace_id=ctx.trace_id)


@work_module.command("tasks.message")
def change_message(command: ChangeMessage, ctx: Context) -> PlannerDone:
    with ctx.bus.unit_of_work() as work:
        found = work.tx.execute(
            "UPDATE task_messages SET text = COALESCE(?, text), subject = COALESCE(?, subject)"
            f" WHERE id = ? AND {WAITING} RETURNING task",  # noqa: S608
            (command.text, command.subject, command.id),
        ).fetchone()
        if found is None:
            raise CommandError("message.gone", "That message has already gone out.", 409)
        _said(ctx, work, found["task"])
    return PlannerDone(id=command.id)


@work_module.command("tasks.dontSend")
def drop_message(command: MessageAction, ctx: Context) -> PlannerDone:
    with ctx.bus.unit_of_work() as work:
        found = work.tx.execute(
            f"UPDATE task_messages SET state = 'dropped', note = ? WHERE id = ? AND {WAITING}"  # noqa: S608
            " RETURNING task",
            (UNSENT, command.id),
        ).fetchone()
        if found is None:
            raise CommandError("message.gone", "That message has already gone out.", 409)
        _said(ctx, work, found["task"])
        if found["task"] is not None:
            # Posty works out what that means for the step.
            _edited(ctx, work, found["task"])
    return PlannerDone(id=command.id)


def not_needed(ctx: Context, task: int, messages: list[int]) -> None:
    """Posty takes back what it wrote: the answer came before the person sent it."""
    with ctx.bus.unit_of_work() as work:
        for identifier in messages:
            work.tx.execute(
                f"UPDATE task_messages SET state = 'dropped', note = ? WHERE id = ? AND {WAITING}",  # noqa: S608
                (ANSWERED, identifier),
            )
        _changed(ctx, work, task)


def move_later(ctx: Context, task: int, step: int, to: int) -> None:
    """What a step's person was asked after they answered it belongs to the step that waits for it."""
    with ctx.bus.unit_of_work() as work:
        work.tx.execute(
            "UPDATE task_messages SET step = ?3 WHERE task = ?1 AND step = ?2 AND sent > (SELECT MAX(a.at)"
            " FROM task_answers a JOIN task_steps s ON s.person = a.person WHERE a.task = ?1 AND s.id = ?2)",
            (task, step, to),
        )
        _changed(ctx, work, task)


@work_module.query("tasks.prepared")
def list_prepared(query: ListPrepared, ctx: Context) -> PreparedMessages:
    """Those of a task that hasn't begun go out as it begins, so they aren't listed alone."""
    where, values = (
        (f"m.{WAITING} AND (m.task IS NULL OR (t.started IS NOT NULL AND t.start_at IS NULL))", ())
        if query.session is None
        else ("m.session = ? AND m.task IS NULL", (query.session,))
    )
    return PreparedMessages(
        messages=[
            PreparedMessage(
                message=parts.message(found),
                title=found["title"] or "",
                session=found["session"],
                call=found["tool_call"],
            )
            for found in ctx.bus.db.fetch_all(
                "SELECT m.*, t.title FROM task_messages m LEFT JOIN tasks t ON t.id = m.task"
                f" WHERE {where} ORDER BY m.id",  # noqa: S608
                values,
            )
        ]
    )


def not_sent(ctx: Context, task: int) -> list[Any]:
    """What the person chose not to send, so it isn't written again."""
    return ctx.bus.db.fetch_all(
        "SELECT to_name, text FROM task_messages WHERE task = ? AND state = 'dropped' AND note = ?"
        " ORDER BY id",
        (task, UNSENT),
    )


def values_of(**given: Any) -> dict[str, Any]:
    """A message's columns, with what wasn't given left empty."""
    empty: dict[str, Any] = {
        "task": None, "step": None, "people": [], "session": None, "tool_call": None,
        "kind": "mail", "to_name": "", "to_json": [], "cc_json": [], "room": None,
        "reply_to": None, "thread": None, "draft": None, "subject": "", "text": "",
        "state": "ready", "note": "", "reminder": 0,
    }  # fmt: skip
    values = {**empty, **given}
    for name in ("people", "to_json", "cc_json"):
        values[name] = json.dumps(values[name], ensure_ascii=False)
    return values
