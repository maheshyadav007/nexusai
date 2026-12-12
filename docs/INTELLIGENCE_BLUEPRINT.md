# Intelligence layer blueprint

How Posty, the Mail agent and the Brief agent are fed, what they remember, how they learn, and what you see. Status: **design v3, 2026-12-12: one memory table, one feedback log, push a small core and pull the rest. Not built.** v1 and v2 are kept at git tags `intelligence-plan-v1` and `intelligence-plan-v2`; what changed and why is in `INTELLIGENCE_LAYER_PLAN.md` §1. Feature rows: `CORE_FEATURES.md` §17 (IL-1…IL-32).

Marks: **[have]** exists in code today · **[change]** exists, changes · **[new]** to build · **[later]** only when a check shows it's needed.

**The layer in one line:** the person's words and actions are kept in two tables; code pushes a small, relevant core into every run; the agent pulls more when it needs it; agents return typed results and only *propose* memory; a consolidator turns repeated feedback into proposals, and Posty asks the person to settle them.

## Key to every diagram

| Look | Means |
|---|---|
| Blue box | **Code** decides or fetches. The box names the approach (rule, FTS5 keyword, meaning, scoring). No model. |
| Green box | **An agent** (a model) decides. |
| Amber box | **You**, the person. |
| Grey cylinder | A table. |
| Dashed amber box | **[later]**: planned, built only when a check shows it helps. |
| Thick border | Has its own zoom below; click it in the viewer. |
| `==>` thick arrow | Code **pushes** into a run. |
| `-.->` dashed arrow | The agent **pulls** with a tool, when it decides to. |

---

## 1. The whole picture

![The whole picture](diagrams/blueprint-overview.svg)

<details><summary>Diagram source</summary>

```mermaid
%%{init: {"theme": "neutral", "themeVariables": {"fontSize": "13px"}, "flowchart": {"htmlLabels": true, "nodeSpacing": 28, "rankSpacing": 34, "padding": 10}}}%%
flowchart TD
  YOU["<b>You</b><br/>• chat with Posty<br/>• accept · dismiss · re-mark<br/>• answer Posty's questions"]:::you
  NEW[New mail]:::code
  NEW --> RULES["<b>Rules</b> · code<br/>header rules · Exact folders ·<br/>Hide from AI"]:::code
  RULES --> RECALL["<b>recall</b> · code · zoom §3<br/>scope filter · keyword · meaning ·<br/>a small core, logged by id"]:::codez
  MEM[("<b>memory</b><br/>facts · instructions · about you ·<br/>patterns · proposed → confirmed")]:::store
  FB[("<b>feedback</b><br/>every action you take,<br/>linked to mail, matter, run, rows used")]:::store
  MEM --> RECALL
  RECALL == pushes ==> MA["<b>Mail agent</b> · zoom §4<br/>judges each email ·<br/>Priority · matter · draft"]:::agentz
  MA -. recall_memory · read_feedback .-> MEM
  MA --> CHECK["<b>Checks and saves</b> · code<br/>valid folder · matter on the list ·<br/>one transaction"]:::code
  CHECK --> MAT[("<b>Matters</b> · zoom §4a")]:::storez
  CHECK --> PRI[Priority · Needs you]:::code
  MAT --> PLATE["<b>Plate</b> · code<br/>open matters + judged mail with reasons"]:::code
  PLATE == pushes ==> BA["<b>Brief agent</b> · zoom §5<br/>picks and writes Today"]:::agentz
  RECALL == pushes ==> BA
  BA --> TODAY[Today]:::code
  YOU --> POSTY["<b>Posty</b> · zoom §6<br/>talks · the only writer ·<br/>asks about proposals"]:::agentz
  RECALL == pushes ==> POSTY
  POSTY -- "remember: your words, active" --> MEM
  YOU -- "actions, recorded by the app" --> FB
  FB --> CONS["<b>Consolidator</b> · zoom §7<br/>groups by sender · subject · meaning<br/>proposes rows"]:::agentz
  CONS -- proposed --> MEM
  MA -- propose_memory --> MEM
  BA -- propose_memory --> MEM
  POSTY -- "asks 2–3 · you settle" --> YOU
  click MA "#mail"
  click MAT "#matters"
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
  classDef storez fill:#f1f3f4,stroke:#5f6368,stroke-width:3px,color:#202124,text-align:left
```

