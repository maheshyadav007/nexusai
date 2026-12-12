# Core features, brief

Every must-have feature in a few words each. Full wording for test cases: `CORE_FEATURES.md` (same IDs).

✅ confirmed by you · ☑️ check passes · 🟡 in the app, not checked · ❌ missing

## 1. First run
- FR-1 🟡 Setup: name → mail → model → inbox
- FR-2 🟡 Plain error on wrong login, stays on step
- FR-3 🟡 Resumes where you left off
- FR-4 🟡 Inbox opens while mail downloads
- FR-5 🟡 Checklist of what's left, then gone
- FR-6 🟡 Empty pages explain themselves

## 2. Shell
- SH-1 ☑️ Sidebar: Priority, two groups, Starred, Sent, More (All mail last)
- SH-2 ☑️ Unread counts on groups and folders
- SH-3 ☑️ Sidebar collapses, remembers
- SH-4 ☑️ Back/forward keep your place
- SH-5 ☑️ ⌘K search anywhere
- SH-6 ☑️ Max 3 columns; chat covers reader
- SH-7 ☑️ Same loading/empty/error/Retry everywhere
- SH-8 🟡 One offline banner, self-recovers
- SH-9 ☑️ Tab reaches everything, visible focus, Esc closes
- SH-10 ☑️ `?` shows shortcuts

## 3. Mail sync
- MA-1 ☑️ Add POP3/IMAP, Test connection
- MA-2 ☑️ New mail within a minute
- MA-3 ☑️ Survives sleep/restart, no duplicates
- MA-4 ☑️ Sync status and errors shown
- MA-5 ☑️ PST import, progress, pause/resume
- MA-6 ☑️ Never deletes on the server

## 4. Mail list
- ML-1 ☑️ Name, subject, preview, date, marks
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
- MR-4 ☑️ HTML safe, no scripts; images load (off per sender)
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

## 7. Folders and rules
- FO-1 ☑️ Make, rename, delete, nest folders
- FO-2 ☑️ Move by menu, drag, bulk
- FO-3 ☑️ "Always put these here" in 2 clicks
- FO-4 ☑️ Rules by sender/subject, in order
- FO-5 ☑️ "Filed by rule X" + "This was wrong"
- FO-6 🟡 Posty suggests rules, you approve
- FO-7 ☑️ Two groups; hover lists folders, actions on top
- FO-8 ☑️ Folders as tabs above the list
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
- NY-1 🟡 Greeting + brief + Needs you
- NY-2 ❌ One list: replies, decisions, tasks, approvals, reminders
- NY-3 🟡 What, who, due, why
- NY-4 ❌ Actions in place: Reply, Approve, Done, Snooze
- NY-5 🟡 Items clear themselves when done
- NY-6 🟡 Posty's suggestions: Accept/Decline
- NY-7 🟡 Add a to-do in one line
- NY-8 🟡 Brief and list always agree
- NY-9 🟡 Reminds once when due
- NY-10 ❌ Brief adds new items during the day by the Brief agent, batched; code only updates or removes lines

## 10. Posty chat
- PC-1 🟡 Opens anywhere, covers reader
- PC-2 🟡 Answers cite sources
- PC-3 🟡 States: working, waiting, done, failed
- PC-4 🟡 Click-to-answer questions
- PC-5 🟡 Approvals in chat
- PC-6 🟡 Stop button
- PC-7 🟡 Current email/room as chip
- PC-8 ❌ History: titles, search, rename, delete
- PC-9 🟡 Copy; edit and resend
- PC-10 ❌ Model picker under advanced
- PC-11 ❌ Chat header names Posty, with its mascot

## 11. Posty on mail
- PM-1 🟡 Importance, status, reason per email
- PM-2 🟡 Important → Priority, rest in Inbox
- PM-3 🟡 Learns from corrections
- PM-4 🟡 Summarize, then Update when new mail
- PM-5 🟡 Ask Posty from an email
- PM-6 🟡 Deadlines become to-dos
- PM-7 🟡 Hide from AI
- PM-8 🟡 Automated mail skips the model
- PM-9 ☑️ Hide from AI / Let the AI read: sliding steps Mail › Folder › Name
- PM-11 ❌ Brief shows only mail you're directly in; corporate noise (PLM, Swarm, GitHub, tickets, CI, newsletters, ads) stays out unless your preferences say so
- PM-12 ❌ Topic preferences match by meaning
- PM-13 ❌ Replies owed found by themselves, with a draft ready

