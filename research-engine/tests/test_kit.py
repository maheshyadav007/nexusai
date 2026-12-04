"""The kit end to end: the orchestrator opens sessions in a fake harness, scripted agents work
through the research MCP server, and the book shows every step."""

import io
import json
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from research_engine.config import CycleLimits, EngineConfig
from research_engine.contracts import Cost, NodeState, PlanStep, Steer
from research_engine.engine import Engine
from research_engine.kit import Orchestrator, ProjectEvent, ResearchMcp
from research_engine.kit.testing import (
    FakeHarness,
    McpClient,
    Session,
    good_agent,
    halting_agent,
    handle,
)
from research_engine.store import MemoryStore, SqliteStore
from research_engine.testing import FakeTools, FixedClock
from research_engine.trace import trace

S = NodeState
GOAL = "Find patentable ways to cut RedCap UE power while waiting for paging."


class Timers:
    def __init__(self) -> None:
        self.due: list[tuple[float, Callable[[], None]]] = []

    def __call__(self, seconds: float, fn: Callable[[], None]) -> None:
        self.due.append((seconds, fn))

    def fire(self) -> None:
        due, self.due = self.due, []
        for _, fn in due:
            fn()


def kit(
    cfg: EngineConfig | None = None,
    agent_for: Any = None,
    store: Any = None,
) -> tuple[Orchestrator, FakeHarness, Timers, list[ProjectEvent], FixedClock]:
    clock = FixedClock()
    e = Engine(
        store or MemoryStore(),
        cfg or EngineConfig(max_parallel=2, max_open_nodes=20),
        tools=FakeTools(),
        clock=clock,
    )
    mcp = ResearchMcp(e, secret=b"test")
    h = FakeHarness(mcp, agent_for)
    timers = Timers()
    o = Orchestrator(e, h, mcp, timer=timers, spawn=lambda fn: fn())
    h.ended = o.session_ended
    events: list[ProjectEvent] = []
    o.listeners.append(events.append)
    o.start("redcap", "Lower UE power in RedCap paging", GOAL)
    return o, h, timers, events, clock


def kinds(events: list[ProjectEvent]) -> list[str]:
    return [e.kind for e in events]


# ---- a whole cycle --------------------------------------------------------------------------------


def test_a_cycle_runs_end_to_end_through_sessions() -> None:
    o, h, _, events, _ = kit()
    o.run("redcap")
    h.play()
    st = o.engine.book("redcap").state
    assert st.open_run is None and len(st.checkpoints) == 1
    titles = [s.brief.title for s in h.sessions.values()]
    assert titles[0] == "Plan · Lower UE power in RedCap paging"
    assert any(t.startswith("Explore · ") for t in titles) and titles[-1] == "Checkpoint · Cycle 1"
    assert all(s.title.startswith(("Done · ", "Failed · ")) for s in h.sessions.values())
    k = kinds(events)
    assert k.count("thread_started") == len(h.sessions) == k.count("thread_done")
    assert k[-2:] == ["checkpoint", "run_done"]
    assert all(st.sessions[s.brief.task_id] == sid for sid, s in h.sessions.items())


def test_the_first_message_holds_profile_task_steps_and_handle() -> None:
    o, h, *_ = kit()
    o.run("redcap")
    p = h.sessions["s1"].brief.prompt
    for part in (
        "## Role",
        "## Your steps",
        "- [ ] Split the problem",
        "research_submit",
        "task: redcap/",
        "token: ",
    ):
        assert part in p, part
    assert '"action"' not in p  # the kit's sessions use tools, not JSON replies


def test_next_cycle_with_a_steer_follows_the_new_direction() -> None:
    o, h, *_ = kit()
    o.run("redcap")
    h.play()
    o.run("redcap", steer=Steer(note="Look at eDRX now.", focus=["paging prediction"]))
    first = h.queue[0]
    assert "Look at eDRX now." in h.sessions[first].brief.prompt
    assert "Network-side paging prediction" in h.sessions[first].brief.title
    h.play()
    assert len(o.engine.book("redcap").state.checkpoints) == 2


