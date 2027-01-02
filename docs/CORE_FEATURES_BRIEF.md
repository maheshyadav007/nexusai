# Core features, brief

Every must-have feature in a few words each. Full wording for test cases: `CORE_FEATURES.md` (same IDs).

✅ confirmed by you · ☑️ check passes · 🟡 in the app, not checked · ❌ missing

## 1. First run
- FR-1 🟡 Setup: name → mail → model → inbox
- FR-2 🟡 Plain error on wrong login, stays on step
- FR-3 🟡 Resumes where you left off
- FR-4 🟡 Inbox opens while mail downloads
- FR-5 🟡 What's left of setup, first in the letter, then gone
- FR-6 🟡 Empty pages explain themselves

## 2. Shell
- SH-1 ☑️ Sidebar: Priority, two groups, Starred, Sent, More (All mail last)
- SH-2 ☑️ Unread counts on groups and folders
- SH-3 ☑️ Sidebar collapses, remembers
- SH-4 ☑️ Back/forward keep your place
- SH-5 ☑️ ⌘K search anywhere
- SH-6 ☑️ Max 3 columns; chat covers nothing
- SH-7 ☑️ Same loading/empty/error/Retry everywhere
- SH-8 🟡 One offline banner, self-recovers
- SH-9 ☑️ Tab reaches everything, visible focus, Esc closes
- SH-10 ☑️ `?` shows shortcuts
- SH-11 ☑️ Left bar: one-ink icons, big Today, rows in line
- SH-12 ☑️ One window frame, same page header
- SH-13 ☑️ Problems in the top bar, not the letter
- SH-14 ☑️ Sidebar by touch and on a small window

## 3. Mail sync
- MA-1 ☑️ Add POP3/IMAP, Test connection
- MA-2 ☑️ New mail within a minute
- MA-3 ☑️ Survives sleep/restart, no duplicates
- MA-4 ☑️ Sync status and errors shown
- MA-5 ☑️ PST import, progress, pause/resume
- MA-6 ☑️ Never deletes on the server

## 4. Mail list
- ML-1 ☑️ Subject, then name, date, marks
- ML-2 ☑️ Smooth at 100K emails
- ML-3 ☑️ Click a row to open; row stays highlighted
- ML-4 ☑️ Select several; select all = whole folder
- ML-5 ☑️ Bulk: archive, delete, read, star, move
- ML-6 ☑️ Hover actions
- ML-7 ☑️ Right-click menu
- ML-8 ☑️ Undo on archive/delete/move
- ML-9 ☑️ Keys: j/k, Enter, e, #, r, s, u, x
- ML-10 ☑️ Filters: unread, starred, attachment, text
- ML-11 ☑️ Opening marks read; unread brings dot back
- ML-12 🟡 AI chip only when useful
- ML-13 ☑️ Reading side counts what's ticked
- ML-14 ☑️ Long scroll keeps loading, no error
- ML-15 ✅ Filter by subject [tags], tick several

## 5. Reading
- MR-1 ☑️ Thread in order, old collapsed
- MR-2 ☑️ Quoted text hidden
- MR-3 ☑️ Sender, recipients and dates per message
- MR-4 ☑️ HTML safe, no scripts; images load (off per sender); follows Text size
- MR-5 ☑️ Attachments: open in app, save
- MR-6 ☑️ Reader: PDF, Office, images (DOCX/HTML poor)
- MR-7 ☑️ Links open in the right place
- MR-8 ☑️ Next/previous conversation
- MR-9 ☑️ Reply, Reply all, Forward
- MR-10 🟡 Header actions as icons
- MR-11 ☑️ "Why it's here" line

## 6. Writing
- MW-1 ☑️ Reply/all/forward: recipients, subject, quote
- MW-2 ☑️ To/Cc/Bcc suggestions
- MW-3 ☑️ Attach, drag-and-drop, size warning
- MW-4 ☑️ Signature
- MW-5 ☑️ Drafts auto-save
- MW-6 ☑️ Undo send
- MW-7 ☑️ Failed send kept with error, retry
- MW-8 ☑️ Posty drafts; you send
- MW-9 ☑️ Posty improve/shorten/tone in place
- MW-10 🟡 Looks like email, not a form
- MW-11 ☑️ One line per conversation in Drafts; Reply opens it