</details>

To click through, open `docs/diagrams/blueprint.html`: the overview with every zoom below it. After editing any diagram's source here, rebuild the pictures and the viewer with `node scripts/blueprint-diagrams.mjs` (needs internet: Mermaid loads from a CDN).

Who does what:

| Job | Who | How |
|---|---|---|
| Keep machine mail from any model | Code | Header rules, Exact folders, Hide from AI **[have]** |
| Choose what a run is told | Code | `recall`: scope, keyword, meaning; a fixed budget (§3) **[new]** |
| Find more when it's missing | The agent | `recall_memory`, `read_feedback` (§3) **[change]** |
| Judge an email, write the brief, answer you | The agent | Typed results: `record_triage`, `update_brief`, Posty's tools |
| Check and save a result | Code | Valid names, matter on the list, real dates; one transaction **[have]** |
| Record what you did | Code | A `feedback` row for every action (§2) **[new]** |
| Turn repeated feedback into a proposal | The consolidator agent, grouped by code | §7 **[new]** |
| Save memory as active | Only Posty (your plain words) or you | `remember`; answering Posty's question **[change]** |

---

## 2. Two tables: memory and feedback (IL-25, IL-26)

Everything the agents know about you, and everything you did, lives in two tables. Mail, matters, tasks and folders stay product data in their own tables; memory and feedback point at them.

**`memory`: what's believed or asked.** Rows change; every change is a new version, with Undo. **[new]**

| Column | Holds |
|---|---|
| `id`, `version` | Which row, which edit |
| `kind` | `about` (who you are, your names and teams) · `instruction` (how to act) · `fact` (about your world) · `pattern` (from the consolidator) |
| `text` | Free text, in your words where they are yours |
| `source` | you · Posty · Mail agent · Brief agent · consolidator · setup |
| `status` | `proposed` · `active` · `weak` · `rejected` · `expired` |
| `scope` | agent, account, sender, topic: **hard filters only**, never relevance |
| `strength` | How much evidence: rises each time the same thing is seen again |
| `evidence` | The feedback rows (and emails) it came from |
| `expires_at` | "in Priority for 20 days" ends by itself |
| `embedding` | For finding it by meaning |

**`feedback`: what happened.** Append-only, never edited. **[new]**

| Column | Holds |
|---|---|
| `action` | accepted · dismissed · re-marked · moved · replied · edited · reacted · thumbs · confirmed · rejected |
| `target` | brief line, matter, email, task, chat answer, memory row |
| `old`, `new` | importance high → normal |
| `refs` | email, matter, sender, subject |
| `run` | the agent run that made the decision |
| `memory_ids` | **the memory rows that run was given or pulled**: how a row gets credit or blame |
| `source` | the app (your click) · Posty (your words in chat) |

Rules:
- **Your words beat guesses.** Only rows you wrote or accepted are `active` instructions. Everything inferred starts `proposed`.
- **Agents don't write feedback.** It's evidence of what *you* did; the app writes it from your actions. Posty may also record what you *say* about a result in chat.
- **Nothing learned from silence.** Not opening mail, a read flag or approving a tool is not feedback.

What moves in, once, and stops being read:

| Into `memory` | Into `feedback` |
|---|---|
| `preferences` + `preference_versions`, `learned_facts` + versions, `memory/user/notes.md` and `confirmed.md`, `memory/agents/*`, Mail's `learned.md`, `memory_proposals`, `prompts/personal/*`, `prompts/agents/*` (old Prompts tab), `profile` about-you text and `me.json` as `about` rows, `mail_learning_groups` notes as `pattern` rows | `mail_feedback`, `brief_feedback`, `brief_artifact_feedback`, `message_feedback`, `interaction_events` |

