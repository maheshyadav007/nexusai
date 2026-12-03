# Guide: the engine, the kit, and how to build an adapter

Written 2026-12-04, with [ORCHESTRATION_PLAN.md](ORCHESTRATION_PLAN.md). Every example is tagged:

- **Exists:** works today on this branch.
- **Planned:** the API the plan proposes. Not built yet; names may still change in review.

---

## 0. The words

| Word | Means |
|---|---|
| **Engine** | The core: the research tree, the book, the budget, every rule. Exists. |
| **Book** | Everything one piece of research found, tried and spent, append-only. One book per research idea. |
| **Task** | One unit of work for one node of the tree: plan the root, explore a thread, answer a probe. |
| **Harness** | Whatever runs agents in chat sessions with tools: NexusAI, your product, Claude Code. |
| **Kit** | What we ship so any harness can run research: the orchestrator, the research MCP server, the conformance tests. Planned. |
| **Adapter** | The small piece one harness writes: "open a fresh session with this prompt". Planned. |
| **Session** | One chat in the harness. **One task = one fresh session**, so no context is carried over. |

```
  your harness                         research-engine
 ┌──────────────┐  open_session(brief) ┌───────────────────────────────┐
 │  adapter     │◄─────────────────────│ orchestrator  ── engine, book │
 │  (AgentPort) │                      │                                │
 │      │       │                      │                                │
 │   session ───┼── research_* tools ─►│ research MCP server            │
 └──────────────┘                      └───────────────────────────────┘
```

---

## 1. Using the engine on its own (Exists)

You can use the engine with no kit at all. This is what the kit is built on.

### 1a. The engine runs the model itself (push)

Good for scripts and batch jobs: you give it a model function, and it does the rest.

```python
from research_engine import SqliteStore
from research_engine.config import EngineConfig
from research_engine.contracts import Cost
from research_engine.engine import Engine
from research_engine.ports import Completion
from research_engine.tools import ArxivTools

class MyModel:
    def complete(self, prompt: str) -> Completion:
        text = call_your_llm(prompt)                      # any provider
        return Completion(text=text, cost=Cost(tokens=count_tokens(prompt, text)))

engine = Engine(
    SqliteStore("books.db"),
    EngineConfig(max_parallel=2, daily_cap=Cost(tokens=300_000)),
    tools=ArxivTools(),
    model=MyModel(),
)
engine.start("sparse", "Cheaper sparse attention",
             "Find research ideas that make sparse attention cheaper for long context.",
             profile="ml-research")
engine.tick("sparse", "first run")       # runs until nothing is ready, or the cap is hit
```

### 1b. Your code drives each task (pull)

Good when your own agent should do the thinking. The kit's orchestrator is this, automated.

```python
task = engine.next_task("sparse", session="worker-1")   # None: nothing ready, or slots full
print(task.prompt)                                       # the exact prompt to send

# Your agent calls tools. Ours run through the engine and are checked and recorded:
result = engine.call_tool("sparse", task.task_id, "arxiv_search", {"query": "sparse attention"})

# Or run your own tool, but ask first and record after:
why_not = engine.check_tool("sparse", task.task_id, "my_search", {"q": "..."})
if why_not is None:
    engine.record_tool("sparse", task.task_id, "my_search", {"q": "..."}, my_result)

# Finish: the engine checks the cites, merges, scores, and says what is ready next.
outcome = engine.submit_result("sparse", TaskResult(task_id=task.task_id, status="done", ...))
print(outcome.state, outcome.findings, outcome.ready)
```

### 1c. Watching it (Exists)

```bash
research-engine serve --db books.db --port 4200    # shelf, canvas, node panel, readable book
```

---

## 2. Using the kit (Planned)

The kit does the pull loop of 1b for you, with a real chat session per task.

### 2a. Start it

