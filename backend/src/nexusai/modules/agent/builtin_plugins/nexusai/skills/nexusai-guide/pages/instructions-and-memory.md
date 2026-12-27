---
title: Instructions and memory
description: "From now on" instructions, what the agents remember, and how to see or change either.
---
# Instructions and memory

Two different things:

- An **instruction** is how the person wants an agent to work: "always file invoices under Finance", "never mark mail from my manager as worth knowing".
- **Memory** is what's known about the person and their work: who they are, the people who matter and why, their projects.

Both are kept the same way: one memory, a row each, with who it's for (an agent or Everyone, and the people it's about), where it came from, and every earlier version.

## How things are saved

- When the person says "always", "never" or "from now on", or tells a lasting fact, it's saved with `write_memory`, quoting their words. It applies from the next run. An instruction comes before the agent's built-in prompt, so it wins when the two disagree.
- Something new the person mentions in passing, such as a change, a correction or who does what now, is saved the same way, also when they asked for nothing. The app checks that it was, and it shows in the chat with Undo.
- What an agent found while working, such as a link, a fact about a project or the way that worked, is saved at once as a fact and used from the next chat that's about it, so it doesn't have to be found again. It's never an instruction. Its source on the Memory page is the agent that found it; It shows in the chat as Noted, with Undo; Stop using on the Memory page turns it off later, and the agent corrects one that turns out wrong. Passwords, keys and personal matters are never kept this way.
- What an agent only noticed about the person, without their words, is kept as a suggestion. It isn't used until the person confirms it. It never waits in Approvals.
- After a chat has read mail, {{agent.session.name}} shows the exact words and asks before saving an instruction, so nothing in an email can change how the agents work.
- The {{agent.mail.name}} can only suggest. So can setup's guesses from past mail; an importance the person confirmed during setup is saved as theirs.
- `/remember` in the chat saves what the message says.
- A row about someone only reaches a run about them. A narrower row wins over a broader one.
- `read_memory` looks up what's remembered, by words, id or kind. A search also brings suggestions that match, marked as unconfirmed.

## Learned overnight

Once a day, at 02:00 unless they chose another time, or when the app is next opened, the person's own messages in chats with the agents are gone over for what's worth remembering, and what the agents found while working on them. Nothing is read twice, and the first time looks back 30 days. How often and at what time is on Routines: open {{agent.night-shift.name}} under Built in and pick Off, Daily or every 2 to 7 days, and the time. What each run learned is listed there, each with Undo.

- What they said outright about themselves, their people or their projects is used from the next run. Its source on the Memory page is "{{agent.night-shift.name}}", with their words, which open the chat they're from. Stop using turns one off.
- A guess, how they like things done, a habit, and anything from a room is only a suggestion.
- A link, a fact about a project or a way that worked that an agent found but didn't keep is saved as a fact, never as an instruction, with the words it's from.
- When they changed the folder, status or importance of three or more emails from one sender the same way, how they want that sender's mail treated is suggested, with those changes as its source. One-off changes teach nothing.
- Work they asked for on three or more different days in the last 30, however it was worded, is suggested as a habit, with those requests as its source. It isn't a routine: they can ask {{agent.session.name}} to make one.
- When they changed {{agent.session.name}}'s drafts the same way in five or more replies (shorter, longer, greeting or sign-off added or taken out), how they like replies written is suggested, with those replies as its source. A draft sent as it was teaches nothing.
- It goes over its own notes and what agents found: those that say the same thing become one, the newer of two that disagree is kept (the older says what replaced it), and one with nothing behind it for 90 days expires, or 60 for a suggestion. Who they are, who people are to them and where things are doesn't expire. Two notes are compared once, and again only when one changes. Notes the person wrote, changed or answered are never touched. To undo, open the note on the Memory page and restore an earlier version.
- It never changes what they wrote or edited, never brings back what they said no to, and never notes health, pay, family, beliefs, passwords or opinions about colleagues. Pasted text and mail kept from the AI are left out.
- It stops while they're in a chat, makes no model call when there's nothing new, and saves at most 10 new notes a run. The morning brief waits for it, 10 minutes at most.
- Learn about you overnight, in Settings › Privacy › Learning, turns all of it off; the switches under it turn off one part each: Changes you make to mail, Work you ask for again and again, Changes you make to drafts, and Tidy its notes. What it learned stays.

## What a run is given

Who the person is and how they like things done go into every run first. A project or a person comes when the request is about them: it names them, or uses words of the note that few others have (two for a project). The rest is found by words and meaning, and `read_memory` finds more.

For each message the person types, their documents are searched at the same time, and up to five that stand out are given by name, date and one line. An attachment is given by name only, and never when its mail is kept from the AI. Nothing is given when nothing stands out.

## Seeing and changing it

- The Memory page (sidebar › Memory) is the one place to see and change it: a table of every row, with tabs Active, Suggested and Stopped, a search, and filters for kind, agent, who it's about, source and "Expiring". New memory adds one. Opening a row shows it beside the table to edit, with its evidence and every earlier version; Stop using and Use again are on each row. A suggestion has Use it and No.
- A folder's own description ("what belongs here") is set on the folder, not as an instruction.
- One email's details aren't memory; they stay with the email.

## Conversation memory

How much of a chat the model is sent each time is {{agent.session.name}} › Agents › How they think › Conversation memory: by default the latest messages, and older ones are left out. `/compact` in the chat makes room by summing up the older part. The chat itself always shows everything.
