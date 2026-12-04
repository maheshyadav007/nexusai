"""What the viewer shows, computed from the book. Plain data (dicts) ready for JSON.

- `shelf`: one card per book.
- `canvas`: the tree as it was after any entry (`at`), for replay.
- `pages`: the book as pages, one per run, each line a plain sentence from one ledger entry.
- `node_detail`: everything about one node: its task, the exact prompt, replies, tool calls.

Every sentence comes from a typed entry. The only free text is a run's summary.
"""

import json
from typing import Any

from research_engine.book import BookState, NodeView, fold
from research_engine.config import EngineConfig
from research_engine.contracts.common import Cost, NodeState
from research_engine.contracts.events import (
    ArtifactDrafted,
    BlockerAdded,
    BookPaused,
    BookResumed,
    BudgetRefused,
    BudgetReserved,
    BudgetSettled,
    CheckpointWritten,
    FindingAdded,
    FindingsMerged,
    LedgerEntry,
    ModelReplied,
    NodeMoved,
    NodeProposed,
    PlanUpdated,
    ResultRefused,
    ResultSubmitted,
    RootStarted,
    RunEnded,
    RunStarted,
    ScoreChanged,
    SessionLinked,
    SignalReceived,
    SteerGiven,
    TaskAssigned,
    ToolCalled,
    UsageRecorded,
    WrapUpAsked,
)
from research_engine.prompts import approx_tokens
from research_engine.tree import colour

S = NodeState


def money(c: Cost | int, tokens: bool | None = None) -> str:
    """Dollars, or tokens for a harness that counts only tokens (its cost has no dollars).
    `tokens` forces one or the other, so a day's spend and its cap read alike."""
    if isinstance(c, int):
        c = Cost(usd_micros=c)
    if tokens is None:
        tokens = c.usd_micros == 0 and c.tokens > 0
    if tokens:
        return f"{c.tokens / 1000:.1f}k tokens" if c.tokens >= 1000 else f"{c.tokens} tokens"
    return f"${c.usd_micros / 1_000_000:.2f}"


def _short(v: Any, n: int = 60) -> str:
    s = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
    return s if len(s) <= n else s[: n - 1] + "…"


# ---- one entry, one sentence ----------------------------------------------------------------

MOVED: dict[NodeState, tuple[str, str]] = {
    S.queued: ("Opened {t}.", "plain"),
    S.rejected: ("Did not open {t}.", "skip"),
    S.running: ("Started {t}.", "run"),
    S.reported: ("{t} reported back.", "plain"),
    S.merged: ("{t} merged into the book.", "ok"),
    S.failed: ("{t} failed.", "bad"),
    S.blocked: ("{t} is blocked.", "bad"),
    S.waiting: ("{t} has to wait.", "wait"),
    S.stale: ("{t} will be checked again.", "signal"),
    S.pruned: ("{t} was pruned.", "skip"),
}


