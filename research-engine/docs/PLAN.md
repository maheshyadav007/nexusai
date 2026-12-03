# Research engine: a tree of research threads, one research book, a daily budget

Asked 2026-12-03. The goal is to find ideas in **3GPP contributions** that can become **patents and papers**. The engine runs on its own every day or when a new signal arrives. It spends no more than a daily budget, and every step it takes can be seen on one infinite canvas. This is a plan: nothing gets built until the person says go.

**Next (2026-12-04):** [ORCHESTRATION_PLAN.md](ORCHESTRATION_PLAN.md): the engine as a plug-and-play orchestrator for any agent harness: a kit (orchestrator, research MCP, conformance tests), adapters (NexusAI, an agent behind an HTTP API, plugin packaging), and docs with examples.

**The idea in one line:** the engine handles everything (the tree, the book, the budget, tools, prompts, parsing and checks), and the model is a single function that takes text and returns text. If the text going in is right and the parsing of what comes back is strict, the harness can be proven correct with **no model at all**, using scripted replies. After that we plug a model in.

---

## 1. What others do (researched 2026-12-03)

| System | The part we borrow |
|---|---|
| **AI Scientist v2** (Sakana, arXiv 2504.08066) | A tree search limited by a **node budget** (workers × steps). Nodes have typed states (buggy, replication, ablation). New work builds only on the best nodes. |
| **Kosmos** (Edison, arXiv 2511.02824) | A shared **world model** updated after every task, with up to 10 tasks per cycle. The next tasks are chosen by asking that model. Every claim links to its source. → our **research book**. |
| **AI co-scientist** (Google, arXiv 2502.18864) | Generate → Reflect → Rank → Evolve → Meta-review. Ideas are ranked in a **pairwise Elo tournament**. Its Elo is a self-evaluation, so we only use it to order ideas. It is never the proof. |
| **autoresearch** (Karpathy, March 2026) | The **ratchet**: one change, a fixed budget, one metric. Keep the change only if the metric improves; otherwise undo it. |
| **ShinkaEvolve / OpenEvolve** | **Novelty rejection** before spending (embedding similarity, then a model as judge). Parents are picked by **score × novelty**, with a bonus for nodes that have fewer children. |
| **Darwin Gödel Machine / Gödel Agent / Huxley–Gödel Machine** | Self-improvement: a change to prompts or policy is kept only if it wins on a **fixed** test set. This is phase 2 for us, and our scenario suite (section 7) is that test set. |

Nobody ships the combination of a bounded tree, a shared book, signals that keep arriving, a daily budget and a harness tested without a model. That combination is what we build.

---

## 2. Shape: an independent module, plugged in by any harness

**Decided 2026-12-03:** the engine is **not a NexusAI feature**. It is built in the NexusAI repo on its own branch `research-engine` (worktree), in the top-level folder `research-engine/`, and it can move to its own repo any time. It is its own package, with its own project, tests, viewer and release. NexusAI is one harness that uses it, and others (Claude Code, a company agent, a CLI) plug in the same way. Integration is easy because **all the message passing is typed and published as a schema**.

```text
research-engine/                     ← repo root, own pyproject; can move to its own repo any time
  src/research_engine/
    contracts/   ← every message as Pydantic, exported to JSON Schema (schemas/*.json) for any language
    tree.py  book.py  budget.py  policy.py  prompts/  parse.py  checks.py  signals.py
    ports.py     ← Model, Tools, Store, Similarity, Clock, Events: the only ways out
    drivers/     ← pull (an outside agent does the thinking) and push (the engine calls a model)
    server/      ← the three doors: Python API, MCP server, HTTP+SSE (read side for the viewer)
    testing/     ← ScriptedModel, FakeTools (MCP-shaped), fake 3GPP corpus, scenario runner
  viewer/        ← the Shelf, Canvas and Book screens (static web app, served by `research-engine serve`)
  tests/
NexusAI: a thin adapter (pip dependency + config), nothing more
```

- The package depends on **nothing from any harness**. A CI check fails if it imports `nexusai`.
- **Three doors, one set of contracts:**
  1. **Python API.** `Engine(store, tools, model?).tick(reason)`, `.next_task()`, `.submit(result)` and the queries.
  2. **MCP server** (`research-engine mcp`). Any agent harness can drive it with tools like `research.start`, `research.next_task`, `research.submit_result`, `research.book` and `research.tick`.
  3. **HTTP + SSE**, read-only. The viewer uses it, and so can any dashboard.
