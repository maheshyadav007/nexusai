# Work intake and Night shift: architecture

**Replaced 2026-12-22 by `WAKEUPS_AND_TODOS_PLAN.md`** for to-dos from messages, which is smaller and reuses the mention run and routines. Night shift and the profile are replaced by `NIGHT_SHIFT_PLAN.md`. Kept as background for joining mail with messages.

Status, 2026-12-16: **architecture proposal, not built.** It replaces the first sketch from earlier today. The decisions in §14 go to the person before any build. Screens (§12) need a mockup first.

Two features share one architecture:

- **Work intake.** Turns asks found in mail, rooms, mentions and chats into one to-do list. Each to-do has a **label** (the group or project it belongs to) and **sources** (every place it was discussed), so the same discussion in a room and in an email becomes one to-do.
- **Night shift.** An overnight and weekly job that reads what happened (sessions, memory, messages, feedback) and keeps an organised **profile** of the person up to date. Everything else reads the profile to feel personal.

Both follow the same rule as the rest of the app: **the AI proposes, code checks, the person keeps.** Nothing the AI infers acts until it is kept, and anything done automatically has Undo.

---

## 1. Goals, non-goals, constraints

**Goals**
1. One to-do list, whatever the source: email, room, mention, Posty chat, or typed by hand.
2. Every to-do knows where it belongs (its label) and every place it was discussed (its sources).
3. The same ask is never two to-dos without the person seeing the choice.
4. Mentions route by who was addressed. Posty acts on a direct ask; on someone else's mention of the person it researches read-only and suggests.
5. A profile that is organised (Me, People, Projects, Rooms, Habits), versioned, explained by evidence, and correctable.
6. Every part can be switched off, tested alone with the fake model, and replaced without touching the others.

**Non-goals (for now):** re-judging past mail; sending anything on the person's behalf without asking; a separate label system next to Matters; learning from mail bodies at night (the Mail agent already does that while it runs).

**Constraints from ARCHITECTURE §1:**
- No polling: events and SSE.
- Contracts first: Pydantic, then the generated TypeScript.
- One door for model calls (`gateway`), one for tools (`policy` and `guard`), one for DB writes (repository plus a transaction with its durable event).
- Explicit state machines.
- Modules never read each other's tables.
- Additive, forward-only migrations.
- A weak model: small prompts, closed choices, code-side checks.

---

## 2. Concepts (one name each)

| Concept | What it is | Stored as |
|---|---|---|
| **Signal** | Something happened that might hold an ask: a new email, a tagged room message, a chat turn | the existing events (`mail.received`, `message.tagged`, `agent.turn_finished`) |
| **Ask** | A signal judged to request work, with who asked, who owns it, and a short title | the transient `Ask` contract (never stored on its own) |
| **To-do** | One piece of work the person or Posty owes | `tasks` (planner) |
| **Source** | One place a to-do was discussed: an email, a thread, a room message, a room, a session | `task_sources` (planner) |
| **Label** | Where a to-do belongs. This is a **Matter**. | `tasks.matter` (existing) |
| **Room link** | A room that belongs to a matter ("this group is for Project X") | `matter_rooms` (agent, new) |
| **Suggestion** | Anything proposed and not yet kept: a to-do, a merge, a room link, a profile row | the `suggested` state on each record |
| **Profile slot** | One named fact about the person, people, projects or rooms, with exactly one current value | `memory.slot` (new column) |
| **Night shift run** | One nightly or weekly pass | `night_runs` (agent, new) |

---

## 3. Component map

```mermaid
flowchart LR
  subgraph Inputs
    MAIL[mail module<br/>mail.received / triage]
    MSG[messages module<br/>message.tagged]
    CHAT[agent runtime<br/>agent.turn_finished]
    HAND[person<br/>Tasks screen]
  end

  subgraph agent module
    DET[Detectors<br/>code first, model second]
    INTAKE[Intake<br/>THE door for suggested work:<br/>match · label · owner · merge]
    LINK[Matters + matter_rooms<br/>labels]
    NS[Night shift<br/>nightly · weekly]
    PROF[Profile<br/>memory slots]
    KNOW[knowledge.py<br/>what agents are told]
  end

  subgraph planner module
    TASKS[(tasks + task_sources<br/>THE door for to-do writes)]
  end

  SEM[semantic module<br/>embeddings]
  UI[Tasks · Matters · What it knows<br/>via SSE]

  MAIL --> DET
  MSG --> DET
  CHAT --> DET
  DET -- Ask --> INTAKE
  HAND -- tasks.save --> TASKS
  INTAKE -- tasks.propose / tasks.add_source --> TASKS
  INTAKE <--> LINK
  INTAKE -- similar? --> SEM
  TASKS -- tasks.changed --> UI
  NS -- reads via queries --> MSG
  NS -- reads --> CHAT
  NS -- proposes --> PROF
  NS -- proposes room links --> LINK
  PROF --> KNOW
  LINK --> KNOW
  KNOW --> DET
```

