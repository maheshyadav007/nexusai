# Intelligence layer blueprint

How Posty and the agents are fed, what they save, how you see it, and how they learn. Status: **design v2, 2026-12-12: typed items, any input. Not built.** v1 (seven text parts, mail only) is kept at git tag `intelligence-plan-v1`; what changed and why is in `INTELLIGENCE_LAYER_PLAN.md` §0. Feature rows: `CORE_FEATURES.md` §17 (IL-1…IL-29), plus PM-11…PM-13 and NY-10.

Marks used below: **[have]** exists in code today · **[change]** exists, changes · **[new]** to build.

**The whole layer in one line:** typed input → action → typed output. Everything an agent is told is a typed **item**; everything it does is a typed tool call; everything it returns is typed and names who reads it. Bodies stay free text, so the model reads meaning, not a form.

---

## 1. The whole picture

![The whole picture](diagrams/blueprint-overview.svg)

<details><summary>Diagram source</summary>

```mermaid
%%{init: {"theme": "neutral", "themeVariables": {"fontSize": "13px"}, "flowchart": {"htmlLabels": true, "nodeSpacing": 28, "rankSpacing": 32, "padding": 10}}}%%
flowchart TD
  GW["<b>Sources</b> · zoom §4c<br/>• mail<br/>• messages<br/>• notes · next"]:::zoom
  YOU["<b>You</b><br/>• chat with Posty<br/>• agent pages<br/>• corrections<br/>• brief reactions"]:::list
  POSTY["<b>Posty</b> · zoom §6<br/>• talks with you<br/>• the only one that writes<br/>• settles proposals"]:::zoom
  KNOW[("<b>Items</b> · §2<br/>• role · know-how · about you<br/>• preferences · facts · memory<br/>• corrections")]:::list
  GW --> IN["<b>Input item</b><br/>same header for every source"]
  IN --> RULES[Rules, no model]
  RULES --> MA["<b>Mail agent</b> · zoom §4<br/>• judges each input<br/>• links it to a matter<br/>• puts it in Priority"]:::zoom
  MA --> MAT[("<b>Matters</b> · zoom §4a<br/>• one record per real thing<br/>• links to any input")]:::zoom
  MA --> PRI[Priority · Needs you]
  MAT --> BA["<b>Brief agent</b> · zoom §5<br/>• reads open matters<br/>• writes Today"]:::zoom
  BA --> TODAY[Today]
  YOU --> POSTY
  POSTY --> KNOW
  KNOW -. builder: kinds from context: .-> MA
  KNOW -. builder .-> BA
  YOU -- corrections · reactions --> LEARN["<b>Learning loop</b> · zoom §7<br/>• one counter over corrections<br/>• proposes lasting fixes"]:::zoom
  LEARN --> PROP[Proposed items]
  MA -- proposes --> PROP
  BA -- proposes --> PROP
  PROP --> POSTY
  click GW "#sources"
  click MA "#mail"
  click MAT "#matters"
  click BA "#brief"
  click POSTY "#posty"
  click LEARN "#learning"
  classDef zoom stroke-width:2.5px,stroke:#333,text-align:left
  classDef list text-align:left
```

</details>

Each thick box opens in its own section: sources in §4c, the Mail agent in §4, Posty in §6, the Brief agent in §5, learning in §7. To click through them, open `docs/diagrams/blueprint.html` in a browser: the overview with every zoom below it. After editing any diagram's source here, rebuild the pictures and the viewer with `node scripts/blueprint-diagrams.mjs`. Every run also leaves a run record: the items it was fed (by id and version), what came back, what it changed, with Undo.

The rule: **Posty sets things up, the other two follow.** Mail and Brief never change instructions, memory or rules. They propose, and Posty or you decide.

---

## 2. Everything an agent is told is an item (IL-1, IL-25)

