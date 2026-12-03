"""Demo books, made with the fake tools and scripted replies, so the viewer has something real to
show without a model. Every entry goes through the same engine and checks as a real run.
"""

from typing import Any

from research_engine.config import EngineConfig
from research_engine.contracts.common import Cost
from research_engine.contracts.messages import Signal
from research_engine.engine import Engine
from research_engine.policy import next_to_run
from research_engine.ports import Store
from research_engine.testing import (
    FakeTools,
    FixedClock,
    ScriptedModel,
    call,
    finding,
    proposal,
    ratings,
    report,
)

REDCAP_GOAL = "Find patentable ways to cut RedCap UE power while waiting for paging."


def _redcap_script() -> dict[str, list[Any]]:
    return {
        "RedCap UE power": [
            report(
                summary="Three directions: the wake-up signal, a cross-domain try, prior art.",
                proposals=[
                    proposal(
                        "Wake-up signal sequence design",
                        "Can the LP-WUS sequence carry a sub-group id without extra overhead?",
                        "RAN1#118 left LP-WUS sub-grouping as FFS: an open problem.",
                    ),
                    proposal(
                        "Reuse NTN timing tricks",
                        "Can NTN DRX timing alignment cut paging wake-ups on the ground?",
                        "A cross-domain direction.",
                    ),
                    proposal(
                        "Prior-art sweep",
                        "Which patents are closest to grouped wake-up signals?",
                        "Every book starts with prior art.",
                    ),
                ],
                ratings=ratings(0.7, 0.8, 0.7, 0.7),
            )
        ],
        "LP-WUS sequence carry": [
            call("outcomes", meeting="RAN1#118"),
            call("doc_search", query="LP-WUS sub-grouping"),
            call("doc_read", id="R1-2409002"),
            report(
                summary="Sub-grouping is still FFS and nobody proposes cyclic shifts.",
                findings=[
                    finding("Sub-grouping is FFS after RAN1#118.", "RAN1-118-report", kind="gap"),
                    finding(
                        "No proposal uses cyclic shifts for LP-WUS sub-grouping.",
                        "R1-2409002",
                        kind="gap",
                    ),
                ],
                proposals=[
                    proposal(
                        "Cyclic-shift sub-group id",
                        "Is a cyclic-shift sub-group id detectable by a low-power receiver "
                        "at -6 dB?",
                        "Gap found: no proposal uses cyclic shifts.",
                    ),
                    proposal(
                        "Overhead vs. PEI bits",
                        "How does the overhead compare with paging early indication bits?",
                        "Needed before scoring 3GPP fit.",
                    ),
                ],
                ratings=ratings(0.86, 0.8, 0.7, 0.88),
            ),
        ],
        "NTN DRX timing": [
            call("doc_read", id="R2-2410005"),
            report(
                status="blocked",
                summary="NTN timing relies on ephemeris.",
                blockers=[
                    {
                        "what_fails": "NTN timing reuse",
                        "because": "It relies on satellite ephemeris; nothing like it exists on "
                        "the ground.",
                        "cites": ["R2-2410005"],
                        "try_domains": ["radar"],
                    }
                ],
                reason="No ground equivalent of the ephemeris.",
            ),
        ],
        "closest to grouped": [
            call("prior_art", query="wake-up signal grouping"),
            report(
                findings=[
                    finding(
                        "A 2024 patent groups wake-up signals by frequency offset.", "US-2024-0001"
                    )
                ],
                ratings=ratings(0.6, 0.7, 0.8, 0.5),
            ),
        ],
        "detectable by a low-power": [
            call("doc_read", id="R1-2409003"),
            report(
                summary="Detectable; loss under 0.5 dB in the cited simulations.",
                findings=[finding("LP-WUS is detected at -6 dB in idle mode.", "R1-2409003")],
                ratings=ratings(0.9, 0.85, 0.8, 0.9),
            ),
        ],
        "radar solve": [
            call("prior_art", query="duty-cycled receiver"),
            report(
                findings=[finding("Radar receivers duty-cycle their front end.", "US-2023-0002")],
                ratings=ratings(0.7, 0.5, 0.6, 0.6),
            ),
        ],
        "overhead compare": [
            call("doc_read", id="R1-2411004"),
            report(
                findings=[finding("PEI already spends 2 to 8 bits on sub-groups.", "R1-2411004")],
                ratings=ratings(0.7, 0.85, 0.8, 0.7),
            ),
            # Its re-run after the new tdoc cites a document it never read: the check fails it.
            call("doc_search", query="PEI overhead power"),
            report(findings=[finding("Cyclic shifts save 30% more power.", "R1-2410999")]),
        ],
    }