Agent files (`agents/<id>.md`: role, then `## Output`) and know-how packs stay files with `prompt_versions`. They're the agent, not memory about you.

---

## 3. Push a small core, pull the rest (IL-28, IL-31)

![Push and pull](diagrams/blueprint-memory-zoom.svg)

<details><summary>Diagram source</summary>

```mermaid
%%{init: {"theme": "neutral", "themeVariables": {"fontSize": "13px"}, "flowchart": {"htmlLabels": true, "nodeSpacing": 26, "rankSpacing": 30, "padding": 8}}}%%
flowchart TD
  IN["The input<br/>subject · sender · first few hundred chars of the new words"]:::code
  subgraph PUSH[Pushed by code, every run, fixed budget]
    direction TB
    S0["<b>0 · Scope</b> · code<br/>this agent · account · sender, then domain, then group"]:::code
    S1["<b>Always</b> · code<br/>about rows · active instructions for this agent and scope"]:::code
    S2["<b>1 · Keyword</b> · code<br/>FTS5 BM25 on memory text"]:::code
    S3["<b>2 · Meaning</b> · code<br/>semantic index; merged with keyword by rank"]:::code
    S4["<b>3 · Links</b> · code<br/>rows tied to this sender or matter first"]:::later
    S5["<b>4 · Weight</b> · code<br/>confirmed › weak › proposed · strength · newer"]:::later
    S6["<b>5 · Learn from use</b> · code<br/>rows behind corrected runs sink;<br/>rows pulled for alike input rise"]:::later
    HDR["Header the agent reads:<br/>'Pushed: 3 instructions, 4 facts (matched on sender Meera, RRC).<br/>More exists: recall_memory.'"]:::code
  end
  IN --> S0 --> S1 --> S2 --> S3 --> S4 --> S5 --> S6 --> HDR
  HDR == pushes ==> AG[The agent]:::agent
  AG -. "recall_memory(query · id · kind · status · since · until · page)<br/>same ranker · at most 2 per email when judging" .-> MEM[(memory)]:::store
  AG -. "read_feedback(target · sender · matter · since · until · page)" .-> FB[(feedback)]:::store
  HDR --> RR[(Run record:<br/>every row pushed or pulled, by id and version)]:::store
  classDef code fill:#e8f0fe,stroke:#1a56db,color:#0b2a6b,text-align:left
  classDef agent fill:#e6f4ea,stroke:#137333,color:#0b3d1c,text-align:left
  classDef store fill:#f1f3f4,stroke:#5f6368,color:#202124,text-align:left
  classDef later fill:#fff,stroke:#c58a00,stroke-width:2px,stroke-dasharray:6 4,color:#777,text-align:left
```

</details>

- **Instructions are always pushed.** "Never put PLM in my brief" never depends on the agent deciding to look. Ranking only decides which *other* rows fill the budget.
- **One function, `recall(agent, input)`**, serves the run, the pull tool and the agent page, so the page shows exactly what a run gets.
- **The agent is told what it got and when to pull** (once, in `system.md`, so every agent knows): the pushed notes came from a simple search; call `recall_memory` when the sender, project or person seems familiar but nothing above is about them, when unsure of importance or a reply, or when the person refers to something earlier; `read_feedback` shows what they did with similar mail.
- **Steps 3–5 are kept only if the retrieval score rises** (§7). Two things are left out: a model re-ranking memory per email (too slow and costly) and a model rewriting the query.
- **Fast enough for chat.** Rows are embedded once when saved; a run embeds only its input and compares it against stored vectors. If meaning isn't ready within a short timeout, `recall` uses keyword alone. The embedder loads at start-up. **[change: today every call re-embeds every candidate]**
- **Short-term memory isn't a store.** It's the run's own context (trimmed by `context.py`) plus a recent window of `feedback` (`since`).

Tools, by who has them:

| Tool | Who | Does |
|---|---|---|
| `recall_memory` | All agents | Keyword + meaning, by id, by time; paged **[change: replaces `list_memory`]** |
| `read_feedback` | All agents | Over the one feedback table **[change]** |
| `remember(text, kind, scope)` | **Posty only** | Your plain words, saved `active`; says where it went **[change: replaces `remember` + `save_preference`]** |
| `propose_memory(text, kind, scope, evidence)` | Mail, Brief, consolidator | Always `proposed` **[new: replaces `learned`, `save_what_i_learned`, their `save_preference`]** |
| Recording feedback | App code; Posty for your words in chat | Not a tool the other agents have |

---

## 4. One email arrives

![One email arrives](diagrams/blueprint-input-flow.svg)

<details><summary>Diagram source</summary>

```mermaid
%%{init: {"theme": "neutral", "themeVariables": {"fontSize": "13px"}, "flowchart": {"htmlLabels": true, "nodeSpacing": 26, "rankSpacing": 30, "padding": 8}}}%%
flowchart TD
  A[New email synced]:::code --> B
  subgraph R[1 · Rules · code]
    B["Header rules · Exact folder ·<br/>Hide from AI?"]:::code
    B1[Filed by rule, or kept from the AI]:::code
  end
  subgraph P[2 · Code prepares]
    D["<b>Candidate matters</b> · code · zoom §4a<br/>ids · sender + subject · people, scored"]:::codez
    E["<b>recall</b> · code · §3<br/>role · know-how · pushed core · the thread last"]:::codez
  end
  subgraph M[3 · Mail agent]
    F["<b>Judges</b> · agent · zoom §4b<br/>may pull: recall_memory · read_feedback ·<br/>search_mail · read_thread"]:::agentz
  end
  subgraph S[4 · Code checks and saves]
    G["Checks · code<br/>folder exists · matter on the list · dates real"]:::code
    H["One transaction · code<br/>judgement + matter + tasks + proposals +<br/>run record with memory ids"]:::code
  end
  subgraph O[5 · What follows]
    I1[Proposed memory → Posty asks later, §6]:::agent
    J1[Waiting on you → Needs you · reply owed · draft]:::code
    L[Matter changed → Brief agent batch, NY-10]:::code
    Z[Lists update by event]:::code
  end
  B -- yes --> B1 --> Z
  B -- no --> D --> E --> F --> G --> H
  H --> I1
  H --> J1
  H --> L
  H --> Z
  classDef code fill:#e8f0fe,stroke:#1a56db,color:#0b2a6b,text-align:left
  classDef codez fill:#e8f0fe,stroke:#1a56db,stroke-width:3px,color:#0b2a6b,text-align:left
  classDef agent fill:#e6f4ea,stroke:#137333,color:#0b3d1c,text-align:left
  classDef agentz fill:#e6f4ea,stroke:#137333,stroke-width:3px,color:#0b3d1c,text-align:left
```

</details>

What code adds today beyond the core, and its fate (found in the code, plan §2):

| Added by code today | v3 |
|---|---|
| Your names and teams, how the rules handled it, open work, Smart folders | Kept: the output fields need them |
| Candidate matters (top 3, with why) | Kept (§4a) |
| Corrections for *all* senders (`feedback.layer`) | **Dropped**: this sender's come by recall / `read_feedback` |
| Top contacts list (same every email) | **Dropped**: this sender's line stays |
| "This sender/subject's usual importance is X (a guess)" | **Dropped as a push**: a `pattern` row, found by recall like any other, marked proposed until you confirm |
| Labels: "addressed to the person alone", "names the person", Gmail important | **Dropped unless the ablation (plan step 5) shows they help**. The agent reads From, To, Cc and the text |

### 4a. Zoom: candidate matters

![Candidate matters, as built](diagrams/blueprint-matters-zoom.svg)

<details><summary>Diagram source</summary>

