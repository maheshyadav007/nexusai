# Intelligence layer blueprint

How Posty, the Mail agent, the Brief agent and the other agents are fed, what they remember, how they learn, and what you see. Status: **design v5, 2026-12-12. Not built.** This file is the *design* only. Why, decisions, order of work and open questions: `INTELLIGENCE_LAYER_PLAN.md`. Rows: `CORE_FEATURES.md` §17 (IL-1…IL-36).

Marks: **[have]** in code today · **[change]** exists, changes · **[new]** to build · **[later]** only when a measurement shows it helps · **[round 2]** after the foundation.

**In one line:** your words and actions are kept in two tables; code pushes a small core into every run and the agent pulls more with `read_memory`; a row is active only when you're behind it; each agent's file says what it gets; the layer is ten modules, each with one job, one contract and one check, so a wrong answer points at one module.

## Key to every diagram

| Look | Means |
|---|---|
| Blue box | **Code** decides or fetches; the box names the approach (rule, FTS5 keyword, meaning, scoring). No model |
| Green box | **An agent** (a model) decides |
| Amber box | **You** |
| Grey cylinder | A table |
| Dashed box | **[later]** or **[round 2]** |
| Thick border | Has its own zoom below; click it in the viewer |
| `M1`…`M10` | The module (§1) |
| `==>` thick arrow | Code **pushes** into a run |
| `-.->` dashed arrow | The agent **pulls** with a tool, when it decides to |

---

## 1. The modules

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
  POSTY -- "asks about 2–3 proposed rows" --> YOU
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
| **M2 Inputs** [have] | Code | Prepare what a run is about: the thread, candidate matters, the plate | trigger → input text and lists | IL-21 | `inputs`: fixed emails → their candidate matters; a fixed day → its plate | The candidate list or the plate didn't hold the right item |
| **M3 Memory** | Code | Keep rows and their versions; decide status by who's behind a write; resolve proposals | `write_memory(text, kind, scope, evidence)`, `resolve(row, answer)` → row | IL-10, IL-11, IL-13, IL-15, IL-19, IL-25, IL-34, IL-36 | `memory`: active only with you behind it; one resolve; migration on a Home with every old store; a change touches no judged mail | A row is missing, has the wrong status, or the wrong scope on the Memory page |
| **M4 Feedback** | Code | One row for each thing you did, with the turn that decided it | your action → row with old, new, refs, turn | IL-14, IL-17, IL-23, IL-26, IL-36 | `feedback`: each action → exactly one row with its turn; reading → none; no agent tool writes one without your quoted words | Your correction isn't in Activity, or has no run |
| **M5 Recall** | Code | Pick the rows for a run and for `read_memory`; in round 2, credit per row | (agent file, input) → rows, each with what it matched, and rows cut by the limit | IL-16, IL-18, IL-22, IL-28, IL-31, IL-36 | `recall`: retrieval score on the hand-made set; proposed rows never pushed; same input → same rows | The right row isn't in "What it was fed", or is listed as cut |
| **M6 Context** | Code | Build the prompt from the agent file and record exactly what was sent | agent file + rows + input → layers, stored per turn with the rows | IL-1, IL-2, IL-3, IL-4, IL-5, IL-6, IL-7, IL-8, IL-9, IL-33, IL-35, IL-36 | `context`: snapshot per agent; the builder names no agent; recorded rows = rows in the layers | The row was recalled but isn't in its place in the prompt |
| **M7 Mail agent** | Agent | Judge one email | prompt → one `record_triage` | IL-20, IL-24, IL-32 | Fake model: output checked and saved; reader test. Real model: the measurement set, only with your OK | The right rows were in the prompt and the judgement is still wrong |
| **M8 Brief agent** | Agent | Pick and write Today | plate + prompt → `update_brief` | IL-32, PM-11, NY-10 | Fake model: lines cite a plate item; reader test | The plate had it, and the brief left it out or put it in wrongly |
| **M9 Posty** | Agent | Talk, propose what you said, ask about proposals | chat → tools, `write_memory` | IL-12, IL-27, IL-30 | Trace tests: chat → row → prompt → page | What you said was proposed with the wrong kind or scope, or not at all |
| **M10 Consolidator** [round 2] | Code groups, agent words | Turn repeated feedback into proposed rows | feedback → proposed rows with evidence | IL-29 | Fixture feedback → one proposal with evidence | The same correction keeps coming and nothing is proposed |

