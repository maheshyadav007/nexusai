# Plan: research as a plug-and-play orchestrator for any agent harness

Status: **plan only, nothing built yet.** Written 2026-12-04 for review. How to use it and how to
build an adapter, with examples: [KIT_GUIDE.md](KIT_GUIDE.md). It replaces how
NexusAI uses the engine today (the engine calling the model itself) with the shape below.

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

## Version 1: one task, one session, results noted

A session can't stop mid-task to ask the orchestrator something and wait for the answer: the
harness runs it on its own and only the session decides when it ends. So version 1 is one-shot:

1. The orchestrator gives **one task** to **one fresh session** (a branch of the research tree).
2. The session does the task with the research tools, start to finish, without asking anyone.
3. It ends with `research_submit`, and the engine **notes the result** in the book: findings,
   ratings, proposals for next tasks, and any open questions.

A question the session can't answer itself is **not asked; it is noted**. It goes in the report
as a blocker (`{"question": ..., "why": ...}`), the book keeps it, and later tasks see it through
`research_read_book`. The engine already works this way today, so nothing new is needed for it.

**Later (not in version 1):** `research_ask_parent`, where a session asks and waits for an
answer. It needs either a harness that can pause a session, or the orchestrator answering
inside the tool call (a second model call). See "Later" at the end.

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
orch.listeners.append(fn)     # ProjectEvent: thread_started, thread_done, idea, run_done, stuck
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
| `research_submit` | Findings, open questions (blockers), proposals, ratings, as structured arguments | `submit_result` |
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
| A session needs an answer mid-task | It can't ask in version 1 | It notes the question as a blocker and finishes with what it has; later tasks see it |
| Latency of the extra MCP hop | Thought to slow things down | Not an issue: ~5–50 ms per call against 2–20 s per model turn; sources are called in-process |

## Effort

| Phase | Work | Size |
|---|---|---|
| 1 | AgentPort, orchestrator, MCP server, prompt change, conformance kit | Medium |
| 2.1 | NexusAI adapter (backend), Posty tools, events | Medium |
| 2.1 UI | Threads under the project in the chat list | Medium, mockup first |
| 2.2 | HTTP agent example | Small |
| 2.3 | Plugin packaging | Small, optional |
| 3 | Docs and examples | Small to medium |

## Later

- `research_ask_parent`: a session asks the task above it a question and waits. Two ways, both
  after version 1: the orchestrator answers inside the tool call with a short model call, or a
  harness that can pause a session gets the answer as its next message.
- Questions noted in the book become their own tasks automatically (today they are only shown).

## What stays, what changes

- **Stays:** the whole engine (book, tree, budget, leases, checks, profiles, viewer, arXiv
  tool, contracts, 632 tests).
- **Added:** `orchestrator.py`, `mcp/`, `conformance/`, `examples/`, docs.
- **Changes:** NexusAI's `modules/research` becomes an adapter on the kit instead of calling the
  model itself. The push driver (`engine.tick` with a `Model`) stays for harnesses with no
  sessions at all.