def test_auto_continue_runs_the_next_cycle_by_itself() -> None:
    o, h, *_ = kit()
    o.auto_continue = True
    o.run("redcap")
    h.play(limit=12)
    st = o.engine.book("redcap").state
    assert len(st.runs) >= 2 and st.runs[1].trigger == "auto"


# ---- halts --------------------------------------------------------------------------------------


def test_a_halted_session_is_asked_to_continue_in_place_then_finishes() -> None:
    turns: dict[str, int] = {}

    def agent_for(b: Any) -> Any:
        def play(c: McpClient, s: Session) -> None:
            turns[s.id] = turns.get(s.id, 0) + 1
            (halting_agent if turns[s.id] == 1 and b.kind == "explore" else good_agent)(c, s)

        return play

    o, h, _, events, _ = kit(agent_for=agent_for)
    o.run("redcap")
    h.play()
    st = o.engine.book("redcap").state
    assert len(st.checkpoints) == 1
    nudged = [s for s in h.sessions.values() if len(s.messages) > 1]
    assert nudged and "You stopped before finishing" in nudged[0].messages[1]
    assert "[x] Read what the book knows" in nudged[0].messages[1]
    assert "halted" in kinds(events)


def test_a_session_that_keeps_halting_moves_to_a_fresh_one_then_fails() -> None:
    o, h, _, events, _ = kit(
        agent_for=lambda b: halting_agent if b.kind == "explore" else good_agent
    )
    o.run("redcap")
    h.play()
    st = o.engine.book("redcap").state
    explores = [n for n in st.research_nodes() if n.state is S.failed]
    assert explores and all("stopped unfinished 3 times" in n.last_reason for n in explores)
    resumed = [
        s
        for s in h.sessions.values()
        if s.brief.kind == "explore" and "- [x] Read what the book knows (done)" in s.brief.prompt
    ]
    assert resumed, "a fresh session should start from the checklist as it was left"
    assert st.open_run is None and st.checkpoints[-1].by in ("consolidator", "engine")


def test_a_silent_session_is_handed_back_when_its_lease_runs_out() -> None:
    o, h, timers, _, clock = kit()
    o.run("redcap")
    sid = h.queue.pop(0)  # the session never runs: silent
    clock.advance(seconds=o.engine.cfg.lease_seconds + 5)
    timers.fire()
    assert h.sessions[sid].stopped
    assert h.queue  # its task went to a fresh session
    h.play()
    assert o.engine.book("redcap").state.checkpoints


# ---- quota and failures to open ----------------------------------------------------------------------


def test_out_of_quota_pauses_and_resumes_by_itself() -> None:
    o, h, timers, events, clock = kit()
    h.quota_errors = 1
    o.run("redcap")
    st = o.engine.book("redcap").state
    assert st.paused is not None and "quota" in st.paused.reason
    assert not h.queue and "paused" in kinds(events)
    assert all(n.halts == 0 for n in st.nodes.values())  # not counted as a halt
    clock.advance(seconds=120)
    timers.fire()
    assert o.engine.book("redcap").state.paused is None and h.queue
    h.play()
    assert o.engine.book("redcap").state.checkpoints


def test_out_of_budget_pauses_until_midnight() -> None:
    cfg = EngineConfig(
        max_parallel=1,
        max_open_nodes=20,
        daily_cap=Cost(tokens=10**9, usd_micros=10**9, tool_calls=9),
    )
    o, h, timers, events, clock = kit(cfg)  # room for about three tasks a day
    o.run("redcap")
    h.play()
    st = o.engine.book("redcap").state
    assert st.paused is not None and st.paused.until == "2026-12-02T00:00:00+00:00"
    assert st.open_run is not None  # paused, not closed
    clock.advance(days=1)
    timers.fire()
    assert "resumed" in kinds(events) and h.queue  # the next day's work started


