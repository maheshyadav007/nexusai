# Plan: research as a plug-and-play orchestrator for any agent harness

Status: **built** (2026-12-04), on the `research-engine` branch. How to use it and how to build
an adapter, with examples: [KIT_GUIDE.md](KIT_GUIDE.md). The plan below is kept as written;
this table says where it landed.

| Planned | Built as |
|---|---|
| 1.1 `AgentPort` | `research_engine.kit.port`: `open_session`, `stop_session`; optional `send`, `rename_session`; `QuotaError` |
| 1.2 Orchestrator | `research_engine.kit.Orchestrator`: event-driven, timers for leases and pauses, halts continue in place or in a fresh session (`max_halts` 3), pause on quota or budget |
| 1.3 Research MCP server | `research_engine.kit.ResearchMcp`: stdio, HTTP, ASGI; MCP 2025-11-25 and 2026-07-28; stateless HMAC tokens; writes safe to resend; `research_update_plan` added; `research_ask_parent` dropped (sessions never ask) |
| 1.4 Session prompt | Task profiles (`task_profiles.py`) with a starting checklist and a session name per kind; tool names and how to finish in the prompt |
| 1.5 Conformance kit | `research_engine.kit.testing.FakeHarness` with scripted agents; `tests/test_kit.py` |
| The research cycle (R1–R4) | Rich contracts, `check_result`, coverage in every prompt, consolidate task, checkpoints, steer, `continue_`, triggers |
| Pull mode (added) | `research_next_task`; `research-engine mcp` |
| Trace (added) | `research-engine trace`; `session.linked`, `result.submitted`, `plan.updated` entries |
| 2.1 NexusAI | `backend/src/nexusai/modules/research/port.py` (Researcher sessions), `mcp_research_*` tools for Researcher sessions only, `research.run` and `research.continue` (Posty can call both) |
| 2.2 Your agent API | Worked example in KIT_GUIDE §9a; not built (it lives in your product) |
| D5 tool scoping | NexusAI: option A (a Researcher agent that sees only the research tools) |

## The idea in one picture

A **harness** is anything that runs an agent in chat sessions with tools: NexusAI, your other
product (an agent behind an API, MCP tools already connected), Claude Code. We don't replace
the harness. We sit beside it and hand it work.

```
 ┌──────────────────── research-engine (this package) ─────────────────────┐
 │                                                                          │
 │  ORCHESTRATOR  ── decides what runs next, writes each task's prompt,     │
 │       │           keeps the book, the budget and every rule              │
 │       │                                                                  │
 │       │  (1) "open a fresh session with this prompt"                     │
 │       ▼                                                                  │
 │  AgentPort ◄── the ONLY thing a harness implements (about 50 lines)      │
 │                                                                          │
 │  RESEARCH MCP SERVER ◄── (3) the session calls back: read the book,      │
 │       ▲                  search/read sources, submit its result          │
 └───────┼──────────────────────────────────────────────────────────────────┘
         │
 ┌───────┼──────────── the harness (NexusAI, your product, ...) ────────────┐
 │       │                                                                  │
 │   (2) chat session ── tools it can use:                                  │
 │         • system tools      (the harness's own: files, mail, ...)        │
 │         • research MCP      (ours: book, sources, submit)                │
 └──────────────────────────────────────────────────────────────────────────┘
```

So it is **prompt passing** plus **one MCP server for the way back**:

1. The orchestrator picks a ready task and asks the harness to open a **fresh session** with
   that task's prompt. One task, one session, one clean context.
2. The session works with its tools. Research sources (arXiv, web, 3GPP) come through our MCP,
   so the engine sees every fetch and the citation check stays real.
3. The session finishes by calling `research_submit`. That call reaches the orchestrator, which
   checks the result, merges it into the book and opens the next sessions.

Nothing in the harness changes except: connect one MCP server and write one small `AgentPort`.

## How a session works: read, research, finish

A session never asks the orchestrator anything. Everything it needs is in its prompt and in the
notebook, so it simply:

1. **Reads the notebook** (`research_read_book`): what is known, what was tried, what failed.
2. **Researches** (`research_search`, `research_read`).
3. **Finishes** (`research_submit`). The engine notes the result in the book: findings,
   ratings, proposals for next tasks, and blockers (obstacles it found, with cites).

What one session doesn't cover becomes a proposal, and the orchestrator gives it to a new
session. That is how the tree grows; no session waits on another.

## The research cycle: what the kit must keep

