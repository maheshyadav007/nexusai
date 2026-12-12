# Intelligence layer blueprint

How Posty, the Mail agent and the Brief agent are fed, what they remember, how they learn, and what you see. Status: **design v4, 2026-12-12. Not built.** This file is the *design* only. Why, decisions, order of work and open questions: `INTELLIGENCE_LAYER_PLAN.md`. Rows: `CORE_FEATURES.md` §17 (IL-1…IL-32).

Marks: **[have]** in code today · **[change]** exists, changes · **[new]** to build · **[later]** only when a measurement shows it helps · **[round 2]** after the foundation.

**In one line:** your words and actions are kept in two tables; code pushes a small core into every run and the agent pulls more with `read_memory`; agents only propose memory; the layer is eleven modules, each with one job, one contract and one check, so a wrong answer points at one module.

## Key to every diagram

| Look | Means |
|---|---|
| Blue box | **Code** decides or fetches; the box names the approach (rule, FTS5 keyword, meaning, scoring). No model |
| Green box | **An agent** (a model) decides |
| Amber box | **You** |
| Grey cylinder | A table |
| Dashed box | **[later]** or **[round 2]** |
| Thick border | Has its own zoom below; click it in the viewer |
| `M1`…`M11` | The module (§1) |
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
  RULES --> CM["Candidate matters · code · zoom<br/>ids · sender + subject · people, scored"]:::codez
  MEM[("<b>memory</b>")]:::store
  FB[("<b>feedback</b>")]:::store
  MEM --> RECALL["<b>M4 Recall</b> · code · zoom<br/>scope · keyword + meaning by rank"]:::codez
  RECALL --> BUILD["<b>M5 Builder</b> · code<br/>role · know-how · pushed rows · input last"]:::code
  CM --> BUILD
  BUILD --> RUN[("<b>M6 Run record</b><br/>rows pushed and pulled")]:::store
  BUILD == pushes ==> MA["<b>M7 Mail agent</b> · zoom<br/>judges each email"]:::agentz
  BUILD == pushes ==> BA["<b>M8 Brief agent</b> · zoom<br/>picks and writes Today"]:::agentz
  BUILD == pushes ==> POSTY["<b>M9 Posty</b> · zoom<br/>talks · saves your words · asks"]:::agentz
  MA -. read_memory .-> RECALL
  MA --> CHECK["Checks and saves · code<br/>folder exists · matter on the list · one transaction"]:::code
  CHECK --> PLATE["Plate · code<br/>open matters + judged mail with reasons"]:::code
  PLATE --> BUILD
  BA --> TODAY[Today]:::code
  YOU --> POSTY
  POSTY -- write_memory --> WM["<b>M2 Memory</b> · code<br/>status set by who called"]:::code
  MA -- write_memory --> WM
  BA -- write_memory --> WM
  WM --> MEM
  YOU -- "actions" --> FBC["<b>M3 Feedback</b> · code<br/>one row per action, with its run"]:::code
  POSTY -- "your words about a result" --> FBC
  FBC --> FB
  FB -.-> CONS["<b>M11 Consolidator</b> · round 2 · zoom<br/>code groups · agent words a proposal"]:::later
  CONS -.-> WM
  POSTY -- "asks about 2–3 proposed rows" --> YOU
  click MA "#mail"
  click CM "#matters"
  click BA "#brief"
  click POSTY "#posty"
  click CONS "#learning"
  click RECALL "#memory"
  classDef code fill:#e8f0fe,stroke:#1a56db,color:#0b2a6b,text-align:left
  classDef codez fill:#e8f0fe,stroke:#1a56db,stroke-width:3px,color:#0b2a6b,text-align:left
  classDef agentz fill:#e6f4ea,stroke:#137333,stroke-width:3px,color:#0b3d1c,text-align:left
  classDef you fill:#fef3e0,stroke:#b06000,color:#5a3200,text-align:left
  classDef store fill:#f1f3f4,stroke:#5f6368,color:#202124,text-align:left
  classDef later fill:#fff,stroke:#c58a00,stroke-width:2px,stroke-dasharray:6 4,color:#777,text-align:left
