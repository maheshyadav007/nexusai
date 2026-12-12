# The intelligence layer: memory, feedback, Posty, the Mail agent, the Brief agent

Status: **plan v3, 2026-12-12. Not built. Round 1 is the foundation (§5 steps 1–8); round 2 is learning (the consolidator and its dashboard).** For the person to approve before any of it is built. Earlier versions: git tags `intelligence-plan-v1` (seven text parts, code decides every rule) and `intelligence-plan-v2` (typed items from one registry, one Input for every source). Read one with `git show intelligence-plan-v2:docs/INTELLIGENCE_LAYER_PLAN.md`. Blueprint with diagrams: `INTELLIGENCE_BLUEPRINT.md`. Rows: `CORE_FEATURES.md` §17.

> **The idea.** What the person says and does is kept in **two tables**: `memory` (what's believed or asked, versioned, proposed until confirmed) and `feedback` (every action, append-only, linked to the mail, matter and run, and to the memory rows that run used). Code **pushes a small core** into every run (who you are, your instructions for this agent, the few most relevant rows) and the agent **pulls more** with a tool when it needs it. Agents return **typed results** and only **propose** memory. A **consolidator** turns repeated feedback into proposals, and **Posty asks** the person to settle a few at a time. Code owns control flow, state and fetching; the model owns meaning.

---

## 0. What you asked for, and where it is

| You asked (2026-12-12) | Where | Round |
|---|---|---|
| Make sure what you say in chat and on the agent page reaches the right agent, correctly | §5 step 2: trace tests and fixes | 1 |
| Review agent instructions, their tools, and what code pulls in for them | §2 (findings), §5 steps 2–3 | 1 |
| Is personal context stored in the right place, and which agent gets it | §2; one memory table with `scope` (§5 step 4) | 1 |
| One memory table with all the meta, anyone can pull from it | Blueprint §2 | 1 |
| Feedback: brief and matter corrections, accept or dismiss, recorded with links to the email and the memory used | Blueprint §2 (`feedback`, `memory_ids`) | 1 |
| Learned facts from chat and learning go in as proposed; Posty asks about 2–3 and makes them weak, confirmed facts or instructions | Blueprint §6, IL-30 | 1 |
| Short and long-term memory, `recall_memory` by keyword, id or start and end time, no bloat | Blueprint §3 | 1 |
| `record_feedback`, `read_feedback`, write feedback | Blueprint §3: `read_feedback` for agents; recording is the app's (and Posty's for your words); no agent writes it | 1 |
| Smarter push and pull, starting with keyword | Blueprint §3 ladder: scope, keyword, meaning in round 1; links, weight, learn from use only if the score rises | 1, then 2 |
| Tell every agent its notes came from a simple search, so it may pull more | Blueprint §3, once in `system.md` | 1 |
| Meaning search mustn't slow Posty down | Blueprint §3: embed rows once on save, keyword on timeout | 1 |
| **Agent page with an editable prompt** | §5 step 6 (mockup first) | 1 |
| Typed only where it pays, with references; leave the overbuilt out | §1, §7 | — |
| Diagrams coloured by code, agent and you, with the approach named | `INTELLIGENCE_BLUEPRINT.md`, `diagrams/blueprint.html` | — |
| An always-running consolidator and a dashboard of what matters, grouped by sender, subject and body, slowly evolving | §5 round 2 | **2** |

---

## 1. What we keep typed, what we drop

The test for every piece: it fixes something seen in the code or the real app, and a published design or a measurement backs it. What only *might* help later waits for a check.

**Kept, typed:**

