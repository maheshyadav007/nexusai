"""Deleting one of the person's chats (docs/CHAT_AND_FILES_PLAN.md step 2).

What was said goes for good: its messages, what waited in it, its working files, and the chats of
the subagents it started. What came of it stays, with nothing left pointing at the chat: tasks,
reminders, memory (with its quote), documents, usage totals and the Activity log.
"""

import json
import re
import shutil
import time
from contextlib import suppress
from pathlib import Path
from typing import TYPE_CHECKING, Any

import structlog

from nexusai.kernel.database import Database
from nexusai.kernel.module import CommandError, Context
from nexusai.modules.agent import routines, session_lines, team, tools, wakeups
from nexusai.modules.notifications import module as notifications
from nexusai.modules.planner import work as tasks

if TYPE_CHECKING:
    from nexusai.modules.agent.runtime import SessionRuntime

log = structlog.get_logger()
STOP_SECONDS = 10.0
# The person's own chats, and nothing an agent, a room or a routine writes in: `s` is the chat.
OWN = """s.agent = 'session' AND s.parent_session IS NULL
 AND NOT EXISTS (SELECT 1 FROM agent_room_sessions x WHERE x.session = s.id)
 AND NOT EXISTS (SELECT 1 FROM team_tasks x WHERE x.owner_session = s.id)
 AND NOT EXISTS (SELECT 1 FROM team_task_sessions x WHERE x.session = s.id)
 AND NOT EXISTS (SELECT 1 FROM schedules x WHERE x.last_session = s.id)
 AND NOT EXISTS (SELECT 1 FROM agent_triggers x WHERE x.session = s.id)
 AND NOT EXISTS (SELECT 1 FROM trigger_runs x WHERE x.session = s.id AND x.routine IS NOT NULL)"""


def is_own(db: Database, session: str) -> bool:
    return bool(
        db.fetch_all(f"SELECT 1 FROM agent_sessions s WHERE s.id = ? AND {OWN}", (session,))  # noqa: S608
    )


def require_own(db: Database, session: str) -> None:
    if not db.fetch_all("SELECT 1 FROM agent_sessions WHERE id = ?", (session,)):
        raise CommandError("session.not_found", "That session no longer exists.", 404)
    if not is_own(db, session):
        raise CommandError(
            "session.managed", "This chat belongs to an agent, a room or a routine.", 409
        )


def _with_subagents(db: Database, session: str) -> list[str]:
    rows = db.fetch_all(
        "WITH RECURSIVE under(id) AS (SELECT ? UNION"
        " SELECT s.id FROM agent_sessions s JOIN under u ON s.parent_session = u.id)"
        " SELECT id FROM under",
        (session,),
    )
    return [str(row["id"]) for row in rows]


def _open_work(db: Database, chats: list[str]) -> list[int]:
    rows = db.fetch_all(
        f"SELECT id FROM team_tasks WHERE assigner_session IN ({_marks(chats)})"  # noqa: S608
        f" AND state NOT IN ({_marks(team.CLOSED)})",
        (*chats, *team.CLOSED),
    )
    return [int(row["id"]) for row in rows]


def _marks(values: Any) -> str:
    return ",".join("?" * len(values))


def delete(runtime: SessionRuntime, session: str) -> None:
    ctx, db = runtime.ctx, runtime.db
    require_own(db, session)
    deadline = time.monotonic() + STOP_SECONDS
    while True:
        chats = _with_subagents(db, session)
        for task in _open_work(db, chats):
            # Work it handed out has nobody left to report to.
            for chat in team.stop_tree(
                ctx, task, team.PERSON, "The chat that gave it was deleted."
            ):
                if chat not in chats and runtime.active_turn(chat) is not None:
                    runtime.stop(chat)
        running = [runtime.live[chat] for chat in chats if chat in runtime.live]
        for chat in chats:
            runtime.stop(chat)
        for run in running:
            run.ended.wait(max(deadline - time.monotonic(), 0))
        # A new message can't start between this look and the delete: starting one takes this lock.
        with runtime.lock:
            chats = _with_subagents(db, session)
            if not any(map(runtime.busy, chats)) and not _open_work(db, chats):
                gone = _delete_rows(ctx, session, chats)
                break
        time.sleep(0.05)
        if time.monotonic() > deadline:
            raise CommandError("session.busy", "It's still stopping. Try again in a moment.", 409)
    for chat in chats:
        runtime.forget(chat)
        tools.RUN_CONTROLS.pop(chat, None)
    # Now, so it's gone from Home as the person looks; the event does it again if this fails.
    try:
        clean_up(runtime, chats, gone)
    except Exception:
        log.warning("chat_files_not_deleted", session=session, exc_info=True)


