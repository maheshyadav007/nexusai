"""Random replies, fixed rules. A seeded model answers with anything: good calls, bad calls,
garbage, made-up cites, duplicate proposals, idea text for external tools. Whatever it does,
the rules below must hold after every run, on every seed.
"""

import json
import random
import re

import pytest

from research_engine.book import Book, BookState, fold
from research_engine.budget import over
from research_engine.config import EngineConfig
from research_engine.contracts import Cost, NodeState, Signal
from research_engine.engine import Engine
from research_engine.policy import OPEN
from research_engine.ports import Completion
from research_engine.store import MemoryStore
from research_engine.testing import CORPUS, FakeTools, FixedClock
from research_engine.tree import CHILD_KIND, DEPTH

S = NodeState
GOAL = "Find patentable ways to cut RedCap UE power while waiting for paging."
IDS = [d.id for d in CORPUS] + ["R1-0000000", "made-up"]
WORDS = [
    "wake-up",
    "signal",
    "paging",
    "radar",
    "timing",
    "beam",
    "sub-group",
    "cyclic",
    "shift",
    "power",
    "idle",
    "NTN",
    "PEI",
]
REPLY_COST = Cost(tokens=1500, usd_micros=20_000)
TOOL_COST = Cost(tool_calls=1, usd_micros=5_000)


class RandomModel:
    def __init__(self, seed: int) -> None:
        self.r = random.Random(seed)

    def _title(self) -> str:
        return " ".join(self.r.sample(WORDS, 3))

    def complete(self, prompt: str) -> Completion:
        r = self.r
        m = re.search(r'"task_id": "(task-\d+)"', prompt)
        task = m.group(1) if m else "task-0"
        roll = r.random()
        if roll < 0.12:
            text = r.choice(["", "Thinking...", '{"action":"call_tool"', "{} {}", "{'a':1}"])
        elif roll < 0.5:
            tool = r.choice(["doc_search", "doc_read", "outcomes", "prior_art", "google"])
            args = {
                "doc_search": {"query": self._title()},
                "doc_read": {"id": r.choice(IDS)},
                "outcomes": {"meeting": r.choice(["RAN1#118", "RAN1#119", "RAN1#200"])},
                "prior_art": {"query": r.choice([GOAL, self._title()])},
                "google": {"q": "x"},
            }[tool]
            text = json.dumps({"action": "call_tool", "tool": tool, "args": args})
        elif roll < 0.55:
            text = json.dumps({"action": "ask_parent", "question": "Which release?"})
        else:
            seen = re.findall(r"\[sources: ([^\]]+)\]", prompt)
            fetched = [s.strip() for line in seen for s in line.split(",")]
            cites = fetched if fetched and r.random() < 0.6 else [*IDS, "f1", "f2", "f3"]
            result = {
                "task_id": task if r.random() < 0.95 else "task-x",
                "status": r.choices(["done", "blocked", "gave_up"], [0.7, 0.2, 0.1])[0],
                "summary": "s",
                "reason": "r",
                "findings": [
                    {
                        "claim": f"{self._title()} {r.randint(0, 9)}",
                        "cites": r.sample(cites, min(len(cites), r.randint(1, 2))),
                        "confidence": r.choice(["low", "med", "high"]),
                    }
                    for _ in range(r.randint(0, 3))
                ],
                "blockers": [
                    {
                        "what_fails": self._title(),
                        "because": "b",
                        "try_domains": r.sample(["radar", "NTN", "sensing", "cooking"], 2),
                    }
                    for _ in range(r.randint(0, 1))
                ],
                "proposals": [
                    {"title": self._title(), "question": self._title() + "?", "why": "w"}
                    for _ in range(r.randint(0, 3))
                ],
                "ratings": {
                    k: round(r.random(), 2)
                    for k in ("novelty", "fit", "feasibility", "patentability")
                },
            }
            text = json.dumps({"action": "report", "result": result})
        return Completion(text=text, cost=REPLY_COST)


