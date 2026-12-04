# Guide: the research engine, the kit, and how to plug it into any agent

Updated 2026-12-04. Everything below is built and tested on the `research-engine` branch
(727 tests, including fuzzed harness behaviour). The design and its decisions:
[ORCHESTRATION_PLAN.md](ORCHESTRATION_PLAN.md).

---

## 0. In one minute

The research engine runs long research as a **book**: a tree of tasks (plan → explore →
probe), every step written to an append-only, hash-chained ledger. The **kit** plugs it into
any agent harness that speaks MCP, in one of two ways:

| | **Push**: the orchestrator opens sessions | **Pull**: sessions take tasks |
|---|---|---|
| You write | One small `AgentPort` (open a session with a message) | **Nothing** |
| Harness needs | An API to start a chat session | Only an MCP connection |
| Fits | NexusAI, your agent API, any A2A or HTTP agent | Claude Code, Cursor, any MCP client |
| Run | `Orchestrator(engine, port, mcp).run(book)` | `research-engine mcp --db books.db` |

Either way each **task goes to one session**. The session reads the notebook, keeps its
checklist up to date, researches through the `research_` tools, and finishes with
`research_submit`. The engine checks every result before it keeps it.

```
            ┌────────────── research-engine ───────────────┐
 trigger ──►│ ORCHESTRATOR (push)       ENGINE + BOOK      │
 (person,   │   opens a session  ──►    plan, cycles,      │
  schedule, │   per task               checks, budget,     │
  signal)   │                          checkpoints, trace  │
            │ RESEARCH MCP SERVER  ◄── every research_ call │
            └───────┬─────────────────────────▲────────────┘
     AgentPort      │ first message           │ research_read_book · research_<source>
     (push only)    ▼                         │ research_update_plan · research_submit
            ┌──────── your harness: one fresh chat session per task ────────┐
            └────────────────────────────────────────────────────────────────┘
```

## 1. Words

| Word | Means |
|---|---|
| **Book** | One piece of research: its goal, tree, findings, sources, spend and every step. |
| **Task** | One step a session does: `plan` (kickoff), `explore`, `probe`, `consolidate`. |
| **Task profile** | The role, instructions and starting checklist of a task kind. Travels in the first message, so one agent with one fixed system prompt can do every kind. |
| **Research profile** | What the book looks for: `3gpp-patents`, `ml-research`, `general`, or your own. Sets the words and the rating criteria. |
| **Cycle** | Explore until a limit (tasks, tokens, money, hours) or nothing is left; then one **consolidate** task ranks the ideas, merges duplicate findings, picks next directions and writes a **checkpoint**. |
| **Steer** | The person's direction: focus, avoid, add directions, drop directions, criteria weights, a note. Every later task and the ranking follow it. |
| **Trigger** | What starts a cycle: `user`, `auto`, `signal` (a new 3GPP meeting, a paper), `suggested`, `schedule`. |

## 2. The engine on its own

```python
from research_engine.engine import Engine
from research_engine.config import EngineConfig, CycleLimits
from research_engine.store import SqliteStore
from research_engine.tools import ArxivTools

engine = Engine(SqliteStore("books.db"),
                EngineConfig(max_parallel=3, consolidate=True, cycle=CycleLimits(hours=24)),
                tools=ArxivTools(), model=my_model)       # push driver: the engine calls a model
engine.start("sparse", "Cheaper sparse attention", goal, profile="ml-research")
engine.tick("sparse")                                    # one cycle, then a checkpoint
engine.continue_("sparse", "user", steer=Steer(focus=["KV cache"]))
engine.tick("sparse")
```

Or drive each task yourself: `next_task` → `call_tool` / `record_tool` → `check_result` →
`submit_result`. `research-engine serve --db books.db` shows the books in a browser.

## 3. Push: the orchestrator and your `AgentPort`

### 3a. The port: one method required, two optional