| What | Why it pays | Reference |
|---|---|---|
| A typed header on every memory row (kind, source, status, scope, strength, evidence, version, expiry); free-text body | Who wrote it, how sure, and which version a run used can be traced; the body stays meaning, not a form | Anthropic skills: typed frontmatter, free body [1]; ACE: context as itemized entries with ids and counters [2] |
| One append-only feedback log, linked to the run and the rows it used | One history, one learning input, credit or blame per row | Google ADK: sessions and events are the source, each call compiles a working context, state changes are deltas in events [3] |
| Run record lists memory row ids pushed and pulled | "Why" points at a row; a row behind corrected runs can be found | ACE's helpful/harmful counters per entry [2] |
| Typed outputs (`record_triage`, `update_brief`), each field naming its reader; a test fails on a field with none | Removes fields nothing reads; fewer decisions per call for a weak model | 12-factor agents: tool calls are structured outputs that code executes [4] |
| Agents propose; only Posty (your plain words) or you make memory active | One writer; text from untrusted mail can't become an instruction | Cognition: actions carry implicit decisions, so don't split writers [5]; CaMeL: untrusted data never changes control flow [6] |
| Push a small core, pull the rest with `recall_memory`; instructions always pushed | Stops context bloat without trusting a weak model to fetch your rules | Anthropic: context is a finite attention budget; load just in time with tools [7] |
| Stable first, input last, same text for the same rows | Cacheable prefix, reviewable snapshots | Manus: KV-cache hit rate first; stable prefix, append-only, deterministic serialization [8] |
| Hybrid retrieval: scope filter, BM25 keyword, embeddings, merged by rank | Fixes the substring bug ("hiring" vs "recruitment") with parts we already have | Reciprocal rank fusion [9] |
| Retrieval score with no model: did the row that fixed a past mistake come up in the top 5? | Each retrieval step is kept only if it helps; costs no allowance | Recall@k, the standard retrieval measure |
| Prompt snapshot per agent before any change | Every later change is a diff in review | Golden-file testing |

**Dropped as overbuilt (from v2):**

| What | Why |
|---|---|
| One registry where everything is an item (input, matter, plate, role, output too) | Only rows with a lifecycle need the header. Inputs are rendered, not remembered; agent files are the agent, not memory |
| Adapters over six stores, one table "only if it pays" | One history over six stores touches every write path anyway. Two tables, one migration, is less code |
| One `Input` contract for every source now | Mail is the product; messages wait on Matrix and notes don't exist. Moved to the Later list (`UX_MODULES_PLAN.md`); matters get a source column when a second source is live |
| A fixed "same correction 3 times" counter by field | Brief and chat reactions have no field. The consolidator groups and proposes instead |
| `read_item` header-only loading, a `signal` kind | Not needed until a check shows it |
| A separate short-term memory store | Short-term is the run's context plus a recent window of feedback |
| A feedback-writing tool for agents | Feedback is what *you* did; agents writing it would learn from their own opinions |
| A model re-ranking memory per email, a model rewriting queries | Too slow and costly per email |
| "How it reached you" labels | The agent reads From, To and Cc; labels steer a weak model (dropped in v2, still in code: §2) |