```mermaid
%%{init: {"theme": "neutral", "themeVariables": {"fontSize": "13px"}, "flowchart": {"htmlLabels": true, "nodeSpacing": 26, "rankSpacing": 30, "padding": 8}}}%%
flowchart TD
  Z1["Needs something? · code<br/>waiting on you or others, high,<br/>or a task you kept · not hidden from AI"]:::code
  Z0[No matter: stays a conversation]:::code
  Z2[Already in a matter? · code]:::code
  Z3[Adds mail or sent to its timeline · code]:::code
  Z4["Facts from each conversation · code<br/>ids in subject + first 600 chars of new words ·<br/>senders · people · subjects"]:::code
  Z5["Scores open matters, last 30 days · code<br/>shared id +5 · same sender and subject +4 ·<br/>2+ same people +2 · same sender alone: AI only"]:::code
  Z6[Top 3 shown to the Mail agent, each with why]:::code
  Z8["AI picks one · agent<br/>code checks it's on the list"]:::agent
  Z9["Code sure · code<br/>5+ and next 3 behind"]:::code
  Z10["New matter · agent or code<br/>alike one linked as related, never merged"]:::agent
  Z11[("matter_threads how · why · when<br/>matter_events · Undo")]:::store
  Z1 -- no --> Z0
  Z1 -- yes --> Z2
  Z2 -- yes --> Z3
  Z2 -- no --> Z4 --> Z5 --> Z6
  Z6 --> Z8 --> Z11
  Z6 --> Z9 --> Z11
  Z6 --> Z10 --> Z11
  classDef code fill:#e8f0fe,stroke:#1a56db,color:#0b2a6b,text-align:left
  classDef agent fill:#e6f4ea,stroke:#137333,color:#0b3d1c,text-align:left
  classDef store fill:#f1f3f4,stroke:#5f6368,color:#202124,text-align:left
```

</details>

Ids come from the subject and the first 600 characters of each message's new words: a capitalised prefix with 3+ digits (ECO-1104, MODEM_NR_4519) or any number of 4+ digits (88213), years left out. **[have]**

### 4b. Zoom: the Mail agent

![The Mail agent](diagrams/blueprint-mail-agent-zoom.svg)

<details><summary>Diagram source</summary>

```mermaid
%%{init: {"theme": "neutral", "themeVariables": {"fontSize": "13px"}, "flowchart": {"htmlLabels": true, "nodeSpacing": 26, "rankSpacing": 30, "padding": 8}}}%%
flowchart TD
  IN["<b>Pushed</b> · code<br/>mail.md role · know-how · pushed core ·<br/>candidate matters · the conversation in untrusted tags"]:::code
  LOOK["<b>May pull first</b> · agent<br/>recall_memory · read_feedback · search_mail ·<br/>read_thread · read_recipients · read_document"]:::agent
  CALL["<b>Ends with one record_triage call</b> · agent"]:::agent
  OUT["<b>Typed result</b>, each field names its reader<br/>what it is · what it wants · how much it matters ·<br/>where it goes · work it makes · evidence"]:::code
  PM["propose_memory · agent<br/>replaces the free 'learned' notes"]:::agent
  IN --> LOOK --> CALL --> OUT
  CALL --> PM
  classDef code fill:#e8f0fe,stroke:#1a56db,color:#0b2a6b,text-align:left
  classDef agent fill:#e6f4ea,stroke:#137333,color:#0b3d1c,text-align:left
```

</details>

Its whole answer is one `record_triage` call (`_RecordTriage` in `modules/agent/tools.py`). Fields as built, with who reads each **(the reader test, IL-32, checks this column; a field with none is removed)**:

| Group | Field | Values | Read by |
|---|---|---|---|
| What it is | `summary` | text | Mail list, Why |
| | `facts` | list of text | Thread view (to check) |
| | `category` | folder or null | **Older duplicate of `smart_folders`: remove** |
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
| Where it goes | `matter` | listed number or null | Matters (§4a) |
| | `in_priority` + `priority_reason` **[planned, IL-24]** | bool, text | Priority, hover |
| Work it makes | `tasks`, `reminders`, `finished`, `draft` | | Tasks, reminders, Drafts |
| Evidence | `source_messages` | ids it read | Why, checks |
| Learning runs only | `groups` | ≤ 30 | **Belongs in its own setup tool: move** |
| ~~What it learned~~ | ~~`learned`~~ | | **Replaced by `propose_memory`** |

