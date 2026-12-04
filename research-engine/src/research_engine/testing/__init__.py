"""Fakes for tests, shipped with the package so a harness can test its own integration too.

- `FixedClock`: time that moves only when told.
- `FakeTools`: MCP-shaped tools over a small made-up 3GPP corpus (`CORPUS`).
- `ScriptedModel`: replies from a script, chosen by the task's goal; keeps every prompt it saw.
"""

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from research_engine.contracts.common import Cost
from research_engine.contracts.messages import ToolResult, ToolSpec
from research_engine.ports import Completion


class FixedClock:
    """A clock that only moves when told to. Starts at 2026-12-01 09:00 UTC."""

    def __init__(self, start: datetime | None = None, step: timedelta | None = None) -> None:
        self.t = start or datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
        self.step = step or timedelta(seconds=0)

    def now(self) -> datetime:
        t = self.t
        self.t = self.t + self.step
        return t

    def peek(self) -> datetime:
        """The time now, without moving the clock (for checks that only read it)."""
        return self.t

    def advance(self, **kwargs: float) -> None:
        self.t = self.t + timedelta(**kwargs)


@dataclass(frozen=True)
class Doc:
    id: str
    kind: str  # tdoc | report | patent
    title: str
    date: str
    text: str
    wg: str = "RAN1"


CORPUS: list[Doc] = [
    Doc(
        "R1-2408001",
        "tdoc",
        "LP-WUS sequence design with OOK",
        "2024-08-19",
        "Proposes on-off keying sequences for the low-power wake-up signal. No sub-grouping.",
    ),
    Doc(
        "R1-2409002",
        "tdoc",
        "LP-WUS sub-grouping options",
        "2024-10-14",
        "Lists sub-grouping by frequency offset and by time slot. Cyclic shifts not considered.",
    ),
    Doc(
        "R1-2409003",
        "tdoc",
        "Power saving of LP-WUS in idle mode",
        "2024-10-14",
        "Simulations show 30% UE power saving in idle mode with LP-WUS at -6 dB SNR.",
    ),
    Doc(
        "R1-2411004",
        "tdoc",
        "Paging early indication bits for RedCap",
        "2024-11-18",
        "PEI carries sub-group bits; overhead 2 to 8 bits per paging occasion.",
    ),
    Doc(
        "R2-2410005",
        "tdoc",
        "NTN DRX timing alignment",
        "2024-10-14",
        "NTN long DRX uses satellite ephemeris for timing alignment.",
        wg="RAN2",
    ),
    Doc(
        "RAN1-118-report",
        "report",
        "RAN1#118 chair notes",
        "2024-08-23",
        "Agreement: LP-WUS uses OOK. FFS: LP-WUS sub-grouping method. Conclusion: no PEI change.",
    ),
    Doc(
        "RAN1-119-report",
        "report",
        "RAN1#119 chair notes",
        "2024-11-22",
        "Agreement: frequency-offset sub-grouping is one option. FFS: other sub-grouping methods.",
    ),
    Doc(
        "US-2024-0001",
        "patent",
        "Wake-up signal grouping by frequency offset",
        "2024-03-01",
        "Groups UEs for wake-up signals by frequency offset of the sequence.",
    ),
    Doc(
        "US-2023-0002",
        "patent",
        "Duty-cycled receiver for radar",
        "2023-06-01",
        "A radar receiver duty-cycles its front end on a schedule to save power.",
    ),
]


