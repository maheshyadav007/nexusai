# Memory: one structure, three kinds

> **Superseded 2026-12-03 by `MEMORY_AND_RULES_PLAN.md`.** Kept for its analysis of what was wrong.

Asked 2026-12-01 (review items 13 and 16): "this memory layer is a pain, handle it carefully and structurally". `/remember` still goes through Posty, so it words and chooses what to keep. This is the plan; nothing is built until the person approves it.

## What's wrong today

Where memory lives now, all of it put in front of the agents:

| Place | Written by | What it holds |
|---|---|---|
| Settings › Me (profile) | The person | Name, role, VIPs, about, tone |
| `memory/user/notes.md` | `remember`, when the chat hasn't read mail | What the person said |
| `memory/agents/mail/learned.md` | `remember` after mail, the Mail agent's triage, the bulk sort's group notes, `save_what_i_learned` | Guesses from mail |
| `memory/user/confirmed.md` | Confirm on "What it knows" | Guesses the person confirmed |
| `learned_facts` table | Copied from `learned.md` by `facts.sync` | The same guesses, scoped |
| `memory_proposals` table | `memory.propose` | Facts waiting for a yes |
| Preferences (`personalization.py`) | `save_preference`, corrections | How agents should work |
| Feedback corrections | The person's fixes | Recent corrections |

The problems:

1. **Who said it is decided by the chat, not by the fact.** `remember` checks "has this chat read mail?". Posty nearly always has, so what the person typed (`/remember I'm vegetarian`) is filed as a guess from mail. On the work machine `notes.md` had 1 line and `learned.md` 389.
2. **`learned.md` is mostly not memory.** The bulk sort writes each mail group's description ("Guess from mail: Domino's promotes a game and food offer") and triage adds per-email notes. They crowd out real facts: learned notes may take half of what the Mail agent is told.
3. **Four tools overlap**: `remember`, `update_memory`, `save_preference`, `save_what_i_learned` (plus `forget`). A small model tries them one after another, and only some ask first, which is the "asked, then saved, then saved again without asking" in item 13.
4. **The same guess lives twice** (`learned.md` and `learned_facts`), kept in step by a sync.

## The structure

Three kinds, each with one home, one way in, and one place on "What it knows":

| Kind | Home | Way in | Trusted | Shown as |
|---|---|---|---|---|
| **About you**: facts the person stated | `memory/user/notes.md` (+ profile) | `remember`, when the person asked | Yes | You told it |
| **How to work**: rules for the agents | Preferences | `save_preference` | Yes, once approved | Its rules |
| **Learned**: durable facts guessed from mail and documents | `learned_facts` (one store) | `remember` from mail, the Mail agent | No, marked as a guess with its source | Guessed from mail: Confirm / Remove |

Rules:

- **Who said it decides where it goes.** If the person's own message in this turn asked to remember (`/remember`, "remember…", "note that…"), it is *about you*, whatever the chat read before. The app already knows this (`signals.asked_by_person`). Otherwise, after mail, it's *learned*. Posty still picks the words and what's worth keeping.
- **Learned is for durable facts only**: people and their roles, projects, deadlines, accounts, places. Not a summary of one email, not a group's description. The bulk sort's group notes stay with the groups (they're for folders) and stop going into memory. Triage's `learned` keeps only facts that pass a short test (names a person, project, date or standing arrangement).
- **One store for learned.** `learned_facts` is the store; `learned.md` becomes an export the person can still read and edit, written from it, or goes away. No sync both ways.
- **Confirm moves a guess to About you.** Remove deletes it. Both undoable.
- **Budget:** About you and Its rules always go in. Learned goes in by relevance to the task (`memory.relevant`), up to a fixed small number of lines, never half of the total.

## Tools the agents get

- `remember(facts)`: one call, no approval (the person's own data, undoable from the chat line). Says exactly where each fact went: "Saved to what you told me" or "Saved as a guess from mail".
- `forget(what)`: removes from any kind, asks first.
- `save_preference(rule)`: unchanged.
- Removed from agents: `update_memory` (editing whole memory files is for the person, on the page) and `save_what_i_learned` (the Mail agent uses `remember`, which files it as learned).

Item 13 then reads: you type `/remember …`, Posty calls `remember` once, one line in chat "Saved: … · Undo". No approval, no second call.

## Moving what's there

- Back up `memory/` first (the daily backup already exists; take one more before moving).
- Lines in `learned.md` that came from the bulk sort's group notes (they start "Guess from mail:" and point at a group's first thread) are dropped from memory; they stay on the groups. Anything else moves to `learned_facts` as it is.
- `confirmed.md` lines move into `notes.md` (they're the person's now).
- The person sees one line after the update: "Memory tidied: N kept, M mail summaries removed. Undo."

## Tests (fake model)

- `/remember` after the chat read mail saves to About you.
- A fact Posty picks up from an email on its own saves as learned, with its source.
- A group note from the bulk sort never reaches memory.
- `remember` never asks; `forget` asks; YOLO doesn't change either.
- What the Mail agent is told: About you in full, learned capped by relevance.
- The move: group notes dropped, confirmed lines kept, Undo restores the files.

## Order

1. Where `remember` files a fact (rule above) and its one-line reply. Smallest step, fixes item 16 at once.
2. Stop the group notes and per-email notes going into memory.
3. One store for learned, the budget, and the move.
4. Remove `update_memory` and `save_what_i_learned` from the agents' tools.
5. "What it knows" in three sections (needs a mockup first).

## Open questions

- Should `learned.md` stay as a readable file, or is the page enough?
- Is a fixed cap of learned lines per task fine (proposed: 20), or should it scale with the model?
