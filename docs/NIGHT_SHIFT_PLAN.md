# Night shift: learning about the person

Status, 2026-12-23: **all six steps built and merged, tested with the fake model only; nothing in §9 is measured yet.** The first real run was at 02:00 on 2026-12-23: 6 seconds, no errors, 2 chats read, one suggested habit. It passed over every chat with Posty (below, step 2); fixed the same day, and they're read again on the next run. Left: the feedback dashboard (IL-29), mockup first. Category 2 on the planning board (`TODO.md`). What was decided is in §11. It replaces the Night shift and profile parts of `PERSONAL_LAYER_AND_TODOS_PLAN.md`, and takes over the consolidator (IL-29, `INTELLIGENCE_LAYER.md` §14), so there's one learner, not two.

**To check after the next run** (it goes over the last 30 days of chats again, since the first one skipped most):

1. Chats with Posty were read: more than the 2 model calls of the first night, about 20 expected.
2. The notes on the Memory page are worth having, each with the right quote.
3. Whether one-time requests still become habits. The first night made one from a single "@routines Every weekday at 9am…", which reads as an order already carried out, not something to remember. If it happens again, the prompt needs a line about it.

**Parked by the person:** where and how Posty asks about what it guessed. This plan is the learning only.

---

## 1. Goal

**After every run, the person has to explain less.** Posty reads back over the day, learns who the person is and how they work, and uses it from the next chat on. Work gets faster because the agent already knows the project, the people and the way they like it done.

It worked if:

1. "Prepare the PLM status" works without saying what PLM is, who's in it or which format.
2. The person stops correcting the same thing twice.
3. Work they ask for again and again is offered as a routine.
4. Everything learned can be seen, traced to what it came from, corrected and removed.

What has to stay true:

- **Nothing learned from other people's words is used by itself.** Mail and room text can never teach Posty by themselves.
- **What the person wrote is never changed** by Night shift.
- **Nothing new means no model call.**
- **Learning applies from now on.** Mail already judged isn't judged again (IL-15).

---

## 2. Mental model

> **The day leaves traces → Night shift reads the new ones → it writes short notes → agents are given the ones that fit.**

It's what a good assistant does at the end of the day: go over what happened, and note what to remember.

Five things are worth noting:

| Topic | Holds | Example | What it speeds up |
|---|---|---|---|
| **me** | role, team, working hours, language | "Leads the PLM team in Bangalore" | every chat |
| **person** | who someone is to them | "Ravi is their manager" | priority, tone |
| **project** | what it is, who's in it, where its things are | "PLM: release in March, with Ravi and Ana. Plan in Documents › PLM" | finding things, status work |
| **style** | how they like things done | "Wants replies in three lines, no greeting" | right the first time |
| **habit** | what they do again and again | "Asks for a status report most Fridays" | becomes a routine |

---

## 3. What exists today

| Piece | Where | State |
|---|---|---|
| Memory: facts and instructions, each with source, evidence, versions, who it's about, which agent, expiry | `agent/memory_rows.py`, table `memory` | reuse. Saving the same thing again adds its evidence; with no evidence and nothing changed, nothing is saved (2026-12-23). A declined row stays declined |
| Three states: `proposed`, `active`, `declined`. Only `active` reaches agents | the same | reuse |
| "The person's own words, quoted" checked by code before anything is active | `tools.write_status`, `_person_words` | reuse the rule |
| Which rows a run is given: instructions first, then facts by keyword and meaning, up to `factsChars: 2000` | `agent/recall.py` | extend (§6) |
| What the person did: re-marks, moves, replies, dismissed matters, tasks changed, 👍/👎 on answers | table `feedback` | reuse |
| Every chat message, with who started it | `agent_turns` (`text`, `origin`) | reuse |
| Local meaning search, no model call | `semantic` module | reuse for spotting repeats |
| Built-in timed jobs with catch-up after the app was closed | `schedules` (`kind = 'mail-brief'`) | reuse the pattern |
| Built-in agents that do one job and take no other work | `builtin_plugins/nexusai/agents/interview.md` | reuse the pattern |
| The Memory page: filter by kind, agent, person, source | `MemoryTable.tsx` | shows Night shift's rows with no new screen |

**What's missing:**