## 7. Folders and rules
- FO-1 ☑️ Make, rename, delete, nest folders
- FO-2 ☑️ Move by menu, drag, bulk
- FO-3 ☑️ "Always put these here" in 2 clicks
- FO-4 ☑️ Rules by sender/subject, in order
- FO-5 ☑️ "Filed by rule X" + "This was wrong"
- FO-6 🟡 Posty suggests rules, you approve
- FO-7 ☑️ Two groups; hover lists folders, actions on top
- FO-8 ☑️ Folders in one list, from the page's name
- FO-9 ☑️ Move a folder between the two groups, with Undo
- FO-10 ☑️ New folder as steps Mail › Inside › Name, opened where asked

## 8. Search
- SR-1 ☑️ Live results: mail, messages, attachments
- SR-2 ☑️ Names + highlighted words
- SR-3 ☑️ One result per thread
- SR-4 ☑️ Filters and `from:` `to:` etc.
- SR-5 ☑️ Finds text in attachments
- SR-6 ☑️ Back keeps search and filters
- SR-7 ☑️ Recent searches, removable; words to try
- SR-8 ☑️ No results offers a looser search

## 9. Needs you (Today)
- NY-1 ☑️ Greeting + brief + Needs you
- NY-2 ❌ One list: replies, decisions, tasks, approvals, reminders
- NY-3 ❌ What, who, due, why
- NY-4 ❌ Actions in place: Reply, Approve, Done, Snooze
- NY-5 ☑️ Items clear themselves when done
- NY-6 ☑️ Posty's suggestions: Accept/Decline
- NY-7 ☑️ Add a to-do in one line
- NY-8 ☑️ Brief and list always agree
- NY-9 ☑️ Reminds once when due
- NY-11 ☑️ To-dos say who asked, where, by when
- NY-12 ☑️ Pin a room or person as a group
- NY-13 ☑️ A to-do opens the message that asked
- NY-14 ☑️ To-dos with a time say who asked too
- NY-15 ☑️ One Tasks page, by day
- NY-16 ☑️ Set day, time, repeat, early reminder
- NY-17 ☑️ Right-click a to-do, with Undo
- NY-18 ☑️ Reminders stay until ticked
- NY-19 ☑️ Posty sets and pins to-dos
- NY-20 ☑️ One Needs you list on Today
- NY-21 ☑️ Your whole day beside Posty's
- NY-22 ☑️ Small repeats through the day
- NY-23 ☑️ To-do and brief line close together
- NY-24 ☑️ Suggested to-dos on their own page
- NY-25 ☑️ Show completed, folding sections
- NY-26 ☑️ A to-do opens over the page
- NY-27 ☑️ A task opened: steps, messages, Send all, what's next, the result
- NY-28 ☑️ An answer by mail finds its task and step
- NY-29 ☑️ Do it for me / I'll do it, midway, nothing lost
- NY-30 ☑️ A task on its matter: words open it, Done on right-click, Undo
- NY-31 ☑️ Drag a to-do between your day and Posty's
- NY-32 ☑️ Today in two halves

