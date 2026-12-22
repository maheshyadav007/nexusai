"""The agent page's backend (INTELLIGENCE_LAYER step 9): each agent's parts as fed, its role and
the shared know-how edited in place with versions, and the run view behind What it was fed, Why
and Try it. The screens come later; everything here is a query or command they'll call."""

import json
import re
from typing import Any

from nexusai.contracts.agent import (
    AgentPart,
    KnowledgeLayer,
    PartVersion,
    PartVersions,
    RunChange,
    RunMemory,
    RunView,
)
from nexusai.kernel.database import Database, Migration
from nexusai.kernel.module import CommandError, Context
from nexusai.modules.agent import (
    cards,
    memory_rows,
    plugins,
    policy,
    prompts_builder,
    recall,
    sources,
)

# Who made each version (IL-4): You, an agent's name, or built-in when it was put back.
AUTHOR_MIGRATION = Migration(
    "agent_prompt_author_001",
    "ALTER TABLE prompt_versions ADD COLUMN author TEXT NOT NULL DEFAULT 'You';",
)
# Each activity row knows the run it came from, so a run's changes can be undone from it (IL-9).
ACTIVITY_TURN_MIGRATION = Migration(
    "agent_activity_turn_001", "ALTER TABLE activity ADD COLUMN turn INTEGER;"
)

BUILT_IN = "built-in"
KNOW_HOW = "corp"
MEMORY_ID = re.compile(r"\[memory:(\d+)\]")
DETAIL_CHARS = 200


def _key(db: Database, agent: str, part: str) -> tuple[str, str]:
    if part == "know-how":
        return "know-how", KNOW_HOW
    if cards.card(db, agent) is None:
        raise CommandError("agent.unknown", f"There's no agent {agent!r}.", 404)
    return "agent-role", cards.engine(db, agent)


def _built_in(kind: str, name: str) -> str:
    if kind == "know-how":
        return prompts_builder.know_how(name)
    return plugins.agent_body(name) or ""


def edited(db: Database, kind: str, name: str) -> str | None:
    """The person's live version, or None while the built-in one is in use."""
    return prompts_builder.edited(db, kind, name)


def save(ctx: Context, agent: str, part: str, text: str, author: str = "You") -> PartVersions:
    kind, name = _key(ctx.bus.db, agent, part)
    live = edited(ctx.bus.db, kind, name) or _built_in(kind, name)
    if text.strip() != live.strip():
        with ctx.bus.unit_of_work() as work:
            work.tx.execute(
                "INSERT INTO prompt_versions (kind, name, content, time, author)"
                " VALUES (?, ?, ?, ?, ?)",
                (kind, name, text.strip(), memory_rows.now(), author),
            )
            work.emit("agents.changed", {"agent": name}, source="agent", trace_id=ctx.trace_id)
    return versions(ctx.bus.db, agent, part)


def versions(db: Database, agent: str, part: str) -> PartVersions:
    kind, name = _key(db, agent, part)
    rows = db.fetch_all(
        "SELECT id, time, author, content FROM prompt_versions WHERE kind = ? AND name = ?"
        " ORDER BY id DESC",
        (kind, name),
    )
    live_is_built_in = not rows or rows[0]["author"] == BUILT_IN
    found = [
        PartVersion(
            id=row["id"], time=row["time"], by=row["author"], text=row["content"], live=i == 0
        )
        for i, row in enumerate(rows)
        if row["author"] != BUILT_IN
    ]
    found.append(
        PartVersion(
            id=None, time=None, by=BUILT_IN, text=_built_in(kind, name), live=live_is_built_in
        )
    )
    if not live_is_built_in:
        found[0].live = True
    return PartVersions(versions=found)


def restore(ctx: Context, agent: str, part: str, version: int | None) -> PartVersions:
    """An earlier version comes back as a new one; the built-in one is marked live. Nothing is
    deleted."""
    kind, name = _key(ctx.bus.db, agent, part)
    if version is None:
        text, author = _built_in(kind, name), BUILT_IN
    else:
        rows = ctx.bus.db.fetch_all(
            "SELECT content FROM prompt_versions WHERE id = ? AND kind = ? AND name = ?",
            (version, kind, name),
        )
        if not rows:
            raise CommandError("agent.version_unknown", "There's no such version.", 404)
        text, author = rows[0]["content"], "You"
    with ctx.bus.unit_of_work() as work:
        work.tx.execute(
            "INSERT INTO prompt_versions (kind, name, content, time, author) VALUES (?, ?, ?, ?, ?)",
            (kind, name, text, memory_rows.now(), author),
        )
        work.emit("agents.changed", {"agent": name}, source="agent", trace_id=ctx.trace_id)
    return versions(ctx.bus.db, agent, part)


