---
title: The basics
description: What NexusAI is, where everything is kept, what leaves the computer, and undo.
---
# The basics

NexusAI is a work app for mail, documents and notes that runs on the person's own computer, with a team of AI agents whose work is shown, can be approved first, and can be undone.

## Where everything is kept

- Everything lives in one folder, the **Home folder** (by default `NexusAI` in the person's user folder). It holds the mail, documents, what the agents remember, the agents' working folders and the app's database.
- The database is encrypted. Passwords, sign-ins and the encryption key are kept in the computer's secure store, not in plain files.
- A backup is made every day and before each upgrade. Each kind keeps one copy, replaced once the next one is complete.
- Settings › This computer › Home folder has Export everything: every email as an `.eml` file by folder, documents as they are, tasks and reminders, instructions and memory. Nothing leaves the computer.

## What leaves the computer

- The mail itself stays here. The mail server is only read; NexusAI never deletes anything on it.
- What an agent is working on is sent to the model, and only that. Text matching Settings › Privacy › Sensitive data rules is swapped for a token before it goes and swapped back in the answer.
- Integrations the person adds (MCP servers, plugins) receive what an agent sends their tools, with real values: masking applies only to the model.
- `web_search`, `news_search` and `web_fetch` reach only the search engine and the pages a search found or the person gave.

## Seeing and undoing what happened

- Every change an agent makes shows where it happened, and most can be undone: a notice at the top right says "Done" with Undo.
- What waits for the person's yes is in Matters › Approvals and behind the shield at the top right.
- The island in the middle of the top bar shows what's running; click it for "What's running".
- Back (the arrow at the top left, or ⌘[ / Ctrl+[) returns to the last page where the person was, with the list scrolled as it was; ⌘] / Ctrl+] goes forward again.
- On the mail and search pages the chat opens over the reading side rather than squeezing a fourth column in; elsewhere it sits beside the page.
- Sessions lists the person's chats, under Pinned, Today and Earlier; the agents' own chats are on Agents › Agents' chats.

## The model

The agents run on the default model chosen in Settings › Models: ChatGPT, Claude through Claude Code, Gemini, or an internal server; each agent can be set to another there. Back office › Usage › Model use shows how much was used today or this week, by agent and by routine. A daily limit is off by default; with it on, the agents stop for the day once it's reached.