## 10. Posty chat
- PC-1 🟡 Opens anywhere, covers nothing
- PC-2 ❌ Answers cite sources
- PC-3 ☑️ States: working, waiting, done, failed
- PC-4 ☑️ Click-to-answer questions
- PC-5 ☑️ Approvals in chat
- PC-6 🟡 Stop button
- PC-7 ❌ Current email/room as chip
- PC-8 ☑️ History: search, rename, pin, delete by right-click; folds by day
- PC-9 ☑️ Copy; edit and resend
- PC-11 ☑️ Chat header names Posty, with its mascot
- PC-12 ☑️ Carries on in the same chat at a set time, once; late ones say so
- PC-13 ☑️ Wake-up line in the chat: short title and time, a click opens it, Cancel and Undo; "3 waiting" when scrolled past; Missed with Run now
- PC-14 ☑️ Every chat's wake-ups and waits on Routines: a page with its chat, Edit, Run now, Cancel
- PC-15 🟡 Posty sees attached pictures (ChatGPT, Claude, Gemini)
- PC-16 🟡 Browser screenshots when the text isn't enough
- PC-17 ☑️ Wait once for a mail or a room message, then carry on in the same chat
- PC-18 ☑️ Routines: one page, one day line, folding groups
- PC-19 ☑️ Each routine: when, how it went, find by typing
- PC-20 ☑️ Right-click a routine: Edit, Run now, Skip next time, Pause, Remove
- PC-21 ☑️ A routine's page: when, what, its runs; edited in place; older versions
- PC-22 🟡 Missed, overlapping, moved clocks, changes during a run, updates: nothing lost or run twice
- PC-23 🟡 Says what it couldn't read, and why
- PC-24 🟡 Posty looks at scans and mail pictures
- PC-25 ☑️ A source number shows the exact lines
- PC-26 ☑️ Finished wake-ups with Show completed
- PC-27 ☑️ Night shift among the built-in ones: how often, what time, what it learned
- PC-28 ☑️ A task for Posty set up in the chat, as one card with Start
- PC-29 ☑️ Messages wait with Send, and never hold up the chat
- PC-30 ☑️ Night shift's runs open on what they did, and Run now
- PC-31 ☑️ Every routine opens the same page, built-in and paused ones too
- PC-32 ☑️ One look for every card in a chat
- PC-33 ☑️ Agents' work in a chat: a soft curve and one line each, in and back, every result once
- PC-34 ☑️ An agent's chat is its own: what you write there goes to it, and the giver is told
- PC-35 ☑️ Agents › Work: everything in hand; Waiting on you, Working, Up next, Done
- PC-36 ☑️ Drag mails, files or rooms onto Posty together
- PC-37 ☑️ Right-click › Ask Posty adds to the open chat
- PC-38 ☑️ Paste a screenshot or a link
- PC-39 ☑️ Tiles in the box, then with the question
- PC-40 ☑️ + picks several from Mail, Documents, Messenger
- PC-41 ☑️ Drop computer files; corner button takes drops
- PC-42 ☑️ A task starts at the time you gave; one line, in and back; one row everywhere
- PC-43 ☑️ A step that needs your OK: what it found, Confirm, Change
- PC-44 ☑️ Short work for later is only a wake-up
- PC-45 ☑️ What comes back from a session: its title and time above it, each on its own; a question is the question card; the same after a reload
- PC-46 ☑️ "Priya replied" in a task's chat; steps count the same everywhere
- PC-47 ☑️ Three shapes in a chat: yours right, triggers left with an icon inside, messages between sessions with an arc and name at the corner
- PC-48 🟡 Make a picture in the chat
- PC-49 ☑️ One wake-up for a time or a mail or message, whichever is first

## 11. Posty on mail
- PM-1 ☑️ Importance, status, reason per email
- PM-2 ☑️ Important → Priority, rest in Inbox
- PM-3 ☑️ Learns from corrections (→ IL-26, IL-29)
- PM-4 ☑️ Summarize, then Update when new mail
- PM-5 ☑️ Ask Posty from an email
- PM-6 ☑️ Deadlines become to-dos
- PM-7 ☑️ Hide from AI
- PM-8 ❌ Automated mail skips the model
- PM-9 ☑️ Hide from AI / Let the AI read: sliding steps Mail › Folder › Name

## 12. Messenger (Matrix)
- MG-1 ☑️ Rooms: unread, mentions, newest first
- MG-2 ☑️ Filter and search rooms
- MG-3 ☑️ Room view: names, times, sides
- MG-4 ❌ Replies and threads
- MG-5 ❌ Edited, deleted, reactions
- MG-6 ❌ Files open in app
- MG-7 ❌ Mentions (you, team, @all) marked, counted
- MG-8 ☑️ Opening marks read
- MG-9 🟡 Each chat: Off, Ask or Auto
- MG-10 🟡 Typed questions stay private
- MG-12 ☑️ New messages within 5 s
- MG-13 🟡 Messenger defaults; Ask shows a card
- MG-14 ☑️ Unconfirmed sends fail after 5 min
- MG-15 ☑️ Posty answers only its person
- MG-16 ☑️ Room kind; read-only rooms
- MG-17 ❌ Handoff folder read live
- MG-18 ☑️ Profile fields from the bridge
- MG-19 ☑️ DMs: @name from the mention list
- MG-20 ☑️ Posty's own replies never start it
- MG-21 ☑️ History starts nothing; then a day back, once
- MG-22 ☑️ A mention suggests one to-do, with who and where
- MG-23 🟡 Others' asks are only suggested
- MG-24 🟡 Brief: suggested apart from their own tasks
- MG-25 🟡 Reply and forward a message
- MG-26 🟡 Edit and delete your message
- MG-27 🟡 Always allow holds per chat
- MG-28 🟡 Replies wake Posty, which may stay silent