IL-20's intent fields (`kind`, `ask`, `asked_by`, `due`) are added only where a reader exists and they don't repeat a field above (`due` repeats `deadlines`, `ask` repeats `suggested_action`).

---

## 5. The brief

![The brief](diagrams/blueprint-brief-flow.svg)

<details><summary>Diagram source</summary>

```mermaid
%%{init: {"theme": "neutral", "themeVariables": {"fontSize": "13px"}, "flowchart": {"htmlLabels": true, "nodeSpacing": 26, "rankSpacing": 30, "padding": 8}}}%%
flowchart LR
  M[Morning schedule]:::code --> P["<b>Plate</b> · code<br/>open matters + open work ·<br/>judged mail with reasons and Priority"]:::code
  E[Matters changed in the day]:::code --> Q["Batch · code<br/>wait for quiet, at most every N minutes"]:::code
  Q --> P
  P == pushes ==> B["<b>Brief agent</b> · agent<br/>picks and writes"]:::agent
  RC["recall · code<br/>brief instructions · about you"]:::code == pushes ==> B
  B -. "recall_memory · read_feedback" .-> MEM[(memory · feedback)]:::store
  B --> U["update_brief · typed<br/>lead · new · still_open, each line cites its source"]:::code
  U --> T[Today]:::code
  T --> R["You react per line<br/>useful · not useful · leave this kind out · in your words"]:::you
  R --> F[(feedback row:<br/>line · matter · emails · run · memory ids)]:::store
  F --> C[Consolidator, §7]:::agent
  classDef code fill:#e8f0fe,stroke:#1a56db,color:#0b2a6b,text-align:left
  classDef agent fill:#e6f4ea,stroke:#137333,color:#0b3d1c,text-align:left
  classDef you fill:#fef3e0,stroke:#b06000,color:#5a3200,text-align:left
  classDef store fill:#f1f3f4,stroke:#5f6368,color:#202124,text-align:left
```

</details>

- The plate widens from "waiting on you or high" to all judged mail of the last day with reasons; the Brief agent picks by its role and your instructions. **[change]**
- Code only removes or updates lines between runs (a matter closed). New lines come only from the Brief agent. **[have]**
- A reaction is a feedback row linked to the line's matter and emails; the brief has no counter of its own. The Brief agent no longer saves preferences itself. **[change]**

---

## 6. Posty

![Posty](diagrams/blueprint-posty-zoom.svg)

<details><summary>Diagram source</summary>

```mermaid
%%{init: {"theme": "neutral", "themeVariables": {"fontSize": "13px"}, "flowchart": {"htmlLabels": true, "nodeSpacing": 26, "rankSpacing": 30, "padding": 8}}}%%
flowchart TD
  IN["<b>Pushed</b> · code<br/>role · about you · your instructions ·<br/>relevant core · the chat"]:::code
  T["<b>Acts with tools</b> · agent<br/>by Allow / Ask / Off and YOLO"]:::agent
  W["<b>remember</b> · agent<br/>what you said plainly → active ·<br/>says where it went"]:::agent
  FBK["Your words about a result → feedback row"]:::agent
  Q["<b>Asks about 2–3 proposed rows</b> · agent<br/>at a natural moment · at most once a day"]:::agent
  PICK["Which ones · code<br/>impact: how often recall would push it ·<br/>strength · feedback that disagrees"]:::code
  YOU["You: Yes · Yes, as a rule · Not quite (edit) · No"]:::you
  RES[(memory: confirmed · weak · rejected<br/>feedback: your answer)]:::store
  IN --> T
  T --> W
  T --> FBK
  PICK --> Q --> YOU --> RES
  classDef code fill:#e8f0fe,stroke:#1a56db,color:#0b2a6b,text-align:left
  classDef agent fill:#e6f4ea,stroke:#137333,color:#0b3d1c,text-align:left
  classDef you fill:#fef3e0,stroke:#b06000,color:#5a3200,text-align:left
  classDef store fill:#f1f3f4,stroke:#5f6368,color:#202124,text-align:left
```