def test_a_harness_that_cannot_open_sessions_leaves_the_task_waiting() -> None:
    o, h, _, events, _ = kit()
    h.fail_opens = 1
    o.run("redcap")
    st = o.engine.book("redcap").state
    assert "stuck" in kinds(events)
    root = st.nodes["redcap"]
    assert root.state is S.waiting and root.halts == 0
    o.fill("redcap")
    h.play()
    assert o.engine.book("redcap").state.checkpoints


# ---- the MCP server's guarantees ------------------------------------------------------------------


def _taken() -> tuple[Orchestrator, FakeHarness, McpClient, str, str]:
    o, h, *_ = kit()
    o.run("redcap")
    task, token = handle(h.sessions["s1"].brief.prompt)
    return o, h, h.client, task, token


def test_a_wrong_token_or_task_is_refused_and_writes_nothing() -> None:
    o, _, c, task, token = _taken()
    before = o.engine.book("redcap").state.last_seq
    text, err = c.call("research_read_book", task=task, token="nope")
    assert err and "don't match" in text
    text, err = c.call("research_submit", task="redcap", token=token, result={})
    assert err and "<book>/<task id>" in text
    assert o.engine.book("redcap").state.last_seq == before


def test_a_bad_result_is_answered_with_its_problems_and_kept_nothing() -> None:
    o, _, c, task, token = _taken()
    text, err = c.call(
        "research_submit",
        task=task,
        token=token,
        result={"status": "done", "summary": "s", "reason": "r"},
    )
    assert err and "A plan task must propose 1 to 3 directions." in text
    assert o.engine.book("redcap").state.nodes["redcap"].state is S.running
    text, err = c.call(
        "research_submit", task=task, token=token, result={"status": "done", "summary": "s"}
    )
    assert err and "field reason is missing" in text


def test_a_result_sent_twice_is_kept_once() -> None:
    o, _, c, task, token = _taken()
    r = {
        "status": "done",
        "summary": "s",
        "reason": "r",
        "proposals": [{"title": "Wake-up signal design", "question": "Q?", "why": "w"}],
        "ratings": {"novelty": 0.5, "fit": 0.5, "feasibility": 0.5, "patentability": 0.5},
    }
    first, err = c.call("research_submit", task=task, token=token, result=r)
    assert not err
    n = o.engine.book("redcap").state.last_seq
    again, err = c.call("research_submit", task=task, token=token, result=r)
    assert not err and again.startswith("Already received.")
    assert o.engine.book("redcap").state.last_seq == n


def test_the_same_plan_twice_and_a_repeated_request_key_change_nothing() -> None:
    o, _, c, task, token = _taken()
    steps = [{"content": "Read", "status": "completed"}, {"content": "Submit", "status": "pending"}]
    c.call("research_update_plan", task=task, token=token, steps=steps)
    n = o.engine.book("redcap").state.last_seq
    c.call("research_update_plan", task=task, token=token, steps=steps)
    assert o.engine.book("redcap").state.last_seq == n
    a, _ = c.call("research_doc_search", task=task, token=token, query="paging", request_key="k1")
    n = o.engine.book("redcap").state.last_seq
    b, _ = c.call("research_doc_search", task=task, token=token, query="paging", request_key="k1")
    assert a == b and o.engine.book("redcap").state.last_seq == n


def test_plan_rules_are_explained() -> None:
    _, _, c, task, token = _taken()
    two = [{"content": "A", "status": "in_progress"}, {"content": "B", "status": "in_progress"}]
    text, err = c.call("research_update_plan", task=task, token=token, steps=two)
    assert err and "Only one step may be in_progress" in text
    text, err = c.call(
        "research_update_plan",
        task=task,
        token=token,
        steps=[{"content": "Read", "status": "done"}],
    )
    assert err and "status" in text
    text, err = c.call(
        "research_update_plan",
        task=task,
        token=token,
        steps=[{"content": "Read", "status": "completed"}],
    )
    assert not err and "1 of 2 steps done" in text  # a Submit step was added