```python
from research_engine.kit import QuotaError, SessionBrief

class MyAgentPort:
    def open_session(self, brief: SessionBrief) -> str:
        """Start a fresh chat session with brief.prompt as its first message, named
        brief.title. Return the session id AT ONCE; don't wait for the work."""
        r = http.post("/sessions", json={"agent": "researcher", "title": brief.title,
                                         "message": brief.prompt})
        if r.status_code == 429:
            raise QuotaError("rate limited", retry_after=float(r.headers.get("Retry-After", 60)))
        r.raise_for_status()
        return r.json()["id"]

    def stop_session(self, session_id: str) -> None:
        http.post(f"/sessions/{session_id}/stop")

    # Optional. With it, a halted session is asked to continue in place.
    def send(self, session_id: str, message: str) -> None:
        http.post(f"/sessions/{session_id}/messages", json={"message": message})

    # Optional. With it, the chat list shows the task's state.
    def rename_session(self, session_id: str, title: str) -> None:
        http.patch(f"/sessions/{session_id}", json={"title": title})

    # Optional. With it, the book knows what sessions spent: the daily cap and a cycle's
    # token limit then work. Tokens are enough; usd_micros only if your harness knows prices.
    def usage(self, session_id: str) -> Cost | None:
        u = http.get(f"/sessions/{session_id}/usage").json()
        return Cost(tokens=u["input_tokens"] + u["output_tokens"])
```

### 3b. Wire it

```python
from research_engine.kit import Orchestrator, ResearchMcp

engine = Engine(SqliteStore("books.db"), EngineConfig(max_parallel=3), tools=my_sources)
mcp = ResearchMcp(engine)                            # secret: env RESEARCH_KIT_SECRET
app.mount("/mcp/research", mcp.asgi_app())           # or mcp.serve_http(4310) / serve_stdio()
orch = Orchestrator(engine, MyAgentPort(), mcp)
orch.listeners.append(on_event)                      # ProjectEvent → your UI / database

orch.start("redcap", "Cut RedCap paging power", goal, profile="3gpp-patents")
orch.run("redcap")                                   # returns at once
orch.run("redcap", steer=Steer(focus=["eDRX"], note="Stay within Rel-18."))   # next cycle
orch.pause("redcap", "the person asked"); orch.resume("redcap")
orch.wrap_up("redcap")                               # stop exploring; consolidate what was found
orch.session_ended(session_id)                       # when your harness says a turn ended
```

Configure your agent once with the research MCP server, like any other MCP server. Every
session gets it; the task and token in the first message tie a session to its task.

### 3c. What the orchestrator does for you

| When | It does |
|---|---|
| A cycle starts | Opens a session per ready task, up to `max_parallel`, named `Plan · …`, `Explore · …`, `Checkpoint · Cycle 2` |
| A session updates its plan with a `title` | Renames the session |
| A session submits | Renames it `Done · … · 0.84`, emits `thread_done` (and `idea` above the score bar), fills the free slot |
| Every direction is done, or a cycle limit is hit | Opens the one consolidate session; then closes the cycle and emits `checkpoint` and `run_done` |
| A session ends without submitting | Asks it once to continue from its checklist (`send`); else hands the task back and opens a fresh session that starts from the checklist as it was left. After 3 stops the task fails with the reason |
| A session goes silent past its lease | Stops it and does the same |
| `open_session` raises `QuotaError`, or the daily budget runs out | Pauses the book and resumes by itself at `retry_after` or the next UTC midnight |
| `open_session` raises anything else | Leaves the task waiting, emits `stuck`, tries again in a minute |
| `auto_continue=True` and a checkpoint left directions | Starts the next cycle by itself, within the daily cap |

Events (`ProjectEvent.kind`): `thread_started`, `plan_updated`, `thread_done`, `idea`,
`checkpoint`, `run_done`, `paused`, `resumed`, `halted`, `stuck`.

## 4. Pull: no adapter at all

```sh
export RESEARCH_KIT_SECRET=$(openssl rand -hex 16)   # shared by every server process
research-engine mcp --db books.db                    # stdio
research-engine mcp --db books.db --port 4310 --tools arxiv   # HTTP on 127.0.0.1
```

Add it to any MCP client. A session then loops: `research_next_task` → work →
`research_submit` → next. Cycles start only from a trigger (`engine.continue_`). Several
server processes can share one book: tokens are an HMAC with the shared secret, and the
store catches each process up with the others.

## 5. What a session sees and calls

**The first message** (rendered and linted by the engine; shortened):