## 13. Notifications
- NT-1 ☑️ Pop-ups that open the item
- NT-2 ☑️ Count only what needs you
- NT-3 ☑️ Grouped, act from list
- NT-4 ☑️ Mark all read / Clear all on one line
- NT-5 ☑️ Quiet hours
- NT-6 ☑️ Mute a room or sender, older ones too

## 14. Settings
- ST-1 ☑️ Opens on You (name, role, priorities)
- ST-2 ☑️ Accounts: status + Test
- ST-3 ☑️ Posty: model, Allow/Ask/Off per action
- ST-4 ☑️ What Posty knows: edit, remove (→ IL-19)
- ST-5 ☑️ Notifications, quiet hours, sound
- ST-6 ☑️ Light / dark / system
- ST-7 ☑️ Start with Windows, storage, recovery key
- ST-8 ☑️ Search settings
- ST-9 ☑️ Bookish font by default
- ST-10 ☑️ A link to a Settings part lands it at the top
- ST-11 ☑️ You starts filled from your mail

## 15. Privacy
- PV-1 🟡 Local, encrypted; only model calls leave
- PV-2 ☑️ Nothing done without your setting
- PV-3 ❌ Action list with Undo (→ IL-9)
- PV-4 ❌ Sensitive data masked
- PV-5 ☑️ Reachable only from this computer
- PV-6 ☑️ Front desk: other agents read shared mail, its tasks and, if switched on, documents, over stdio or HTTP, by key, logged; setup always there to copy

## 16. Desktop
- DT-1 🟡 No-admin install, self-update
- DT-2 🟡 Starts with Windows, catches up
- DT-3 🟡 Runs in tray
- DT-4 🟡 Quick-ask shortcut