def line(e: LedgerEntry, st: BookState) -> dict[str, Any]:
    """One ledger entry as a sentence: text, why, a margin mark, and whether it is minor."""

    def t(node_id: str | None) -> str:
        n = st.nodes.get(node_id or "")
        return f"[[{n.id}|{n.title}]]" if n else "the book"

    ev, me = e.event, t(e.node_id)
    text, why, mark, minor = "", "", "plain", False
    match ev:
        case RootStarted():
            who = "You" if ev.started_by == "person" else ev.started_by
            text, why = f"{who} started this book.", ev.goal
        case RunStarted():
            text, mark = f"Run started: {ev.reason}.", "run"
        case RunEnded():
            text, why = "Run ended.", ev.summary
        case NodeProposed():
            text, why = f"Proposed the {ev.node_kind} {me}.", ev.why
            minor = True
        case NodeMoved():
            tmpl, mark = MOVED[ev.to]
            text, why = tmpl.format(t=me), ev.reason
            minor = ev.to in (S.reported,)
        case TaskAssigned():
            a = ev.assignment
            text = f"Asked {me}: {a.goal}"
            size = approx_tokens(a.prompt)
            why = f"{a.kind} task · prompt about {size} tokens · {len(a.tools)} tools"
            if ev.session:
                why = f"Taken by {ev.session} · {why}"
            mark = "run"
        case ModelReplied():
            if ev.error:
                text, why, mark = f"A reply for {me} was not usable.", ev.error, "bad"
            else:
                action = (ev.parsed or {}).get("action", "reply")
                text, minor = f"The model answered for {me} ({action}).", True
        case ToolCalled():
            text = f"{me} called {ev.tool}({_short(ev.args)})."
            if ev.ok:
                why = (
                    f"Read {', '.join(ev.source_ids)}."
                    if ev.source_ids
                    else f"Listed {', '.join(ev.listed_ids)}."
                    if ev.listed_ids
                    else _short(ev.summary, 120)
                )
                minor = not ev.source_ids
            else:
                why, mark = ev.error or "Refused.", "bad"
        case FindingAdded():
            f = ev.finding
            text = f"{me} found: {f.claim}"
            why, mark = f"{f.kind}, {f.confidence} confidence · cites {', '.join(f.cites)}", "ok"
        case BlockerAdded():
            b = ev.blocker
            text, mark = f"{me} is stuck: {b.what_fails}.", "bad"
            why = b.because + (f" Try: {', '.join(b.try_domains)}." if b.try_domains else "")
        case ScoreChanged():
            text = f"{me} scored {ev.score:.2f}."
            why = ", ".join(f"{k} {v:.2f}" for k, v in ev.parts.items())
        case SignalReceived():
            s = ev.signal
            text, mark = f"New: {s.doc_id} {s.title} ({s.published}).", "signal"
            why = (
                "Touches " + ", ".join(t(m) for m in ev.matched) + "."
                if ev.matched
                else "Touches nothing in this book."
            )
        case BudgetReserved():
            text, minor = f"Reserved {money(ev.cost)} for {me}.", True
        case BudgetSettled():
            text, minor = f"{me} spent {money(ev.spent)} on its task.", True
        case BudgetRefused():
            text = f"{me} has to wait for budget."
            why, mark = f"It needs {money(ev.needed)}; {money(ev.left)} is left today.", "wait"
        case ArtifactDrafted():
            text, mark = f"Drafted a {ev.artifact.replace('_', ' ')}: {ev.title}.", "ok"
        case ResultRefused():
            text, mark = f"{me} sent a report that was sent back.", "wait"
            why = " ".join(ev.problems)[:600]
        case UsageRecorded():
            text, minor = f"{me} spent {money(ev.cost)} in its session.", True
        case WrapUpAsked():
            text, mark = "You asked to wrap up this cycle.", "signal"
            why = ev.reason
        case PlanUpdated():
            done = sum(1 for x in ev.steps if x.status == "completed")
            text, minor = f"{me} is at step {done + 1} of {len(ev.steps)}.", True
            why = "; ".join(x.content for x in ev.steps if x.status == "in_progress")
        case BookPaused():
            text, mark = "The book is paused.", "wait"
            why = ev.reason + (f" Until {ev.until}." if ev.until else "")
        case BookResumed():
            text, mark = "The book is running again.", "run"
            why = ev.reason
        case SessionLinked():
            text, minor = f"Session {ev.session} took {me} ({ev.task_id}).", True
        case ResultSubmitted():
            r = ev.result
            text = f"{me} sent its report ({r.status})."
            why, minor = r.summary, True
        case SteerGiven():
            sg = ev.steer
            parts = []
            if sg.focus:
                parts.append("focus on " + "; ".join(sg.focus))
            if sg.avoid:
                parts.append("avoid " + "; ".join(sg.avoid))
            if sg.add_directions:
                parts.append(f"add {len(sg.add_directions)} directions")
            if sg.drop:
                parts.append("drop " + ", ".join(t(d) for d in sg.drop))
            if sg.weights:
                parts.append("weights " + ", ".join(f"{k} ×{v:g}" for k, v in sg.weights.items()))
            text, mark = "You changed the direction.", "signal"
            why = "; ".join(parts) + (f". {sg.note}" if sg.note else "")
        case FindingsMerged():
            text = f"Merged {', '.join(ev.dropped)} into {ev.keep}: same finding."
            why, minor = ev.why, True
        case CheckpointWritten():
            best = ev.ideas[0] if ev.ideas else None
            text, mark = f"Checkpoint for cycle {ev.cycle}: {len(ev.ideas)} ideas ranked.", "ok"
            why = (f"Best: {t(best.node_id)}. " if best else "") + ev.summary
            if ev.by == "engine":
                why = "Ranked by the engine's score. " + why
    return {
        "seq": e.seq,
        "at": e.at,
        "time": e.at[11:16],
        "kind": ev.kind,
        "node_id": e.node_id,
        "text": text,
        "why": why,
        "mark": mark,
        "minor": minor,
        "hash": e.hash[:4],
    }