def check(st: BookState, cfg: EngineConfig, store: MemoryStore) -> None:
    """The rules every book obeys after every run."""
    for n in st.nodes.values():
        assert n.depth == DEPTH[n.kind] <= 2
        if n.parent_id is not None:
            parent = st.nodes[n.parent_id].kind
            assert CHILD_KIND[parent] == n.kind or (n.kind == "consolidate" and parent == "root")
        live = [
            c
            for c in n.children
            if st.nodes[c].state is not S.rejected
            and st.nodes[c].kind != "consolidate"
            and (n.kind != "root" or st.nodes[c].state in OPEN)
        ]
        assert len(live) <= cfg.max_children, f"{n.id} has {len(live)} live children"
        assert n.state is not S.running, f"{n.id} still running after the run"
        assert n.reserved == Cost(), f"{n.id} still holds budget"
    for fid, (nid, f) in st.findings.items():
        node = st.nodes[nid]
        earlier = list(st.findings)[: list(st.findings).index(fid)]
        backed = {c for e in earlier for c in st.findings[e][1].cites}
        for c in f.cites:
            assert c in node.sources or c in earlier or c in backed, (
                f"{fid} cites {c} unseen by {nid}"
            )
    for day, spent in st.spent_by_day.items():
        slack = REPLY_COST + TOOL_COST  # the step that crosses a task's limit is the last one
        cap = cfg.daily_cap + slack
        assert not over(spent, cap + Cost(tokens=1, usd_micros=1, tool_calls=1)), f"{day}: {spent}"
    assert st.reserved == Cost()
    assert st.open_run is None
    again = fold(st.root_id, store.read(st.root_id))
    assert again.last_hash == st.last_hash and again.nodes.keys() == st.nodes.keys()


SEEDS = range(120)


@pytest.mark.parametrize("seed", SEEDS)
def test_random_replies_never_break_the_rules(seed: int) -> None:
    r = random.Random(seed)
    cfg = EngineConfig(
        max_children=r.randint(1, 3),
        max_open_nodes=r.randint(3, 12),
        daily_cap=Cost(
            tokens=10**8, usd_micros=r.choice([700_000, 1_500_000, 3_000_000]), tool_calls=200
        ),
    )
    store, clock = MemoryStore(), FixedClock()
    e = Engine(
        store,
        cfg,
        tools=FakeTools(prior_art_external=r.random() < 0.5),
        model=RandomModel(seed),
        clock=clock,
    )
    e.start("redcap", "Lower UE power in RedCap paging", GOAL, watch_terms=["LP-WUS", "paging"])
    for day in range(3):
        e.tick("redcap", f"day {day + 1}", max_nodes=8)
        check(e.book("redcap").state, cfg, store)
        if r.random() < 0.6:
            e.signal(
                "redcap",
                Signal(
                    signal_id=f"s{day}",
                    source="tdoc",
                    doc_id=f"R1-24{day}",
                    title=f"paging {r.choice(WORDS)}",
                    published="2026-12-02",
                ),
            )
        clock.advance(days=1)
    Book(store, "redcap").verify()


def test_the_random_model_exercises_every_path() -> None:
    """Guard against a random model too tame to test anything."""
    seen: dict[str, int] = {}
    for seed in range(40):
        store = MemoryStore()
        e = Engine(
            store,
            tools=FakeTools(prior_art_external=True),
            model=RandomModel(seed),
            clock=FixedClock(),
        )
        e.start("redcap", "Lower UE power in RedCap paging", GOAL)
        e.tick("redcap", max_nodes=8)
        for x in store.read("redcap"):
            ev = x.event
            key = ev.kind
            if ev.kind == "node.moved":
                key = f"moved:{ev.to}"  # type: ignore[union-attr]
                if "Unverified cite" in ev.reason:  # type: ignore[union-attr]
                    key = "unverified"
            if ev.kind == "tool.called" and not ev.ok:  # type: ignore[union-attr]
                key = "tool refused or failed"
            if ev.kind == "model.replied" and ev.error:  # type: ignore[union-attr]
                key = "bad reply"
            seen[key] = seen.get(key, 0) + 1
    for want in (
        "moved:merged",
        "moved:failed",
        "moved:blocked",
        "moved:rejected",
        "moved:queued",
        "unverified",
        "tool refused or failed",
        "bad reply",
        "finding.added",
        "blocker.added",
    ):
        assert seen.get(want), f"no {want} in 40 random runs: {sorted(seen)}"
