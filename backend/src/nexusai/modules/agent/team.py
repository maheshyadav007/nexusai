"""How agents work together: tasks with a contract, asks and answers, reports and verdicts.

One rule decides who runs next: a change to a task sets who must wake, the owner or the assigner,
and the trigger loop starts that run. Every limit here is enforced in code, never by a prompt, and
no agent can raise its own.
"""

import json
import re
import threading
import time
from collections import deque
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from nexusai.contracts.agent import (
    OPEN_TASK_STATES,
    AgentCard,
    AgentNow,
    AgentStart,
    AgentUsage,
    BudgetSettings,
    TaskCheckpoint,
    TaskPlanStep,
    TaskStep,
    TeamMessage,
    TeamTask,
    TeamTaskView,
)
from nexusai.kernel.database import Database, Migration
from nexusai.kernel.home import scratch_folder
from nexusai.kernel.module import CommandError, Context
from nexusai.modules.agent import cards, channel, clock, results
from nexusai.modules.agent.prompt_data import untrusted

MIGRATION = Migration(
    "agent_team_001",
    """
CREATE TABLE team_tasks (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  objective TEXT NOT NULL, expected_output TEXT NOT NULL, done_criteria TEXT NOT NULL,
  refs TEXT NOT NULL DEFAULT '[]',
  assigner TEXT NOT NULL, assigner_session TEXT, assigner_turn INTEGER,
  owner TEXT NOT NULL, owner_session TEXT, owner_turn INTEGER,
  parent INTEGER, chain TEXT NOT NULL DEFAULT '[]',
  state TEXT NOT NULL, outcome TEXT, evidence TEXT NOT NULL DEFAULT '[]', verdict TEXT, failure TEXT,
  untrusted INTEGER NOT NULL DEFAULT 0, due TEXT, budget_tokens INTEGER NOT NULL,
  lease_until TEXT, attempts INTEGER NOT NULL DEFAULT 0, wake TEXT, tool_call TEXT,
  created TEXT NOT NULL, updated TEXT NOT NULL);
CREATE INDEX team_tasks_state ON team_tasks (state, id);
CREATE INDEX team_tasks_owner ON team_tasks (owner_session, state);
CREATE UNIQUE INDEX team_tasks_call ON team_tasks (assigner_session, assigner_turn, tool_call);
ALTER TABLE agent_channel ADD COLUMN kind TEXT;
ALTER TABLE agent_channel ADD COLUMN task INTEGER;
ALTER TABLE agent_channel ADD COLUMN sender_agent TEXT;
ALTER TABLE agent_channel ADD COLUMN recipient_agent TEXT;
CREATE INDEX agent_channel_task ON agent_channel (task, id);
""",
)
# Subagents and long-running tasks (SUBAGENTS_RESEARCH_MESSAGES_PLAN A1-A3).
LONG_MIGRATION = Migration(
    "agent_team_002",
    """
ALTER TABLE team_tasks ADD COLUMN subagent INTEGER NOT NULL DEFAULT 0;
ALTER TABLE team_tasks ADD COLUMN long_running INTEGER NOT NULL DEFAULT 0;
ALTER TABLE team_tasks ADD COLUMN plan TEXT NOT NULL DEFAULT '[]';
ALTER TABLE team_tasks ADD COLUMN checkpoint TEXT;
ALTER TABLE team_tasks ADD COLUMN daily_budget_tokens INTEGER;
ALTER TABLE team_tasks ADD COLUMN held TEXT;
ALTER TABLE team_tasks ADD COLUMN held_day TEXT;
ALTER TABLE team_tasks ADD COLUMN paused_from TEXT;
ALTER TABLE team_tasks ADD COLUMN told TEXT NOT NULL DEFAULT '[]';
ALTER TABLE team_tasks ADD COLUMN news_seen INTEGER NOT NULL DEFAULT 0;
ALTER TABLE agent_sessions ADD COLUMN parent_session TEXT;
ALTER TABLE agent_sessions ADD COLUMN talking_to TEXT;
CREATE INDEX team_tasks_parent ON team_tasks (parent, state);
CREATE INDEX agent_sessions_parent ON agent_sessions (parent_session);
""",
)
# Every chat a task ever ran in, so no attempt's tokens drop out of its spend when a lost run
# is put back in line or retried in a new chat (2026-12-06).
SESSIONS_MIGRATION = Migration(
    "agent_team_003",
    """
CREATE TABLE team_task_sessions (
  task INTEGER NOT NULL, session TEXT NOT NULL, PRIMARY KEY (task, session));
INSERT OR IGNORE INTO team_task_sessions (task, session)
  SELECT id, owner_session FROM team_tasks WHERE owner_session IS NOT NULL;
ALTER TABLE team_tasks ADD COLUMN held_since TEXT;
""",
)
# What a piece of work is called wherever the person sees it; the objective is for whoever does it.
TITLE_MIGRATION = Migration(
    "agent_team_004", "ALTER TABLE team_tasks ADD COLUMN title TEXT NOT NULL DEFAULT '';"
)
PERSON = cards.PERSON
# Notes the harness itself adds to a task (budget news), never shown as the person's words.
HARNESS = "harness"
# Share of a long task's budget after which its run is told to wrap up and save a checkpoint.
BUDGET_NEAR = 0.85
TASK_ORIGIN = "task"
# Held, not closed: nothing runs until something wakes it (A2).
HELD = frozenset({"paused", "waiting_budget", "waiting_event"})
# Held so that nothing under it runs. Waiting for its subagents (waiting_event) isn't: they're
# exactly what must run.
STOPPED = frozenset({"paused", "waiting_budget"})
# Why a task is held, in words the person reads.
HELD_BECAUSE = {
    "person": "Paused by you.",
    "lead": "Paused by the agent that gave it.",
    "ancestor": "Paused with the task it's part of.",
    "budget_day": "It used today's budget. It carries on tomorrow by itself.",
    "budget_tree": "It used its whole budget. Raise it to carry on, or stop it.",
    "subagents": "Waiting for its subagents to report.",
}
PLAN_STEPS_MAX = 20
# Where the harness adds what a run did to a checkpoint the agent didn't renew.
LAST_RUN = "\n\nLast run: "
# Used when the assigner gives only an objective.
DEFAULT_OUTPUT = "What you did and found, with the ids of everything you changed or looked at."
DEFAULT_DONE = "What the report says changed can be seen with your own tools."
OWNER, ASSIGNER = "owner", "assigner"
CLOSED = {"verified", "rejected", "failed", "canceled"}
# Why a task stopped, in words the map and the person can read.
FAILURES = {
    "ended_without_report": "The run ended without reporting. Review it, then retry or cancel.",
    "run_failed": "The run failed before reporting.",
    "lease_expired": "The run stopped and didn't come back, too many times.",
    "budget": "It used its whole token budget.",
    "due": "It wasn't answered by its due time.",
    "loop": "It did the same thing three times with the same answer, so it was paused.",
}


def _now() -> datetime:
    return datetime.now(UTC)


def _iso(value: datetime) -> str:
    return value.isoformat()


def _task(row: Any) -> TeamTask:
    return TeamTask(
        id=row["id"],
        title=title_of(row),
        objective=row["objective"],
        expected_output=row["expected_output"],
        done_criteria=row["done_criteria"],
        references=json.loads(row["refs"]),
        assigner=row["assigner"],
        owner=row["owner"],
        state=row["state"],
        outcome=row["outcome"],
        evidence=json.loads(row["evidence"]),
        verdict=row["verdict"],
        failure=row["failure"],
        untrusted=bool(row["untrusted"]),
        parent=row["parent"],
        due=row["due"],
        budget_tokens=row["budget_tokens"],
        attempts=row["attempts"],
        owner_session=row["owner_session"],
        assigner_session=row["assigner_session"],
        tool_call=row["tool_call"],
        created=row["created"],
        updated=row["updated"],
        subagent=bool(row["subagent"]),
        long_running=bool(row["long_running"]),
        plan=[TaskPlanStep.model_validate(step) for step in json.loads(row["plan"] or "[]")],
        checkpoint=TaskCheckpoint.model_validate_json(row["checkpoint"])
        if row["checkpoint"]
        else None,
        daily_budget_tokens=row["daily_budget_tokens"],
        held_because=HELD_BECAUSE.get(row["held"] or "") if row["state"] in HELD else None,
    )


def get(db: Database, task: int) -> Any | None:
    rows = db.fetch_all("SELECT * FROM team_tasks WHERE id = ?", (task,))
    return rows[0] if rows else None


def session_task(db: Database, session: str) -> Any | None:
    """The task a session was started for, if it was."""
    rows = db.fetch_all(
        "SELECT * FROM team_tasks WHERE owner_session = ? ORDER BY id DESC LIMIT 1", (session,)
    )
    return rows[0] if rows else None


def run_should_end(ctx: Context, session: str) -> bool:
    """True when the run doing a task should stop before its next step: it asked and waits for
    the answer, reported, or the task was paused or closed, or its long task used its budget. A
    small model told to end its run often carries on, asking again or acting on a task nobody
    wants any more."""
    db = ctx.bus.db
    row = session_task(db, session)
    if row is not None and row["state"] not in {"queued", "working"}:
        return True
    # A long task's own run (woken by a report, so not its owner run) or a subagent of one.
    root = long_root(db, row) if row is not None else long_task_of_session(db, session)
    if root is None:
        return False
    if root["state"] in STOPPED or root["state"] in CLOSED:
        return True
    return hold_if_over_budget(ctx, root)


def _tokens_used(db: Database, session: str | None) -> int:
    if not session:
        return 0
    rows = db.fetch_all(
        "SELECT COALESCE(SUM(input_tokens + output_tokens), 0) AS n FROM model_calls WHERE session = ?",
        (session,),
    )
    return int(rows[0]["n"])


# Trees: a task, its subagents and whatever they handed on


def tree(db: Database, task: int) -> list[Any]:
    """The task and every task below it."""
    return db.fetch_all(
        "WITH RECURSIVE below(id) AS (SELECT ? UNION ALL"
        " SELECT t.id FROM team_tasks t JOIN below b ON t.parent = b.id)"
        " SELECT * FROM team_tasks WHERE id IN (SELECT id FROM below) ORDER BY id",
        (task,),
    )


def _today() -> str:
    # The day model_calls are counted by (gateway._today), from the same clock as tasks.
    return _now().strftime("%Y-%m-%d")


def tree_tokens(db: Database, task: int, today_only: bool = False) -> int:
    """Tokens used by a task and everything below it: its subagents' runs count towards it."""
    rows = tree(db, task)
    sessions = {r["owner_session"] for r in rows if r["owner_session"]}
    if rows:
        ids = [r["id"] for r in rows]
        marks = ",".join("?" for _ in ids)
        sessions |= {
            s["session"]
            for s in db.fetch_all(
                f"SELECT session FROM team_task_sessions WHERE task IN ({marks})",  # noqa: S608
                tuple(ids),
            )
        }
    if not sessions:
        return 0
    marks = ",".join("?" for _ in sessions)
    day = " AND day = ?" if today_only else ""
    rows = db.fetch_all(
        "SELECT COALESCE(SUM(input_tokens + output_tokens), 0) AS n FROM model_calls"
        f" WHERE session IN ({marks}){day}",  # noqa: S608
        (*sorted(sessions), *([_today()] if today_only else [])),
    )
    return int(rows[0]["n"])


def record_session(tx: Any, task: int, session: str) -> None:
    """Remembers that a task ran in this chat, so its spend counts towards the task for good."""
    tx.execute(
        "INSERT OR IGNORE INTO team_task_sessions (task, session) VALUES (?, ?)", (task, session)
    )


def who(db: Database, sender: str | None) -> str:
    """Who wrote a task message, as a run reads it."""
    if sender == PERSON:
        return "the person"
    if sender == HARNESS:
        return "NexusAI"
    return cards.name(db, sender or "")


def long_root(db: Database, row: Any) -> Any | None:
    """The nearest long-running task at or above this one, whose budgets and pause cover it."""
    seen = 0
    while row is not None and seen < 20:
        if row["long_running"]:
            return row
        row = get(db, row["parent"]) if row["parent"] else None
        seen += 1
    return None