</details>

- **Posty is the only agent that saves memory as active**, and only your plain words. What it infers in chat is `proposed`, like everyone else's. **[change]**
- **Posty can't confirm for you.** Only your answer moves a row from proposed to confirmed. A rejected row is never asked again; the consolidator may propose a different wording once. **[new]**
- Proposed rows **before** an answer: a proposed fact is pushed marked "unconfirmed, may be wrong"; a proposed instruction is **never applied**. Weak rows are low-ranked hints. Unasked rows expire unless new evidence keeps coming. **[new]**

### 6a. You tell Posty something

![You tell Posty something](diagrams/blueprint-preference-flow.svg)

<details><summary>Diagram source</summary>

```mermaid
%%{init: {"theme": "neutral", "themeVariables": {"fontSize": "13px"}, "flowchart": {"htmlLabels": true, "nodeSpacing": 26, "rankSpacing": 30, "padding": 8}}}%%
flowchart TD
  S["You: 'Swarm mail isn't important unless it names me'"]:::you --> P["Posty works out kind and scope · agent<br/>instruction · agent = mail · topic = Swarm"]:::agent
  P --> X{Scope clear?}:::agent
  X -- no --> A[Posty asks one question with choices]:::agent
  A --> P
  X -- yes --> V["Shows it before saving · Use it / Keep mine"]:::you
  V -- Use it --> W[(memory row, active, version 1)]:::store
  W --> E[Event: memory.changed]:::code
  E --> R["Similar open mail · code finds it by recall ·<br/>Mail agent judges again · '12 moved to normal' · Undo"]:::agent
  E --> N[Next runs get it pushed: it's an instruction]:::code
  W --> O["Posty: 'Saved in Mail agent › Your instructions'"]:::agent
  classDef code fill:#e8f0fe,stroke:#1a56db,color:#0b2a6b,text-align:left
  classDef agent fill:#e6f4ea,stroke:#137333,color:#0b3d1c,text-align:left
  classDef you fill:#fef3e0,stroke:#b06000,color:#5a3200,text-align:left
  classDef store fill:#f1f3f4,stroke:#5f6368,color:#202124,text-align:left
```

</details>

The same path covers memory ("forget that I'm interviewing"), the brief ("put people before projects") and matters ("these two are the same thing").

---

## 7. Learning: feedback → consolidator → proposals (IL-29, IL-31)

![Learning](diagrams/blueprint-learning-loop.svg)

<details><summary>Diagram source</summary>

```mermaid
%%{init: {"theme": "neutral", "themeVariables": {"fontSize": "13px"}, "flowchart": {"htmlLabels": true, "nodeSpacing": 26, "rankSpacing": 30, "padding": 8}}}%%
flowchart TD
  J[An agent decides]:::agent --> Y{You change it?}:::you
  Y -- no --> K["Nothing recorded<br/>silence is never a like"]:::code
  Y -- yes --> F[("feedback row<br/>old · new · run · memory ids · refs")]:::store
  F --> RJ["Similar open mail · code finds by recall ·<br/>agent judges again · Undo"]:::agent
  F --> T["Trigger · code<br/>new feedback, after quiet · and nightly"]:::code
  T --> G["Group · code<br/>sender groups · subject kinds · meaning clusters"]:::code
  G --> CO["<b>Consolidator</b> · agent<br/>writes what the group shows, in a line"]:::agent
  CO --> PR[(memory row, proposed,<br/>evidence = feedback ids)]:::store
  PR --> ASK[Posty asks, §6]:::agent
  F --> CR["Credit · code<br/>rows pushed into runs you corrected,<br/>counted per row"]:::code
  CR --> CO
  F --> CS[(Cases: input · wrong · right · rows used)]:::store
  CS --> SC["<b>Retrieval score</b> · code, no model<br/>did the row that fixed a past mistake<br/>come up in the top 5 for that input?"]:::code
  CS --> CHK["Check after an edit · real model, only when clicked<br/>fixed · still wrong · newly broken"]:::later
  CS -.-> EX["Corrected cases as examples in context"]:::later
  classDef code fill:#e8f0fe,stroke:#1a56db,color:#0b2a6b,text-align:left
  classDef agent fill:#e6f4ea,stroke:#137333,color:#0b3d1c,text-align:left
  classDef you fill:#fef3e0,stroke:#b06000,color:#5a3200,text-align:left
  classDef store fill:#f1f3f4,stroke:#5f6368,color:#202124,text-align:left
  classDef later fill:#fff,stroke:#c58a00,stroke-width:2px,stroke-dasharray:6 4,color:#777,text-align:left
```