def test_a_session_may_rename_itself_through_its_plan() -> None:
    o, h, c, task, token = _taken()
    c.call(
        "research_update_plan",
        task=task,
        token=token,
        steps=[{"content": "Submit"}],
        title="RedCap paging power plan",
    )
    assert h.sessions["s1"].title == "Plan · RedCap paging power plan"


def test_a_late_session_cannot_write_after_its_task_was_handed_back() -> None:
    o, h, c, task, token = _taken()
    o.engine.hand_back("redcap", task.split("/")[1], "Halted: test")
    text, err = c.call("research_read_book", task=task, token=token)
    assert err and "This task is over" in text


def test_protocol_handshakes_old_and_new() -> None:
    o, *_ = kit()
    m = o.mcp
    old = m.handle(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {"protocolVersion": "2025-11-25"},
        }
    )
    assert old and old["result"]["protocolVersion"] == "2025-11-25"
    new = m.handle({"jsonrpc": "2.0", "id": 2, "method": "server/discover", "params": {}})
    assert new and "2026-07-28" in new["result"]["supportedVersions"]
    meta = {"_meta": {"io.modelcontextprotocol/protocolVersion": "2026-07-28"}}
    listed = m.handle({"jsonrpc": "2.0", "id": 3, "method": "tools/list", "params": meta})
    assert listed and listed["result"]["resultType"] == "complete"
    # 2026-07-28 requires these on list and discover results (found against the MCP SDK).
    assert listed["result"]["ttlMs"] > 0 and listed["result"]["cacheScope"] == "private"
    assert new["result"]["ttlMs"] > 0 and new["result"]["cacheScope"] == "private"
    names = {t["name"] for t in listed["result"]["tools"]}
    assert {
        "research_read_book",
        "research_update_plan",
        "research_submit",
        "research_doc_read",
    } <= names
    assert "research_next_task" not in names  # push mode
    assert m.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    bad = m.handle({"jsonrpc": "2.0", "id": 4, "method": "nope"})
    assert bad and bad["error"]["code"] == -32601


def test_a_harness_prefix_names_the_tools_and_the_prompt_alike() -> None:
    e = Engine(
        MemoryStore(), EngineConfig(max_open_nodes=20), tools=FakeTools(), clock=FixedClock()
    )
    mcp = ResearchMcp(e, secret=b"s", prefix="mcp_research_")
    h = FakeHarness(mcp)
    o = Orchestrator(e, h, mcp, timer=Timers(), spawn=lambda fn: fn())
    o.start("redcap", "Lower UE power in RedCap paging", GOAL)
    o.run("redcap")
    p = h.sessions["s1"].brief.prompt
    names = {t["name"] for t in mcp.tools()}
    assert {"mcp_research_submit", "mcp_research_doc_read"} <= names
    assert "mcp_research_submit" in p and "- mcp_research_doc_read(" in p
    assert "research_submit" not in p.replace("mcp_research_submit", "")


def test_stdio_transport_answers_line_by_line() -> None:
    o, *_ = kit()
    inp = io.StringIO(
        json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"})
        + "\nnot json\n"
        + json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"})
        + "\n"
    )
    out = io.StringIO()
    o.mcp.serve_stdio(inp, out)
    lines = [json.loads(x) for x in out.getvalue().splitlines()]
    assert lines[0]["result"] == {} and lines[1]["error"]["code"] == -32700 and len(lines) == 2


def test_http_transport_refuses_other_origins() -> None:
    import urllib.request

    o, *_ = kit()
    httpd = o.mcp.serve_http(0)
    port = httpd.server_address[1]
    try:

        def post(origin: str | None) -> int:
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/mcp",
                data=b'{"jsonrpc":"2.0","id":1,"method":"ping"}',
                headers={
                    "Content-Type": "application/json",
                    **({"Origin": origin} if origin else {}),
                },
            )
            try:
                return urllib.request.urlopen(req).status
            except urllib.error.HTTPError as e:
                return e.code

        assert post(None) == 200 and post("http://localhost:4000") == 200
        assert post("https://evil.example") == 403
    finally:
        httpd.shutdown()