def _delete_rows(ctx: Context, session: str, chats: list[str]) -> list[int]:
    """Everything about these chats in one transaction. Also the tasks whose folders go."""
    with ctx.bus.unit_of_work() as work:
        tx = work.tx
        inside = f"IN ({_marks(chats)})"
        turns = f"IN (SELECT id FROM agent_turns WHERE session {inside})"

        def run(sql: str) -> None:
            tx.execute(sql, chats)

        # The work its subagents did; what it gave another agent stays that agent's.
        subagents = [
            int(row["id"])
            for row in tx.execute(f"SELECT id FROM team_tasks WHERE owner_session {inside}", chats)
        ]
        ours = f"IN ({_marks(subagents)})"
        for table, field in (
            ("agent_channel", "task"), ("monitor_alerts", "task"), ("team_task_sessions", "task"),
            ("team_tasks", "id"),
        ):  # fmt: skip
            tx.execute(f"DELETE FROM {table} WHERE {field} {ours}", subagents)
        tx.execute(f"UPDATE team_tasks SET parent = NULL WHERE parent {ours}", subagents)
        run(
            "UPDATE team_tasks SET assigner_session = NULL, assigner_turn = NULL,"
            f" wake = CASE WHEN wake = 'assigner' THEN NULL ELSE wake END"
            f" WHERE assigner_session {inside}"
        )
        run(f"UPDATE agent_channel SET run = NULL WHERE run {turns}")
        run(f"UPDATE agent_channel SET owner_turn = NULL WHERE owner_turn {turns}")
        # A routine it proposed that they never kept was a question of this chat's.
        for row in tx.execute(
            f"SELECT id, kind, ref FROM routines WHERE status = 'proposed' AND use = 'routine'"
            f" AND proposed_in {inside}",
            chats,
        ).fetchall():
            tx.execute(f"DELETE FROM {routines.TABLES[row['kind']]} WHERE id = ?", (row["ref"],))
            tx.execute("DELETE FROM routine_versions WHERE routine = ?", (row["id"],))
            tx.execute("DELETE FROM routines WHERE id = ?", (row["id"],))
        run(f"UPDATE routines SET proposed_in = NULL WHERE proposed_in {inside}")
        wakeups.delete_with(tx, chats)
        tasks.chats_gone(tx, chats)
        session_lines.forget(tx, chats)

        # What stays, without the chat: how much was used, that a tool ran, and what it did.
        run(f"UPDATE feedback SET run = NULL WHERE run {turns}")
        run(f"UPDATE agent_turns SET parent_turn = NULL WHERE parent_turn {turns}")
        run(
            "UPDATE model_calls SET session = NULL, turn = NULL, layers = '[]', memory = NULL,"
            f" error = NULL WHERE session {inside}"
        )
        run(
            "UPDATE tool_calls SET session = '', turn = NULL, tool_call_id = '', input = '',"
            f" result = '' WHERE session {inside}"
        )
        run(f"UPDATE skill_loads SET session = '', turn = NULL WHERE session {inside}")
        run(f"UPDATE trigger_runs SET session = NULL, turn = NULL WHERE session {inside}")
        _keep_activity(ctx, tx, chats, subagents)
        _keep_quotes(tx, chats)
        for chat in chats:
            tx.execute("DELETE FROM night_cursors WHERE source = ?", (f"chat:{chat}",))
            tx.execute("DELETE FROM cli_sessions WHERE thread LIKE ?", (f"{chat}/%",))
            notifications.forget_link(work, ctx, f"/agent/sessions/{chat}")

        # What waited in it, and what was said.
        run(f"DELETE FROM channel_messages WHERE kind = 'ask' AND session {inside}")
        run(f"UPDATE channel_messages SET session = NULL WHERE session {inside}")
        for table in ("agent_parts", "agent_turn_sources", "message_feedback"):
            run(f"DELETE FROM {table} WHERE turn {turns}")
        for table in (
            "session_queue", "session_allowances", "session_compactions", "tool_approvals",
            "model_replies", "model_generation", "model_run_limits", "agent_turns",
        ):  # fmt: skip
            run(f"DELETE FROM {table} WHERE session {inside}")
        run(f"DELETE FROM agent_sessions WHERE id {inside}")
        work.emit(
            "session.deleted",
            {"id": session, "chats": chats, "tasks": subagents},
            source="agent",
            trace_id=ctx.trace_id,
        )
    return subagents