</details>

- **One loop for every agent.** A mail re-mark, a brief-line reaction and a thumbs-down on Posty are all feedback rows. The fixed "3 times" counters go: the consolidator proposes when a group shows a pattern, with the feedback as evidence. **[change]**
- **Code groups, the agent words it.** Grouping uses what exists (`grouping.py`, `mail_learning_groups`, `subject_kinds.py`, the semantic index); no new body parsing. **[change]**
- **The consolidator never edits your rows.** It only adds or merges its own, so your instructions keep your words. **[new]**
- **Credit per row.** `memory_ids` on feedback shows which rows were in runs you corrected; a row that keeps appearing there is proposed for a fix or retirement. **[new]**
- **The dashboard** (mockup first) is a view over this: feedback grouped by sender, subject and matter, beside the rows it touches, with counts. **[new]**
- **Corrected cases as examples** (the closest past cases shown in context) is **[later]**: tried once the retrieval score and a real-model check show it helps.

---

## 8. What you can see, and where

| Question | Where | Row |
|---|---|---|
| What is each agent told? | Agent page: role, pushed core (from `recall`, on a sample email), with source, status and version | IL-2 |
| What did I change from the built-in? | "Edited" mark with the difference; version picker, Built-in last | IL-3, IL-4 |
| What would it do with this email? | Try it (nothing saved) | IL-6 |
| What exactly was it fed? | From any judgement, brief line or answer: rows pushed and pulled | IL-7 |
| Why did it decide that? | Reason + the rows it used, each linking to where it's changed | IL-8 |
| What have the agents done today? | Activity: runs, changes, Undo | IL-9 |
| What does it know about me, and is it sure? | Memory page: every row with source, status and evidence | IL-19 |
| What does it keep getting wrong? | Feedback dashboard, grouped | IL-29 |
| What isn't it sure of? | Posty asks, 2–3 at a time | IL-30 |

---

## 9. What changes in code

| Area | Change | Files |
|---|---|---|
| Tables | `memory` (+ versions, FTS5, embedding) and `feedback`; one migration moves the old stores in; their readers go | new migration, `modules/agent/memory.py`, `feedback.py`, `facts.py`, `personalization.py` |
| recall | One function: scope, always-pushed rows, keyword + meaning, budget, header; used by runs, the tool and the page | new `modules/agent/recall.py`; `knowledge.py` and `prompts_builder.py` shrink |
| Builder | Agent files' `context:` list; per-agent branches go; pushes from §4's table removed | `knowledge.py`, `prompts_builder.py`, `signals.py`, `mail_agent.task_for` |
| Tools | `recall_memory`, `read_feedback`, `remember` (Posty), `propose_memory`; `save_preference`, `learned`, `save_what_i_learned` go from Mail and Brief | `tools.py`, agent files |
| Run record | Memory row ids and versions, pushed and pulled | `gateway.py`, `model_calls` |
| Output | Reader per field; `category` and `learned` removed, `groups` moved | `tools.py` (`_RecordTriage`), `mail.md` |
| Consolidator | Triggered by feedback events and a nightly schedule; proposes rows | new job in `jobs.py` |
| Posty asks | Picks 2–3 proposed rows; `ask_user` with choices | `session.md`, `tools.py` |
| Tests | Prompt snapshot per agent; trace tests chat → row → prompt → page; reader test; retrieval score | `backend/tests/` |