```python
from research_engine import SqliteStore
from research_engine.engine import Engine
from research_engine.config import EngineConfig
from research_engine.contracts import Cost
from research_engine.kit import Orchestrator, ResearchMcpServer      # planned
from research_engine.tools import ArxivTools, Combined

engine = Engine(SqliteStore("books.db"),
                EngineConfig(max_parallel=3, lease_seconds=900, daily_cap=Cost(tokens=500_000)))

mcp = ResearchMcpServer(engine, sources=Combined(ArxivTools(), MyWebTools()),
                        host="127.0.0.1", port=4310)
mcp.start()                                   # streamable HTTP; stdio also offered

orch = Orchestrator(engine, agents=MyAgentPort(), mcp=mcp)   # MyAgentPort: your adapter (§3)
```

### 2b. Run research

```python
orch.start("sparse", "Cheaper sparse attention",
           "Find research ideas that make sparse attention cheaper for long context.",
           profile="ml-research", watch_terms=["sparse attention"])
orch.run("sparse")             # opens up to 3 sessions now, returns at once
```

From here on, it's event-driven:

1. The orchestrator opens a session for each ready task, up to `max_parallel`.
2. Each session works and finishes with `research_submit`.
3. On each submit, the engine merges the result, and the orchestrator opens the next sessions.
4. When nothing is running and nothing is ready (or the cap is reached), the run ends.

### 2c. Hear what happens

```python
def on_event(e):                                   # ProjectEvent
    if e.kind == "thread_started":  ui.add_thread(e.root_id, e.session_id, e.title)
    if e.kind == "thread_done":     ui.post(e.root_id, f"{e.title}: {e.summary}")
    if e.kind == "run_done":        ui.notify(e.root_id, e.summary)   # "11 ideas, best 0.92"
    if e.kind == "stuck":           ui.notify(e.root_id, e.reason)    # "model unavailable", "cap reached"
orch.listeners.append(on_event)

orch.status("sparse")    # running sessions, ready tasks, spent today
orch.stop("sparse")      # open no more sessions; running ones may finish
```

### 2d. Choose what kind of research (Exists)

| Profile | For | Rated on | Idea may go to outside tools? |
|---|---|---|---|
| `3gpp-patents` (default) | Patentable ideas in 3GPP work | novelty, fit, feasibility, patentability | No |
| `ml-research` | Ideas worth a paper | novelty, fit, feasibility, impact | Yes |
| `general` | Well-supported answers | relevance, support, usefulness | Yes |
| your own `Profile(...)` | Anything | your criteria | your choice |

---

## 3. Building an adapter (Planned)

An adapter connects the kit to one harness. Five steps.

### Step 1: implement `AgentPort`

```python
from research_engine.kit import AgentPort, SessionBrief      # planned

class MyAgentPort(AgentPort):
    def open_session(self, brief: SessionBrief) -> str:
        """Start a fresh session with brief.prompt as its first message, with the research MCP
        (brief.mcp.url) connected. Return the session id at once; don't wait for the work."""
        ...

    def stop_session(self, session_id: str) -> None:
        """Optional. Called when a session's task was handed back or the run stopped."""
        ...
```

That is the whole contract. Everything else (what runs next, retries, the book, the checks)
is the kit's.

### Step 2: give sessions the research MCP

Either per session (pass `brief.mcp.url` when you open it) or once for the agent. Both work:
the task id and its one-time token are in the prompt, and every research tool needs them.

### Step 3: choose where sources come from (Decision D1)

- **(a) Through our MCP (recommended):** hand the kit your source tools (`sources=`). Sessions
  call `research_search` and `research_read`; the engine sees every fetch, so citations are checked.
- **(b) The session's own tools:** the session reports what it read with `research_record_source`.
  This works with any tool, but the engine takes the agent's word for it.

### Step 4: show it (optional, recommended)

Use `ProjectEvent`s (§2c) to list the sessions under the research, post progress and notify.
Point people to the viewer for the canvas and the book.

### Step 5: prove it with the conformance kit

```python
# tests/test_research_adapter.py in YOUR project
from research_engine.conformance import run_conformance    # planned

def test_my_adapter_is_correct():
    run_conformance(lambda mcp_url: MyAgentPort(base_url=TEST_HARNESS_URL))
```