def parts(db: Database, agent: str) -> list[AgentPart]:
    """Every part this agent could be sent, in its file's order first, then the ones it leaves
    out (decision 25)."""
    engine = cards.engine(db, agent)
    on = recall.context_of(engine)
    known = [*recall.LAYER_OF, *(sorted(recall.TASK_PARTS) if engine == "mail" else [])]
    order = [*on, *(name for name in known if name not in on)]
    return [
        AgentPart(
            name=name,
            layer=recall.LAYER_OF.get(name, name),
            on=name in on,
            editable=name in {"role", "know-how"},
            edited=(name == "role" and edited(db, "agent-role", engine) is not None)
            or (name == "know-how" and edited(db, "know-how", KNOW_HOW) is not None),
        )
        for name in order
    ]


def _rows(db: Database, ids: list[int]) -> list[RunMemory]:
    found = []
    for identifier in dict.fromkeys(ids):
        rows = db.fetch_all("SELECT id, kind, text, status FROM memory WHERE id = ?", (identifier,))
        if rows:
            found.append(RunMemory(**dict(rows[0])))
    return found


def _ids(record: dict[str, Any], key: str) -> list[int]:
    return [int(item["id"]) for item in record.get(key, [])]


def _said(ctx: Context, logged: str) -> str:
    """A call as it was logged: its summary, or its arguments, with ids by title."""
    try:
        given = json.loads(logged)
    except json.JSONDecodeError:
        return logged
    return sources.fields(ctx, given) if isinstance(given, dict) else logged


def run_view(ctx: Context, turn: int) -> RunView:
    db = ctx.bus.db
    turns = db.fetch_all("SELECT id, session, created FROM agent_turns WHERE id = ?", (turn,))
    if not turns:
        raise CommandError("run.unknown", "There's no such run.", 404)
    calls = db.fetch_all(
        "SELECT agent, time, layers, memory FROM model_calls WHERE turn = ? ORDER BY id", (turn,)
    )
    record = json.loads(calls[0]["memory"]) if calls and calls[0]["memory"] else {}
    layers = (
        [
            KnowledgeLayer(name=view["name"], text=view["masked"], trust="")
            for view in json.loads(calls[0]["layers"])
        ]
        if calls
        else []
    )
    tool_calls = db.fetch_all(
        "SELECT tool, input, result, status FROM tool_calls WHERE turn = ? ORDER BY id", (turn,)
    )
    pulled = [
        int(found)
        for call in tool_calls
        if call["tool"] == "read_memory"
        for found in MEMORY_ID.findall(call["result"] or "")
    ]
    decided, reason = "", ""
    for call in tool_calls:
        if call["tool"] == "record_triage":
            # Runs before 2026-12-13 logged only the summary text.
            try:
                judged = json.loads(call["input"] or "{}")
            except json.JSONDecodeError:
                judged = {"reason": call["input"]}
            if not isinstance(judged, dict):
                judged = {}
            decided = " · ".join(
                str(judged[key])
                for key in ("importance", "status", "next_action")
                if judged.get(key)
            ) + (" · in Priority" if judged.get("in_priority") else "")
            reason = str(judged.get("priority_reason") or judged.get("reason") or "")
    activity = db.fetch_all(
        "SELECT id, summary, undo_path, undone FROM activity WHERE turn = ? ORDER BY id", (turn,)
    )
    changes = [
        RunChange(
            tool=call["tool"],
            detail=_said(ctx, call["input"])[:DETAIL_CHARS],
            status=call["status"],
        )
        for call in tool_calls
        if policy.changes_something(call["tool"]) and call["tool"] != "record_triage"
    ] + [
        RunChange(
            tool="activity",
            detail=row["summary"],
            status="undone" if row["undone"] else "done",
            activity=row["id"],
            undoable=bool(row["undo_path"]) and not row["undone"],
        )
        for row in activity
    ]
    return RunView(
        turn=turn,
        agent=calls[0]["agent"] if calls else "",
        time=turns[0]["created"] or "",
        decided=decided,
        reason=reason,
        layers=layers,
        pushed=_rows(db, _ids(record, "pushed")),
        pulled=_rows(db, pulled),
        cut=_rows(db, _ids(record, "cut")),
        matched=list(record.get("matched", [])),
        changes=changes,
    )