# ---- pull mode -------------------------------------------------------------------------------------


def test_pull_mode_any_session_takes_tasks_without_an_adapter() -> None:
    e = Engine(
        MemoryStore(),
        EngineConfig(max_parallel=2, max_open_nodes=20, consolidate=True),
        tools=FakeTools(),
        clock=FixedClock(),
    )
    e.reply_via = "mcp"
    e.start("redcap", "Lower UE power in RedCap paging", GOAL)
    mcp = ResearchMcp(e, secret=b"s", pull=True)
    c = McpClient(mcp)
    text, _ = c.call("research_next_task")
    assert text.startswith("Nothing to do now")  # no cycle yet: only a trigger starts one
    e.continue_("redcap", "user")
    done = 0
    while True:
        text, err = c.call("research_next_task", session="cli-1")
        if text.startswith("Nothing to do"):
            break
        kind = (
            "consolidate"
            if "Checkpoint · " in text or "## Finished directions" in text
            else (
                "plan"
                if "## Your steps\n- [ ] Read what the book knows\n- [ ] Split" in text
                else "explore"
            )
        )
        good_agent(c, Session("x", _brief(text, kind), ""))
        done += 1
    assert done >= 4
    st = e.book("redcap").state
    assert st.checkpoints and st.nodes["redcap"].session == "cli-1"


def _brief(text: str, kind: str) -> Any:
    from research_engine.kit.port import SessionBrief

    task, token = handle(text)
    return SessionBrief("redcap", task.split("/")[1], token, "", text, kind)


def test_two_stdio_servers_share_one_book(tmp_path: Path) -> None:
    db = tmp_path / "books.db"
    e = Engine(SqliteStore(db), EngineConfig(max_parallel=2, max_open_nodes=20), clock=FixedClock())
    e.start("redcap", "Lower UE power in RedCap paging", GOAL)
    e.continue_("redcap", "user")
    script = (
        "import sys;from research_engine.engine import Engine;from research_engine.config import EngineConfig;"
        "from research_engine.store import SqliteStore;from research_engine.kit import ResearchMcp;"
        f"e=Engine(SqliteStore({str(db)!r}),EngineConfig(max_parallel=2),name=sys.argv[1]);e.reply_via='mcp';"
        "ResearchMcp(e,secret=b'shared',pull=True).serve_stdio()"
    )
    call = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": "research_next_task", "arguments": {}},
    }

    def take(name: str) -> str:
        p = subprocess.run(
            [sys.executable, "-c", script, name],
            input=json.dumps(call) + "\n",
            capture_output=True,
            text=True,
            timeout=60,
        )
        return json.loads(p.stdout.splitlines()[0])["result"]["content"][0]["text"]

    first = take("a")
    assert "task: redcap/" in first
    task, token = handle(first)
    plan = {
        "status": "done",
        "summary": "s",
        "reason": "r",
        "proposals": [
            {"title": "A one", "question": "a?", "why": "w"},
            {"title": "B two", "question": "b?", "why": "w"},
        ],
        "ratings": {"novelty": 0.5, "fit": 0.5, "feasibility": 0.5, "patentability": 0.5},
    }
    submit = {
        "jsonrpc": "2.0",
        "id": 2,
        "method": "tools/call",
        "params": {
            "name": "research_submit",
            "arguments": {"task": task, "token": token, "result": plan},
        },
    }
    p = subprocess.run(
        [sys.executable, "-c", script, "b"],
        input=json.dumps(submit) + "\n",
        capture_output=True,
        text=True,
        timeout=60,
    )
    reply = json.loads(p.stdout.splitlines()[0])["result"]
    assert not reply["isError"], reply  # another process, same secret: the token holds
    second, third = take("c"), take("d")
    assert handle(second)[0] != handle(third)[0]  # two processes never take the same task
    st = Engine(SqliteStore(db)).book("redcap").state
    assert sum(1 for n in st.nodes.values() if n.state is S.running) == 2