- **Two drivers, so it is used "by AI agents only":**
  - **Pull (default for harnesses):** the engine never calls a model. The harness's agent asks `next_task()` and gets a `TaskAssignment`, which includes the rendered prompt text. It does the work with its own model and its own tools, then calls `submit_result(TaskResult)`. The engine checks the result, merges it and decides what comes next. The harness needs no adapter code: it only follows the contract.
  - **Push (for running on a schedule with no agent):** the engine runs the loop itself through the `Model` port (`text -> text`) and the `Tools` port.
  - Both drivers go through the same checks. Tests run both with `ScriptedModel`.
- **Ports** are the only way out of the engine:
  - `Model.complete(text) -> text`
  - `Tools`: MCP-shaped: `list() -> [ToolSpec]` and `call(name, args) -> ToolResult`.
  - `Store`: SQLite by default, in-memory in tests.
  - `Similarity`: word overlap by default, so a harness can pass embeddings.
  - `Clock`
  - `Events`: so a harness can mirror events onto its own bus.
- **Versioned contracts.** Every message carries a `contract` field (`TaskAssignment@1`). Adding a field is a minor version, and a breaking change is a new major version that is accepted alongside the old one for one release. Contract tests run against the JSON Schema files, so a harness written in TypeScript or Go can test itself too.
- The engine **never polls**. Work happens on `tick(reason)`, `submit_result` or an incoming signal.

---

## 3. The tree

| Level | What it is | Who creates it |
|---|---|---|
| 0 · **Root** | The person's research idea, e.g. "Lower UE power in RedCap paging" | The person (or an agent acting for them) |
| 1 · **Thread** | One direction, e.g. "Wake-up signal design", "Reuse NTN timing tricks", "Prior art sweep" | The root's plan step proposes them, and policy admits them |
| 2 · **Probe** | One narrow question under a thread, e.g. "Is the LP-WUS sequence in R1-2409xxx extendable?" | A thread *proposes*, and policy admits |

**Bounding rules** (all config, all enforced by the engine, not the model):
- `max_depth = 2`. A probe can **propose** a thread. That proposal goes up to the root as a *sibling thread* and never makes the tree deeper.
- `max_children = 3` per node, and `max_open_nodes = 12` per root.
- A proposal is admitted only if it passes **novelty** (similarity to every existing node and tried idea is below 0.8) and **budget** (its reserved cost fits today's remainder). Rejected proposals are kept in the book with the reason, so the model sees "already tried" next time.
- **What to expand next** = `score × novelty_bonus(fewer children) × freshness(new signals)`, among nodes in state `merged`. This is the Shinka-style parent pick, and it is computed by the engine, with no model call.

**Node states** (an explicit state machine; any other move is an error):

```text
proposed ─admit→ queued ─start→ running ─report→ reported ─merge→ merged ─(signal)→ stale ─→ queued
    │                │              │                │
    └─reject→ rejected  └─(budget)→ waiting   ├─fail→ failed     └─verify-fail→ failed
                                          └─give_up→ blocked
merged / blocked / failed ─prune→ pruned
```

**Canvas colours:** merged with score ≥ threshold → **green**. Failed or blocked → **red**. Running → amber. Proposed, queued or waiting → grey outline. Pruned → faded.

---

## 4. The research book (the ledger)

An **append-only ledger**. The book's state is the fold of its entries, which gives us:
- Prev/next stepping through history.
- "The tree as it was at entry 214" (time travel on the canvas).
- Undo by appending a reversing entry.
- Crash-safe resume.

Each entry has `seq`, `at`, `root_id`, `node_id`, `run_id`, `kind`, `body` and `prev_hash` (a hash chain, so a tampered or lost entry shows).

| Kind | Body |
|---|---|
| `node.proposed / admitted / rejected / started / reported / merged / failed / blocked / pruned / stale` | The state change plus its reason |
| `task.assigned` | The full `TaskAssignment`, plus the **exact rendered prompt text** and its hash |
| `model.replied` | Raw text, parsed decision, parse errors |
| `tool.called` | Name, args, result summary, **source ids fetched** |
| `finding.added` | Claim, cites (source ids), confidence, node |
| `blocker.added` | "Fails because…", evidence, which finding it blocks |
| `score.changed` | Node or idea, old → new, which rubric and comparison changed it |
| `signal.received` | New tdoc, meeting report, patent publication, and which nodes it touched |
| `budget.reserved / settled / refused` | Tokens, money, today's remainder |
| `artifact.drafted` | Invention disclosure or paper outline id |

**Book views** (computed from the ledger, never stored separately):
- **Findings**, ranked.
- **Open blockers**.
- **Tried and rejected**.
- **Sources seen**.
- **Ideas**: candidate inventions with their score breakdown.

---

## 5. Messages between parent and child (the contracts)

All of these are Pydantic models in `research_engine/contracts/`, exported as JSON Schema files so any harness, in any language, can build and check them.

```python
TaskAssignment:   node_id, kind(plan|explore|probe|merge|rank|draft), goal, why (parent's reason),
                  context: ContextSlice, instructions: list[str], skills: list[SkillRef],
                  tools: list[ToolSpec], budget: NodeBudget, return_schema: "TaskResult@1", deadline
ContextSlice:     root_goal, parent_brief, top_findings (≤ 8, by relevance to this goal),
                  open_blockers (≤ 5), already_tried (≤ 10, one line each), signals_since_last_run,
TaskResult:       status(done|blocked|gave_up), summary (≤ 120 words), findings: list[Finding],
                  blockers: list[Blocker], proposals: list[ThreadProposal], ratings: Rubric,
                  reason (why this result). What it spent is recorded by the engine, never sent by the model
Finding:          claim, cites: list[SourceId], confidence(low|med|high), kind(fact|gap|idea)
Blocker:          what_fails, because, cites, try_domains: list[str]   ← seeds cross-domain threads
ThreadProposal:   title, question, why, expected_value(low|med|high), domain (optional)
Decision (one model turn): call_tool{name,args} | report{TaskResult} | ask_parent{question}
```

**Going down** (what a child gets): its own goal, the parent's brief, *a slice* of the book, never the whole book, and nothing private to its siblings except their one-line titles (so it doesn't duplicate them).