Four things, each one a rule the kit enforces, not a hope in a prompt.

```
 problem ──► EXPLORE ──────────────► CONSOLIDATE ──► CHECKPOINT ──► wait for a trigger
 statement   tasks to sessions,      merge, dedupe,   ranked ideas,       │
             in parallel, until      rerank            open directions,    │
             the day or budget                         coverage, spend     │
             is over                                                       │
    ▲                                                                      │
    └──── continue: auto · by the user · with a new direction ◄────────────┘
          triggers: new 3GPP meeting or paper · the user · a suggested direction
```

### R1. Rich task and submission contracts, so nothing is repeated or lost

**What a session gets** (`TaskBrief`, in its prompt and from `research_read_book`, read live):

```json
{
  "task_id": "task-12", "cycle": 3, "kind": "explore",
  "problem": "Cut RedCap paging power without missing pages.",
  "direction": {"title": "Page-aware wake-up signal", "question": "...", "why": "...",
                "from": "task-4", "builds_on": ["f7", "f9"]},
  "steer": {"focus": ["eDRX interplay"], "avoid": ["UE-side ML"],
            "note": "From the user, cycle 3: stay within Rel-18 signalling."},
  "criteria": [{"name": "novelty", "means": "Not in any tdoc or patent read so far."}, "..."],
  "known": {"top_findings": ["f7: ...", "f9: ..."], "blockers": ["b2: ..."]},
  "coverage": {
    "tried":       [{"task": "task-3", "title": "Group paging", "outcome": "merged, 0.71"}],
    "in_progress": [{"task": "task-11", "title": "PEI timing", "question": "..."}],
    "queries_run": ["RedCap paging early indication", "eDRX PTW"],
    "sources_read": ["R1-2401234", "R2-2405678"]
  },
  "limits": {"max_steps": 8, "tokens": 40000, "deadline": "2026-12-05T18:00"}
}
```

**What a session sends back** (`Submission`, the argument of `research_submit`):

```json
{
  "task_id": "task-12", "status": "done",
  "summary": "WUS keyed to paging occasion cuts wake-ups; one prior tdoc comes close.",
  "searched": [{"query": "wake-up signal paging occasion RedCap", "tool": "search_tdocs", "hits": 9}],
  "read": [{"id": "R1-2409876", "useful": true, "note": "Closest prior art: WUS per group, not per PO."}],
  "findings": [
    {"claim": "...", "cites": ["R1-2409876"], "confidence": "med", "kind": "prior_art",
     "builds_on": ["f7"]},
    {"claim": "...", "cites": ["R1-2409876", "f9"], "confidence": "med", "kind": "gap"}
  ],
  "idea": {"title": "Per-PO wake-up signal", "claim": "...",
           "differs_from": [{"source": "R1-2409876", "how": "keyed per PO, not per group"}]},
  "blockers": [{"what_fails": "...", "because": "...", "cites": ["..."]}],
  "proposals": [{"title": "...", "question": "...", "why": "...",
                 "not_same_as": ["task-11"], "expected_value": "high"}],
  "ratings": {"novelty": 0.8, "fit": 0.9, "feasibility": 0.7, "impact": 0.6}
}
```

**What the engine checks, so a weak model can't falter:**

| Check | On a miss, the tool answers |
|---|---|
| Every cite was read in this task, or is a book finding | "R1-x was never read. Read it with research_read, or drop it." (exists) |
| `read` matches the engine's own fetch log | Unlisted reads are added from the log; false ones refused |
| A proposal is not like anything tried, in progress or already proposed (similarity) | "Too close to task-11 'PEI timing'. Say how it differs in not_same_as, or drop it." |
| `idea.differs_from` names the closest prior art read | "Name the closest source you read and how this differs." |
| A query already run in this book | The search answers from the book's cache, marked "already run in task-3" |
| A source already read in this book | The read answers with a short note and the findings that cite it |
| Ratings cover every criterion; the shape is right | The exact error and the expected shape (exists) |

### R2. A cycle: explore, then consolidate, rerank and checkpoint

- **Explore** runs until the cycle's limit: a budget (tokens or money), a deadline ("a day"),
  or nothing left ready. Each limit is a setting per book.
- **Consolidate** runs once, when the last session of the cycle finishes. It is one more
  session with a `consolidate` task (same port, same MCP), plus checks in the engine:
  - merge duplicate findings (same claim, same sources) and keep the links;
  - **rerank** the ideas by the profile's criteria, the strength of their evidence and the
    closest prior art; drop or park the weak ones;
  - list the open directions worth a next cycle, ranked.
