"""The research engine plugged into NexusAI: its model is NexusAI's gateway, its tools are the
person's connectors, its books live in Home. Everything below goes through the real app."""

import json
import re
import time
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from fake_mcp import URL, FakeMcp, running
from nexusai.api.app import create_app
from nexusai.kernel.config import Config
from nexusai.modules.agent import gateway
from nexusai.modules.agent.providers import ModelRequest, TextChunk, Usage
from nexusai.modules.research import module as research

TDOCS = {
    "R1-2411004": "LP-WUS sequence design. Sub-grouping by cyclic shift is FFS.",
    "R1-2409002": "Paging early indication with sub-groups; overhead grows per group.",
}


class Researcher:
    """A model behind NexusAI's gateway. Each task: read one tdoc, then report it."""

    name = "researcher"

    def __init__(self) -> None:
        self.requests: list[ModelRequest] = []
        self.fail = False

    def stream(self, request: ModelRequest) -> Iterator[Any]:
        self.requests.append(request)
        if self.fail:
            raise TimeoutError("model API timed out")
        prompt = request.messages[-1].text
        task = re.search(r'"task_id": "(task-\d+)"', prompt)
        tid = task.group(1) if task else "task-0"
        tool = re.search(r"(mcp_\w*tdoc_read)", prompt)
        if "## Your steps so far" not in prompt and tool:
            reply = {"action": "call_tool", "tool": tool.group(1), "args": {"doc_id": "R1-2411004"}}
        else:
            root = "## Role\nYou plan" in prompt
            reply = {
                "action": "report",
                "result": {
                    "task_id": tid,
                    "status": "done",
                    "summary": "Read the LP-WUS design.",
                    "reason": "-",
                    "findings": [
                        {
                            "claim": f"Cyclic-shift sub-grouping is still open ({tid}).",
                            "cites": ["R1-2411004"],
                            "confidence": "high",
                        }
                    ],
                    "proposals": [
                        {
                            "title": "Cyclic-shift sub-group id",
                            "question": "Can a cyclic shift carry the sub-group?",
                            "why": "It is FFS.",
                        }
                    ]
                    if root
                    else [],
                    "ratings": {
                        "novelty": 0.8,
                        "fit": 0.8,
                        "feasibility": 0.7,
                        "patentability": 0.8,
                    },
                },
            }
        yield TextChunk(json.dumps(reply))
        yield Usage(1200, 200)


@pytest.fixture
def model(monkeypatch: pytest.MonkeyPatch) -> Researcher:
    fake = Researcher()
    monkeypatch.setattr(gateway, "resolve_provider", lambda _: (fake, "research-model"))
    return fake


@pytest.fixture
def mcp() -> Iterator[FakeMcp]:
    state = FakeMcp()

    @state.server.tool()
    def tdoc_search(query: str) -> str:
        """Search 3GPP contributions. Lists ids and titles."""
        state.calls.append({"search": query})
        return "\n".join(f"{k} | {v[:30]}" for k, v in TDOCS.items())

    @state.server.tool()
    def tdoc_read(doc_id: str) -> str:
        """Read one 3GPP contribution by id."""
        state.calls.append({"read": doc_id})
        return TDOCS.get(doc_id, "No such document.")

    yield from running(state)


@pytest.fixture
def client(
    config: Config, model: Researcher, monkeypatch: pytest.MonkeyPatch
) -> Iterator[TestClient]:
    import socket

    with socket.socket() as s:  # its own viewer port, beside any NexusAI already running
        s.bind(("127.0.0.1", 0))
        monkeypatch.setenv("NEXUSAI_RESEARCH_VIEWER_PORT", str(s.getsockname()[1]))
    with TestClient(create_app(config), base_url="http://127.0.0.1:4100") as test:
        cmd(test, "research.settings.save", runner="model", builtin_tools=[])
        yield test