**Coming up** (what the engine checks before merging, with no model involved):
1. The reply parses into `Decision` against the schema.
2. **Every cite is a source id this node actually fetched** in its own `tool.called` entries. A claim citing something it never read fails as `unverified cite`. This is our main defence against made-up sources, and it costs nothing.
3. Proposals pass novelty and the depth rule.
4. Spend fits the node budget.

Then merge: findings are added, near-duplicates are folded into an existing finding with both cites, and blockers become **cross-domain proposals**: "Solve *B* using *D*", for each `D` in `try_domains` ∩ the configured domain list (e.g. radar, Wi-Fi 802.11, coding theory, NTN, ML, sensing).

---

## 6. One node's run (the loop)

```text
engine renders prompt (template + TaskAssignment) ──→ Model.complete(text) ──→ text
      ↑                                                                    │
      │                     parse → Decision (strict; actual error on failure, ≤2 retries)
      │                                                                    │
      └── tool result appended ←── Tools.call (permission + disclosure guard) ←┘ call_tool
                                                              report → checks (§5) → merge
```

- **The prompt is small and fixed in shape:** role, goal, why, the slice, instructions, skills, tools, budget left, and the reply schema with one example. Its sections are always in the same order and empty sections are left out. It has a hard size cap. The engine counts tokens and trims the slice, never the instructions.
- **Reply format:** a single JSON object with an `action` field. The parser accepts code fences and prose around the JSON. It rejects two actions in one reply, unknown tools and missing fields, and returns **the actual error** (`docs` rule: tool errors are the real error).
- **Step cap per node:** at most 8 tool calls. At the cap, the engine asks for `report` once more, then marks the node failed.

### Tools: your internal MCP tools, mapped by role

**Decided 2026-12-03:** the engine ships **no 3GPP or patent connectors**. The harness hands it MCP tools (your internal ones), and a small config maps them to **roles** the prompts and checks understand:

```yaml
tool_roles:
  doc_search:   internal-3gpp.search_tdocs     # find contributions
  doc_read:     internal-3gpp.get_tdoc         # read one, returns a source id
  outcomes:     internal-3gpp.meeting_report   # Agreements / Conclusions / FFS
  prior_art:    internal-ip.patent_search
  papers:       internal-lib.paper_search
```

- The engine reads each tool's own MCP description and schema, so the prompt shows the real tool. The role decides how the result is used. For example, a `doc_read` result becomes a source that can be cited, and an `outcomes` result is scanned for FFS items, which become seeds.
- **Source ids** come from the tool result. The config says which field holds the id, for example `tdoc_id`. That id is what the cite check verifies.
- **Backtests** need a cutoff date. If a tool takes a date filter, the config names that argument. If it doesn't, the engine drops results after the cutoff by their date field.
- The book itself is always available as a read-only built-in tool, `book_query`.
- Tests use `FakeTools`, which have the same MCP shape and a fake corpus.

