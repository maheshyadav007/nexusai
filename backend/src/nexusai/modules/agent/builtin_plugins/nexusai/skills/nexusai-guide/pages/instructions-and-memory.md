---
title: Instructions and memory
description: "From now on" instructions, what the agents remember, and how to see or change either.
---
# Instructions and memory

Two different things:

- An **instruction** is how the person wants an agent to work: "always file invoices under Finance", "never mark mail from my manager as worth knowing".
- **Memory** is what's known about the person and their work: who they are, the people who matter and why, their projects.

## Instructions

- When the person says "always", "never" or "from now on", it's saved with `save_preference` as an instruction for the agent it's about: Everyone, {{agent.session.name}}, the {{agent.mail.name}} or the brief. It applies from the next run, and comes before the agent's built-in prompt, so it wins when the two disagree.
- A thin line in the chat shows what was saved, with Undo and See all.
- What an agent only infers from what the person did is suggested instead, and waits with Keep and No thanks.
- After a chat has read mail, {{agent.session.name}} shows the exact instruction and asks before saving it, so nothing in an email can change how the agents work.
- Back office › Agents › Your agents lists every instruction per agent, with where it was said, and a box to add one. Edit, History and Remove are in each one's ⋯ menu; Remove can be undone.
- A folder's own description ("what belongs here") is set on the folder, not as an instruction.
- The person's routines run on {{agent.session.name}}'s prompt but read only the instructions for Everyone.

## Memory

- Memory is kept as Markdown files in the Home's `memory` folder.
- `remember` notes lasting facts (several at once; known ones are skipped). `list_memory` shows what's remembered, `update_memory` changes an out-of-date one, `forget` removes them.
- What the {{agent.mail.name}} learns from mail is marked as coming from mail, and the person can read and correct it under "What it knows": confirm what's still true, set an expiry for something temporary, or remove it.
- One email's details aren't memory; they stay with the email.

## Conversation memory

How much of a chat the model is sent each time is Back office › How {{agent.session.name}} thinks › Conversation memory: by default the latest messages, and older ones are left out. `/compact` in the chat makes room by summing up the older part. The chat itself always shows everything.