- **Checkpoint**: a `CheckpointWritten` event in the book with the ranked ideas, open
  directions, coverage (queries, sources, branches) and spend. A checkpoint is what the user
  reads, what the next cycle starts from, and what can be compared cycle to cycle.

### R3. Continue: three ways, the user's direction baked in

| How | What happens |
|---|---|
| **Auto** | The next cycle starts by itself when its trigger fires (below), within the daily cap |
| **The user: "continue"** | The next cycle starts from the last checkpoint's top open directions |
| **The user: a change of direction** | A `Steer` is recorded first, then the cycle starts |

A **`Steer`** is a durable event, not a chat message, so every later task and the rerank obey it:

```json
{"focus": ["eDRX interplay"], "avoid": ["UE-side ML"],
 "add_directions": [{"title": "Network-side paging prediction", "question": "...", "why": "..."}],
 "drop": ["task-7"], "weights": {"novelty": 1.5},
 "note": "Stay within Rel-18 signalling."}
```

It shows in each `TaskBrief.steer`, changes which proposals are opened, and changes the rerank.

### R4. Triggers: what starts a cycle

| Trigger | Source | Today |
|---|---|---|
| **Event** | A new 3GPP meeting's tdocs, a new arXiv paper, a patent publication | `Signal` exists: it marks touched branches stale. Feeds are decided later |
| **The user** | "Continue", or a steer | `open_run` exists; `Steer` is new |
| **Suggested direction** | The checkpoint's top open directions, offered to the user (or auto-accepted) | New |
| **Schedule** | "Every night", within the daily cap | The harness's own schedules (NexusAI has `schedule.due`) |

Every trigger becomes the same call: `orch.continue_(root_id, trigger, steer=None)`.

### What is new for R1 to R4

| Piece | Exists | New |
|---|---|---|
| Contracts | `TaskResult`, `Finding`, `Blocker`, `ThreadProposal`, ratings | `TaskBrief` with coverage and steer; `Submission` with `searched`, `read`, `idea.differs_from`, `not_same_as`, `builds_on`; `Steer`; `Checkpoint` |
| Anti-repeat | `already_tried`, sibling titles, cite check | Live coverage across the whole tree, proposal dedupe, query and source caches |
| Cycle | Runs, daily cap, leases | Cycle limits (deadline, budget), the `consolidate` task, rerank, `CheckpointWritten` |
| Continue and triggers | `Signal` → stale, `open_run` | `Steer`, `continue_`, suggested directions |

## Three kinds of tools in every session

| Kind | Who provides it | Examples | The engine sees it? |
|---|---|---|---|
| System tools | The harness | files, mail, calendar | No, and doesn't need to |
| Research sources | **Our MCP** (arXiv, web built in; your own tools proxied) | `research_search`, `research_read` | Yes: every fetch is recorded, so it may be cited |
| Notebook and engine | **Our MCP** | `research_read_book`, `research_submit` | Yes: this is how results come back |

## Phase 1: the kit (inside `research-engine`, no harness code)

Everything a harness needs, built and tested once.

### 1.1 `AgentPort`: what a harness implements

```python
class AgentPort(Protocol):
    def open_session(self, brief: SessionBrief) -> str:
        """Start a fresh chat session with brief.prompt as its first message, with the research
        MCP connected (brief.mcp). Return at once with the harness's session id; don't wait
        for the work. The session reports back through the MCP."""

    def stop_session(self, session_id: str) -> None:
        """Optional: stop a session whose task was handed back or the run cancelled."""

@dataclass(frozen=True)
class SessionBrief:
    task_id: str          # e.g. "task-12"
    token: str            # one-time secret: every MCP call must carry it (see 1.3)
    title: str            # a short name for the chat list, e.g. "Thread: page-aware routing"
    prompt: str           # the whole first message, rendered and linted by the engine
    mcp: McpEndpoint      # url (and transport) of the research MCP server
```

### 1.2 The orchestrator

```python
orch = Orchestrator(engine, agents=MyAgentPort(), sources=Combined(ArxivTools(), my_tools))
orch.start("redcap", "Cut RedCap paging power", goal, profile="3gpp-patents")  # creates the book
orch.run("redcap")            # opens sessions up to max_parallel, returns at once
orch.status("redcap")         # running sessions, ready tasks, spend
orch.stop("redcap")           # stops opening sessions; running ones may finish
orch.listeners.append(fn)     # ProjectEvent: thread_started, thread_done, idea, checkpoint, run_done, stuck
```