def _words(s: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", s.lower()))


class FakeTools:
    """Four MCP-shaped tools over `CORPUS`. Searches list ids; reads fetch, so may be cited."""

    def __init__(self, docs: list[Doc] | None = None, prior_art_external: bool = False) -> None:
        self.docs = {d.id: d for d in (docs or CORPUS)}
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.prior_art_external = prior_art_external

    def list(self) -> list[ToolSpec]:
        q = {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}
        return [
            ToolSpec(
                name="doc_search",
                role="doc_search",
                description="Search 3GPP contributions. Lists ids and titles; read one to cite it.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "query": {"type": "string"},
                        "before": {"type": "string"},
                    },
                    "required": ["query"],
                },
            ),
            ToolSpec(
                name="doc_read",
                role="doc_read",
                description="Read one contribution by id.",
                input_schema={
                    "type": "object",
                    "properties": {"id": {"type": "string"}},
                    "required": ["id"],
                },
            ),
            ToolSpec(
                name="outcomes",
                role="outcomes",
                description="A meeting's agreements, conclusions and FFS items.",
                input_schema={
                    "type": "object",
                    "properties": {"meeting": {"type": "string"}},
                    "required": ["meeting"],
                },
            ),
            ToolSpec(
                name="prior_art",
                role="prior_art",
                description="Search patents. Returns abstracts, which may be cited.",
                input_schema=q,
                external=self.prior_art_external,
            ),
        ]

    def call(self, name: str, args: dict[str, Any]) -> ToolResult:
        self.calls.append((name, args))
        cost = Cost(usd_micros=5_000)
        if name == "doc_search":
            qw = _words(str(args.get("query", "")))
            before = str(args.get("before", "9999"))
            hits = [
                d
                for d in self.docs.values()
                if d.kind == "tdoc" and d.date < before and qw & _words(d.title + " " + d.text)
            ]
            lines = [f"{d.id} | {d.title} | {d.date}" for d in hits[:10]]
            return ToolResult(ok=True, content="\n".join(lines) or "No results.", cost=cost)
        if name == "doc_read":
            d = self.docs.get(str(args.get("id", "")))
            if d is None:
                return ToolResult(ok=False, error=f"No document {args.get('id')!r}.", cost=cost)
            return ToolResult(ok=True, content=f"{d.title}\n{d.text}", source_ids=[d.id], cost=cost)
        if name == "outcomes":
            m = str(args.get("meeting", "")).replace("#", "-")
            d = self.docs.get(f"{m}-report")
            if d is None:
                return ToolResult(
                    ok=False, error=f"No report for {args.get('meeting')!r}.", cost=cost
                )
            return ToolResult(ok=True, content=d.text, source_ids=[d.id], cost=cost)
        if name == "prior_art":
            qw = _words(str(args.get("query", "")))
            hits = [
                d
                for d in self.docs.values()
                if d.kind == "patent" and qw & _words(d.title + " " + d.text)
            ]
            text = "\n".join(f"{d.id}: {d.title}. {d.text}" for d in hits)
            return ToolResult(
                ok=True, content=text or "No results.", source_ids=[d.id for d in hits], cost=cost
            )
        raise KeyError(name)


def call(tool: str, **args: Any) -> str:
    return json.dumps({"action": "call_tool", "tool": tool, "args": args})


def report(
    status: str = "done",
    summary: str = "Done.",
    findings: list[dict[str, Any]] | None = None,
    blockers: list[dict[str, Any]] | None = None,
    proposals: list[dict[str, Any]] | None = None,
    ratings: dict[str, float] | None = None,
    reason: str = "Checked the sources.",
    **extra: Any,
) -> str:
    """A report reply. `extra`: more result fields, such as `consolidation` or `prior_art`."""
    result: dict[str, Any] = {"status": status, "summary": summary, "reason": reason, **extra}
    if findings:
        result["findings"] = findings
    if blockers:
        result["blockers"] = blockers
    if proposals:
        result["proposals"] = proposals
    if ratings:
        result["ratings"] = ratings
    return json.dumps({"action": "report", "result": result})


def finding(claim: str, *cites: str, confidence: str = "med", kind: str = "fact") -> dict[str, Any]:
    return {"claim": claim, "cites": list(cites), "confidence": confidence, "kind": kind}


def proposal(title: str, question: str = "", why: str = "It looks promising.") -> dict[str, Any]:
    return {"title": title, "question": question or f"{title}?", "why": why}


def ratings(n: float = 0.8, f: float = 0.8, fe: float = 0.7, p: float = 0.8) -> dict[str, float]:
    return {"novelty": n, "fit": f, "feasibility": fe, "patentability": p}


Reply = str | Callable[[str], str]


@dataclass
class ScriptedModel:
    """Replies from `script`, keyed by a phrase in the task's goal. Keeps every prompt it saw.

    A reply may be a function of the prompt, to answer from what the engine sent.
    Runs out → an empty reply, which the engine must handle like any bad reply.
    """

    script: dict[str, list[Reply]]
    cost: Cost = field(default_factory=lambda: Cost(tokens=1000, usd_micros=20_000))
    prompts: list[str] = field(default_factory=list)

    def _key(self, prompt: str) -> str | None:
        goal = prompt.split("## Goal\n", 1)[1].split("\n", 1)[0] if "## Goal\n" in prompt else ""
        for k in self.script:
            if k in goal:
                return k
        return None

    def complete(self, prompt: str) -> Completion:
        self.prompts.append(prompt)
        k = self._key(prompt)
        if k is None or not self.script[k]:
            return Completion(text="", cost=self.cost)
        r = self.script[k].pop(0)
        return Completion(text=r(prompt) if callable(r) else r, cost=self.cost)