# ---- the trace ---------------------------------------------------------------------------------------


def test_the_trace_follows_one_session_from_start_to_finish() -> None:
    o, h, *_ = kit()
    o.run("redcap")
    h.play()
    entries = o.engine.store.read("redcap")
    lines = trace(entries, session="s2")
    kinds_ = [x.kind for x in lines]
    assert kinds_[0] == "session.linked" or "task.assigned" in kinds_
    for k in ("plan.updated", "tool.called", "result.submitted", "node.moved"):
        assert k in kinds_, k
    assert {x.task_id for x in lines} == {h.sessions["s2"].brief.task_id}
    assert all(x.session == "s2" for x in lines if x.kind != "task.assigned")
    whole = trace(entries)
    assert [x.seq for x in whole] == list(range(1, len(entries) + 1))


def test_the_trace_cli_prints_a_task(tmp_path: Path) -> None:
    from research_engine.cli import main

    db = tmp_path / "b.db"
    o, h, *_ = kit(store=SqliteStore(db))
    o.run("redcap")
    h.play()
    task = h.sessions["s1"].brief.task_id
    import contextlib

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        main(["trace", "redcap", "--db", str(db), "--task", task, "--json"])
    rows = [json.loads(x) for x in buf.getvalue().splitlines()]
    assert rows and all(r["task_id"] == task for r in rows)


@pytest.mark.parametrize("seed", range(30))
def test_random_harness_behaviour_never_breaks_the_book(seed: int) -> None:
    """Sessions that halt, fail to open, run out of quota or go silent, at random."""
    import random

    from research_engine.book import Book

    r = random.Random(seed)

    def agent_for(b: Any) -> Any:
        return r.choice([good_agent, good_agent, good_agent, halting_agent])

    o, h, timers, _, clock = kit(
        EngineConfig(
            max_parallel=r.randint(1, 3),
            max_open_nodes=20,
            cycle=CycleLimits(tasks=r.choice([None, 3])),
        ),
        agent_for,
    )
    o.run("redcap")
    for _ in range(40):
        op = r.choice(["play", "play", "quota", "fail", "silent", "fire", "steer"])
        if op == "play" and h.queue:
            sid = h.queue.pop(0)
            s = h.sessions[sid]
            if not s.stopped:
                h.agent_for(s.brief)(h.client, s)
                o.session_ended(sid)
        elif op == "quota":
            h.quota_errors = 1
            o.fill("redcap")
        elif op == "fail":
            h.fail_opens = 1
            o.fill("redcap")
        elif op == "silent" and h.queue:
            h.queue.pop(0)
        elif op == "fire":
            clock.advance(seconds=o.engine.cfg.lease_seconds + 5)
            timers.fire()
        elif op == "steer":
            o.steer("redcap", Steer(note="n", focus=[r.choice(["paging", "wake-up"])]))
        st = o.engine.book("redcap").state
        running = [n for n in st.nodes.values() if n.state is S.running]
        assert len(running) <= o.engine.cfg.max_parallel
        for n in running:
            assert n.halts < 3
    Book(o.engine.store, "redcap").verify()
    assert all(
        isinstance(x, PlanStep) for p in o.engine.book("redcap").state.plans.values() for x in p
    )


