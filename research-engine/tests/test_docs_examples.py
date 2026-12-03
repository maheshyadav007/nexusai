"""The code samples in the docs, run as tests, so the docs can't drift from the code."""

from research_engine.contracts import Cost, Signal, TaskResult, ToolResult, ToolSpec


def test_quickstart_pull_driver() -> None:
    # --- docs: pull ---
    from research_engine import MemoryStore
    from research_engine.engine import Engine
    from research_engine.testing import FakeTools

    engine = Engine(MemoryStore(), tools=FakeTools())
    engine.start(
        "redcap",
        "Lower UE power in RedCap paging",
        "Find patentable ways to cut RedCap UE power while waiting for paging.",
        watch_terms=["LP-WUS"],
    )

    task = engine.next_task("redcap")  # a TaskAssignment, prompt included
    assert task is not None and task.kind == "plan"
    # ... your agent reads task.prompt and does the work with its own model ...
    result = TaskResult(
        task_id=task.task_id,
        status="done",
        summary="Two directions.",
        reason="FFS items in RAN1#118.",
        proposals=[
            {
                "title": "Wake-up signal sequence design",
                "question": "Can the LP-WUS sequence carry a sub-group id?",
                "why": "FFS item.",
            },
            {
                "title": "Prior-art sweep",
                "question": "Which patents are closest to grouped wake-up signals?",
                "why": "Always first.",
            },
        ],
    )  # type: ignore[arg-type]
    outcome = engine.submit_result("redcap", result, cost=Cost(tokens=1800, usd_micros=21_000))
    assert outcome.state == "merged" and len(outcome.admitted) == 2

    task = engine.next_task("redcap")  # the next node, best first
    assert task is not None
    r = engine.call_tool("redcap", task.task_id, "doc_read", {"id": "R1-2409002"})
    assert r.ok and r.source_ids == ["R1-2409002"]  # now citable by this node
    engine.submit_result(
        "redcap",
        TaskResult(
            task_id=task.task_id,
            status="done",
            summary="A gap.",
            reason="Read it.",
            findings=[
                {
                    "claim": "Nobody uses cyclic shifts.",
                    "cites": ["R1-2409002"],
                    "confidence": "med",
                    "kind": "gap",
                }
            ],
        ),
    )  # type: ignore[arg-type]
    engine.end_run("redcap")
    # --- end ---
    assert len(engine.book("redcap").state.findings) == 1


def test_push_driver_with_a_model() -> None:
    # --- docs: push ---
    from research_engine import SqliteStore
    from research_engine.engine import Engine
    from research_engine.ports import Completion
    from research_engine.testing import FakeTools

    class MyModel:
        def complete(self, prompt: str) -> Completion:
            text = '{"action":"report","result":{"status":"done","summary":"s","reason":"r"}}'
            return Completion(text=text, cost=Cost(tokens=900, usd_micros=12_000))

    engine = Engine(SqliteStore(":memory:"), tools=FakeTools(), model=MyModel())
    engine.start("redcap", "Lower UE power in RedCap paging", "Find patentable ways ...")
    outcomes = engine.tick("redcap", "daily run")
    # --- end ---
    assert outcomes and outcomes[0].state == "merged"


def test_own_tools_recorded_by_the_harness() -> None:
    # --- docs: own tools ---
    from research_engine import MemoryStore
    from research_engine.engine import Engine

    class CompanyTools:
        """Your internal MCP tools, described once. The engine never calls them itself here."""

        def list(self) -> list[ToolSpec]:
            return [
                ToolSpec(
                    name="internal-3gpp.get_tdoc",
                    role="doc_read",
                    description="Read one 3GPP contribution by id.",
                    input_schema={
                        "type": "object",
                        "properties": {"id": {"type": "string"}},
                        "required": ["id"],
                    },
                )
            ]

        def call(self, name: str, args: dict) -> ToolResult:  # type: ignore[type-arg]
            raise NotImplementedError("the harness runs its own tools")

    engine = Engine(MemoryStore(), tools=CompanyTools())
    engine.start("redcap", "Lower UE power in RedCap paging", "Find patentable ways ...")
    task = engine.next_task("redcap")
    assert task is not None
    args = {"id": "R1-2409002"}
    refusal = engine.check_tool("redcap", task.task_id, "internal-3gpp.get_tdoc", args)
    if refusal is None:
        # ... call the real MCP tool here, then tell the engine what came back:
        engine.record_tool(
            "redcap",
            task.task_id,
            "internal-3gpp.get_tdoc",
            args,
            ToolResult(ok=True, content="...", source_ids=["R1-2409002"]),
        )
    # --- end ---
    assert "R1-2409002" in engine.book("redcap").state.nodes["redcap"].sources


def test_signals_and_listeners() -> None:
    from research_engine import MemoryStore
    from research_engine.engine import Engine
    from research_engine.testing import FakeTools

    engine = Engine(MemoryStore(), tools=FakeTools())
    engine.start(
        "redcap",
        "Lower UE power in RedCap paging",
        "Find patentable ways ...",
        watch_terms=["LP-WUS"],
    )
    # --- docs: signals ---
    seen = []
    engine.listeners.append(lambda entry: seen.append(entry.event.kind))
    engine.signal(
        "redcap",
        Signal(
            signal_id="tdoc-R1-2412001",
            source="tdoc",
            doc_id="R1-2412001",
            title="LP-WUS sub-grouping update",
            published="2026-12-03",
            terms=["LP-WUS"],
        ),
    )
    # --- end ---
    assert seen == ["signal.received"]