def _folders(home: Path, chats: list[str], tasks: list[int]) -> list[Path]:
    return [home / "scratch" / name for name in (*chats, *(f"task-{task}" for task in tasks))]


def _keep_activity(ctx: Context, tx: Any, chats: list[str], tasks: list[int]) -> None:
    """The log stays. A change to a file elsewhere can still be undone; one to a file that goes
    with the chat can't."""
    folders = [folder.resolve() for folder in _folders(ctx.config.home, chats, tasks)]
    rows = tx.execute(
        "SELECT id, undo_path FROM activity WHERE undo_path IS NOT NULL"
        f" AND session IN ({_marks(chats)})",
        chats,
    ).fetchall()
    for row in rows:
        if any(Path(row["undo_path"]).is_relative_to(folder) for folder in folders):
            tx.execute(
                "UPDATE activity SET undo_path = NULL, undo_snapshot = NULL WHERE id = ?",
                (row["id"],),
            )
    tx.execute(
        f"UPDATE activity SET session = NULL, turn = NULL WHERE session IN ({_marks(chats)})", chats
    )


def _keep_quotes(tx: Any, chats: list[str]) -> None:
    """A note learned from the chat keeps the person's words, so it can still say why."""
    link = re.compile(rf"^chat:(?:{'|'.join(map(re.escape, chats))})#\d+\s*")

    def plain(evidence: list[str]) -> list[str]:
        return [quote for quote in (link.sub("", item) for item in evidence) if quote]

    for chat in chats:
        like = (f"%chat:{chat}#%",)
        for row in tx.execute(
            "SELECT id, evidence FROM memory WHERE evidence LIKE ?", like
        ).fetchall():
            tx.execute(
                "UPDATE memory SET evidence = ? WHERE id = ?",
                (json.dumps(plain(json.loads(row["evidence"]))), row["id"]),
            )
        for row in tx.execute(
            "SELECT memory, version, snapshot FROM memory_versions WHERE snapshot LIKE ?", like
        ).fetchall():
            snapshot = json.loads(row["snapshot"])
            snapshot["evidence"] = plain(snapshot["evidence"])
            tx.execute(
                "UPDATE memory_versions SET snapshot = ? WHERE memory = ? AND version = ?",
                (json.dumps(snapshot), row["memory"], row["version"]),
            )


def clean_up(runtime: SessionRuntime, chats: list[str], tasks: list[int]) -> None:
    """What the transaction can't hold: its working files, and what the model was sent (kept in a
    database of its own). Safe to do again."""
    home = runtime.ctx.config.home
    for folder in _folders(home, chats, tasks):
        if folder.is_dir():
            shutil.rmtree(folder)
    for chat in chats:
        runtime.saver.delete_thread(chat)
        copies = home / "system" / "snapshots" / chat
        if not copies.is_dir():
            continue
        # Copies of files elsewhere stay, for Undo in Activity.
        needed = {
            Path(row["undo_snapshot"]).name
            for row in runtime.db.fetch_all(
                "SELECT undo_snapshot FROM activity WHERE undo_snapshot LIKE ?", (f"%{chat}%",)
            )
        }
        for copy in copies.iterdir():
            if copy.name not in needed:
                copy.unlink()
        with suppress(OSError):  # Not empty: something in it is still needed.
            copies.rmdir()
