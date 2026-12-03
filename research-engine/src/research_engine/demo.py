"""Demo books for the viewer, grown over several days through the real engine.

No real model: `DemoModel` answers from what the engine actually sends it. It searches, reads
what it found, cites what it read, proposes from an idea bank, and now and then gets blocked,
replies with garbage, or cites something it never read (which the engine's checks then fail).
Every entry passes the same rules as a real run, so the books look and behave like real ones.
"""

import json
import random
import re
import zlib
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from research_engine.config import EngineConfig
from research_engine.contracts.common import Cost
from research_engine.contracts.messages import Signal, ToolCallSpec, ToolResult
from research_engine.engine import Engine
from research_engine.ports import Completion, Store
from research_engine.testing import CORPUS, Doc, FakeTools, FixedClock

EXTRA: list[Doc] = [
    Doc("R1-2410101", "tdoc", "Ambient IoT backscatter reader scheduling", "2024-10-14",
        "Reader schedules backscatter slots per device; collisions grow with device count."),
    Doc("R1-2411102", "tdoc", "Carrier-less wake-up for ambient IoT devices", "2024-11-18",
        "Devices wake on energy level alone; no carrier needed; false wake-ups are FFS."),
    Doc("R1-2502103", "tdoc", "Ambient IoT energy harvesting duty cycles", "2025-02-17",
        "Harvesting limits duty cycle to under 1 percent; scheduling must follow charge level."),
    Doc("R1-2410201", "tdoc", "AI/ML beam prediction with partial CSI", "2024-10-14",
        "Spatial beam prediction from 8 of 64 beams keeps 90 percent of throughput."),
    Doc("R1-2411202", "tdoc", "Temporal beam prediction for high-speed UEs", "2024-11-18",
        "Time-domain prediction fails above 120 km/h; model drift is FFS."),
    Doc("R1-2502203", "tdoc", "Side-link assisted beam management", "2025-02-17",
        "Nearby UEs share beam reports over side-link; privacy and overhead open."),
    Doc("R2-2410301", "tdoc", "NTN handover with ephemeris drift", "2024-10-14",
        "Stale ephemeris causes early handover; drift above 2 km breaks timing advance.", wg="RAN2"),
    Doc("R2-2411302", "tdoc", "Conditional handover triggers for NTN", "2024-11-18",
        "Time- and location-based triggers; ephemeris error margins are FFS.", wg="RAN2"),
    Doc("R2-2502303", "tdoc", "NTN ground beacons for timing", "2025-02-17",
        "Ground beacons give a timing reference; deployment cost is the blocker.", wg="RAN2"),
    Doc("S2-2410401", "tdoc", "ISAC sensing with paging occasions", "2024-10-14",
        "Paging occasions reused as sensing pulses; privacy of sensed data is FFS.", wg="SA2"),
    Doc("R1-2411402", "tdoc", "ISAC waveform sharing for sensing and communication", "2024-11-18",
        "One waveform serves both; sensing resolution limited by paging bandwidth."),
    Doc("R1-2502403", "tdoc", "ISAC target detection in idle mode", "2025-02-17",
        "Idle-mode UEs echo sensing pulses; detection range under 50 m."),
    Doc("US-2024-0101", "patent", "Backscatter slot assignment by charge level", "2024-05-01",
        "Assigns backscatter slots by the stored charge of each tag."),
    Doc("US-2023-0201", "patent", "Beam prediction from neighbour reports", "2023-09-01",
        "Predicts beams from reports of nearby terminals."),
    Doc("US-2024-0301", "patent", "Handover timing from predicted ephemeris", "2024-02-01",
        "Corrects handover timing with predicted ephemeris error."),
    Doc("US-2024-0401", "patent", "Radar sensing during paging", "2024-07-01",
        "Uses paging transmissions as radar pulses."),
]  # fmt: skip
DEMO_CORPUS = [*CORPUS, *EXTRA]