```
## Role
You research one direction in a search for patentable ideas in 3GPP work.
## Goal
Can PEI timing skip empty paging occasions?
## Direction from the person
Focus on: eDRX. Stay within Rel-18.
## What the book already knows
[f3] RAN1#118 left sub-grouping for further study. [RAN1-118-report]
## Being explored now (don't duplicate)
- Wake-up signal sequence design: Can the LP-WUS sequence carry a sub-group id?
## Searches already run
- LP-WUS sub-grouping
## Instructions
1. Research this direction and report findings with their sources. ...
## Your steps
- [x] Read what the book knows (done by an earlier session)
- [ ] Search for sources on this direction
- [ ] Read the most relevant sources
- [ ] Find the closest prior art and how this differs
- [ ] Submit findings, the idea and next directions
## Tools
- research_search_tdocs(query: string): ...
## Reply format
Work only through the research_ tools ... Keep Your steps current with research_update_plan ...
When you are done, call research_submit with your report as result: {...}
## Your task handle
task: redcap/task-41
token: 3f9c…
```

**The tools** (`research_` prefix; every call carries `task` and `token`):

| Tool | Does | Sent twice |
|---|---|---|
| `next_task` | Pull mode: take the next task's whole brief | Gives the next task |
| `read_book` | Live: findings for this task, work in progress, searches run, sources read, steps left | Reads only |
| `<source>` | One per source (`search_tdocs`, `arxiv_search`, …). Checked, run, recorded; what it fetches may be cited | Repeats nothing with a `request_key` |
| `update_plan` | The whole checklist, optional new title. One step `in_progress`; a Submit step is always last | The same plan changes nothing |
| `submit` | The result. Checked first: each problem is named and nothing is kept, so the session fixes and resends (3 tries). Each refusal is in the book (`result.refused`) | Answers "Already received" |

**The result**, richest for `explore`:

```json
{"status": "done", "summary": "Per-PO WUS cuts wake-ups; one tdoc comes close.",
 "findings": [{"claim": "...", "cites": ["R1-2409876"], "confidence": "med", "builds_on": ["f3"]}],
 "prior_art": [{"source": "R1-2409876", "how_differs": "keyed per paging occasion, not per group"}],
 "blockers": [], "proposals": [{"title": "...", "question": "...", "why": "..."}],
 "ratings": {"novelty": 0.8, "fit": 0.9, "feasibility": 0.7, "patentability": 0.8},
 "reason": "..."}
```

A consolidate task adds `"consolidation": {"ranking": [{"node_id": "t3", "why": "...",
"score": 0.7}], "duplicates": [{"keep": "f2", "drop": ["f7"], "why": "..."}],
"key_findings": ["f2"]}`. The checkpoint keeps both numbers for each idea: `score` (its own
self-ratings plus its evidence) and `consolidator_score`.

**Read versus listed.** A search tool returns `listed_ids` (titles and snippets), a read tool
`source_ids`. Only what a task read may go in `cites`; what it only saw in a listing goes in
the finding's `search_results`. The tool answer says which is which (`[read, you may cite:
…]`, `[listed only, not citable until read: …]`), the check says so if a session mixes them
up, and in the push driver a listed-only cite is moved to `search_results` (a finding with
nothing read behind it is not kept).

## 6. Cycles, steering and triggers

```python
EngineConfig(consolidate=True, cycle=CycleLimits(hours=24, tokens=500_000, tasks=30))
engine.wrap_up(book, "enough for today")   # end exploring now; the consolidate task runs next
engine.steer(book, Steer(focus=[...], avoid=[...], add_directions=[...], drop=["t4"],
                         weights={"novelty": 2.0}, note="..."))
engine.continue_(book, Trigger(kind="signal", note="RAN1#119 tdocs are out"))
engine.signal(book, Signal(...))      # marks touched directions stale; they run again first
```

- `avoid`: matching proposals are refused with the reason. `focus`: matching directions run
  first. `drop`: prunes a direction and what grew under it (refused while it runs).
  `weights`: change the score. The steer reaches every later prompt.
- The checkpoint keeps the consolidator's order; ideas it left out follow by score. If the
  consolidate task fails, the engine ranks by score and says so (`by: "engine"`). A
  consolidate task that waited for budget runs first in the next cycle.
- The root's open directions are capped (`max_children`); finished ones don't count, so
  later cycles can always open new directions.

## 7. The trace: every step, findable

```sh
research-engine trace redcap --db books.db                    # the whole book
research-engine trace redcap --db books.db --task task-41     # one task, start to finish
research-engine trace redcap --db books.db --session chat-9   # what one harness session did
research-engine trace redcap --db books.db --node t3 --json   # for scripts
```

Each line: entry number, time, who (engine, model, person, harness), run, node, task,
session, and what happened. The harness's session ids are in the book (`session.linked`), and
the kit logs every MCP call to the `research_engine.kit` logger with the task, tool, outcome
and time taken.

## 8. Building an adapter, step by step

1. **Implement `AgentPort`** (§3a). `open_session` must return at once.
2. **Configure your agent with the research MCP server** (`asgi_app()`, `serve_http`, or a
   stdio command). An agent with only the research tools is best: fewer tools, better
   choices, cheaper turns.
3. **Call `orch.session_ended(session_id)`** when your harness reports a session's turn
   ended. Optional (the lease catches silent sessions), but it resumes halted work at once.
4. **Listen to `ProjectEvent`s** and store or show them.
5. **Test with the fake harness**, then once on your real agent:

```python
from research_engine.kit.testing import FakeHarness, good_agent
h = FakeHarness(mcp, agent_for=lambda brief: good_agent)
orch = Orchestrator(engine, h, mcp, spawn=lambda fn: fn())
orch.run("book"); h.play()                       # a whole cycle, no model, no threads
```

## 9. Worked examples

### 9a. Your product: a Python backend beside an agent API

```python
# backend/research.py
engine = Engine(SqliteStore(DATA / "research.db"), EngineConfig(max_parallel=3),
                tools=KgSources())                   # your 3GPP knowledge graph, in-process