def long_task_of_session(db: Database, session: str) -> Any | None:
    """The long task whose owner works in this chat, when the chat isn't doing a task of its
    own: a subagent's report wakes it here."""
    rows = db.fetch_all(
        "SELECT * FROM team_tasks WHERE owner_session = ? AND long_running = 1"
        " ORDER BY id DESC LIMIT 1",
        (session,),
    )
    return rows[0] if rows else None


def is_subagent_session(db: Database, session: str) -> bool:
    return bool(
        db.fetch_all(
            "SELECT 1 FROM team_tasks WHERE owner_session = ? AND subagent = 1 LIMIT 1", (session,)
        )
    )


# Who waits on whom


def waiting_edges(db: Database) -> list[tuple[str, str, int]]:
    """An edge from A to B means A is waiting on B: B owns A's open task, or B was asked by A."""
    edges = []
    # An agent's own subagents are new instances of it, not a wait between two agents.
    for row in db.fetch_all(
        "SELECT id, assigner, owner, state FROM team_tasks WHERE state IN"
        " ('queued','working','blocked','paused','waiting_budget','waiting_event')"
        " AND assigner != owner"
    ):
        if row["assigner"] != PERSON:
            edges.append((row["assigner"], row["owner"], row["id"]))
    for row in db.fetch_all(
        "SELECT id, assigner, owner FROM team_tasks WHERE state = 'input_required'"
        " AND assigner != owner"
    ):
        # The owner asked its assigner, so the owner waits on the assigner now.
        if row["assigner"] != PERSON:
            edges.append((row["owner"], row["assigner"], row["id"]))
    return edges


def _reaches(edges: list[tuple[str, str, int]], start: str, goal: str) -> bool:
    graph: dict[str, set[str]] = {}
    for source, target, _ in edges:
        graph.setdefault(source, set()).add(target)
    seen, queue = {start}, deque([start])
    while queue:
        node = queue.popleft()
        if node == goal:
            return True
        for nxt in graph.get(node, ()):
            if nxt not in seen:
                seen.add(nxt)
                queue.append(nxt)
    return False


def _who_waits(db: Database, edges: list[tuple[str, str, int]]) -> str:
    return "; ".join(
        f"{cards.name(db, a)} waits on {cards.name(db, b)} (task {t})" for a, b, t in edges
    )


# Assigning


def assign(ctx: Context, **values: Any) -> str:
    """Checks and saves as one step, so tasks asked for in one reply can't slip past the limits."""
    with ctx.bus.db.serialized():
        return _assign(ctx, **values)


def _assign(
    ctx: Context,
    *,
    session: str,
    sender: str,
    to: str,
    objective: str,
    expected_output: str,
    done_criteria: str,
    references: list[str],
    budget_tokens: int | None,
    due_minutes: int | None,
    tool_call: str,
    long_running: bool = False,
    daily_budget_tokens: int | None = None,
    title: str = "",
) -> str:
    db = ctx.bus.db
    me = cards.card(db, sender)
    target = cards.resolve(db, to)
    if me is None:
        return "Not done: you have no card, so you can't give tasks."
    if target is None:
        # Only those it may give tasks to, so the agent isn't offered a choice that's refused next.
        known = ", ".join(
            found.at for a in me.may_assign_to if (found := cards.card(db, a)) is not None
        )
        return (
            f"Not done: no agent is called {to}. You can give tasks to {known}."
            if known
            else f"Not done: no agent is called {to}, and you give no tasks. Do it yourself."
        )
    mine = target.id == me.id
    if mine and not me.subagents:
        return "Not done: do this yourself, it's your own work."
    if mine:
        return _assign_self(
            ctx,
            me=me,
            session=session,
            objective=objective,
            expected_output=expected_output,
            done_criteria=done_criteria,
            references=references,
            budget_tokens=budget_tokens,
            due_minutes=due_minutes,
            tool_call=tool_call,
            long_running=long_running,
            daily_budget_tokens=daily_budget_tokens,
            title=title,
        )
    if not target.enabled:
        return f"Not done: {target.at} is switched off. Do it yourself or tell the person."
    if target.id not in me.may_assign_to:
        allowed = ", ".join(
            found.at for a in me.may_assign_to if (found := cards.card(db, a)) is not None
        )
        return f"Not done: you can't give tasks to {target.at}." + (
            f" You may give them to {allowed}." if allowed else " Do the work yourself."
        )
    if "assign" not in target.accepts:
        return f"Not done: {target.name} doesn't take tasks."
    from nexusai.modules.agent import tools as agent_tools

    # One that can't work now gets no task: it would have no tools to do it with.
    waiting = agent_tools.waiting_reason(ctx, cards.engine(db, target.id))
    if waiting:
        return (
            f"Not done: {target.at} can't work now: {waiting}. Do it yourself or tell the person."
        )
    missing = [
        label
        for label, value in (
            ("objective", objective),
            ("expected_output", expected_output),
            ("done_criteria", done_criteria),
        )
        if not value.strip()
    ]
    if missing:
        return (
            "Not done: a task needs "
            + ", ".join(missing)
            + ". Say what to achieve, what to send back, and how you'll check it's done."
        )
    # A daily budget too small for one run is dropped, not refused: the usual one applies.
    if daily_budget_tokens and daily_budget_tokens < ctx.config.team.task_token_budget_min:
        daily_budget_tokens = None
    budget, refused = _budget_for(ctx, target, budget_tokens, long_running, daily_budget_tokens)
    if refused:
        return refused
    turns = db.fetch_all(
        "SELECT id FROM agent_turns WHERE session = ? AND closed = 0 ORDER BY id DESC LIMIT 1",
        (session,),
    )
    if not turns:
        return "Not done: there's no active run."
    run = turns[0]["id"]
    duplicate = db.fetch_all(
        "SELECT id FROM team_tasks WHERE assigner_session = ? AND assigner_turn = ? AND tool_call = ?",
        (session, run, tool_call),
    )
    if duplicate:
        return f"Already assigned: task {duplicate[0]['id']}."
    parent = session_task(db, session)
    chain = [*json.loads(parent["chain"]), target.id] if parent else [me.id, target.id]
    if parent is not None and target.id in json.loads(parent["chain"]):
        return (
            f"Not done: {target.name} is already part of this task's chain, so it would "
            "come back to them. Finish it yourself, or report what's missing."
        )
    edges = waiting_edges(db)
    if _reaches(edges, target.id, me.id):
        return (
            f"Not done: {target.name} is already waiting on you, so you would wait on each "
            f"other. {_who_waits(db, edges)}."
        )
    task = _insert(
        ctx,
        session=session,
        run=run,
        me=me,
        target=target,
        parent=parent,
        chain=chain,
        objective=objective,
        expected_output=expected_output,
        done_criteria=done_criteria,
        references=references,
        budget=budget,
        due_minutes=due_minutes,
        tool_call=tool_call,
        subagent=False,
        long_running=long_running,
        daily_budget_tokens=daily_budget_tokens,
        title=title,
    )
    return (
        f"Task {task} given to {target.name} ({target.at}). They start on their own. You'll get a "
        "new message when they report or ask something, so don't wait for it in this run."
    )


TITLE_MOST = 80


def title_of(row: Any) -> str:
    return row["title"] or short_title(row["objective"])


def short_title(objective: str) -> str:
    """For work given without a title: the objective's first line, cut at a word."""
    line = objective.strip().splitlines()[0] if objective.strip() else "Subagent"
    if len(line) <= TITLE_MOST:
        return line
    cut = line[:TITLE_MOST].rsplit(" ", 1)[0].rstrip(",;:")
    return f"{cut}…"


def _budget_for(
    ctx: Context,
    target: cards.Card,
    asked: int | None,
    long_running: bool,
    daily: int | None = None,
) -> tuple[int, str | None]:
    """A task has no token budget of its own (0) unless one is named: only the app's daily
    limits hold (2026-12-14). Per-task budgets refused or starved real team work."""
    return (asked if asked and asked > 0 else 0), None


BUDGETS_KEY = "budget_settings"


def budget_settings(ctx: Context) -> BudgetSettings:
    """The usual budgets: the person's, where they set them, else the app's."""
    team = ctx.config.team
    usual = BudgetSettings(
        task_tokens=team.task_token_budget,
        long_task_tokens=team.long_task_token_budget_max,
        long_task_daily_tokens=None,
    )
    rows = ctx.bus.db.fetch_all("SELECT value FROM agent_defaults WHERE key = ?", (BUDGETS_KEY,))
    if not rows:
        return usual
    return BudgetSettings.model_validate({**usual.model_dump(), **json.loads(rows[0]["value"])})


def save_budget_settings(ctx: Context, settings: BudgetSettings) -> list[int]:
    """Saves the person's usual budgets. Long tasks waiting only for their budget get the new one
    where it's more, and carry on: raising it is the person's approval. Those they paused stay
    paused. The tasks that carried on come back."""
    with ctx.bus.unit_of_work() as work:
        work.tx.execute(
            "INSERT INTO agent_defaults (key, value) VALUES (?, ?)"
            " ON CONFLICT (key) DO UPDATE SET value = excluded.value",
            (BUDGETS_KEY, settings.model_dump_json()),
        )
        work.emit("budgets.changed", {}, source="person", trace_id=ctx.trace_id)
    carried_on = []
    for row in ctx.bus.db.fetch_all(
        "SELECT id FROM team_tasks WHERE state = 'waiting_budget' AND long_running = 1"
    ):
        said = resume(ctx, row["id"], PERSON, "Your usual budget was raised, so carry on.")
        if said.startswith(f"Task {row['id']} resumed"):
            carried_on.append(int(row["id"]))
    return carried_on


def _open_run(db: Database, session: str) -> int | None:
    turns = db.fetch_all(
        "SELECT id FROM agent_turns WHERE session = ? AND closed = 0 ORDER BY id DESC LIMIT 1",
        (session,),
    )
    return int(turns[0]["id"]) if turns else None


def _insert(
    ctx: Context,
    *,
    session: str,
    run: int,
    me: cards.Card,
    target: cards.Card,
    parent: Any | None,
    chain: list[str],
    objective: str,
    expected_output: str,
    done_criteria: str,
    references: list[str],
    budget: int,
    due_minutes: int | None,
    tool_call: str,
    subagent: bool,
    long_running: bool,
    daily_budget_tokens: int | None,
    title: str,
) -> int:
    db = ctx.bus.db
    now = _now()
    # A long task runs for as long as it takes; it has no due time unless one is given.
    minutes = due_minutes or (None if long_running else ctx.config.team.task_due_minutes)
    due = _iso(now + timedelta(minutes=minutes)) if minutes else None
    is_untrusted = bool(
        db.fetch_all("SELECT 1 FROM agent_sessions WHERE id = ? AND untrusted = 1", (session,))
    )
    if long_running and not daily_budget_tokens:
        # The person's usual daily budget for long tasks, where they set one.
        daily_budget_tokens = budget_settings(ctx).long_task_daily_tokens
    with ctx.bus.unit_of_work() as work:
        cursor = work.tx.execute(
            "INSERT INTO team_tasks (objective, expected_output, done_criteria, refs, assigner,"
            " assigner_session, assigner_turn, owner, parent, chain, state, untrusted, due,"
            " budget_tokens, wake, tool_call, created, updated, subagent, long_running,"
            " daily_budget_tokens, title)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'queued', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                objective.strip(),
                expected_output.strip(),
                done_criteria.strip(),
                json.dumps([str(item) for item in references][:20]),
                me.id,
                session,
                run,
                target.id,
                parent["id"] if parent else None,
                json.dumps(chain),
                int(is_untrusted),
                due,
                budget,
                OWNER,
                tool_call,
                _iso(now),
                _iso(now),
                int(subagent),
                int(long_running),
                daily_budget_tokens if daily_budget_tokens and daily_budget_tokens > 0 else None,
                short_title(title) if title.strip() else "",
            ),
        )
        task = int(cursor.lastrowid or 0)
        _message(work.tx, task, "assign", me.id, target.id, objective, is_untrusted)
        work.emit("team.changed", {"task": task}, source="agent", trace_id=ctx.trace_id)
    return task


