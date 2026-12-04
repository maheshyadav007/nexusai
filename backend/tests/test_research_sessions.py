"""The research kit inside NexusAI: each task is a Researcher chat session, started by the
orchestrator, working through the mcp_research_* tools, reporting with mcp_research_submit.
A fake model plays the Researcher through NexusAI's real runtime, tools and permissions."""

import json
import re
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from nexusai.api.app import create_app
from nexusai.kernel.config import Config
from nexusai.modules.agent import gateway
from nexusai.modules.agent.providers import ModelRequest, TextChunk, ToolCall, Usage
from nexusai.modules.research import module as research
from test_research import cmd, connect, mcp, query, wait  # noqa: F401  (mcp is a fixture)


@pytest.fixture
def tdocs(mcp: Any) -> Any:  # noqa: F811
    """The fake tdoc server, as a connector the research tools can use."""
    return mcp


class ResearcherModel:
    """Plays a Researcher session: updates its plan, reads a tdoc when it has a reader, and
    submits a result for its task kind. `halt_once`: the first turn of an explore task stops
    before submitting, to prove the session is asked to continue."""

    name = "researcher-agent"

    def __init__(self, halt_once: bool = False) -> None:
        self.halt_once = halt_once
        self.halted: set[str] = set()
        self.requests: list[ModelRequest] = []

    def stream(self, request: ModelRequest) -> Iterator[Any]:
        self.requests.append(request)
        users = [m.text for m in request.messages if m.role == "user"]
        brief = next((u for u in users if "## Your task handle" in u), "")
        if not brief:
            yield TextChunk("Nothing to do.")
            return
        task = re.search(r"^task: (\S+)$", brief, re.M).group(1)  # type: ignore[union-attr]
        token = re.search(r"^token: (\S+)$", brief, re.M).group(1)  # type: ignore[union-attr]
        done = [m.text for m in request.messages if m.role == "tool"]
        handle = {"task": task, "token": token}
        kind = (
            "plan"
            if "## Role\nYou plan" in brief
            else "consolidate"
            if "## Role\nYou close one cycle" in brief
            else "explore"
        )
        n = len(request.tools)
        assert n and all(
            t.name.startswith("mcp_research_") or t.name in PLUMBING for t in request.tools
        )
        if not any("Plan kept" in t for t in done):
            yield ToolCall(
                f"c{len(done)}",
                "mcp_research_update_plan",
                {
                    **handle,
                    "steps": [
                        {"content": "Read", "status": "completed"},
                        {"content": "Submit", "status": "in_progress"},
                    ],
                },
            )
            return
        if kind == "explore" and self.halt_once and task not in self.halted:
            self.halted.add(task)
            yield TextChunk("I have to stop here.")
            return
        reader = re.search(r"- (mcp_research_\w*tdoc_read)\(", brief)
        if kind == "explore" and reader and not any("R1-2411004" in t for t in done):
            yield ToolCall(f"c{len(done)}", reader.group(1), {**handle, "doc_id": "R1-2411004"})
            return
        if any("Thank you" in t or "Already received" in t for t in done):
            yield TextChunk("Submitted.")
            return
        ratings = {"novelty": 0.8, "fit": 0.8, "feasibility": 0.7, "patentability": 0.8}
        result: dict[str, Any] = {"status": "done", "summary": f"{kind} done.", "reason": "-"}
        if kind == "plan":
            result |= {
                "proposals": [
                    {
                        "title": "LP-WUS sub-grouping",
                        "question": "Can a cyclic shift carry a sub-group id?",
                        "why": "open",
                    },
                    {
                        "title": "PEI timing",
                        "question": "Can PEI skip empty paging occasions?",
                        "why": "open",
                    },
                ],
                "ratings": ratings,
            }
        elif kind == "consolidate":
            result["consolidation"] = {"ranking": []}
            result["proposals"] = [
                {
                    "title": "Network-side paging prediction",
                    "question": "Can the network predict empty paging occasions?",
                    "why": "a gap",
                }
            ]
        else:
            cites = ["R1-2411004"] if reader else []
            result |= {
                "findings": [
                    {
                        "claim": f"Cyclic-shift sub-grouping is open ({task}).",
                        "cites": cites,
                        "confidence": "high",
                    }
                ]
                if cites
                else [],
                "ratings": ratings,
            }
        yield ToolCall(f"c{len(done)}", "mcp_research_submit", {**handle, "result": result})
        yield Usage(input_tokens=100, output_tokens=50)  # type: ignore[call-arg]