def build(store: Store) -> Engine:
    """Write the demo books into `store` and return an engine over it (no model attached)."""
    clock = FixedClock()
    cfg = EngineConfig()

    # Book 1: two days, a signal, a failed cite, and one probe left running right now.
    script = _redcap_script()
    e = Engine(store, cfg, tools=FakeTools(), model=ScriptedModel(script), clock=clock)
    e.start(
        "redcap", "Lower UE power in RedCap paging", REDCAP_GOAL, watch_terms=["LP-WUS", "RAN1"]
    )
    e.tick("redcap", "Started by you", max_nodes=4)
    clock.advance(hours=21, minutes=40)
    e.signal(
        "redcap",
        Signal(
            signal_id="sig-1",
            source="tdoc",
            doc_id="R1-2411004",
            title="Paging early indication bits for RedCap",
            published="2026-12-02",
            terms=["LP-WUS"],
        ),
    )
    script["LP-WUS sequence carry"] = [
        call("doc_read", id="R1-2411004"),
        report(
            findings=[
                finding("PEI carries 2 to 8 sub-group bits per paging occasion.", "R1-2411004")
            ],
            ratings=ratings(0.84, 0.82, 0.72, 0.86),
        ),
    ]
    e.tick("redcap", "Daily run 06:40 + 1 new tdoc", max_nodes=2)
    # Leave one node running, as a live run would look mid-way.
    e.open_run("redcap", "Daily run, still going")
    ready = next_to_run(e.book("redcap").state)
    if ready:
        task = e.start_node("redcap", ready[0])
        if task is not None:
            e.call_tool("redcap", task.task_id, "doc_read", {"id": "R1-2411004"})
            e.call_tool("redcap", task.task_id, "outcomes", {"meeting": "RAN1#119"})

    # Books 2 to 4: smaller, to fill the shelf with different shapes.
    Plan = list[tuple[str, str | None, float]]
    others: list[tuple[str, str, str, Plan, Cost | None]] = [
        (
            "ambient-iot",
            "Ambient IoT backscatter scheduling",
            "Find patentable scheduling for ambient IoT backscatter devices.",
            [("Carrier-less wake-up slots", "R1-2408001", 0.9), ("Reader timing reuse", None, 0.0)],
            None,
        ),
        (
            "beam-ml",
            "AI/ML beam prediction without CSI",
            "Find patentable ways to predict beams without full CSI.",
            [
                ("Side-link assisted beam hints", "R1-2409003", 0.93),
                ("Beam memory from paging", "R1-2411004", 0.88),
                ("Sensing-aided beam pick", "R1-2408001", 0.8),
            ],
            None,
        ),
        (
            "ntn-handover",
            "NTN handover with ephemeris drift",
            "Find patentable handover fixes when satellite ephemeris drifts.",
            [
                ("Drift-aware handover timer", "R2-2410005", 0.85),
                ("Ground beacon assist", None, 0.0),
            ],
            Cost(tokens=10**8, usd_micros=630_000, tool_calls=100),
        ),
    ]
    for root_id, title, goal, plan, cap in others:
        s: dict[str, list[Any]] = {
            goal[:30]: [
                report(
                    proposals=[proposal(t, f"Does {t.lower()} work here?") for t, _, _ in plan],
                    ratings=ratings(0.7, 0.7, 0.7, 0.7),
                )
            ]
        }
        for t, doc, score in plan:
            if doc is None:
                s[f"Does {t.lower()}"] = [
                    call("doc_search", query=t),
                    report(findings=[finding(f"{t} is new.", "R1-0000000")], ratings=ratings()),
                ]
            else:
                s[f"Does {t.lower()}"] = [
                    call("doc_read", id=doc),
                    report(
                        findings=[finding(f"{t}: supported by {doc}.", doc)],
                        ratings=ratings(score, score, score, score),
                    ),
                ]
        c = EngineConfig(daily_cap=cap) if cap else cfg
        b = Engine(store, c, tools=FakeTools(), model=ScriptedModel(s), clock=FixedClock())
        b.start(root_id, title, goal, watch_terms=["RAN1"])
        b.tick(root_id, "Started by you", max_nodes=6)

    e.model = None  # the demo serves without a model: Run now explains that
    return e