_STOP = set(
    [
        "find",
        "patentable",
        "ways",
        "the",
        "for",
        "and",
        "with",
        "when",
        "while",
        "without",
        "that",
        "this",
        "can",
        "does",
        "how",
    ]
)


def _words(s: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9][a-z0-9\-]+", s.lower()) if w not in _STOP}


class DemoTools(FakeTools):
    """FakeTools whose search ranks by how many words match, so different questions read
    different documents."""

    def call(self, name: str, args: dict[str, Any]) -> ToolResult:
        if name != "doc_search":
            return super().call(name, args)
        self.calls.append((name, args))
        qw = _words(str(args.get("query", "")))
        tdocs = [d for d in self.docs.values() if d.kind == "tdoc"]
        ranked = sorted(tdocs, key=lambda d: -len(qw & _words(d.title + " " + d.text)))
        hits = [d for d in ranked if qw & _words(d.title + " " + d.text)][:5]
        lines = [f"{d.id} | {d.title} | {d.date}" for d in hits]
        return ToolResult(
            ok=True, content="\n".join(lines) or "No results.", cost=Cost(usd_micros=5_000)
        )


@dataclass
class Story:
    """How one demo book behaves: its ideas, how often things go wrong, its signals."""

    threads: list[tuple[str, str]]
    probes: list[tuple[str, str]]
    domains: list[str]
    p_block: float = 0.15
    p_bad_cite: float = 0.1
    p_garbage: float = 0.05
    quality: float = 0.75
    signals: dict[int, list[tuple[str, str]]] = field(default_factory=dict)


def _section(prompt: str, name: str) -> str:
    if f"## {name}\n" not in prompt:
        return ""
    return prompt.split(f"## {name}\n", 1)[1].split("\n## ", 1)[0]


RATINGS = ("novelty", "fit", "feasibility", "patentability")
WHYS = [
    "An FFS item with active proposals.",
    "Nobody has tried this angle yet.",
    "The parent found a gap here.",
    "Needed before the idea can be scored.",
]
BECAUSE = [
    "It needs a reference that does not exist on the ground.",
    "Every proposal so far assumes a carrier the device doesn't have.",
    "The overhead is larger than the saving.",
    "The standard fixes this field; there is no room for a new one.",
]
CLAIMS = [
    "{t} leaves this open; no proposal solves it yet.",
    "{t} shows the problem but only for one case.",
    "{t} proposes a fix that costs extra signalling.",
    "{t} is the closest prior work; it does not use this mechanism.",
]
SUMMARIES = [
    "Found a gap, with sources.",
    "The sources support the direction.",
    "Partly supported; one question stays open.",
]


def _call(tool: str, **args: Any) -> str:
    return json.dumps({"action": "call_tool", "tool": tool, "args": args})


def _report(
    summary: str, status: str = "done", reason: str = "Checked the sources.", **kw: Any
) -> str:
    result: dict[str, Any] = {"status": status, "summary": summary, "reason": reason}
    result.update({k: v for k, v in kw.items() if v})
    return json.dumps({"action": "report", "result": result})