1. **Nothing looks back.** Posty saves something only when it notices during a chat, at most 3 per run.
2. The only learning from corrections is one rule: the same correction three times for one sender (`propose_from_correction`, gone since step 3).
3. A fact has no topic, so "who I am" competes for room with everything else.
4. Nobody notices repeated requests.
5. How the person changes Posty's drafts before sending isn't recorded (`handle_sent` records that they replied, not what they changed).

---

## 4. How a run works

```mermaid
flowchart LR
  A[Collect<br/>code] --> B[Read<br/>model]
  B --> C[Check<br/>code]
  C --> D[Save<br/>code]
  D --> E[Agents use it<br/>from the next run]
```

Code does everything it can. The model does one small thing: say what a piece of the day shows.

### 4.1 Collect (code)

Only what's new since the last run, by a cursor for each source:

| Source | What's taken | First version |
|---|---|---|
| Chats with Posty | the person's messages, with a line of what each was about | yes |
| Feedback | what they changed, from what to what, grouped by sender and by kind of change | yes |
| Suggestions they kept or dismissed | tasks and memory | yes |
| Repeated requests | see 4.5 | yes, step 4 |
| Their edits to Posty's drafts | draft against sent | step 5 |
| Their own messages in rooms | | later |
| Mail | nothing. The Mail agent already learns from mail | no |

- Chats they archived count. Chats they deleted don't.
- Mail kept from the AI stays out, including where a chat quoted it.
- Split into batches of about 20 messages, one chat at a time, so a small model sees one subject.

### 4.2 Read (model)

One short prompt per batch. It gets the batch, and the notes that might already cover it (found by the same recall agents use). It may only answer with these, through one tool:

| Answer | Meaning |
|---|---|
| **new** | a note: topic, one sentence, and the words it's based on |
| **same as #12** | seen again: adds the evidence |
| **#12 changed** | says something different now, with the words that show it |
| **nothing** | the usual answer |

It has no other tools. It can't read mail or files, send, or change anything.

Its prompt, as a draft to edit:

> You're going over what the person said and did today, to help their assistant know them better. Note only what will still be useful in a month, and that would save them explaining it again.
>
> - Good notes: who they are, who people are to them, what a project is, how they like things done.
> - Not notes: what they asked today, one-off details, anything already known, anything you'd only be guessing from one remark.
> - One short sentence each, and the exact words it comes from.
> - Never note health, pay, family, beliefs, passwords, or opinions about colleagues.
> - Most batches have nothing worth noting. Then say nothing.

### 4.3 Check (code)

A note is dropped unless:

1. Its quote is really in the batch, word for word, three words or more.
2. Its topic is one of the five.
3. If it says "same as" or "changed", that note exists and was shown to it.
4. It isn't one the person already declined (compared by meaning as well as words).
5. It has no secret in it (the same masking rules the gateway uses).
6. The run hasn't saved **10** new notes already.

### 4.4 Save (code): what's used at once, and what waits

| Where it came from | Saved as |
|---|---|
| A **fact** in the person's own words, in their own chat, whatever it read | **active**: used from the next run, with Undo |
| A plain **fact** an agent or its tools found, backed by what they showed | **active**, topic "found" |
| Anything said in a room | proposed |
| Anything guessed from behaviour or feedback | proposed |
| Any **instruction** (it changes how agents behave) | proposed |
| "#12 changed", where the person wrote or edited #12 | proposed beside it. Theirs stays as it is |
| "#12 changed", where Night shift wrote #12 and they never touched it | a new version of it |

This is today's rule for what Posty saves in a chat, kept as it is. `source` is "Night shift", and the evidence names the chat and message, so the Memory page can show where it came from.

Proposed notes are on the Memory page and reach no agent. How they get answered is the parked part. Until then, a guess seen on **5 different days** isn't promoted by itself: only the person does that.

### 4.5 Repeated requests (code first)

1. Code compares the person's requests of the last 30 days by meaning, locally, with no model.
2. A group counts when it has **3 or more, on different days**.
3. Only then is the model asked for one sentence: what the work is, and when it tends to happen.
4. It's saved as a proposed **habit**. Turning it into a routine is `create_routine`, which already proposes, tries and waits for Keep.