PLUMBING = {
    "team_inbox",
    "team_message",
    "team_close",
    "load_skill",
    "read_skill_file",
    "find_tools",
}


@pytest.fixture
def agent_model(monkeypatch: pytest.MonkeyPatch) -> ResearcherModel:
    fake = ResearcherModel()
    monkeypatch.setattr(gateway, "resolve_provider", lambda _: (fake, "research-agent"))
    return fake


@pytest.fixture
def app(
    config: Config, agent_model: ResearcherModel, monkeypatch: pytest.MonkeyPatch
) -> Iterator[TestClient]:
    import socket

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        monkeypatch.setenv("NEXUSAI_RESEARCH_VIEWER_PORT", str(s.getsockname()[1]))
    with TestClient(create_app(config), base_url="http://127.0.0.1:4100") as test:
        yield test


def sessions(client: TestClient) -> list[dict[str, Any]]:
    db = research._ctx.bus.db  # type: ignore[union-attr]
    return [
        dict(r)
        for r in db.fetch_all(
            "SELECT id, title, agent, status FROM agent_sessions ORDER BY created"
        )
    ]


def book_state(root: str) -> Any:
    return research._engine_for(research._ctx).book(root).state  # type: ignore[arg-type]


def start(client: TestClient, root: str) -> None:
    cmd(
        client,
        "research.start",
        root_id=root,
        title="RedCap paging power",
        goal="Cut RedCap paging power.",
    )


def test_posty_starts_research_and_researcher_sessions_do_it(app: TestClient, tdocs: Any) -> None:
    connect(app, runner="sessions")
    start(app, "redcap")
    cmd(app, "research.run", root_id="redcap")
    wait(lambda: book_state("redcap").checkpoints, "a checkpoint", seconds=60)
    wait(lambda: book_state("redcap").open_run is None, "the cycle to close", seconds=30)
    st = book_state("redcap")
    rows = [r for r in sessions(app) if r["agent"] == "researcher"]
    assert len(rows) >= 4  # plan, two directions, the checkpoint
    titles = [r["title"] for r in rows]
    assert any(t.startswith("Done · ") for t in titles)
    assert any("Checkpoint" in t or "Cycle 1" in t for t in titles)
    assert set(st.sessions.values()) <= {r["id"] for r in rows}
    merged = [n for n in st.research_nodes() if n.state.value == "merged"]
    assert merged and st.findings  # a direction read the tdoc and cited it
    assert {"R1-2411004"} <= {c for _, f in st.findings.values() for c in f.cites}


def test_a_researcher_that_stops_is_asked_to_continue(
    app: TestClient, agent_model: ResearcherModel, tdocs: Any
) -> None:
    agent_model.halt_once = True
    connect(app, runner="sessions")
    start(app, "halts")
    cmd(app, "research.run", root_id="halts")
    wait(lambda: book_state("halts").checkpoints, "a checkpoint", seconds=60)
    st = book_state("halts")
    assert agent_model.halted
    nudged = [
        r
        for r in agent_model.requests
        if any("You stopped before finishing" in m.text for m in r.messages)
    ]
    assert nudged
    assert all(n.halts <= 1 for n in st.research_nodes())


def test_only_researcher_sessions_get_the_research_tools(app: TestClient, tdocs: Any) -> None:
    connect(app, runner="sessions")
    rt = __import__("nexusai.modules.agent.module", fromlist=["current"]).current()
    posty = rt.create("Hello", [], "session")
    researcher = rt.create("Explore · x", [], "researcher")
    ctx = research._ctx
    assert research._session_tools(ctx, posty.id) == []  # type: ignore[arg-type]
    names = {t.name for t in research._session_tools(ctx, researcher.id)}  # type: ignore[arg-type]
    assert {"mcp_research_read_book", "mcp_research_update_plan", "mcp_research_submit"} <= names


def test_posty_can_start_and_continue_research_through_app_commands() -> None:
    from nexusai.modules.agent import app_commands

    for name in ("research.start", "research.run", "research.continue"):
        assert name in app_commands.ALLOWED


_MODEL: list[ResearcherModel] = []


def research_model_requests() -> list[ModelRequest]:
    return _MODEL[-1].requests