**Two doors, kept apart:**
- **Intake** (agent) decides *what* a suggestion is: is it new, does it match something, which label, which owner. All the judgment lives here.
- **Planner** stores to-dos and their sources, and enforces the invariants: one live source row per place, legal state changes, and events in the same transaction. It knows nothing about models or matters' logic.

Detectors never write to-dos; they hand an `Ask` to Intake. The Tasks screen writes through `tasks.save` as it does today. **Intake is the only path for AI-made to-dos.** The Mail agent's `propose_task`, `create_tasks`, and routines all move behind it (§11, step 3).

---

## 4. Ownership (who owns which table, how others reach it)

| Module | Owns (tables) | Commands | Queries | Emits |
|---|---|---|---|---|
| planner | `tasks`, `task_sources`, `reminders` | `tasks.propose`, `tasks.add_source`, `tasks.end_source`, `tasks.transition`, `tasks.save`, `tasks.remove` | `tasks.list(filter)`, `tasks.get`, `tasks.open_candidates(since, matter?, people?)` | `tasks.changed`, `task.state_changed`, `task.source_added` |
| agent / intake | `intake_decisions` (log), `merge_offers` | `intake.decide_merge` (Merge / Keep both), `intake.undo` | `intake.why(task)` | `intake.decided` |
| agent / matters | `matters`, `matter_threads`, `matter_rooms` (new), `matter_events` | `matters.link_room`, `matters.unlink_room` | `matters.for_room`, `matters.labels` | `matter.changed` |
| agent / memory | `memory` (+ `slot`), `memory_versions` | the existing keep, decline and edit | `profile.get(prefix)` | `memory.proposed`, `memory.changed` |
| agent / night shift | `night_runs`, `night_cursors` | `night.run_now`, `night.set_enabled` | `night.status` | `night.finished` |
| messages | `chat_rooms`, `chat_messages`, … | (unchanged) | **new** `messages.since(cursor, limit)`, `messages.room(id)` | `message.tagged` (unchanged) |
| semantic | indexes | — | **new** `semantic.embed(texts)` | — |

Night shift reads rooms through `messages.since`, never by querying `chat_messages` directly. The messages module never learns that tasks exist.

---

## 5. Data model (additive migrations)