v1 had seven fixed parts, each a name plus text (`gateway.Layer(name, text)`). Once built, nobody could tell which preference, fact or correction was inside a part, who wrote it, or which version it was, and a part couldn't be switched off or measured on its own. v2 keeps the seven groups as the order the model reads, but fills them with **items**.

**One header for every item** **[new]** (contract `Item` in `contracts/`):

| Field | What it holds |
|---|---|
| `kind` | from the registry below |
| `id`, `version` | which item, which edit |
| `scope` | agent, account, source, sender, topic |
| `source` | who wrote it: you, Posty, an agent, code, a plugin |
| `trust` | yours · built in · untrusted |
| `status`, `expires_at` | proposed · active · expired |
| `body` | free text; a schema only where code acts on it |

**The registry of kinds** **[new]** (`modules/agent/items.py`). Each kind declares who may write it, which agents read it, how it renders as short prose, and how it loads:

| Group (order sent) | Kind | Written by | Read by | Stored in today | Loads |
|---|---|---|---|---|---|
| 1 Role | `role` | built-in template, you, Posty | its agent | `agents/<id>.md` + Home copy | always |
| 2 Know-how | `knowhow` | built-in, you, Posty | Mail, Brief | `prompts/knowledge/<pack>.md` **[new]** | always |
| 3 About you | `about` | you, Posty | all | `profile`, `me.json` | always |
| 4 Preferences | `preference` | Posty, you (agents: proposed only) | by scope | `preferences` | matching scope |
| 5 Learned | `fact` | sync from notes, Posty | Mail | `learned_facts` | matching scope |
| 5 Learned | `memory` | Posty `remember`, you | all | `Home/memory/user/*.md` | relevant |
| 5 Learned | `correction` | the app, from what you change | Mail, Brief, learning loop | `mail_feedback`, brief reactions | this sender / kind |
| 5 Learned | `signal` | code (counts) | Mail | `signals.py` | off until a check shows it helps |
| 6 This task | `input` | a source (§4c) | the agent judging it | the source's own store | the one being judged, last, `<untrusted>` |
| 6 This task | `matter`, `plate` | code | Mail, Brief | matters tables | the task's |
| 7 Output | `output` | built-in, you, Posty | its agent | `## Output` in the agent file | always, sent last |