### 4.6 Tidying, each night

No new reading. Over Night shift's own notes only:

- merge those that say the same thing
- expire facts with nothing behind them for 90 days, except **me** and **person**
- expire proposed notes nobody answered in 60 days
- mark two that disagree, so the newer is used and the older shown as replaced

Everything keeps its version, so all of it can be undone.

---

## 5. When it runs

- **At 02:00 if the app is open.** Otherwise at the next start, before the morning brief, which waits for it for at most 10 minutes, also when the night is due but not in line yet (2026-12-23).
- **At most once a day.** After five days away it's one run that carries on from the cursor, not five.
- **Only while the person isn't in a chat.** If they start one, it stops after the batch it's on and carries on later.
- The cursor moves only when a batch is saved, in the same transaction. A crash repeats one batch at most, and saving the same note twice adds evidence, not a copy.
- **A switch** turns it off. What it learned stays.

It's a wake-up set by the app (`WAKEUPS_AND_TODOS_PLAN.md` §2), but it needs nothing from that build: built-in schedules already run this way. The one-day limit there is about acting on old messages. Night shift only reads, so it doesn't apply.

---

## 6. How agents use it

Learning without using it changes nothing, so this ships with it.

1. **`memory` gets `topic`** (`me`, `person`, `project`, `style`, `habit`, or empty for today's rows).
2. **`me` and `style` always go first**, up to 600 of the 2,000 characters. They matter in every chat, and today they'd lose their place to whatever matched a word.
3. **`person` and `project` go in when they fit the request**, by the recall there is now.
4. **`habit` isn't pushed.** It's for offering a routine.
5. The rest is one `read_memory` away, as now.
6. **Every agent benefits**: Posty, the Mail agent and the Brief writer read the same table, each by its own file.

Asked "why did you do that?", the run view already shows which notes a run was given (IL-7).

---

## 7. Data

Forward-only migration:

```sql
ALTER TABLE memory ADD COLUMN topic TEXT NOT NULL DEFAULT '';

CREATE TABLE night_cursors (source TEXT PRIMARY KEY, last TEXT NOT NULL, updated TEXT NOT NULL);

CREATE TABLE night_runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL,   -- nightly | weekly
  state TEXT NOT NULL,                                        -- running | paused | done | failed | skipped
  started TEXT NOT NULL, finished TEXT,
  read INTEGER NOT NULL DEFAULT 0, saved INTEGER NOT NULL DEFAULT 0,
  counts TEXT NOT NULL DEFAULT '{}', error TEXT);

INSERT INTO schedules (title, prompt, kind, every, time, enabled)
  VALUES ('Night shift', '', 'night-shift', 'day', '02:00', 1);
```

- New file `agent/night_shift.py` holds collect, check and save. The prompt is an agent file, `builtin_plugins/nexusai/agents/night-shift.md`: not a teammate, not on the Agents chart, takes no work, like the interview.
- Notes are written only through `memory_rows.write` and `edit`. No second door.
- `night-shift` joins `BUILT_IN_KINDS`, so it never shows as a routine.
- Its model use has its own line on the usage meter.

---

## 8. Steps

Each ships alone on its own branch, passes `make check` with the fake model, and gets a changelog entry and guide update. Core list rows are added as each step starts; IL-29's row is reworded to this plan.

### Step 1. Topics, and the basics always given

- `memory.topic`, set by `write_memory` too, and the recall order in §6.
- **Done when:** with 200 facts, "who I am" is in every chat's prompt; a project's notes come when it's named and not otherwise; the retrieval set (`il_retrieval.py`) scores no lower than before.
- **Worth having alone:** what the person tells Posty today is used better.

### Step 2. The nightly run, from chats

- Collect, read, check and save, the cursors, the schedule and the switch.
- **Done when, on a made-up fortnight of chats with known answers:** the facts said in the person's words are active, with the right quote; guesses are proposed; what's in mail or quoted from others teaches nothing; a second run makes no model call; a crash midway loses and doubles nothing; closed at 02:00, it runs at the next start; starting a chat pauses it; a declined note never returns.

**Built 2026-12-22. What was settled while building:**

- **Cursors are one for each chat** (`chat:<session>`), since a batch is one chat's; `since` holds how far back the first run looked.
- **A project or person counts as fitting the request** when it's named, or when its meaning stands out, not merely when it's nearest. Since 2026-12-26 also when the request uses a word of its own that few other notes have; a project needs two, so one common word still doesn't bring it.
- **`memory_versions.author`** says who wrote each version. That's how a row the person edited is told from Night shift's own.
- **Own words:** code, quoted lines, pasted emails and chats, letters and long blocks are cut before the model sees a message, and what's left of such a message only proposes.
- **Active needs more than a quote:** every name and number in the note must be in the sentence, most of its words too, with no maybe, no "today", no opposite. Otherwise it's proposed.
- **A chat is clean** unless others speak in it (a room). Until 2026-12-25 one that read mail or files wasn't; see Step 7.
- **A suggestion of Night shift's own becomes active** when the person later says it outright in a clean chat. Seen again and again as a guess, it never does.
- **A chat stays out when it opened, or had attached, mail kept from the AI.** Mail only listed in it doesn't count (2026-12-23): Posty is given the day in every chat, and one email of it filed away later kept them all out.
- **At 10 new notes** the run stops without moving that chat's cursor, and the next night carries on there.
- **The switch** has its own Learning card in Settings › Privacy.

### Step 3. From corrections

- Feedback grouped by code and read the same way. `propose_from_correction` goes once this passes the cases it covers.
- **Done when:** the fixture corrections give one proposed note with its evidence, and one-off corrections give none.

**Built 2026-12-22. What was settled while building** (steps 4 and 5 work the same way):

- **Code finds the group, its evidence and who it's about; the model only words it**, in one sentence, with a short prompt of its own (`prompts/night-corrections.md`). So there's no quote to check. Instead a wording is dropped when it has a name or number the group doesn't, something private, or what they already said no to for the same sender.
- **A group is three emails from one sender with the same re-mark** (folder, status or importance), and none after them that says otherwise. An email counts once, by what they last made it; one they took back doesn't count. This is what the old rule covered, and `propose_from_correction` is gone. Suggestions now come overnight, not on the third correction.
- **More of the same adds evidence with no model call.** A new wish rewords Night shift's own open suggestion. One they answered is left alone.
- **Mail kept from the AI, in the trash or gone** is left out, so moving mail into a kept folder teaches nothing.
- **Not read yet:** matters dismissed, tasks kept or dismissed, and 👍/👎.
- **Each part has its own switch** under the main one, on to start with.
- **A chat deleted while it's being read** leaves nothing behind (step 2's run too).