- **Event-driven, no polling.** It fills free slots when a run starts, when a session submits,
  and when a lease runs out (checked lazily, as today).
- **One session per task.** A session that goes silent past its lease is stopped (if the port
  can) and its task runs again in a new session.
- **The run ends by itself** when nothing is running and nothing is ready or affordable. (This
  closes the "runs that don't close themselves" gap.)

### 1.3 The research MCP server

Streamable HTTP on `127.0.0.1` (and stdio for harnesses that start servers themselves). Every
tool takes `task_id` and `token`; a wrong or used-up token is refused, so a session can only
touch its own task and a late session can't write anything.

| Tool | Does | Engine call underneath |
|---|---|---|
| `research_read_book` | What the book knows: findings, open blockers, what was tried | context slice |
| `research_search` | Search sources (arXiv, web, your tools by role). Lists; fetches nothing citable | `call_tool` (search role) |
| `research_read` | Read one source by id. **Fetched, so citable** | `call_tool` (read role) |
| `research_submit` | Findings, blockers, proposals, ratings, as structured arguments | `submit_result` |
| `research_record_source` | Only in mode (b), see Decision D1 | `record_tool` |

Step limits, budget, keeping a confidential idea out of outside tools, and the citation check
all apply, exactly as today. A refused call comes back as a clear tool error the model can act on.

**Why `research_submit` is a tool call:** the three real ML runs lost work to free-text JSON
slips (wrong field names, two objects in one reply). A tool call with a schema is checked by
the harness's own tool calling, and a bad one is answered with the exact error and retried.

### 1.4 The session prompt

The engine already renders and lints each task's prompt. It changes only in its last part:
instead of "reply with one JSON object", it says which `research_*` tools to use and to
finish with `research_submit`. Golden tests cover each kind (plan, explore, probe).

### 1.5 Conformance kit: proof that an adapter is correct

```python
from research_engine.conformance import run_conformance
run_conformance(lambda: MyAgentPort(...))   # in the adapter's own test suite
```

It drives the adapter with scripted sessions that call the real MCP server over HTTP:

- 3 sessions in parallel, each with its own task;
- a session that never submits: handed back after its lease, and runs again;
- a late submit, and a wrong token: refused;
- an unverified citation: the node fails and nothing is kept;
- the daily cap: no session opens beyond it;
- two submits for one task: the second is refused.

**Phase 1 is done when** the conformance kit passes against a fake in-process `AgentPort`,
with the real MCP server, and the engine's existing 632 tests still pass.

## Phase 2: adapters

Each adapter is the `AgentPort` plus wiring. Each must pass the conformance kit.

### 2.1 NexusAI (the full reference adapter)

- `open_session`: creates a NexusAI chat session for a "researcher" agent, with the brief as its
  first message, using the same machinery Posty uses to hand work to other agents.
- The research MCP is registered as a NexusAI connector, allowed for the researcher agent only.
- Its model calls go through NexusAI's gateway as usual (it's an ordinary session).
- **Posty is the voice, not the orchestrator.** Posty gets `start_research`, `research_status` and
  `research_story`. The orchestrator (code) decides what runs; Posty starts projects and reports.
  (NexusAI targets weaker models, so the orchestration is code, not a model's judgement.)
- Each thread is a real chat session: you can open it, watch it, and step in.
- `ProjectEvent`s become messages in the project chat and a notification when the run ends.
- **Replaces** today's `modules/research` direct-to-model loop. The viewer on port 4300 stays.
- **UI** (threads grouped under the project in the chat list) needs a **mockup first**; the
  backend works with the existing chat list before that.

### 2.2 Your product: a Python backend beside an agent API

The worked example in [KIT_GUIDE.md §4b](KIT_GUIDE.md). Facts it rests on (confirmed 2026-12-04):

- The agent API starts a session from a message and **keeps it running if its stream (Vercel
  AI SDK SSE) is dropped**. So `open_session` only starts it; completion arrives as
  `research_submit`, never by reading the stream.
- Every session gets **every MCP server the agent is configured with**. So tool scoping is
  Decision D5.
- The backend already serves `/mcp/system` and `/mcp/3gpp`. The kit adds `/mcp/research`, the
  orchestrator and the books **in the same backend**. `research_search` and `research_read` call
  the 3GPP knowledge-graph code in-process, and results become project artifacts through the
  backend's own code, not through MCP.

### 2.3 Claude Code / plugin packaging (optional)

For harnesses with plugins: a plugin folder with `.mcp.json` (the research MCP) and a
`SKILL.md`. Here the harness's own coordinator opens the threads (its subagents or project
threads) and uses `research_next_task` to pull work instead of an `AgentPort`. Same MCP server,
same rules.

