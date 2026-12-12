# Intelligence layer blueprint

How Posty, the Mail agent and the Brief agent are fed, what they save, how you see it, and how they learn. Status: **design, 2026-12-12. Not built.** Feature rows: `CORE_FEATURES.md` §17 (IL-1…IL-24), plus PM-11…PM-13 and NY-10. Order of work: `INTELLIGENCE_LAYER_PLAN.md`.

Marks used below: **[have]** exists in code today · **[change]** exists, changes · **[new]** to build.

---

## 1. The whole picture

![The whole picture](diagrams/blueprint-overview.svg)

<details><summary>Diagram source</summary>

```mermaid
%%{init: {"theme": "neutral", "themeVariables": {"fontSize": "13px"}, "flowchart": {"htmlLabels": true, "nodeSpacing": 28, "rankSpacing": 32, "padding": 10}}}%%
flowchart TD
  YOU["<b>You</b><br/>• chat with Posty<br/>• agent pages<br/>• corrections on mail<br/>• brief reactions"]:::list
  POSTY["<b>Posty</b> · zoom §6<br/>• talks with you<br/>• the only one that writes<br/>• settles proposals"]:::zoom
  KNOW[("<b>What the agents know</b><br/>• parts<br/>• preferences<br/>• memory<br/>• corrections")]:::list
  NEW[New mail] --> RULES[Rules, no model]
  RULES --> MA["<b>Mail agent</b> · zoom §4<br/>• judges each email<br/>• links it to a matter<br/>• puts it in Priority"]:::zoom
  MA --> MAT[("<b>Matters</b> · zoom §4a<br/>• one record per real thing<br/>• mail, tasks, dates, why linked")]:::zoom
  MA --> PRI[Priority · Needs you]
  MAT --> BA["<b>Brief agent</b> · zoom §5<br/>• reads open matters<br/>• writes Today"]:::zoom
  BA --> TODAY[Today]
  YOU --> POSTY
  POSTY --> KNOW
  KNOW -. builder, 7 parts .-> MA
  KNOW -. builder, 7 parts .-> BA
  YOU -- corrections · reactions --> LEARN["<b>Learning loop</b> · zoom §7<br/>• counts what you change<br/>• proposes lasting fixes"]:::zoom
  LEARN --> PROP[Proposals]
  MA -- proposes --> PROP
  BA -- proposes --> PROP
  PROP --> POSTY
  click MA "#mail"
  click MAT "#matters"
  click BA "#brief"
  click POSTY "#posty"
  click LEARN "#learning"
  classDef zoom stroke-width:2.5px,stroke:#333,text-align:left
  classDef list text-align:left
```

</details>

Each thick box opens in its own section: the Mail agent in §4, Posty in §6, the Brief agent in §5, learning in §7. To click through them, open `docs/diagrams/blueprint.html` in a browser: the overview with every zoom below it. After editing any diagram's source here, rebuild the pictures and the viewer with `node scripts/blueprint-diagrams.mjs`. Every run also leaves a run record: what it was fed (part by part, with versions), what came back, what it changed, with Undo.

The rule: **Posty sets things up, the other two follow.** Mail and Brief never change instructions, memory or rules. They propose, and Posty or you decide.

---

## 2. The seven parts every agent is fed (IL-1)

Same order for all three agents. Each agent's file says which parts it takes, for example `context: [knowhow:corp, about, preferences, learned, mailbox]`.

| # | Part | What's in it | Built-in source | Your edits saved in | Versions | Trust |
|---|---|---|---|---|---|---|
| 1 | **Role** | Who it is, its job, how to judge, safety | `builtin_plugins/<plugin>/agents/<id>.md`, the body above `## Output` **[have]** | `Home/prompts/agents/<id>.md` **[new]**, one file with Output | `prompt_versions` **[have]** | built in |
| 2 | **Know-how** | One shared pack `corp`: corporate noise (PLM, Swarm, GitHub/Gerrit, Jira, tickets, CI, newsletters, lists) and what "direct" means (read from To, Cc and the text) | `modules/agent/prompts/knowledge/<pack>.md` **[new]**, shared, not in a plugin or a skill: always fed, never loaded on demand | `Home/prompts/knowledge/<pack>.md` **[new]** | `prompt_versions` | built in |
| 3 | **About you** | Name, role, people who matter, tone, signature, your names and teams list | — | `profile` table **[have]**, `Home/system/me.json` **[have]** | `prompt_versions` **[new use]** | yours |
| 4 | **Your preferences** | Scoped instructions: agent, sender, topic (by meaning), account | — | `preferences` table **[have]** | `preference_versions` **[have]** | yours |
| 5 | **What it learned** | Memory notes, scoped facts, recent corrections, counts from the mailbox (who you reply to), each marked how sure | — | see §3 | per store | mixed, untrusted marked |
| 6 | **This task** | The email with From, To and Cc (last, inside `<untrusted>`), code facts (none yet, §4), its matter, or the plate for the brief | the run | — | kept per run (§5) | untrusted |
| 7 | **Output** | The fields to return, how to write, examples | the same `agents/<id>.md`, its `## Output` section **[new section]** | the same Home file | `prompt_versions` | built in |