It checks, against your adapter with scripted sessions:
- 3 sessions in parallel, each with its own task;
- a session that never submits is handed back and runs again;
- late submits, wrong tokens and double submits are refused;
- an unverified citation fails the node and keeps nothing;
- no session opens beyond the daily cap.

If it passes, the adapter is correct.

---

## 4. Examples

### 4a. Minimal: an in-process fake agent (Planned, for learning and tests)

```python
class EchoAgent(AgentPort):
    """Each 'session' is a thread that reads one paper and submits. No model."""
    def open_session(self, brief):
        def work():
            mcp = McpClient(brief.mcp.url)                    # any MCP client
            hits = mcp.call("research_search", task_id=brief.task_id, token=brief.token,
                            query="sparse attention")
            paper = hits["items"][0]["id"]
            mcp.call("research_read", task_id=brief.task_id, token=brief.token, id=paper)
            mcp.call("research_submit", task_id=brief.task_id, token=brief.token,
                     status="done", summary="Read one paper.",
                     findings=[{"claim": "It exists.", "cites": [paper], "confidence": "low"}])
        threading.Thread(target=work, daemon=True).start()
        return f"echo-{brief.task_id}"
```

### 4b. Your product: an agent behind an HTTP API (Planned)

`examples/http_agent/adapter.py`:

```python
import httpx
from research_engine.kit import AgentPort, SessionBrief

class HttpAgentPort(AgentPort):
    def __init__(self, base_url: str, api_key: str, agent: str = "researcher") -> None:
        self.http = httpx.Client(base_url=base_url, headers={"Authorization": f"Bearer {api_key}"})
        self.agent = agent

    def open_session(self, brief: SessionBrief) -> str:
        r = self.http.post("/sessions", json={
            "agent": self.agent,
            "title": brief.title,
            "message": brief.prompt,
            # If your API attaches MCP per session; if not, connect it once to the agent.
            "mcp_servers": [{"name": "research", "url": brief.mcp.url}],
        })
        r.raise_for_status()
        return r.json()["id"]

    def stop_session(self, session_id: str) -> None:
        self.http.post(f"/sessions/{session_id}/stop")
```

`examples/http_agent/run.py`:

```python
engine = Engine(SqliteStore("books.db"), EngineConfig(max_parallel=3))
mcp = ResearchMcpServer(engine, sources=Combined(ArxivTools(), Your3gppTools()), port=4310)
mcp.start()
orch = Orchestrator(engine, agents=HttpAgentPort(os.environ["AGENT_URL"], os.environ["AGENT_KEY"]),
                    mcp=mcp)
orch.start("redcap", "RedCap paging power", "Find patentable ways to cut UE power while paging.",
           profile="3gpp-patents", watch_terms=["LP-WUS"])
orch.run("redcap")
serve(engine, port=4200)          # the viewer, to watch it
```

That's the whole integration for your product: about 60 lines, and nothing changes inside the product.

### 4c. NexusAI: the full reference adapter (Planned)

```python
# backend/src/nexusai/modules/research/port.py
class NexusAgentPort(AgentPort):
    def __init__(self, ctx: Context) -> None:
        self.ctx = ctx

    def open_session(self, brief: SessionBrief) -> str:
        # The same machinery Posty uses to hand work to an agent: a new session for the
        # "researcher" agent, the brief as its first message, research MCP allowed for it.
        session = team.open_session(self.ctx, agent="researcher", title=brief.title,
                                    first_message=brief.prompt, connectors=["research"])
        return session.id

    def stop_session(self, session_id: str) -> None:
        runtime.current().stop(session_id)
```

Wiring in NexusAI:

| Piece | How |
|---|---|
| Research MCP | Registered as a built-in connector, allowed for the researcher agent only |
| Model calls | Ordinary sessions, so they go through the gateway (masking, pacing, cap) |
| Posty | New tools: `start_research`, `research_status`, `research_story`. Posty talks; the orchestrator decides. |
| Events | `thread_started` → the thread shows in the chat list; `thread_done` → a message in the project chat; `run_done` → a notification that opens the viewer |
| UI | Threads grouped under the project: **mockup first** |