**Phase 2 is done when** 2.1 and 2.2 pass the conformance kit, and one short real NexusAI run
(about 50–100k tokens, only with your OK) shows threads as chat sessions.

## Phase 3: docs and examples

In the viewer's docs page (`/docs`), and as files:

1. **Concepts:** orchestrator, book, sessions, the three kinds of tools, profiles.
2. **Quickstart:** a fake agent in 30 lines, running end to end with no model.
3. **Write an adapter:** four steps: implement `AgentPort`, connect the MCP, run the
   conformance kit, show the threads. NexusAI as the worked example.
4. **Reference:** `AgentPort`, `SessionBrief`, `ProjectEvent`, every MCP tool with its JSON
   schema, config fields.
5. **Security:** localhost only, per-task tokens, confidential profiles and outside tools.
6. **Troubleshooting:** the session never submits, refused citations, budget refusals.

`examples/`: `minimal/` (in-process fake), `http_agent/` (2.2), `nexusai/` (a pointer to the
module with notes), `claude_code_plugin/` (2.3).

## Decisions needed

| # | Question | Recommendation |
|---|---|---|
| D1 | Citations: (a) sources come through our MCP, so fetches are seen; or (b) sessions use their own tools and report sources with `research_record_source` | **(a) by default**, with (b) available per tool for sources only the harness can reach. (b) trusts the agent. |
| D2 | Where the MCP server runs | In the orchestrator's process, on `127.0.0.1` |
| D3 | Can your product's API attach an MCP server per session, or only per agent? | **Answered: per agent only**, every session gets every configured server. Works, as the task id and token are in the prompt; see D5. |
| D4 | In NexusAI: does starting research ask first? | Ask first (it spends allowance); can be set to Allow |
| D5 | Your product: research sessions would see `/mcp/system` + `/mcp/3gpp` + `/mcp/research` | **A:** a separate researcher agent with only `/mcp/research` (best, if the API allows); **B:** the backend hides system/3GPP tools from research sessions; **C:** all visible, still correct because only `research_read` fetches can be cited |

## Is it feasible? Risks

| Risk | Why it matters | Mitigation |
|---|---|---|
| A session never calls `research_submit` | The task would hang | Lease: handed back and retried; after N tries the node fails with the reason |
| The harness API can't connect an MCP server | No way back | Fallback: the session's final message is parsed (today's parser, with its fixes) |
| Weak models misuse tools | Lost work | Tool calls are schema-checked; errors name the expected shape (done for JSON already) |
| Cost: one session per task re-sends context | More tokens | The prompt is the slice the engine already caps (`prompt_token_cap`); no chat history |
| The harness's session limits | Fewer parallel threads | `max_parallel` per book |
| Too many tools per session (every configured MCP server) | Slower, costlier turns; worse tool choice | D5: a researcher agent with only `/mcp/research` |
| Latency of the extra MCP hop | Thought to slow things down | Not an issue: ~5–50 ms per call against 2–20 s per model turn; sources are called in-process |

## Effort

| Phase | Work | Size |
|---|---|---|
| 1 | AgentPort, orchestrator, MCP server, prompt change, conformance kit | Medium |
| 1 (R1–R4) | Rich contracts and checks, cycle with consolidate and checkpoint, steer, continue and triggers | Medium to large |
| 2.1 | NexusAI adapter (backend), Posty tools, events | Medium |
| 2.1 UI | Threads under the project in the chat list | Medium, mockup first |
| 2.2 | HTTP agent example | Small |
| 2.3 | Plugin packaging | Small, optional |
| 3 | Docs and examples | Small to medium |

## What stays, what changes

- **Stays:** the whole engine (book, tree, budget, leases, checks, profiles, viewer, arXiv
  tool, contracts, 632 tests).
- **Added:** `orchestrator.py`, `mcp/`, `conformance/`, `examples/`, docs.
- **Changes:** NexusAI's `modules/research` becomes an adapter on the kit instead of calling the
  model itself. The push driver (`engine.tick` with a `Model`) stays for harnesses with no
  sessions at all.