```sql
-- planner_tasks_state_001: one explicit state instead of status + proposed
ALTER TABLE tasks ADD COLUMN state TEXT NOT NULL DEFAULT 'todo';
   -- suggested | todo | in_progress | done | declined
ALTER TABLE tasks ADD COLUMN owner TEXT NOT NULL DEFAULT 'me';
   -- me | posty | agent:<id> | person:<id>
ALTER TABLE tasks ADD COLUMN asked_by TEXT;            -- person:<id>, or null
UPDATE tasks SET state = CASE WHEN proposed = 1 THEN 'suggested'
                              WHEN status = 'in_progress' THEN 'in_progress'
                              WHEN status = 'done' THEN 'done' ELSE 'todo' END;
-- status and proposed stay for one release, written from state by the repository (mirror).

-- planner_task_sources_001
CREATE TABLE task_sources (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  task INTEGER NOT NULL REFERENCES tasks(id),
  kind TEXT NOT NULL,        -- mail_message | mail_thread | room_message | room | session | manual
  ref TEXT NOT NULL,         -- 'message:812', 'room:4', 'session:abc'
  role TEXT NOT NULL,        -- origin | also_discussed | done_signal
  by TEXT NOT NULL,          -- person | intake | mail_agent | night_shift
  why TEXT NOT NULL DEFAULT '',
  added TEXT NOT NULL, ended TEXT, ended_why TEXT);
CREATE UNIQUE INDEX task_sources_live ON task_sources (task, kind, ref) WHERE ended IS NULL;
CREATE UNIQUE INDEX task_sources_origin ON task_sources (kind, ref) WHERE role = 'origin' AND ended IS NULL;
   -- the safety net: one place can be the origin of only one live to-do (replays and double detection end here)
-- backfill: every task with source_message/thread gets an origin row.

-- agent_matter_rooms_001
CREATE TABLE matter_rooms (
  room INTEGER PRIMARY KEY, matter INTEGER NOT NULL,
  state TEXT NOT NULL,       -- suggested | linked | declined
  how TEXT NOT NULL, why TEXT NOT NULL DEFAULT '', by TEXT NOT NULL, updated TEXT NOT NULL);

-- agent_intake_001
CREATE TABLE intake_decisions (     -- one row per Ask: what Intake did and why (audit + Undo + tuning)
  id INTEGER PRIMARY KEY AUTOINCREMENT, signal TEXT NOT NULL, -- 'message:812' / 'mail:55' / 'turn:9'
  outcome TEXT NOT NULL,     -- created | attached | offered_merge | ignored | not_an_ask
  task INTEGER, other INTEGER, score REAL, parts TEXT NOT NULL DEFAULT '{}', -- score breakdown
  undo TEXT, created TEXT NOT NULL);
CREATE UNIQUE INDEX intake_once ON intake_decisions (signal);   -- each signal decided once
CREATE TABLE merge_offers (
  id INTEGER PRIMARY KEY AUTOINCREMENT, a INTEGER NOT NULL, b INTEGER NOT NULL,
  state TEXT NOT NULL,       -- open | merged | kept_both | expired
  score REAL NOT NULL, created TEXT NOT NULL, decided TEXT);

-- agent_memory_slot_001
ALTER TABLE memory ADD COLUMN slot TEXT;   -- 'profile.role', 'person:17.relation', 'room:4.purpose'
CREATE UNIQUE INDEX memory_slot_active ON memory (slot) WHERE slot IS NOT NULL AND status = 'active';

-- agent_night_001
CREATE TABLE night_cursors (source TEXT PRIMARY KEY, last TEXT NOT NULL, updated TEXT NOT NULL);
CREATE TABLE night_runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL,   -- nightly | weekly
  state TEXT NOT NULL,       -- queued | reading | proposing | done | failed | skipped
  started TEXT NOT NULL, finished TEXT, counts TEXT NOT NULL DEFAULT '{}', error TEXT);
INSERT INTO schedules (title, prompt, kind, every, time, enabled) VALUES ('Night shift', '', 'night-shift', 'day', '02:00', 1);
INSERT INTO schedules (title, prompt, kind, every, weekday, time, enabled) VALUES ('Night shift, weekly', '', 'night-weekly', 'week', 6, '03:00', 1);
```

**Why a merged to-do is not deleted:** when the person merges A into B, A's sources move to B (each with `by=person`), A goes to `declined` with a `links` row `merged a→b`, and Undo reverses exactly that. This follows the house rule that a link is ended, never deleted.

---

## 6. Contracts (sketch)

```python
# contracts/planner.py
TaskState = Literal["suggested", "todo", "in_progress", "done", "declined"]
SourceKind = Literal["mail_message", "mail_thread", "room_message", "room", "session", "manual"]

class TaskSource(BaseModel):
    kind: SourceKind; ref: str; role: Literal["origin", "also_discussed", "done_signal"]
    by: str; why: str = ""; label: str = ""      # label filled by the query: "#plm-core", "Re: Budget"

class Task(BaseModel):                            # existing fields kept
    state: TaskState; owner: str = "me"; asked_by: str | None = None
    sources: list[TaskSource] = []; matter: int | None = None; matter_title: str = ""

class ProposeTask(BaseModel):                     # command: only Intake calls it
    title: str; due: str | None = None; owner: str; asked_by: str | None
    matter: int | None; origin: TaskSource; state: Literal["suggested", "in_progress"] = "suggested"

class AddTaskSource(BaseModel): task: int; source: TaskSource
class TransitionTask(BaseModel): task: int; to: TaskState; by: str

class TaskFilter(BaseModel):
    states: list[TaskState] = []; matters: list[int] = []
    origins: list[Literal["mail", "rooms", "posty", "me"]] = []; owner: str | None = None

# contracts/agent.py
class Ask(BaseModel):                             # never stored; Detector → Intake
    signal: str; title: str; due: str | None; asked_by: str | None
    addressed: Literal["posty", "me", "my_team"]; origin: TaskSource
    room: int | None = None; thread: int | None = None; people: list[str] = []
    trusted: bool                                 # false for anything other people wrote
```