Using it, in chat:

> **You:** Posty, research this thread. Patent angle.
> **Posty:** *[approval card: "LP-WUS sub-grouping for RedCap", profile 3GPP patents, cap 300k tokens/day]*
> **You:** Approve.
> **Posty:** Started. 3 threads are running; you'll see them in the list. Watch it live: viewer.
> *(later, as a notification)* Research finished: 11 ideas, best 0.92 "Page-stable sub-group selector".
> **You:** What did it find?
> **Posty:** *[the top ideas, each with its findings and sources]*

### 4d. Claude Code, or any harness with plugins (Planned)

Here the harness's own coordinator opens the threads, so there is **no `AgentPort`**. The
coordinator pulls work with `research_next_task` instead.

`.mcp.json`:

```json
{ "mcpServers": { "research": { "type": "http", "url": "http://127.0.0.1:4310/mcp" } } }
```

`skills/research/SKILL.md` (shortened):

```markdown
---
name: research
description: Run a research book with the research MCP. Use when asked to research a topic in depth.
---
1. research_start(title, goal, profile) once.
2. Loop: research_next_task() → give the returned prompt to a NEW subagent (fresh context).
   Run up to N subagents at once. Each one finishes by calling research_submit itself.
3. Stop when research_next_task returns nothing and research_status shows nothing running.
4. Tell the person: research_story().
```

---

## 5. What a session actually sees (Planned)

The first message of a session (shortened; the engine renders and lints the real one):

```
## Role
You research one direction in a search for research ideas worth a paper in machine learning research.

## Goal
Can a selector keep sparse-attention choices stable across decoding steps?

## What the book already knows
[f1] Native Sparse Attention combines coarse compression with fine selection. [arxiv:2502.11089]
...

## Instructions
1. Read what the book knows first: research_read_book.
2. Search with research_search; read what matters with research_read. Only what you read may be cited.
3. At most 8 research tool calls. Then finish with research_submit.

## Your task
task_id: task-12   token: 7f3c…   (give both with every research_* call)
```

A good session, as tool calls:

```
research_read_book(task_id="task-12", token="7f3c…")
research_search(task_id="task-12", token="7f3c…", query="stateful sparse attention decoding")
research_read(task_id="task-12", token="7f3c…", id="arxiv:2506.08889")
research_submit(task_id="task-12", token="7f3c…", status="done",
                summary="Selections drift slowly; refresh on query change.",
                findings=[{"claim": "...", "cites": ["arxiv:2506.08889"], "confidence": "med"}],
                proposals=[{"title": "Event-triggered refresh", "question": "...", "why": "..."}],
                ratings={"novelty": 0.8, "fit": 0.9, "feasibility": 0.7, "impact": 0.8})
→ "Merged 1 finding, score 0.84. 2 tasks are ready."
```

And when it goes wrong, the tool answers with the exact reason, for example:

```
research_submit(... findings=[{"claim": "...", "cites": ["arxiv:9999.00001"]}])
→ ERROR: Unverified cite: arxiv:9999.00001 was never read in this task or the book.
```

---

## 6. FAQ

**Do I need the plugin?** Only for harnesses that install plugins (Claude Code). For an agent
behind an API, or NexusAI, you use `AgentPort` (§3) and don't need a plugin.

**Does the engine call a model in the kit?** No. In the kit, the harness's sessions do the
thinking. The engine only checks, records and decides what runs next. (Push mode, §1a, is still
there for scripts.)

**What if a session never submits?** Its lease runs out, the kit stops it (if your port can),
and the task runs again in a new session. After repeated failures, the node fails with the reason.

**Can I run several books at once?** Yes. `max_parallel` is per book.

**Where does the data live?** In the store you give the engine (SQLite by default). The MCP
server listens on `127.0.0.1` only, and every call needs its task's token.