class DemoModel:
    """A stand-in model that reads the prompt and its own steps, and answers like an agent."""

    def __init__(self, story: Story, seed: int) -> None:
        self.story = story
        self.seed = seed

    def complete(self, prompt: str) -> Completion:
        cost = Cost(tokens=1200 + len(prompt) // 4, usd_micros=18_000 + len(prompt) * 3)
        return Completion(text=self._reply(prompt), cost=cost)

    def _reply(self, prompt: str) -> str:
        goal = _section(prompt, "Goal").strip()
        marker = "## Your steps so far\n"
        steps = prompt.split(marker, 1)[1] if marker in prompt else ""
        r = random.Random(zlib.crc32(f"{self.seed}:{goal}:{len(steps)}".encode()))
        st = self.story
        if r.random() < st.p_garbage:
            return r.choice(["Let me think about this first.", '{"action": "call_tool", "tool": '])
        seen = prompt.lower()

        def fresh(bank: list[tuple[str, str]], k: int) -> list[dict[str, str]]:
            out = [(t, q) for t, q in bank if t.lower() not in seen]
            r.shuffle(out)
            return [{"title": t, "question": q, "why": r.choice(WHYS)} for t, q in out[:k]]

        def rate() -> dict[str, float]:
            return {k: round(min(1.0, max(0.2, r.gauss(st.quality, 0.1))), 2) for k in RATINGS}

        if prompt.startswith("## Role\nYou plan"):
            return _report("Directions to try.", proposals=fresh(st.threads, 3), ratings=rate())

        read = [
            s.strip()
            for line in re.findall(r"\[sources: ([^\]]+)\]", steps)
            for s in line.split(",")
        ]
        listed = re.findall(r"(?:→ |\n)([A-Z][A-Za-z0-9\-]+) \| ([^|\n]+) \|", steps)
        titles = dict(listed)
        if not steps:
            q = " ".join(sorted(_words(goal), key=len, reverse=True)[:4])
            return _call("doc_search", query=q)
        unread = [i for i, _ in listed if i not in read]
        if unread and len(read) < 2:
            return _call("doc_read", id=unread[0])
        if "prior_art(" not in steps and r.random() < 0.35:
            return _call("prior_art", query=" ".join(r.sample(sorted(_words(goal)), 2)))

        if r.random() < st.p_block or not read:
            return _report(
                "Stuck.",
                status="blocked",
                blockers=[
                    {
                        "what_fails": next(
                            (t for t, q in [*st.threads, *st.probes] if q == goal),
                            " ".join(goal.rstrip("?").split()[1:6]),
                        ),
                        "because": r.choice(BECAUSE),
                        "cites": read[:1],
                        "try_domains": [r.choice(st.domains)],
                    }
                ],
                reason="The sources show a hard limit.",
            )
        findings: list[dict[str, Any]] = [
            {
                "claim": r.choice(CLAIMS).format(t=titles.get(i, i)),
                "cites": [i],
                "confidence": r.choice(["low", "med", "high"]),
                "kind": r.choice(["fact", "gap", "gap", "idea"]),
            }
            for i in read[:2]
        ]
        if r.random() < st.p_bad_cite:
            findings.append(
                {
                    "claim": "It saves 30% more power than any known scheme.",
                    "cites": ["R1-2410999"],
                    "confidence": "high",
                }
            )
        props: list[dict[str, str]] = []
        if "You research one direction" in prompt:
            props = fresh(st.probes, r.choice([1, 1, 2]))
        elif r.random() < 0.15:
            props = fresh(st.threads, 1)
        return _report(r.choice(SUMMARIES), findings=findings, proposals=props, ratings=rate())


@dataclass
class DemoBook:
    root_id: str
    title: str
    goal: str
    terms: list[str]
    story: Story
    days: int
    per_day: int
    cap_usd_micros: int


BOOKS: list[DemoBook] = [
    DemoBook(
        "redcap",
        "Lower UE power in RedCap paging",
        "Find patentable ways to cut RedCap UE power while waiting for paging.",
        ["LP-WUS", "RAN1"],
        Story(
            threads=[
                ("Wake-up signal sequence design", "Can the LP-WUS sequence carry a sub-group id without extra overhead?"),
                ("Reuse NTN timing tricks", "Can NTN DRX timing alignment cut paging wake-ups on the ground?"),
                ("Prior-art sweep", "Which patents are closest to grouped wake-up signals?"),
                ("PEI bit reuse", "Can paging early indication bits carry wake-up groups?"),
            ],
            probes=[
                ("Cyclic-shift sub-group id", "Is a cyclic-shift sub-group id detectable by a low-power receiver at -6 dB?"),
                ("Overhead vs. PEI bits", "How does the sub-group overhead compare with PEI bits?"),
                ("False wake-up rate", "How often does a grouped LP-WUS wake the wrong UE?"),
                ("Idle-mode power budget", "What idle-mode power does LP-WUS save per paging cycle?"),
            ],
            domains=["radar", "Wi-Fi 802.11"],
            p_bad_cite=0.2,
            quality=0.8,
            signals={
                2: [("R1-2411004", "Paging early indication bits for RedCap")],
                4: [("R1-2409002", "LP-WUS sub-grouping options")],
            },
        ),
        days=6, per_day=5, cap_usd_micros=5_000_000,
    ),
    DemoBook(
        "ambient-iot",
        "Ambient IoT backscatter scheduling",
        "Find patentable scheduling for ambient IoT backscatter devices.",
        ["ambient", "RAN1"],
        Story(
            threads=[
                ("Charge-aware slot scheduling", "Can the reader schedule backscatter slots by each device's charge?"),
                ("Carrier-less wake-up slots", "Can devices wake without a carrier and still avoid collisions?"),
                ("Reader timing reuse", "Can reader timing from NR be reused for backscatter slots?"),
            ],
            probes=[
                ("False wake-up on energy", "How often does an energy-only wake-up fire falsely?"),
                ("Collision rate at scale", "How do collisions grow with 1000 tags per reader?"),
                ("Duty cycle under 1%", "Can scheduling follow a sub-1% harvesting duty cycle?"),
            ],
            domains=["control theory", "radar"],
            p_bad_cite=0.3,
            quality=0.76,
            signals={1: [("R1-2502103", "Ambient IoT energy harvesting duty cycles")]},
        ),
        days=4, per_day=5, cap_usd_micros=3_000_000,
    ),
    DemoBook(
        "beam-ml",
        "AI/ML beam prediction without CSI",
        "Find patentable ways to predict beams without full CSI.",
        ["beam", "RAN1"],
        Story(
            threads=[
                ("Side-link assisted beam hints", "Can nearby UEs share beam reports to cut CSI overhead?"),
                ("Temporal prediction at speed", "Can temporal beam prediction hold above 120 km/h?"),
                ("Sparse beam sweep", "How few beams must be measured to predict the best one?"),
            ],
            probes=[
                ("Privacy of shared reports", "Can side-link beam reports be shared without revealing location?"),
                ("Model drift detection", "How does a UE know its beam model has drifted?"),
                ("8 of 64 beams", "Does measuring 8 of 64 beams keep 90% throughput everywhere?"),
            ],
            domains=["machine learning", "sensing"],
            p_block=0.08,
            quality=0.84,
            signals={
                3: [("R1-2502203", "Side-link assisted beam management")],
                6: [("R1-2411202", "Temporal beam prediction for high-speed UEs")],
            },
        ),
        days=8, per_day=4, cap_usd_micros=5_000_000,
    ),
    DemoBook(
        "ntn-handover",
        "NTN handover with ephemeris drift",
        "Find patentable handover fixes when satellite ephemeris drifts.",
        ["NTN", "RAN2"],
        Story(
            threads=[
                ("Drift-aware handover timer", "Can the handover timer widen with ephemeris age?"),
                ("Ground beacon assist", "Can ground beacons replace stale ephemeris for timing?"),
                ("Conditional trigger margins", "What margin must conditional handover add for drift?"),
            ],
            probes=[
                ("Beacon deployment cost", "How many ground beacons would a region need?"),
                ("2 km drift limit", "Why does drift above 2 km break timing advance?"),
            ],
            domains=["radar", "control theory"],
            p_block=0.3,
            quality=0.68,
        ),
        days=5, per_day=4, cap_usd_micros=750_000,
    ),
    DemoBook(
        "isac-paging",
        "ISAC: sensing with paging occasions",
        "Find patentable ways to sense targets using paging occasions.",
        ["ISAC", "SA2"],
        Story(
            threads=[
                ("Paging as radar pulses", "Can paging occasions double as sensing pulses without delay?"),
                ("Idle-mode echo reports", "Can idle UEs report echoes without waking fully?"),
                ("Shared waveform resolution", "Can the shared waveform reach 1 m resolution?"),
            ],
            probes=[
                ("Privacy of sensed data", "Who may receive what paging-based sensing observes?"),
                ("50 m detection range", "Can idle-mode detection range exceed 50 m?"),
            ],
            domains=["radar", "sensing"],
            quality=0.77,
            signals={1: [("S2-2410401", "ISAC sensing with paging occasions")]},
        ),
        days=3, per_day=4, cap_usd_micros=4_000_000,
    ),
]  # fmt: skip

START = datetime(2026, 11, 26, 6, 40, tzinfo=UTC)


def _grow(store: Store, b: DemoBook, seed: int, tools: DemoTools) -> Engine:
    clock = FixedClock(START, step=timedelta(minutes=3))
    cfg = EngineConfig(daily_cap=Cost(tokens=10**8, usd_micros=b.cap_usd_micros, tool_calls=400))
    e = Engine(store, cfg, tools=tools, model=DemoModel(b.story, seed), clock=clock)
    e.start(b.root_id, b.title, b.goal, watch_terms=b.terms)
    for day in range(b.days):
        clock.t = START + timedelta(days=day)
        published = clock.t.date().isoformat()
        for n, (doc, title) in enumerate(b.story.signals.get(day, [])):
            e.signal(
                b.root_id,
                Signal(
                    signal_id=f"{b.root_id}-s{day}-{n}",
                    source="tdoc",
                    doc_id=doc,
                    title=title,
                    published=published,
                    terms=b.terms,
                ),
            )
        if day == 0:
            reason = "Started by you"
        else:
            reason = "Daily run 06:40" + (" + new tdoc" if b.story.signals.get(day) else "")
        e.tick(b.root_id, reason, max_nodes=b.per_day)
    return e


def build(store: Store, messy_books: int = 0) -> Engine:
    """Write the demo books into `store` and return an engine over it (no model attached).

    `messy_books` adds books grown by a much less reliable model (garbage replies, made-up
    cites, frequent blocks), to see how the views look when research goes badly.
    """
    first = None
    for i, b in enumerate(BOOKS):
        e = _grow(store, b, i, DemoTools(DEMO_CORPUS, prior_art_external=True))
        first = first or e
    assert first is not None

    for k in range(messy_books):
        base = BOOKS[k % len(BOOKS)]
        wild = Story(
            base.story.threads,
            base.story.probes,
            base.story.domains,
            p_block=0.3,
            p_bad_cite=0.4,
            p_garbage=0.25,
            quality=0.55,
        )
        messy = DemoBook(
            f"messy-{k + 1}",
            f"Messy research #{k + 1}",
            f"A stress book on {base.title.lower()}.",
            base.terms,
            wild,
            days=3,
            per_day=6,
            cap_usd_micros=3_000_000,
        )
        _grow(store, messy, 100 + k, DemoTools(DEMO_CORPUS))

    # Leave the first book mid-run, as a live run would look.
    e = first
    e.clock.t = START + timedelta(days=BOOKS[0].days)  # type: ignore[attr-defined]
    e.open_run("redcap", "Daily run 06:40 + new tdoc, still going")
    e.signal(
        "redcap",
        Signal(
            signal_id="redcap-live",
            source="tdoc",
            doc_id="R1-2412777",
            title="LP-WUS sub-group id by cyclic shift",
            published=e.clock.now().date().isoformat(),
            terms=["LP-WUS"],
        ),
    )
    # Three workers in parallel, each in its own fresh session, mid-task.
    e.cfg = e.cfg.model_copy(
        update={"max_parallel": 3, "max_parallel_tools": 3, "lease_seconds": 86400}
    )
    reads = [["R1-2411004", "R1-2409002"], ["R1-2408001"], ["R1-2409003"]]
    for w in range(3):
        task = e.next_task("redcap", session=f"worker-{w + 1}")
        if task is None:
            break
        e.call_tools(
            "redcap",
            task.task_id,
            [ToolCallSpec(tool="doc_read", args={"id": i}) for i in reads[w]],
        )
    e.model = None  # the demo serves without a model: Run now says so
    return e