# ---- pages ----------------------------------------------------------------------------------


def pages(entries: list[LedgerEntry]) -> list[dict[str, Any]]:
    """The book as pages: a start page, then one page per run. Lines outside a run go to the
    page of the run before them (or the start page)."""
    if not entries:
        return []
    st = fold(entries[0].root_id, entries)
    out: list[dict[str, Any]] = [
        {"run_id": None, "title": "Started", "trigger": "", "summary": "", "cost": "", "lines": []}
    ]
    days: list[str] = []
    for e in entries:
        if isinstance(e.event, RunStarted):
            run = next(r for r in st.runs if r.id == e.run_id)
            day = e.at[:10]
            if day not in days:
                days.append(day)
            out.append(
                {
                    "run_id": run.id,
                    "title": f"Day {days.index(day) + 1} · {_date(day)}",
                    "trigger": run.reason,
                    "summary": run.summary,
                    "cost": money(run.spent) + ("" if run.ended_seq else " so far"),
                    "open": run.ended_seq is None,
                    "lines": [],
                }
            )
        out[-1]["lines"].append(line(e, st))
    return out


def _date(day: str) -> str:
    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    y, m, d = day.split("-")
    return f"{int(d)} {months[int(m) - 1]}"


# ---- canvas ---------------------------------------------------------------------------------


def _now(st: BookState, entries: list[LedgerEntry], n: NodeView) -> str | None:
    if n.state is not S.running:
        return None
    task = next((t for t in reversed(list(st.tasks.values())) if t.node_id == n.id), None)
    if task is None:
        return "Starting"
    calls = [
        e.event
        for e in entries
        if isinstance(e.event, ToolCalled) and e.event.task_id == task.task_id
    ]
    step = f"step {len(calls) + 1} of {task.budget.max_steps}"
    who = f"{n.session} · " if n.session else ""
    if calls:
        last = calls[-1]
        return f"{who}{last.tool}({_short(last.args, 40)}) · {step}"
    return f"{who}Thinking · {step}"


def node_card(st: BookState, entries: list[LedgerEntry], n: NodeView, bar: float) -> dict[str, Any]:
    kids = [st.nodes[c] for c in n.children if st.nodes[c].state is not S.rejected]
    return {
        "id": n.id,
        "kind": n.kind,
        "parent": n.parent_id,
        "title": n.title,
        "question": n.question,
        "why": n.why,
        "domain": n.domain,
        "state": n.state.value,
        "colour": colour(n.state, n.score, bar),
        "score": n.score,
        "parts": n.score_parts,
        "spent": money(n.spent),
        "findings": len(n.finding_ids),
        "blockers": len(n.blocker_ids),
        "reason": n.last_reason,
        "now": _now(st, entries, n),
        "running_below": any(k.state is S.running for k in kids),
        "session": n.session if n.state is S.running else None,
    }


