# Memory and rules: three stores, one receipt

> **Superseded 2026-12-12 by `INTELLIGENCE_LAYER.md`.** Kept for its history; build from that plan and `CORE_FEATURES.md` §17.

Asked 2026-12-03: "I can't follow the memory part, can't feel confident about it, and can't verify things are in the right place." This plan replaces `MEMORY_PLAN.md` (2026-12-01, not built) and finishes what `PREFERENCES_PLAN.md` left open. It is a plan: nothing is built until the person says go.

**The idea in one line:** everything an agent knows about you is one of three things (**Rules**, **Facts** or **Signals**), each saved in one table with an id, and every run keeps a **receipt** of exactly which ids it was shown. You can always answer "what did it know, where did that come from, and did it follow it?" from one screen.

---

## 1. What others do (researched 2026-12-03)

| System | Stores | What goes into every prompt | How writes happen | What the person can see |
|---|---|---|---|---|
| **Hermes Agent** (Nous) | `USER.md` (1,375 chars), `MEMORY.md` (2,200 chars), plus all sessions in SQLite with full-text search | Both files, **frozen at session start**, with a usage header ("67%, 1,474/2,200") | One `memory` tool: add, patch, remove. Over the cap means an error, and the agent must consolidate. Optional `write_approval` stages writes for the person to approve. | The files themselves; ids per entry |
| **Claude Code** | `CLAUDE.md` (the person's instructions) + one file per memory with a `MEMORY.md` index | Instructions and index always; memory files on demand | The agent writes files; the person edits them | Plain files |
| **Claude app** | Memory as separate **topics**, scoped per project | Your memory plus this project's, never another project's | Saved as you chat | Read, edit or delete any topic |
| **ChatGPT** | **Saved memories** (kept until deleted) + **chat history** (a summary that changes over time) | Both | Saved when asked or noticed | "Manage memories" list |
| **Claude memory tool** (API) | A `/memories` folder the app serves | Nothing automatic: the model is told to view it first | view, create, str_replace, insert, delete, rename | Up to the app |
| **Letta / MemGPT** | **Core blocks** in context (persona, human), each with a size limit; **archival** store searched by tool; recall (past chats) | Core blocks only | The agent edits its blocks; a **sleep-time agent** tidies memory in the background so the working agent doesn't | Blocks via API |
| **Mem0** | Facts with embeddings | The few that match the query | Was: extract, then ADD/UPDATE/DELETE/NOOP per fact. **Now ADD-only by default**, because automatic overwrites and deletes made mistakes | Through the API |
| **Living Brain** (product) | A linked knowledge vault, outside any model | Only the few relevant memories per query | Captures chats, documents and code; health scores (Freshness, Strain) | Version history (paid) |
| **SuperLocalMemory "The Living Brain"** (paper, arXiv 2604.04514) | Local SQLite; memories move Active → Warm → Cold → Archive → Forgotten on a forgetting curve | Retrieved by 7 channels (meaning, words, people graph, time, …), fused and reranked | Automatic from hooks; a pattern is promoted after 5 sightings at 0.7 confidence | Little |
| **Research: "Naive RAG is stronger than we thought"** (arXiv 2610.30755) | n/a | Plain search over the **raw** history beat complex memory systems in 6 of 7 settings | n/a | n/a |

### What we take from it

1. **Few stores, each with one job.** Hermes has two files; ChatGPT has two kinds. We have nine places today. → Three tables.
2. **A small always-on core, capped, and a searchable rest.** Hermes caps and shows the % used; Letta gives blocks a limit. The core is always sent; the rest is looked up. → Facts core capped and shown with its fill.
3. **Freeze what's sent at the start of a run.** Hermes does it for caching; for us it also makes a run checkable: what it saw is fixed. → The receipt.
4. **Every item has an id and the person can see and edit each one** (Claude topics, ChatGPT's list). → Ids everywhere: `[rule:12]`, `[fact:34]`.
5. **Don't let automatic writes overwrite or delete.** Mem0 went ADD-only; Hermes can stage writes for approval. → Agents add or propose; only the person (or an Undo) changes or removes.
6. **Tidy in the background, not in the run** (Letta's sleep-time agent). → A nightly tidy that proposes merges and conflicts, never applies them on its own.
7. **Keep raw data and search it, rather than extracting lots of "learned" notes** (the RAG paper, and our own `learned.md` with 389 lines of mail summaries). → Mail stays the archive; we stop turning emails into memory.
8. **Not taken:** forgetting curves, graphs, 7-channel retrieval, soft prompts. They're powerful but hard to verify, and verifiability is the goal here.

---

## 2. The three stores

| | **Rules** | **Facts** | **Signals** |
|---|---|---|---|
| What | How an agent must work: "Copy Meera on budget mail", "Brief: three lines at most" | What's true about you: "Meera Iyer is my manager", "I'm vegetarian" | What you did: corrections, thumbs on the brief, mailbox counts |
| Who writes | You (Settings, chat, brief, first meeting). An agent can only **propose** one. | You (`remember`, Settings), or an agent as a **guess** with its source | The app, from your actions. Nobody types them. |
| Trust | Orders. Top of the agent's list after safety. | Told / Confirmed = true. Guess = data, never an order. | Evidence. |
| Table | `preferences` (exists, renamed in the UI to Rules) | `memory_facts` (new; replaces 5 files and `learned_facts`) | `mail_feedback`, `brief_feedback` (exist, computed on read) |
| Every row has | id, scope, text, status, version, source, who, when | id, text, status (`told` / `confirmed` / `guess`), source (chat turn or `[mail:N]`), account, version, who, when | id, source event, when |
| History | `preference_versions` (exists) | `memory_fact_versions` (new) | the rows themselves |

Not stores: **Profile** (Settings › Me) stays as it is and is sent as the first part of Facts. **Mail, documents and past chats** are the archive: searched by tools, never copied into memory.

### Rule scopes

A rule applies to a **job** and, optionally, narrower things:

- **Job:** `everyone`, `lead` (Posty), `mail` (judging and filing), `drafts`, `brief`.
- **Narrower:** account, sender, **folder** (new), topic.

Matching is done by code, on the thing being worked on (the thread's sender, folder and account), never on whether a word happens to appear in the chat message. Topic matches by word stem ("invoice" matches "invoices").

---

## 3. What each agent is sent

Same order for every agent, built by one function. The **Rules** go last, nearest the task, since a small model follows what it read last best.

```
1. System prompt          (safety, citing, the ranking)
2. Agent prompt           (its job)
3. Facts                  about you: Profile + told + confirmed, capped at 2,000 chars, with fill shown
4. Guesses                at most 5, only those about this task, in <untrusted>, each with [mail:N]
5. Signals                Mail: your recent corrections. Brief: your reactions.
6. Rules                  numbered, with ids, "You must follow these:"
   [rule:12] Copy Meera on budget mail.            (everyone)
   [rule:31] Newsletters are never important.     (mail · folder Newsletters)
──────────────────────────────────────────────────
Task
```

Which rules each agent gets:

| Agent | Jobs it reads | Narrowed by |
|---|---|---|
| Posty | everyone, lead | Opening a thread adds that thread's sender and folder rules to the tool result ("Rules for this conversation: [rule:31] …"). |
| Mail agent | everyone, mail | The email's account, sender and folder |
| Draft writer | everyone, **drafts**, mail | The thread's account, sender and folder |
| Brief | everyone, brief | none |

If the rules don't fit (a cap of 40 lines), none is dropped silently: the receipt records which were left out and why.

---

## 4. How things are saved

| You do | Goes to | Status | You see |
|---|---|---|---|
| Say "always / never / from now on…" in chat | Rules | active | "✓ Saved rule for Mail: … · Undo" |
| Say "remember…" or state a fact about yourself | Facts | told | "✓ Remembered: … · Undo" |
| Write a comment on the brief | Rules (brief) | active | the same line, on the brief |
| Add in Settings | Rules or Facts | active / told | the row |
| Confirm a guess | Facts | guess → confirmed | the row moves |
| Correct the same sender the same way 3 times | Rules | **proposed** | "Make this a rule? Keep / No thanks" |
| An agent spots a fact in mail | Facts | guess, with `[mail:N]` | under Guesses, with Confirm / Remove |
| Nightly tidy finds duplicates or a conflict | nothing changes | proposal | "Two rules disagree: … Pick one" |

**Who said it decides where it goes, not what the chat read before** (the bug from `MEMORY_PLAN.md`: `/remember I'm vegetarian` was filed as a guess from mail because the chat had read mail). If your own message this turn holds the words, it's yours.

Agents get two tools: `remember(facts)` and `save_preference(rule)`. Agents can add and propose. Only you change or remove, and every change has Undo. `update_memory` and `save_what_i_learned` go away.

Stopped: bulk-sort group notes and per-email summaries going into memory. They stay with the folders and threads they describe.

---

## 5. Verifying it: the receipt and the trail

This is the part that makes it checkable.

**Receipt per run.** When a run starts, the ids and versions it was shown are saved with it (`run_context`: run, layer, item id, version, or "left out: reason"). Nothing is reconstructed later; it's what was actually sent.

**Trail per item.** Every rule and fact keeps its versions: who wrote it (you, which agent, which run), from where (chat turn, `[mail:N]`, Settings, brief), old → new.

**Applied rules.** The Mail agent's `record_triage`, the draft writer and the brief name the rule ids they applied (`applied: [12, 31]`). A rule in the receipt that should have applied but wasn't named is flagged.

Three questions, one click each:

1. **"What did it know on this run?"** On any chat reply, brief or mail decision: ⋯ › *What it was told*. It lists the receipt by layer, each item linking to its row.
2. **"Where did this come from?"** On any rule or fact: its trail, ending at the chat message, email or setting it came from.
3. **"Did it follow it?"** On the receipt: each rule shows *applied* or *not named*.

For developers and tests: `uv run python -m nexusai.tools.memory_trace --run 123` prints the same receipt from the database.

---

## 6. Steps (small; each one checkable on its own)

| # | Step | Changes what agents do? | How you verify it |
|---|---|---|---|
| 1 | **Receipt and ids.** Give every injected item an id, save the receipt per run, add `memory_trace`. | No: same text, now with ids | Run Posty once; `memory_trace` lists exactly what the "What it knows" preview shows. Test: every layer item appears in the receipt. |
| 2 | **One facts table.** `memory_facts` with versions; move `notes.md`, `confirmed.md`, `noted-*.md`, `learned.md` into it (backup first); stop group and per-email notes; "who said it" rule for `remember`. | Facts are the same, minus the mail summaries | Move report: N told, N confirmed, N guesses, M summaries dropped. Counts match the files line for line. `/remember` after reading mail → told. |
| 3 | **Rule scopes fixed.** `drafts` job, folder scope, matching on the thread being worked on, word stems, rules re-checked when Posty opens a thread, Rules layer last with ids. Mail is judged again once. | Yes | Tests: a "mail" sign-off rule reaches drafts; a folder rule reaches the Mail agent for that folder only; a sender rule appears when Posty opens that sender's thread. |
| 4 | **Saving from where it's said.** Brief comment → rule with Undo; 3 same corrections → proposed rule; old brief wishes in memory shown once as proposals. | Yes, brief | Comment "three lines" on the brief → a row under Brief, and in the next brief's receipt. |
| 5 | **Applied rules.** `applied` ids on triage, drafts and brief; receipt flags unnamed rules. | Output carries ids | Fake-model test: a rule in scope but not named shows as flagged. |
| 6 | **Screens.** "What it was told" on runs; Settings › Memory in three sections (Rules, Facts with Guesses, Signals) with trails. **Mockup first.** | No | You click through the three questions above on real mail. |
| 7 | **Nightly tidy.** Duplicates and conflicts as proposals, never applied. | No | A planted duplicate shows as one proposal. |

Steps 1 and 2 change nothing you'd notice in answers; they make the rest checkable, so they go first. Fake-model tests throughout; one real-model check at the end of step 3 and step 5, only when you say so.

## 7. Open questions

1. **Files or table for facts?** Proposed: the table is the truth, and `memory/facts.md` is written from it for reading (read-only). Editing happens on the page, which keeps the trail. Today you can edit the `.md` files directly; that ends.
2. **Facts cap:** 2,000 characters (Hermes uses ~3,500 for both files). Past the cap, the oldest told facts are left out and the receipt says so. OK?
3. **Correction → rule after 3 times:** the right number?