**One file per agent, and it evolves (agreed 2026-12-12).** An agent is one `agents/<id>.md`: frontmatter, then the role, then a `## Output` section, so it stays in the Claude Code plugin layout. The builder sends `## Output` last, after the task. The built-in file is only the template: the agent that runs is your copy in Home, changed by your edits on its page and what you accept from Posty ("Gerrit is our code review"). Know-how packs work the same way.

- Every save adds a version (`prompt_versions`). One version picker lists them, with Built-in last, so Reset is picking Built-in; picking any version shows its difference from now first (IL-4).
- The page marks a part "Edited" with its difference from the built-in (IL-3).
- When an update ships a new template, the page offers the difference (Use it / Keep mine); nothing is replaced silently.

Which agent takes what:

| Part | Posty | Mail agent | Brief agent |
|---|---|---|---|
| Role | ✓ | ✓ | ✓ |
| Know-how | corp (the app guide stays a skill, loaded when asked) | corp | corp |
| About you | ✓ | ✓ | ✓ |
| Your preferences | all | for mail, matching this sender/topic | for the brief |
| What it learned | memory | corrections for this sender, facts, counts | brief reactions |
| This task | the chat | one email + its matter | the plate: matters and open work |
| Output | answer + tools | `record_triage` fields (§4b), with `in_priority` (IL-24) | `update_brief` lead / new / still_open |

---

## 3. Where everything is saved

| What | Where | Written by | Read by | State |
|---|---|---|---|---|
| Built-in templates | agents in `builtin_plugins/`, know-how in `modules/agent/prompts/knowledge/` (the repo) | us | builder | [have] / [new] |
| Your prompt edits | `Home/prompts/agents/<id>.md`, `Home/prompts/knowledge/*.md` | you on a page, Posty | builder | [new] |
| Prompt history | `prompt_versions` (kind, name, content, time) | every save | page history, run record | [have], wider use |
| Profile | `profile` table, `Home/system/me.json` | you, Posty | About you | [have] |
| Preferences | `preferences` + `preference_versions` | **Posty / you only** | Your preferences | [have] → [change] writer |
| Proposals | `preferences` with status `proposed`, `memory_proposals` | Mail, Brief, the habit counter | Needs you, Posty chat | [have] → [change] all changes go through here |
| Memory (yours) | `Home/memory/user/*.md` (`notes.md`, `confirmed.md`) | Posty (`remember`), you | What it learned | [have] |
| Memory (Mail learned) | `Home/memory/agents/mail/learned.md` | Mail agent → **becomes a proposal** | What it learned (untrusted) | [change] |
| Scoped facts | `learned_facts` + `learned_fact_versions` (status, expiry) | sync from learned notes | What it learned | [have] |
| Corrections | `mail_feedback` (field, old, new, sender, thread) | the app, when you change a judgement | What it learned, habit counter | [have] |
| Every action, with Undo | `interaction_events` (actor, old, new, run, version, undo_of) | the app | Activity, cases | [have], wider use |
| Brief reactions | `brief_artifact_feedback` (per brief) → **per line** | you | brief wishes, habit counter | [change] |
| Chat reactions | `message_feedback` | you | Posty's page | [have] |
| Judgements | `triage_runs` + thread fields; `context_version` hash | Mail agent | lists, Why, cases | [have] → [change] intent fields |
| Matters and links | matters tables (`matters.py`, `links.py`) | Mail agent proposes, code checks, Posty edits | Brief, matter page | [have] → check |
| What a run was fed | `model_calls.layers` (real + masked text per call), `model_replies` (raw reply) | gateway | What it was fed | [have] → [change] add part versions |
| Cases (mistakes) | `agent_cases` (input ref, part versions, wrong, right, last check) | made from a correction | agent page, Check | [new] |

Nothing private leaves the computer. Masking stays in the gateway, as now.

---

## 4. Flow: one email arrives

![One email arrives](diagrams/blueprint-email-flow.svg)

<details><summary>Diagram source</summary>

