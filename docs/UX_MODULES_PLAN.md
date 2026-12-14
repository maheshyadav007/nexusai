# UX module by module

Agreed direction, 2026-12-10. Apple approach: a few things that work completely, everything else on the Later list. Mail stays NexusAI's own. Messages come from a local Matrix server fed by the Knox bridge (`docs/KNOX_MATRIX_BRIDGE.md`). Nothing is deleted: a Later feature leaves the sidebar (or goes behind developer options) and keeps its backend.

The full must-have list, one testable line per feature, is `docs/CORE_FEATURES.md`; this file is the order of work. Findings come from going through every screen of the test instance on 2026-12-10 (fake company mail, test Home).

## How each module is done

1. Write 10–15 stories of what "works" means, for the person to check.
2. Turn them into checks on the running test instance with made-up data whose answers are known.
3. Claude runs them, fixes, reruns until all pass.
4. The person gets one page: each story, pass or fail, with a screenshot. They judge the UX only.
5. UI changes still get a mockup approved first.
6. Passing checks stay as tests, so the module can't quietly break.

## Core modules, in build order

### 0. Shell and navigation
- Sidebar in plain words, under headings: **Today · Mail** (Inbox, Sent, Drafts, your folders) **· Messages · Posty** (chats).
- At most three columns: the chat opens over the reader, never as a fourth column.
- The island changes only when real work starts or ends, not a new word every second.
- One page header, one loading, empty and error state everywhere.
- Done when: a new person finds Inbox, a room and Posty without help; no page squeezes the reader.

### 1. Mail list
- Select several, with a bulk bar: archive, read/unread, move, delete.
- Undo on every archive, delete and move.
- Keyboard: j/k move, e archive, r reply, # delete, / search, x select.
- Hover actions: archive, star, read.
- One AI chip only when it adds something (not "waiting on you" on every row).
- Filters: unread, has attachment.
- Done when: clearing 50 emails takes one select and one key, and every action can be undone.

### 2. Reading a conversation
- Summary on top for long threads; attachments strip with preview; next and previous.
- Inline reply under the thread.
- Readable contrast; icon-only header actions with tooltips.
- Links and attachments open inside the app (DOCX and HTML readers fixed).
- Done when: reading, opening an attachment and replying never leave the conversation.

### 3. Writing
- Looks like an email (fields as lines), not a settings form.
- Drag-and-drop attachments; recipient suggestions; signature.
- Posty in the composer: write, improve, shorten.
- Undo send (exists), autosave shown.
- Done when: reply, reply all and forward each go out right on the fake server, attachments included.

### 4. Sorting mail (kept: mail is noisy)
- Folder tree and the Sort screen stay, simplified: one place to make a folder, move mail, and make a rule from an email ("always put these here").
- Posty suggests rules; the person approves.
- Plain names instead of "Read by Posty" and "Kept private".
- Done when: a noisy sender is ruled into a folder in two clicks, and new mail from it lands there.

### 5. Search
- Names, not address lists; matched words highlighted; one result per conversation.
- Results as you type in ⌘K; recent searches.
- Searches mail, messages (Matrix) and attachments together.
- Done when: the person's real lookups find the right item first.

### 6. Needs you (one list of what's waiting on you)
- Merges the Today brief lines, Matters, Approvals, Tasks and Reminders into one list, each item with its action (Reply, Do, Decide, Done, Snooze).
- Posty's suggestions inline with Accept and Decline.
- Today = greeting + this list + the brief letter; nothing about to-dos anywhere else.
- Done when: one place answers "what do I need to do?", and it matches the brief.

### 7. Ask Posty
- Three clear states: working, needs you, done. Approvals inside the chat.
- The current email or room attached as a visible chip.
- Model and effort picker behind an advanced option.
- Chat history: real titles, search, pin, rename, delete (replaces the Sessions page).
- Done when: the person always knows what Posty is doing and what it needs from them.

### 8. Messages (Matrix)
- Built on the local Matrix server (`docs/KNOX_MATRIX_BRIDGE.md`, Part B). Mentions, replies, threads, edits, reactions, unread and mention counts come from the server.
- Rooms list with unread and mention counts; a room reads like mail's conversation view.
- AI level per room (off by default); Posty as `@posty` in the room.
- Replies open Knox until a send path exists.
- Done when: the made-up worlds' answer sheets pass, and nothing leaves the computer.

### 9. Notifications
- Only interruptions are counted; grouped by source; act from the list.
- Mark all read and Clear all on one line.
- Done when: the count means "things that need me now".

### 10. Settings
- Opens on You and Accounts. Then Mail, Messages, Posty (model, what it may do), Privacy, This computer.
- Appearance: light, dark, follow system. Nothing more in the core.
- Done when: every setting a new person needs is in the first two sections.

### 11. First run
- Short setup to the inbox, then a finish-setup checklist that goes away when done.
- Empty states that say what will appear and how.
- Done when: a fresh Home reaches a working inbox without help.

## Later list

Kept in the code, out of the sidebar or behind developer options, until they earn their place:

- Panels, Cockpit, Back office, Logs
- Routines and Schedules screens, Agent channel, agents map
- Memory and "What it knows" pages (one link from Settings stays)
- Try it on an agent page (was IL-6; `mailAgent.tryIt` stays in the backend), 2026-12-14
- Documents library (the reader stays, for attachments and links)
- Matters page and its scrolling wheel (merged into Needs you)
- Planner Reminders as a page (a reminder becomes a date on an item)
- Integrations and connectors pages (one Settings section, no polish)
- Fonts, accent colours, density
- Snooze for mail, schedule send, rich-text formatting
- Calendar and meetings, people and contacts, notes, artifacts
- The old messages core (`messages.ingest`, inbox folder): retired once Matrix works
- One `Input` contract for every source (mail, messages, notes), with matters linking any input: when a second source is live (intelligence plan v2, tag `intelligence-plan-v2`)