## 17. Intelligence layer
Plan: `INTELLIGENCE_LAYER.md`. Modules (§5): M1 Rules · M2 Inputs · M3 Memory · M4 Feedback · M5 Recall · M6 Context · M7 Mail agent · M8 Brief agent · M9 Posty · M10 Consolidator. Round 2: IL-16, IL-21, IL-29.
- IL-1 🟡 One builder, one order from the agent file; names no agent · M6 Context
- IL-2 ❌ Agent page: its parts on a sample email, exactly as fed · M6 Context
- IL-3 ❌ Edit role, know-how, Output in place; next run uses it · M6 Context
- IL-4 ❌ Edited vs built-in; version picker, Built-in last, nothing lost · M6 Context
- IL-5 🟡 Corporate know-how: one shared file for Mail and Brief · M6 Context
- IL-7 ❌ Every run keeps its prompt and rows pushed/pulled/cut; What it was fed · M6 Context
- IL-8 ❌ Why: the reason and the rows used, linked to the Memory page · M6 Context
- IL-9 ❌ Activity: runs, what they read and changed, Undo · M6 Context
- IL-10 🟡 One write tool, write_memory; active only with you behind it, checked by code · M3 Memory
- IL-11 🟡 Suggestions aren't approvals: only Posty asks; listed on the Memory page; one resolve · M3 Memory
- IL-12 🟡 Rule said in chat → scoped instruction quoting you, says where it went · M9 Posty
- IL-13 🟡 Nothing moved from old stores; needs a reset; never read again · M3 Memory
- IL-14 ☑️ Nothing learned from silence · M4 Feedback
- IL-15 🟡 A change applies to future runs only; judged mail stays · M3 Memory
- IL-16 ❌ Credit per ranked row; a row behind repeated corrections is flagged · M5 Recall
- IL-17 🟡 Brief line right-click › Not useful for me (Dismiss renamed) → one feedback row; whole-brief 👍/👎 gone · M4 Feedback
- IL-18 🟡 Retrieval set scored with no model, in the checks · M5 Recall
- IL-19 ☑️ Memory page: every row with source and status; the one place to edit · M3 Memory
- IL-20 🟡 Mail judgement grouped by intent; category, learned, groups out · M7 Mail agent
- IL-21 🟡 One matter per email, with why; Posty edits matters · M2 Inputs
- IL-22 🟡 Proposed rows never pushed; pulled only when asked, marked untrusted · M5 Recall
- IL-23 🟡 What you write about the brief → active Brief instruction at once · M4 Feedback
- IL-24 ❌ Mail agent's own Priority flag with a reason, honours expiry · M7 Mail agent
- IL-25 🟡 One memory table: kind, status, exact scope (agent, account, who), evidence, versions, expiry · M3 Memory
- IL-26 ☑️ One feedback log: each action, old/new, refs, the deciding turn · M4 Feedback
- IL-27 🟡 /remember → write_memory, active, says where it went · M9 Posty
- IL-28 🟡 Push a small core with a header; pull more with read_memory · M5 Recall
- IL-29 ❌ Night shift learns from your corrections: groups become proposed rows (built); dashboard (needs a mockup) · M10 Consolidator (Night shift)
- IL-30 ❌ Posty asks about 1–2 suggestions in passing, once a day, after the morning brief · M9 Posty
- IL-31 🟡 Recall: exact scope, keyword + meaning by rank (hiring finds recruitment), keyword fallback · M5 Recall
- IL-32 🟡 Every output field names its reader · M7, M8
- IL-33 🟡 Each agent file says what it's fed and which memory it reads · M6 Context
- IL-34 🟡 Per-run limits counted in code, one table · M3 Memory
- IL-35 🟡 Disagreeing instructions: narrower scope, then newer, wins · M6 Context
- IL-36 ❌ Brief's plate: all judged mail of the day, noise left out by its know-how · M2 Inputs, M8
- IL-37 ❌ Replies owed found by themselves, with a draft ready · M7 Mail agent
- IL-38 ❌ New brief lines in the day only from the Brief agent, batched; code only updates or removes · M8 Brief agent
- IL-39 ☑️ Back office › Feedback: the one feedback log, filters only when there is a choice, Undo, what it led to · M4 Feedback
- IL-40 ☑️ Posty › Agents full-window, a chart left to right, routines fold into Routines, running links flow; click for its prompt beside it; tabs Work · Team · How they think · M6 Context
- IL-41 ❌ Team room per team: lead as admin, every hand-over and report as an @ message · Team rooms (later)
- IL-42 ❌ Writing in a room goes to the lead; @ reaches anyone; each hand-over is a task · Team rooms (later)
- IL-43 ❌ Teammates @ each other; each agent reads only what's meant for it · Team rooms (later)
- IL-44 ❌ Edit a team (lead, members) by Posty or by hand; nested teams on the chart · Team rooms (later)
- IL-45 ❌ People join team rooms beside agents, one framework · Team rooms (later)
- IL-46 🟡 Memory topics: who you are and your style in every run, a project or person when named, habits never · M3 Memory, M5 Recall
- IL-47 🟡 Night shift: learns from your chats overnight; your own words used, the rest suggested · M10 Consolidator (Night shift)
- IL-48 ☑️ Learning overnight is the Night shift routine; Pause turns it off · M10 Consolidator (Night shift)
- IL-49 ☑️ Each part besides learning from chats has its own switch, on the Night shift page · M10 Consolidator (Night shift)
- IL-50 🟡 Work you ask for again and again becomes a proposed habit · M10 Consolidator (Night shift)
- IL-51 🟡 What you change in Posty's drafts becomes a proposed style note · M10 Consolidator (Night shift)
- IL-52 🟡 Nightly tidying of its own notes, never yours, all undoable · M10 Consolidator (Night shift)
- IL-53 ☑️ What an agent finds is noted and used from the next chat, with Undo · M3 Memory
- IL-54 🟡 Memory and documents looked up together before Posty starts · M5 Recall, M6 Context
- IL-55 ☑️ Night shift reads Posty's side too, every 1 to 7 days at your time, Undo per note · M10 Consolidator (Night shift)

## 18. Documents
- DC-1 ☑️ One list: name, from, type, when
- DC-2 ☑️ Search by name, person or words, with the line
- DC-3 ☑️ Page beside the line
- DC-4 ☑️ Opens in place, back finds the list
- DC-5 ☑️ From and Folder above the pages
- DC-6 ☑️ Right-click has every action
- DC-7 ☑️ Folders: make, rename, order, remove; Undo
- DC-8 ☑️ Add with + or drop
- DC-9 ☑️ Reduced motion respected
- DC-10 ☑️ Tick several: ask, drag, move