def canvas(entries: list[LedgerEntry], cfg: EngineConfig, at: int | None = None) -> dict[str, Any]:
    upto = entries if at is None else entries[:at]
    st = fold(entries[0].root_id, upto)
    today = upto[-1].at[:10]
    running = [n.title for n in st.nodes.values() if n.state is S.running]
    return {
        "root_id": st.root_id,
        "title": st.title,
        "goal": st.goal,
        "watch_terms": st.watch_terms,
        "seq": st.last_seq,
        "total": len(entries),
        "running": running,
        "spent_today": money(st.spent_by_day.get(today, Cost()), cfg.daily_cap.usd_micros == 0),
        "cap_today": money(cfg.daily_cap, cfg.daily_cap.usd_micros == 0),
        "spent_ratio": min(
            1.0, st.spent_by_day.get(today, Cost()).usd_micros / max(1, cfg.daily_cap.usd_micros)
        ),
        # Rejected proposals stay in the book ("already tried"), not on the tree.
        "nodes": [
            node_card(st, upto, n, cfg.score_bar)
            for n in st.nodes.values()
            if n.state is not S.rejected
        ],
    }


# ---- shelf ----------------------------------------------------------------------------------


def shelf_card(entries: list[LedgerEntry], cfg: EngineConfig) -> dict[str, Any]:
    st = fold(entries[0].root_id, entries)
    bar = cfg.score_bar
    nodes = [n for n in st.nodes.values() if n.kind != "root"]
    ideas = sorted(
        (n for n in nodes if n.state is S.merged and (n.score or 0) >= bar),
        key=lambda n: -(n.score or 0),
    )
    running = [n.title for n in st.nodes.values() if n.state is S.running]
    failed = sum(1 for n in nodes if n.state in (S.failed, S.blocked))
    waiting = sum(1 for n in nodes if n.state is S.waiting)
    lines = [
        f"Top idea: {ideas[0].title} · {ideas[0].score:.2f}" if ideas else "No promising idea yet",
        f"{len(nodes)} nodes · {failed} failed" + (f" · {waiting} waiting" if waiting else ""),
    ]
    if st.signals:
        lines.append(
            f"Last signal: {st.signals[-1].doc_id}, {_date(st.signals[-1].published[:10])}"
        )
    elif st.runs:
        lines.append(f"Last run {_date(st.runs[-1].started_at[:10])}, {money(st.runs[-1].spent)}")
    today = entries[-1].at[:10]
    return {
        "id": st.root_id,
        "title": st.title,
        "label": " · ".join(st.watch_terms[:2]),
        "running": running[0] if running else None,
        "ideas": len(ideas),
        "nodes": len(nodes),
        "lines": lines,
        "spent_today": money(st.spent_by_day.get(today, Cost()), cfg.daily_cap.usd_micros == 0),
        "tree": [
            {
                "id": n.id,
                "parent": n.parent_id,
                "kind": n.kind,
                "colour": colour(n.state, n.score, bar),
            }
            for n in st.nodes.values()
            if n.state is not S.rejected
        ],
    }


# ---- one node -------------------------------------------------------------------------------


def node_detail(entries: list[LedgerEntry], cfg: EngineConfig, node_id: str) -> dict[str, Any]:
    st = fold(entries[0].root_id, entries)
    n = st.node(node_id)
    tasks = [t for t in st.tasks.values() if t.node_id == node_id]
    task = tasks[-1] if tasks else None
    mine = [e for e in entries if e.node_id == node_id]
    replies = [
        {"raw": e.event.raw, "error": e.event.error, "parsed": e.event.parsed}
        for e in mine
        if isinstance(e.event, ModelReplied) and task and e.event.task_id == task.task_id
    ]
    tools = [
        {
            "tool": e.event.tool,
            "args": e.event.args,
            "ok": e.event.ok,
            "summary": e.event.summary,
            "sources": e.event.source_ids,
            "error": e.event.error,
        }
        for e in mine
        if isinstance(e.event, ToolCalled) and task and e.event.task_id == task.task_id
    ]
    return {
        "card": node_card(st, entries, n, cfg.score_bar),
        "task": task.model_dump(mode="json", exclude={"prompt"}) if task else None,
        "prompt": task.prompt if task else "",
        "prompt_tokens": approx_tokens(task.prompt) if task else 0,
        "tasks": len(tasks),
        "replies": replies,
        "tools": tools,
        "findings": [
            {"id": fid, **st.findings[fid][1].model_dump(mode="json")} for fid in n.finding_ids
        ],
        "blockers": [
            {"id": bid, **st.blockers[bid][1].model_dump(mode="json")} for bid in n.blocker_ids
        ],
        "history": [line(e, st) for e in mine],
    }