**Pages are views, not modules.** The agent page reads M6, the Memory page M3, Activity and Why M6, the dashboard M10. A page that differs from what it reads is a page bug, found by that row's Playwright test.

**Other agents** (Interview, Routines, Scheduled, Computer) aren't modules of the layer: they're fed by M5 and M6 through their own files (§6) and checked by their snapshot.

Every row's check is one Playwright test named by its ID in `frontend/e2e/core/17-intelligence.spec.ts`, on the fake model. A row with no screen yet is checked through the API the pages use, so the pages and the checks read the same thing.

---

## 2. What code enforces

The harness is loose where the model is judging and strict where a mistake would spread: who makes a row active, what reaches a run, and how much a run may do. Each rule is enforced in one place and has one check. A rule that's only in a prompt is advice.

| Rule | Enforced in | Check |
|---|---|---|
| A row is active only with you behind it: your words quoted exactly in a chat that read no mail, your approval in one that did, or your click | M3, `write_memory` (today's `save_preference` quote check, for every kind) | `test_il_memory`: same call quoted / not quoted / in a chat that read mail / from the Mail agent → active / proposed / asks / proposed |
| Every way of deciding a proposal (Use it, Keep mine, Posty's question, an edit) goes through one `resolve(row, answer)` | M3 | `test_il_memory`: each door → the same status and one feedback row |
| Proposed rows are never pushed; `read_memory` returns them only when asked for `status: proposed`, wrapped as untrusted | M5 | `test_il_recall`: a matching proposed row isn't in the prompt; asked for, it comes back wrapped |
| A run reads only the scopes its agent file lists | M5 | `test_il_recall`: a row scoped to Mail isn't in Brief's prompt |
| Which instruction wins: the narrower scope, then the newer; the header says so | M6, the order rows are written in | `test_il_context`: two disagreeing rows come out in that order with the rule above them |
| The builder names no agent: what differs between agents is in their files | M6 | `test_il_context` fails if `knowledge.py` or `prompts_builder.py` names an agent |
| What was sent is what's recorded | M6, one write per call in the gateway | `test_il_context`: the run's row ids equal the rows in its stored layers |
| Feedback comes only from the app, or from Posty with your words quoted | M4 | `test_il_feedback`: no agent tool writes a row without a quote |
| Reading, opening or approving makes no feedback | M4 | `test_il_feedback` |
| Per-run limits: `read_memory` 2 when judging, `write_memory` 3 a run, Posty's questions once a day | One table of limits in `tools.py`, checked in one place; over it the tool returns "limit" | `test_il_memory`, `test_il_recall`: the call past the limit is refused with its reason |
| Every output field has a reader | M7, M8 reader test | IL-32 |
| A failure makes a run smaller, never crashes the app or loses data | Each module, by the table below | Each module's pytest has its failure cases (IL-36) |
| A change applies from the next run; judged mail isn't touched | M3 (no job runs on a change) | IL-15 |

---

### When something fails (IL-36)

Nothing in the layer crashes the app or loses your data. A failure makes a run smaller and is shown in its record and in Activity; it never stops the app. Each line is a failure case in that module's pytest.

| What fails | What happens | Module |
|---|---|---|
| The embedder isn't loaded, is slow, or the index is closing (Home switch) | Keyword alone; the record says "meaning: off" | M5 |
| Keyword search (FTS5) fails | Rows by scope alone, newest first, within the limit; the record says so | M5 |
| Memory can't be read at all | Chat: Posty answers without it and says it couldn't read your memory. Mail and brief runs: not judged without your instructions; the run waits and tries again on the next trigger, and Activity shows why | M5, M6 |
| An agent file's `context:` or `memory:` is wrong | That agent uses its built-in file's values; the agent page shows the error; every other agent runs as usual | M6 |
| `write_memory`, `read_memory` or `read_feedback` fails | The tool returns the actual error (`tool_errors.py`); the run goes on | M3, M5, M4 |
| Saving a feedback row fails | It's in the same transaction as your action, so both roll back and you see the error; never an action without its row, never a half-saved one | M4 |
| The table migration fails | One transaction: nothing changes, and the error is logged and shown. Tested before release on a Home with every old store filled and on a copy of the test instance's Home, since a failed migration stops start-up | M3, M4 |
| Moving the old files fails partway | Logged, tried again at the next start; already-moved items aren't added twice (`textmatch.same`); the old places keep being read until the move is recorded done; nothing is deleted | M3 |
| Recording a run's rows fails | The run goes on; its record says "rows not recorded" | M6 |
| Posty's question, the consolidator or credit fails | Skipped this time, logged, tried at the next trigger; your rows are never touched | M9, M10, M5 |

## 3. Where a fault shows: trace it to one module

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
| 2 | You accepted it from a proposal | Change or reject it on the Memory page; if the proposal was poor, the agent that proposed it | M7 / M8 / M9 / M10 |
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

**"Posty asked me the same thing twice"**: the row's status and its last answer on the Memory page. Still proposed after you answered → M3 `resolve`; rejected but asked again → M9's picker.

**"It's slow"**: the run record keeps recall's time and whether meaning timed out. Recall over its time → M5 (the embedder, the index); otherwise the model.

---

## 4. M3 Memory (IL-25, IL-10, IL-11, IL-13, IL-15, IL-19, IL-27, IL-34)

What's believed or asked. Grown from `preferences` + `preference_versions` **[change]**; the other stores move in once and stop being read.

| Column | Holds |
|---|---|
| `id`, `version` | Which row, which edit; every edit is a new version, with Undo |
| `kind` | `instruction` (how to act) · `fact` (about your world) |
| `text` | Free text, in your words where they are yours; a topic lives here |
| `source` | you · Posty · Mail agent · Brief agent · another agent · consolidator · setup |
| `status` | `proposed` · `active` · `rejected` |
| `scope` | agent (an agent id, or all) · account · who (one or more addresses or room handles): **exact matches only** |
| `evidence` | Your quoted words, the feedback rows and emails it came from; their count is its strength |
| `expires_at` | "in Priority for 20 days" ends by itself; past it, the row isn't used |

`about` isn't a kind: who you are stays in Settings (profile, `me.json`, Smart folders), which code reads, and recall renders it as the `about` part (plan, decision 14).

Meaning search uses the semantic index's `memory` kind, embedded once when a row is saved **[new]**.

**`write_memory(text, kind, scope, evidence)`**, the one write tool. Code sets the status:

| What's behind the write | Status |
|---|---|
| Your words, quoted exactly in `evidence`, in a chat that read no mail | `active` |
| Your words, in a chat that read mail | Asks you first (Save / Change); saved → `active` |
| `/remember` (your message is the evidence) | `active` |
| No quote: something Posty inferred, or any write from Mail, Brief, another agent or the consolidator | `proposed` |
| You, on the Memory page | `active` |

**`resolve(row, answer)`**, the one way a proposal is decided, from the Memory page (Use it / Keep mine) and from Posty's questions:

| Answer | Result |
|---|---|
| Yes · Use it | `active`, kind as proposed |
| Yes, as a rule | `active` `instruction` |
| Not quite | You edit the text; saved → `active` |
| No · Keep mine | `rejected`, never asked again |

Each answer is also one feedback row (`answered`).

Rules:
- **Your words beat guesses.** Only rows with you behind them are `active`.
- **Proposed rows are never pushed** and a proposed instruction never applies.
- **A change applies from the next run.** Mail already judged stays as it is.
- A rejected row is never asked again; the consolidator may word it differently once.
- The same text again (any wording, `textmatch.same`) adds evidence to the row instead of a new row.

**Moves in, once** (one migration, tested on a Home with every old store filled; files kept as a backup in `memory/moved/<time>/`, as `move_prompt_files` already does for prompts):

| Old store | kind | status | source | scope |
|---|---|---|---|---|
| `preferences` | instruction | as stored; an expired one keeps `active` and its `expires_at` | as its evidence shows | `purpose` → agent (lead → Posty, brief → Brief, mail → Mail, draft → Mail, all → all); account; sender → who; `topic` → the start of the text ("About Swarm: …") |
| `prompts/personal/*`, `prompts/agents/*` | — | Already moved into `preferences` at every start; the builder stops reading the folders | | |
| `memory/user/confirmed.md` and other files under `memory/user/` | fact | active | you | all |
| `memory/user/notes.md` | fact | active, marked "saved by Posty" (plan, decision 18) | Posty | all |
| `memory/agents/<id>/*` | fact | active | that agent | that agent |
| `learned_facts` confirmed | fact | active | Mail agent, kept by you | account |
| `learned_facts` inferred (and Mail's `learned.md`, which they're synced from) | fact | proposed, waiting for you (plan, decision 17) | Mail agent | account; evidence: its email |
| `memory_proposals` declined | fact | rejected | that agent | all (pending ones are already settled at start) |
| `mail_learning_groups` notes | fact | active if you confirmed the group's importance in setup, else proposed | setup | account; who = the group's sender |
| Agent card instructions (a card you made) | Stay in the card: they're part of that agent, like its file | | | |
| Profile, `me.json`, Smart folder descriptions | Stay settings (decision 14) | | | |

Agent files (`agents/<id>.md`) and know-how packs stay files with `prompt_versions`: they're the agent, not memory about you.

---

## 5. M4 Feedback (IL-26, IL-14, IL-17, IL-23)

What you did. Grown from `interaction_events` (which already has actor, action, target, old and new value, run, `undo_of`) **[change]**. Append-only. Feedback is the rows whose actor is you; rows an agent wrote stay in the same table for Activity and are never read as feedback.

| Column | Holds |
|---|---|
| `action` | accepted · dismissed · re-marked · moved · replied · edited · reacted · answered |
| `target` | brief line, matter, email, task, chat answer, memory row |
| `old`, `new` | importance high → normal |
| `refs` | email, matter, sender, subject **[new column]** |
| `run` | the turn that last decided the target (for an email, its latest `triage_runs.turn`; for a brief line, the brief's turn; for a chat answer, its turn); the memory rows it used are in that run's record |
| `origin` | the app (your click) · Posty (your words in chat, quoted) |

**Moves in:**

| Old store | action | target | run |
|---|---|---|---|
| `mail_feedback` (sender, thread, field, value) | re-marked | email; refs sender | the thread's latest triage turn before it |
| `brief_feedback` (rating, comment) | reacted | the day's brief | the brief's turn, if found |
| `brief_artifact_feedback` | reacted | brief line | the brief's turn, if found |
| `message_feedback` (turn, value) | reacted | chat answer | its turn |

- **Agents don't write feedback.** The app writes it from your actions; Posty may record what you *say* about a result only with your words quoted, checked like `write_memory`.
- **Nothing from silence.** Opening, reading or approving a tool makes no row.
- Past cases (input, wrong, right, rows used) are a query over this table, not a table.

---

## 6. M5 Recall and M6 Context (IL-1, IL-5, IL-7, IL-18, IL-22, IL-28, IL-31, IL-33, IL-35)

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
- **Instructions are always pushed**, up to the file's limit (plan, open question 2). Ranking only fills the rest. A row over the limit is recorded as **cut**, so "not matched" and "no room" are told apart.
- **Which wins** (IL-35): rows are written narrowest scope first (who, then agent, then all), newest first within a scope, and the header says "if two disagree, the earlier one wins".
- **The header the agent reads:** "Pushed: 3 instructions, 4 facts (matched on sender Meera, RRC). These came from a simple search; more exists: read_memory." The when-to-pull note is once in `system.md`: pull when the sender, project or person seems familiar and nothing pushed is about them, when unsure of importance or a reply, or when the person refers to something earlier.
- **One builder, stable parts first,** the input last, same text for the same rows.
- **The run record is what's already stored** **[change]**: `model_calls.layers` already keeps every layer and the task as sent, and `tool_calls` every tool call with its result. Both get a `turn` column. The call's record also lists the rows pushed and cut (id, version) and recall's time; `read_memory` returns row ids, so pulled rows are already in `tool_calls`. No new table. Why, What it was fed, Try it and Activity read this. The context hash (`decision_context_version`) reads `memory` instead of `preferences`, so a run whose rows changed mid-run is still queued again.
- **Fast enough for chat:** rows embedded once on save; a run embeds only its input; keyword alone on timeout; the embedder loads at start-up **[change: today every call re-embeds every candidate]**.
- **Short-term memory isn't a store:** it's the run's own context (`context.py`) plus recent feedback (`read_feedback since`).
- **The retrieval score** (IL-18): for each case in the hand-made set, did the expected rows come up in the top 5? No model. It grows by one case each time §3 traces a fault to M5.
- **Credit per row** [round 2] (IL-16): corrected runs counted per ranked row from the run records; a row behind repeated corrections is flagged; the same counts feed "learn from use".

**Tools:**

| Tool | Who | Does |
|---|---|---|
| `read_memory` | Every agent, within its file's scopes | Recall's ranker, by query, id, kind, status or time; paged; proposed rows only when asked, wrapped as untrusted **[change: replaces `list_memory`]** |
| `write_memory` | Every agent | §4; status set by code **[change: replaces `remember`, `save_preference`, `propose_memory`, `learned`, `save_what_i_learned`]** |
| `read_feedback` | Posty, Brief, Interview | Over the feedback table, by target, sender, matter and time **[have, widened: today the last 30 rows]**. The Mail agent gets this sender's corrections pushed instead, until the measurement says otherwise |
| `/remember` in chat | You | Saves your message with `write_memory`, `active` **[have; tool name changes]** |

**Pushed into email judgements today, and what happens to each** (read 2026-12-12 in `task_for`, `about_thread`, `layers_for`; plan §3 has the full list; decided by the measurement, plan step 3, unless marked):

| Pushed today | Until measured |
|---|---|
| Your names and teams, how the rules handled it, open work, Smart folders, Exact folders, candidate matters | Kept: output fields need them |
| This sender's corrections, this sender's line (count, read, reply rate) | Kept |
| Where you are on it (To, Cc, list), who wrote last, message counts | Kept: they're the direct-involvement rule's facts |
| Corrections for all senders, the top-contacts list | Measured; removed if they don't help |
| Labels: "addressed to you alone", "names you", "you starred this", Gmail important | Measured |
| Two samples of how you write | Measured; if they only help drafts, they move to the draft step |
| The group's usual importance and notes, from setup | Decided (plan, decision 17): confirmed → an active row, pushed by recall; guessed → proposed, not pushed until you confirm. The task line goes |
| Up to 5 guesses from mail (`learned_facts` inferred) | Decided (decision 17): proposed, not pushed until you confirm |

---

## 7. M7 The Mail agent: one email arrives (IL-20, IL-21, IL-24, IL-32)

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
    L[Matter changed → Brief agent batch, NY-10]:::code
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

**Replies owed and drafts:** the Mail agent sets `next_action = reply` from what it reads; for one clearly needed today it drafts a reply that waits in Drafts, nothing sent (a `draft` instruction turns this off or on per sender). Unsent after a while, it shows under **Replies owed** in Needs you, oldest first, draft one click away (NY-4), and clears when you reply (NY-5). Your own question with no answer becomes `waiting_on_others` with a follow-up date [have] and shows under **To chase** when due. Everything follows Allow / Ask / Off and YOLO.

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

## 8. M8 The brief (IL-17, IL-23)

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
  T --> R["You react per line<br/>useful · not useful · leave this kind out · in your words"]:::you
  R --> F[("M4 feedback row<br/>line · matter · emails · run")]:::store
  F -.-> CO[M10 Consolidator · round 2]:::later
  classDef code fill:#e8f0fe,stroke:#1a56db,color:#0b2a6b,text-align:left
  classDef agent fill:#e6f4ea,stroke:#137333,color:#0b3d1c,text-align:left
  classDef you fill:#fef3e0,stroke:#b06000,color:#5a3200,text-align:left
  classDef store fill:#f1f3f4,stroke:#5f6368,color:#202124,text-align:left
  classDef later fill:#fff,stroke:#c58a00,stroke-width:2px,stroke-dasharray:6 4,color:#777,text-align:left
```

</details>

- The plate widens from "waiting on you or high" to all judged mail of the last day with reasons; the Brief agent picks by its role and your instructions **[change]**.
- Code only removes or updates lines between runs (a matter closed); new lines come only from the Brief agent **[have]**.
- A reaction, or a correction in your own words (IL-23), is a feedback row linked to the line's matter and emails; a lasting wish becomes a proposed row. The Brief agent no longer saves preferences as active itself: without your quoted words its writes are proposed **[change]**.

---

## 9. M9 Posty (IL-12, IL-27, IL-30)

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
  MOM["<b>When</b> · code<br/>a random reply about something else ·<br/>once a day at most"]:::code
  Q["<b>Asks in passing</b> · agent<br/>one short question about 2–3, at the end of that reply"]:::agent
  ANS["You: Yes · Yes, as a rule · Not quite (edit) · No"]:::you
  RES["<b>M3 resolve</b> · code<br/>active · active instruction · edited · rejected<br/>+ one M4 row: answered"]:::code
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
- Proposed rows also show on the Memory page with Use it / Keep mine (IL-11); both doors call the same `resolve`, so once decided they aren't asked again.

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

## 10. M10 Consolidator [round 2] (IL-29), and credit per row (IL-16, part of M5)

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
  PR --> ASK[Posty asks, §9]:::agent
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

- **One loop for every agent:** a mail re-mark, a brief reaction and a thumbs-down on Posty are all feedback rows.
- **Code groups, the agent words it**, using what exists (`grouping.py`, `mail_learning_groups`, `subject_kinds.py`, the semantic index).
- **The consolidator never edits your rows**; it only adds or merges its own.
- **It replaces the three-corrections rule** (`propose_from_correction`), which stays until this passes its check.
- **The dashboard** (mockup first): feedback grouped by sender, subject and matter, beside the rows it touches, with counts.

---

## 11. What you can see, and where

| Question | Where | Reads | Row |
|---|---|---|---|
| What is each agent told? | Agent page: its parts on a sample email, exactly as fed | M6 | IL-2 |
| Can I change it? | Edit in place; "Edited" with the difference; versions, Built-in last | M6 (the agent file's Home copy) | IL-3, IL-4 |
| What does it know about me, and is it sure? | Memory page: every row with source, status, scope, evidence (the home; the agent page shows its rows and links here) | M3 | IL-19 |
| What would it do with this email? | Try it: the run view on a chosen email, nothing saved | M6 | IL-6 |
| What exactly was it fed, and why did it decide that? | The run view from any judgement, brief line or answer: rows pushed, pulled and cut, the reason, each row linking to the Memory page | M6 | IL-7, IL-8 |
| What have the agents done today? | Activity: runs, changes, Undo | M6, M4 | IL-9 |
| What isn't it sure of? | Posty asks in passing, 2–3 at a time, at the end of a reply about something else | M9, M3 | IL-30 |
| What does it keep getting wrong? | Feedback dashboard [round 2] | M10, M5 credit | IL-29, IL-16 |

One run view serves Try it, What it was fed and Why.

---

## 12. What changes in code

| Module | Change | Files |
|---|---|---|
| M3 Memory | `preferences` → `memory`; the other stores move in by §4's table; `write_memory` with the quote check for every kind; `resolve`; one table of per-run limits | migration, `personalization.py`, `memory.py`, `facts.py`, `tools.py` |
| M4 Feedback | `interaction_events` → `feedback` + `refs`; the old feedback tables move in; one row per action with its turn | migration, `personalization.py`, `feedback.py`, `briefs.py`, `runtime.py` |
| M5 Recall | `recall(agent file, input)`; semantic index `memory` kind; cut rows recorded; credit [round 2] | new `recall.py`; `modules/semantic` |
| M6 Context | Agent files' `context:` and `memory:`; no agent names in the builder; `turn` on `model_calls` and `tool_calls`, rows pushed and cut in the call's record; the "noted" guard (`PromisedMemory`) names `write_memory`; the context hash reads `memory` | `knowledge.py`, `prompts_builder.py`, `signals.py`, `mail_agent.task_for`, `gateway.py`, `context.py`, `tools.py` (`tool_calls`), `builtin_plugins/*/agents/*.md` |
| Tools | `read_memory`, `write_memory`, `read_feedback`; the old write tools go; `/remember`'s line names `write_memory` | `tools.py`, `work_tools.py`, `chat_entries.py`, agent files |
| M7 / M8 output | Reader per field; `category`, `learned` removed; `groups` moved; `in_priority` | `tools.py` (`_RecordTriage`), `mail.md` |
| M9 Posty asks | Picks 2–3; `ask_user` with choices; once a day counted in code | `session.md`, `tools.py` |
| M10 Consolidator [round 2] | Feedback events and nightly; proposes rows; then the three-corrections rule goes | `jobs.py`, `module.py` |
| Checks | Snapshots for all seven agents, retrieval set, trace tests, reader test, migration test, one pytest file per module, one Playwright test per row | `backend/tests/`, `frontend/e2e/core/17-intelligence.spec.ts` |
