# The intelligence layer: plan

Status: **plan v4, 2026-12-12. Not built.** For the person to approve before any of it is built. This file is the *why* and the *order*: what was asked, what was decided, what the code does today, the steps with their checks, open questions, references. The *design* (modules, tables, tools, diagrams, where a fault shows) is only in `INTELLIGENCE_BLUEPRINT.md`. Rows: `CORE_FEATURES.md` §17 (IL-1…IL-32). Earlier versions: git tags `intelligence-plan-v1`, `intelligence-plan-v2`; v3 is commit `3c9cb2ad`.

> **The idea.** What the person says and does is kept in two tables, `memory` (what's believed or asked) and `feedback` (what the person did). Code pushes a small core into every run and the agent pulls more with `read_memory`. Agents only propose memory; the person's own words make it active. The layer is cut into **modules with one job, one contract and one check each**, so a wrong answer can be traced to one module and that module fixed alone.

---

## 0. What you asked for, and where it is

| You asked (2026-12-12) | Where | Round |
|---|---|---|
| What you say in chat or on the agent page reaches the right agent, correctly | Step 2 trace tests; blueprint §2 (where a fault shows) | 1 |
| Review agent instructions, their tools, what code pulls in for them | §3 below; steps 3–4 | 1 |
| Is personal context stored in the right place, and which agent gets it | One `memory` table with scope (blueprint §3) | 1 |
| One memory table with all the meta, anyone can pull from it | Blueprint §3 | 1 |
| Feedback (brief, matter, accept, dismiss) linked to the email and the memory used | Blueprint §4; memory used is found through the run record | 1 |
| Learned facts go in as proposed; Posty asks about 2–3 and settles them | Step 8; blueprint §8 | 1 |
| Short and long term, recall by keyword, id or time, no bloat | Blueprint §5 | 1 |
| Tools named `read_memory`, `write_memory`, `read_feedback`; `recall` kept as the code's name | Decision 2 | 1 |
| `/remember` still works and calls `write_memory` | Decision 3; IL-27 | 1 |
| Smarter push and pull, starting with keyword | Blueprint §5: keyword and meaning now; links, weight, learn from use only if the score rises | 1, then 2 |
| Tell every agent its notes came from a simple search, so it may pull more | Blueprint §5, once in `system.md` | 1 |
| Meaning search mustn't slow Posty down | Blueprint §5: embedded once on save, keyword on timeout | 1 |
| Agent page with an editable prompt | Step 9 (mockup first) | 1 |
| Changes apply to future mail and runs only, since it evolves with feedback | Decision 1; IL-15 | 1 |
| Typed only where it pays, with references; the overbuilt left out | §2, §6 | — |
| Diagrams coloured by code, agent and you, the approach named | Blueprint | — |
| Each module verifiable alone, so a problem points at one module | Blueprint §1 (modules) and §2 (where a fault shows); every row names its module and check | — |
| Consolidator and dashboard, grouped by sender, subject and body | Round 2, steps 11–12 | **2** |

---

## 1. Decisions (2026-12-12)

1. **Nothing is judged again.** A new instruction, a memory edit or feedback affects only mail that arrives afterwards and future runs. Mail already judged stays as it is. No re-judge job, no automatic allowance spent.
2. **Tool names:** `read_memory`, `write_memory`, `read_feedback`, matching `read_thread`, `read_recipients`, `read_document`. `recall` stays as the code's name for the ranking function; the model never sees it.
3. **One write tool.** `write_memory` replaces `remember`, `save_preference`, `propose_memory`, `learned` and `save_what_i_learned`. Code sets the status from who called it: Posty saving the person's own words (including `/remember`) → `active`; anything else → `proposed`.
4. **Grow the tables that exist.** `preferences` (+ `preference_versions`) already has scope, status, version, evidence and expiry: it becomes `memory`. `interaction_events` already has actor, action, target, old and new value, run and `undo_of`: it becomes `feedback`. The other stores move into them. Table names don't matter to the person.
5. **Proposed rows are never pushed.** They're found only by `read_memory` and Posty's questions, so a fact taken from an untrusted email can't steer another run.
6. **Scope is only what can be matched exactly:** agent, account, sender. A topic is part of the row's text and found by ranking, so "hiring" finds "recruitment".
7. **Measure before removing.** The extra pushes found in §3 stay until the measurement (step 3) says which help.
8. **One home per thing.** The Memory page is where rows are edited; the agent page shows its rows filtered and links there. One run view serves Try it, What it was fed and Why.
9. **Memory vectors live in the semantic index** (a `memory` kind beside mail and documents), not in a column of the agent's tables.

---

## 2. What we keep typed, what we drop

The test for every piece: it fixes something seen in the code or the app, and a published design or a measurement backs it.

**Kept:**

| What | Why it pays | Reference |
|---|---|---|
| A typed header on every memory row, free-text body | Who wrote it, how sure, which version a run used can be traced | Anthropic skills: typed frontmatter, free body [1]; ACE: itemized entries with ids [2] |
| One append-only feedback log, linked to the run | One history, one learning input | Google ADK: events are the source, each call compiles a working context [3] |
| Run record lists memory rows pushed and pulled | "Why" points at a row; credit and blame per row | ACE's helpful/harmful counters per entry [2] |
| Typed outputs, each field naming its reader | Fewer decisions per call for a weak model | 12-factor agents: tool calls are structured outputs code executes [4] |
| Agents propose; the person's words activate | One writer; untrusted mail can't become an instruction | Cognition: don't split writers [5]; CaMeL [6] |
| Push a small core, pull the rest; instructions always pushed | No bloat, and rules never depend on the model looking | Anthropic: attention budget, just-in-time retrieval [7] |
| Stable parts first, input last, same text for the same rows | Cacheable prefix, reviewable snapshots | Manus: stable prefix, deterministic serialization [8] |
| Keyword and meaning merged by rank | Fixes exact-word matching with parts we have | Reciprocal rank fusion [9] |
| A hand-made retrieval set, scored with no model | Each ranking step kept only if it helps; free to run | Recall@k |
| Prompt snapshots | Every change is a diff in review | Golden-file testing |

**Dropped:**

| What | Why |
|---|---|
| One registry where everything is an item (v2) | Only rows with a lifecycle need the header |
| One `Input` contract for every source now | Mail is the product; moved to Later in `UX_MODULES_PLAN.md` |
| Fixed "3 times" counters | The consolidator groups and proposes instead (round 2) |
| A separate short-term store | Short-term is the run's context plus recent feedback |
| Agents writing feedback | Feedback is what *you* did |
| A model re-ranking or rewriting queries per email | Too slow and costly |
| Re-judging mail after a change | Decision 1 |
| `pattern` as its own kind, a stored `strength`, an `expired` status, `memory_ids` on feedback | Each is worked out from something already stored (source, evidence count, `expires_at`, the run) |
| A separate "cases" table | A query over `feedback` |
| "How it reached you" labels | The agent reads From, To and Cc; measured in step 3 before removal |

**[later], each only when a measurement points at it:** corrected cases shown as examples; matter-centric judging; a cheap "is this for me?" pass before the full judgement.

---

## 3. What the code does today (read 2026-12-12)

**Personal context lives in 15 places:** profile, `me.json`, `preferences` (+ versions), memory files (`notes.md`, `confirmed.md`, per-agent, Mail's `learned.md`), `learned_facts` (+ versions), `mail_feedback`, `brief_feedback`, `brief_artifact_feedback`, agent card instructions, the old Prompts-tab files, `prompts/personal/`, `mail_learning_groups`, Smart folder descriptions, `message_feedback` (read by nothing), `memory_proposals`. Two of them, `preferences` and `interaction_events`, already have nearly the shape the plan needs (decision 4).

**Targeting:**
- Posty decides whether something is a fact (`remember`, every agent) or a rule (`save_preference` with a `purpose`, one agent). A wrong `purpose` means the Mail agent never sees it, silently.
- Posty is shown every preference, including the Mail agent's.
- A topic preference applies only if its exact word is in the email. A sender preference matches only the thread's *latest* sender, which is the person when they replied last.
- `me.json` reaches only the Mail agent; `learned_facts` reach every agent.
- The agent page ("What it knows") builds with no email, so sender- and topic-scoped rows are missing from it.
- The old Prompts-tab files and `prompts/personal/` are still read every run.
- `semantic.similarity` embeds every candidate again on every call.

**Pushed into every email judgement beyond the thread** (none measured): corrections for all senders, then for this sender; the top-contacts list, then this sender's line; "this sender's usual importance is X (a guess)"; labels ("addressed to the person alone", "names the person", "Gmail marks this important"); your names and teams; how the rules handled it; candidate matters; open work; Smart folders. Brief reactions reach the Brief agent twice.

**Writers:** `save_preference` is in the Mail, Brief and Interview agents' tools; Brief's prompt tells it to save wishes itself; Mail's `learned` notes are kept at once. Triage itself is narrow and right: `record_triage`, `search_mail`, `read_thread`, `read_recipients`, `read_document`. A triage that fails is left uncategorized with "Not triaged: …" (`mail_agent.py`, `Triage._failed`).

---

## 4. Order of work

Each step is small, changes only what it names, and is **done when its check passes**. Every row's check is one Playwright test named by its ID in `frontend/e2e/core/17-intelligence.spec.ts`, on the fake model; a row with no screen yet checks through the API the agent page will use, so there is one runner and one status script.

### Round 1: the foundation

| # | Step | Rows | Done when |
|---|---|---|---|
| 1 | **Snapshots and the retrieval set.** A prompt snapshot per agent (Mail on fixed emails, Brief, Posty, the other four) as today. About 30 hand-made cases (an email or chat line → the memory rows it should get) in `backend/tests/`. Nothing else changes | — | Snapshots committed; the set loads |
| 2 | **Trace tests, failing on purpose.** Say a rule in chat → a row → in the Mail agent's prompt for a matching email and not an unrelated one → on the agent page. Same for a fact, `/remember`, a correction, a brief reaction, a sender rule where you replied last. Marked expected-to-fail; they pass as steps 5–7 land | IL-12, IL-27 | The tests run and show what fails today |
| 3 | **Measure the pushes**, once, real model, **with your OK** (spends allowance). About 20 corrected emails, each judged twice with today's context and twice with the core only | IL-28 | A table: each push kept or removed, written into this file |
| 4 | **Output diet.** Reader test on `record_triage` and `update_brief`; remove `category` and `learned`, move `groups` to its own setup tool; add `in_priority` | IL-20, IL-24, IL-32 | Reader test passes; snapshot diff shows only these |
| 5 | **Memory.** Grow `preferences` into `memory`; move the other stores in (one migration, tested on a Home with every old store filled); `write_memory` with status by caller; `/remember` calls it; the old places stop being read | IL-10, IL-13, IL-25, IL-27 | Migration test: nothing lost; old paths unread; trace tests for chat and `/remember` pass |
| 6 | **Feedback.** Grow `interaction_events` into `feedback`; the app writes one row per action, with the run; nothing from silence | IL-14, IL-17, IL-23, IL-26 | Each action in the UI makes exactly one row with its run |
| 7 | **Recall and the builder.** `recall(agent, input)`: scope, always-pushed rows with a limit, keyword and meaning by rank; memory in the semantic index, embedded on save, keyword on timeout, embedder loaded at start; one builder from the agent file's `context:` list; run record keeps rows pushed and pulled; `read_memory`, `read_feedback`; the "what you got, when to pull" note in `system.md`; pushes removed per step 3 | IL-1, IL-5, IL-7, IL-15, IL-18, IL-22, IL-28, IL-31 | Retrieval score ≥ today's; snapshot diffs reviewed; all trace tests pass |
| 8 | **Posty asks** about 2–3 proposed rows or one missing piece of context, at most once a day | IL-30 | Fake-model test: proposed → answer → status, never asked twice |
| 9 | **Agent page and Memory page** (**mockup first**): parts as fed on a sample email, edit in place with versions, its rows filtered from the Memory page, the run view | IL-2, IL-3, IL-4, IL-6, IL-8, IL-9, IL-11, IL-19 | Each row's Playwright check |

### Round 2: learning, after the foundation

| # | Step | Rows | Done when |
|---|---|---|---|
| 10 | **Credit per row**: corrections tied to the *ranked* rows that runs used (always-pushed instructions are in every run, so they carry no signal); a row behind repeated corrections is flagged on the Memory page | IL-16 | Fixture: a row in 3 corrected runs is flagged; an instruction isn't |
| 11 | **The consolidator**: on new feedback after a quiet spell and nightly; code groups by sender, subject and meaning; the agent words a proposed row; never edits your rows | IL-29 | Fixture feedback → one proposed row with evidence |
| 12 | **The feedback dashboard** (**mockup first**): grouped by sender, subject and matter, beside the rows it touches | IL-29 | Its Playwright check |
| 13 | **Recall steps 3–5** (links, weight, learn from use), one at a time | IL-31 | Each kept only if the retrieval score rises |
| 14 | **The rest of v1**, measured against steps 1 and 3: the Brief agent chooses (PM-11), matters (IL-21), replies owed (PM-13), Needs you (**mockup first**) | PM-11, IL-21, PM-13 | Their rows' checks |

---

## 5. Open questions

1. **When a reply counts as owed:** after 4 working hours? Next morning?
2. **Profile and `me.json`:** move into `memory` as `about` rows (assumed), or stay and be read by `recall`?
3. **Push limit:** how many instructions, and how many characters of ranked rows, before pulling takes over? From step 3.
4. **Two instructions that disagree** ("Swarm isn't important" and "Meera is always high", when Meera writes through Swarm): sender beats topic, like subject rules, or newer beats older?

## 6. References

1. Anthropic, "Agent Skills" (skill frontmatter): https://docs.anthropic.com/en/docs/agents-and-tools/agent-skills *(from memory, unchecked)*
2. Zhang et al., "Agentic Context Engineering", ICLR 2026: https://arxiv.org/abs/2510.04618. Itemized entries updated by generation, reflection and curation; warns of context collapse from rewriting.
3. Google, "Architecting efficient context-aware multi-agent framework for production" (ADK): https://developers.googleblog.com/architecting-efficient-context-aware-multi-agent-framework-for-production/
4. HumanLayer, "12-Factor Agents": https://github.com/humanlayer/12-factor-agents *(from memory, unchecked)*
5. Walden Yan (Cognition), "Don't Build Multi-Agents", 2025-06-12: https://cognition.ai/blog/dont-build-multi-agents
6. Debenedetti et al., "Defeating Prompt Injections by Design" (CaMeL), 2025: https://arxiv.org/abs/2503.18813
7. Anthropic, "Effective context engineering for AI agents", 2025: https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents
8. Yichao Ji (Manus), "Context Engineering for AI Agents: Lessons from Building Manus", 2025-07-18: https://manus.im/blog/Context-Engineering-for-AI-Agents-Lessons-from-Building-Manus
9. Cormack, Clarke and Büttcher, "Reciprocal Rank Fusion outperforms Condorcet and individual rank learning methods", SIGIR 2009 *(from memory, unchecked)*