### Step 4. Repeated work

- 4.5, ending in a proposed habit.
- **Done when:** three Friday requests worded differently give one habit; three on one day give none; two unrelated ones aren't joined.

**Built 2026-12-22. What was settled while building:**

- **Compared by words, and by meaning when search by meaning is on**, all on this computer. With it off, only requests worded nearly alike are found.
- **Every request in a group is close to one of them**, so a chain of small steps can't join two different things.
- **Requests that are only a thank-you, private, or from a chat that read mail kept from the AI** aren't compared.
- **The evidence is each request in the person's words.** If its chat is deleted the words stay and nothing points at it. One deleted while the habit is being worded saves nothing that night.
- **How close in meaning is close enough** is a guess until it's measured on the real embedding model (`night_shift._strong`).

### Step 5. How they like drafts

- Record what changed between Posty's draft and what was sent, then read it as feedback.
- **Done when:** five replies shortened the same way give one proposed style note.

**Built 2026-12-22. What was settled while building:**

- **Posty's wording of a reply is kept until it's sent** (`agent_drafts`, one for each conversation, 60 days at most), since the draft is overwritten as they type. What was sent is compared without the quoted mail and the signature.
- **Changed and sent is one feedback row**, `edited`. Sent as drafted, nothing is recorded: silence teaches nothing. With less than half the words in common, or only a few everyday ones, it's their own reply, not an edit. Once any reply is sent there, the draft is done with (2026-12-23).
- **Code names the kinds of change:** shorter or longer by a quarter or more, greeting or sign-off added or taken out. A kind counts with 5 replies, and more than half of the last 20 they changed. Anything else about the wording isn't grouped yet.
- **One note covers every kind that counts**, and is reworded when another joins. A rewording that fails is tried again the next time they change a draft (2026-12-23).
- **Posty's own sends** don't count, nor do agents read whole replies through `read_feedback`.
- **Not recorded:** new emails that answer nothing, and forwards.