def _assign_self(
    ctx: Context,
    *,
    me: cards.Card,
    session: str,
    objective: str,
    expected_output: str,
    done_criteria: str,
    references: list[str],
    budget_tokens: int | None,
    due_minutes: int | None,
    tool_call: str,
    long_running: bool,
    daily_budget_tokens: int | None,
    title: str,
) -> str:
    """Work an agent gives itself: a subagent, a new instance of it in a child session with its own
    context, whose report comes back to the giver (Claude Code's subagents). A long task given to
    oneself is the job's own instance, so it isn't a subagent level: its subagents are."""
    db = ctx.bus.db
    missing = [
        label
        for label, value in (
            ("objective", objective),
            ("expected_output", expected_output),
            ("done_criteria", done_criteria),
        )
        if not value.strip()
    ]
    if missing:
        return (
            "Not done: a task needs "
            + ", ".join(missing)
            + ". Say what to achieve, what to send back, and how you'll check it's done."
        )
    run = _open_run(db, session)
    if run is None:
        return "Not done: there's no active run."
    duplicate = db.fetch_all(
        "SELECT id FROM team_tasks WHERE assigner_session = ? AND assigner_turn = ? AND tool_call = ?",
        (session, run, tool_call),
    )
    if duplicate:
        return f"Already assigned: task {duplicate[0]['id']}."
    parent = session_task(db, session)
    if parent is not None and parent["state"] in CLOSED:
        parent = None
    if long_running and parent is not None:
        return "Not done: you're doing a task already. Split it into subagents instead."
    root = long_root(db, parent) if parent is not None else None
    if root is not None and (why := over_budget(ctx, root)):
        return f"Not done: {why}"
    # A daily budget too small for one run is dropped, not refused: the usual one applies.
    if daily_budget_tokens and daily_budget_tokens < ctx.config.team.task_token_budget_min:
        daily_budget_tokens = None
    budget, refused = _budget_for(ctx, me, budget_tokens, long_running, daily_budget_tokens)
    if refused:
        return refused
    chain = [*json.loads(parent["chain"]), me.id] if parent else [me.id, me.id]
    task = _insert(
        ctx,
        session=session,
        run=run,
        me=me,
        target=me,
        parent=parent,
        chain=chain,
        objective=objective,
        expected_output=expected_output,
        done_criteria=done_criteria,
        references=references,
        budget=budget,
        due_minutes=due_minutes,
        tool_call=tool_call,
        subagent=not long_running,
        long_running=long_running,
        daily_budget_tokens=daily_budget_tokens,
        title=title,
    )
    if long_running:
        return (
            f"Task {task} given to {me.name} ({me.at}) as a long-running task. It runs in its own "
            "chat, keeps a plan and checkpoints, and can be paused, continued and stopped. Tell the "
            "person it has started; you'll get a new message when it reports."
        )
    return (
        f"Task {task} given to {me.name} ({me.at}) as a subagent. It starts on its own in its own "
        "chat. You'll get a new message when it reports, so don't wait for it in this run."
    )


def _message(
    tx: Any,
    task: int | None,
    kind: str,
    sender: str,
    recipient: str | None,
    text: str,
    flag: bool,
    run: int | None = None,
) -> None:
    """`run` is the turn it was said in, so the giver's chat shows it (session_lines.py). Whatever
    the giver says goes with the turn it has open, however it was sent."""
    if run is None and task is not None:
        said_in = tx.execute(
            "SELECT r.id FROM team_tasks t JOIN agent_turns r ON r.session = t.assigner_session"
            " WHERE t.id = ? AND t.assigner = ? AND r.closed = 0 ORDER BY r.id DESC LIMIT 1",
            (task, sender),
        ).fetchone()
        run = said_in["id"] if said_in else None
    tx.execute(
        "INSERT INTO agent_channel (sender, recipient, topic, text, time, untrusted, kind, task,"
        " sender_agent, recipient_agent, state, run)"
        " VALUES (?, NULL, NULL, ?, ?, ?, ?, ?, ?, ?, 'note', ?)",
        (sender, text, _iso(_now()), int(flag), kind, task, sender, recipient, run),
    )


# Budgets of long tasks (A3): tokens only, rolled up over the task's subagents


def over_budget(ctx: Context, root: Any) -> str | None:
    """Why a long task can't spend more now, or None."""
    db = ctx.bus.db
    if root["budget_tokens"] and tree_tokens(db, root["id"]) >= root["budget_tokens"]:
        return f"task {root['id']} used its whole budget of {root['budget_tokens']} tokens."
    daily = root["daily_budget_tokens"]
    if daily and tree_tokens(db, root["id"], today_only=True) >= daily:
        return f"task {root['id']} used today's budget of {daily} tokens. It carries on tomorrow."
    return None


def hold_if_over_budget(ctx: Context, root: Any) -> bool:
    """Holds a long task (and everything below it) that reached a budget, telling the person once
    per limit. True when it's held."""
    db = ctx.bus.db
    if root["budget_tokens"] and tree_tokens(db, root["id"]) >= root["budget_tokens"]:
        reason = "budget_tree"
    elif root["daily_budget_tokens"] and (
        tree_tokens(db, root["id"], today_only=True) >= root["daily_budget_tokens"]
    ):
        reason = "budget_day"
    else:
        return False
    with db.serialized():
        fresh = get(db, root["id"])
        if fresh is None or fresh["state"] in CLOSED or fresh["state"] in STOPPED:
            # Already held: a pause (the person's or the lead's) is never turned into a budget
            # hold, which would lift by itself the next day. Waiting for its subagents is held
            # for the budget like working is.
            return True
        _hold(ctx, fresh, "waiting_budget", reason, by="budget")
    return True


def _hold(ctx: Context, row: Any, state: str, reason: str, by: str) -> None:
    """Holds a task and every open task below it. Running runs stop before their next step
    (run_should_end); nothing new starts until it's resumed."""
    db = ctx.bus.db
    now = _iso(_now())
    below = [r for r in tree(db, row["id"]) if r["id"] != row["id"]]
    key = f"{reason}:{_today()}" if reason == "budget_day" else reason
    told = json.loads(row["told"] or "[]")
    with ctx.bus.unit_of_work() as work:
        work.tx.execute(
            "UPDATE team_tasks SET state = ?, held = ?, held_day = ?, wake = NULL,"
            " paused_from = CASE WHEN state IN ('paused','waiting_budget','waiting_event')"
            " THEN paused_from ELSE state END, held_since = COALESCE(held_since, ?),"
            " updated = ? WHERE id = ?",
            (state, reason, _today(), now, now, row["id"]),
        )
        for child in below:
            if child["state"] in CLOSED or child["state"] in HELD or child["state"] == "reported":
                continue
            work.tx.execute(
                "UPDATE team_tasks SET state = 'paused', held = 'ancestor', paused_from = state,"
                " held_since = COALESCE(held_since, ?), wake = NULL, updated = ? WHERE id = ?",
                (now, now, child["id"]),
            )
        if by == "budget" and key not in told:
            work.tx.execute(
                "UPDATE team_tasks SET told = ? WHERE id = ?",
                (json.dumps([*told, key][-20:]), row["id"]),
            )
            channel.notify(
                ctx,
                work,
                f"Task {row['id']} is waiting: {HELD_BECAUSE[reason]}",
                row["objective"][:200],
                f"/agent/sessions/{row['owner_session']}" if row["owner_session"] else None,
                "agent",
                False,
            )
        work.emit("team.changed", {"task": row["id"]}, source="agent", trace_id=ctx.trace_id)


def _open_children(db: Database, task: int) -> int:
    """What a task handed out that isn't settled. A report waiting to be checked counts: its
    giver is woken for it, so the giver is waiting, not done or stuck."""
    return int(
        db.fetch_all(
            "SELECT COUNT(*) AS n FROM team_tasks WHERE parent = ? AND state IN"
            " ('queued','working','input_required','blocked','paused','waiting_budget',"
            "'waiting_event','reported')",
            (task,),
        )[0]["n"]
    )


def _release(ctx: Context, row: Any, work: Any) -> None:
    """Puts a held task back to where it was, so the trigger loop picks it up."""
    db = ctx.bus.db
    was = row["paused_from"] or "working"
    if was == "waiting_event" and not _open_children(db, row["id"]):
        was = "working"
    if was in HELD:
        was = "working"
    # A task that was working (or waiting to start) needs a run; one waiting for an answer or
    # its subagents waits on.
    wake = OWNER if was in {"queued", "working"} else None
    # Time spent held doesn't count against its due time: the clock stops while it waits.
    due = row["due"]
    if due and row["held_since"]:
        try:
            waited = _now() - datetime.fromisoformat(row["held_since"])
            due = _iso(datetime.fromisoformat(due) + max(waited, timedelta(0)))
        except ValueError:
            pass
    work.tx.execute(
        "UPDATE team_tasks SET state = ?, held = CASE WHEN ? = 'waiting_event' THEN 'subagents'"
        " ELSE NULL END, paused_from = NULL, wake = COALESCE(?, wake), lease_until = NULL,"
        " held_since = NULL, due = ?, updated = ? WHERE id = ?",
        (was, was, wake, due, _iso(_now()), row["id"]),
    )


def pause(ctx: Context, task: int, by: str, why: str = "") -> str:
    with ctx.bus.db.serialized():
        row = get(ctx.bus.db, task)
        if row is None:
            raise CommandError("task.not_found", "That task no longer exists.", 404)
        if row["state"] in CLOSED or row["state"] == "reported":
            return f"Task {task} is {row['state']}, so there's nothing to pause."
        if row["state"] == "paused":
            return f"Task {task} is already paused."
        _hold(ctx, row, "paused", "person" if by == PERSON else "lead", by=by)
        if why.strip():
            with ctx.bus.unit_of_work() as work:
                _message(work.tx, task, "note", by, row["owner"], why.strip()[:2000], False)
    return (
        f"Task {task} paused. Its runs stop before their next step and nothing new starts until "
        "it's resumed or continued."
    )


def _lift_to_usual(ctx: Context, root: Any) -> Any:
    """The person resuming a long task held for its budget, after raising their usual budgets:
    it gets the usual ones where they're more, and is told it can carry on. Their Resume is the
    approval, as raising a budget is theirs alone (2026-12-06)."""
    if root["state"] != "waiting_budget":
        return root
    # Only budgets the person set themselves: the app's own defaults never raise anything.
    if not ctx.bus.db.fetch_all("SELECT 1 FROM agent_defaults WHERE key = ?", (BUDGETS_KEY,)):
        return root
    usual = budget_settings(ctx)
    total = max(root["budget_tokens"], usual.long_task_tokens)
    daily = root["daily_budget_tokens"]
    if daily:
        # The person's usual: a higher daily cap, or none at all when they keep none.
        daily = max(daily, usual.long_task_daily_tokens) if usual.long_task_daily_tokens else None
    if total == root["budget_tokens"] and daily == root["daily_budget_tokens"]:
        return root
    with ctx.bus.unit_of_work() as work:
        work.tx.execute(
            "UPDATE team_tasks SET budget_tokens = ?, daily_budget_tokens = ?, told = '[]'"
            " WHERE id = ?",
            (total, daily, root["id"]),
        )
        raised = f"{total} tokens" + (f", {daily} a day" if daily else "")
        _message(
            work.tx,
            root["id"],
            "note",
            HARNESS,
            root["owner"],
            f"Your budget was raised to {raised}, so you can carry on. Start from your plan and"
            " last checkpoint.",
            False,
        )
        work.emit("team.changed", {"task": root["id"]}, source="person", trace_id=ctx.trace_id)
    return get(ctx.bus.db, root["id"]) or root


def _paused_by_person(db: Database, row: Any, by: str) -> str | None:
    """Only the person lifts a pause they set, on the task or on the long task it's part of."""
    if by == PERSON:
        return None
    root = long_root(db, row)
    for held in (row, root):
        if held is not None and held["state"] == "paused" and held["held"] == "person":
            return (
                f"Not done: the person paused task {held['id']}, so only they can resume it."
                " Tell them in your answer if you think it should carry on."
            )
    return None