---

## 7. State machines

**To-do** (planner enforces it; any other move is refused with `tasks.illegal_transition`):

```mermaid
stateDiagram-v2
  [*] --> suggested: Intake proposes
  [*] --> todo: person adds
  [*] --> in_progress: Posty takes a direct ask
  suggested --> todo: Keep
  suggested --> declined: ✕
  suggested --> declined: merged into another (Undo returns it)
  todo --> in_progress
  in_progress --> todo
  todo --> done
  in_progress --> done
  done --> todo: reopen
  declined --> suggested: Undo
```

`looks_done` stays a hint (a `done_signal` source) and never moves the state by itself.

**Merge offer:** `open → merged | kept_both | expired`. An offer expires when either to-do leaves `suggested` or `todo`.

**Room link:** `suggested → linked | declined`, and `linked → declined` on unlink. A declined pair is not suggested again for the same matter.

**Night run:** `queued → reading → proposing → done`; any step can go to `failed`, and `skipped` means there was nothing new. The cursor moves forward **only in the same transaction as the run's proposals**, so a crash re-reads and never loses or doubles anything.

---

## 8. Flows

### 8.1 Someone asks by email (existing path, rerouted)

1. The Mail agent's triage finds an ask.
2. Instead of calling `planner.add_task`, it builds an `Ask` and hands it to `intake.submit`. The handoff is a function call inside the agent module, made in the same run.
3. Intake decides as in §9 and calls `tasks.propose` with origin `mail_message:N` and `matter` from triage.

### 8.2 `@Posty do X` in a room (direct)

```mermaid
sequenceDiagram
  participant M as messages
  participant R as agent.rooms
  participant I as Intake
  participant P as planner
  participant RT as runtime
  M->>R: message.tagged(mentions_posty)
  R->>R: decided once? (agent_room_decisions)
  R->>I: Ask(addressed=posty, trusted=true, origin=room_message)
  I->>P: tasks.propose(owner=posty, state=in_progress)
  P-->>I: task id (+ task.state_changed)
  R->>RT: dispatch(turn, permission_mode=direct_mode, task=id)
  RT-->>P: tasks.transition(done) when the run reports done
```

The run is linked to the to-do (`agent_turns.task` already exists), so the Tasks screen shows "Posty is on it" and the run's result. A short direct ask ("@posty what time is the sync?") is **not** made a to-do. The detector only makes an Ask when the run uses a write tool or takes more than one step, decided after the run (`agent.turn_finished`). This keeps quick questions out of the list.

### 8.3 Someone mentions the person (on their behalf)

1. `message.tagged(mentions_me | mentions_my_team)`.
2. Rooms checks the room's `posty_rules.on_me`, or the `works_for_me` level.
3. Rooms dispatches a run with `permission_mode=plan` (read-only) and a **closed task**: "Is this an ask of the person? If yes, give the title, due date and who asked. You may read mail, docs and the room."
4. The run's only write is `submit_ask`, a tool that hands an `Ask` to Intake. It is allowed in plan mode because it only creates a suggestion. It is listed as plan-safe in `policy.py`.
5. Intake proposes with `owner=me`, `asked_by=person:<sender>`, `state=suggested`, and the room's matter as the label.
6. Research notes go on the to-do (notes plus links). A reply draft is made only when the person asks (§14.3).

### 8.4 The same discussion in a room and in an email

Intake runs the match (§9). The outcome is one of:
- **Attach** (high score): a `task_sources` row is added with role `also_discussed`. The to-do now shows both the room and the email thread as sources. The timeline says "Also discussed in #plm-core", with Undo.
- **Offer** (middle score): a `merge_offers` row is created, and the Tasks screen shows "Same as *Send PLM budget*? Merge / Keep both".
- **Create** (low score): a new suggestion.

### 8.5 Keep, ✕, Undo

