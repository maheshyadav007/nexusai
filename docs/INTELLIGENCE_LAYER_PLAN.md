# The intelligence layer: plan

Status: **plan v5, 2026-12-12. Not built.** For the person to approve before any of it is built. This file is the *why* and the *order*: what was asked, what was decided, what the code does today, the steps with their checks, open questions, references. The *design* (modules, tables, tools, what code enforces, diagrams, where a fault shows) is only in `INTELLIGENCE_BLUEPRINT.md`. Rows: `CORE_FEATURES.md` §17 (IL-1…IL-35). Earlier versions: git tags `intelligence-plan-v1`, `intelligence-plan-v2`; v3 is commit `3c9cb2ad`, v4 is `f00ffec3`.

> **The idea.** What the person says and does is kept in two tables, `memory` (what's believed or asked) and `feedback` (what the person did). Code pushes a small core into every run and the agent pulls more with `read_memory`. A row is active only when the person is behind it; everything else is proposed. The layer is ten modules with one job, one contract and one check each, so a wrong answer is traced to one module and that module fixed alone. What an agent gets is declared in its own file, so the same code serves every agent, including ones added later.

**What changed from v4** (after the review of 2026-12-12):
- *Enforcement:* "active" no longer depends on the model saying "these are their words"; code checks it (decision 3). Proposed rows reach a run only when asked for, marked untrusted (5). Per-run limits are counted in code (11).
- *Modules:* Builder and Run record merged into **Context** (the prompt is already stored per call); candidate matters, the plate and the thread became **Inputs**; credit per row moved to Recall; Pages are views, not a module. Ten modules, renumbered.
- *Missing pieces added:* what a run is (10); every agent covered through its file (12); which instruction wins (13); the faults v4 couldn't trace (blueprint §3).
- *Settled after v5 (2026-12-12):* **no data move: this version needs a reset** (Settings › Reset NexusAI), so the new tables start empty and the old stores are left unread (decisions 4, 17, 18); Posty asks in passing, tucked into replies about other things (19).
- *Settled:* profile, `me.json` and Smart folders stay settings (14); `weak` is gone; each module has a pytest check beside the rows' Playwright checks (16).
- *Corrected facts:* §3 now says what already exists (the quote check, `read_feedback`, the prompt store, the file move at start-up, the three-corrections rule, the context hash).

---

## 0. What you asked for, and where it is

| You asked (2026-12-12) | Where | Round |
|---|---|---|
| What you say in chat or on the agent page reaches the right agent, correctly | Step 2 trace tests; blueprint §3 (where a fault shows) | 1 |
| Review agent instructions, their tools, what code pulls in for them | §3 below; steps 3–4 | 1 |
| Is personal context stored in the right place, and which agent gets it | One `memory` table with scope; each agent file says what it reads (blueprint §4, §6) | 1 |
| One memory table with all the meta, anyone can pull from it | Blueprint §4 | 1 |
| Feedback (brief, matter, accept, dismiss) linked to the email and the memory used | Blueprint §5; the run's record holds the rows used | 1 |
| Learned facts go in as proposed; Posty asks about 2–3 and settles them | Step 8; blueprint §9 | 1 |
| Short and long term, recall by keyword, id or time, no bloat | Blueprint §6 | 1 |
| Tools named `read_memory`, `write_memory`, `read_feedback`; `recall` kept as the code's name | Decision 2 | 1 |
| `/remember` still works and calls `write_memory` | Decision 3; IL-27 | 1 |
| Smarter push and pull, starting with keyword | Blueprint §6: keyword and meaning now; links, weight, learn from use only if the score rises | 1, then 2 |
| Tell every agent its notes came from a simple search, so it may pull more | Blueprint §6, once in `system.md` | 1 |
| Meaning search mustn't slow Posty down | Blueprint §6: embedded once on save, keyword on timeout | 1 |
| Agent page with an editable prompt | Step 9 (mockup first) | 1 |
| Changes apply to future mail and runs only, since it evolves with feedback | Decision 1; IL-15 | 1 |
| Typed only where it pays, with references; the overbuilt left out | §2, §6 | — |
| Diagrams coloured by code, agent and you, the approach named | Blueprint | — |
| Each module verifiable alone, so a problem points at one module | Blueprint §1 (modules), §3 (where a fault shows); every row names its module and check | — |
| Not a tight harness, but simple to trace, review, edit, verify and improve one module at a time | Ten modules, each with a pytest check and a fault sign (blueprint §1) | — |
| Enforce in code where it's needed; general wording and implementation | Blueprint §2 (what code enforces); decisions 3, 5, 11, 12 | 1 |
| Consolidator and dashboard, grouped by sender, subject and body | Round 2, steps 11–12 | **2** |

---

## 1. Decisions (2026-12-12)

1. **Nothing is judged again.** A new instruction, a memory edit or feedback affects only mail that arrives afterwards and future runs. Mail already judged stays as it is. No re-judge job, no automatic allowance spent. (A run still *in progress* when its context changes is discarded and queued again, as today; that's not a re-judge, since nothing was saved.)
2. **Tool names:** `read_memory`, `write_memory`, `read_feedback`, matching `read_thread`, `read_recipients`, `read_document`. `recall` stays as the code's name for the ranking function; the model never sees it.
3. **Active needs the person.** `write_memory` replaces `remember`, `save_preference`, `propose_memory`, `learned` and `save_what_i_learned`. A row is `active` only when code can see the person behind it: (a) their words quoted exactly from this chat, in a chat that read no mail; (b) their approval, in a chat that did; (c) their click (Memory page, Use it, an answer to Posty, `/remember`). Anything else is `proposed`, whichever agent wrote it. This is today's `save_preference` quote check, made the one rule for facts and instructions alike.
4. **New tables, nothing moved.** `memory` (+ versions) is a new table, so it has none of `preferences`' old columns (`purpose`, `topic`). `interaction_events` already has the right shape: it's renamed `feedback` and gains `refs`. Nothing is copied from the old stores (decision 17).
5. **Proposed rows are never pushed.** `read_memory` returns them only when asked for `status: proposed`, wrapped as untrusted text. A fact taken from an email can't steer another run unless the agent asks for guesses and is told they are guesses.
6. **Scope is only what can be matched exactly:** agent, account, and **who** (one or more addresses or room handles, so a person with two addresses is one row). A topic is part of the row's text and found by ranking, so "hiring" finds "recruitment".
7. **Measure before removing.** The extra pushes found in §3 stay until the measurement (step 3) says which help.
8. **One home per thing.** The Memory page is where rows are edited; the agent page shows its rows filtered and links there. One run view serves Try it, What it was fed and Why.
9. **Memory vectors live in the semantic index** (a `memory` kind beside mail and documents), not in a column of the agent's tables.
10. **A run is a turn** (`agent_turns.id`). Triage (`triage_runs.turn`), triggers (`trigger_runs.turn`) and chat ratings already use it. A run's model calls, the rows it was fed and what it changed all hang off the turn. A feedback row gets the turn that last decided its target.
11. **Limits are counted in code.** Per-run tool limits (`read_memory` at most 2 when judging, `write_memory` at most 3 a run) live in one table and are checked in one place, as `remember`'s limit is today. A sentence in a prompt is advice, never the limit.
12. **Each agent file declares what it gets.** Beside `tools:` its frontmatter has `context:` (the parts, in order) and `memory:` (which scopes it reads, its push limits). The builder reads only that and names no agent. A new agent, or the Interview, Routines, Scheduled and Computer agents, gets memory by its file alone.
13. **Which instruction wins:** the narrower scope (a person over an agent, an agent over all), then the newer. The pushed header says this rule once, so the agent never has to guess.
14. **Profile, `me.json` and Smart folders stay settings.** Code reads them (mention matching, filing), so they can't become free-text rows. Recall renders them as the `about` part; the Memory page links to where they're edited.
15. **What exists keeps working until its replacement passes.** The three-corrections rule (`propose_from_correction`) stays, writing proposed rows through `write_memory`, until the consolidator (round 2) passes its check.
16. **Two kinds of check.** Each module has one pytest file named by it (`backend/tests/test_il_<module>.py`) that a fault in that module fails. Each row keeps its one Playwright test (the project rule); a row with no screen checks through the API the page will use.
17. **This version needs a reset** (2026-12-12). No data is moved from the 15 old stores: you tell people, when it's released, to use Settings › Reset NexusAI, which exists and removes everything and starts setup again. On a Home that wasn't reset, the old stores are left as they are and nothing reads or writes them; nothing crashes, the agents simply start with no memory.
18. **Old writers go too.** Nothing writes `learned_facts`, `notes.md`, `learned.md`, `memory_proposals` or the old feedback tables any more. Setup's group notes go through `write_memory` from the start: an importance you confirmed in setup is active, a note it guessed is proposed.
19. **Posty asks in passing** (2026-12-12). It never interrupts with a question of its own: at a random moment, once a day at most (counted in code), it adds one short question about 2–3 proposed rows to the end of a reply about something else. Code picks the rows and the moment; Posty only words it.

---

## 2. What we keep typed, what we drop

The test for every piece: it fixes something seen in the code or the app, and a published design or a measurement backs it.

**Kept:**

| What | Why it pays | Reference |
|---|---|---|
| A typed header on every memory row, free-text body | Who wrote it, how sure, which version a run used can be traced | Anthropic skills: typed frontmatter, free body [1]; ACE: itemized entries with ids [2] |
| One append-only feedback log, linked to the run | One history, one learning input | Google ADK: events are the source, each call compiles a working context [3] |
| Run record lists memory rows pushed, pulled and cut | "Why" points at a row; credit and blame per row | ACE's helpful/harmful counters per entry [2] |
| Typed outputs, each field naming its reader | Fewer decisions per call for a weak model | 12-factor agents: tool calls are structured outputs code executes [4] |
| Active only with the person behind it, checked by code | Untrusted mail can't become an instruction; the model can't vouch for itself | Cognition: don't split writers [5]; CaMeL: data flow decided by code, not the model [6]; today's quote check (`tools.py`, `save_preference`) |
| Push a small core, pull the rest; instructions always pushed | No bloat, and rules never depend on the model looking | Anthropic: attention budget, just-in-time retrieval [7] |
| Stable parts first, input last, same text for the same rows | Cacheable prefix, reviewable snapshots | Manus: stable prefix, deterministic serialization [8] |
| What an agent gets, declared in its file | One builder for every agent; a new agent needs no code | Claude Code plugin agent files (`tools:` frontmatter), already our format |
| Keyword and meaning merged by rank | Fixes exact-word matching with parts we have | Reciprocal rank fusion [9] |
| A hand-made retrieval set, scored with no model | Each ranking step kept only if it helps; free to run | Recall@k |
| Prompt snapshots | Every change is a diff in review | Golden-file testing |

**Dropped:**

| What | Why |
|---|---|
| One registry where everything is an item (v2) | Only rows with a lifecycle need the header |
| One `Input` contract for every source now | Mail is the product; moved to Later in `UX_MODULES_PLAN.md` |
| Fixed "3 times" counters | Replaced by the consolidator in round 2 (kept until then, decision 15) |
| A separate short-term store | Short-term is the run's context plus recent feedback |
| Agents writing feedback | Feedback is what *you* did |
| A model re-ranking or rewriting queries per email | Too slow and costly |
| Re-judging mail after a change | Decision 1 |
| Moving data from the 15 old stores | This version needs a reset (decision 17); a move would need a mapping, a backup and a migration test for data nobody needs to keep |
| `pattern` as its own kind, a stored `strength`, an `expired` status, a `weak` status, `memory_ids` on feedback | Each is worked out from something already stored (source, evidence count, `expires_at`, the run); "Not quite" edits the row instead of half-keeping it |
| A separate "cases" table | A query over `feedback` |
| A separate run-record store | `model_calls.layers` already keeps every prompt, task included, and `tool_calls` every tool call with its result; the run adds only its pushed and cut row ids and a `turn` column on both |
| A people table for scope | A row's `who` lists the addresses or handles; build one only if aliases keep failing |
| "How it reached you" labels | The agent reads From, To and Cc; measured in step 3 before removal |

**[later], each only when a measurement points at it:** corrected cases shown as examples; matter-centric judging; a cheap "is this for me?" pass before the full judgement.

---

## 3. What the code does today (read 2026-12-12)

**Personal context lives in 15 places:** profile, `me.json`, `preferences` (+ versions), memory files (`notes.md`, `confirmed.md`, per-agent, Mail's `learned.md`), `learned_facts` (+ versions, synced from `learned.md`), `mail_feedback`, `brief_feedback`, `brief_artifact_feedback`, agent card instructions, the old Prompts-tab files, `prompts/personal/`, `mail_learning_groups`, Smart folder descriptions, `message_feedback` (read by nothing), `memory_proposals`. `preferences` and `interaction_events` already have nearly the shape the plan needs (decision 4).

**What already exists and is kept:**
- **The quote check.** `save_preference` saves as active only when its evidence quotes at least 3 of the person's words from this chat (or their answers to its questions); otherwise proposed. In a chat that read mail (`agent_sessions.untrusted`) it asks the person first (`tools.py`). Decision 3 makes this the rule for every write.
- **The prompt store.** Every agent model call goes through `gateway.stream_model` (via `model.py`), which saves every layer and the task message, real and masked, in `model_calls.layers`. Every tool call and its result is saved in `tool_calls` (`ToolLog` in `context.py`). Both have the session, not the turn. The agent page's preview (`knowledge.preview`, `agent_preview`) builds the same layers with no model call.
- **The "noted" guard.** A reply that says "noted" or "I'll remember" with nothing saved is sent back once to save it (`PromisedMemory` in `context.py`); its text names `remember` and `save_preference`.
- **Email data beside the message.** The thread and its facts go into the run's user message, not the prompt layers, and aren't saved into the chat (`TaskContent` in `context.py`), so mail never sits with instructions.
- **One builder for run and page,** `knowledge.layers_for`, with a trust label per layer (`TRUST`). But it branches by agent name (`is_mail`, `agent == "daily-prep"`), and `personalization.layer` maps agents to purposes in a fixed dict.
- **`read_feedback`** exists: the last 30 of the person's `interaction_events` for the account, as untrusted text. It's given to Mail, Brief and Interview.
- **Runs are turns.** `triage_runs.turn`, `trigger_runs.turn`, `message_feedback.turn`. `model_calls` has the session but no turn. `interaction_events.run` is filled only for chat ratings.
- **Moving prompt files.** `move_prompt_files` runs at every start and moves `prompts/personal/*` and `prompts/agents/*` into `preferences`, keeping a backup in `prompts/moved/`. The builder still reads both folders if anything is written there again.
- **Context hash.** `decision_context_version` hashes instructions, profile and folders; a triage whose hash changed mid-run is discarded and queued again.
- **The three-corrections rule.** Three corrections of the same field for the same sender propose a preference (`propose_from_correction`).
- **Limits.** `remember` stops after 3 calls a run (`MOST_REMEMBERS_PER_RUN`), counted in the tool itself.
- **Screens that exist:** a Memory page (`MemoryScreen.tsx`: prompt files, memory files, Suggested memories with Keep), instructions (`Preferences.tsx`, `PreferenceLine.tsx` in chat, `YourAgents.tsx`), "What it knows" (`AgentKnows.tsx`), and the brief's 👍/👎 with a comment on Today.
- **Dismissing a matter records nothing** (`matters.dismiss`): IL-17 makes it one feedback row.
- **The old tool names are in many places:** 19 test files and the fakes, 19 eval files, the agent files (`session.md`, `interview.md`, `mail.md`), Mail's `mail-review-model.md` and `mail-learned-model.md`, and the guide pages (`nexusai-guide`: `instructions-and-memory.md`, `chat.md`, `basics.md`, `tools.md`).
- **Failed triage.** A wrong `record_triage` returns its error to the agent, which may try again in the same run; a run that ends with no judgement is tried once more, smaller, if it ran out of room, else the mail is left uncategorized with "Not triaged: …" (`mail_agent.after_turn`).

**Holes:**
- **`remember` saves without the quote check.** In a chat that read no mail, any fact Posty calls `remember` with goes into `notes.md` and is pushed into every run from then on.
- Posty decides whether something is a fact (`remember`) or a rule (`save_preference` with an `applies_to`). A wrong `applies_to` means the Mail agent never sees it, silently.
- Posty is shown every preference, including the Mail agent's.
- A topic preference applies only if its exact word is in the email. A sender preference matches only the thread's *latest* sender, which is the person when they replied last.
- `me.json` reaches only the Mail agent; `learned_facts` reach every agent.
- The agent page ("What it knows") builds with no email, so sender- and topic-scoped rows are missing from it.
- `semantic.similarity` embeds every candidate again on every call.
- Interview, Routines and Computer have `remember` and `list_memory`; Scheduled runs as Posty's template. None of this is in the v4 design.

**Pushed into every email judgement beyond the thread** (read in `mail_agent.task_for`, `signals.about_thread`, `knowledge.layers_for`; none measured):
- *In the task, beside the email (M2 Inputs):* the sender/subject group's usual importance and its notes, from setup (the notes are also copied into `learned.md`, so they may come a second time as guesses); mailbox observations: where you are on the latest incoming message (To, only Cc, or a list/Bcc), "addressed to you alone", "names you or your team" (from `me.json`, else your first name), who wrote last and when, how many messages and how many are yours, this sender's count, read and reply rate (or "new sender"), your corrections for this sender (the latest *incoming* sender), "you starred this", "your mail service marks this important"; who you are (`me.json` names, tags, look-alikes); how the rules handled it; candidate matters; open work when not in a matter; Smart folders (with Promotions and Updates); Exact folders with their descriptions; two samples of how you write, when a reply is possible; your earlier answer, if it asked.
- *In the prompt layers (M5/M6):* your profile (about you); corrections for all senders; the 15 people you write to most; memory files; up to 5 guesses from mail (`learned_facts` inferred, about the email, marked untrusted) and confirmed facts; matching preferences.
- Brief reactions reach the Brief agent twice.

**Writers:** `save_preference` is in the Mail, Brief and Interview agents' tools; Brief's prompt tells it to save wishes itself; Mail's `learned` notes are kept at once. Triage itself is narrow and right: `record_triage`, `search_mail`, `read_thread`, `read_recipients`, `read_document`.

---

## 4. Order of work

Each step is small, changes only what it names, and is **done when its check passes**. A step's check is its module's pytest file plus the Playwright test of each row it names (`frontend/e2e/core/17-intelligence.spec.ts`, fake model).

### Round 1: the foundation

| # | Step | Rows | Done when |
|---|---|---|---|
| 1 | **Snapshots and the retrieval set.** A prompt snapshot per agent (all seven: Posty, Mail on fixed emails, Brief, Interview, Routines, Scheduled, Computer) as today. About 30 hand-made cases (an email or chat line → the memory rows it should get) in `backend/tests/`. Nothing else changes | — | Snapshots committed; the set loads |
| 2 | **Trace tests, failing on purpose.** Say a rule in chat → a row → in the Mail agent's prompt for a matching email and not an unrelated one → on the agent page. Same for a fact, `/remember`, a correction, a brief reaction, a sender rule where you replied last, a fact Posty only inferred (must be proposed), a proposed row pulled by `read_memory` (must come back marked untrusted). Marked expected-to-fail; they pass as steps 5–7 land | IL-12, IL-27 | The tests run and show what fails today |
| 3 | **Measure the pushes**, once, real model, **with your OK** (spends allowance). About 20 corrected emails, each judged twice with today's context and twice with the core only. The guesses from mail and the group notes aren't measured: decision 18 makes them proposed rows. The writing samples are measured | IL-28 | A table: each push kept or removed, written into this file |
| 4 | **Output diet.** Reader test on `record_triage` and `update_brief`; remove `category` and `learned`, move `groups` to its own setup tool; add `in_priority` | IL-20, IL-24, IL-32 | Reader test passes; snapshot diff shows only these |
| 5 | **Memory.** A new `memory` table (+ versions); `write_memory` with the active-needs-the-person check; one `resolve(row, answer)` for every way a proposal is decided; `/remember` calls it; setup's group notes and the three-corrections rule write through it; the old stores' readers and writers go (decisions 17, 18) | IL-10, IL-11, IL-13, IL-25, IL-27, IL-34 | `test_il_memory.py`; with every old store filled, no prompt changes and nothing writes them; trace tests for chat and `/remember` pass |
| 6 | **Feedback.** Rename `interaction_events` to `feedback` and add `refs` (the person's rows; agent rows stay for Activity); the old feedback tables stop being read and written; the app writes one row per action, with the turn that last decided its target; Posty's rows only with your words quoted; nothing from silence | IL-14, IL-17, IL-23, IL-26 | `test_il_feedback.py`; each action in the UI makes exactly one row with its run |
| 7 | **Recall and Context.** `memory:` and `context:` in every agent file; `recall(agent, input)` reads them: scope, always-pushed rows with the file's limit, keyword and meaning by rank; memory in the semantic index, embedded on save, keyword on timeout, embedder loaded at start; the builder with no agent names; `model_calls` and `tool_calls` get the turn; each call's record lists the rows pushed and cut, and `read_memory` results carry row ids, so pulled rows are in `tool_calls` already; the "noted" guard names `write_memory`; the context hash reads `memory`; `read_memory`, `read_feedback`; the "what you got, when to pull, which wins" note in `system.md`; pushes removed per step 3 | IL-1, IL-5, IL-7, IL-15, IL-18, IL-22, IL-28, IL-31, IL-33, IL-35 | `test_il_recall.py`, `test_il_context.py`; retrieval score ≥ today's; snapshot diffs reviewed; all trace tests pass |
| 8 | **Posty asks in passing** (decision 19): at a random moment, once a day at most (counted in code), one short question about 2–3 proposed rows or one missing piece of context, added to the end of a reply about something else | IL-30 | Fake-model test: a chat about something else → the reply ends with the question → the answer sets the status; never a message of its own, never asked twice |
| 9 | **Agent page and Memory page** (**mockup first**), grown from the screens that exist, not added beside them: the Memory page from `MemoryScreen.tsx` (memory files, Suggested memories) and `Preferences.tsx` (instructions); the agent page from `AgentKnows.tsx` ("What it knows"); one home each: parts as fed on a sample email, edit in place with versions, its rows filtered from the Memory page, the run view | IL-2, IL-3, IL-4, IL-6, IL-8, IL-9, IL-19 | Each row's Playwright check |

### Round 2: learning, after the foundation

| # | Step | Rows | Done when |
|---|---|---|---|
| 10 | **Credit per row** (part of Recall): corrections tied to the *ranked* rows that runs used (always-pushed instructions are in every run, so they carry no signal); a row behind repeated corrections is flagged on the Memory page; the same counts are recall's "learn from use" input | IL-16 | Fixture: a row in 3 corrected runs is flagged; an instruction isn't |
| 11 | **The consolidator**: on new feedback after a quiet spell and nightly; code groups by sender, subject and meaning; the agent words a proposed row; never edits your rows; then the three-corrections rule is removed | IL-29 | Fixture feedback → one proposed row with evidence |
| 12 | **The feedback dashboard** (**mockup first**): grouped by sender, subject and matter, beside the rows it touches | IL-29 | Its Playwright check |
| 13 | **Recall steps 3–5** (links, weight, learn from use), one at a time | IL-31 | Each kept only if the retrieval score rises |
| 14 | **The rest of v1**, measured against steps 1 and 3: the Brief agent chooses (PM-11), matters (IL-21), replies owed (PM-13), Needs you (**mockup first**) | PM-11, IL-21, PM-13 | Their rows' checks |

---

## 5. Open questions

1. **When a reply counts as owed:** after 4 working hours? Next morning?
2. **Push limits:** how many instructions, and how many characters of ranked rows, before pulling takes over? From step 3; written into each agent file's `memory:`.

## 6. References

1. Anthropic, "Agent Skills": https://platform.claude.com/docs/en/agents-and-tools/agent-skills (moved from docs.anthropic.com; checked 2026-12-12). Every skill is a `SKILL.md` with YAML frontmatter (`name`, `description`) and free markdown below.
2. Zhang et al., "Agentic Context Engineering", ICLR 2026: https://arxiv.org/abs/2510.04618. Itemized entries updated by generation, reflection and curation; warns of context collapse from rewriting.
3. Google, "Architecting efficient context-aware multi-agent framework for production" (ADK): https://developers.googleblog.com/architecting-efficient-context-aware-multi-agent-framework-for-production/
4. HumanLayer, "12-Factor Agents", Factor 4 "Tools are just structured outputs": https://github.com/humanlayer/12-factor-agents/blob/main/content/factor-04-tools-are-structured-outputs.md (checked 2026-12-12)
5. Walden Yan (Cognition), "Don't Build Multi-Agents", 2025-06-12: https://cognition.ai/blog/dont-build-multi-agents
6. Debenedetti et al., "Defeating Prompt Injections by Design" (CaMeL), 2025: https://arxiv.org/abs/2503.18813
7. Anthropic, "Effective context engineering for AI agents", 2025: https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents
8. Yichao Ji (Manus), "Context Engineering for AI Agents: Lessons from Building Manus", 2025-07-18: https://manus.im/blog/Context-Engineering-for-AI-Agents-Lessons-from-Building-Manus
9. Cormack, Clarke and Büttcher, "Reciprocal Rank Fusion outperforms Condorcet and individual Rank Learning Methods", SIGIR '09: http://cormack.uwaterloo.ca/cormacksigir09-rrf.pdf (checked 2026-12-12)