def resume(ctx: Context, task: int, by: str, said: str = "Resumed.") -> str:
    db = ctx.bus.db
    with db.serialized():
        row = get(db, task)
        if row is None:
            raise CommandError("task.not_found", "That task no longer exists.", 404)
        if row["state"] not in HELD:
            return f"Task {task} isn't paused or waiting; it's {row['state']}."
        if (refused := _paused_by_person(db, row, by)) is not None:
            return refused
        root = long_root(db, row)
        if root is not None and by == PERSON:
            root = _lift_to_usual(ctx, root)
        if root is not None and (why := over_budget(ctx, root)):
            return f"Not resumed: {why}"
        with ctx.bus.unit_of_work() as work:
            _release(ctx, row, work)
            for child in tree(db, task):
                if (
                    child["id"] != task
                    and child["state"] == "paused"
                    and child["held"] == "ancestor"
                ):
                    _release(ctx, child, work)
            _message(work.tx, task, "note", by, row["owner"], said, False)
            work.emit("team.changed", {"task": task}, source="agent", trace_id=ctx.trace_id)
    return f"Task {task} resumed. It carries on from its last checkpoint."


def stop_tree(ctx: Context, task: int, by: str, why: str = "") -> list[str]:
    """Cancels the task and everything below it. The chats whose runs must stop now come back."""
    db = ctx.bus.db
    with db.serialized():
        rows = tree(db, task)
        if not rows:
            raise CommandError("task.not_found", "That task no longer exists.", 404)
        stopping = []
        for row in rows:
            if row["state"] in CLOSED:
                continue
            cancel(ctx, row["id"], by, why if row["id"] == task else "Its task was stopped.")
            if row["owner_session"]:
                stopping.append(str(row["owner_session"]))
    return stopping


def continue_task(
    ctx: Context,
    task: int,
    by: str,
    note: str = "",
    budget_tokens: int | None = None,
    daily_budget_tokens: int | None = None,
) -> str:
    """Carries on a task with a steering note: delivered at its running run's next step, or
    starting a fresh run from its checkpoint when nothing runs."""
    db = ctx.bus.db
    with db.serialized():
        row = get(db, task)
        if row is None:
            raise CommandError("task.not_found", "That task no longer exists.", 404)
        if row["state"] in CLOSED:
            return f"Task {task} is {row['state']}, so it can't be continued."
        if (refused := _paused_by_person(db, row, by)) is not None:
            return refused
        if budget_tokens or daily_budget_tokens:
            if by != PERSON:
                return "Not done: only the person can raise a task's budget."
            settings = ctx.config.team
            for asked in (budget_tokens, daily_budget_tokens):
                if asked and not (
                    settings.task_token_budget_min <= asked <= settings.long_task_token_budget_max
                ):
                    return (
                        f"Not done: a budget must be between {settings.task_token_budget_min} and"
                        f" {settings.long_task_token_budget_max} tokens."
                    )
            with ctx.bus.unit_of_work() as work:
                work.tx.execute(
                    "UPDATE team_tasks SET budget_tokens = COALESCE(?, budget_tokens),"
                    " daily_budget_tokens = COALESCE(?, daily_budget_tokens), told = '[]'"
                    " WHERE id = ?",
                    (budget_tokens, daily_budget_tokens, task),
                )
            row = get(db, task) or row
        root = long_root(db, row)
        if root is not None and by == PERSON and not budget_tokens and not daily_budget_tokens:
            root = _lift_to_usual(ctx, root)
            row = get(db, task) or row
        if root is not None and (why := over_budget(ctx, root)):
            if note.strip():
                with ctx.bus.unit_of_work() as work:
                    _message(work.tx, task, "note", by, row["owner"], note.strip()[:2000], False)
            return f"Not continued: {why} The note is kept for when it carries on."
        with ctx.bus.unit_of_work() as work:
            if note.strip():
                _message(work.tx, task, "note", by, row["owner"], note.strip()[:2000], False)
            if (budget_tokens or daily_budget_tokens) and row["state"] == "waiting_budget":
                raised = (
                    f"{budget_tokens} tokens"
                    if budget_tokens
                    else f"{daily_budget_tokens} tokens a day"
                )
                _message(
                    work.tx,
                    task,
                    "note",
                    HARNESS,
                    row["owner"],
                    f"Your budget was raised to {raised}, so you can carry on."
                    " Start from your plan and last checkpoint.",
                    False,
                )
            if row["state"] == "reported" and row["long_running"]:
                # Continuing a reported long task sends it back to work, with the note.
                work.tx.execute(
                    "UPDATE team_tasks SET state = 'working', wake = ?, held = NULL,"
                    " updated = ? WHERE id = ?",
                    (OWNER, _iso(_now()), task),
                )
            if row["state"] in HELD:
                _release(ctx, row, work)
                for child in tree(db, task):
                    if (
                        child["id"] != task
                        and child["state"] == "paused"
                        and child["held"] == "ancestor"
                    ):
                        _release(ctx, child, work)
            if row["state"] in HELD | {"blocked"} or row["state"] == "working":
                # Woken with the note; a live run takes it at its next step instead.
                work.tx.execute(
                    "UPDATE team_tasks SET wake = ?, failure = CASE WHEN state = 'blocked'"
                    " THEN NULL ELSE failure END, state = CASE WHEN state IN"
                    " ('blocked','waiting_event') THEN 'working' ELSE state END, held ="
                    " CASE WHEN state = 'waiting_event' THEN NULL ELSE held END,"
                    " updated = ? WHERE id = ?",
                    (OWNER, _iso(_now()), task),
                )
            work.emit("team.changed", {"task": task}, source="agent", trace_id=ctx.trace_id)
    if row["state"] == "reported" and not row["long_running"]:
        # Nothing runs for a reported task until its report is judged: say so, don't claim it goes on.
        return (
            f"Task {task} has already reported, so nothing runs now"
            + (" (the note is kept on it)" if note.strip() else "")
            + ". Accept its report, or send it back with what to change."
        )
    return f"Task {task} continues" + (" with your note." if note.strip() else ".")


def resume_new_day(ctx: Context) -> None:
    """Long tasks waiting for today's budget carry on once it's a new day (checked by the trigger
    loop's regular look at open tasks)."""
    db = ctx.bus.db
    for row in db.fetch_all(
        "SELECT * FROM team_tasks WHERE state = 'waiting_budget' AND held = 'budget_day'"
        " AND (held_day IS NULL OR held_day < ?)",
        (_today(),),
    ):
        resume(
            ctx,
            row["id"],
            HARNESS,
            "A new day: today's budget is fresh, so you can carry on. Start from your plan and"
            " last checkpoint.",
        )


# Plan and checkpoint (A2): what a fresh run of a long task starts from


def update_plan(ctx: Context, session: str, steps: list[dict[str, Any]]) -> str:
    db = ctx.bus.db
    row = session_task(db, session) or long_task_of_session(db, session)
    if row is None or row["state"] in CLOSED:
        return "Not done: this chat isn't doing a task, so there's no plan to keep."
    if not steps:
        return "Not done: give the steps, each with text and a state (pending, in_progress, done)."
    try:
        plan = [TaskPlanStep.model_validate(step) for step in steps[:PLAN_STEPS_MAX]]
    except ValueError as error:
        return f"Not done: {error}. Each step needs text and a state: pending, in_progress or done."
    if sum(step.state == "in_progress" for step in plan) > 1:
        return "Not done: only one step can be in progress at a time."
    with ctx.bus.unit_of_work() as work:
        work.tx.execute(
            "UPDATE team_tasks SET plan = ?, updated = ? WHERE id = ?",
            (json.dumps([step.model_dump() for step in plan]), _iso(_now()), row["id"]),
        )
        work.emit("team.changed", {"task": row["id"]}, source="agent", trace_id=ctx.trace_id)
    done = sum(step.state == "done" for step in plan)
    return f"Plan saved: {done} of {len(plan)} steps done."


def save_checkpoint(
    ctx: Context,
    session: str,
    summary: str,
    next_steps: list[str],
    artifacts: list[str],
    automatic: bool = False,
) -> str:
    db = ctx.bus.db
    row = session_task(db, session) or long_task_of_session(db, session)
    if row is None or row["state"] in CLOSED:
        return "Not done: this chat isn't doing a task, so there's nothing to checkpoint."
    if not summary.strip():
        return "Not done: say what's done and what you learned in the summary."
    point = TaskCheckpoint(
        summary=summary.strip()[:4000],
        next_steps=[str(step)[:300] for step in next_steps][:20],
        artifacts=[str(item)[:300] for item in artifacts][:20],
        time=_iso(_now()),
        automatic=automatic,
    )
    with ctx.bus.unit_of_work() as work:
        work.tx.execute(
            "UPDATE team_tasks SET checkpoint = ?, updated = ? WHERE id = ?",
            (point.model_dump_json(), _iso(_now()), row["id"]),
        )
        work.emit("team.changed", {"task": row["id"]}, source="agent", trace_id=ctx.trace_id)
    return "Checkpoint saved. The next run starts from it."


def plan_text(row: Any) -> str:
    steps = [TaskPlanStep.model_validate(step) for step in json.loads(row["plan"] or "[]")]
    if not steps:
        return "Plan: none yet. Make one with update_plan before you start."
    mark = {"pending": "[ ]", "in_progress": "[>]", "done": "[x]"}
    return "Plan:\n" + "\n".join(
        f"{mark[step.state]} {step.text}" + (f" ({step.note})" if step.note else "")
        for step in steps
    )


def checkpoint_text(row: Any) -> str:
    if not row["checkpoint"]:
        return "Last checkpoint: none yet. This is the first run."
    point = TaskCheckpoint.model_validate_json(row["checkpoint"])
    lines = [f"Last checkpoint ({clock.local(point.time)}): {point.summary}"]
    if point.next_steps:
        lines.append("Next: " + "; ".join(point.next_steps))
    if point.artifacts:
        lines.append("Saved: " + ", ".join(point.artifacts))
    return "\n".join(lines)


# The start of a long text kept in the context; the whole of it goes to a file beside it.
PREVIEW_CHARS = 4000


def root_task(db: Database, task: int) -> int:
    """The task at the top of this one's tree: the one the person or a lead first gave."""
    seen = {task}
    while True:
        rows = db.fetch_all("SELECT parent FROM team_tasks WHERE id = ?", (task,))
        parent = rows[0]["parent"] if rows else None
        if parent is None or parent in seen:
            return task
        seen.add(parent)
        task = int(parent)


def task_folder(ctx: Context, session: str) -> Path | None:
    """The folder every agent on one task tree shares, or None for a session on no task. Before
    it, each run had its own scratch folder, so a lead couldn't open the file a member reported
    (task 34's debate, 2026-12-13)."""
    rows = ctx.bus.db.fetch_all(
        "SELECT task FROM team_task_sessions WHERE session = ? ORDER BY task DESC LIMIT 1",
        (session,),
    )
    if not rows:
        return None
    return scratch_folder(ctx.config.home, f"task-{root_task(ctx.bus.db, int(rows[0]['task']))}")


def work_folder(ctx: Context, session: str) -> Path:
    """Where a session's relative paths start: its task tree's shared folder, else its own."""
    return task_folder(ctx, session) or scratch_folder(ctx.config.home, session)


def keep_whole(ctx: Context, session: str, text: str, kind: str, name: str) -> str:
    """A long text saved whole in a file; what stays in the context is its start and the file.
    Nothing is cut: the agent reads on with read_file, page by page."""
    path = work_folder(ctx, session) / kind / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, "utf-8")
    return (
        f"{text[:PREVIEW_CHARS]}\n[{len(text):,} characters in all; the whole of it is in {path}."
        f' Read on with read_file path="{path}" offset={PREVIEW_CHARS}, or search it with'
        " run_command grep.]"
    )