def cmd(client: TestClient, endpoint: str, **body: Any) -> Any:
    r = client.post(f"/api/commands/{endpoint}", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def query(client: TestClient, endpoint: str, **body: Any) -> Any:
    r = client.post(f"/api/queries/{endpoint}", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def wait(check: Callable[[], Any], what: str, seconds: float = 20) -> Any:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if result := check():
            return result
        time.sleep(0.05)
    raise AssertionError(f"timed out waiting for {what}")


def connect(client: TestClient, runner: str = "model") -> dict[str, str]:
    """Add the tdoc server and give its tools research roles. Returns role → tool id.
    `runner`: "model" (the engine calls the model) or "sessions" (the kit)."""
    cmd(client, "connectors.add", name="Tdocs", url=URL, audience="internal")
    rows = query(client, "connectors.list")["connectors"]
    tools = {t["name"]: t["id"] for row in rows for t in row.get("tools", [])}
    ids = {
        "doc_search": next(v for k, v in tools.items() if k.endswith("tdoc_search")),
        "doc_read": next(v for k, v in tools.items() if k.endswith("tdoc_read")),
    }
    cmd(
        client,
        "research.settings.save",
        tools=[
            {"tool": ids["doc_search"], "role": "doc_search"},
            {"tool": ids["doc_read"], "role": "doc_read", "source_pattern": r"R\d-\d{7}"},
        ],
        max_parallel=2,
        builtin_tools=[],  # tests never reach the internet
        runner=runner,
    )
    return ids


def run_and_wait(client: TestClient, root: str) -> dict[str, Any]:
    cmd(client, "research.run", root_id=root)
    wait(lambda: not research.busy(), "the research run")
    return next(b for b in query(client, "research.list")["books"] if b["id"] == root)


def test_a_book_runs_through_nexusai_doors(
    client: TestClient, mcp: FakeMcp, model: Researcher
) -> None:
    connect(client)
    cmd(
        client,
        "research.start",
        root_id="redcap",
        title="RedCap paging power",
        goal="Cut UE power.",
    )
    book = run_and_wait(client, "redcap")

    # The engine's tools were the person's connector, called for real over MCP.
    assert {"read": "R1-2411004"} in mcp.calls
    # Its model was NexusAI's gateway: logged as the research agent, masked, counted.
    calls = client.app.state.bus.db.fetch_all("SELECT agent FROM model_calls")  # type: ignore[attr-defined]
    assert calls and {c["agent"] for c in calls} == {"research"}
    # The engine's own rules held: the read tdoc was cited, the thread was proposed and ran.
    story = query(client, "research.story", root_id="redcap")["story"]
    assert book["nodes"] >= 1 and not book["running"]  # nodes below the root
    assert "R1-2411004" in json.dumps(story)
    # The UI hears about it on the bus.
    kinds = [r["type"] for r in client.app.state.bus.db.fetch_all("SELECT type FROM events")]  # type: ignore[attr-defined]
    assert "research.changed" in kinds


def test_tools_set_to_ask_or_off_are_never_offered(
    client: TestClient, mcp: FakeMcp, model: Researcher
) -> None:
    ids = connect(client)
    perms = query(client, "permissions.get")
    perms["tools"][ids["doc_read"]] = "ask"  # nobody is there to answer during a run
    cmd(client, "permissions.save", **perms)
    cmd(
        client,
        "research.start",
        root_id="redcap",
        title="RedCap paging power",
        goal="Cut UE power.",
    )
    run_and_wait(client, "redcap")
    assert not any("read" in c for c in mcp.calls)
    assert all(ids["doc_read"] not in r.messages[-1].text for r in model.requests)


def test_a_dead_model_parks_the_book_instead_of_crashing(
    client: TestClient, mcp: FakeMcp, model: Researcher
) -> None:
    connect(client)
    cmd(
        client,
        "research.start",
        root_id="redcap",
        title="RedCap paging power",
        goal="Cut UE power.",
    )
    model.fail = True
    book = run_and_wait(client, "redcap")
    assert book["nodes"] == 0 and not book["running"]
    assert "kept failing" in book["note"] and "TimeoutError" in book["note"]
    model.fail = False  # the model is back: the next run picks the work up
    book = run_and_wait(client, "redcap")
    assert book["nodes"] >= 1


def test_a_new_tdoc_makes_matching_books_run_again(
    client: TestClient, mcp: FakeMcp, model: Researcher
) -> None:
    connect(client)
    cmd(
        client,
        "research.start",
        root_id="redcap",
        title="RedCap paging power",
        goal="Cut UE power.",
        watch_terms=["LP-WUS"],
    )
    run_and_wait(client, "redcap")
    before = len(model.requests)
    cmd(client, "research.signal", doc_id="R1-2412001", title="LP-WUS cyclic-shift sub-group id")
    wait(lambda: not research.busy(), "the run the signal started")
    assert len(model.requests) > before


def test_starting_a_book_twice_says_so(client: TestClient, model: Researcher) -> None:
    cmd(client, "research.start", root_id="redcap", title="RedCap", goal="Cut UE power.")
    r = client.post(
        "/api/commands/research.start", json={"root_id": "redcap", "title": "x", "goal": "y"}
    )
    assert r.status_code == 409 and "already exists" in r.text


def test_an_ml_book_reads_as_ml_and_shows_in_the_hosted_viewer(
    client: TestClient, mcp: FakeMcp, model: Researcher
) -> None:
    import urllib.request

    connect(client)
    books = cmd(
        client,
        "research.start",
        root_id="sparse",
        title="Cheaper sparse attention",
        goal="Find ways to make sparse attention cheaper for long context.",
        profile="ml-research",
    )
    run_and_wait(client, "sparse")
    role = model.requests[0].messages[-1].text.split("## Goal")[0]
    assert "research ideas worth a paper in machine learning research" in role
    assert '"impact": 0.5' in model.requests[0].messages[-1].text
    viewer = books["viewer"]
    port = __import__("os").environ["NEXUSAI_RESEARCH_VIEWER_PORT"]
    assert viewer == f"http://127.0.0.1:{port}/"
    shelf = json.loads(urllib.request.urlopen(viewer + "api/books").read())
    assert [b["id"] for b in shelf] == ["sparse"]
    assert "<html" in urllib.request.urlopen(viewer).read().decode().lower()


def test_an_unknown_profile_says_which_exist(client: TestClient, model: Researcher) -> None:
    r = client.post(
        "/api/commands/research.start",
        json={"root_id": "x", "title": "x", "goal": "y", "profile": "astrology"},
    )
    assert r.status_code == 409 and "ml-research" in r.text