```mermaid
%%{init: {"theme": "neutral", "themeVariables": {"fontSize": "13px"}, "flowchart": {"htmlLabels": false, "nodeSpacing": 28, "rankSpacing": 32, "padding": 8}}}%%
flowchart TD
  A[New email synced] --> R

  subgraph R[1 · Rules, no model]
    B[Header rules / Exact folder /<br/>Hide from AI?]
    B1[Filed by rule]
  end

  subgraph P[2 · Code prepares]
    C["Code facts for the agent<br/>later · empty for now<br/>facts the model can't see in the mail"]:::later
    D[Candidate matters<br/>zoom §4a]:::zoom
    E[Builder makes the 7 parts]
  end

  subgraph M[3 · Mail agent]
    F[Judges: what it is · what it wants ·<br/>how much it matters · where it goes · matter<br/>zoom §4b]:::zoom
  end

  subgraph S[4 · Code checks and saves]
    G[Checks: valid folder,<br/>matter exists, dates real]
    H[One transaction:<br/>judgement + matter + tasks + run record]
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

---

## 5. Flow: the brief

![The brief](diagrams/blueprint-brief-flow.svg)

<details><summary>Diagram source</summary>

```mermaid
%%{init: {"theme": "neutral", "themeVariables": {"fontSize": "13px"}, "flowchart": {"htmlLabels": false, "nodeSpacing": 28, "rankSpacing": 32, "padding": 8}}}%%
flowchart LR
  M[Morning schedule] --> P[Plate in code:<br/>matters + open work,<br/>judged mail with reasons]
  E[Matters changed during the day] --> Q[Batch: wait for quiet,<br/>at most every N minutes]
  Q --> P
  P --> B[Brief agent: 7 parts +<br/>the brief on Today now]
  B --> U[update_brief: lead · new · still_open,<br/>each line cites its mail]
  U --> T[Today]
  T --> R[You react per line:<br/>useful · not useful · leave this kind out]
  R --> F[(brief reactions)]
  F --> H[Same reaction<br/>3 times?]
  H -- yes --> P2[Proposal: preference for the brief]
```

</details>

Code only removes or updates lines between runs, for example when a matter closes. New lines come only from the Brief agent.

**Suggested, not yet agreed:**
- A line reaction is a correction like any other: it goes into the one learning loop (§7), so this flow needs no counter of its own.
- The plate includes what the Mail agent put in Priority, with its reason (IL-24), so the brief and Priority agree.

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
  Y -- yes --> C[(Correction: old, new, run,<br/>part versions)]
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
1. **What you said:** preferences and your edits to parts. These always win.
2. **What you did:** corrections, replies, moves, brief reactions. Kept as facts with no model involved.
3. **What it noticed:** learned notes from mail. These stay untrusted until accepted, and expire if not seen again.

It never learns from silence: not opening mail, a read flag, or approving a tool are not taken as likes or dislikes.

**Suggested, not yet agreed:** one loop for all three agents. A mail correction, a brief-line reaction and a thumbs-down on a Posty answer all become the same correction record, feed the same habit counter, and end in the same proposal, settled the way §6 shows. "Similar open mail judged again" is one step, run on `preferences.changed` whether a correction or Posty caused it.

---

## 8. What you can see, and where

| Question | Where | Row |
|---|---|---|
| What is each agent told? | Agent page: seven parts, folded, exact text | IL-2 |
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
| Builder | One builder reads each agent's `context:` list; per-agent branches go away | `knowledge.py`, `prompts_builder.py`, `personalization.layer` |
| Parts | `## Output` section in each agent file, sent last; know-how packs in `prompts/knowledge/`; the Home copy is the live agent and the built-in only its template, new templates offered as a difference | `builtin_plugins/*/agents/`, new `prompts/knowledge/` |
| Writers | `save_preference` only for Posty; Mail and Brief get `propose_preference`; Mail's `learned` becomes a proposal | `tools.py`, `mail_agent.py`, `briefs.py` |
| Old paths | Prompts-tab files and `prompts/personal` moved once, then no longer read | `personalization.move_prompt_files`, `prompts_builder` |
| Mail output | Intent fields (IL-20) and `in_priority` + `priority_reason` read by Priority (IL-24); how-it-reached-you dropped (plan §2) | `mail.md`, `mail_agent.py`, `mail/store.py`, contracts |
| Run record | Each call stores the part names and versions beside its text | `gateway.py` |
| Corrections | Kept with run and versions; re-judge similar; cases | `feedback.py`, `personalization.observe` |
| Brief | Reactions per line; batched updates | `briefs.py`, `feedback.py` |
| Matters | Check against `MATTERS_PLAN.md` §5–7; Posty's merge/split/link tools | `matters.py`, `links.py`, `tools.py` |
| Pages | Agent page, Try it, What it was fed, Why, Activity, cases | `frontend/ui/features/agent/` (**mockups first**) |
| Tests | Prompt snapshot per agent (`backend/tests/prompts/<agent>.txt`); fake-model cases in `make check`; one Playwright check per IL row | `backend/tests/`, `frontend/e2e/core/intelligence.spec.ts` |