def fresh_text(db: Database, row: Any) -> tuple[str, int]:
    """What a fresh run of a long task is sent (decision 5): the contract, the plan, the last
    checkpoint, and only what's new since the last run: reports of its subagents and notes. Not
    the earlier runs' messages. Also the newest message id it covers."""
    news = db.fetch_all(
        "SELECT c.id, c.kind, c.sender_agent, c.text, c.task, c.untrusted FROM agent_channel c"
        " WHERE c.id > ? AND ((c.task = ? AND c.kind IN ('note','answer'))"
        " OR (c.task IN (SELECT id FROM team_tasks WHERE parent = ?) AND c.kind = 'report'))"
        " ORDER BY c.id",
        (row["news_seen"], row["id"], row["id"]),
    )
    lines = [contract_text(db, row, with_thread=False), plan_text(row), checkpoint_text(row)]
    children = db.fetch_all(
        "SELECT id, state, objective FROM team_tasks WHERE parent = ? ORDER BY id", (row["id"],)
    )
    if children:
        lines.append(
            "Its subagents and tasks:\n"
            + "\n".join(f"- {c['id']} ({c['state']}): {c['objective'][:120]}" for c in children)
        )
    if news:
        said = "\n".join(
            f"- {n['kind']} on task {n['task']} from {who(db, n['sender_agent'])}: {n['text']}"
            for n in news
        )
        lines.append("New since the last run:\n" + said)
    lines.append(
        "Work from this, not from memory. Keep the plan current with update_plan. Before this run"
        " ends, save a checkpoint with save_checkpoint: what's done, what you learned, what's"
        " next. When subagents are working, end the run: their reports start the next one."
    )
    text = "\n\n".join(lines)
    flagged = row["untrusted"] or any(n["untrusted"] for n in news)
    newest = max([row["news_seen"], *(int(n["id"]) for n in news)])
    return (untrusted(text) if flagged else text), newest


def after_run(ctx: Context, session: str, turn: int, said: str, error: str | None) -> None:
    """After a run of a long task: a checkpoint if the run didn't save one, and the task waits for
    its subagents rather than counting as ended without a report."""
    db = ctx.bus.db
    doing = session_task(db, session)
    root = long_root(db, doing) if doing is not None else None
    # Its last step may have used the rest of the budget: held now, not at the next wake.
    if root is not None and root["state"] not in CLOSED:
        hold_if_over_budget(ctx, root)
    row = long_task_of_session(db, session)
    if row is None or row["state"] in CLOSED:
        return
    started = db.fetch_all("SELECT created FROM agent_turns WHERE id = ?", (turn,))
    since = started[0]["created"] if started else ""
    point = json.loads(row["checkpoint"]) if row["checkpoint"] else None
    if point is None or point.get("time", "") < since:
        calls = db.fetch_all(
            "SELECT tool, status FROM tool_calls WHERE session = ? AND started >= ? ORDER BY id",
            (session, since),
        )
        steps = ", ".join(f"{c['tool']} ({c['status']})" for c in calls[-15:]) or "no tools"
        last = (said.strip()[:1200] + " " if said.strip() else "") + f"Steps: {steps}."
        if error:
            last += f" The run ended early: {error[:300]}"
        # The agent's own summary stays; only what the last run did is added (or replaced).
        before = str(point.get("summary", "")).split(LAST_RUN)[0].strip() if point else ""
        save_checkpoint(
            ctx,
            session,
            f"{before}{LAST_RUN}{last}" if before else last,
            list(point.get("next_steps", [])) if point else [],
            list(point.get("artifacts", [])) if point else [],
            automatic=True,
        )
    row = get(db, row["id"]) or row
    if row["state"] == "working" and not row["wake"] and _open_children(db, row["id"]):
        with ctx.bus.unit_of_work() as work:
            work.tx.execute(
                "UPDATE team_tasks SET state = 'waiting_event', held = 'subagents',"
                " lease_until = NULL, updated = ? WHERE id = ? AND state = 'working'"
                " AND wake IS NULL"
                # The next report's run can start as this one closes. The task is that run's now:
                # set aside here, it ended before reading the report, and the report was lost.
                " AND NOT EXISTS (SELECT 1 FROM agent_turns WHERE id = team_tasks.owner_turn"
                " AND id != ? AND closed = 0)",
                (_iso(_now()), row["id"], turn),
            )
            work.emit("team.changed", {"task": row["id"]}, source="agent", trace_id=ctx.trace_id)


def take_back(tx: Any, turn: int) -> None:
    """A run that never got a model is gone: whoever it was started for is woken again."""
    run = tx.execute("SELECT origin, cause FROM agent_turns WHERE id = ?", (turn,)).fetchone()
    if run is None or not str(run["cause"] or "").startswith("task:"):
        return
    whose = {TASK_ORIGIN: OWNER, "task-report": ASSIGNER}.get(run["origin"])
    if whose is not None:
        # Its giver hasn't heard after all.
        tx.execute("UPDATE session_lines SET turn = NULL, place = 'end' WHERE turn = ?", (turn,))
        tx.execute(
            "UPDATE team_tasks SET wake = COALESCE(wake, ?), updated = ? WHERE id = ?"
            " AND state NOT IN ('verified','rejected','canceled')",
            (whose, _iso(_now()), int(run["cause"].removeprefix("task:"))),
        )


def mark_news_seen(tx: Any, task: int, newest: int) -> None:
    tx.execute("UPDATE team_tasks SET news_seen = MAX(news_seen, ?) WHERE id = ?", (newest, task))


# Messages on a task


def message(ctx: Context, **values: Any) -> str:
    with ctx.bus.db.serialized():
        return _message_on(ctx, **values)


def no_task(task: int) -> str:
    """A task id that doesn't exist: a failure like any other, with where to find the right one."""
    return results.not_done(
        f"there's no task {task}",
        "not_found",
        next_move="Your open tasks are listed under This run; use one of those ids.",
    )


def _message_on(ctx: Context, *, session: str, sender: str, task: int, kind: str, text: str) -> str:
    db = ctx.bus.db
    row = get(db, task)
    if row is None:
        return no_task(task)
    if row["state"] in CLOSED:
        return f"Not done: task {task} is {row['state']}, so nothing more can be said on it."
    text = text.strip()
    if not text:
        return "Say something: the message is empty."
    is_untrusted = bool(
        db.fetch_all("SELECT 1 FROM agent_sessions WHERE id = ? AND untrusted = 1", (session,))
    )
    is_owner = row["owner_session"] == session
    is_assigner = row["assigner_session"] == session
    if kind == "ask" and is_owner and row["state"] == "input_required":
        # Asking again sends nothing new, and must not count towards the loop limit.
        return "Already asked. End this run now: the answer comes in a new message."
    if kind == "note" and is_assigner and row["state"] == "input_required":
        # A reply to a question is the answer, whatever it was sent as, or the asker never wakes.
        kind = "answer"
    if kind == "ask":
        if not is_owner:
            return "Not done: only the agent doing the task can ask about it. Use team_assign to ask someone else."
        if row["assigner"] == PERSON:
            return "The person gave this task. Ask them with ask_user instead."
        state, wake, recipient = "input_required", ASSIGNER, row["assigner"]
    elif kind == "answer":
        if not is_assigner:
            return "Not done: only the agent that gave the task can answer on it."
        if row["state"] not in {"input_required", "blocked", "reported"}:
            return f"Not done: task {task} isn't waiting for an answer. Use note to add something."
        # A question can come back as a report, or wait past the due time or into a pause. The
        # answer still reaches the agent, and the task carries on.
        state, wake, recipient = "working", OWNER, row["owner"]
    elif kind == "note":
        if not (is_owner or is_assigner):
            return "Only the two agents on this task can write on it."
        state, wake, recipient = row["state"], None, row["assigner"] if is_owner else row["owner"]
    else:
        return "kind must be ask, answer or note."
    with ctx.bus.unit_of_work() as work:
        _message(work.tx, task, kind, sender, recipient, text, is_untrusted, _open_run(db, session))
        work.tx.execute(
            "UPDATE team_tasks SET state = ?, wake = COALESCE(?, wake), untrusted = MAX(untrusted, ?),"
            " updated = ? WHERE id = ?",
            (state, wake, int(is_untrusted), _iso(_now()), task),
        )
        if kind == "answer" and row["state"] != "input_required":
            work.tx.execute(
                "UPDATE team_tasks SET failure = NULL, due = ? WHERE id = ?",
                (_iso(_now() + timedelta(minutes=ctx.config.team.task_due_minutes)), task),
            )
        work.emit("team.changed", {"task": task}, source="agent", trace_id=ctx.trace_id)
    if kind == "ask":
        return "Asked. This run ends here; the answer comes in a new message."
    if kind == "answer":
        return (
            f"Answered. {cards.name(db, row['owner'])} carries on with task {task}. Don't verify "
            "or report it: wait for their report."
        )
    return "Noted."


ANSWERED = {"reported", "input_required", "blocked", "failed", "canceled"}
GIVEN = re.compile(r"^Task (\d+) given to ")


def await_result(
    ctx: Context,
    given: str,
    seconds: float,
    stopped: threading.Event | None = None,
    poll: float = 0.5,
) -> str:
    """Waits for a task just given, so a quick job's result comes back in the assigner's own turn.

    The assigner is never woken while its turn is running, so taking the wake-up here is safe:
    whatever this returns, the assigner won't be told again. Past the wait, the task carries on
    and the assigner is woken when it reports, as before. Stop ends the wait at once."""
    found = GIVEN.match(given)
    if found is None or seconds <= 0:
        return given
    return wait_for(ctx, int(found.group(1)), seconds, stopped, poll) or given


def wait_for(
    ctx: Context,
    task: int,
    seconds: float,
    stopped: threading.Event | None = None,
    poll: float = 0.5,
) -> str | None:
    """The assigner's news on a task once it reports, asks or stops, or that it's still being
    worked on. None when there's nothing to add."""
    if seconds <= 0:
        return None
    db = ctx.bus.db
    stopped = stopped or threading.Event()
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline and not stopped.is_set():
        row = get(db, task)
        if row is None:
            return None
        if row["state"] in ANSWERED and row["wake"] == ASSIGNER:
            with ctx.bus.unit_of_work() as work:
                taken = work.tx.execute(
                    "UPDATE team_tasks SET wake = NULL WHERE id = ? AND wake = ?", (task, ASSIGNER)
                ).rowcount
                # What came back is no more trusted than what it was built from.
                if taken and row["untrusted"]:
                    work.tx.execute(
                        "UPDATE agent_sessions SET untrusted = 1 WHERE id = ?",
                        (row["assigner_session"],),
                    )
                if taken:
                    work.emit("team.changed", {"task": task}, source="agent", trace_id=ctx.trace_id)
            if taken:
                return report_text(db, get(db, task) or row)
            return None
        if row["state"] == "canceled":
            why = f" {row['verdict']}" if row["verdict"] else ""
            return (
                f"Task {task} was stopped before it finished, so nothing comes back from it.{why}"
                " Don't give it again unless you're asked to."
            )
        stopped.wait(poll)
    latest = get(db, task)
    owner = cards.name(db, latest["owner"]) if latest is not None else "The agent"
    return (
        f"Task {task} is still being worked on by {owner}. End your turn: you'll get a new "
        "message when it reports or asks something. Tell the person it's in hand."
    )


def pause_for_repeat(ctx: Context, session: str, what: str) -> None:
    """A run repeated one call with the same answer (tools.REPEATS): its task waits for whoever
    gave it, who can steer, retry or cancel. With no agent to ask, the person is asked."""
    row = session_task(ctx.bus.db, session)
    working = row is not None and row["state"] in {"queued", "working"}
    with ctx.bus.unit_of_work() as work:
        if row is not None and working:
            work.tx.execute(
                "UPDATE team_tasks SET state = 'blocked', failure = 'loop', wake = ?, updated = ?"
                " WHERE id = ?",
                (ASSIGNER, _iso(_now()), row["id"]),
            )
            work.emit("team.changed", {"task": row["id"]}, source="agent", trace_id=ctx.trace_id)
        if row is None or not working or row["assigner"] == PERSON:
            who = cards.name(ctx.bus.db, row["owner"]) if row is not None else "An agent"
            channel.notify(
                ctx,
                work,
                f"{who} did the same thing three times with the same answer ({what}), so it"
                " paused. Tell it how to go on.",
                "",
                "/agents?tab=tasks" if working else f"/agent/sessions/{session}",
                "agent",
                False,
            )