**Disclosure, kept small:** an unfiled idea sent to a public service can count as public disclosure. Each tool in the config is marked `internal` (default) or `external`. The engine refuses to put idea text into an `external` tool's arguments. That is all. It is code, not a prompt instruction.

### Scheduling and budget
- **Triggers:** a daily `schedule.due` per root, plus **signals**: new tdocs for watched working groups and agenda items, a new meeting report, or a new patent publication that matches a root's watch terms. The engine matches signals to nodes without a model (watch terms + similarity). It marks the matching nodes `stale`, and the next tick re-checks them first.
- **Budget:** daily cap per root and overall (tokens and estimated money), a per-node cap, and a per-run cap. A node's cost is **reserved before it starts and settled after**. When the cap is reached, queued work moves to `waiting` and tomorrow's tick takes it first. No limits are on by default for the person's other work; this cap belongs to the research engine only.
- **The ratchet:** a run's merge is kept only if its checks pass. A failed run leaves the book unchanged except for its `failed` entries.

### Ideas, scores and outputs
- **Idea score** is computed by the engine from typed parts, so every number can be explained:
  - novelty: distance from prior-art and tdoc hits, plus a judge rating.
  - 3GPP fit: it maps to an active work or study item, the release timing is right, and the matching agenda item is open.
  - evidence: verified cites.
  - feasibility: rubric.
  - patentability: has a concrete mechanism, is detectable in a standard, a claim can be sketched.
- **Ranking:** rubric for everyone, then a **pairwise tournament** (Elo) among the top 8 only. That keeps the cost bounded.
- **Outputs:** when an idea's score stays above the bar after two runs in a row, the engine drafts an **Invention Disclosure** (problem, prior art with cites, solution, claim sketch, 3GPP relevance) and a **paper outline** as Markdown in the book, which a harness can turn into its own documents. Drafts only: nothing is filed, sent or posted without the person.

---

## 7. Proving the harness without a model (most of the work)

Each layer runs in the package's own `make check`, with no network and no model, against **both drivers** (pull and push).

1. **Contracts.** Round-trip, schema snapshot, generated TS types compile.
2. **Golden prompts.** For a fixed book and node, the rendered prompt equals its snapshot file. A **prompt lint** checks every prompt we render for:
   - unresolved `{placeholders}` or empty sections.
   - goal, why, instructions, skills, tools, budget and the reply schema are all present.
   - no sibling-private data, and the size is under the cap.
   - no idea text in arguments to tools marked `external`.
   - the slice items are the expected ids.
3. **Parser table.** About 60 model replies, each with the `Decision` or the exact error text it should produce. Cases include: valid, fenced, prose around the JSON, trailing comma, missing field, unknown tool, wrong arg type, two actions, empty reply, truncated JSON, and a reply in the wrong schema version.
4. **Scenarios.** Each scenario is a YAML file with: a root idea, a fake corpus (about 40 tdocs, 3 meeting reports, 15 patents), and scripted replies per node. It asserts the tree shape, the ledger kinds in order, the final ranking, the budget spent and the drafted outputs. The first 15:
   - happy path with 3 threads.
   - a probe proposes a thread, which goes up to the root as a sibling.
   - a duplicate proposal is rejected and shows in "already tried".
   - **unverified cite → failed**.
   - malformed reply ×2 → failed, and the error is shown.
   - tool error → the actual error is passed back to the model.
   - a blocker spawns a cross-domain thread.
   - the budget runs out mid-tick → `waiting`, resumed the next day.
   - a new tdoc signal makes a node stale and it is re-run.
   - an FFS item becomes a seed.
   - the disclosure guard blocks idea text from leaving.
   - the step cap is hit.
   - depth and fan-out caps.
   - prune.
   - an idea crosses the bar twice → a disclosure draft.
5. **Invariants under random replies.** A seeded random `Model`, run for 500 runs, must always keep:
   - depth ≤ 2, children ≤ 3, spend ≤ cap.
   - every merged finding has verified cites.
   - replaying the ledger gives the same state.
   - no illegal state move.
   - the hash chain is intact.
   - the same signal twice changes nothing.
6. **Crash and resume.** Stop the engine at every ledger write in one scenario. Resuming must equal a run that was never interrupted.
7. **Then the model (ask first, because it spends the allowance): a time-travel backtest.** Freeze the corpus at meeting *N* (every tool gets `before = N`) and run a root on a known topic. Then check whether the top ideas match what was proposed or agreed at *N+1…N+3*. This gives an honest measure of quality that a model can't game, and it is phase 2's fixed test set for self-improvement.