mcp = ResearchMcp(engine)
app.mount("/mcp/research", mcp.asgi_app())           # beside /mcp/system and /mcp/3gpp
orch = Orchestrator(engine, AgentApiPort(AGENT_URL, KEY, agent="researcher"), mcp)

def on_event(e):
    if e.kind == "thread_done":  projects.add_activity(e.root_id, e.title, e.text)
    if e.kind == "idea":         projects.save_artifact(e.root_id, kind="idea", score=e.score)
    if e.kind == "checkpoint":   projects.save_artifact(e.root_id, kind="checkpoint", body=e.data)
    frontend_events.publish(e)
orch.listeners.append(on_event)
```

`KgSources` lists two tools: `search_tdocs` (role `doc_search`, lists ids, nothing citable)
and `read_tdoc` (role `doc_read`, returns `source_ids=[doc.id]`). Give the agent API a
"researcher" agent with only `/mcp/research`. Sessions keep running when their stream is
dropped, so `open_session` only starts one.

### 9b. NexusAI: Posty starts research

`backend/src/nexusai/modules/research/`: each task is a session of the research agent
(`researcher.md`, hidden, tools: only the research server's). The **Research** built-in
integration starts the kit's MCP server over stdio (`research/stdio.py`, arXiv and web), so
NexusAI uses the kit exactly as any MCP harness would. Research settings: the model, how
many sessions at once, and how long a cycle explores (`cycle_tasks`, default 25;
`cycle_hours`; `cycle_tokens`). Commands, also open to Posty: `research.start`, `research.run`,
`research.continue` (with a direction), `research.pause`, `research.resume`,
`research.wrapUp`. Token use comes from NexusAI's own log of model calls.

### 9c. Claude Code (pull)

```sh
claude mcp add research -- research-engine mcp --db ~/books.db --tools arxiv
```

Then in any session: "Take research tasks with research_next_task until there are none."

## 10. Standards it follows

| Piece | Follows |
|---|---|
| Checklist entries (`content`, `status`, `priority`), whole list on each update | Agent Client Protocol agent plan; Codex `update_plan`; Claude Code todos |
| Session names, renamed as the task moves | ACP `session_info_update` (`title`) |
| Task states | A2A v1.0 task states; MCP Tasks extension |
| No protocol sessions; version per request; `server/discover`; `resultType` | MCP 2026-07-28 (2025-11-25 `initialize` still answered) |
| Every write safe to resend | MCP 2026-07-28 removed stream resumption: a dropped request is sent again |
| No sampling | Deprecated in MCP 2026-07-28; the kit passes prompts and takes tool calls instead |

## 11. FAQ

**Does a session ever ask the orchestrator something?** No. It reads the notebook, researches
and submits. What it leaves open becomes a proposal for a new session.

**What stops two sessions doing the same thing?** Every prompt lists what is being explored
now, searches run and sources read; proposals too close to any direction are refused with the
name of the one they match.

**What if the model makes up a source?** A cite must be something read in this task or behind
a finding already in the book. `research_submit` names the bad cite and keeps nothing; the
session fixes it.

**Where is the data?** In the store you give the engine (SQLite by default). The HTTP server
answers only `127.0.0.1` with a local `Origin`.