**Waiting for evidence ([later]):** corrected cases shown as examples in context (tried once the retrieval score exists); matter-centric judging (the agent updates a matter's state, lists are views); a cascade (a cheap "is this for me?" pass before the full judgement). Each is tried only when a measurement points at it.

---

## 2. What the code does today (read 2026-12-12)

**Personal context lives in 15 places:** profile, `me.json`, `preferences` (+ versions), memory files (`notes.md`, `confirmed.md`, per-agent, Mail's `learned.md`), `learned_facts` (+ versions), `mail_feedback`, `brief_feedback`, `brief_artifact_feedback`, agent card instructions, the old Prompts-tab files, `prompts/personal/`, `mail_learning_groups`, Smart folder descriptions, `message_feedback` (read by nothing), `memory_proposals`.

**Targeting:**
- Posty decides whether something you say is a fact (`remember`, reaches every agent) or a rule (`save_preference` with a `purpose`, reaches one agent). A wrong `purpose` means the Mail agent never sees it, silently.
- Posty is shown every preference, including the Mail agent's.
- A topic preference applies only if its exact word is in the email. A sender preference matches only the sender of the thread's *latest* message, which is the person when they replied last.
- `me.json` (your names and teams) reaches only the Mail agent.
- `learned_facts` reach every agent, not just Mail.
- The agent page ("What it knows", `knowledge.view`) builds with no email, so every sender- or topic-scoped preference is missing from it. The per-email preview is right.
- The old Prompts-tab files and `prompts/personal/` are still read every run.

**What code adds to every email judgement beyond the thread:** corrections for *all* senders, then again for this sender; the top-contacts list, then this sender's line; "this sender/subject's usual importance is X (a guess)" before the mail is read; labels such as "addressed to the person alone", "names the person", "Gmail marks this important"; your names and teams; how the rules handled it; candidate matters; open work; Smart folders. Brief reactions reach the Brief agent twice. None of these has been measured.

**Writers:** `save_preference` is in the Mail, Brief and Interview agents' tools; Brief's prompt tells it to save lasting wishes itself; Mail's `learned` notes are kept at once; Mail (outside triage) also has `remember`. Triage itself is narrow and right: `record_triage`, `search_mail`, `read_thread`, `read_recipients`, `read_document`.

---

## 3. Who decides what

1. **Rules (code, built).** Header rules, Exact folders, the Automated folder and Hide from AI take machine mail away before any model reads it.
2. **The Mail agent judges every email** that reaches it: importance, status, next action, folder, matter, Priority, and a reason. It reads To, Cc and the text itself. **Direct involvement** is the rule in its know-how: mail where you're addressed (To, or named in the new words) or that answers your thread. Cc with someone else addressed, plain forwards and tool mail stay low unless your instructions say otherwise.
3. **The Brief agent picks what's shown**, from all judged mail of the last day with reasons and the open matters, by its role and your instructions. Code no longer pre-cuts its list.
4. **Posty** talks with you, is the only writer of active memory (your plain words), and asks about proposals.
5. **Corporate noise** (PLM, Swarm, GitHub/Gerrit, Jira and tickets, CI, newsletters, lists, all-hands) is one shared know-how file, `prompts/knowledge/corp.md`, read by Mail and Brief. It's text, not a plugin or a skill.

## 4. Replies owed and drafts

1. The Mail agent decides `next_action = reply` from what it reads.
2. For a reply it decided on, it drafts one when clearly needed today. The draft waits in Drafts; nothing is sent. A `draft` instruction can turn this off or on per sender.
3. A reply not sent after a while shows in Needs you under **Replies owed**, oldest first, draft one click away (NY-4), and clears when you reply (NY-5).
4. Your own message that asks something and gets no answer becomes `waiting_on_others` with a follow-up date (built) and shows under **To chase** when due.

Everything the agents do follows Allow / Ask / Off and YOLO (no forced asks).

---

## 5. Order of work

Each step is small, tested, and changes nothing it doesn't name.

### Round 1: the foundation

1. **Prompt snapshots** of every agent as it is today (Mail on a fixed email, Brief, Posty, and the other four). Nothing changes; every later step is a diff.
2. **Trace tests and the clear bugs.** You say a rule in chat → the right row → in the Mail agent's prompt for a matching email and not for an unrelated one → on the agent page. The same for a fact, a correction, a brief reaction, and a sender rule where you replied last. Then fix: agent page on a sample email, sender match on the latest message from someone else, old paths no longer read, `save_preference` / `remember` / free `learned` out of Mail and Brief (they propose instead). *(IL-13, IL-27)*
3. **Output diet.** The reader test on `record_triage` and `update_brief`; remove `category` and `learned`, move `groups`; then IL-24's `in_priority`. Snapshots show the diff. *(IL-32, IL-24)*
4. **The two tables and `recall`** with scope, keyword (FTS5) and meaning; one migration moves the old stores in and their readers go; feedback rows written by the app for every action, with the run and `memory_ids`; the run record keeps row ids pushed and pulled; `recall_memory`, `read_feedback`, `remember`, `propose_memory`; the "what you got, when to pull" note in `system.md`. *(IL-25, IL-26, IL-28)*
   **Speed, so Posty never waits:** each row is embedded once when saved (its `embedding` column), and a run embeds only its input. Today `semantic.similarity` re-embeds every candidate memory on every call, for every agent and every chat message. `recall` falls back to keyword alone if meaning isn't ready within a short timeout (embedder loading, Home switching). The embedder loads when the app starts, not on the first message.
5. **Posty asks about proposed rows.** 2–3 at a natural moment, at most once a day; your answer makes them confirmed, weak or rejected. Proposals already come from the Mail and Brief agents (`propose_memory`) and from what Posty infers in chat, so this doesn't wait for the consolidator. *(IL-30)*
6. **The agent page, with an editable prompt** (**mockup first**). One page per agent (Posty, Mail, Brief):
   - its role and `## Output`: the Home copy of `agents/<id>.md`, edited in place, every save a version, "Edited" with the difference from the built-in, a version picker with Built-in last *(IL-2, IL-3, IL-4)*;
   - the shared know-how it reads, editable the same way *(IL-5)*;
   - its active instructions (memory rows scoped to it), editable, and its proposed rows with Use it / Keep mine;
   - what a run is pushed, from `recall` on a sample email, exactly as the model gets it.
7. **Measure the pushes, once, on the real model, with the person's OK** (it spends allowance). About 20 corrected emails, each judged with today's context and with the core only (role, about you, instructions, thread, read tools). A push that doesn't help is removed (§2's list). *(IL-31)*
8. **The retrieval score** from past corrections, in the checks, with no model. *(IL-31)*

### Round 2: learning, after the foundation

9. **The consolidator.** Feedback events (after a quiet spell) and a nightly run; code groups by sender, subject and meaning; the agent words what a group shows as a proposed row; never edits your rows. *(IL-29)*
10. **The feedback dashboard** (**mockup first**): what matters and what doesn't, grouped by sender, subject and matter, beside the rows it touches, with counts. *(IL-29)*
11. **Recall steps 3–5** (links, weight, learn from use), one at a time, each kept only if the retrieval score rises. Learn from use needs round 1's `memory_ids` and some weeks of feedback. *(IL-31)*
12. **Then the v1 steps that remain**, measured against steps 7 and 8: the Brief agent chooses (PM-11), matters check (IL-21), replies owed (PM-13), Try it and What it was fed (IL-6, IL-7), Needs you (**mockup first**).

## 6. Open questions

1. **When a reply counts as owed:** after 4 working hours? Next morning?
2. **Profile and `me.json`:** move into `memory` as `about` rows, or stay where they are and be read by `recall`? (Either works; the plan assumes they move.)
3. **Push budget:** how many rows, or how many characters, before pulling takes over? Set from step 5's measurement.

## 7. References

1. Anthropic, "Agent Skills" (skill frontmatter): https://docs.anthropic.com/en/docs/agents-and-tools/agent-skills
2. Zhang et al., "Agentic Context Engineering: Evolving Contexts for Self-Improving Language Models", ICLR 2026: https://arxiv.org/abs/2510.04618. Playbooks of itemized entries updated by generation, reflection and curation; warns of brevity bias and context collapse from repeated rewriting.
3. Google, "Architecting efficient context-aware multi-agent framework for production" (ADK): https://developers.googleblog.com/architecting-efficient-context-aware-multi-agent-framework-for-production/. Sessions and memory are the source; each call compiles a fresh working context.
4. HumanLayer, "12-Factor Agents": https://github.com/humanlayer/12-factor-agents. Own your prompts, own your control flow, tools are structured outputs.
5. Walden Yan (Cognition), "Don't Build Multi-Agents", 2025-06-12: https://cognition.ai/blog/dont-build-multi-agents. Share context; actions carry implicit decisions.
6. Debenedetti et al. (Google DeepMind), "Defeating Prompt Injections by Design" (CaMeL), 2025: https://arxiv.org/abs/2503.18813. Control and data flow come from the trusted request, so untrusted data can't change what the program does.
7. Anthropic, "Effective context engineering for AI agents", 2025: https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents. Context is a finite attention budget; just-in-time retrieval with tools; structured note-taking.
8. Yichao Ji (Manus), "Context Engineering for AI Agents: Lessons from Building Manus", 2025-07-18: https://manus.im/blog/Context-Engineering-for-AI-Agents-Lessons-from-Building-Manus. KV-cache hit rate as the key metric; stable prefix; append-only, deterministic context.
9. Cormack, Clarke and Büttcher, "Reciprocal Rank Fusion outperforms Condorcet and individual rank learning methods", SIGIR 2009. Merging keyword and vector rankings by rank.