# Closing


def close(ctx: Context, **values: Any) -> str:
    with ctx.bus.db.serialized():
        return _close(ctx, **values)


def _close(
    ctx: Context,
    *,
    session: str,
    sender: str,
    task: int,
    action: str,
    outcome: str,
    evidence: list[str],
) -> str:
    db = ctx.bus.db
    row = get(db, task)
    if row is None:
        return no_task(task)
    is_owner = row["owner_session"] == session
    is_assigner = row["assigner_session"] == session and not is_owner
    now = _iso(_now())
    if action == "report":
        if not is_owner:
            return "Not done: only the agent doing the task can report it. Wait for its report."
        if row["state"] not in {"working", "input_required"}:
            return f"Not done: task {task} is {row['state']}, so it can't be reported now."
        if not outcome.strip():
            return "A report needs an outcome: what you did and what you found."
        waiting = ctx.bus.db.fetch_all(
            "SELECT id, state FROM team_tasks WHERE parent = ? AND state NOT IN"
            " ('verified','rejected','failed','canceled') ORDER BY id",
            (task,),
        )
        if waiting:
            # A late report would otherwise wake it after it reported, and reopen it.
            listed = ", ".join(f"{w['id']} ({w['state']})" for w in waiting)
            return (
                f"Not done: what task {task} handed out isn't finished: {listed}. Check each report"
                " with team_close (verify or reject), or stop what you no longer need with"
                " team_close cancel, then report."
            )
        # Never cut: a long report is kept whole in the task's folder, and its giver gets the
        # start and the file. Cut reports were rejected as unfinished (task 34, 2026-12-13).
        cut = outcome.strip()
        if len(cut) > ctx.config.agent.max_tool_output_chars:
            cut = keep_whole(ctx, session, cut, "reports", f"task-{task}.md")
        # A file named by a relative path becomes its full path, so anyone can open it.
        folder = work_folder(ctx, session)
        evidence = [str(folder / item) if (folder / item).is_file() else item for item in evidence]
        # [task:N] is one of the person's tasks. This work's own number would cite an unrelated one.
        own = f"[task:{task}]"
        cut = cut.replace(own, "").strip() or cut
        evidence = [item for item in evidence if item.strip() not in {own, own[1:-1]}]
        is_untrusted = bool(
            db.fetch_all("SELECT 1 FROM agent_sessions WHERE id = ? AND untrusted = 1", (session,))
        )
        with ctx.bus.unit_of_work() as work:
            work.tx.execute(
                "UPDATE team_tasks SET state = 'reported', outcome = ?, evidence = ?, wake = ?,"
                " untrusted = MAX(untrusted, ?), updated = ? WHERE id = ?",
                (cut, json.dumps(evidence[:20]), ASSIGNER, int(is_untrusted), now, task),
            )
            _message(work.tx, task, "report", sender, row["assigner"], cut, is_untrusted)
            work.emit("team.changed", {"task": task}, source="agent", trace_id=ctx.trace_id)
        return "Reported. The agent that gave it will check it. You can end this run."
    if action in {"verify", "reject"}:
        if is_owner:
            return "Not done: you did this task, so someone else must check it."
        if not is_assigner:
            return "Not done: only the agent that gave the task can verify or reject it."
        # A follow-up on the same work reopens it, in the chat that did it.
        reopened = action == "reject" and row["state"] == "verified"
        if row["state"] != "reported" and not reopened:
            return (
                f"Not done: task {task} is {row['state']}. Only a reported task can be verified "
                "or rejected. Wait for the report."
            )
        if action == "reject" and (reopened or not _rejected_before(db, task)):
            return _send_back(ctx, row, sender, outcome, _open_run(db, session))
        state = "verified" if action == "verify" else "rejected"
        with ctx.bus.unit_of_work() as work:
            work.tx.execute(
                "UPDATE team_tasks SET state = ?, verdict = ?, wake = NULL, updated = ? WHERE id = ?",
                (state, outcome.strip()[:2000] or None, now, task),
            )
            _message(work.tx, task, action, sender, row["owner"], outcome.strip() or state, False)
            work.emit("team.changed", {"task": task}, source="agent", trace_id=ctx.trace_id)
        if state == "verified":
            return (
                f"Task {task} verified. If they later want this same work changed, reject it with"
                " the change: it reopens where it was done."
            )
        return f"Task {task} {state}."
    if action == "cancel":
        if not is_assigner:
            return "Not done: only the agent that gave the task, or the person, can cancel it."
        return cancel(ctx, task, sender, outcome)
    return "action must be report, verify, reject or cancel."


def _rejected_before(db: Database, task: int) -> bool:
    return bool(
        db.fetch_all("SELECT 1 FROM agent_channel WHERE task = ? AND kind = 'reject'", (task,))
    )


def _send_back(ctx: Context, row: Any, sender: str, why: str, run: int | None) -> str:
    """The first reject sends the work back with the reason, as a giver rejecting expects a redo.
    A second reject closes the task."""
    why = why.strip()
    if not why:
        return "Not done: say what's wrong or missing, so it can be redone."
    task = row["id"]
    due = _iso(_now() + timedelta(minutes=ctx.config.team.task_due_minutes))
    with ctx.bus.unit_of_work() as work:
        work.tx.execute(
            "UPDATE team_tasks SET state = 'working', wake = ?, failure = NULL, due = ?,"
            " updated = ? WHERE id = ?",
            (OWNER, due, _iso(_now()), task),
        )
        _message(work.tx, task, "reject", sender, row["owner"], why[:2000], False, run)
        work.emit("team.changed", {"task": task}, source="agent", trace_id=ctx.trace_id)
    return (
        f"Sent back to {cards.name(ctx.bus.db, row['owner'])} to redo, with your reason. Wait for "
        "the new report. Rejecting it again closes the task."
    )


def cancel(ctx: Context, task: int, by: str, why: str = "") -> str:
    row = get(ctx.bus.db, task)
    if row is None:
        raise CommandError("task.not_found", "That task no longer exists.", 404)
    if row["state"] in CLOSED:
        return f"Task {task} was already {row['state']}."
    with ctx.bus.unit_of_work() as work:
        work.tx.execute(
            "UPDATE team_tasks SET state = 'canceled', verdict = ?, wake = NULL, updated = ? WHERE id = ?",
            (why.strip()[:2000] or None, _iso(_now()), task),
        )
        _message(work.tx, task, "cancel", by, row["owner"], why.strip() or "Canceled.", False)
        work.emit("team.changed", {"task": task}, source="agent", trace_id=ctx.trace_id)
    return f"Task {task} canceled."


def retry(ctx: Context, task: int) -> None:
    row = get(ctx.bus.db, task)
    if row is None:
        raise CommandError("task.not_found", "That task no longer exists.", 404)
    if row["state"] not in {"blocked", "failed", "rejected"}:
        raise CommandError(
            "task.not_retryable", "Only a blocked, failed or rejected task can be retried.", 409
        )
    with ctx.bus.unit_of_work() as work:
        work.tx.execute(
            "UPDATE team_tasks SET state = 'queued', failure = NULL, attempts = 0, wake = ?,"
            " owner_session = NULL, owner_turn = NULL, due = ?, updated = ? WHERE id = ?",
            (
                OWNER,
                _iso(_now() + timedelta(minutes=ctx.config.team.task_due_minutes)),
                _iso(_now()),
                task,
            ),
        )
        work.emit("team.changed", {"task": task}, source="person", trace_id=ctx.trace_id)


def note_from_person(ctx: Context, task: int, text: str) -> None:
    row = get(ctx.bus.db, task)
    if row is None:
        raise CommandError("task.not_found", "That task no longer exists.", 404)
    if row["state"] in CLOSED:
        raise CommandError("task.closed", f"That task is {row['state']}.", 409)
    with ctx.bus.unit_of_work() as work:
        _message(work.tx, task, "note", PERSON, row["owner"], text.strip(), False)
        # Delivered at its next run. A waiting or blocked task starts again with it.
        work.tx.execute(
            "UPDATE team_tasks SET wake = ?, state = CASE WHEN state = 'blocked' THEN 'working' ELSE state END,"
            " failure = CASE WHEN state = 'blocked' THEN NULL ELSE failure END, updated = ? WHERE id = ?",
            (OWNER, _iso(_now()), task),
        )
        work.emit("team.changed", {"task": task}, source="person", trace_id=ctx.trace_id)


# A message in the agent's own chat is kept on the task, cut here: the chat has all of it.
SAID_MOST = 2000


def person_writes(ctx: Context, row: Any) -> Any:
    """Before the person's own message starts a run in a task's chat: a pause ends, since writing
    to the agent is asking it to carry on. A budget that's used up is said, not passed over."""
    if row["state"] not in STOPPED:
        return row
    root = _lift_to_usual(ctx, long_root(ctx.bus.db, row) or row)
    if root["state"] == "waiting_budget" and (why := over_budget(ctx, root)):
        raise CommandError("task.budget", why[0].upper() + why[1:], 409)
    resume(ctx, row["id"], PERSON)
    return get(ctx.bus.db, row["id"]) or row


def person_wrote(
    tx: Any, row: Any, text: str, session: str, turn: int, lease: str, due: str
) -> None:
    """The person wrote in the chat of the agent doing this task, and this run answers them. The
    task is at work again, whatever it was: an open question is answered by it, and a finished
    task reports a second time. What was said is kept on the task, so its giver sees it."""
    said = text.strip()
    kind = "answer" if row["state"] == "input_required" else "note"
    _message(
        tx,
        row["id"],
        kind,
        PERSON,
        row["owner"],
        said if len(said) <= SAID_MOST else said[: SAID_MOST - 1] + "…",
        False,
    )
    # This run is started by it, so it isn't delivered a second time as a note.
    tx.execute(
        "UPDATE agent_channel SET read_by = ? WHERE id = last_insert_rowid()",
        (json.dumps([session]),),
    )
    now = _iso(_now())
    tx.execute(
        "UPDATE team_tasks SET state = 'working', wake = NULL, failure = NULL, held = NULL,"
        " verdict = NULL, owner_turn = ?, lease_until = ?, due = ?, updated = ?,"
        " news_seen = MAX(news_seen, (SELECT MAX(id) FROM agent_channel)) WHERE id = ?",
        (turn, lease, due, now, row["id"]),
    )
    # Whoever handed it out may be done too. They're waiting again, so the new result goes all
    # the way up instead of stopping at a task that was already closed.
    above = row["parent"]
    while above:
        found = tx.execute("SELECT * FROM team_tasks WHERE id = ?", (above,)).fetchone()
        if found is None or found["state"] not in {"reported", "verified", "rejected"}:
            break
        waits = ("waiting_event", "subagents") if found["long_running"] else ("working", None)
        tx.execute(
            "UPDATE team_tasks SET state = ?, held = ?, wake = NULL, failure = NULL,"
            " verdict = NULL, lease_until = NULL, due = ?, updated = ? WHERE id = ?",
            (*waits, due, now, above),
        )
        above = found["parent"]


def news_coming(db: Database, task: int) -> bool:
    """Something this task handed out is still at work, or has news its giver hasn't had yet."""
    return bool(
        db.fetch_all(
            "SELECT 1 FROM team_tasks WHERE parent = ? AND (state IN ('queued','working','paused',"
            "'waiting_budget','waiting_event') OR (wake = ? AND state IN"
            " ('reported','input_required','blocked'))) LIMIT 1",
            (task, ASSIGNER),
        )
    )