Each is `tasks.transition`. Every automatic Intake outcome stores its `undo` in `intake_decisions`, and `intake.undo(id)` replays it backwards in one transaction. Undo after the person has edited the to-do is refused with a clear message, never half-applied.

### 8.6 Nightly run

```mermaid
sequenceDiagram
  participant S as scheduler
  participant N as Night shift
  participant Q as queries (messages.since, sessions, memory)
  participant G as gateway (cheap model)
  participant V as validator (code)
  participant Mem as memory
  S->>N: schedule.due(night-shift)
  N->>Q: read since cursors (person turns, own room posts, declines/keeps, room topics)
  alt nothing new
    N-->>S: run skipped, 0 model calls
  else
    loop per batch (≤20 turns or 1 room-day)
      N->>G: closed prompt → ops JSON
      G-->>N: [add|update|merge|expire|conflict]
      N->>V: slot known? evidence ids real? touches only proposals?
    end
    N->>Mem: proposed rows + versions; cursors moved (same tx)
    N-->>S: night.finished(counts) → brief line "Learned overnight: 3"
  end
```

**Weekly run:** no new reading. It goes over all active rows to merge duplicates, expire stale ones (archived rooms, done matters) and raise conflicts. It also suggests room→matter links and finds merge offers among open to-dos that Intake missed.

---

## 9. Intake: the matching algorithm (code, not the model)

```
decide(ask):
  if intake_decisions has ask.signal: return             # replay-safe
  if task_sources has live origin (ask.origin): return   # already a to-do
  label  = ask.matter or matter_rooms[ask.room].linked or matters.for_thread(ask.thread)
  owner  = posty if ask.addressed == posty else me
  cands  = tasks.open_candidates(since=14d, matter=label, people=ask.people)   # ≤ 30
  best   = max(score(ask, c) for c in cands)
  score  = 0.55·cos(embed(ask.title), embed(c.title))      # semantic.embed, cached per task
         + 0.20·same_label + 0.15·people_overlap + 0.10·time_closeness
  if best ≥ T_attach and c.state in {suggested, todo, in_progress}: attach
  elif best ≥ T_offer:  create suggested + merge_offer(open)
  else:                 create
  write intake_decisions(signal, outcome, score parts, undo)   # same transaction
```

- The thresholds are config values (`defaults.toml`). Starting points are `T_attach = 0.85` and `T_offer = 0.6`, tuned on the made-up mailbox and rooms (`e2e/core/mailbox.ts`, `tests/message_worlds.py`).
- A **kept** to-do can receive an `also_discussed` source automatically, which is harmless and undoable. Two kept to-dos are only ever *offered* a merge.
- The weights stay in code and their parts are stored per decision, so "Why is this here?" on hover can say exactly why: "Same people as the email from Sara, 2 days apart".
- If semantic is off or has no model yet, the score falls back to `textmatch.same` plus the other three parts. Intake still works, with fewer attaches.
- **Tuning metric:** the Undo rate on attaches, and the "Keep both" rate on offers. Both come from `intake_decisions`.

---

## 10. Trust, permissions and safety

| Input | Trusted? | What it may cause |
|---|---|---|
| The person's own message or `@posty` | yes | a run in `direct_mode` (default auto); an `in_progress` to-do |
| Others' messages, mail, room text | **no** | only suggestions (to-dos, room links, profile rows). Never an active memory row, never a sent message, never a kept to-do |
| Night shift ops | no (they come from a model) | proposed memory rows only. The validator rejects any op that edits a row the person kept |

- Plan mode keeps the branch's rule (read-only tools) plus one plan-safe write, `submit_ask`.
- Room sessions stay `untrusted=1` (existing).
- Profile slots never store anything about other people that wasn't said in a room or mail the person is in. Evidence ids are kept, so every row can show "from your chat, 12 Dec".
- Everything goes through the gateway, so masking, pacing and logging apply. Night shift has its own usage line on the meter, and no limits by default.

---

## 11. Migration and build order

Each step ships alone, passes `make check`, and has one check with the fake model. The order keeps the app working at every step.

