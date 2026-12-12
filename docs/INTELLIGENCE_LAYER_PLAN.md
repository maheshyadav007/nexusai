# The intelligence layer: memory, feedback, Posty, the Mail agent, the Brief agent

Status: **plan v3, 2026-12-12. Not built.** For the person to approve before any of it is built. Earlier versions: git tags `intelligence-plan-v1` (seven text parts, code decides every rule) and `intelligence-plan-v2` (typed items from one registry, one Input for every source). Read one with `git show intelligence-plan-v2:docs/INTELLIGENCE_LAYER_PLAN.md`. Blueprint with diagrams: `INTELLIGENCE_BLUEPRINT.md`. Rows: `CORE_FEATURES.md` §17.

> **The idea.** What the person says and does is kept in **two tables**: `memory` (what's believed or asked, versioned, proposed until confirmed) and `feedback` (every action, append-only, linked to the mail, matter and run, and to the memory rows that run used). Code **pushes a small core** into every run (who you are, your instructions for this agent, the few most relevant rows) and the agent **pulls more** with a tool when it needs it. Agents return **typed results** and only **propose** memory. A **consolidator** turns repeated feedback into proposals, and **Posty asks** the person to settle a few at a time. Code owns control flow, state and fetching; the model owns meaning.

---

## 1. What we keep typed, what we drop

The test for every piece: it fixes something seen in the code or the real app, and a published design or a measurement backs it. What only *might* help later waits for a check.

**Kept, typed:**

| What | Why it pays | Reference |
|---|---|---|
| A typed header on every memory row (kind, source, status, scope, strength, evidence, version, expiry); free-text body | Who wrote it, how sure, and which version a run used can be traced; the body stays meaning, not a form | Anthropic skills: typed frontmatter, free body. ACE (Agentic Context Engineering, 2025): context as itemized entries with ids and counters |
| One append-only feedback log, linked to the run and the rows it used | One history, one learning input, credit or blame per row | Google ADK: sessions and events as the source of truth, state as deltas; event sourcing |
| Run record lists memory row ids pushed and pulled | "Why" points at a row; a row behind corrected runs can be found | ACE's helpful/harmful counters per entry |
| Typed outputs (`record_triage`, `update_brief`), each field naming its reader; a test fails on a field with none | Removes fields nothing reads; fewer decisions per call for a weak model | 12-factor agents: tool calls are structured outputs that code executes |
| Agents propose; only Posty (your plain words) or you make memory active | One writer; text from untrusted mail can't become an instruction | Cognition, "Don't build multi-agents" (single writer); Google DeepMind CaMeL (2025): what reads untrusted data emits constrained output only |
| Push a small core, pull the rest with `recall_memory`; instructions always pushed | Stops context bloat without trusting a weak model to fetch your rules | Anthropic, "Effective context engineering for AI agents": just-in-time retrieval with a small upfront core |
| Stable first, input last, same text for the same rows | Cacheable prefix, reviewable snapshots | Manus context-engineering notes: stable prefix, deterministic serialization |
| Hybrid retrieval: scope filter, BM25 keyword, embeddings, merged by rank | Fixes the substring bug ("hiring" vs "recruitment") with parts we already have | Standard hybrid search (BM25 + dense, reciprocal rank fusion) |
| Retrieval score with no model: did the row that fixed a past mistake come up in the top 5? | Each retrieval step is kept only if it helps; costs no allowance | Standard recall@k evaluation |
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

**Waiting for evidence ([later]):** corrected cases shown as examples in context (strong in the literature for small models; tried once the retrieval score exists); matter-centric judging (the agent updates a matter's state, lists are views); a cascade (a cheap "is this for me?" pass before the full judgement). Each is tried only when a measurement points at it.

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

1. **Prompt snapshots** of every agent as it is today (Mail on a fixed email, Brief, Posty, and the other four). Nothing changes; every later step is a diff.
2. **Trace tests and the clear bugs.** You say a rule in chat → the right row → in the Mail agent's prompt for a matching email and not for an unrelated one → on the agent page. The same for a fact, a correction, a brief reaction, and a sender rule where you replied last. Then fix: agent page on a sample email, sender match on the latest message from someone else, old paths no longer read, `save_preference` / `remember` / free `learned` out of Mail and Brief (they propose instead). *(IL-13, IL-27)*
3. **Output diet.** The reader test on `record_triage` and `update_brief`; remove `category` and `learned`, move `groups`; then IL-24's `in_priority`. Snapshots show the diff. *(IL-32, IL-24)*
4. **The two tables and `recall`** with scope, keyword (FTS5) and meaning; one migration moves the old stores in and their readers go; the run record keeps row ids pushed and pulled; `recall_memory`, `read_feedback`, `remember`, `propose_memory`; the "what you got, when to pull" note in `system.md`. *(IL-25, IL-26, IL-28)*
   **Speed, so Posty never waits:** each row is embedded once when saved (its `embedding` column), and a run embeds only its input. Today `semantic.similarity` re-embeds every candidate memory on every call, for every agent and every chat message. `recall` falls back to keyword alone if meaning isn't ready within a short timeout (embedder loading, Home switching). The embedder loads when the app starts, not on the first message.
5. **Measure the pushes, once, on the real model, with the person's OK** (it spends allowance). About 20 corrected emails, each judged with today's context and with the core only (role, about you, instructions, thread, read tools). A push that doesn't help is removed (§2's list). *(IL-31)*
6. **The retrieval score** from past corrections; recall steps 3–5 (links, weight, learn from use) one at a time, each kept only if the score rises. *(IL-31)*
7. **The consolidator and Posty's questions.** Feedback events and a nightly run group and propose; Posty asks 2–3 at a natural moment. *(IL-29, IL-30)*
8. **Then the v1 steps that remain**, measured against 5 and 6: shared know-how (IL-5), the Brief agent chooses (PM-11), matters check (IL-21), replies owed (PM-13), the agent page (**mockup first**, IL-2), the feedback dashboard (**mockup first**), Needs you (**mockup first**).

## 6. Open questions

1. **When a reply counts as owed:** after 4 working hours? Next morning?
2. **Profile and `me.json`:** move into `memory` as `about` rows, or stay where they are and be read by `recall`? (Either works; the plan assumes they move.)
3. **Push budget:** how many rows, or how many characters, before pulling takes over? Set from step 5's measurement.