def settle_parts(ctx: Context, row: Any) -> None:
    """An installed lead's answer is its result, built on what it handed out. A report it read
    without closing counts as used, and what it stopped waiting for is closed, or its own result
    could never go up."""
    db = ctx.bus.db
    if news_coming(db, row["id"]):
        return
    for part in db.fetch_all(
        "SELECT id, owner, state FROM team_tasks WHERE parent = ? AND state IN"
        " ('reported','input_required','blocked')",
        (row["id"],),
    ):
        used = part["state"] == "reported"
        state = (
            "verified" if used else "canceled" if part["state"] == "input_required" else "failed"
        )
        said = "Used in its result." if used else "Its result was given without this."
        with ctx.bus.unit_of_work() as work:
            work.tx.execute(
                "UPDATE team_tasks SET state = ?, updated = ? WHERE id = ?",
                (state, _iso(_now()), part["id"]),
            )
            _message(
                work.tx,
                part["id"],
                "verify" if used else "cancel",
                row["owner"],
                part["owner"],
                said,
                False,
            )
            work.emit("team.changed", {"task": part["id"]}, source="agent", trace_id=ctx.trace_id)


def take_notes(ctx: Context, session: str) -> str:
    """What a task's run is told at its next step: notes it hasn't seen yet, and once, when its
    long task's budget is nearly used, to wrap up and save a checkpoint."""
    notes = _new_notes(ctx, session)
    near = budget_near_note(ctx, session)
    return "\n\n".join(part for part in (notes, near) if part)


def budget_near_note(ctx: Context, session: str) -> str:
    """Tells a long task's run, once per limit (and once a day for the daily one), that its budget
    is nearly used: finish the step in hand, save a checkpoint, and end the run. When the budget
    is back (a new day, or the person raises it) the next run is told it can carry on."""
    db = ctx.bus.db
    row = session_task(db, session)
    root = long_root(db, row) if row is not None else long_task_of_session(db, session)
    if root is None or root["state"] in CLOSED or root["state"] in STOPPED:
        return ""
    near: list[tuple[str, int, int]] = []
    spent = tree_tokens(db, root["id"])
    if root["budget_tokens"] and spent >= BUDGET_NEAR * root["budget_tokens"]:
        near.append(("near_tree", spent, root["budget_tokens"]))
    daily = root["daily_budget_tokens"]
    if daily:
        today = tree_tokens(db, root["id"], today_only=True)
        if today >= BUDGET_NEAR * daily:
            near.append((f"near_day:{_today()}", today, daily))
    with db.serialized():
        fresh = get(db, root["id"]) or root
        told = json.loads(fresh["told"] or "[]")
        new = [item for item in near if item[0] not in told]
        if not new:
            return ""
        with db.transaction() as tx:
            tx.execute(
                "UPDATE team_tasks SET told = ? WHERE id = ?",
                (json.dumps([*told, *(key for key, _, _ in new)][-20:]), root["id"]),
            )
    key, used, limit = new[0]
    which = "today's budget" if key.startswith("near_day") else "its whole budget"
    return (
        f"Budget: task {root['id']} has used {used} of {which} ({limit} tokens). Finish the step"
        " in hand, save a checkpoint with save_checkpoint (what's done, what you found, what's"
        " next), then end this run. You'll be told when you can carry on."
    )


def _new_notes(ctx: Context, session: str) -> str:
    """Notes for the task this session is doing that it hasn't seen yet, delivered at its next
    step. Once seen here, the task needn't wake for them after the run."""
    db = ctx.bus.db
    row = session_task(db, session)
    if row is None or row["state"] in CLOSED:
        return ""
    rows = db.fetch_all(
        "SELECT id, kind, sender_agent, text, untrusted, read_by FROM agent_channel"
        " WHERE task = ? AND kind IN ('note', 'answer') AND recipient_agent = ? ORDER BY id",
        (row["id"], row["owner"]),
    )
    fresh = [r for r in rows if session not in json.loads(r["read_by"] or "[]")]
    if not fresh:
        return ""
    with db.transaction() as tx:
        for note in fresh:
            seen = [*json.loads(note["read_by"] or "[]"), session]
            tx.execute(
                "UPDATE agent_channel SET read_by = ? WHERE id = ?", (json.dumps(seen), note["id"])
            )
        tx.execute(
            "UPDATE team_tasks SET wake = NULL WHERE id = ? AND wake = ?", (row["id"], OWNER)
        )
    lines = "\n".join(
        f"- {n['kind']} from {who(db, n['sender_agent'])}: {n['text']}" for n in fresh
    )
    text = f"New note on task {row['id']}, take it into account:\n{lines}"
    return untrusted(text) if any(n["untrusted"] for n in fresh) else text


# What a run is told


def contract_text(db: Database, row: Any, with_thread: bool = True) -> str:
    """The task as the owner sees it: the contract, then everything said on it so far."""
    giver = cards.name(db, row["assigner"]) if row["assigner"] != PERSON else "the person"
    if row["subagent"]:
        giver = "your lead (another run of you)"
    refs = json.loads(row["refs"])
    due = f" Due: {clock.local(row['due'])}." if row["due"] else ""
    daily = (
        f" At most {row['daily_budget_tokens']} tokens a day." if row["daily_budget_tokens"] else ""
    )
    lines = [
        f"Task {row['id']} from {giver}" + (", long-running." if row["long_running"] else "."),
        f"Objective: {row['objective']}",
        f"Send back: {row['expected_output']}",
        f"Done when: {row['done_criteria']}",
        f"References: {', '.join(refs) if refs else 'none'}",
        (
            f"Budget: {row['budget_tokens']} tokens, its subagents included.{daily}{due}"
            if row["budget_tokens"]
            else f"Budget: none of its own; the app's daily limits apply.{daily}{due}"
        ),
        "Files: relative paths start in this task's shared folder, which every agent on it"
        " reads and writes. Save long work there and give its path in your report.",
        "When it's done, call team_close with action report, an outcome and evidence (ids). If you "
        "can't finish, report what you found and what's missing. If you need something from "
        f"{giver}, use team_message with kind ask once; the run ends there and the answer starts a "
        "new one. Never mark your own work as "
        "verified.",
    ]
    sent_back = db.fetch_all(
        "SELECT text FROM agent_channel WHERE task = ? AND kind = 'reject' ORDER BY id DESC LIMIT 1",
        (row["id"],),
    )
    if sent_back and row["state"] == "working":
        lines.append(
            f"Your report was sent back: {sent_back[0]['text']}. Fix that, then report again."
        )
    if row["long_running"]:
        me = cards.card(db, row["owner"])
        lines.append(
            "This task is long-running: it continues over several runs. Parts that can run in"
            f" parallel go to subagents: team_assign to yourself ({me.at if me else 'your own @handle'}),"
            " one call per part. Give a part to another agent only when it's that agent's own work."
        )
    said = _thread(db, row["id"]) if with_thread else ""
    if said:
        lines.append("On this task so far:")
        lines.append(said)
    text = "\n".join(lines)
    return untrusted(text) if row["untrusted"] else text


# Evidence often names an email as mail:123. Written as a marker, the assigner can cite it too.
BARE_MARKER = re.compile(r"(?<!\[)\b(mail|doc):([^\s,\]]{1,200})")


def _as_markers(evidence: list[str]) -> list[str]:
    return [BARE_MARKER.sub(r"[\1:\2]", item) for item in evidence]


def report_text(db: Database, row: Any) -> str:
    """What the assigner is told when it wakes for this task."""
    owner = cards.name(db, row["owner"])
    head = {
        "reported": f"{owner} reported task {row['id']}. Check it against its done criteria with your own tools, then call team_close with verify or reject, and tell the person what matters: what was or wasn't done and what they can do next, without task numbers or how you checked it.",
        "input_required": f"{owner} asked a question on task {row['id']}. Answer it with team_message kind answer, or ask the person if only they know.",
        "blocked": f"Task {row['id']} given to {owner} is blocked: {FAILURES.get(row['failure'] or '', row['failure'] or 'see the task')}. Decide whether to retry it yourself, give it again, or tell the person. An answer without its part says which part is missing.",
        "failed": f"Task {row['id']} given to {owner} failed: {FAILURES.get(row['failure'] or '', row['failure'] or 'see the task')}. Tell the person which part is missing.",
    }.get(row["state"], f"Task {row['id']} changed: {row['state']}.")
    body = "\n".join(
        [
            f"Objective: {row['objective']}",
            f"Done when: {row['done_criteria']}",
            f"Outcome: {row['outcome'] or 'none yet'}",
            f"Evidence: {', '.join(_as_markers(json.loads(row['evidence']))) or 'none'}",
            _done_before_stopping(db, row) if row["state"] in {"blocked", "failed"} else "",
            _changed_nothing(db, row)
            if row["state"] == "reported" and not row["long_running"]
            else "",
            _long_task_record(db, row) if row["long_running"] else "",
            _thread(db, row["id"]),
        ]
    ).strip()
    beside = _given_together(db, row)
    return head + beside + "\n" + (untrusted(body) if row["untrusted"] else body)


def _given_together(db: Database, row: Any) -> str:
    """The other work given in the same answer and where each piece is, so an answer about several
    can say which is which."""
    rows = db.fetch_all(
        "SELECT title, objective, owner_session, state FROM team_tasks WHERE assigner_session = ?"
        " AND assigner_turn = ? AND owner_session IS NOT NULL AND state != 'canceled' ORDER BY id",
        (row["assigner_session"], row["assigner_turn"]),
    )
    if len(rows) < 2:
        return ""
    groups: dict[str, list[str]] = {}
    for one in rows:
        where = (
            "Done"
            if one["state"] in {"reported", "verified"}
            else "Couldn't finish"
            if one["state"] in {"blocked", "failed", "rejected"}
            else "Still working"
        )
        title = re.sub(r"[\[\]\s]+", " ", title_of(one)).strip()
        groups.setdefault(where, []).append(f"[{title}](/agent/sessions/{one['owner_session']})")
    listed = "\n".join(f"{where}: {', '.join(links)}" for where, links in groups.items())
    return (
        "\nGiven together, when you tell the person about more than one, link each as here, under"
        f" these words:\n{listed}"
    )


# Tools that talk or take notes. Calling them isn't doing the task.
NOT_THE_WORK = frozenset(
    {
        "write_memory",
        "read_memory",
        "team_message",
        "team_close",
        "team_assign",
        "ask_user",
        "tell",
        "suggest",
        "notify_person",
        "update_plan",
        "save_checkpoint",
    }
)


def _long_task_record(db: Database, row: Any) -> str:
    """What a long task kept, so whoever checks its report sees its plan and the work it handed
    out, not only its own words."""
    children = db.fetch_all(
        "SELECT id, owner, subagent, state, objective FROM team_tasks WHERE parent = ? ORDER BY id",
        (row["id"],),
    )
    handed = "\n".join(
        f"- task {c['id']} to {'a subagent' if c['subagent'] else cards.name(db, c['owner'])}"
        f" ({c['state']}): {c['objective'][:120]}"
        for c in children
    )
    return "\n".join(
        part for part in (plan_text(row), "Handed out:\n" + handed if handed else "") if part
    )


def _changed_nothing(db: Database, row: Any) -> str:
    """Said when the owner's run made no change at all, so a report that only claims work done
    isn't verified on its word. A task that only asked to find or check something needs none."""
    from nexusai.modules.agent import policy

    if not row["owner_session"]:
        return ""
    calls = db.fetch_all(
        "SELECT tool FROM tool_calls WHERE session = ? AND status = 'done' AND started >= ?",
        (row["owner_session"], row["created"]),
    )
    # Every tool says what it does (policy.action_of); one with no entry counts as a change, so a
    # run is never called empty because a tool wasn't listed (2026-11-29: update_brief wasn't).
    for call in calls:
        if call["tool"] not in NOT_THE_WORK and policy.changes_something(call["tool"]):
            return ""
    return (
        "Its run changed nothing. If the task asked for a change, it isn't done: reject it and say"
        " what's missing. If it only asked to find or check something, check what it found."
    )