### Step 6. Weekly tidying (4.6)

- **Done when:** duplicates become one with both sets of evidence, nothing the person wrote changes, and every change can be undone.

**Built 2026-12-22. What was settled while building:**

- **It runs at the end of a night**, a week after the last time (or after the first night), all in one transaction with its own `weekly` line in `night_runs`. No model call.
- **Only notes whose every version is Night shift's own.** One the person wrote, edited, answered or put back is theirs for good.
- **Nothing is deleted.** A note that's retired expires, and `replaced_by` names the one kept instead, shown on the Memory page. Restoring its earlier version undoes it.
- **Joined:** the same words with the same names in the same order, for the same agent, account and sender. Two suggestions are also joined by meaning; a note in use never is.
- **Disagreeing** is only what code can be sure of: all the same but for one month, one time or count, or a "not". A suggestion never retires a note in use.
- **Said again, an expired note is back**, with its evidence. Only guessed at again, one that was in use waits as a new suggestion.
- **Expired suggestions** aren't asked about.

### Step 7. Posty's side, each night (2026-12-25)

- **Posty's answers and tool results are read too**, in a model call of their own (`prompts/night-found.md`), under the same cursor per chat. The person's words are never judged together with other people's text.
- **A found fact must be backed** by what the tools showed. An order, a secret, a private topic or a guess about the person isn't kept as a fact.
- **Order of a night:** corrections, tidying, chats, habits, drafts.
- **Tidying runs each night.** Pairs already compared are in `night_checked` and are compared again only when one of them changes. Found notes don't expire.
- **How often** is `night_every`, 1 to 7 days, at the time in its own schedule row. A new time is kept even on a day it already ran (`night_moved`).
- **What it learned** is on its own sheet on Routines, with Undo per note. Not on Today (the person, 2026-12-26).

**Order:** 1, then 2. After that 3, 4, 5 and 6 are independent, but all touch `night_shift.py`, so one at a time.

**Parked with "how Posty asks":** a "Learned last night" list on Today, keeping or dismissing there, and asking. Known problem to fix then: the present question goes on the first reply after the brief in **any** chat, a room's included (`asks.moment`).

---

## 9. How we'll know it works

| Measure | How | Aim |
|---|---|---|
| Finds what it should | made-up fortnight with about 30 known facts, real model | 7 in 10 or more |
| Doesn't make things up | the same, notes nobody can support | none active |
| Notes are wanted | share of active notes the person undoes | under 1 in 10 |
| **They explain less** | the same 10 requests with and without the notes, judged on whether Posty had what it needed | clearly better with |

The real-model runs spend the ChatGPT allowance, so each is asked for first. They need a small model too, since that's the target.

---

## 10. Risks

| Risk | What limits it |
|---|---|
| It learns something wrong and it's used everywhere | only quoted facts are used by themselves; each shows its source and has Undo |
| A true quote, wrongly understood ("Ravi is my manager for this one") | the quote is kept beside the note; "nothing" is the usual answer; measured in §9 |
| A pasted email read as the person's own words | chats that read other people's text only propose. Text pasted into a clean chat isn't caught by that, so long pasted blocks are left out of what counts as their words |
| Memory fills with trivia | 10 a night, the "still useful in a month" test, nightly tidying |
| It feels like being watched | topics it never notes (4.2), everything visible, one switch |
| It costs too much | nothing new means no call; one small prompt per batch; its own line on the meter |
| It slows the morning | the brief waits 10 minutes at most, and a chat always goes first |

---

## 11. Decided (the person, 2026-12-22)

1. **Facts the person said themselves are used at once, with Undo.** Guesses, and anything that changes how agents behave, wait.
2. **It runs at 02:00 if the app is open**, otherwise when it's next opened. The morning brief waits for it for at most 10 minutes.
3. **The first run looks back 30 days** of chats.
4. **Never noted:** health, pay, family, beliefs, passwords, opinions about colleagues.
5. **On by default**, with a switch in Settings.
