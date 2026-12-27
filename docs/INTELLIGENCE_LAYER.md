# The intelligence layer

Status: **v6, 2026-12-12. Not built.** The one plan for how Posty, the Mail agent, the Brief agent and the other agents are fed, what they remember, how they learn and what you see. It replaces `INTELLIGENCE_LAYER_PLAN.md` and `INTELLIGENCE_BLUEPRINT.md` (merged here so nothing is said twice; their history is in git: tags `intelligence-plan-v1`, `intelligence-plan-v2`, commits `3c9cb2ad` v3, `f00ffec3` v4, `c339e6f2` last v5). The only feature list for this layer is `CORE_FEATURES.md` §17 (IL-1…IL-38), with its short form in `CORE_FEATURES_BRIEF.md` §17; rows from other sections that described the same things were moved there (§4.4).

**How to read it:** §1–§2 what you asked and what's decided; §3–§4 what the code does today and every place that changes; §5–§15 the design (modules, what code enforces, where a fault shows, then each module); §16 the order of work, starting with how to build it; §17–§19 what's left out, the defaults chosen for what was open, references.

Marks: **[have]** in code today · **[change]** exists, changes · **[new]** to build · **[later]** only when a measurement shows it helps · **[round 2]** after the foundation.

> **The idea.** What the person says and does is kept in two tables, `memory` (what's believed or asked) and `feedback` (what the person did). Code pushes a small core into every run and the agent pulls more with `read_memory`. A row is active only when the person is behind it; everything else is proposed. What an agent gets is declared in its own file, so the same code serves every agent. The layer is ten modules with one job, one contract and one check each, so a wrong answer is traced to one module and that module fixed alone. This version needs a reset: nothing is moved from the old stores.

---

## 1. What you asked for, and where it is

| You asked (2026-12-12) | Where | Round |
|---|---|---|
| What you say in chat or on the agent page reaches the right agent, correctly | Step 2 trace tests; §7 (where a fault shows) | 1 |
| Review agent instructions, their tools, what code pulls in for them | §3; steps 3–4 | 1 |
| Is personal context stored in the right place, and which agent gets it | One `memory` table with scope; each agent file says what it reads (§8, §10) | 1 |
| One memory table with all the meta, anyone can pull from it | §8 | 1 |
| Feedback (brief, matter, accept, dismiss) linked to the email and the memory used | §9; the run's record holds the rows used | 1 |
| Learned facts go in as proposed; Posty asks about 1–2 and settles them | §13; step 8 | 1 |
| Short and long term, recall by keyword, id or time, no bloat | §10 | 1 |
| Tools named `read_memory`, `write_memory`, `read_feedback`; `recall` kept as the code's name | Decision 2 | 1 |
| `/remember` still works and calls `write_memory` | Decision 3; IL-27 | 1 |
| Smarter push and pull, starting with keyword | §10: keyword and meaning now; links, weight, learn from use only if the score rises | 1, then 2 |
| Tell every agent its notes came from a simple search, so it may pull more | §10, once in `system.md` | 1 |
| Meaning search mustn't slow Posty down | §10: embedded once on save, keyword on timeout | 1 |
| Agent page with an editable prompt | §15; step 9 (mockup first) | 1 |
| Changes apply to future mail and runs only, since it evolves with feedback | Decision 1; IL-15 | 1 |
| Typed only where it pays, with references; the overbuilt left out | §17, §19 | — |
| Diagrams coloured by code, agent and you, the approach named | §5–§14 | — |
| Each module verifiable alone, so a problem points at one module | §5 (modules), §7 (where a fault shows); every row names its module and check | — |
| Not a tight harness, but simple to trace, review, edit, verify and improve one module at a time | Ten modules, each with a pytest check and a fault sign (§5) | — |
| Enforce in code where it's needed; general wording and implementation | §6; decisions 3, 5, 11, 12 | 1 |
| Old guesses proposed; Posty asks in passing, tucked into replies about other things | Decisions 18, 19 | 1 |
| No data move: this version needs a reset | Decision 17 | 1 |
| Brief: "not useful" per line from its menu, no 👍/👎, what you write becomes a brief instruction | Decision 24; IL-17, IL-23 | 1 |
| Find every gap; one plan and one feature list, nothing duplicated | This file; §4 (every place that changes); rows moved into `CORE_FEATURES.md` §17 (§4.4) | — |
| Consolidator and dashboard, grouped by sender, subject and body | Round 2, steps 11–12 | **2** |

---

## 2. Decisions (2026-12-12)

1. **Nothing is judged again.** A new instruction, a memory edit or feedback affects only mail that arrives afterwards and future runs. Mail already judged stays as it is. No re-judge job, no automatic allowance spent. (A run still *in progress* when its context changes is discarded and queued again, as today; that's not a re-judge, since nothing was saved.)
2. **Tool names:** `read_memory`, `write_memory`, `read_feedback`, matching `read_thread`, `read_recipients`, `read_document`. `recall` stays as the code's name for the ranking function; the model never sees it.
3. **Active needs the person.** `write_memory` replaces `remember`, `save_preference`, `save_what_i_learned` and `record_triage`'s `learned` field. A row is `active` only when code can see the person behind it: (a) their words quoted exactly from this chat, in a chat that read no mail; (b) their approval, in a chat that did; (c) their click (an edit on the Memory page, an answer to Posty, `/remember`). Anything else is `proposed`, whichever agent wrote it. This is today's `save_preference` quote check, made the one rule for facts and instructions alike.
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
17. **This version needs a reset.** No data is moved from the 15 old stores: you tell people, when it's released, to use Settings › Reset NexusAI, which exists, removes everything and starts setup again (`reset_everything` wipes the Home). On a Home that wasn't reset, the old stores are left as they are and nothing reads or writes them; nothing crashes, the agents simply start with no memory.
18. **Old writers go too.** Nothing writes `learned_facts`, `notes.md`, `learned.md`, `memory_proposals`, the prompt files or the old feedback tables any more. Setup's group notes go through `write_memory` from the start: an importance you confirmed in setup is active, a note it guessed is proposed.
19. **Posty asks in passing.** It never interrupts with a question of its own: once a day at most (counted in code), it adds one short question about 1–2 proposed rows to a reply about something else. Code picks the rows and the moment; Posty only words it. *When*: by default its first reply after the morning brief (§18): the rows wait in the table, so the moment can be changed later without touching anything else.
20. **Pages grow from the screens that exist.** The Memory page grows from today's Memory page (`MemoryScreen.tsx`) and takes in the instruction lists now in Back office › Agents (`YourAgents.tsx`, `Preferences.tsx`); the agent page grows from "What it knows" and "What it sees" (`AgentKnows.tsx`, `AgentSees`); Try it reuses `preferences.simulate`. Nothing is added beside an existing screen. The developer-only Prompts tab goes, since the files it edits are no longer read (decision 17).
21. **Starter instructions stay instructions** (2026-12-12, your answer). Onboarding's starter set (`prompts.useStarters`, `starter-*.md`) is written as today, as active Mail instructions with source `setup`: a default the app ships, not something an agent guessed, so it's the one write besides yours that's active. They're on the Memory page like any row, to edit or delete.
22. **Approvals are only for what an agent is waiting on** (2026-12-12, your answer). An agent's question or an action it asks to take blocks work, so it goes to Approvals. A proposed memory row, instruction or fact, blocks nothing: it never shows in Approvals or as a prompt anywhere; only Posty asks about it (decision 19). Proposed rows wait in the table and are listed on the Memory page marked proposed, so a later way to raise them needs no new data. Today's proposed preferences in Approvals go.
23. **Statuses are `proposed`, `active`, `declined`.** `declined` is the word the code and the screens already use (Decline buttons, `memory_proposals`, the Approvals list); a declined row is never asked again.
24. **Brief feedback is per line, and your words are instructions.** A brief line's right-click menu (the matter's menu, the same everywhere) has **Not useful for me**, the old "Dismiss: not for me" renamed; it closes the line and its matter as before and makes one feedback row. The whole-brief 👍/👎 goes, and its comment box takes their place: what you write there is saved at once as an active instruction for the Brief agent.
25. **Every part is a switch** (2026-12-12, your answer). Each push, each memory part and each layer is one named part in the agent file's `context:` (decision 12), built by its own function. Leaving a name out turns it off; putting it back turns it on; nothing is deleted from the code because a measurement said so. Evals turn parts on and off by name (`push_measure.py --without corrections-all`), one at a time or together, so each part is measured alone. The step 3 cases are a start: a harder, wider set (real-looking threads, longer histories, more personas, starred and Gmail-important mail) comes later, and re-measures every switch.

---

## 3. What the code does today (read 2026-12-12)

**Personal context lives in 15 places:** profile, `me.json`, `preferences` (+ versions), memory files (`notes.md`, `confirmed.md`, per-agent, Mail's `learned.md`), `learned_facts` (+ versions, synced from `learned.md`), `mail_feedback`, `brief_feedback`, `brief_artifact_feedback`, agent card instructions, the old Prompts-tab files, `prompts/personal/`, `mail_learning_groups`, Smart folder descriptions, `message_feedback` (read by nothing), `memory_proposals`.

**What already exists and is kept or reused:**
- **The quote check.** `save_preference` saves as active only when its evidence quotes at least 3 of the person's words from this chat (or their answers to its questions); otherwise proposed. In a chat that read mail (`agent_sessions.untrusted`) it asks the person first (`tools.py`). Decision 3 makes this the rule for every write.
- **The prompt store.** Every agent model call goes through `gateway.stream_model` (via `model.py`), which saves every layer and the task message, real and masked, in `model_calls.layers`. Every tool call and its result is saved in `tool_calls` (`ToolLog` in `context.py`). Both have the session, not the turn.
- **Previews with no model call.** `knowledge.preview` and `agent_preview` build the same layers a run would ("What it sees"); `preferences.preview` shows which recent threads an instruction's scope matches.
- **A model preview.** `preferences.simulate` runs the model on up to 100 recent matching threads with a `record_triage` that isn't applied; it spends allowance.
- **What a run must not end without** (`finish.py`, since 2026-12-27; it replaces the "noted" guard, which looked for words in the reply). One small question for each message of the person says what kind of work they want and whether they told something new. A run that ends with nothing set up, or nothing saved, is sent back once, and it may say there's nothing worth saving.
- **Email data beside the message.** The thread and its facts go into the run's user message, not the prompt layers, and aren't saved into the chat (`TaskContent` in `context.py`), so mail never sits with instructions.
- **One builder for run and page,** `knowledge.layers_for`, with a trust label per layer (`TRUST`). But it branches by agent name (`is_mail`, `agent == "daily-prep"`), and `personalization.layer` maps agents to purposes in a fixed dict.
- **`read_feedback`** exists: the last 30 of the person's `interaction_events` for the account, as untrusted text. It's given to Mail (not when judging), Brief and Interview.
- **Runs are turns.** `triage_runs.turn`, `trigger_runs.turn`, `message_feedback.turn`. `interaction_events.run` is filled only for chat ratings.
- **Context hash.** `decision_context_version` hashes instructions, profile and folders; a triage whose hash changed mid-run is discarded and queued again.
- **The three-corrections rule.** Three corrections of the same field for the same sender propose a preference (`propose_from_correction`, on `thread.updated`).
- **Limits.** `remember` stops after 3 calls a run (`MOST_REMEMBERS_PER_RUN`), counted in the tool itself.
- **Failed triage.** A wrong `record_triage` returns its error to the agent, which may try again in the same run; a run that ends with no judgement is tried once more, smaller, if it ran out of room, else the mail is left uncategorized with "Not triaged: …" (`mail_agent.after_turn`). An error while building a prompt fails the run, not the app (`runtime._run`).
- **Reset.** Settings › Reset NexusAI (`ResetHome`, `reset_everything`) wipes the Home and starts setup again.

**Holes:**
- **`remember` saves without the quote check.** In a chat that read no mail, any fact Posty calls `remember` with goes into `notes.md` and is pushed into every run from then on.
- Posty decides whether something is a fact (`remember`) or a rule (`save_preference` with an `applies_to`). A wrong `applies_to` means the Mail agent never sees it, silently.
- Posty is shown every preference, including the Mail agent's.
- A topic preference applies only if its exact word is in the email. A sender preference matches only the thread's *latest* sender, which is the person when they replied last.
- `me.json` reaches only the Mail agent; `learned_facts` reach every agent.
- The agent page ("What it knows") builds with no email, so sender- and topic-scoped rows are missing from it.
- `semantic.similarity` embeds every candidate again on every call.
- Instructions are edited in two places (Back office › Agents and the instructions editor) and proposals reach you in three (Today's Approvals, the Memory page's Suggested memories, "What it knows"); decision 22 leaves one, Posty.
- Dismissing a matter records nothing (`matters.dismiss`).
- The data export (`agent.export`) copies `preferences` and the `memory/` folder only.

**Pushed into every email judgement beyond the thread** (read in `mail_agent.task_for`, `signals.about_thread`, `knowledge.layers_for`; none measured):
- *In the task, beside the email (M2 Inputs):* the sender/subject group's usual importance and its notes, from setup (also copied into `learned.md`, so they may come a second time as guesses); mailbox observations: where you are on the latest incoming message (To, only Cc, or a list/Bcc), "addressed to you alone", "names you or your team" (from `me.json`, else your first name), who wrote last and when, how many messages and how many are yours, this sender's count, read and reply rate (or "new sender"), your corrections for this sender (the latest *incoming* sender), "you starred this", "your mail service marks this important"; who you are (`me.json` names, tags, look-alikes); how the rules handled it; candidate matters; open work when not in a matter; Smart folders (with Promotions and Updates); Exact folders with their descriptions; two samples of how you write, when a reply is possible; your earlier answer, if it asked.
- *In the prompt layers (M5/M6):* your profile (about you); corrections for all senders; the 15 people you write to most; memory files; up to 5 guesses from mail (`learned_facts` inferred, about the email, marked untrusted) and confirmed facts; matching preferences.
- Brief reactions reach the Brief agent twice.

**Writers:** `save_preference` is in the Mail, Brief and Interview agents' tools; Brief's prompt tells it to save wishes itself; Mail's `learned` notes are kept at once; `remember` and `list_memory` are given to every agent (`ALWAYS_SHOWN`), including Routines and Computer. Triage itself is narrow and right: `record_triage`, `search_mail`, `read_thread`, `read_recipients`, `read_document`.

---

## 4. Every place that changes

Found by searching the whole repo (outside `archive/`) for each old table, tool, command, event, hook and string, 2026-12-12. A step in §16 isn't done until every line it owns here is.

### 4.1 Backend

| What | Where | Becomes | Step |
|---|---|---|---|
| `preferences`, `preference_versions` | `personalization.py` (+ 44 files mention "preferences") | New `memory`, `memory_versions`; old tables unread | 5 |
| `learned_facts`, `memory_proposals`, memory files, `learned.md` | `facts.py`, `memory.py`, `knowledge._notes` | Unread, unwritten | 5 |
| `prompts/personal`, `prompts/agents`, `move_prompt_files`, `personal_prompts`, `agent_extra` | `prompts_builder.py`, `personalization.py`, `module._startup` | Removed; card instructions stay | 5 |
| `prompts.useStarters` | `module.py`, `starter-*.md` | Writes `memory` rows, active, source `setup` (decision 21) | 5 |
| Commands `preferences.*` (list, save, history, restore, preview, simulate), `memory.*` (list, save, remove, decide, removeNote, confirmNote, expireNote), `prompts.*` (list, save, history, restore) | `module.py`, `contracts/agent.py` | `memory.list`, `memory.save`, `memory.resolve`, `memory.history`, `memory.restore`, `memory.preview`, `memory.simulate` (Try it); `prompts.*` removed | 5 |
| Events `preferences.changed`, `memory.changed`, `prompts.changed` | emitters in `module.py`, `tools.py`; `invalidates.ts` | One `memory.changed`; `feedback.changed` | 5, 6 |
| `interaction_events` | `personalization.observe` and its 7 callers | Renamed `feedback` + `refs`; callers pass refs and the turn | 6 |
| `mail_feedback`, `brief_feedback`, `brief_artifact_feedback`, `message_feedback` | `feedback.py`, `briefs.py`, `runtime.py` (`message.rate`), `brief.react` | Unread, unwritten; the same actions go to `feedback` | 6 |
| `matters.dismiss` | `module.py`, `matters.py` | Also one feedback row (`dismissed`) | 6 |
| Tools `remember`, `save_preference`, `list_memory`, `save_what_i_learned`, `record_triage.learned` | `tools.py`, `work_tools.py`, `ALWAYS_SHOWN`, `LEAD_SHOWN`, tool sets per agent, `policy.py` entries, `approval_view.py` | `write_memory`, `read_memory`; `read_feedback` widened | 5, 7 |
| `Finish` (was the "noted" guard), `SAVES_MEMORY` | `finish.py`, `context.py` | Names `write_memory` | 5 |
| `knowledge.layers_for`, `prompts_builder.build_layers`, `personalization.layer`, `facts.layer`, `memory.relevant`, `feedback.layer`, `signals.mailbox_layer` | `knowledge.py` and the four callers (`runtime.py`, `mail_agent.py`, `module.py` ×2) | `recall` + one builder from the agent file | 7 |
| `decision_context_version` | `knowledge.py`, `mail_agent.py`, `runtime.py`, `bulk_learning.py` | Hashes `memory` rows instead of `preferences` and prompt files | 7 |
| `model_calls`, `tool_calls` | `gateway.py`, `tools.record_call` | `turn` column; rows pushed and cut in the call's record | 7 |
| `semantic.similarity` | `modules/semantic` | `memory` kind, embedded on save | 7 |
| Setup's group notes | `bulk_learning._persist_group_notes`, `mail_agent.task_for` | `write_memory` (decision 18); the task line goes | 5, 7 |
| Data export | `module.export_agent` | Exports `memory`, `memory_versions`, `feedback` | 5, 6 |

### 4.2 Prompts and guide

| What | Where | Step |
|---|---|---|
| "Saving what you learn" (`remember`, `save_preference`, examples) | `prompts/system.md` | 5 |
| Old tool names | `session.md`, `interview.md`, `mail.md` (`learned`), `mail-review-model.md`, `mail-learned-model.md` | 5 |
| "Reactions to earlier briefs outrank…" | `daily-prep.md` | 6 |
| The when-to-pull and which-wins note | `system.md` | 7 |
| What you see changes (Memory page, brief menu, Posty's asks) | `nexusai-guide`: `SKILL.md`, `instructions-and-memory.md`, `chat.md`, `basics.md`, `tools.md` | each step that changes a screen |

### 4.3 Frontend

| What | Where | Becomes | Step |
|---|---|---|---|
| Hooks `usePreferences`, `useSavePreference`, `usePreferenceHistory`, `useRestorePreference`, `usePreferencePreview`, `useSimulatePreference`, `useMemory`, `useSaveMemory`, `useRemoveMemory`, `useDecideMemory`, `useRemoveNote`, `useConfirmNote`, `useExpireNote`, `usePrompts`, `useSavePrompt`, `usePromptHistory`, `useRestorePrompt`, `useStarterPrompts`, `useReactToBrief` | `ui/client/` | Memory hooks over the new commands; brief comment hook writes a Brief instruction | 5, 6 |
| Today's Approvals: proposed instructions (`proposedPreferences`) | `TodayScreen.tsx` | Removed: suggestions aren't approvals (decision 22) | 5 |
| Chat's saved-instruction line with Undo | `PreferenceLine.tsx` | Over `memory` | 5 |
| Back office › Agents instruction lists | `YourAgents.tsx`, `Preferences.tsx` | Move to the Memory page (decision 20) | 9 |
| Memory page tabs: What it knows, Prompts (developer), Memory, What it sees | `MemoryScreen.tsx`, `AgentKnows.tsx` | Memory page + agent page (decision 20) | 9 |
| Brief 👍/👎 and comment | `TodayScreen.tsx` | 👍/👎 removed, the comment box in their place (decision 24) | 6 |
| Matter menu "Dismiss: not for me" | `en.json` `matters.menu.dismiss` | "Not useful for me" | 6 |
| Generated types | `contracts.generated.ts` (`npm run contracts`) | Regenerated after each contract change | 5, 6, 7 |

### 4.4 Tests, evals and the feature list

| What | Where | Step |
|---|---|---|
| Old tool names and tables | 19 test files in `backend/tests/` and the fake models' scripted calls | 5, 6, 7 |
| Old tool names | 19 files in `backend/evals/` (updated, not run: they spend allowance) | 5, 7 |
| Frontend tests on preferences | `frontend/tests/preference.test.ts`; e2e `quick`, `mail`, `work`, `sidebar`, `zz-chat`, `theme-proof` | 5, 6, 9 |
| Rows moved into `CORE_FEATURES.md` §17, unbuilt and owned by this plan | PM-11 → IL-5 (the know-how) and IL-36 (the plate); PM-12 → IL-31; PM-13 → IL-37; NY-10 → IL-38 | done in this version |
| Rows that stay, since what they describe works today, and are replaced when the IL row's check passes (decision 15) | ST-4 → IL-19 (its check `14-settings.spec.ts` is then removed); PV-3 → IL-9; PM-3 → IL-26 and IL-29 | when the IL row passes |
| Rows that stay, related | NY-6 (suggestions in Needs you: tasks, reminders, folders; memory rows leave it, decision 22), MR-11 (why in a folder), ST-1 (profile, decision 14), FO-6 (mail rule suggestions, not memory) | — |
| Older plans | `PREFERENCES_PLAN.md`, `MEMORY_AND_RULES_PLAN.md` marked superseded by this file; `KNOWN_PROBLEMS.md` rows re-pointed to the new IDs | done in this version |
| Release note | `CHANGELOG.md`: this version needs Settings › Reset NexusAI | at release |

---

## 5. The modules

### Key to every diagram

| Look | Means |
|---|---|
| Blue box | **Code** decides or fetches; the box names the approach (rule, FTS5 keyword, meaning, scoring). No model |
| Green box | **An agent** (a model) decides |
| Amber box | **You** |
| Grey cylinder | A table |
| Dashed box | **[later]** or **[round 2]** |
| Thick border | Has its own zoom below; click it in the viewer |
| `M1`…`M10` | The module (§5) |
| `==>` thick arrow | Code **pushes** into a run |
| `-.->` dashed arrow | The agent **pulls** with a tool, when it decides to |

![The whole picture](diagrams/blueprint-overview.svg)

<details><summary>Diagram source</summary>

```mermaid
%%{init: {"theme": "neutral", "themeVariables": {"fontSize": "13px"}, "flowchart": {"htmlLabels": true, "nodeSpacing": 28, "rankSpacing": 34, "padding": 10}}}%%
flowchart TD
  YOU["<b>You</b><br/>chat · /remember · accept · dismiss · re-mark ·<br/>react · answer Posty"]:::you
  NEW[New mail]:::code --> RULES["<b>M1 Rules</b> · code<br/>header rules · Exact folders · Hide from AI"]:::code
  RULES --> INP["<b>M2 Inputs</b> · code · zoom<br/>the thread · candidate matters · the plate"]:::codez
  AF["Agent file · its frontmatter<br/>tools · context · memory"]:::code
  MEM[("<b>memory</b>")]:::store
  FB[("<b>feedback</b>")]:::store
  MEM --> RECALL["<b>M5 Recall</b> · code · zoom<br/>scope · keyword + meaning by rank"]:::codez
  AF --> RECALL
  AF --> CTX
  RECALL --> CTX["<b>M6 Context</b> · code<br/>builds the prompt and records it:<br/>layers + rows pushed, pulled, cut, per turn"]:::code
  INP --> CTX
  CTX == pushes ==> MA["<b>M7 Mail agent</b> · zoom<br/>judges each email"]:::agentz
  CTX == pushes ==> BA["<b>M8 Brief agent</b> · zoom<br/>picks and writes Today"]:::agentz
  CTX == pushes ==> POSTY["<b>M9 Posty</b> · zoom<br/>talks · writes what you said · asks"]:::agentz
  CTX == pushes ==> OTH["Other agents<br/>Interview · Routines · Scheduled · Computer"]:::agent
  MA -. read_memory .-> RECALL
  MA --> CHECK["Checks and saves · code<br/>folder exists · matter on the list · one transaction"]:::code
  CHECK --> INP
  BA --> TODAY[Today]:::code
  YOU --> POSTY
  POSTY -- write_memory --> WM["<b>M3 Memory</b> · code<br/>active only with you behind it"]:::code
  MA -- write_memory --> WM
  BA -- write_memory --> WM
  YOU -- "clicks, answers" --> WM
  WM --> MEM
  YOU -- "actions" --> FBC["<b>M4 Feedback</b> · code<br/>one row per action, with its turn"]:::code
  POSTY -- "your words, quoted" --> FBC
  FBC --> FB
  FB -.-> CONS["<b>M10 Consolidator</b> · round 2 · zoom<br/>code groups · agent words a proposal"]:::later
  CONS -.-> WM
  POSTY -- "asks about 1–2 proposed rows" --> YOU
  click MA "#mail"
  click INP "#matters"
  click BA "#brief"
  click POSTY "#posty"
  click CONS "#learning"
  click RECALL "#memory"
  classDef code fill:#e8f0fe,stroke:#1a56db,color:#0b2a6b,text-align:left
  classDef codez fill:#e8f0fe,stroke:#1a56db,stroke-width:3px,color:#0b2a6b,text-align:left
  classDef agent fill:#e6f4ea,stroke:#137333,color:#0b3d1c,text-align:left
  classDef agentz fill:#e6f4ea,stroke:#137333,stroke-width:3px,color:#0b3d1c,text-align:left
  classDef you fill:#fef3e0,stroke:#b06000,color:#5a3200,text-align:left
  classDef store fill:#f1f3f4,stroke:#5f6368,color:#202124,text-align:left
  classDef later fill:#fff,stroke:#c58a00,stroke-width:2px,stroke-dasharray:6 4,color:#777,text-align:left
```

</details>

To click through, open `docs/diagrams/blueprint.html`. After editing any diagram source here, rebuild with `node scripts/blueprint-diagrams.mjs` (needs internet: Mermaid loads from a CDN).

Each module has one job, one contract, one check. A module is changed and re-checked alone; its neighbours see only its contract. Its check is one pytest file, `backend/tests/test_il_<module>.py`, that fails when that module is at fault and no other.

| Module | Who | Job | In → out | Rows | Its check (`test_il_…`) | A fault here looks like |
|---|---|---|---|---|---|---|
| **M1 Rules** [have] | Code | Keep machine mail from any model | email → filed, or passed on | §7 rows | Section 7's checks | Machine mail judged by a model |
| **M2 Inputs** [have] | Code | Prepare what a run is about: the thread, candidate matters, the plate | trigger → input text and lists | IL-21, IL-36 | `inputs`: fixed emails → their candidate matters; a fixed day → its plate | The candidate list or the plate didn't hold the right item |
| **M3 Memory** | Code | Keep rows and their versions; decide status by who's behind a write; resolve proposals | `write_memory(text, kind, scope, evidence)`, `resolve(row, answer)` → row | IL-10, IL-11, IL-13, IL-15, IL-19, IL-25, IL-34 | `memory`: active only with you behind it; one resolve; old stores unread on a Home that has them; a change touches no judged mail | A row is missing, has the wrong status, or the wrong scope on the Memory page |
| **M4 Feedback** | Code | One row for each thing you did, with the turn that decided it | your action → row with old, new, refs, turn | IL-14, IL-17, IL-23, IL-26 | `feedback`: each action → exactly one row with its turn; reading → none; no agent tool writes one without your quoted words | Your correction isn't in Activity, or has no run |
| **M5 Recall** | Code | Pick the rows for a run and for `read_memory`; in round 2, credit per row | (agent file, input) → rows, each with what it matched, and rows cut by the limit | IL-16, IL-18, IL-22, IL-28, IL-31 | `recall`: retrieval score on the hand-made set; proposed rows never pushed; same input → same rows | The right row isn't in "What it was fed", or is listed as cut |
| **M6 Context** | Code | Build the prompt from the agent file and record exactly what was sent | agent file + rows + input → layers, stored per turn with the rows | IL-1, IL-2, IL-3, IL-4, IL-5, IL-6, IL-7, IL-8, IL-9, IL-33, IL-35 | `context`: snapshot per agent; the builder names no agent; recorded rows = rows in the layers | The row was recalled but isn't in its place in the prompt |
| **M7 Mail agent** | Agent | Judge one email | prompt → one `record_triage` | IL-20, IL-24, IL-32 | Fake model: output checked and saved; reader test. Real model: the measurement set, only with your OK | The right rows were in the prompt and the judgement is still wrong |
| **M8 Brief agent** | Agent | Pick and write Today | plate + prompt → `update_brief` | IL-32, IL-36, IL-38 | Fake model: lines cite a plate item; reader test | The plate had it, and the brief left it out or put it in wrongly |
| **M9 Posty** | Agent | Talk, propose what you said, ask about proposals | chat → tools, `write_memory` | IL-12, IL-27, IL-30 | Trace tests: chat → row → prompt → page | What you said was proposed with the wrong kind or scope, or not at all |
| **M10 Consolidator** [round 2] | Code groups, agent words | Turn repeated feedback into proposed rows | feedback → proposed rows with evidence | IL-29 | Fixture feedback → one proposal with evidence | The same correction keeps coming and nothing is proposed |

**Pages are views, not modules.** The agent page reads M6, the Memory page M3, Activity and Why M6, the dashboard M10. A page that differs from what it reads is a page bug, found by that row's Playwright test.

**Other agents** (Interview, Routines, Scheduled, Computer) aren't modules of the layer: they're fed by M5 and M6 through their own files (§10) and checked by their snapshot.

Every row's check is one Playwright test named by its ID in `frontend/e2e/core/17-intelligence.spec.ts`, on the fake model. A row with no screen yet is checked through the API the pages use, so the pages and the checks read the same thing.

---

## 6. What code enforces

The harness is loose where the model is judging and strict where a mistake would spread: who makes a row active, what reaches a run, and how much a run may do. Each rule is enforced in one place and has one check. A rule that's only in a prompt is advice.

| Rule | Enforced in | Check |
|---|---|---|
| A row is active only with you behind it: your words quoted exactly in a chat that read no mail, your approval in one that did, or your click | M3, `write_memory` (today's `save_preference` quote check, for every kind) | `test_il_memory`: same call quoted / not quoted / in a chat that read mail / from the Mail agent → active / proposed / asks / proposed |
| Posty is the only one that asks about a proposal, and every way of deciding one (Posty's question, an edit on the Memory page) goes through one `resolve(row, answer)`; nothing proposed reaches Approvals | M3 | `test_il_memory`: each path → the same status and one feedback row; Approvals has no memory rows |
| Proposed rows are never pushed; `read_memory` returns them only when asked for `status: proposed`, wrapped as untrusted | M5 | `test_il_recall`: a matching proposed row isn't in the prompt; asked for, it comes back wrapped |
| A run reads only the scopes its agent file lists | M5 | `test_il_recall`: a row scoped to Mail isn't in Brief's prompt |
| Which instruction wins: the narrower scope, then the newer; the header says so | M6, the order rows are written in | `test_il_context`: two disagreeing rows come out in that order with the rule above them |
| The builder names no agent: what differs between agents is in their files | M6 | `test_il_context` fails if `knowledge.py` or `prompts_builder.py` names an agent |
| What was sent is what's recorded | M6, one write per call in the gateway | `test_il_context`: the run's row ids equal the rows in its stored layers |
| Feedback comes only from the app, or from Posty with your words quoted | M4 | `test_il_feedback`: no agent tool writes a row without a quote |
| Reading, opening or approving makes no feedback | M4 | `test_il_feedback` |
| Per-run limits: `read_memory` 2 when judging, `write_memory` 3 a run, Posty's questions once a day | One table of limits in `tools.py`, checked in one place; over it the tool returns "limit" | `test_il_memory`, `test_il_recall`: the call past the limit is refused with its reason |
| Every output field has a reader | M7, M8 reader test | IL-32 |
| A change applies from the next run; judged mail isn't touched | M3 (no job runs on a change) | IL-15 |

---

## 7. Where a fault shows: trace it to one module

Go down the list; the first "no" is the module to fix. Each step is something you can open in the app (or, before the pages exist, through their API).

**"An agent ignored what I told it"**

| # | Look at | If not | Fix in |
|---|---|---|---|
| 1 | Posty's run ("What it was fed" on its answer): it called `write_memory` with your words, the right kind and scope | Posty misread you | M9 Posty |
| 2 | Memory page: the row is there, active, with the scope Posty gave | The write was stored wrongly | M3 Memory |
| 3 | "What it was fed" for the agent's run: the row is listed as pushed | Not matched → M5 ranking; listed as cut → the push limit in the agent file; scope not read by this agent → its file's `memory:` | M5 Recall, or the agent file |
| 4 | The prompt: the row is in its place, under the rule for which wins | Builder dropped or misplaced it | M6 Context |
| 5 | It was there and the agent still ignored it | The agent's prompt or know-how wording, or the model | M7 / M8 / M9: add the email to the measurement set, change the agent file, re-check |

**"It acts on something I never said"**

| # | Look at | If not | Fix in |
|---|---|---|---|
| 1 | The row behind it (Why links it): its source and evidence | Active with no quote, click or approval behind it | M3 Memory (the status rule) |
| 2 | You accepted it from a proposal | Change or decline it on the Memory page; if the proposal was poor, the agent that proposed it | M7 / M8 / M9 / M10 |
| 3 | No row: it came from the email or the agent's own reading | The agent's wording or the model | M7 / M8 / M9 |

**"It judged a sender wrongly and nothing I said is about it"**

| # | Look at | If not | Fix in |
|---|---|---|---|
| 1 | Rules: it should never have reached a model | — | M1 Rules |
| 2 | The input: the right matter was among the candidates | — | M2 Inputs |
| 3 | "What it was fed": the fact that would have helped is listed | Add the case to the retrieval set; improve ranking | M5 Recall |
| 4 | It was there | Agent wording or model | M7 Mail agent |

**"My correction or reaction didn't count"**

| # | Look at | If not | Fix in |
|---|---|---|---|
| 1 | Activity shows a feedback row with its run | The app didn't record it, or found the wrong turn | M4 Feedback |
| 2 | (Round 2) the dashboard groups it and a proposal followed | Grouping or wording | M10 Consolidator |

**"The brief is wrong"**

| # | Look at | If not | Fix in |
|---|---|---|---|
| 1 | The plate (agent page, Brief) holds the item | The item's judgement, or the plate | M7 Mail agent, or M2 Inputs |
| 2 | Your brief instructions are in "What it was fed" | | M5 / M6 |
| 3 | Both there | Brief agent wording or model | M8 Brief agent |

**"Posty asked me the same thing twice"**: the row's status and its last answer on the Memory page. Still proposed after you answered → M3 `resolve`; declined but asked again → M9's picker.

**"It's slow"**: the run record keeps recall's time and whether meaning timed out. Recall over its time → M5 (the embedder, the index); otherwise the model.

---

## 8. M3 Memory (IL-25, IL-10, IL-11, IL-13, IL-15, IL-19, IL-27, IL-34)

What's believed or asked. A new table **[new]**; `preferences` and the other old stores stop being read (decisions 4, 17).

| Column | Holds |
|---|---|
| `id`, `version` | Which row, which edit; every edit is a new version, with Undo |
| `kind` | `instruction` (how to act) · `fact` (about your world) |
| `text` | Free text, in your words where they are yours; a topic lives here |
| `source` | you · Posty · Mail agent · Brief agent · another agent · consolidator · setup |
| `status` | `proposed` · `active` · `declined` (decision 23) |
| `scope` | agent (an agent id, or all) · account · who (one or more addresses or room handles): **exact matches only** |
| `evidence` | Your quoted words, the feedback rows and emails it came from; their count is its strength |
| `expires_at` | "in Priority for 20 days" ends by itself; past it, the row isn't used |

`about` isn't a kind: who you are stays in Settings (profile, `me.json`, Smart folders), which code reads, and recall renders it as the `about` part (decision 14).

Meaning search uses the semantic index's `memory` kind, embedded once when a row is saved **[new]**.

**`write_memory(text, kind, scope, evidence)`**, the one write tool. Code sets the status:

| What's behind the write | Status |
|---|---|
| Your words, quoted exactly in `evidence`, in a chat that read no mail | `active` |
| Your words, in a chat that read mail | Asks you first (Save / Change); saved → `active` |
| `/remember` (your message is the evidence) | `active` |
| No quote: something Posty inferred, or any write from Mail, Brief, another agent or the consolidator | `proposed` |
| You, on the Memory page | `active` |

**`resolve(row, answer)`**, the one way a proposal is decided, from Posty's questions (decision 22); editing a proposed row on the Memory page is the same as Not quite:

| Answer | Result |
|---|---|
| Yes | `active`, kind as proposed |
| Yes, as a rule | `active` `instruction` |
| Not quite | You edit the text; saved → `active` |
| No | `declined`, never asked again |

Each answer is also one feedback row (`answered`).

Rules:
- **Your words beat guesses.** Only rows with you behind them are `active`.
- **Proposed rows are never pushed** and a proposed instruction never applies.
- **A change applies from the next run.** Mail already judged stays as it is.
- A declined row is never asked again; the consolidator may word it differently once.
- The same text again (any wording, `textmatch.same`) adds evidence to the row instead of a new row. Written again with no evidence and nothing changed, nothing is saved: no version, no event (2026-12-23; setup used to save all its notes again each time mail came in). The same words quoted again still count, since they were said again, and so does the person's own say-so, which makes the row theirs.

**Old stores: nothing is moved** (decision 17). This version needs a reset (Settings › Reset NexusAI). On a Home that wasn't reset they're left as they are; nothing reads or writes them:

`preferences` (+ versions), `learned_facts` (+ versions), `memory/user/*` (`notes.md`, `confirmed.md`, accepted proposals), `memory/agents/*`, Mail's `learned.md`, `memory_proposals`, `prompts/personal/*` and `prompts/agents/*` (and `move_prompt_files`, which moved them); onboarding's starter instructions become Mail know-how (decision 21).

**Stay where they are:** agent card instructions (a card you made: they're part of that agent, like its file); profile, `me.json` and Smart folder descriptions (settings code reads, decision 14); setup's `mail_learning_groups` (its notes are also written as memory rows, decision 18).

Agent files (`agents/<id>.md`) and know-how packs stay files with `prompt_versions`: they're the agent, not memory about you.

---

## 9. M4 Feedback (IL-26, IL-14, IL-17, IL-23)

What you did. `interaction_events` renamed, since it already has actor, action, target, old and new value, run and `undo_of`, plus a `refs` column **[change]**. Append-only. Feedback is the rows whose actor is you; rows an agent wrote stay in the same table for Activity and are never read as feedback.

| Column | Holds |
|---|---|
| `action` | accepted · dismissed · re-marked · moved · replied · edited · reacted · answered |
| `target` | brief line, matter, email, task, chat answer, memory row |
| `old`, `new` | importance high → normal |
| `refs` | email, matter, sender, subject **[new column]** |
| `run` | the turn that last decided the target (for an email, its latest `triage_runs.turn`; for a brief line, the brief's turn; for a chat answer, its turn); the memory rows it used are in that run's record |
| `origin` | the app (your click) · Posty (your words in chat, quoted) |

**Old feedback tables stop being read and written** (decision 17): `mail_feedback`, `brief_feedback`, `brief_artifact_feedback`, `message_feedback`. The app writes the same actions to `feedback` instead.

- **Agents don't write feedback.** The app writes it from your actions; Posty may record what you *say* about a result only with your words quoted, checked like `write_memory`.
- **Nothing from silence.** Opening, reading or approving a tool makes no row.
- Past cases (input, wrong, right, rows used) are a query over this table, not a table.

---

## 10. M5 Recall and M6 Context (IL-1, IL-5, IL-7, IL-18, IL-22, IL-28, IL-31, IL-33, IL-35)

![Push and pull](diagrams/blueprint-memory-zoom.svg)

<details><summary>Diagram source</summary>

```mermaid
%%{init: {"theme": "neutral", "themeVariables": {"fontSize": "13px"}, "flowchart": {"htmlLabels": true, "nodeSpacing": 26, "rankSpacing": 30, "padding": 8}}}%%
flowchart TD
  AF["<b>Agent file</b><br/>context: the parts in order ·<br/>memory: scopes read, push limits"]:::code
  IN["<b>M2 Inputs</b> · code<br/>subject · sender · first few hundred chars of the new words,<br/>or the chat message"]:::code
  S0["<b>Scope</b> · code<br/>scopes the file lists · account · who, exact ·<br/>active rows only, never proposed"]:::code
  A["<b>Always</b> · code<br/>active instructions in scope, up to the file's limit;<br/>over it, cut and listed, and a warning on the agent page"]:::code
  K["<b>Keyword</b> · code<br/>FTS5 BM25 on memory text"]:::code
  V["<b>Meaning</b> · code<br/>semantic index, memory kind;<br/>keyword alone if not ready in time"]:::code
  F["<b>Merge by rank</b> · code<br/>top facts, within the file's budget"]:::code
  L["Links · weight · learn from use (credit per row)<br/>each kept only if the retrieval score rises"]:::later
  B["<b>M6 Context</b> · code<br/>the file's parts in order · about · pushed rows with a header ·<br/>the input last · Output"]:::code
  AG[The agent]:::agent
  P["<b>read_memory</b> · code<br/>the same ranker, plus id · kind · status · since · until · page"]:::code
  RF["<b>read_feedback</b> · code<br/>target · sender · matter · since · until · page"]:::code
  MEM[(memory)]:::store
  FB[(feedback)]:::store
  RR[("<b>Run record</b> · per turn, tables we have<br/>model_calls: layers and task as sent, rows pushed and cut ·<br/>tool_calls: read_memory results, rows pulled")]:::store
  AF --> S0
  AF --> B
  IN --> S0
  S0 --> A --> B
  S0 --> K --> F
  S0 --> V --> F
  F --> B
  F -.- L
  B == pushes ==> AG
  AG -. "limit counted in code" .-> P --> MEM
  AG -.-> RF --> FB
  B --> RR
  P --> RR
  classDef code fill:#e8f0fe,stroke:#1a56db,color:#0b2a6b,text-align:left
  classDef agent fill:#e6f4ea,stroke:#137333,color:#0b3d1c,text-align:left
  classDef store fill:#f1f3f4,stroke:#5f6368,color:#202124,text-align:left
  classDef later fill:#fff,stroke:#c58a00,stroke-width:2px,stroke-dasharray:6 4,color:#777,text-align:left
```

</details>

**Each agent file declares what it gets** **[change]**, beside its `tools:`:

```yaml
nexusai:
  context: [system, who-you-are, role, know-how/corp, about, instructions, facts, corrections, input, output]
  memory:
    reads: [mail, all]        # scopes; Posty has [*]
    instructions: 12          # pushed always, up to this many
    facts_chars: 2000         # ranked facts, up to this size
```

The builder reads only this; `knowledge.layers_for` loses its `is_mail` and `daily-prep` branches and `personalization.layer`'s purpose map. The Interview agent reads `[mail, all]`, Routines and Scheduled what Posty reads, Computer `[all]`. A new agent gets memory by writing these lines.

- **One function, `recall(agent, input)`**, serves the run, `read_memory` and the agent page, so the page shows exactly what a run gets.
- **Instructions are always pushed**, up to the file's limit (default 2, §18). Ranking only fills the rest. A row over the limit is recorded as **cut**, so "not matched" and "no room" are told apart.
- **Which wins** (IL-35): rows are written narrowest scope first (who, then agent, then all), newest first within a scope, and the header says "if two disagree, the earlier one wins".
- **The header the agent reads:** "Pushed: 3 instructions, 4 facts (matched on sender Meera, RRC). These came from a simple search; more exists: read_memory." The when-to-pull note is once in `system.md`: pull when the sender, project or person seems familiar and nothing pushed is about them, when unsure of importance or a reply, or when the person refers to something earlier.
- **One builder, stable parts first,** the input last, same text for the same rows.
- **The run record is what's already stored** **[change]**: `model_calls.layers` already keeps every layer and the task as sent, and `tool_calls` every tool call with its result. Both get a `turn` column. The call's record also lists the rows pushed and cut (id, version) and recall's time; `read_memory` returns row ids, so pulled rows are already in `tool_calls`. No new table. Why, What it was fed, Try it and Activity read this. The context hash (`decision_context_version`) reads `memory` instead of `preferences`, so a run whose rows changed mid-run is still queued again.
- **Fast enough for chat:** rows embedded once on save; a run embeds only its input; keyword alone on timeout; the embedder loads at start-up **[change: today every call re-embeds every candidate]**.
- **Short-term memory isn't a store:** it's the run's own context (`context.py`) plus recent feedback (`read_feedback since`).
- **The retrieval score** (IL-18): for each case in the hand-made set, did the expected rows come up in the top 5? No model. It grows by one case each time §7 traces a fault to M5.
- **Credit per row** [round 2] (IL-16): corrected runs counted per ranked row from the run records; a row behind repeated corrections is flagged; the same counts feed "learn from use".

**Tools:**

| Tool | Who | Does |
|---|---|---|
| `read_memory` | Every agent, within its file's scopes | Recall's ranker, by query, id, kind, status or time; paged; proposed rows only when asked, wrapped as untrusted **[change: replaces `list_memory`]** |
| `write_memory` | Every agent | §8; status set by code **[change: replaces `remember`, `save_preference`, `save_what_i_learned` and `record_triage`'s `learned`]** |
| `read_feedback` | Posty, Brief, Interview | Over the feedback table, by target, sender, matter and time **[have, widened: today the last 30 rows]**. The Mail agent gets this sender's corrections pushed instead, until the measurement says otherwise |
| `/remember` in chat | You | Saves your message with `write_memory`, `active` **[have; tool name changes]** |

**Pushed into email judgements today, and what happens to each** (read 2026-12-12 in `task_for`, `about_thread`, `layers_for`; §3 has the full list; decided by the measurement, step 3, unless marked):

| Pushed today | Until measured |
|---|---|
| Your names and teams, how the rules handled it, open work, Smart folders, Exact folders, candidate matters | Kept: output fields need them |
| This sender's corrections, this sender's line (count, read, reply rate) | Kept |
| Where you are on it (To, Cc, list), who wrote last, message counts | Kept: they're the direct-involvement rule's facts |
| Corrections for all senders, the top-contacts list | Measured; removed if they don't help |
| Labels: "addressed to you alone", "names you", "you starred this", Gmail important | Measured |
| Two samples of how you write | Measured; if they only help drafts, they move to the draft step |
| The group's usual importance and notes, from setup | Decided (decision 18): setup writes them as memory rows (confirmed importance → active and pushed by recall; guessed notes → proposed, not pushed until you confirm). The task line goes |
| Up to 5 guesses from mail (`learned_facts` inferred) | Gone (decisions 17, 18): the Mail agent's notes are proposed rows, not pushed until you confirm |

**Measured 2026-12-12 (step 3, with your OK).** `evals/push_measure.py` on GPT-5.6 Luna at Medium: 20 cases (16 corporate, 4 from the B5G persona chosen because its corrections or top contacts are about their senders), each judged twice with today's context and twice with the core only. 80 calls, 366,116 tokens in and 31,153 out; the plan reported 0% of either window used. Result in `evals/results/2026-12-12-1742-push-measure.json`.

| Push | With it | Core only | Decision |
|---|---|---|---|
| Corrections for all senders (core keeps this sender's) | 36/40 | 36/40 | Off in the Mail agent's `context:` (a switch, decision 25) |
| Top-contacts list | (same runs) | (same runs) | Off in the Mail agent's `context:` (a switch, decision 25) |
| "Addressed to you alone", "names you" | (same runs) | (same runs) | Off in the Mail agent's `context:` (a switch); the agent reads To, Cc and the text |
| Two samples of how you write | (same runs) | (same runs) | Off for judging, on for the draft step (a switch in each) |
| "You starred this", "marks this important" | not measured: no data in the cases | | On until the harder set measures them |
| Shared know-how (`prompts/knowledge/corp.md`, IL-5), measured 2026-12-13 after step 7 | 36/40 | 36/40 | On: no harm on these cases; they hold little tool or list noise, so the harder set should measure it (`results/2026-12-12-2013-push-measure.json`) |

The four misses are the same with and without the pushes: it notified on two HR mails that shouldn't (the hidden-deadline digest, the self-appraisal), which is the Mail agent's wording (M7), not context. The answers that differed between runs (a PLM build mail, the phishing look-alike, the lunch poll, an HQ directive) differed both ways, within the noise of two runs. All pushes were measured together, so one that helps a case these 20 don't cover could be missed; each is a switch, so the harder set (decision 25) measures them one at a time, and a traced wrong answer (§7) can turn one back on with one line.

---

## 11. M7 The Mail agent: one email arrives (IL-20, IL-21, IL-24, IL-32, IL-37)

![One email arrives](diagrams/blueprint-input-flow.svg)

<details><summary>Diagram source</summary>

```mermaid
%%{init: {"theme": "neutral", "themeVariables": {"fontSize": "13px"}, "flowchart": {"htmlLabels": true, "nodeSpacing": 26, "rankSpacing": 30, "padding": 8}}}%%
flowchart TD
  A[New email synced]:::code --> B
  subgraph R[M1 · Rules · code]
    B["Header rules · Exact folder ·<br/>Hide from AI?"]:::code
    B1[Filed by rule, or kept from the AI]:::code
  end
  subgraph P[Code prepares]
    D["<b>M2 Inputs</b> · code · zoom<br/>the thread · candidate matters, scored"]:::codez
    E["<b>M5 Recall → M6 Context</b> · code<br/>the file's parts · pushed rows · the thread last"]:::codez
  end
  subgraph M[M7 · Mail agent]
    F["<b>Judges</b> · agent · zoom<br/>may pull: read_memory · search_mail ·<br/>read_thread · read_recipients · read_document"]:::agentz
  end
  subgraph S[Code checks and saves]
    G{"Checks · code<br/>folder exists · matter on the list · dates real"}:::code
    H["One transaction · code<br/>judgement + matter + tasks + proposed rows"]:::code
    RT["Error back to the agent · code<br/>it may try again in the same run [have]"]:::code
    X["Not saved · code<br/>out of room: once more, smaller;<br/>else uncategorized, 'Not triaged: …' [have]"]:::code
  end
  subgraph O[What follows]
    I1[Proposed rows: found by read_memory and Posty's questions]:::code
    J1[Waiting on you → Needs you · reply owed · draft]:::code
    L[Matter changed → Brief agent batch, IL-38]:::code
    Z[Lists update by event]:::code
  end
  B -- yes --> B1 --> Z
  B -- no --> D --> E --> F --> G
  G -- ok --> H
  G -- "wrong record_triage" --> RT --> F
  F -- "run ends, no judgement" --> X
  H --> I1
  H --> J1
  H --> L
  H --> Z
  classDef code fill:#e8f0fe,stroke:#1a56db,color:#0b2a6b,text-align:left
  classDef codez fill:#e8f0fe,stroke:#1a56db,stroke-width:3px,color:#0b2a6b,text-align:left
  classDef agentz fill:#e6f4ea,stroke:#137333,stroke-width:3px,color:#0b3d1c,text-align:left
```

</details>

**Who decides what:** M1 Rules take machine mail away first. The Mail agent judges every email that reaches it: importance, status, next action, folder, matter, Priority and a reason, reading To, Cc and the text. **Direct involvement** is the rule in its know-how: mail where you're addressed (To, or named in the new words) or that answers your thread. Cc with someone else addressed, plain forwards and tool mail stay low unless your instructions say otherwise. **Corporate noise** (PLM, Swarm, GitHub/Gerrit, Jira, CI, newsletters, lists, all-hands) is one shared know-how file, `prompts/knowledge/corp.md`, read by Mail and Brief (IL-5).

**Replies owed and drafts:** the Mail agent sets `next_action = reply` from what it reads; for one clearly needed today it drafts a reply that waits in Drafts, nothing sent (a `draft` instruction turns this off or on per sender). Unsent at the next morning brief (default 1, §18), it shows under **Replies owed** in Needs you (IL-37), oldest first, draft one click away (NY-4), and clears when you reply (NY-5). Your own question with no answer becomes `waiting_on_others` with a follow-up date [have] and shows under **To chase** when due. Everything follows Allow / Ask / Off and YOLO.

### Zoom: M2 Inputs, candidate matters [have]

![Candidate matters, as built](diagrams/blueprint-matters-zoom.svg)

<details><summary>Diagram source</summary>

```mermaid
%%{init: {"theme": "neutral", "themeVariables": {"fontSize": "13px"}, "flowchart": {"htmlLabels": true, "nodeSpacing": 26, "rankSpacing": 30, "padding": 8}}}%%
flowchart TD
  Z1{"Needs something? · code<br/>waiting on you or others, high,<br/>or a task you kept · not hidden from AI"}:::code
  Z0[No matter: stays a conversation]:::code
  Z2{Already in a matter? · code}:::code
  Z3[Adds mail or sent to its timeline · code]:::code
  Z4["Facts from each conversation · code<br/>ids in subject + first 600 chars of new words ·<br/>senders · people · subjects"]:::code
  Z5["Scores open matters, last 30 days · code<br/>shared id +5 · same sender and subject +4 ·<br/>2+ same people +2 · same sender alone: AI only"]:::code
  Z6[Top 3 shown to the Mail agent, each with why]:::code
  Z8{"AI picked one? · agent<br/>code checks it's on the list"}:::agent
  Z9{"Code sure? · code<br/>5+ and the next clearly behind"}:::code
  Z10["New matter · code<br/>an alike one linked as related, never merged"]:::code
  Z11[("matter_threads: how · why · when<br/>matter_events · Undo")]:::store
  Z1 -- no --> Z0
  Z1 -- yes --> Z2
  Z2 -- yes --> Z3
  Z2 -- no --> Z4 --> Z5 --> Z6 --> Z8
  Z8 -- yes --> Z11
  Z8 -- no --> Z9
  Z9 -- yes --> Z11
  Z9 -- no --> Z10 --> Z11
  classDef code fill:#e8f0fe,stroke:#1a56db,color:#0b2a6b,text-align:left
  classDef agent fill:#e6f4ea,stroke:#137333,color:#0b3d1c,text-align:left
  classDef store fill:#f1f3f4,stroke:#5f6368,color:#202124,text-align:left
```

</details>

Ids come from the subject and the first 600 characters of each message's new words: a capitalised prefix with 3+ digits (ECO-1104, MODEM_NR_4519) or any number of 4+ digits (88213), years left out. (`matters.link`)

### Zoom: the Mail agent's answer

![The Mail agent](diagrams/blueprint-mail-agent-zoom.svg)

<details><summary>Diagram source</summary>

```mermaid
%%{init: {"theme": "neutral", "themeVariables": {"fontSize": "13px"}, "flowchart": {"htmlLabels": true, "nodeSpacing": 26, "rankSpacing": 30, "padding": 8}}}%%
flowchart TD
  IN["<b>Pushed</b> · M6 · code<br/>mail.md role · know-how · pushed rows ·<br/>candidate matters · the conversation in untrusted tags"]:::code
  LOOK["<b>May pull first</b> · agent<br/>read_memory · search_mail · read_thread ·<br/>read_recipients · read_document"]:::agent
  CALL["<b>Ends with one record_triage call</b> · agent"]:::agent
  OUT["<b>Typed result</b>, each field names its reader<br/>what it is · what it wants · how much it matters ·<br/>where it goes · work it makes · evidence"]:::code
  PM["write_memory · agent → always proposed"]:::agent
  IN --> LOOK --> CALL --> OUT
  LOOK --> PM
  classDef code fill:#e8f0fe,stroke:#1a56db,color:#0b2a6b,text-align:left
  classDef agent fill:#e6f4ea,stroke:#137333,color:#0b3d1c,text-align:left
```

</details>

`record_triage` (`_RecordTriage` in `modules/agent/tools.py`), with who reads each field. **The reader test (IL-32) fails on a field with no reader.**

| Group | Field | Values | Read by |
|---|---|---|---|
| What it is | `summary` | text | Mail list, Why |
| | `facts` | list of text | Thread view (to check) |
| | `smart_folders` | at most one existing folder | Filing |
| What it wants | `status` | `waiting_on_you` · `waiting_on_others` · `resolved` · `fyi` | Needs you, plate, To chase |
| | `next_action` | `reply` · `do` · `decide` · `read` · `none` | Needs you, replies owed |
| | `follow_up_on` | date or null | To chase |
| | `deadlines` | list of `{what, due}` | Tasks (to check) |
| | `suggested_action` | text or null | Thread view (to check) |
| | `question` | text or null | Posty asks |
| How much it matters | `importance` | `low` · `normal` · `high` | Lists, plate |
| | `notify` | bool or null | Notifications |
| | `reason` | text | Why, plate |
| | `confidence` | `high` · `medium` · `low` | Review (to check) |
| | `review_reason` | text or null | Review (to check) |
| Where it goes | `matter` | listed number or null | Matters |
| | `in_priority` + `priority_reason` **[new, IL-24]** | bool, text | Priority, hover |
| Work it makes | `tasks`, `reminders`, `finished`, `draft` | | Tasks, reminders, Drafts |
| Evidence | `source_messages` | ids it read | Why, checks |

Removed (IL-20): `category` (older duplicate of `smart_folders`), `learned` (now `write_memory`). Moved: `groups` (learning runs only) to its own setup tool. A "(to check)" field is removed if the reader test finds no reader. IL-20's intent fields (`kind`, `ask`, `asked_by`) are added only where a reader exists and they don't repeat a field above.

---

## 12. M8 The brief (IL-17, IL-23, IL-36, IL-38)

![The brief](diagrams/blueprint-brief-flow.svg)

<details><summary>Diagram source</summary>

```mermaid
%%{init: {"theme": "neutral", "themeVariables": {"fontSize": "13px"}, "flowchart": {"htmlLabels": true, "nodeSpacing": 26, "rankSpacing": 30, "padding": 8}}}%%
flowchart LR
  M[Morning schedule]:::code --> P["<b>M2 Inputs: the plate</b> · code<br/>open matters + open work ·<br/>judged mail of the last day with reasons and Priority"]:::code
  E[Matters changed in the day]:::code --> Q["Batch · code<br/>wait for quiet, at most every N minutes"]:::code
  Q --> P
  P --> BLD["M5 Recall → M6 Context · code<br/>the file's parts · brief instructions · about you · the plate"]:::code
  BLD == pushes ==> B["<b>M8 Brief agent</b> · agent<br/>picks and writes"]:::agent
  B -. "read_memory · read_feedback" .-> MEM[(memory · feedback)]:::store
  B --> C{"Checks · code<br/>each line cites a plate item"}:::code
  C --> T["Today · lead · new · still open"]:::code
  T --> R["You, per line: right-click › Not useful for me<br/>(the matter menu's Dismiss, renamed) ·<br/>or write what you want from the brief"]:::you
  R --> F[("M4 feedback row<br/>line · matter · emails · run")]:::store
  R --> I["M3 · code<br/>what you wrote → active brief instruction"]:::code
  F -.-> CO[M10 Consolidator · round 2]:::later
  classDef code fill:#e8f0fe,stroke:#1a56db,color:#0b2a6b,text-align:left
  classDef agent fill:#e6f4ea,stroke:#137333,color:#0b3d1c,text-align:left
  classDef you fill:#fef3e0,stroke:#b06000,color:#5a3200,text-align:left
  classDef store fill:#f1f3f4,stroke:#5f6368,color:#202124,text-align:left
  classDef later fill:#fff,stroke:#c58a00,stroke-width:2px,stroke-dasharray:6 4,color:#777,text-align:left
```

</details>

- The plate widens from "waiting on you or high" (`mail_agent.needs_them` today) to all judged mail of the last day with reasons; the Brief agent picks by its role and your instructions **[change]** (IL-36).
- Between morning briefs code only removes or updates lines (a matter closed); new lines come only from the Brief agent, in a batched run, and no run when nothing is new **[change]** (IL-38; today `briefs.follow` adds a line by itself).
- **Per line, one way to say "not useful":** right-click › **Not useful for me**, the matter menu's Dismiss renamed (one menu everywhere, so the Matters page gets the new name too). It closes the line and its matter as today, and is one feedback row (`dismissed`) with the line's matter, emails and the brief's run (IL-17). The whole-brief 👍/👎 goes: a verdict on the whole brief can't say which line was wrong; the comment box beside them slides into their place **[change]**.
- **What you write about the brief** ("people before projects", "Arun owns modem bugs") is your own words, so it's saved at once as an **active instruction for the Brief agent** and applies from the next brief, plus one feedback row (IL-23). No proposal, no question. The Brief agent no longer saves preferences itself **[change]**.

---

## 13. M9 Posty (IL-12, IL-27, IL-30)

![Posty](diagrams/blueprint-posty-zoom.svg)

<details><summary>Diagram source</summary>

```mermaid
%%{init: {"theme": "neutral", "themeVariables": {"fontSize": "13px"}, "flowchart": {"htmlLabels": true, "nodeSpacing": 26, "rankSpacing": 30, "padding": 8}}}%%
flowchart TD
  YOU["You: a chat message, or /remember"]:::you
  IN["<b>Pushed</b> · M5 → M6 · code<br/>the file's parts · about you · instructions in its scopes ·<br/>ranked rows · the chat"]:::code
  T["<b>Posty acts</b> · agent<br/>tools by Allow / Ask / Off and YOLO"]:::agent
  W["write_memory · agent<br/>text · kind · scope · your words quoted as evidence"]:::agent
  ST["<b>M3 status</b> · code<br/>quote found in your messages → active ·<br/>chat read mail → asks you · no quote → proposed"]:::code
  FBK["Your words about a result · agent, quoted → M4 feedback row"]:::agent
  MEM[(memory)]:::store
  PICK["<b>Which to ask</b> · code<br/>proposed rows: how often recall would push them ·<br/>evidence count · disagreeing feedback; or one missing piece of context"]:::code
  MOM["<b>When</b> · code<br/>a reply about something else ·<br/>once a day at most · moment to decide"]:::code
  Q["<b>Asks in passing</b> · agent<br/>one short question about 1–2, in that reply"]:::agent
  ANS["You: Yes · Yes, as a rule · Not quite (edit) · No"]:::you
  RES["<b>M3 resolve</b> · code<br/>active · active instruction · edited · declined<br/>+ one M4 row: answered"]:::code
  YOU --> IN --> T
  T --> W --> ST --> MEM
  T --> FBK
  MEM --> PICK --> MOM --> Q --> ANS --> RES --> MEM
  classDef code fill:#e8f0fe,stroke:#1a56db,color:#0b2a6b,text-align:left
  classDef agent fill:#e6f4ea,stroke:#137333,color:#0b3d1c,text-align:left
  classDef you fill:#fef3e0,stroke:#b06000,color:#5a3200,text-align:left
  classDef store fill:#f1f3f4,stroke:#5f6368,color:#202124,text-align:left
```

</details>

- **Posty asks in passing.** Never a message of its own: code picks the rows and a random reply about something else, once a day at most, and Posty adds one short question at the end. Unanswered, the rows stay proposed and can come up another day.
- **Posty can't confirm for you.** Only your words, approval or answer make a row active, and code checks which it is.
- Posty is the only one that asks (decision 22). Proposed rows are listed on the Memory page marked proposed; an edit there resolves like Not quite. Every path calls the same `resolve`, so once decided they aren't asked again.

### You tell Posty something

![You tell Posty something](diagrams/blueprint-preference-flow.svg)

<details><summary>Diagram source</summary>

```mermaid
%%{init: {"theme": "neutral", "themeVariables": {"fontSize": "13px"}, "flowchart": {"htmlLabels": true, "nodeSpacing": 26, "rankSpacing": 30, "padding": 8}}}%%
flowchart TD
  S["You: 'Swarm mail isn't important unless it names me'"]:::you --> P["Posty works out kind and scope · agent<br/>instruction · agent = mail · 'Swarm' stays in the text"]:::agent
  P --> X{Scope clear?}:::agent
  X -- no --> A[Posty asks one question with choices]:::agent
  A --> P
  X -- yes --> W["write_memory · agent<br/>your sentence quoted as evidence"]:::agent
  W --> Q{"Quote in your messages? · code<br/>chat read mail?"}:::code
  Q -- "quoted, clean chat" --> ACT["M3 · code<br/>active, version 1"]:::code
  Q -- "quoted, chat read mail" --> V["Shows it first · Save / Change"]:::you
  V -- Save --> ACT
  Q -- "no quote" --> PR["M3 · code<br/>proposed; Posty says so"]:::code
  ACT --> N["Next runs get it pushed: it's an instruction ·<br/>mail already judged stays as it is"]:::code
  ACT --> O["Posty: 'Saved in Mail agent › Your instructions'"]:::agent
  classDef code fill:#e8f0fe,stroke:#1a56db,color:#0b2a6b,text-align:left
  classDef agent fill:#e6f4ea,stroke:#137333,color:#0b3d1c,text-align:left
  classDef you fill:#fef3e0,stroke:#b06000,color:#5a3200,text-align:left
```

</details>

The same path covers memory ("forget that I'm interviewing"), the brief ("put people before projects") and matters ("these two are the same thing"). `/remember` takes the same path with your message as the quote.

---

## 14. M10 Consolidator [round 2] (IL-29), and credit per row (IL-16, part of M5)

> The consolidator is now part of Night shift (`NIGHT_SHIFT_PLAN.md`), so there's one learner. Its first two steps are built (IL-46 to IL-48), and so is learning from corrections (step 3, IL-29), which replaced the three-corrections rule; the dashboard still needs a mockup. What follows is the earlier design.

![Learning](diagrams/blueprint-learning-loop.svg)

<details><summary>Diagram source</summary>

```mermaid
%%{init: {"theme": "neutral", "themeVariables": {"fontSize": "13px"}, "flowchart": {"htmlLabels": true, "nodeSpacing": 26, "rankSpacing": 30, "padding": 8}}}%%
flowchart TD
  J[An agent decides]:::agent --> Y{You change it?}:::you
  Y -- no --> K["Nothing recorded<br/>silence is never a like"]:::code
  Y -- yes --> F[("M4 feedback row<br/>old · new · turn · refs")]:::store
  F --> T["Trigger · code<br/>new feedback after a quiet spell · nightly"]:::code
  T --> G["Group · code<br/>sender groups · subject kinds · meaning clusters"]:::code
  G --> CO["<b>M10 Consolidator</b> · agent<br/>writes what the group shows, in a line"]:::agent
  CO --> PR["write_memory → M3 · code<br/>proposed, evidence = feedback ids"]:::code
  PR --> ASK[Posty asks, §13]:::agent
  F --> CR["<b>M5 credit</b> · code<br/>ranked rows in runs you corrected, counted per row ·<br/>instructions left out: they're in every run"]:::code
  CR --> FLAG[Flag on the Memory page]:::code
  CR --> LU[Learn from use in recall, if the score rises]:::later
  F --> CS["Past cases · code<br/>a query: input · wrong · right · rows used"]:::code
  CS --> SC["Retrieval score · code, no model"]:::code
  CS -.-> EX["Corrected cases as examples in context"]:::later
  classDef code fill:#e8f0fe,stroke:#1a56db,color:#0b2a6b,text-align:left
  classDef agent fill:#e6f4ea,stroke:#137333,color:#0b3d1c,text-align:left
  classDef you fill:#fef3e0,stroke:#b06000,color:#5a3200,text-align:left
  classDef store fill:#f1f3f4,stroke:#5f6368,color:#202124,text-align:left
  classDef later fill:#fff,stroke:#c58a00,stroke-width:2px,stroke-dasharray:6 4,color:#777,text-align:left
```

</details>

- **One loop for every agent:** a mail re-mark, a brief line marked Not useful for me and a thumbs-down on Posty's answer are all feedback rows.
- **Code groups, the agent words it**, using what exists (`grouping.py`, `mail_learning_groups`, `subject_kinds.py`, the semantic index).
- **The consolidator never edits your rows**; it only adds or merges its own.
- **It replaces the three-corrections rule** (`propose_from_correction`), which stays until this passes its check.
- **The dashboard** (mockup first): feedback grouped by sender, subject and matter, beside the rows it touches, with counts.

---

## 15. What you can see, and where

| Question | Where | Reads | Row |
|---|---|---|---|
| What is each agent told? | Agent page: its parts on a sample email, exactly as fed | M6 | IL-2 |
| Can I change it? | Edit in place; "Edited" with the difference; versions, Built-in last | M6 (the agent file's Home copy) | IL-3, IL-4 |
| What does it know about me, and is it sure? | Memory page (grown from today's Memory page and Back office › Agents, decision 20): every row with source, status, scope, evidence (the home; the agent page shows its rows and links here) | M3 | IL-19 |
| What would it do with this email? | Try it: the run view on a chosen email, nothing saved (grown from `preferences.simulate`; it spends allowance, so it runs only when you press it) | M6 | IL-6 |
| What exactly was it fed, and why did it decide that? | The run view from any judgement, brief line or answer: rows pushed, pulled and cut, the reason, each row linking to the Memory page | M6 | IL-7, IL-8 |
| What have the agents done today? | Activity: runs, changes, Undo | M6, M4 | IL-9 |
| What's waiting for my yes? | Approvals: only what an agent is waiting on; suggestions aren't there (decision 22) | — | NY-6 |
| What isn't it sure of? | Posty asks in passing, 1–2 at a time, in a reply about something else; all proposals listed on the Memory page | M9, M3 | IL-30 |
| What does it keep getting wrong? | Feedback dashboard [round 2] | M10, M5 credit | IL-29, IL-16 |

One run view serves Try it, What it was fed and Why.

---

## 16. Order of work

### Start here (for the session that builds it)

Read this file's §2 (decisions), §4 (every place that changes) and the step you're on; `CORE_FEATURES.md` §17 is the list of rows. Everything below is decided: build without asking, one step at a time, and don't reopen a decision. If the code disagrees with this file, the code is the truth for what exists: fix the line here in the same commit.

**Each step, the same way:** branch from `main` → build only what the step names and its §4 lines → its pytest file (`backend/tests/test_il_<module>.py`) and the Playwright check of each row it names (`frontend/e2e/core/17-intelligence.spec.ts`, fake model; create the file in step 2) → `make check` → the core checks and `node frontend/scripts/core-status.mjs <log>` → commit the code, the rows' new statuses and any guide page (`nexusai-guide`) that describes a changed screen → merge into `main` with a `CHANGELOG.md` line → next step.

**Stop and ask the person only at these points:**
- **Step 3** runs the real model and spends the ChatGPT allowance: ask first. Until then, every push stays (decision 7) and the defaults in §18 hold; go on to step 4.
- **A row marked "mockup first"** (IL-2, 3, 4, 6, 7, 8, 9, 19, 24, 29, 30, 37): build its backend and API check, then show a mockup and wait for approval before its screen. Keep the design language in `CLAUDE.md`.
- **Release:** the version needs Settings › Reset NexusAI (decision 17); the person tells users. Never move data from the old stores.

**Never:** run evals or the real model without asking; delete anything on Google's server; start a scratch backend without `NEXUSAI_SECRETS_TEST_FILE`; edit `archive/`.

**Order and why:** 1 → 2 make today's behaviour visible and the failing trace tests; 4 is small and stands alone; 5 (memory) before 6 (feedback), since both rewrite `personalization.py`; 7 (recall and context) needs 5; 8 needs 5 and 7; 9 is the screens, last, behind mockups. Round 2 starts only when every round-1 row is ☑️.

Each step is small and changes only what it names. It is **done when every §4 line it owns is done and its check passes**. A step's check is its module's pytest file plus the Playwright test of each row it names (`frontend/e2e/core/17-intelligence.spec.ts`, fake model).

### Round 1: the foundation

| # | Step | Rows | Done when |
|---|---|---|---|
| 1 | **Snapshots and the retrieval set.** A prompt snapshot per agent (all seven: Posty, Mail on fixed emails, Brief, Interview, Routines, Scheduled, Computer) as today. About 30 hand-made cases (an email or chat line → the memory rows it should get) in `backend/tests/`. Nothing else changes | — | Snapshots committed; the set loads |
| 2 | **Trace tests, failing on purpose.** Say a rule in chat → a row → in the Mail agent's prompt for a matching email and not an unrelated one → on the agent page. Same for a fact, `/remember`, a correction, a brief reaction, a sender rule where you replied last, a fact Posty only inferred (must be proposed), a proposed row pulled by `read_memory` (must come back marked untrusted). Marked expected-to-fail; they pass as steps 5–7 land | IL-12, IL-27 | The tests run and show what fails today |
| 3 | **Measure the pushes** (done 2026-12-12, table in §10), once, real model, **with your OK** (spends allowance). About 20 corrected emails, each judged twice with today's context and twice with the core only. The guesses from mail and the group notes aren't measured: decision 18 makes them proposed rows. The writing samples are measured | IL-28 | A table: each push kept or removed, written into this file |
| 4 | **Output diet.** Reader test on `record_triage` and `update_brief`; remove `category` and `learned`, move `groups` to its own setup tool; add `in_priority` | IL-20, IL-24, IL-32 | Reader test passes; snapshot diff shows only these |
| 5 | **Memory.** A new `memory` table (+ versions); `write_memory` with the active-needs-the-person check; one `resolve(row, answer)` for Posty's answers and edits; the proposed preferences leave Today's Approvals (decision 22); `/remember` calls it; setup's group notes and the three-corrections rule write through it; starters write active `setup` rows (decision 21); the old stores' readers and writers go (decisions 17, 18); the `memory.*` commands, one `memory.changed` event, the export; every §4 line marked step 5 | IL-10, IL-11, IL-13, IL-25, IL-27, IL-34 | `test_il_memory.py`; with every old store filled, no prompt changes and nothing writes them; trace tests for chat and `/remember` pass; no step-5 symbol from §4 left (grep) |
| 6 | **Feedback** (done 2026-12-12; corrections, chat ratings, replies, dismissals and answers write it; `feedback.list` reads it). Rename `interaction_events` to `feedback` and add `refs` (the person's rows; agent rows stay for Activity); the old feedback tables stop being read and written; the app writes one row per action, with the turn that last decided its target, `matters.dismiss` included; Posty's rows only with your words quoted; nothing from silence; the brief's 👍/👎 go, the comment box in their place writes a Brief instruction, the matter menu says Not useful for me (decision 24) | IL-14, IL-17, IL-23, IL-26 | `test_il_feedback.py`; each action in the UI makes exactly one row with its run |
| 7 | **Recall and Context** (built 2026-12-13: `recall.py`, every agent file's `context:` and `memory:`, the run record; keyword is BM25 in Python over the rows in scope, FTS5 when a Home keeps thousands). `memory:` and `context:` in every agent file (all seven); `recall(agent, input)` reads them: scope, always-pushed rows with the file's limit, keyword and meaning by rank; memory in the semantic index, embedded on save, keyword on timeout, embedder loaded at start; the builder with no agent names; `model_calls` and `tool_calls` get the turn; each call's record lists the rows pushed and cut, and `read_memory` results carry row ids, so pulled rows are in `tool_calls` already; the "noted" guard names `write_memory`; the context hash reads `memory`; `read_memory`, `read_feedback`; the "what you got, when to pull, which wins" note in `system.md`; every push a named part (decision 25), the ones step 3 found no use for left out of the Mail agent's list; `push_measure.py --without <part>` | IL-1, IL-5, IL-7, IL-15, IL-18, IL-22, IL-28, IL-31, IL-33, IL-35 | `test_il_recall.py`, `test_il_context.py`; retrieval score ≥ today's; snapshot diffs reviewed; all trace tests pass |
| 8 | **Posty asks in passing** (backend built 2026-12-13: `asks.py`; the moment is `asks.moment`, the part `ask-in-passing` in Posty's file) (decision 19): once a day at most (counted in code), one short question about 1–2 proposed rows or one missing piece of context, added to a reply about something else; the moment is one function, so a random reply or the morning trigger is a one-line change | IL-30 | Fake-model test: a chat about something else → the reply ends with the question → the answer sets the status; never a message of its own, never asked twice |
| 9 | **Agent page and Memory page** (**mockup first**; backend built 2026-12-13: `agent_page.py`, `agent.preview` for every agent, `agent.editPart` / `partVersions` / `restorePart`, `run.view`, `mailAgent.tryIt`; the screens wait, decision of 2026-12-13), grown from the screens that exist, not added beside them (decision 20): the Memory page from `MemoryScreen.tsx` (memory, Suggested memories) taking in Back office › Agents' instruction lists (`YourAgents.tsx`, `Preferences.tsx`); the agent page from "What it knows" and "What it sees" (`AgentKnows.tsx`); Try it from `preferences.simulate`; the developer Prompts tab goes; one home each: parts as fed on a sample email, edit in place with versions, its rows filtered from the Memory page, the run view | IL-2, IL-3, IL-4, IL-6, IL-8, IL-9, IL-19, IL-39, IL-40 | Each row's Playwright check |

**Step 9 screens, agreed 2026-12-13** (mockups in `output/memory-page-mockup/`, `output/feedback-page-mockup/`, `output/agents-canvas-mockup/`, `output/agent-page-mockup/`):

- **Memory** (IL-19): the one `memory` table. Tabs Active · Suggested · Stopped (`declined`); filters search, kind, agent, about (`who`), from (`source`), expiring; source, version and date on hover; a row opens beside the table with its scope, evidence, versions, Save and Stop using; Suggested rows have Use it / No in place. Takes in Memory › Memory and Back office › Agents › Your agents. `memory.list` gains search, who, source and expiring.
- **Back office › Feedback** (IL-39): the one `feedback` log (person rows). Tabs All · Corrections · Brief · Replies · Answers; filters agent, sender, account, led to memory or not; where, Why (the run view) and Undo on hover; "Led to" from memory `evidence` (`feedback:N`). Grouped by sender, subject or matter is round 2 (IL-29).
- **Back office › Agents** (IL-40): a chart, not a list. You → Posty (chief of staff) → the agents in its `mayAssignTo`; Routines sets up Scheduled; First meeting faded once finished. Each box: what starts it, and only running, needs attention, an open task on its line. Clicking a box shows its dotted lines (you can @ it, it reports back) and its agent page beside the chart (Parts, Runs, Memory filtered, Settings), Open full page for the wide view. It opens fitted; drag and zoom, no infinite canvas. Tabs: Agents · Tasks (each task with its messages: every agent message has a task, `team.py`; the topic-based `channel.agent_post` has no callers and goes, with topic muting) · How they think (conversation memory, budgets, moved from How Posty thinks). Skills stays in Integrations; Map and Runs (developer) go, Runs into each agent's Runs tab.
- **Agent page** (IL-2, 3, 4, 6, 7, 8, 9): as drawn in `output/agent-page-mockup/`, plus a Settings tab holding only what the agent has (the Mail agent: when it runs and Run now, learn from bulk mail, morning brief, from the Mail agent card; no per-agent model or on/off exists). Memory › What it knows and What it sees go into Parts.
- **Moved:** How Posty thinks › Search by meaning → Settings. Overview, Activity, Logs, Panels and Usage stay in Back office.

### Round 2: learning, after the foundation

| # | Step | Rows | Done when |
|---|---|---|---|
| 10 | **Credit per row** (part of Recall): corrections tied to the *ranked* rows that runs used (always-pushed instructions are in every run, so they carry no signal); a row behind repeated corrections is flagged on the Memory page; the same counts are recall's "learn from use" input | IL-16 | Fixture: a row in 3 corrected runs is flagged; an instruction isn't |
| 11 | **The consolidator**: on new feedback after a quiet spell and nightly; code groups by sender, subject and meaning; the agent words a proposed row; never edits your rows; then the three-corrections rule is removed | IL-29 | Fixture feedback → one proposed row with evidence |
| 12 | **The feedback dashboard** (**mockup first**): grouped by sender, subject and matter, beside the rows it touches | IL-29 | Its Playwright check |
| 13 | **Recall steps 3–5** (links, weight, learn from use), one at a time | IL-31 | Each kept only if the retrieval score rises |
| 14 | **The rest of v1**, measured against steps 1 and 3: the Brief agent chooses from a wider plate and adds lines in batches, splitting a matter (the rest of matters is built), reply drafts (the reply-owed mark is built), Needs you (**mockup first**) | IL-36, IL-38, IL-21, IL-37 | Their rows' checks |

---

---

## 17. What we keep typed, what we drop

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

## 18. Defaults for what was open

Chosen so the build isn't blocked (2026-12-12, by judgement, the person may change any): each is one value in one place.

1. **A reply is owed** when a `next_action = reply` email is still unanswered at the next morning brief (IL-37). One rule, and it lines up with the brief.
2. **Push limits:** 12 instructions and 2,000 characters of ranked facts per run, in each agent file's `memory:`; step 3's measurement may change them.
3. **When Posty asks** (decision 19): in its first reply of the day after the morning brief, once a day. One function picks the moment, so a random reply is a one-line change.
4. **The Brief agent between briefs** (IL-38): at most once an hour, only when there's newly judged mail.

## 19. References

1. Anthropic, "Agent Skills": https://platform.claude.com/docs/en/agents-and-tools/agent-skills (moved from docs.anthropic.com; checked 2026-12-12). Every skill is a `SKILL.md` with YAML frontmatter (`name`, `description`) and free markdown below.
2. Zhang et al., "Agentic Context Engineering", ICLR 2026: https://arxiv.org/abs/2510.04618. Itemized entries updated by generation, reflection and curation; warns of context collapse from rewriting.
3. Google, "Architecting efficient context-aware multi-agent framework for production" (ADK): https://developers.googleblog.com/architecting-efficient-context-aware-multi-agent-framework-for-production/
4. HumanLayer, "12-Factor Agents", Factor 4 "Tools are just structured outputs": https://github.com/humanlayer/12-factor-agents/blob/main/content/factor-04-tools-are-structured-outputs.md (checked 2026-12-12)
5. Walden Yan (Cognition), "Don't Build Multi-Agents", 2025-06-12: https://cognition.ai/blog/dont-build-multi-agents
6. Debenedetti et al., "Defeating Prompt Injections by Design" (CaMeL), 2025: https://arxiv.org/abs/2503.18813
7. Anthropic, "Effective context engineering for AI agents", 2025: https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents
8. Yichao Ji (Manus), "Context Engineering for AI Agents: Lessons from Building Manus", 2025-07-18: https://manus.im/blog/Context-Engineering-for-AI-Agents-Lessons-from-Building-Manus
9. Cormack, Clarke and Büttcher, "Reciprocal Rank Fusion outperforms Condorcet and individual Rank Learning Methods", SIGIR '09: http://cormack.uwaterloo.ca/cormacksigir09-rrf.pdf (checked 2026-12-12)