---

## 8. The viewer: Shelf → Canvas → Book (mockup: `docs/mockup/`)

The viewer ships **with the module** (`research-engine serve`, a static web app over the read-only HTTP + SSE door), so every harness gets the same screens. NexusAI can open it as a page.

**1 · The Shelf (first page).** A grid of books, one per research folder (one root idea). Each is a softly tinted card in its own colour:
- **The cover** looks like a folder with a tab. Its art is the book's **own tree in miniature**, drawn from the ledger with its real green, red, amber and hollow (waiting) nodes over a faint contour texture. You can see how the research is going before opening it. The cover also shows the short title and the working groups, plus "Running" when a node is working.
- **Below the cover:**
  - the full title
  - three "+" lines: the top idea and its score, nodes and failures, and the last signal or run
  - chips for the number of ideas and nodes
  - "Open →"
- A dashed card at the end starts New research. The grid flows to one column on a phone.

**2 · The Canvas.** An infinite canvas you can pan, zoom and fit, with the tree laid out root → threads → probes.
- Node colours:
  - **Green**: promising
  - **Red**: failed or blocked
  - **Amber**: **running now**, with its step ("Reading R1-2409xxx · step 3 of 8") and elapsed time, updated live from events. A running thread also shows a running mark on its parent, so you can see where work is going on without hunting for it.
  - **Grey**: proposed or waiting
- Clicking a node opens a side sheet with five tabs: Task, Input (the exact prompt), Output (the raw reply and the checks), Tools, and Score.

**3 · The Book** (the ledger, made readable). The system and the model keep it together, and it is written to be read by a person:
- **Pages, one per run** (for example "Day 2 · 2 Dec · signal: new tdoc"). Each page tells what happened in plain sentences: what was asked, what was found, what failed and why, what was decided, and what it cost. Every sentence links to its node and its raw ledger entries.
- **‹ Prev page · Next page ›**, plus a slider over all entries. Stepping through the book **replays the canvas** as it was, with each node in its colour at that moment.
- Successes and failures are marked in the margin, and failures are never hidden or merged away.
- The model writes only each run's short **summary** paragraph. Everything else on a page is rendered from typed ledger entries, so the Book can't say something the ledger doesn't.

The viewer has **its own theme, not NexusAI's**. **Chosen 2026-12-03: fanout-like.** It has a cool light grey background, bold tight sans headings, saturated pastel book cards, monospace chips, and pill buttons with black as the only accent. There is **no pure white anywhere**: surfaces are off-white, and a test checks every element for `#FFFFFF`. Nothing loops or polls: live updates come over SSE. The mockup is `docs/mockup/index.html`.

---

## 9. Order of work (small steps, each with tests, the package's `make check`, and a commit)

1. Package skeleton at `research-engine/` with its own pyproject, CI, and a check that it imports no harness. Contracts with JSON Schema export, the node state machine, and the ledger (fold, replay, hash chain) with in-memory and SQLite stores.
2. Budget (reserve and settle) and the policy (admission, novelty, what to expand next).
3. Prompt templates and renderer, prompt lint, golden snapshots, parser and its table.
4. The pull driver (`next_task` / `submit_result`) and the push driver, `FakeTools` (MCP-shaped, tool roles), the fake 3GPP corpus, and the scenario runner with the first 15 scenarios, run on both drivers.
5. Checks and merge: cite verification, dedupe, blockers into cross-domain threads, ranking (rubric + tournament).
6. Random-reply invariants, and crash and resume tests.
7. The MCP server and the HTTP + SSE read API, with contract tests against the JSON Schemas.
8. Signals (watch terms + similarity, stale → requeue) and tool roles wired to the real internal MCP tools by config.
9. **Mockup approved →** the viewer: Shelf, Canvas, Book.
10. Drafts: invention disclosure and paper outline.
11. Plug into NexusAI as the first harness: pip dependency, tool-role config, `schedule.due` calling `tick`, and the viewer opened as a page.
12. **Ask first:** the backtest on the real model.
13. Later: self-improvement. Prompts and policy weights are changed and kept only if they win on the scenario suite plus the backtest.

## Open questions
1. Which working groups to watch first (RAN1? RAN2? SA2?), and which release?
2. The names of the internal MCP tools for the five roles, and which field in each result holds the document id and the date.
3. Whether `research-engine/` stays in this repo for now (proposed), or moves to its own repo from day one.