def test_submits_through_another_server_process_still_move_the_cycle_on() -> None:
    """Sessions reach the book through their own server (a stdio process each); the
    orchestrator hears only that their session ended, and reads the book."""
    e = Engine(
        MemoryStore(),
        EngineConfig(max_parallel=2, max_open_nodes=20),
        tools=FakeTools(),
        clock=FixedClock(),
    )
    own = ResearchMcp(e, secret=b"shared")
    other = ResearchMcp(e, secret=b"shared")  # no listeners: like a separate process
    h = FakeHarness(other)
    o = Orchestrator(e, h, own, timer=Timers(), spawn=lambda fn: fn())
    h.ended = o.session_ended
    events: list[ProjectEvent] = []
    o.listeners.append(events.append)
    o.start("redcap", "Lower UE power in RedCap paging", GOAL)
    o.run("redcap")
    h.play()
    st = e.book("redcap").state
    assert st.checkpoints and st.open_run is None
    assert kinds(events).count("thread_done") == len(h.sessions)
    assert all(s.title.startswith(("Done · ", "Failed · ")) for s in h.sessions.values())


def test_usage_is_recorded_once_per_session_and_counts_toward_limits() -> None:
    o, h, *_ = kit()
    o.run("redcap")
    h.play()
    st = o.engine.book("redcap").state
    from research_engine.contracts import UsageRecorded

    used = [x.event for x in o.engine.store.read("redcap") if isinstance(x.event, UsageRecorded)]
    assert len(used) == len(h.sessions) and len({u.session for u in used}) == len(used)
    assert st.spent.tokens == 1000 * len(h.sessions)


def test_a_token_limit_ends_a_cycle_once_usage_is_known() -> None:
    o, h, *_ = kit(EngineConfig(max_parallel=1, max_open_nodes=20, cycle=CycleLimits(tokens=2500)))
    o.run("redcap")
    h.play()
    st = o.engine.book("redcap").state
    research = [a for a in st.tasks.values() if a.kind != "consolidate"]
    assert len(research) == 3  # plan, then two directions reach 3000 tokens
    assert st.checkpoints


def test_the_checkpoint_keeps_both_scores() -> None:
    o, h, *_ = kit()
    o.run("redcap")
    h.play()
    cp = o.engine.book("redcap").state.checkpoints[-1]
    assert cp.ideas and all(i.consolidator_score == 0.6 and i.score is not None for i in cp.ideas)


def test_a_refused_submit_is_in_the_book() -> None:
    o, _, c, task, token = _taken()
    c.call(
        "research_submit",
        task=task,
        token=token,
        result={"status": "done", "summary": "s", "reason": "r"},
    )
    from research_engine.contracts import ResultRefused

    refused = [x.event for x in o.engine.store.read("redcap") if isinstance(x.event, ResultRefused)]
    assert refused and "A plan task must propose" in refused[0].problems[0]


def test_wrap_up_ends_exploring_and_consolidates_what_was_found() -> None:
    o, h, *_ = kit()
    o.run("redcap")
    h.play(limit=1)  # the plan: two directions are now queued and opened
    assert o.wrap_up("redcap", "enough for today")
    h.play()
    st = o.engine.book("redcap").state
    assert st.checkpoints and st.open_run is None
    c = next(n for n in st.nodes.values() if n.kind == "consolidate")
    assert "wrap up (enough for today)" in c.why
    assert not o.wrap_up("redcap")  # no cycle open


def test_search_listings_are_marked_not_citable_in_the_tool_answer() -> None:
    from research_engine.tools import Combined

    class Lister(FakeTools):
        def call(self, name: str, args: dict[str, Any]) -> Any:
            r = super().call(name, args)
            if name == "doc_search":
                return r.model_copy(update={"listed_ids": ["R1-2409002"], "source_ids": []})
            return r

    e = Engine(
        MemoryStore(), EngineConfig(max_open_nodes=20), tools=Combined(Lister()), clock=FixedClock()
    )
    mcp = ResearchMcp(e, secret=b"s")
    h = FakeHarness(mcp)
    o = Orchestrator(e, h, mcp, timer=Timers(), spawn=lambda fn: fn())
    o.start("redcap", "Lower UE power in RedCap paging", GOAL)
    o.run("redcap")
    task, token = handle(h.sessions["s1"].brief.prompt)
    text, err = h.client.call("research_doc_search", task=task, token=token, query="paging")
    assert not err and "[listed only, not citable until read: R1-2409002]" in text