Rules that keep it honest:
- **Head and leg.** A kind with no writer or no reader, and an output field with no reader, fails a test (`test_items_registry`).
- **Header typed, body free.** "Swarm mail isn't important unless it names me" stays a sentence. Only bodies that code acts on get a schema (an `input`'s header, a rule).
- **Stable first, task last, deterministic.** Groups 1–3 rarely change and go first; the input goes last; the same items always render the same text.
- **Off is one word.** An agent's frontmatter lists the kinds it takes: `context: [role, knowhow:corp, about, preference, fact, correction, input, output]`. The builder reads only that list; the `if agent == …` branches in `knowledge.layers_for` go.
- **Merging two kinds** is one migration of `kind` plus one renderer; old run records keep the old names.
- **Header now, body on request** is allowed per kind (a `read_item` tool), but every kind loads in full until a real-model check shows the agent fetches what it needs.

**One file per agent, and it evolves (agreed 2026-12-12).** An agent is one `agents/<id>.md`: frontmatter, then the role, then `## Output`, in the Claude Code plugin layout. The built-in file is only the template; the agent that runs is your copy in Home, changed by your edits and what you accept from Posty. Know-how packs work the same way.
- Every save is a new version of that item. One version picker lists them, Built-in last; picking one shows its difference first (IL-4).
- A part marked "Edited" shows its difference from the built-in (IL-3).
- A new template from an update is offered as a difference (Use it / Keep mine).

Which agent takes which kinds:

| Kind | Posty | Mail agent | Brief agent |
|---|---|---|---|
| role, about, output | ✓ | ✓ | ✓ |
| knowhow | — (the app guide stays a skill) | corp | corp |
| preference | all | mail, this sender/topic | brief |
| fact, correction | — | this sender | brief reactions |
| memory | ✓ | — | — |
| input / matter / plate | the chat | one input + its matter | the plate |
| output | answer + tools | `record_triage` (§4b) | `update_brief` |

---

## 3. One history, one way to propose (IL-26, IL-27)

v1 kept history six ways (`prompt_versions`, `preference_versions`, `learned_fact_versions`, memory files with none, `mail_feedback`, `interaction_events`) and proposals two ways (`preferences` proposed, `memory_proposals`).

- **Every change to any item is one event** with the old and new value, who did it, and the run that caused it, in the same transaction as the change. History, Undo, the version picker and "what changed this run" all read it. `interaction_events` **[have]** becomes that record for every kind **[change]**.
- **A proposal is an item with status `proposed`.** Mail and Brief may only create proposed items (`propose_item`); Posty or you make them active (Use it / Keep mine). `memory_proposals` and the Mail agent's free `learned` notes go **[change]**.
- **The run record lists the items sent**, by id and version, beside the text (`model_calls`) **[change]**. "Why" and "What it was fed" point at the exact item, and two runs can be compared with and without a kind.
- **The stores stay where they are at first.** The registry reads today's tables through one adapter per kind; moving everything into one `items` table is the last step, and only if it still pays (plan §7).

What else is saved, unchanged by v2:

| What | Where | State |
|---|---|---|
| Judgements | `triage_runs` + thread fields | [have] → [change] intent fields, `in_priority` |
| Matters and links | `matters`, `matter_threads` → links to any input (§4c) | [have] → [change] |
| Cases (mistakes) | `agent_cases` (input ref, item versions, wrong, right) | [new] |
| What a run was fed | `model_calls.layers` + item ids and versions, `model_replies` | [have] → [change] |

Nothing private leaves the computer. Masking stays in the gateway, as now.

---

## 4. Flow: one input arrives

Mail is the first source; a message or a note takes the same path (§4c).

![One input arrives](diagrams/blueprint-input-flow.svg)

<details><summary>Diagram source</summary>

```mermaid
%%{init: {"theme": "neutral", "themeVariables": {"fontSize": "13px"}, "flowchart": {"htmlLabels": false, "nodeSpacing": 28, "rankSpacing": 32, "padding": 8}}}%%
flowchart TD
  A["New input from a source<br/>mail · messages · notes"] --> R

  subgraph R[1 · Rules, no model]
    B[Rules on the input header /<br/>AI off for this source or room?]
    B1[Filed by rule, or kept from the AI]
  end

  subgraph P[2 · Code prepares]
    C["Code facts for the agent<br/>later · empty for now<br/>facts the model can't see in the mail"]:::later
    D[Candidate matters<br/>zoom §4a]:::zoom
    E[Builder: the agent's kinds,<br/>input last]
  end

  subgraph M[3 · Mail agent]
    F[Judges: what it is · what it wants ·<br/>how much it matters · Priority · matter<br/>zoom §4b]:::zoom
  end

  subgraph S[4 · Code checks and saves]
    G[Checks: valid folder,<br/>matter exists, dates real]
    H[One transaction: judgement + matter +<br/>tasks + item events + run record]
  end

  subgraph O[5 · What follows]
    I1[Proposal → Needs you / Posty]
    J1[Waiting on you → Needs you ·<br/>reply owed · draft]
    L[Matter changed → Brief agent batch, NY-10]
    Z[Lists update by event]
  end



  B -- yes --> B1 --> Z
  B -- no --> C --> D --> E --> F --> G --> H
  H -- proposes a change --> I1
  H -- agent said waiting on you --> J1
  H --> L
  H --> Z

  click D "#matters"
  click F "#mail-agent"
  click A "#sources"
  classDef later fill:#fff,stroke:#c58a00,stroke-width:2px,stroke-dasharray:6 4,color:#777
  classDef zoom stroke-width:2.5px,stroke:#333
```

</details>

Dashed amber box = planned, empty for now. Thick box = it has a zoom; in the viewer, click it. A zoom below a flow opens one of its boxes; it describes that step as built and adds no steps to the flow.

### 4a. Zoom: candidate matters

![Candidate matters, as built](diagrams/blueprint-matters-zoom.svg)

<details><summary>Diagram source</summary>

```mermaid
%%{init: {"theme": "neutral", "themeVariables": {"fontSize": "13px"}, "flowchart": {"htmlLabels": false, "nodeSpacing": 28, "rankSpacing": 32, "padding": 8}}}%%
flowchart TD
  D[Candidate matters<br/>from the flow above]
  subgraph DZ[Zoom · candidate matters, as built now]
    direction TB
    Z1[Needs something?<br/>waiting on you or others, high,<br/>or a task you kept · not hidden from AI]
    Z0[No matter: stays a conversation]
    Z2[Already in a matter?]
    Z3[Adds mail or sent to its timeline]
    Z4[Facts from each conversation:<br/>ids in subject + first 600 chars of new words ·<br/>senders · people · subjects]
    Z5[Scores open matters, last 30 days:<br/>shared id +5 · same sender and subject +4 ·<br/>2+ same people +2 · same sender alone: AI only]
    Z6[Top 3 shown to the Mail agent, each with why]
    Z7[After judging]
    Z8[AI picked one, checked on the list<br/>how = ai · why = its reason]
    Z9[Code sure: 5+ and next 3 behind<br/>how = rule · why = what matched]
    Z10[New matter · how = start<br/>alike one linked as related, never merged]
    Z11[Saved: matter_threads how · why · when<br/>matter_events: email · why · Undo]
    Z1 -- no --> Z0
    Z1 -- yes --> Z2
    Z2 -- yes --> Z3
    Z2 -- no --> Z4 --> Z5 --> Z6 --> Z7
    Z7 --> Z8 --> Z11
    Z7 --> Z9 --> Z11
    Z7 --> Z10 --> Z11
  end
  D -. zoom .- DZ
  style DZ fill:#fafafa,stroke:#888,stroke-width:1.5px,stroke-dasharray:6 4
```

</details>

Today the ids come from the subject and the first 600 characters of each message's new words: a capitalised prefix with 3+ digits (ECO-1104, MODEM_NR_4519) or any number of 4+ digits (88213), years left out.

### 4b. Zoom: the Mail agent

![The Mail agent, as built](diagrams/blueprint-mail-agent-zoom.svg)

<details><summary>Diagram source</summary>

```mermaid
%%{init: {"theme": "neutral", "themeVariables": {"fontSize": "13px"}, "flowchart": {"htmlLabels": false, "nodeSpacing": 28, "rankSpacing": 32, "padding": 8, "wrappingWidth": 520}}}%%
flowchart TD
  F[Mail agent judges<br/>from the flow above]
  subgraph FZ[Zoom · Mail agent, as built now]
    direction TB
    IN[Gets: its prompt mail.md · what it knows ·<br/>related matters with open work · the conversation in untrusted tags]
    LOOK[May look further first:<br/>search_mail · read_thread · read_recipients · read_document]
    CALL[Ends with one record_triage call]
    OUT["record_triage fields<br/><br/>What it is: summary · facts · category · smart_folders<br/>What it wants: status · next_action · follow_up_on · deadlines · suggested_action · question<br/>How much it matters: importance · notify · reason · confidence · review_reason<br/>Where it goes: smart_folders · matter · in_priority + priority_reason (planned)<br/>Work it makes: tasks · reminders · finished · draft<br/>What it learned: learned<br/>Evidence: source_messages"]
    IN --> LOOK --> CALL --> OUT
  end
  F -. zoom .- FZ
  style FZ fill:#fafafa,stroke:#888,stroke-width:1.5px,stroke-dasharray:6 4
```

</details>

Its whole answer is one `record_triage` call (`_RecordTriage` in `modules/agent/tools.py`). Every field, as built now:

```json
{
  "summary": "Meera asks for the RRC re-establishment status before tomorrow's steering review.",
  "facts": ["Steering review tomorrow 10:00", "Slide deadline today"],
  "category": "Work",
  "smart_folders": ["Work"],

  "status": "waiting_on_you",
  "next_action": "reply",
  "follow_up_on": null,
  "deadlines": [{"what": "Slides to Meera", "due": "2026-12-12"}],
  "suggested_action": "Send Meera the status and the release decision.",
  "question": null,

  "importance": "high",
  "notify": true,
  "reason": "Meera asks them by name, and her review is tomorrow.",
  "confidence": "high",
  "review_reason": null,

  "matter": 3,

  "tasks": [{"title": "Send RRC status to Meera", "due": "2026-12-12", "updates": "task:88"}],
  "reminders": [{"title": "Check Meera got the slides", "when": "2026-12-12T17:00"}],
  "finished": ["reminder:12"],
  "draft": "Hi Meera, here's where RRC re-establishment stands: ...",

  "learned": [],
  "source_messages": [4412, 4415],
  "groups": []
}
```

| Group | Field | Values | What it is |
|---|---|---|---|
| What it is | `summary` | text | One plain sentence on what this is |
| | `facts` | list of text | Key facts, like deadlines or amounts |
| | `category` | folder name or null | An existing Smart folder (older field, kept beside `smart_folders`) |
| | `smart_folders` | at most one folder name | The best-fitting existing Smart folder; never invented |
| What it wants | `status` | `waiting_on_you` · `waiting_on_others` · `resolved` · `fyi` | Who moves next (default `fyi`) |
| | `next_action` | `reply` · `do` · `decide` · `read` · `none` | What the person would do (default `none`) |
| | `follow_up_on` | YYYY-MM-DD or null | With `waiting_on_others`: when to chase |
| | `deadlines` | list of `{what, due}` | Dates the mail sets |
| | `suggested_action` | text or null | One short sentence |
| | `question` | text or null | Something only the person can answer |
| How much it matters | `importance` | `low` · `normal` · `high` | Default `normal` |
| | `notify` | true · false · null | True only when it can't wait until they next look |
| | `reason` | text | What the judgement rests on |
| | `confidence` | `high` · `medium` · `low` | Default `medium` |
| | `review_reason` | text or null, ≤ 500 | Why a person should check this judgement |
| Where it goes | `matter` | number or null | One of the listed matters (§4a); code checks it's on the list |
| | `in_priority` **[planned, IL-24]** | true · false | Put it in Priority, apart from importance: what the person asked to see there |
| | `priority_reason` **[planned, IL-24]** | text | Why it's in Priority, shown on hover ("you asked for [x] mail until Jan 1") |
| Work it makes | `tasks` | list of `{title, due, updates}` | `updates: "task:88"` changes an open task instead of adding one |
| | `reminders` | list of `{title, when}` | `when` as YYYY-MM-DDTHH:MM |
| | `finished` | list like `task:88`, `reminder:12` | Open work this mail shows is done |
| | `draft` | text or null | A suggested reply; it's saved as a draft, never sent |
| What it learned | `learned` | list of text | Lasting notes about the person; usually empty |
| Evidence | `source_messages` | list of message ids | What it actually read; never invented |
| Learning runs only | `groups` | list, ≤ 30 | Used when judging groups of senders at setup, not for one email |

IL-20 plans to regroup these by intent and add `kind`, `ask`, `asked_by` and `due`; IL-24 adds `in_priority` and `priority_reason` (marked planned). Everything else in the table is built today.

**Why Priority gets its own field (agreed 2026-12-12).** The person sees a Priority list, not an importance score, so they ask in those words: "show [x] mail in Priority for 20 days". The agent answers in the same words: `in_priority` with a reason. Priority then shows mail the agent put there, plus what the What Priority shows setting brings in (waiting on you or others, important, folders shown here). The instruction lives where all instructions do, as a preference with its end date (`expires_at`); no separate rule type.

It is kept empty on purpose. How-it-reached-you was planned there and dropped (plan §2): the agent reads From, To, Cc and the text itself. A fact goes in only when a check shows the agent misjudging without it, and only as a plain fact, never a verdict or a gate.

### 4c. Sources: mail today, messages and notes next (IL-28)

![Sources, as designed](diagrams/blueprint-sources-zoom.svg)

<details><summary>Diagram source</summary>

```mermaid
%%{init: {"theme": "neutral", "themeVariables": {"fontSize": "13px"}, "flowchart": {"htmlLabels": true, "nodeSpacing": 28, "rankSpacing": 32, "padding": 10}}}%%
flowchart TD
  subgraph SRC[Sources · each a plugin]
    direction LR
    M1[Mail<br/>IMAP · POP3 · PST]
    M2[Messages<br/>Knox · Matrix · Telegram]
    M3["Notes · next<br/>your own words"]
  end
  SRC --> AD[Adapter: native → Input item<br/>one ingest command, checked whole]
  AD --> IN["<b>Input</b><br/>• source · id · conversation · time<br/>• from · to · cc · participants · mentions<br/>• own text · quoted text · files<br/>• origin: from others or yours<br/>• AI level: off · when asked · on"]:::list
  IN --> ST[(The source's own store<br/>mail · messages · notes)]
  IN --> EV[Event: input.arrived]
  EV --> J{Origin?}
  J -- from others --> MA[Mail agent judges it<br/>with the source's know-how]
  J -- yours --> PO[Posty reads it when asked:<br/>tasks · facts · matter links, all proposed]
  MA --> MT[(Matters link any input)]
  PO --> MT
  classDef list text-align:left
```

</details>

Every personal gateway is a **source plugin** that turns what it gets into the same `Input` item. The harness never learns a source's native shape, so adding one is an adapter plus a know-how pack, nothing in the builder, the agents or the brief.

- **One contract.** `MESSAGES_CONTRACT.md` already is this for messengers (batch ingest, ids, edits, deletes, mentions, `meta` for the rest). v2 widens it to every source: mail sync becomes the first adapter, notes the next.
- **Origin decides the path.** *From others* (mail, messages) is untrusted and gets judged. *Yours* (notes, your own sent mail) is trusted as yours but is not an instruction: Posty reads it when asked and proposes tasks, facts or links, never saves them silently.
- **AI level is a header field.** Messages already have Off / When I ask / On per room; mail is On. Rules and the Mail agent read the same field, so "AI off" means the same everywhere.
- **Rules work on the header.** Header rules, Exact folders and Hide from AI become rules on `Input` fields (source, from, conversation, title, mentions), so a rule written for mail can be written for a room.
- **Matters link any input.** `matter_threads` becomes links with a source and an id, so one matter can hold an email, a chat message and a note.
- **The Mail agent stays one agent.** It judges any input from others; the source adds its know-how pack (`knowhow:messages`) and nothing else. Renaming it is left for when a second source is live.

---

## 5. Flow: the brief

![The brief](diagrams/blueprint-brief-flow.svg)

<details><summary>Diagram source</summary>

```mermaid
%%{init: {"theme": "neutral", "themeVariables": {"fontSize": "13px"}, "flowchart": {"htmlLabels": false, "nodeSpacing": 28, "rankSpacing": 32, "padding": 8}}}%%
flowchart LR
  M[Morning schedule] --> P[Plate in code:<br/>matters + open work, judged input<br/>with reasons and Priority]
  E[Matters changed during the day] --> Q[Batch: wait for quiet,<br/>at most every N minutes]
  Q --> P
  P --> B[Brief agent: its kinds +<br/>the brief on Today now]
  B --> U[update_brief: lead · new · still_open,<br/>each line cites its mail]
  U --> T[Today]
  T --> R[You react per line:<br/>useful · not useful · leave this kind out]
  R --> F[(correction items)]
  F --> H[One learning loop<br/>§7]
  click H "#learning"
```

</details>

Code only removes or updates lines between runs, for example when a matter closes. New lines come only from the Brief agent.

In v2 a line reaction is a `correction` item and goes into the one learning loop (§7); the brief has no counter of its own. The plate carries what the Mail agent put in Priority, with its reason (IL-24), so the brief and Priority agree. Lines cite any input, not only mail.

---

## 6. Posty

![Posty, as designed](diagrams/blueprint-posty-zoom.svg)

<details><summary>Diagram source</summary>

```mermaid
%%{init: {"theme": "neutral", "themeVariables": {"fontSize": "13px"}, "flowchart": {"htmlLabels": false, "nodeSpacing": 28, "rankSpacing": 32, "padding": 8}}}%%
flowchart TD
  P[Posty<br/>from the overview]
  subgraph PZ[Zoom · Posty, as designed]
    direction TB
    IN[Gets: its role · know-how · about you ·<br/>all your preferences · memory · the chat]
    T[Acts with tools, by Allow / Ask / Off and YOLO]
    W[The only writer: preferences · memory ·<br/>know-how and agent edits · matters merge, split, link]
    S[Settles proposals from the Mail and Brief agents<br/>and the learning loop: Use it / Keep mine]
    Q[Asks when it matters: one question a day, IL-22]
    IN --> T
    T --> W
    T --> S
    T --> Q
  end
  P -. zoom .- PZ
  style PZ fill:#fafafa,stroke:#888,stroke-width:1.5px,stroke-dasharray:6 4
```

</details>

### 6a. Flow: you tell Posty something

![You tell Posty something](diagrams/blueprint-preference-flow.svg)

<details><summary>Diagram source</summary>

```mermaid
%%{init: {"theme": "neutral", "themeVariables": {"fontSize": "13px"}, "flowchart": {"htmlLabels": false, "nodeSpacing": 28, "rankSpacing": 32, "padding": 8}}}%%
flowchart TD
  S["You: 'Swarm mail isn't important unless it names me'"] --> P[Posty works out the scope:<br/>agent = mail, topic = Swarm]
  P --> X[Scope clear?]
  X -- no --> A[Posty asks one question with choices]
  A --> P
  X -- yes --> V[Shows it before saving: Use it / Keep mine]
  V -- Use it --> W[(preferences + version)]
  W --> E[Event: preferences.changed]
  E --> R[Similar open mail judged again<br/>'12 Swarm emails moved to normal' · Undo]
  E --> N[Next runs get it in Your preferences]
  W --> O["Posty: 'Saved in Mail agent › Your preferences'"]
```

</details>

The same path covers editing memory ("forget that I'm interviewing"), the brief ("put people before projects"), know-how ("Gerrit is our code review") and matters ("these two are the same thing").

---

## 7. The learning loop: how it gets better from mistakes

![The learning loop](diagrams/blueprint-learning-loop.svg)

<details><summary>Diagram source</summary>

```mermaid
%%{init: {"theme": "neutral", "themeVariables": {"fontSize": "13px"}, "flowchart": {"htmlLabels": false, "nodeSpacing": 28, "rankSpacing": 32, "padding": 8}}}%%
flowchart TD
  J[Agent decides] --> Y[You change it?]
  Y -- no --> K[Counts as kept<br/>never read as 'you liked it']
  Y -- yes --> C[(Correction item: old, new, run,<br/>item versions · from mail, brief or Posty)]
  C --> CASE[(Case: email + wrong + right)]
  C --> RJ[Similar open mail judged again · Undo]
  C --> L[Next judgement for this sender<br/>sees the correction in What it learned]
  C --> H[Same correction<br/>3 times?]
  H -- yes --> PR[Proposal: lasting preference]
  PR --> D[You decide]
  D -- Use it --> PREF[(Preference, versioned)]
  D -- Keep mine --> NO[Not asked again]
  PREF --> L
  CASE --> CHK[After any edit of a part:<br/>Check re-runs cases]
  CHK --> RES[Shows fixed / still wrong / newly broken]
  RES --> ED[You or Posty edit the part again, or Undo the edit]
  ED --> CHK
```

</details>

What it learns from, strongest first:
1. **What you said:** preferences and your edits to items. These always win.
2. **What you did:** corrections, replies, moves, brief reactions. Kept as facts with no model involved.
3. **What it noticed:** learned notes from mail. These stay untrusted until accepted, and expire if not seen again.

It never learns from silence: not opening mail, a read flag, or approving a tool are not taken as likes or dislikes.

**One loop for all agents (v2, IL-29).** A mail correction, a brief-line reaction and a thumbs-down on a Posty answer are all `correction` items. One counter counts them by kind, field and scope; at the threshold it creates a proposed `preference` item, settled the way §6a shows. "Similar open input judged again" is one step, run on the item event, whether a correction or Posty caused it.

---

## 8. What you can see, and where

| Question | Where | Row |
|---|---|---|
| What is each agent told? | Agent page: its items by group, folded, exact text, with source and version | IL-2 |
| Which sources does the AI read? | Each source's AI level (off · when asked · on), per room or account | IL-28 |
| What did I change from the built-in? | "Edited" mark with the difference; version picker with Built-in last | IL-3, IL-4 |
| What would it do with this email? | Try it (nothing saved) | IL-6 |
| What exactly was it fed for that decision? | What it was fed, from any judgement, brief line or answer | IL-7 |
| Why did it decide that? | Why: reason + parts and lines, each linking to where it can be changed | IL-8 |
| What have the agents done today? | Activity: runs, changes, Undo | IL-9 |
| What does it remember about me, and from where? | Memory page with sources | IL-19 |
| Where has it gone wrong, and is it fixed? | Cases on the agent page, Check | IL-18 |
| What doesn't it know yet? | Posty asks in chat when it matters, one question a day | IL-22 |
| How do I fix a brief line? | Say it in your own words on the line | IL-23 |

---

## 9. What changes in code

| Area | Change | Files |
|---|---|---|
| Items | `Item` contract and the registry of kinds; one adapter per kind over today's stores; head-and-leg test | new `contracts/items.py`, `modules/agent/items.py` |
| Builder | Reads the agent's `context:` kinds, renders items in a stable order, input last; per-agent branches go | `knowledge.py`, `prompts_builder.py`, `personalization.layer` |
| History | Every item change is an event with old and new value, in the change's transaction; version picker and Undo read it | `interaction_events`, the stores' write paths |
| Proposals | `propose_item` for Mail and Brief; Posty or you activate; `memory_proposals` and free `learned` go | `tools.py`, `mail_agent.py`, `briefs.py` |
| Run record | Item ids and versions beside the text of every call | `gateway.py` |
| Sources | `Input` contract; mail sync as the first adapter; messages ingest maps to it; matters link any input; AI level and rules on the header | `contracts/`, `modules/mail`, `modules/messages`, `matters.py`, `links.py` |
| Mail output | Intent fields (IL-20), `in_priority` + `priority_reason` read by Priority (IL-24); every field names its reader | `mail.md`, `mail_agent.py`, `mail/store.py` |
| Learning | Corrections from mail, brief and Posty as one kind; one counter; re-judge on the item event; cases | `feedback.py`, `personalization.observe` |
| Old paths | Prompts-tab files and `prompts/personal` moved once, then not read | `personalization.move_prompt_files` |
| Pages | Agent page (items by group, with source and version), Try it, What it was fed, Why, Activity, cases | `frontend/ui/features/agent/` (**mockups first**) |
| Tests | Prompt snapshot per agent before the builder changes; registry test; fake-model cases; one Playwright check per IL row | `backend/tests/`, `frontend/e2e/core/intelligence.spec.ts` |