| # | Step | Depends on | Check |
|---|---|---|---|
| 1 | Planner: `state`, `owner`, `asked_by`, mirror columns, `tasks.transition` | — | the old task tests pass unchanged; illegal transitions refused |
| 2 | Planner: `task_sources` + backfill + `tasks.add_source` + origin uniqueness | 1 | a mail-born task has one origin; the same origin twice is refused |
| 3 | Intake module with *create only*; reroute `propose_task`, Mail agent, `create_tasks`, routines | 2 | every AI to-do has an `intake_decisions` row; a replayed signal adds nothing |
| 4 | `semantic.embed` query + matching (attach, offer, create) + `merge_offers` + Undo | 3 | the same ask in a room and in an email gives 1 to-do with 2 sources; mid score gives an offer; Undo restores |
| 5 | `matter_rooms` + label resolution + `matters.labels` | 3 | a linked room's asks carry its matter |
| 6 | Merge the team-rooms branch; mention flows §8.2–8.3; `submit_ask` plan-safe | 3, 5, branch | `mentions_me` in plan mode gives a suggested to-do and no other write tool ran |
| 7 | `memory.slot` + `profile.get` + knowledge sections | — | a slot update keeps the old version; one active row per slot |
| 8 | Night shift nightly: cursors, runs, batches, validator | 7, messages.since | a fake transcript gives a proposed `profile.hours` row with evidence; a second run makes 0 model calls |
| 9 | Night shift weekly: merge, expire, conflict, room-link suggestions, missed merge offers | 5, 8 | two duplicate rows give one merge proposal |
| 10 | Screens (mockup first): Tasks filters and sources, merge offer, room link, the "What it knows" profile | 4–9 | Playwright core rows |

Steps 1–5 and 7 are independent of the team-rooms branch. Step 6 waits for it. Steps 7–9 can run beside 3–5, because they touch different tables and files.

---

## 12. Where it shows (needs mockups, not designed here)

- **Tasks:** one list. The Filter popover has State (Suggested · To do · Done), Label (matters), From (Mail · Rooms · Posty · Me), and Owner. At rest each row shows its title and due date. On hover it shows source chips ("#plm-core", "Re: Budget"), who asked, and why it's here. Merge offers sit with the suggestions, each with Merge or Keep both.
- **Room header:** the room's label. A suggested link appears as "Is this room for *PLM release*? Keep / ✕".
- **What it knows:** Me · People · Projects · Rooms · Habits, grouped by slot prefix. Each row shows its evidence and history.
- **Morning brief:** one line, "Learned overnight: 3 · 2 to-dos from rooms".

## 13. How the profile is used (so it changes the UX, not just storage)

| Consumer | Reads | Effect |
|---|---|---|
| Intake | `room:*.purpose`, `project:*` | labels without asking twice |
| Mention triage | `person:*.relation` | asks from a manager rank first and get a due date by default |
| Mail agent and Brief | `profile.*`, `person:*` | priority, reply tone, what to put first |
| Notifications | `profile.hours` | holds non-urgent pings outside working hours (later) |
| Posty chat | all, through `knowledge.py` with a per-section budget | answers in context ("your PLM release") without being told again |

## 14. Decisions for the person (each with a recommendation)

1. **Labels are Matters**, not a separate label list. *Recommended.* One concept: rooms and threads both hang off it.
2. **Auto-attach in the high band:** should a second source be added silently with Undo, or always asked? *Recommended: silent plus Undo*, and merging two to-dos the person kept is always asked.
3. **When someone mentions you:** Posty researches read-only and suggests the to-do, and drafts a reply only when you ask? *Recommended.*
4. **A direct @Posty ask becomes a to-do** only when it is real work (used a write tool or took several steps)? *Recommended.*
5. **Night shift on by default** at 02:00, plus a weekly pass on Sunday at 03:00? *Recommended on*, with its own line on the usage meter.
6. **Merge the team-rooms branch before step 6?** Yes; step 6 depends on it.

## Sources

- Letta, sleep-time compute (paper arXiv 2504.13171): https://letta.com/blog/sleep-time-compute · https://docs.letta.com/guides/agents/architectures/sleeptime/index.md · https://forum.letta.com/t/sleeptime-agents-for-memory-consolidation-best-practices-guide/154
- Anthropic, components of agent memory: https://anthropic.com/research/components-of-agent-memory
- Cross-channel task capture, no published dedupe method found: https://www.g2.com/sellers/weesp-ai-inc · https://www.ischool.berkeley.edu/programs/mids/capstone/2025b-summer/taskminer