def _done_before_stopping(db: Database, row: Any) -> str:
    """What the owner's run got done, so the assigner carries on from there instead of redoing it."""
    if not row["owner_session"]:
        return "It didn't start, so nothing was done."
    calls = db.fetch_all(
        "SELECT tool, status FROM tool_calls WHERE session = ? ORDER BY id DESC LIMIT 12",
        (row["owner_session"],),
    )
    if not calls:
        return "Nothing was done before it stopped."
    steps = ", ".join(f"{c['tool']} ({c['status']})" for c in reversed(calls))
    return f"Done before it stopped, oldest first: {steps}. Check what changed before redoing any of it."


def _thread(db: Database, task: int) -> str:
    rows = db.fetch_all(
        "SELECT kind, sender_agent, text FROM agent_channel WHERE task = ? AND kind != 'assign' ORDER BY id",
        (task,),
    )
    return "\n".join(
        f"- {row['kind']} from {who(db, row['sender_agent'])}: {row['text']}" for row in rows
    )


# Views


def roster(ctx: Context, running: Any) -> str:
    db = ctx.bus.db
    lines = []
    for card in listing(ctx, running):
        now = card.now
        state = {
            "idle": "free",
            "working": f"working on task {now.task_id}" if now.task_id else "working",
            "waiting": f"waiting on {now.waiting_on}" if now.waiting_on else "waiting",
            "blocked": f"blocked: {now.reason}" if now.reason else "blocked",
            "off": "off",
        }[now.state]
        takes = "takes tasks" if "assign" in card.accepts else "takes no tasks"
        lines.append(f"- {card.name} (@{card.handle}): {card.role} Now {state}; {takes}.")
    return "\n".join(lines) or f"No agents. ({cards.default(db).name} is alone.)"


def inbox(db: Database, agent: str, session: str | None = None) -> str:
    """What's open for this agent. In a chat, what that chat gave or does, and the rest apart: taken
    for this chat's own, it left work out that another chat had asked for (2026-12-27)."""
    rows = db.fetch_all(
        "SELECT * FROM team_tasks WHERE (owner = ? OR assigner = ?) AND state NOT IN ('verified','rejected','failed','canceled')"
        " ORDER BY id",
        (agent, agent),
    )
    elsewhere = [r for r in rows if not _in(session, r)]
    rows = [r for r in rows if _in(session, r)]
    mine = [r for r in rows if r["owner"] == agent]
    given = [r for r in rows if r["assigner"] == agent]
    lines = []
    if mine:
        lines.append("Tasks you're doing:")
        lines += [f"- {r['id']} ({r['state']}): {r['objective']}" for r in mine]
    for_me = [r for r in given if r["state"] in {"reported", "input_required"}]
    if for_me:
        lines.append("Waiting on you:")
        lines += [
            f"- {r['id']} {'reported, to verify or reject' if r['state'] == 'reported' else 'asked a question'} by {cards.name(db, r['owner'])}: {r['objective']}"
            for r in for_me
        ]
    waiting = [r for r in given if r["state"] in {"queued", "working", "blocked"} | HELD]
    if waiting:
        lines.append("You're waiting on:")
        lines += [
            f"- {r['id']} {cards.name(db, r['owner'])} ({r['state']}): {r['objective']}"
            for r in waiting
        ]
    if elsewhere:
        lines.append("Other chats' work. It's handled there, and its results don't come here:")
        lines += [
            f"- {r['id']} {cards.name(db, r['owner'])} ({r['state']}): {title_of(r)}"
            for r in elsewhere
        ]
    return "\n".join(lines) or "Nothing open: no tasks for you, from you, or waiting on you."


def _in(session: str | None, row: Any) -> bool:
    """Whether a chat gave this work or does it. Work that names no chat is everyone's."""
    chats = {row["assigner_session"], row["owner_session"]} - {None}
    return session is None or not chats or session in chats


def live_block(db: Database, agent: str, session: str | None = None) -> str:
    """The changing part of the team block, sent last so it doesn't break the prompt cache."""
    rows = db.fetch_all(
        "SELECT * FROM team_tasks WHERE (owner = ? OR assigner = ?) AND state IN ('queued','working',"
        "'input_required','blocked','reported','paused','waiting_budget','waiting_event')"
        " AND (? IS NULL OR COALESCE(assigner_session, owner_session) IS NULL"
        " OR ? IN (assigner_session, owner_session)) ORDER BY id LIMIT 10",
        (agent, agent, session, session),
    )
    if not rows:
        return ""
    told = "\n".join(
        f"- task {note['task']}, to {cards.name(db, note['recipient_agent'])}: {note['text'][:300]}"
        for note in db.fetch_all(
            "SELECT c.task, c.recipient_agent, c.text FROM agent_channel c"
            " JOIN team_tasks t ON t.id = c.task"
            " WHERE t.assigner = ? AND t.owner != t.assigner AND c.sender_agent = ?"
            " AND c.kind IN ('note','answer') AND t.state IN ('queued','working','input_required',"
            "'blocked','reported','paused','waiting_budget','waiting_event')"
            " AND (? IS NULL OR t.assigner_session IS NULL OR t.assigner_session = ?)"
            " ORDER BY c.id DESC LIMIT 5",
            (agent, PERSON, session, session),
        )[::-1]
    )
    said = f"\nThe person wrote to them directly:\n{told}" if told else ""
    return "Open tasks:\n" + inbox(db, agent, session) + said


def listing(ctx: Context, running: Any) -> list[AgentCard]:
    from nexusai.modules.agent import tools

    db = ctx.bus.db
    today = _now().date().isoformat()
    week = (_now() - timedelta(days=7)).date().isoformat()
    out = []
    # The default agent first, then those that take work, then the rest.
    ordered = sorted(
        cards.all_cards(db).values(),
        key=lambda card: (not card.default, "assign" not in card.accepts, card.name.casefold()),
    )
    for card in ordered:
        allowed = tools.allowed_for(card.id, PERSON, False)
        contract = cards.to_contract(card, sorted(allowed) if allowed is not None else [])
        contract.now = _now_for(db, card.id, running)
        _describe(ctx, card, contract)
        usage = db.fetch_all(
            "SELECT COALESCE(SUM(CASE WHEN day = ? THEN input_tokens + output_tokens END), 0) AS today,"
            " COALESCE(SUM(input_tokens + output_tokens), 0) AS week"
            " FROM model_calls WHERE agent = ? AND day >= ?",
            (today, card.id, week),
        )[0]
        counts = {
            row["state"]: row["n"]
            for row in db.fetch_all(
                "SELECT state, COUNT(*) AS n FROM team_tasks WHERE owner = ? GROUP BY state",
                (card.id,),
            )
        }
        sent = db.fetch_all(
            "SELECT COUNT(*) AS n FROM agent_channel WHERE sender_agent = ? AND time >= ?",
            (card.id, today),
        )[0]["n"]
        before_today = int(usage["week"]) - int(usage["today"])
        contract.usage = AgentUsage(
            tokens_today=int(usage["today"]),
            tokens_week=int(usage["week"]),
            tokens_usual_day=before_today // 7,
            messages_today=int(sent),
            tasks_verified=counts.get("verified", 0),
            tasks_rejected=counts.get("rejected", 0),
            tasks_blocked=counts.get("blocked", 0) + counts.get("failed", 0),
        )
        out.append(contract)
    return out


def _starts(db: Database, agent: str) -> list[AgentStart]:
    """The built-in routines that start this agent by themselves, and are on."""
    found: list[AgentStart] = []
    if agent == "mail":
        if db.fetch_all("SELECT 1 FROM agent_triggers WHERE id = 'mail-received' AND enabled = 1"):
            found.append(AgentStart(key="on-new-mail"))
        if db.fetch_all("SELECT 1 FROM schedules WHERE kind = 'mail-hourly' AND enabled = 1"):
            found.append(AgentStart(key="every-hour"))
    if agent == "daily-prep":
        rows = db.fetch_all("SELECT time FROM schedules WHERE kind = 'mail-brief' AND enabled = 1")
        if rows:
            found.append(AgentStart(key="every-morning", time=rows[0]["time"]))
    return found


def _describe(ctx: Context, card: cards.Card, contract: AgentCard) -> None:
    """What the Agents page says about it: its plugin, jobs, skills and what starts it."""
    from nexusai.modules.agent import jobs, plugins, skills

    engine = card.engine or card.id
    plugin = plugins.plugin_of(engine) if card.kind == "built_in" else None
    found = next((p for p in plugins.built_in() if p.name == plugin), None)
    contract.plugin = found.display_name if found else None
    contract.jobs = [job.label for job in jobs.jobs_of(engine)]
    contract.skills = [skill.name for skill in skills.available(ctx, card.id)]
    contract.starts = _starts(ctx.bus.db, card.id)
    contract.reads_untrusted_mail = card.untrusted_mail


def _now_for(db: Database, agent: str, running: Any) -> AgentNow:
    sessions = db.fetch_all(
        "SELECT id, updated FROM agent_sessions WHERE agent = ? AND status IN ('queued','running') AND archived = 0",
        (agent,),
    )
    live = [row for row in sessions if running(row["id"])]
    if live:
        task = session_task(db, live[0]["id"])
        return AgentNow(
            state="working",
            task_id=task["id"] if task is not None and task["state"] in OPEN_TASK_STATES else None,
            since=live[0]["updated"],
        )
    blocked = db.fetch_all(
        "SELECT id, failure, updated FROM team_tasks WHERE owner = ? AND state = 'blocked' ORDER BY id DESC LIMIT 1",
        (agent,),
    )
    if blocked:
        return AgentNow(
            state="blocked",
            task_id=blocked[0]["id"],
            reason=FAILURES.get(blocked[0]["failure"] or "", blocked[0]["failure"]),
            since=blocked[0]["updated"],
        )
    for source, target, task in waiting_edges(db):
        if source == agent:
            row = get(db, task)
            return AgentNow(
                state="waiting",
                task_id=task,
                waiting_on=target,
                since=row["updated"] if row is not None else None,
            )
    return AgentNow(state="idle")


def task_list(db: Database, open_only: bool) -> list[TeamTask]:
    where = "WHERE state NOT IN ('verified','rejected','failed','canceled')" if open_only else ""
    rows = db.fetch_all(f"SELECT * FROM team_tasks {where} ORDER BY id DESC LIMIT 200")  # noqa: S608
    found = []
    for row in rows:
        found.append(_with_spend(db, row))
    return found


def _with_spend(db: Database, row: Any) -> TeamTask:
    """The task with its spend rolled up over its subagents, in total and today."""
    task = _task(row)
    task.tokens_used = tree_tokens(db, row["id"])
    task.tokens_today = tree_tokens(db, row["id"], today_only=True)
    return task


def view(db: Database, task: int) -> TeamTaskView:
    row = get(db, task)
    if row is None:
        raise CommandError("task.not_found", "That task no longer exists.", 404)
    found = _with_spend(db, row)
    messages = [
        TeamMessage(
            id=m["id"],
            task_id=m["task"],
            kind=m["kind"] or "note",
            sender=m["sender_agent"] or m["sender"],
            recipient=m["recipient_agent"],
            text=m["text"],
            time=m["time"],
            untrusted=bool(m["untrusted"]),
        )
        for m in db.fetch_all("SELECT * FROM agent_channel WHERE task = ? ORDER BY id", (task,))
    ]
    children = [
        _task(r)
        for r in db.fetch_all("SELECT * FROM team_tasks WHERE parent = ? ORDER BY id", (task,))
    ]
    return TeamTaskView(task=found, messages=messages, children=children, steps=_steps(db, row))


# Enough to follow the work in the chat; the run itself has the rest.
STEPS_SHOWN = 8


def _steps(db: Database, row: Any) -> list[TaskStep]:
    if not row["owner_session"]:
        return []
    rows = db.fetch_all(
        "SELECT tool, input, status, started FROM tool_calls WHERE session = ? AND started >= ?"
        " ORDER BY id DESC LIMIT ?",
        (row["owner_session"], row["created"], STEPS_SHOWN),
    )
    steps = []
    for call in reversed(rows):
        try:
            given = json.loads(call["input"] or "{}")
        except ValueError:
            given = {}
        steps.append(
            TaskStep(
                tool=call["tool"],
                input=given if isinstance(given, dict) else {},
                status=call["status"],
                started=call["started"],
            )
        )
    return steps