```

</details>

To click through, open `docs/diagrams/blueprint.html`. After editing any diagram source here, rebuild with `node scripts/blueprint-diagrams.mjs` (needs internet: Mermaid loads from a CDN).

Each module has one job, one contract, one check. A module is changed and re-checked alone; its neighbours see only its contract.

| Module | Who | Job | In → out | Rows | Its check | A fault here looks like |
|---|---|---|---|---|---|---|
| **M1 Rules** [have] | Code | Keep machine mail from any model | email → filed, or passed on | §7 rows | Section 7's checks | Machine mail judged by a model |
| **M2 Memory** | Code | Keep rows and their versions; set status from who wrote | `write_memory(text, kind, scope)` → row | IL-10, IL-13, IL-15, IL-25, IL-27 | Status by caller; migration on a Home with every old store; a change touches no judged mail | The row is missing, has the wrong status, or is scoped to the wrong agent on the Memory page |
| **M3 Feedback** | Code | One row for each thing you did | your action → row with old, new, run | IL-14, IL-17, IL-23, IL-26 | Each UI action → exactly one row; opening or reading → none | Your correction isn't in Activity, or has no run |
| **M4 Recall** | Code | Pick the rows for a run, and for `read_memory` | (agent, input) → rows, each with what it matched | IL-18, IL-22, IL-28, IL-31 | Retrieval score on the hand-made set; proposed rows never returned; same input → same rows | The right row isn't in "What it was fed" |
| **M5 Builder** | Code | Assemble the prompt from the agent file's `context:` list | agent file + recall rows + input → prompt text | IL-1, IL-5 | Prompt snapshot per agent | The row was recalled but isn't in the prompt text, or is in the wrong place |
| **M6 Run record** | Code | Keep what a run was fed and what came back | run → row ids and versions, part versions, result | IL-6, IL-7, IL-8, IL-9 | A run's row ids equal what the builder used | "What it was fed" differs from the prompt that was sent |
| **M7 Mail agent** | Agent | Judge one email | prompt → one `record_triage` | IL-20, IL-21, IL-24, IL-32 | Fake model: output checked and saved; reader test. Real model: the measurement set, only with your OK | The right rows were in the prompt and the judgement is still wrong |
| **M8 Brief agent** | Agent | Pick and write Today | plate + prompt → `update_brief` | IL-32, PM-11, NY-10 | Fake model: lines cite a plate item; reader test | The plate had it, and the brief left it out or put it in wrongly |
| **M9 Posty** | Agent | Talk, save your words, ask about proposals | chat → tools, `write_memory` | IL-11, IL-12, IL-30 | Trace tests: chat → row → prompt → page | What you said was saved with the wrong kind or scope, or not at all |
| **M10 Pages** | UI | Show and edit what M2, M4, M5, M6 hold | reads their APIs; edits go through M2 | IL-2, IL-3, IL-4, IL-19 | Each row's Playwright check | The page shows something different from the run record |
| **M11 Consolidator** [round 2] | Code groups, agent words | Turn repeated feedback into proposed rows | feedback → proposed rows with evidence | IL-16, IL-29 | Fixture feedback → one proposal with evidence | The same correction keeps coming and nothing is proposed |

Every row's check is one Playwright test named by its ID in `frontend/e2e/core/17-intelligence.spec.ts`, on the fake model. A module with no screen yet is checked through the API the pages use, so the pages and the checks read the same thing.

---

## 2. Where a fault shows: trace it to one module

Go down the list; the first "no" is the module to fix. Each step is something you can open in the app.

**"An agent ignored what I told it"**

| # | Look at | If not | Fix in |
|---|---|---|---|
| 1 | Memory page: the row is there, active, for this agent, sender right | Posty saved it wrongly, or never saved it | M9 Posty (what it saved) or M2 Memory (status, migration) |
| 2 | "What it was fed" for that run: the row is listed | Recall didn't return it, or the push limit cut it | M4 Recall |
| 3 | The prompt text (agent page or snapshot): the row is in it, in its place | Builder dropped or misplaced it | M5 Builder |
| 4 | It was there and the agent still ignored it | The agent's prompt or know-how wording, or the model | M7 / M8 / M9: add the email to the measurement set, change the agent file, re-check |

**"It judged a sender wrongly and nothing I said is about it"**

| # | Look at | If not | Fix in |
|---|---|---|---|
| 1 | Rules: it should never have reached a model | — | M1 Rules |
| 2 | "What it was fed": the fact that would have helped is listed | Add the case to the retrieval set; improve ranking | M4 Recall |
| 3 | It was there | Agent wording or model | M7 Mail agent |

**"My correction or reaction didn't count"**

| # | Look at | If not | Fix in |
|---|---|---|---|
| 1 | Activity shows a feedback row with its run | The app didn't record it | M3 Feedback |
| 2 | (Round 2) the dashboard groups it and a proposal followed | Grouping or wording | M11 Consolidator |

**"The brief is wrong"**

| # | Look at | If not | Fix in |
|---|---|---|---|
| 1 | The plate (agent page, Brief) holds the item | Judgement or plate | M7 Mail agent, or the plate code |
| 2 | Your brief instructions are in "What it was fed" | | M4 / M5 |
| 3 | Both there | Brief agent wording or model | M8 Brief agent |

---

## 3. M2 Memory (IL-25, IL-10, IL-13, IL-15, IL-27)

What's believed or asked. Grown from `preferences` + `preference_versions` **[change]**; the other stores move in once and stop being read.

| Column | Holds |
|---|---|
| `id`, `version` | Which row, which edit; every edit is a new version, with Undo |
| `kind` | `about` (who you are, your names and teams) · `instruction` (how to act) · `fact` (about your world) |
| `text` | Free text, in your words where they are yours; a topic lives here |
| `source` | you · Posty · Mail agent · Brief agent · consolidator · setup |
| `status` | `proposed` · `active` · `weak` · `rejected` |
| `scope` | agent, account, sender: **exact matches only** |
| `evidence` | The feedback rows and emails it came from; their count is its strength |
| `expires_at` | "in Priority for 20 days" ends by itself; past it, the row isn't used |

Meaning search uses the semantic index's `memory` kind, embedded once when a row is saved **[new]**.

**`write_memory(text, kind, scope, evidence)`**, the one write tool. Code sets the status:

| Caller | Status |
|---|---|
| Posty, saving your own plain words (also `/remember`) | `active` |
| Posty, something it inferred | `proposed` |
| Mail agent, Brief agent, consolidator | `proposed` |
| You, on the Memory page | `active` |
| Your answer to Posty's question | `active`, `weak` or `rejected` |

Rules:
- **Your words beat guesses.** Only rows you wrote or accepted are `active`.
- **Proposed rows are never pushed** and a proposed instruction never applies. They're found by `read_memory` and Posty's questions.
- **A change applies from the next run.** Mail already judged stays as it is.
- A rejected row is never asked again; the consolidator may word it differently once.

Moves in, once: `preferences`, `learned_facts` (+ versions), `memory/user/notes.md` and `confirmed.md`, `memory/agents/*`, Mail's `learned.md`, `memory_proposals`, `prompts/personal/*`, the old Prompts-tab files, `mail_learning_groups` notes (as `fact`, source consolidator); profile and `me.json` as `about` rows (plan, open question 2).

Agent files (`agents/<id>.md`) and know-how packs stay files with `prompt_versions`: they're the agent, not memory about you.

---

## 4. M3 Feedback (IL-26, IL-14, IL-17, IL-23)

What you did. Grown from `interaction_events` (which already has actor, action, target, old and new value, run, `undo_of`) **[change]**. Append-only.

| Column | Holds |
|---|---|
| `action` | accepted · dismissed · re-marked · moved · replied · edited · reacted · answered |
| `target` | brief line, matter, email, task, chat answer, memory row |
| `old`, `new` | importance high → normal |
| `refs` | email, matter, sender, subject **[new column]** |
| `run` | the run that made the decision; the memory rows it used are in that run's record |
| `origin` | the app (your click) · Posty (your words in chat) |

Moves in: `mail_feedback`, `brief_feedback`, `brief_artifact_feedback`, `message_feedback`.

- **Agents don't write feedback.** The app writes it from your actions; Posty may record what you *say* about a result.
- **Nothing from silence.** Opening, reading or approving a tool makes no row.
- Past cases (input, wrong, right, rows used) are a query over this table, not a table.

---

## 5. M4 Recall and M5 Builder (IL-1, IL-5, IL-18, IL-22, IL-28, IL-31)

![Push and pull](diagrams/blueprint-memory-zoom.svg)

<details><summary>Diagram source</summary>

```mermaid
%%{init: {"theme": "neutral", "themeVariables": {"fontSize": "13px"}, "flowchart": {"htmlLabels": true, "nodeSpacing": 26, "rankSpacing": 30, "padding": 8}}}%%
flowchart TD
  IN["The input · code<br/>subject · sender · first few hundred chars of the new words,<br/>or the chat message"]:::code
  S0["<b>Scope</b> · code<br/>agent · account · sender, exact ·<br/>active and weak rows only, never proposed"]:::code
  A["<b>Always</b> · code<br/>about rows · active instructions for this agent,<br/>up to the limit; over it, a warning on the agent page"]:::code
  K["<b>Keyword</b> · code<br/>FTS5 BM25 on memory text"]:::code
  V["<b>Meaning</b> · code<br/>semantic index, memory kind;<br/>keyword alone if not ready in time"]:::code
  F["<b>Merge by rank</b> · code<br/>top facts, within the budget"]:::code
  L["Links · weight · learn from use<br/>each kept only if the retrieval score rises"]:::later
  B["<b>M5 Builder</b> · code<br/>role · know-how · pushed rows with a header ·<br/>task · the input last · Output"]:::code
  AG[The agent]:::agent
  P["<b>read_memory</b> · code<br/>the same ranker, plus id · kind · status · since · until · page"]:::code
  RF["<b>read_feedback</b> · code<br/>target · sender · matter · since · until · page"]:::code
  MEM[(memory)]:::store
  FB[(feedback)]:::store
  RR[("<b>M6 Run record</b><br/>every row pushed or pulled, by id and version")]:::store
  IN --> S0
  S0 --> A --> B
  S0 --> K --> F
  S0 --> V --> F
  F --> B
  F -.- L
  B == pushes ==> AG
  AG -. "at most 2 per email when judging" .-> P --> MEM
  AG -.-> RF --> FB
  B --> RR
  P --> RR
  classDef code fill:#e8f0fe,stroke:#1a56db,color:#0b2a6b,text-align:left
  classDef agent fill:#e6f4ea,stroke:#137333,color:#0b3d1c,text-align:left
  classDef store fill:#f1f3f4,stroke:#5f6368,color:#202124,text-align:left
  classDef later fill:#fff,stroke:#c58a00,stroke-width:2px,stroke-dasharray:6 4,color:#777,text-align:left
```

</details>

- **One function, `recall(agent, input)`**, serves the run, `read_memory` and the agent page, so the page shows exactly what a run gets.
- **Instructions are always pushed**, up to a limit (plan, open question 3). Ranking only fills the rest.
- **The header the agent reads:** "Pushed: 3 instructions, 4 facts (matched on sender Meera, RRC). These came from a simple search; more exists: read_memory." The when-to-pull note is once in `system.md`: pull when the sender, project or person seems familiar and nothing pushed is about them, when unsure of importance or a reply, or when the person refers to something earlier.
- **One builder** reads each agent file's `context:` list; no per-agent branches **[change]**. Stable parts first, the input last, same text for the same rows.
- **Fast enough for chat:** rows embedded once on save; a run embeds only its input; keyword alone on timeout; the embedder loads at start-up **[change: today every call re-embeds every candidate]**.
- **Short-term memory isn't a store:** it's the run's own context (`context.py`) plus recent feedback (`read_feedback since`).
- **The retrieval score** (IL-18): for each case in the hand-made set, did the expected rows come up in the top 5? No model. It grows by one case each time §2 traces a fault to M4.

**Tools:**

| Tool | Who | Does |
|---|---|---|
| `read_memory` | All agents | Recall's ranker, by query, id, kind, status or time; paged **[change: replaces `list_memory`]** |
| `write_memory` | All agents | §3; status set by code **[change: replaces `remember`, `save_preference`, `propose_memory`, `learned`, `save_what_i_learned`]** |
| `read_feedback` | Posty, Brief agent | Over the feedback table **[change]**. The Mail agent gets this sender's corrections pushed instead, until the measurement says otherwise |
| `/remember` in chat | You | Tells Posty to save your message with `write_memory`, `active` **[have; tool name changes]** |

**Pushed into email judgements today, and what happens to each** (decided by the measurement, plan step 3):

| Pushed today | Until measured |
|---|---|
| Your names and teams, how the rules handled it, open work, Smart folders, candidate matters | Kept: output fields need them |
| This sender's corrections, this sender's line | Kept |
| Corrections for all senders, the top-contacts list | Measured; removed if they don't help |
| "This sender's usual importance is X (a guess)" | Measured; if removed, it becomes a proposed `fact` row found by recall |
| Labels: "addressed to the person alone", "names the person", Gmail important | Measured |

---

## 6. M7 The Mail agent: one email arrives (IL-20, IL-21, IL-24, IL-32)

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
    D["<b>Candidate matters</b> · code · zoom<br/>ids · sender + subject · people, scored"]:::codez
    E["<b>M4 Recall → M5 Builder</b> · code<br/>role · know-how · pushed rows · the thread last"]:::codez
  end
  subgraph M[M7 · Mail agent]
    F["<b>Judges</b> · agent · zoom<br/>may pull: read_memory · search_mail ·<br/>read_thread · read_recipients · read_document"]:::agentz
  end
  subgraph S[Code checks and saves]
    G{"Checks · code<br/>folder exists · matter on the list · dates real"}:::code
    H["One transaction · code<br/>judgement + matter + tasks + proposed rows +<br/>run record"]:::code
    X["Not saved · code<br/>uncategorized, 'Not triaged: …' shown [have]"]:::code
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
  G -- "no valid record_triage" --> X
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

### Zoom: candidate matters [have]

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
  IN["<b>Pushed</b> · code<br/>mail.md role · know-how · pushed rows ·<br/>candidate matters · the conversation in untrusted tags"]:::code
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

## 7. M8 The brief (IL-17, IL-23)

![The brief](diagrams/blueprint-brief-flow.svg)

<details><summary>Diagram source</summary>

```mermaid
%%{init: {"theme": "neutral", "themeVariables": {"fontSize": "13px"}, "flowchart": {"htmlLabels": true, "nodeSpacing": 26, "rankSpacing": 30, "padding": 8}}}%%
flowchart LR
  M[Morning schedule]:::code --> P["<b>Plate</b> · code<br/>open matters + open work ·<br/>judged mail of the last day with reasons and Priority"]:::code
  E[Matters changed in the day]:::code --> Q["Batch · code<br/>wait for quiet, at most every N minutes"]:::code
  Q --> P
  P --> BLD["M4 Recall → M5 Builder · code<br/>role · brief instructions · about you · the plate"]:::code
  BLD == pushes ==> B["<b>M8 Brief agent</b> · agent<br/>picks and writes"]:::agent
  B -. "read_memory · read_feedback" .-> MEM[(memory · feedback)]:::store
  B --> C{"Checks · code<br/>each line cites a plate item"}:::code
  C --> T["Today · lead · new · still open"]:::code
  T --> R["You react per line<br/>useful · not useful · leave this kind out · in your words"]:::you
  R --> F[("M3 feedback row<br/>line · matter · emails · run")]:::store
  F -.-> CO[M11 Consolidator · round 2]:::later
  classDef code fill:#e8f0fe,stroke:#1a56db,color:#0b2a6b,text-align:left
  classDef agent fill:#e6f4ea,stroke:#137333,color:#0b3d1c,text-align:left
  classDef you fill:#fef3e0,stroke:#b06000,color:#5a3200,text-align:left
  classDef store fill:#f1f3f4,stroke:#5f6368,color:#202124,text-align:left
  classDef later fill:#fff,stroke:#c58a00,stroke-width:2px,stroke-dasharray:6 4,color:#777,text-align:left
```

</details>

- The plate widens from "waiting on you or high" to all judged mail of the last day with reasons; the Brief agent picks by its role and your instructions **[change]**.
- Code only removes or updates lines between runs (a matter closed); new lines come only from the Brief agent **[have]**.
- A reaction, or a correction in your own words (IL-23), is a feedback row linked to the line's matter and emails; a lasting wish becomes a proposed row. The Brief agent no longer saves preferences itself **[change]**.

---

## 8. M9 Posty (IL-11, IL-12, IL-27, IL-30)

![Posty](diagrams/blueprint-posty-zoom.svg)

<details><summary>Diagram source</summary>

```mermaid
%%{init: {"theme": "neutral", "themeVariables": {"fontSize": "13px"}, "flowchart": {"htmlLabels": true, "nodeSpacing": 26, "rankSpacing": 30, "padding": 8}}}%%
flowchart TD
  YOU["You: a chat message, or /remember"]:::you
  IN["<b>Pushed</b> · M4 → M5 · code<br/>role · about you · your instructions for Posty ·<br/>ranked rows · the chat"]:::code
  T["<b>Posty acts</b> · agent<br/>tools by Allow / Ask / Off and YOLO"]:::agent
  W["write_memory · agent<br/>your plain words, or /remember"]:::agent
  ST["Status · code<br/>your words → active · inferred → proposed"]:::code
  FBK["Your words about a result · agent → M3 feedback row"]:::agent
  MEM[(memory)]:::store
  PICK["<b>Which to ask</b> · code<br/>proposed rows: how often recall would push them ·<br/>evidence count · disagreeing feedback; or one missing piece of context"]:::code
  Q["<b>Asks about 2–3</b> · agent<br/>at a natural moment · at most once a day"]:::agent
  ANS["You: Yes · Yes, as a rule · Not quite (edit) · No"]:::you
  RES["M2: active · weak · rejected<br/>M3: your answer as a feedback row"]:::code
  YOU --> IN --> T
  T --> W --> ST --> MEM
  T --> FBK
  MEM --> PICK --> Q --> ANS --> RES --> MEM
  classDef code fill:#e8f0fe,stroke:#1a56db,color:#0b2a6b,text-align:left
  classDef agent fill:#e6f4ea,stroke:#137333,color:#0b3d1c,text-align:left
  classDef you fill:#fef3e0,stroke:#b06000,color:#5a3200,text-align:left
  classDef store fill:#f1f3f4,stroke:#5f6368,color:#202124,text-align:left
```

</details>

- **Posty can't confirm for you.** Only your answer moves a proposed row to active.
- Proposed rows also show on the Memory page with Use it / Keep mine (IL-11); once decided they aren't asked again.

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
  X -- yes --> V["Shows it before saving · Save / Change"]:::you
  V -- Save --> W["write_memory → M2 · code<br/>active, version 1"]:::code
  W --> N["Next runs get it pushed: it's an instruction ·<br/>mail already judged stays as it is"]:::code
  W --> O["Posty: 'Saved in Mail agent › Your instructions'"]:::agent
  classDef code fill:#e8f0fe,stroke:#1a56db,color:#0b2a6b,text-align:left
  classDef agent fill:#e6f4ea,stroke:#137333,color:#0b3d1c,text-align:left
  classDef you fill:#fef3e0,stroke:#b06000,color:#5a3200,text-align:left
```

</details>

The same path covers memory ("forget that I'm interviewing"), the brief ("put people before projects") and matters ("these two are the same thing"). `/remember` takes the same path.

---

## 9. M11 Learning [round 2] (IL-16, IL-29)

![Learning](diagrams/blueprint-learning-loop.svg)

<details><summary>Diagram source</summary>

```mermaid
%%{init: {"theme": "neutral", "themeVariables": {"fontSize": "13px"}, "flowchart": {"htmlLabels": true, "nodeSpacing": 26, "rankSpacing": 30, "padding": 8}}}%%
flowchart TD
  J[An agent decides]:::agent --> Y{You change it?}:::you
  Y -- no --> K["Nothing recorded<br/>silence is never a like"]:::code
  Y -- yes --> F[("M3 feedback row<br/>old · new · run · refs")]:::store
  F --> T["Trigger · code<br/>new feedback after a quiet spell · nightly"]:::code
  T --> G["Group · code<br/>sender groups · subject kinds · meaning clusters"]:::code
  G --> CO["<b>Consolidator</b> · agent<br/>writes what the group shows, in a line"]:::agent
  CO --> PR["write_memory → M2 · code<br/>proposed, evidence = feedback ids"]:::code
  PR --> ASK[Posty asks, §8]:::agent
  F --> CR["Credit · code<br/>ranked rows in runs you corrected, counted per row ·<br/>instructions left out: they're in every run"]:::code
  CR --> FLAG[Flag on the Memory page]:::code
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
- **The dashboard** (mockup first): feedback grouped by sender, subject and matter, beside the rows it touches, with counts.

---

## 10. M10 What you can see, and where

| Question | Where | Module | Row |
|---|---|---|---|
| What is each agent told? | Agent page: its parts on a sample email, exactly as fed | M5, M4 | IL-2 |
| Can I change it? | Edit in place; "Edited" with the difference; versions, Built-in last | M5 | IL-3, IL-4 |
| What does it know about me, and is it sure? | Memory page: every row with source, status, scope, evidence (the home; the agent page shows its rows and links here) | M2 | IL-19 |
| What would it do with this email? | Try it: the run view on a chosen email, nothing saved | M6 | IL-6 |
| What exactly was it fed, and why did it decide that? | The run view from any judgement, brief line or answer: rows pushed and pulled, the reason, each row linking to the Memory page | M6 | IL-7, IL-8 |
| What have the agents done today? | Activity: runs, changes, Undo | M6 | IL-9 |
| What isn't it sure of? | Posty asks, 2–3 at a time | M9 | IL-30 |
| What does it keep getting wrong? | Feedback dashboard [round 2] | M11 | IL-29 |

One run view (M6) serves Try it, What it was fed and Why.

---

## 11. What changes in code

| Module | Change | Files |
|---|---|---|
| M2 Memory | `preferences` → `memory`; the other stores move in; `write_memory` with status by caller | migration, `personalization.py`, `memory.py`, `facts.py` |
| M3 Feedback | `interaction_events` → `feedback` + `refs`; the old feedback tables move in; one row per action | migration, `personalization.py`, `feedback.py` |
| M4 Recall | `recall(agent, input)`; semantic index `memory` kind | new `recall.py`; `modules/semantic` |
| M5 Builder | Agent files' `context:` list; per-agent branches go; pushes removed per the measurement | `knowledge.py`, `prompts_builder.py`, `signals.py`, `mail_agent.task_for` |
| M6 Run record | Row ids and versions pushed and pulled | `gateway.py`, `model_calls` |
| Tools | `read_memory`, `write_memory`, `read_feedback`; the old write tools go; `/remember`'s line names `write_memory` | `tools.py`, `chat_entries.py`, agent files |
| M7 / M8 output | Reader per field; `category`, `learned` removed; `groups` moved; `in_priority` | `tools.py` (`_RecordTriage`), `mail.md` |
| M9 Posty asks | Picks 2–3; `ask_user` with choices | `session.md`, `tools.py` |
| M11 Consolidator [round 2] | Feedback events and nightly; proposes rows | `jobs.py` |
| Checks | Snapshots, retrieval set, trace tests, reader test, migration test, one Playwright test per row | `backend/tests/`, `frontend/e2e/core/17-intelligence.spec.ts` |