## 12. Messages (Matrix)
- MG-1 🟡 Rooms: unread, mentions, newest first
- MG-2 🟡 Filter and search rooms
- MG-3 🟡 Room view: names, times, sides
- MG-4 🟡 Replies and threads
- MG-5 🟡 Edited, deleted, reactions
- MG-6 🟡 Files open in app
- MG-7 🟡 Mentions (you, team, @all) marked, counted
- MG-8 🟡 Opening marks read
- MG-9 🟡 AI per room, off by default
- MG-10 🟡 Posty's answers stay in NexusAI
- MG-12 🟡 New messages within 5 s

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
- ST-4 ☑️ What Posty knows: edit, remove
- ST-5 ☑️ Notifications, quiet hours, sound
- ST-6 ☑️ Light / dark / system
- ST-7 ☑️ Start with Windows, storage, recovery key
- ST-8 ☑️ Search settings
- ST-9 ☑️ Bookish font by default
- ST-10 ☑️ A link to a Settings part lands it at the top
- ST-11 ☑️ You starts filled from your mail

## 15. Privacy
- PV-1 🟡 Local, encrypted; only model calls leave
- PV-2 🟡 Nothing done without your setting
- PV-3 🟡 Action list with Undo
- PV-4 🟡 Sensitive data masked
- PV-5 🟡 Reachable only from this computer

## 16. Desktop
- DT-1 🟡 No-admin install, self-update
- DT-2 🟡 Starts with Windows, catches up
- DT-3 🟡 Runs in tray
- DT-4 🟡 Quick-ask shortcut

## 17. Intelligence layer
- IL-1 ❌ One prompt shape for all agents: role, know-how, pushed core, task, output
- IL-2 ❌ Agent page: every part, folded, exactly as fed
- IL-3 ❌ Edit any part in place; next run uses it
- IL-4 ❌ Edited vs built-in; version picker with diff, Built-in last
- IL-5 ❌ Corporate know-how part, shared by Mail and Brief
- IL-6 ❌ Try it: prompt and result, nothing saved
- IL-7 ❌ Every run keeps what it was fed
- IL-8 ❌ Why: the parts and lines a judgement rested on
- IL-9 ❌ Activity: runs, changes, Undo
- IL-10 ❌ Only Posty changes things; Mail and Brief propose
- IL-11 ❌ Proposals: Use it / Keep mine, asked once
- IL-12 ❌ Said in chat → scoped preference, says where it went
- IL-13 ❌ Old prompt files moved into preferences
- IL-14 ❌ Corrections kept with the decision and versions
- IL-15 ❌ A correction re-judges similar open mail
- IL-16 ❌ Repeated corrections → proposal via the consolidator
- IL-17 ❌ Brief line reactions → feedback rows → consolidator
- IL-18 ❌ Mistakes kept as cases; Check after an edit
- IL-19 ❌ Memory with where it came from
- IL-20 ❌ Mail judgement grouped by intent
- IL-21 ❌ One matter per email, with why; Posty edits matters
- IL-22 ❌ Posty asks for missing context in chat, when it matters, one a day
- IL-23 ❌ Correct a brief line in your own words
- IL-24 ❌ Mail agent's own Priority flag with a reason
- IL-25 ❌ One memory table, proposed → confirmed; old stores moved in
- IL-26 ❌ One feedback log, linked to run and rows used
- IL-27 ❌ Agents only propose; Posty or you decide
- IL-28 ❌ Push a small core, pull more with recall_memory
- IL-29 ❌ Consolidator groups feedback, proposes rows
- IL-30 ❌ Posty asks about 2–3 proposed rows, once a day
- IL-31 ❌ Recall by scope, keyword, meaning; retrieval score
- IL-32 ❌ Every output field names its reader