def test_continue_with_a_direction_records_the_steer(
    app: TestClient, agent_model: ResearcherModel, tdocs: Any
) -> None:
    _MODEL.append(agent_model)
    connect(app, runner="sessions")
    start(app, "steered")
    cmd(app, "research.run", root_id="steered")
    wait(
        lambda: book_state("steered").open_run is None and book_state("steered").checkpoints,
        "cycle 1",
        seconds=60,
    )
    cmd(app, "research.continue", root_id="steered", note="Look at eDRX now.", focus=["eDRX"])
    st = book_state("steered")
    assert st.steer is not None and st.steer.note == "Look at eDRX now."
    assert len(st.runs) == 2 and st.runs[-1].trigger == "user"
    wait(lambda: len(book_state("steered").checkpoints) == 2, "cycle 2", seconds=60)
    briefs = [
        m.text
        for r in research_model_requests()
        for m in r.messages
        if "## Your task handle" in m.text
    ]
    assert any("Network-side paging prediction" in b and "Look at eDRX now." in b for b in briefs)


def test_the_kit_tools_answer_wrong_tokens_clearly(app: TestClient, tdocs: Any) -> None:
    connect(app, runner="sessions")
    start(app, "tokens")
    research._engine_for(research._ctx)  # type: ignore[arg-type]
    text, failed = research._mcp.call(
        "mcp_research_read_book", {"task": "tokens/task-1", "token": "x"}
    )  # type: ignore[union-attr]
    assert failed and "don't match" in text
    assert json.dumps(query(app, "research.list"))


def test_a_cycle_through_the_research_integration_over_stdio(
    app: TestClient, agent_model: ResearcherModel
) -> None:
    """The kit as any MCP harness uses it: NexusAI starts the stdio server as a built-in
    integration, and research agent sessions call it through NexusAI's own MCP client."""
    from nexusai.modules.connectors import module as connectors

    cmd(app, "research.settings.save", runner="sessions", builtin_tools=[])
    cmd(app, "integrations.addBuiltIn", id="research")
    ctx = research._ctx
    wait(
        lambda: any(t.url == "local:research" for t in connectors.agent_tools(ctx)),  # type: ignore[arg-type]
        "the research server's tools",
        seconds=60,
    )
    names = {t.id for t in connectors.agent_tools(ctx)}  # type: ignore[arg-type]
    assert {"mcp_research_read_book", "mcp_research_submit", "mcp_research_arxiv_search"} <= names
    start(app, "stdio")
    cmd(app, "research.run", root_id="stdio")
    try:
        wait(lambda: book_state("stdio").checkpoints, "a checkpoint over stdio", seconds=40)
    except AssertionError:
        from research_engine.trace import render, trace

        e = research._engine_for(ctx)  # type: ignore[arg-type]
        print("TRACE\n" + render(trace(e.store.read("stdio")))[-3000:])
        for r in agent_model.requests[-3:]:
            print("REQ", [(m.role, m.text[:300]) for m in r.messages if m.role == "tool"])
        print("SESS", sessions(app)[-4:])
        raise
    rt = __import__("nexusai.modules.agent.module", fromlist=["current"]).current()
    one = rt.create("Explore · y", [], "researcher")
    assert research._session_tools(ctx, one.id) == []  # type: ignore[arg-type]
    st = book_state("stdio")
    assert st.results and all(r.status == "done" for r in st.results.values())


def test_a_cycle_stops_at_the_persons_task_limit_and_usage_is_recorded(
    app: TestClient, tdocs: Any
) -> None:
    connect(app, runner="sessions")
    cmd(app, "research.settings.save", **{**query(app, "research.settings"), "cycle_tasks": 2})
    start(app, "limited")
    cmd(app, "research.run", root_id="limited")
    wait(lambda: book_state("limited").checkpoints, "a checkpoint", seconds=60)
    st = book_state("limited")
    assert sum(1 for a in st.tasks.values() if a.kind != "consolidate") == 2
    assert "handed out its 2 tasks" in next(
        n.why for n in st.nodes.values() if n.kind == "consolidate"
    )
    wait(lambda: book_state("limited").spent.tokens > 0, "usage in the book", seconds=20)


def test_pause_resume_and_wrap_up_through_commands(app: TestClient, tdocs: Any) -> None:
    connect(app, runner="sessions")
    start(app, "controls")
    cmd(app, "research.pause", root_id="controls")
    assert book_state("controls").paused is not None
    cmd(app, "research.resume", root_id="controls")
    assert book_state("controls").paused is None
    cmd(app, "research.run", root_id="controls")
    cmd(app, "research.wrapUp", root_id="controls", reason="enough")
    wait(lambda: book_state("controls").checkpoints, "a checkpoint after wrapping up", seconds=60)
    r = app.post("/api/commands/research.wrapUp", json={"root_id": "controls"})
    assert r.status_code == 409  # no cycle open now
    from nexusai.modules.agent import app_commands

    for name in ("research.pause", "research.resume", "research.wrapUp"):
        assert name in app_commands.ALLOWED