# ---- the story: the book read as research, not as a log -------------------------------------


def _verdict(n: NodeView, st: BookState, bar: float) -> dict[str, Any]:
    c = colour(n.state, n.score, bar)
    first_block = next((st.blockers[b][1] for b in n.blocker_ids), None)
    if c == "green":
        text, ink = f"promising · {n.score or 0:.2f}", "green"
    elif c == "red":
        why = first_block.because if first_block else n.last_reason
        text, ink = f"{'blocked' if n.state is S.blocked else 'failed'}: {why}", "red"
    elif n.state is S.running:
        text, ink = "running now", "blue"
    elif n.state is S.merged:
        text, ink = f"weak so far · {(n.score or 0):.2f}", "blue"
    else:
        text = {
            S.stale: "checking again: something new came in",
            S.waiting: "waiting for budget",
            S.queued: "next in line",
            S.proposed: "proposed",
            S.reported: "being merged",
            S.pruned: "set aside",
        }.get(n.state, n.state.value)
        ink = "blue"
    return {"text": text, "ink": ink, "colour": c}


def _story_node(st: BookState, n: NodeView, bar: float) -> dict[str, Any]:
    blockers: dict[tuple[str, str], dict[str, Any]] = {}
    for bid in n.blocker_ids:
        b = st.blockers[bid][1]
        key = (b.what_fails, b.because)
        if key in blockers:  # the same blocker after a re-run: count it, don't repeat it
            blockers[key]["times"] += 1
            blockers[key]["tried"] = sorted({*blockers[key]["tried"], *b.try_domains})
        else:
            blockers[key] = {
                "what": b.what_fails,
                "because": b.because,
                "tried": list(b.try_domains),
                "times": 1,
            }
    return {
        "id": n.id,
        "kind": n.kind,
        "title": n.title,
        "question": n.question,
        "why": n.why,
        "state": n.state.value,
        "score": n.score,
        "verdict": _verdict(n, st, bar),
        "findings": [
            {
                "id": fid,
                "claim": st.findings[fid][1].claim,
                "cites": st.findings[fid][1].cites,
                "kind": st.findings[fid][1].kind,
            }
            for fid in n.finding_ids
        ],
        "blockers": list(blockers.values()),
    }


def story(entries: list[LedgerEntry], cfg: EngineConfig) -> dict[str, Any]:
    """The book read as research: thesis, directions with verdicts, findings, what didn't work."""
    st = fold(entries[0].root_id, entries)
    bar = cfg.score_bar
    live = [n for n in st.nodes.values() if n.state is not S.rejected]
    live_titles = {n.title.lower() for n in live}
    threads = []
    for t in (n for n in live if n.kind == "thread"):
        d = _story_node(st, t, bar)
        d["probes"] = [
            _story_node(st, st.nodes[c], bar)
            for c in t.children
            if st.nodes[c].state is not S.rejected
        ]
        threads.append(d)
    ideas = sorted(
        (n for n in live if n.kind != "root" and n.state is S.merged and (n.score or 0) >= bar),
        key=lambda n: -(n.score or 0),
    )
    dead = [n for n in live if n.kind != "root" and n.state in (S.failed, S.blocked)]
    # Only proposals turned away that never made it in some other way.
    tried = sorted(
        {
            n.title
            for n in st.nodes.values()
            if n.state is S.rejected and n.title.lower() not in live_titles
        }
    )
    return {
        "title": st.title,
        "goal": st.goal,
        "started": entries[0].at[:10],
        "days": len({r.started_at[:10] for r in st.runs}),
        "spent": money(st.spent),
        "threads": threads,
        "ideas": [{"id": n.id, "title": n.title, "score": n.score} for n in ideas],
        "dead": [_story_node(st, n, bar) for n in dead],
        "tried": tried,
    }
