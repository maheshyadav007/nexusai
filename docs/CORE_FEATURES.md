# Core features: the must-have list

Every feature NexusAI must have, section by section, and nothing more. Each line is one thing a person can do or see, written so it can be tested as it stands: one line, one or more test cases. Anything not here is on the Later list in `docs/UX_MODULES_PLAN.md`.

Written 2026-12-10. Mail is NexusAI's own; messages come from the local Matrix server (`docs/KNOX_MATRIX_BRIDGE.md`).

**Status** (refresh with `node frontend/scripts/core-status.mjs frontend/test-results/logs/main.log` after running the checks):
- ✅ **Confirmed**: you looked at it in the app, or on the real account, and said it's right. Set by hand as `✅ Confirmed`, and kept.
- ☑️ **Verified**: its automated check passes (`npx playwright test -c playwright.core.config.ts`, test named by the ID).
- 🟡 **Unverified**: in the app, but no passing check yet: no check written, or only a screenshot to judge.
- ❌ **Missing**: its check fails, or it isn't built.

A row moves up only by its check passing (☑️) and then your say-so (✅).

**How to write a test case from a row:** set up (which Home, which made-up data) → do (the clicks or keys) → check (what's on screen, what's stored, what's on the fake server). The made-up data: the fake company mail server (`make test-start COMPANY=1`) and the message worlds with their answer sheets (`make test-messages WORLD=…`).

---

## 1. First run

| ID | Feature | Status |
|---|---|---|
| FR-1 | First launch opens a short setup: name, mail login, model sign-in, then the inbox | 🟡 |
| FR-2 | A wrong mail server, user or password says what's wrong in plain words, and setup stays on that step | 🟡 |
| FR-3 | Closing the app mid-setup resumes at the same step next time | 🟡 |
| FR-4 | The inbox opens while mail is still downloading, with progress shown | 🟡 |
| FR-5 | What's left of setup is the first line of Today's letter, with a filled button, and goes when done | 🟡 partly checked |
| FR-6 | Every empty page says what will appear there and how | 🟡 |

## 2. Shell and navigation

| ID | Feature | Status |
|---|---|---|
| SH-1 | Sidebar: Today, Matters, Documents, Messenger; Mail: Priority, Read by Posty, Kept private, Starred, Sent, Drafts (when there are some), More (Important, Archive, Trash, All mail last; a second click closes it, whatever page is open); Posty; Integrations; Settings in the account menu | ☑️ |
| SH-2 | Unread counts beside Read by Posty, Kept private, each folder and Messenger | ☑️ |
| SH-3 | Sidebar collapses and expands, and remembers which | ☑️ |
| SH-4 | Back and forward (button, ⌘[ ⌘] in the desktop app) return to the previous page and its scroll position | ☑️ |
| SH-5 | ⌘K opens search from any page | ☑️ |
| SH-6 | Never more than three columns, each with a room of its own: beside the chat an opened mail takes the list's place, with a way back, and nothing lies over a page | ☑️ |
| SH-7 | Every page has the same header, loading state, empty state and error state with Retry | ☑️ |
| SH-8 | Losing the backend shows one banner, and the page recovers by itself when it's back | 🟡 no check yet |
| SH-9 | Keyboard: every action reachable by Tab, visible focus, Esc closes the top layer | ☑️ |
| SH-10 | `?` shows the keyboard shortcuts | ☑️ |
| SH-11 | The left bar: its own hand-drawn icons in one ink, one row height with Today two rows tall and saying how many need you, icons and words in line, and a quiet grey mark on the page you're on, whose icon turns solid | ☑️ |
| SH-12 | One frame: a bar across the window (the app's mark and name, which opens the sidebar when it's put away; what's running in its middle, problems, mentions, approvals and notices at the right), then flat columns. In the row under the bar, the sidebar's button, Back and Forward together at the left and search as an icon at the sidebar's right end; put away, they stay where they are and the page's name comes after them. Every page starts with the same header row on one line across the window: its name, its views right after it, then search, options and adding last, as icons. What scrolls, and its scrollbar, starts under that row. Today alone has no such row: its greeting is the page's name | ☑️ |
| SH-13 | A problem shows in the top bar's middle and behind an icon at its right, which is there only while something is wrong and lists each with Fix it; never in Today's letter | ☑️ |
| SH-14 | The sidebar opens and closes by touch and on a phone-sized window, with nothing in the bar over anything else | ☑️ |

## 3. Mail accounts and sync

| ID | Feature | Status |
|---|---|---|
| MA-1 | Add a POP3 or IMAP account with server, user and password; "Test connection" says OK or the error | ☑️ |
| MA-2 | New mail appears within a minute of reaching the server, without reloading | ☑️ |
| MA-3 | Sync survives sleep, network loss and restart, and catches up without duplicates | ☑️ |
| MA-4 | Sync status: a dot by the list title says when it last checked or how far it has got; an error shows at once with Fix | ☑️ |
| MA-5 | Import a PST archive in the background, with progress, pause and resume | ☑️ |
| MA-6 | Nothing on the mail server is ever deleted by NexusAI | ☑️ |

## 4. Mail list

| ID | Feature | Status |
|---|---|---|
| ML-1 | Rows show the subject, then the sender name, with date, unread dot, attachment and star marks; the first line of the body only in search results | ☑️ |
| ML-2 | Newest first; scrolling stays smooth with 100,000 emails | ☑️ |
| ML-3 | Click anywhere on a row opens the conversation, and the row stays highlighted | ☑️ |
| ML-4 | Select several (checkbox, x, shift-click, select all); select all takes the whole folder, not only the rows loaded | ☑️ |
| ML-5 | Bulk bar on selected: archive, delete, read/unread, star, move to folder | ☑️ |
| ML-6 | Hover actions on a row: archive, delete, read/unread | ☑️ |
| ML-7 | Right-click menu with the same actions | ☑️ |
| ML-8 | Every archive, delete and move shows Undo for a few seconds, and Undo puts it back exactly | ☑️ |
| ML-9 | Keyboard: j/k move, Enter open, e archive, # delete, r reply, s star, u unread, x select | ☑️ |
| ML-10 | Filter the folder: unread, starred, has attachment, and by text | ☑️ |
| ML-11 | Opening a conversation marks it read; mark unread brings the dot back | ☑️ |
| ML-12 | One AI chip on a row only when it says something new (needs reply, deadline) | 🟡 judge the look |
| ML-13 | While rows are ticked, the reading side says how many are selected | ☑️ |
| ML-14 | Scrolling far down a long folder keeps loading older mail; a page that fails says so and retries, and the list never turns into an error | ☑️ a failed reload keeps the rows; a page that still fails after 3 tries says Couldn't load these with Try again |
| ML-15 | A folder's filter has a Tags drop-down: the [tags] in this folder's subjects with counts, tick several to show mail with any of them | ✅ |

## 5. Reading a conversation

| ID | Feature | Status |
|---|---|---|
| MR-1 | All messages of the conversation in order, newest open, older ones collapsed | ☑️ |
| MR-2 | Quoted text hidden behind "Show quoted text" | ☑️ |
| MR-3 | Sender, recipients, Cc and date for each message; click a name to see their address | ☑️ |
| MR-4 | HTML mail shown safely: no scripts; remote images load by default, and can be turned off per sender; text the sender gives no size follows Text size in Appearance | ☑️ |
| MR-5 | Attachments listed with name and size; open in the app's reader; save to disk | ☑️ |
| MR-6 | PDF, DOCX, XLSX, PPTX, images, HTML and text attachments are readable in the reader | ☑️ |
| MR-7 | Links open in the browser; links to an email or file NexusAI has open inside the app | ☑️ |
| MR-8 | Next and previous conversation without going back to the list | ☑️ |
| MR-9 | Reply, Reply all, Forward at the end of the conversation | ☑️ |
| MR-10 | Archive, delete, star, mark unread, move from the conversation header (icons with tooltips) | 🟡 judge the look |
| MR-11 | Why it's here: one plain line saying why Posty put it in this folder or flagged it | ☑️ |

## 6. Writing

| ID | Feature | Status |
|---|---|---|
| MW-1 | New message, Reply, Reply all, Forward each open with the right recipients, subject and quote | ☑️ |
| MW-2 | To, Cc, Bcc suggest people from past mail as you type | ☑️ |
| MW-3 | Attach by button and by drag-and-drop; remove an attachment; size limit warned before sending | ☑️ |
| MW-4 | Signature added automatically, editable | ☑️ |
| MW-5 | Drafts save by themselves and appear in Drafts; reopening one continues it | ☑️ |
| MW-6 | Send shows Undo for a few seconds; after that it's in Sent | ☑️ |
| MW-7 | A send that fails stays in Drafts with the error, and can be retried | ☑️ |
| MW-8 | Posty drafts a reply in the person's style; nothing is sent until they press Send | ☑️ |
| MW-9 | Improve, shorten or change tone of the text with Posty, in place | ☑️ |
| MW-10 | Looks like an email (fields as lines), not a form | 🟡 judge the look |
| MW-11 | Drafts is a list like the other mail pages, one line for each conversation with how many it has, and the older ones open under it. Reply and Draft reply open the draft that's already there instead of starting another, and Posty replaces only a draft of its own that the person hasn't touched | ☑️ |

## 7. Folders and rules

| ID | Feature | Status |
|---|---|---|
| FO-1 | Make, rename and delete a folder; folders can be nested | ☑️ |
| FO-2 | Move a conversation to a folder (menu, drag onto a folder in the page name's list or Archive/Trash, bulk), with Undo | ☑️ |
| FO-3 | "Always put mail from this sender here" from a conversation, in two clicks | ☑️ |
| FO-4 | Rules by sender or subject (starts with, contains); subject before sender, then the newest wins, shown in order | ☑️ |
| FO-5 | New mail matching a rule lands in its folder, with "filed by rule X" and "This was wrong" | ☑️ |
| FO-6 | Posty suggests a rule after the person files the same kind of mail a few times; nothing applies until they accept | 🟡 |
| FO-7 | Two groups in the sidebar, Read by Posty and Kept private; pointing at one lists its folders under New folder and Manage folders, with no heading, and never while its right-click menu is open | ☑️ |
| FO-8 | A mail page's name opens the full list of its group's folders, each with its count, folders inside folders a step in; nothing is cut off or behind "more" | ☑️ |
| FO-9 | Move a folder between Read by Posty and Kept private from its menu in one step, with Undo; its own folders, senders and mail go with it | ☑️ |
| FO-10 | New folder is one fixed-size sheet of steps Mail › Inside › Name, like Hide from AI: Mail is a rule (+ And / + Unless) or Posty's description; Inside lists both groups and their folders and starts on the one it was opened from; Name has the name and Show in Priority; the footer says Move N now. Editing a folder stays one form | ☑️ |

## 8. Search

| ID | Feature | Status |
|---|---|---|
| SR-1 | ⌘K shows results as you type: mail, messages, attachments | ☑️ |
| SR-2 | Results show sender names, the matched words highlighted, date and folder | ☑️ |
| SR-3 | One result per conversation | ☑️ |
| SR-4 | Filters: from, date, folder, has attachment; and typed `from:`, `to:`, `subject:`, `has:attachment`, `is:unread`, `before:`, `after:` | ☑️ |
| SR-5 | Words inside attachments are found | ☑️ |
| SR-6 | Opening a result and coming back keeps the search and its filters | ☑️ |
| SR-7 | Recent searches offered when the box is empty, each removable (× or Clear), with search words to try | ☑️ |
| SR-8 | No results says what found nothing, and offers a looser search in one click (no filters, words only, the other tab) | ☑️ |

## 9. Needs you (Today)

| ID | Feature | Status |
|---|---|---|
| NY-1 | Today shows a greeting, the morning brief and the Needs you list | ☑️ |
| NY-2 | Needs you lists everything waiting on the person: replies owed, decisions, tasks, approvals, reminders, in one list | ❌ Today lists replies owed, decisions, to-dos and routines that stopped (NY-20); approvals and suggestions are still in the Approvals panel |
| NY-3 | Each item shows what, from whom, due when, and why | ❌ |
| NY-4 | Each item has its action in place: Reply, Approve, Decline, Done, Snooze | ❌ Approve, Decline and Done are in place; Reply and Snooze aren't |
| NY-5 | Done or replied items leave the list by themselves (sending a reply clears "reply owed") | ☑️ |
| NY-6 | Posty's suggestions appear in the list with Accept and Decline | ☑️ |
| NY-7 | Add a to-do by typing one line, kept as typed, with an optional day in one click | ☑️ |
| NY-8 | The brief's lines open their item; the brief and the list never disagree | ☑️ |
| NY-9 | A due item reminds the person once at its time | ☑️ |
| NY-11 | A to-do and a suggestion say who asked, in which room or email, and by when; a later reply from someone else doesn't change who asked, and the person can correct it | ☑️ |
| NY-12 | Pin a room or a person by right-click: Pinned shows only the pinned ones, each as a group, and Day shows everything; nothing is grouped by itself | ☑️ |
| NY-13 | A to-do from a room opens the room at the message that asked, however far back within its 1,000 newest, and "Posty's notes" opens it at what Posty prepared | ☑️ |
| NY-14 | A to-do with a time says who asked and where too, and both can be corrected | ☑️ |
| NY-15 | Tasks and reminders are one page, Tasks: Overdue (only when there is any), Today, Later and No date, under two weeks with a mark for each (a day says its name, its date on hover); dropping one on a day moves it, and the old links open it | ☑️ |
| NY-16 | When sets a day, a time, a repeat and an earlier reminder by clicking, or with only the keyboard. A time is picked from the app's own list or typed any way (11:20, 3pm) | ☑️ |
| NY-17 | Right-click a to-do for everything it can do, and Done, Move to, Remove and Unpin can be undone | ☑️ |
| NY-18 | A reminder that has gone off stays until it's ticked; ticking a repeating one moves it to its next time | ☑️ |
| NY-19 | Posty sets every part of a to-do in one call, and pins a room or person when asked | ☑️ |
| NY-20 | Today counts what needs the person, the same number as in the left bar, and lists the brief's lines and routines that stopped. Each mail's line says what it asks for, all in one column, every line has its circle, with a matter or without, and a tick finishes it with Undo, the numbers of its sources stay with its words, and the rest opens in place | ☑️ |
| NY-21 | Under it, the person's day beside Posty's, with a thin line between them and times at the end in both: everything set for today with what's late first, five lines each, what's done last, and one "more" opens both. A to-do is ticked there and opens over the letter | ☑️ |
| NY-22 | Through the day: small repeats fill a step per tap; two to start with, and any can be added, changed, removed with Undo, and stays removed | ☑️ |
| NY-23 | A to-do and its matter's line in the brief close and reopen together, whichever is ticked | ☑️ |
| NY-24 | Suggested to-dos have a page of their own beside Day and Pinned, by day like the others. Past dates fold away, the same ask from several mails is one line with how many, and keeping or dismissing it clears them all | ☑️ |
| NY-25 | Finished to-dos show crossed out in the same list when Show completed is on; the week can be hidden, and each section folds by an arrow that is in one place on every row, and stays as it was left | ☑️ |
| NY-26 | A to-do opens over the page, so the list doesn't move, and closes with its button, Escape or a click beside it; at most one row is lit | ☑️ |
| NY-27 | An opened task with steps says when it's done, who and what it needs, and its steps with how many are done. The messages Posty wrote stand under their step and can be changed, dropped or sent; one Send sends them all; what comes next is beside it; once it's done, what came of it is first | ☑️ |
| NY-28 | An answer by mail finds its task and step by itself, the app closed or open, also when several people are asked at once | ☑️ |
| NY-29 | Any task can change hands midway: Do it for me gives it to Posty, I'll do it takes it back, and no step, answer or message is lost. The row says "3 ready" or "Waiting for 2" only while Posty does it, and Undo brings a removed task back whole | ☑️ |
| NY-30 | On its matter's page, a click on a task's words opens it. One Posty is doing has no circle to press by mistake; right-click has Done, with Undo. Opening a matter again also opens the task that closed it | ☑️ |
| NY-31 | On Today, a to-do dragged onto Posty's day is Posty's and shows there, and one dragged onto Your day is the person's again; both the same as the right-click menu, with Undo | ☑️ |
| NY-32 | Today is in two halves: the greeting and the brief above the middle, the two days and Through the day below it, whatever the brief's length; a longer brief scrolls in its half | ☑️ |

## 10. Posty (chat)

| ID | Feature | Status |
|---|---|---|
| PC-1 | Open the chat from anywhere (button, double-tap Ctrl/Option); it stands beside what's open and covers nothing | 🟡 partly checked |
| PC-2 | Ask about mail, messages and files; the answer cites its sources, and a source opens the item | ❌ |
| PC-3 | Shows clearly: working, waiting for you, done, failed (with why) | ☑️ |
| PC-4 | Questions from Posty appear as choices to click, with "something else" | ☑️ |
| PC-5 | Approvals appear in the chat with what exactly will happen, and Approve / Decline | ☑️ |
| PC-6 | Stop a running answer | 🟡 partly checked |
| PC-7 | The current email or room is attached as a visible chip, removable | ❌ |
| PC-8 | New chat; past chats listed, searchable; rename, pin, delete by right-click or Shift F10, no dots; the list and the Sessions page fold by day (Today, Yesterday, Earlier) and stay as left | ☑️ |
| PC-9 | Copy an answer; edit and resend a question | ☑️ |
| PC-11 | The chat header names Posty, with its mascot, so it's clear who you're talking to | ☑️ |
| PC-12 | "Do this at 2:30" or "check again on Friday" has Posty carry on in the same chat at that time, once, with what was said there; missed by less than a day it runs at the next start and says it's late, and it waits while the chat is busy | ☑️ |
| PC-13 | A wake-up shows in its chat as one light line with a small clock, a short title and when it starts, never its long instruction; a click opens what it will do with Cancel, right-click has the same actions, and Cancel can be undone; scrolled past, one line above the box says how many wait; one missed for longer says Missed, with Run now | ☑️ |
| PC-14 | Every wake-up and wait, from all chats, is on the Routines page with the routines: its time or what it waits for, its purpose. A click opens its page, with its chat. Right-click has Edit (another time, or another thing to wait for), Run now and Cancel, which can be undone | ☑️ |
| PC-15 | A picture attached in a chat is seen by Posty on a model that can see (ChatGPT, Claude, Gemini): sent the right way up, at most 2,048 pixels and without its hidden data, and again on Try again; the three newest stay in view. A model that can't see is told so in words | 🟡 partly checked |
| PC-16 | In the browser, Posty and the Computer agent can look at a screenshot when the page's text isn't enough, on a model that can see. Only the newest goes, unmasked, and none is kept on disk unless asked to save one | 🟡 checked in `test_pictures.py` with a made-up browser server; not yet on a real page |
| PC-17 | "When Ravi mails the quote, compare it" or "when someone answers in the PLM room, tell me" has Posty wait for that one mail or message and carry on in the same chat, once. It waits until it comes or is cancelled, never on what the person sent themselves or on old mail, and says so when Posty is off in the room | ☑️ the arrival itself is checked in `test_wakeup_waits.py`, and whether it is the one, however it is worded, in `test_wait_checks.py` |
| PC-18 | Routines is one page on one day line with now drawn through it: what needs the person, theirs and wake-ups, the paused, and the built-in ones. Each group folds and stays as it was left, and an empty page offers routines to start from | ☑️ |
| PC-19 | Each routine's row says when it runs or what starts it and how it last went, with its switch where the pointer is, and typing finds one | ☑️ |
| PC-20 | Right-click a routine for Edit, Run now, Skip next time, Pause and Remove. A skip leaves out one run; skip, pause and their opposites can be undone, and Remove asks first. Posty can do the same when asked | ☑️ |
| PC-21 | A routine's page says when it runs, what it does and how its runs went, and a run opens its chat. Its rows turn into fields in place, what's written is what the next run is told, and an older version can be put back | ☑️ |
| PC-22 | Routines and wake-ups can be relied on: one missed while the app was closed or the computer slept runs once afterwards, two never overlap, times follow the clock of their place in summer and winter, a change or pause during a run counts from the next one, and an update keeps them all | 🟡 no Playwright check; backend tests in `test_routines_reliable.py`. Sleep on a real Windows PC not tried |
| PC-23 | A file Posty can't read says why, on its chip before you send it and to Posty: a password, damage, a type it can't open, or a photo in HEIC. Pages that are pictures, pages left out of a long file, and pictures inside Word and PowerPoint files are named to Posty, never skipped silently | 🟡 partly checked |
| PC-24 | On a model that can see (ChatGPT, Claude, Gemini), Posty looks at scans, scanned pages inside a PDF, and pictures attached to or pasted in a mail, when it opens them for your question: 5 pages at a time, the 10 newest in view. It can also look at any PDF page for a chart or a stamp. Judging new mail never sends pictures. A model that can't see is told so | 🟡 partly checked |
| PC-25 | Pointing at a source number shows the document's exact lines with the words marked, found by code and never guessed; a scan names only its page. A click opens the PDF at that page | ☑️ |
| PC-26 | One-time wake-ups that have finished show crossed out at the time they ran, the 50 latest, when Show completed is on | ☑️ |
| PC-27 | The night shift is among the built-in routines, with its switch. Its page says how often it runs, at what time, when it's next and what it learned each night; Edit sets Off, Daily or every 2 to 7 days, and the time | ☑️ |
| PC-28 | A task for Posty is set up in the chat as one card: when it's done, people, files, matter, day, wake-ups, sending and steps. Nothing starts or goes out before Start, or before the time it starts at | ☑️ |
| PC-29 | A message asked for in a chat waits there with Send, and can be changed or not sent, without holding up the chat. Everything waiting for a Send is counted in the top bar and opens where it belongs | ☑️ |
| PC-30 | The night shift's runs open like any routine's: how much it read, the chats, what it learned or suggested, what it tidied and how long it took. Run now is on its right-click menu and its page; while you're in a chat it says it's waiting | ☑️ |
| PC-31 | Every routine opens the same way: yours, the daily prep, wake-ups, each built-in one and the paused ones. A click opens its page with when it runs, what it does and its recent runs, and its name there has the same right-click menu as its row. Paused ones are together in Paused, whoever made them | ☑️ |
| PC-32 | Every card in a chat has one look: a tone darker than the page, no border, its buttons at the left with the main one first. Once there's little to say it's one line in the same look | ☑️ |
| PC-33 | Each session an agent starts shows its title on a short soft curve, with whose it is and the step it's on while it works. A click goes into it, where the sessions it started show the same way, and the arrow goes back up one level. With 2, 3 or 4 agents at once, thinking shows as in any chat, and each result comes back complete and once | ☑️ |
| PC-34 | An agent's chat belongs to the agent given the work, whoever gave it. What you write there goes to that agent, also after it finished; the one who gave the work is told, and the new result goes up again. A question it asks can be answered there, and mail, files, rooms and links go beside a message there as in any chat | ☑️ |
| PC-35 | Agents › Work lists everything in hand once, by what it needs: Waiting on you, Working, Up next, Done, each folding with its count. Agents' work, with a lead's agents and how many are done, Posty's tasks, wake-ups, chats with a question and routines that need a look. A click opens its chat beside the list, and the left bar counts what waits | ☑️ |
| PC-36 | Several mails, files or rooms are dragged onto Posty at once: the label says how many ("3 mails"), the box shows Drop to ask, and Posty reads them all | ☑️ |
| PC-37 | Right-click › Ask Posty, first in the menu on mail, a document or a room, adds it (or every ticked one) to the box of the chat that's open, so things from different pages gather in one question | ☑️ |
| PC-38 | A screenshot or a link pasted in the box becomes a tile; a page that can't be opened says so before it's sent | ☑️ |
| PC-39 | What's attached is a tile inside the box, two across, with its name and who or where it's from, and x on hover. Sent, the tiles stand with the question, the box is empty, and Posty still knows them in that chat | ☑️ |
| PC-40 | + lists Upload a file, Mail, Documents and Messenger; several are ticked and attached at once | ☑️ |
| PC-41 | Files from the computer are dropped on Posty too; closed, the corner button opens it when something is dragged there | ☑️ |
| PC-42 | A task starts by itself at the time you gave, with no Start to press when nobody else gets a message. In the chat it's one line with its time; a click goes into its own session, whose title has how many steps are done and opens them, and the arrow comes back. On Agents, Routines, Tasks and Today it's one row, by its name | ☑️ |
| PC-43 | A step that needs your OK waits for you: under the task's title, where you asked and in its own session, is what Posty found, with Confirm and Change. Posty can't tick it. Confirm finishes the task; the question stays where it was, and what came of it stands after it. When it stops to ask before a change instead, Answer opens what it asks | ☑️ |
| PC-44 | Something short for later is only a wake-up, with no task, and waits under Up next | ☑️ |
| PC-45 | Whatever comes back from a session, a message, a question, a result or a stop, stands where it came, with the session's title and the time above it on the curve turned round. Several together each have their own. A question with choices is the usual question card, answered right there, and work that ends with nothing to read says so. A question answered late or in another chat, work you stop, writing in the chat meanwhile and opening the app again lose nothing and show nothing twice | ☑️ |
| PC-46 | A task's own chat says what set Posty going, such as "Priya Nair replied" with the time, in the same box as a wake-up. The steps count the same in the title and in Posty's plan: what someone answered is done, and the next one is marked while it waits | ☑️ |
| PC-47 | In a chat, what you type is on the right, and a trigger with no session on the other side (a wake-up, a reply, new mail, a task's start) is one box on the left with its icon, what it was and when inside. A message between two sessions is a rounder box with one line of it, and the other session's name on an arc at its corner: below going out, above coming in. A press opens that session, where the message stands whole. What a chat's own agent writes is plain text, never in a box; sent on, it has the arc under it. How work ended is said by the reply, never where it was sent | ☑️ |
| PC-48 | A picture asked for in a chat shows there, opens like a document and is kept in Documents; a follow-up can change it. It needs the ChatGPT sign-in; without it, picture making isn't offered | 🟡 |
| PC-49 | One wake-up can hold a time and something to wait for ("on Friday at 3, or as soon as Ana answers"). It runs once, at whichever is first, and the other is then settled, also when the app was closed at that time. Its line, its page and the Routines page say both, and Edit keeps both or swaps them | ☑️ |

## 11. Posty on mail

| ID | Feature | Status |
|---|---|---|
| PM-1 | Each new email that isn't automated gets importance, status (waiting on you / others / FYI) and a one-line reason | ☑️ |
| PM-2 | Important mail goes to Priority; the rest stays reachable in Inbox | ☑️ |
| PM-3 | The person can change importance or status, and Posty learns from it (replaced by IL-26 and IL-29 when they pass) | ☑️ |
| PM-4 | Summarize a conversation on request; "N new since this summary" with Update | ☑️ |
| PM-5 | Ask Posty about this email, from the email | ☑️ |
| PM-6 | A conversation with a deadline gets a to-do with the date, in Needs you | ☑️ |
| PM-7 | "Hide from AI": Posty never reads that conversation or sender by itself; asked in a chat, it still can (decided 2026-12-22) | ☑️ |
| PM-8 | Automated mail (newsletters, notifications) never reaches the model unless it could cost the person something | ❌ |
| PM-9 | Right-click Hide from AI (or Let the AI read on hidden mail) opens a dialog of one fixed size whose steps slide sideways under the step names Mail › Folder › Name (a finished one goes back to it). Mail: every [tag] in the subject and every sender in the conversation, ticked with counts (first tag ticked); ticked tags must all be in the subject (AND), ticked senders are any of them (OR), and the two groups combine with AND; a long list scrolls inside. Folder: the group itself (no folder) or one of its folders, then Hide; or New folder… slides to Name (prefilled from the tag, Show in Priority), then Create and hide. The group (Kept private / Read by Posty) is a line under the title; the footer has a ticked \"Move 539 now\" box for the mail already there, beside Back and Hide; Only this conversation stays on the first step. The newest choice replaces the sender's older rules (Undo brings them back); the message says how many moved, and mail that can't move is said so, with its folder and why | ☑️ |

## 12. Messenger (Matrix)

| ID | Feature | Status |
|---|---|---|
| MG-1 | Rooms list: name, last message, time, unread count, mention mark; newest first | ☑️ |
| MG-2 | Filter rooms: all, unread, mentions; search rooms by name | ☑️ |
| MG-3 | A room shows messages in order, others left and the person right, with names and times | ☑️ |
| MG-4 | Replies show the message they answer; a thread opens in place | ❌ |
| MG-5 | Edited messages say "edited"; deleted ones say "deleted"; reactions shown | ❌ |
| MG-6 | Files and images open in the app's reader | ❌ |
| MG-7 | Mentions of the person, their team and @all are marked, and counted in the rooms list | ❌ |
| MG-8 | Opening a room marks it read | ☑️ |
| MG-9 | Each chat has Off, Ask or Auto, set from its right-click menu: someone messaging you (DMs, Off), someone tagging you (groups, Ask), you tagging @posty (Auto); Off starts nothing by itself | 🟡 |
| MG-10 | A question typed to Posty in a room's box is answered there; nothing reaches the room unless you ask, and a chat that isn't on Auto never gets a send without your yes | 🟡 |
| MG-12 | New Knox messages appear within 5 seconds | ☑️ |
| MG-13 | Settings › Messenger holds every chat's defaults (the three Off/Ask/Auto choices, the words that call Posty, the "Via Posty" line, chats with their own choice); Auto sends Posty's answer, Ask shows a card with exactly what goes out, never its thinking; failed sends show with Retry | 🟡 |
| MG-14 | A message Matrix took but never echoed back within 5 minutes shows as failed, with Retry | ☑️ |
| MG-15 | Only the person's own message starting with @posty or posty (or a structured mention of their agent) calls their Posty; another member's never does, and Posty's room prompt works for its person alone; its messages say whose it is ("Via Mahesh's Posty") | ☑️ |
| MG-16 | Each Matrix room is a DM, group or channel (bridge's room_kind, m.direct, who may post, public join rule, two members); a room the person can't post in is read only and nothing is sent there | ☑️ |
| MG-17 | Bridges connect by handoff files in Home/messengers/, one per bridge: adding, changing or removing one takes effect at once, without a restart | ❌ |
| MG-18 | People's profile (email, department, dept code, role, company, location, time zone, employee ID, nickname, human or bot) comes from the bridge's member events | ☑️ |
| MG-19 | In a Matrix DM, "@" + one of the person's names or ids from the mention list (not Not you, not a team) counts as mentioning them; a plain name doesn't, and groups still need the exact id | ☑️ |
| MG-20 | A message Posty sent never starts Posty when the messenger hands it back, by its ids or its text, in a group or a bot room; it's marked sent once, someone else's same short words stay theirs, and the person's next ask still works | ☑️ no Playwright check yet (no Matrix server in the core suite); backend test in test_message_wakeups.py |
| MG-21 | A messenger's first import starts and notifies nothing; after it, only messages sent less than a day ago do, several mentions waiting in a room are one run, and nothing runs twice after a restart or a second sync | ☑️ no Playwright check yet (no Matrix server in the core suite); backend test in test_message_wakeups.py |
| MG-22 | Someone naming the person in a room with that switch on makes at most one suggested task or reminder a message, with who asked, the room and the message; a thank-you makes none, and Posty sends nothing | ☑️ no Playwright check yet (no Matrix server in the core suite); backend test in test_message_todos.py |
| MG-23 | What someone else asks for is suggested, never made by itself; the suggestion stays if preparing the work fails | 🟡 |
| MG-24 | The brief and Posty's "your day" list suggested tasks as "Suggested, not kept yet", with who asked and the room, never among the person's own tasks | 🟡 no Playwright check yet (no Matrix server in the core suite); backend test in test_message_todos.py |
| MG-25 | Right-click a message to Reply or Forward it as yourself, with no approval card; a forward says who first wrote it | 🟡 |
| MG-26 | Right-click your own message to Edit or Delete it in the messenger; deleting asks first; a deleted message has no menu | 🟡 |
| MG-27 | Every approval card has one Allow once / Always allow button; Always allow holds for that chat, also after a restart, until "Ask before sending again" in the chat's menu | 🟡 |
| MG-28 | A reply to something Posty sent calls it, a reply to you counts like naming you; Posty answers as a reply and may stay silent when the reply isn't meant for it | 🟡 no Playwright check yet; backend test in test_replies.py |

## 13. Notifications

| ID | Feature | Status |
|---|---|---|
| NT-1 | A desktop notification for important mail, a mention, a finished chat and a due item; clicking opens it | ☑️ urgent mail, mentions and finished chats by tests/alerts.test.ts |
| NT-2 | Bell shows the count of things that need the person now, not everything | ☑️ |
| NT-3 | Notification list: newest first, grouped by source, act from the list | ☑️ |
| NT-4 | Mark all read and Clear all, on one line | ☑️ |
| NT-5 | Quiet hours: no sounds or pop-ups in them, except urgent | ☑️ |
| NT-6 | Mute notifications from one room or sender, older ones too (their sender is the conversation's) | ☑️ senders; rooms wait for Messenger |

## 14. Settings

| ID | Feature | Status |
|---|---|---|
| ST-1 | Opens on You: name, role, signature, what matters to you (Posty's personal prompt) | ☑️ |
| ST-2 | Accounts: mail account, Knox connection status, model sign-in; each with status and Test | ☑️ Knox waits for Messenger |
| ST-3 | Posty: model, what it may do without asking (send, move, delete: Allow / Ask / Off) | ☑️ |
| ST-4 | What Posty knows about you: see, edit and remove each item (replaced by IL-19 when it passes) | ☑️ |
| ST-5 | Notifications: types on/off, quiet hours, sound | ☑️ |
| ST-6 | Appearance: light, dark, follow system | ☑️ |
| ST-7 | This computer: start with Windows, where data lives, storage used, recovery key | ☑️ start with Windows shows only in the desktop app |
| ST-8 | Search settings by word | ☑️ |
| ST-9 | A new install uses the Bookish fonts (Newsreader headings, Inter text); a font already picked stays | ☑️ |
| ST-10 | A link to one part of Settings opens with that part at the top, even when it's the last part | ☑️ |
| ST-11 | You starts filled: your name and the names people call you, from your sent mail, or the name others write beside your address when you've sent nothing | ☑️ the fallback by test_mail_organization.py |

## 15. Privacy and safety

| ID | Feature | Status |
|---|---|---|
| PV-1 | All data stays on this computer, encrypted; only the model call leaves, through NexusAI's own code | 🟡 partly checked |
| PV-2 | Nothing is sent, moved or deleted by Posty without the person's setting allowing it | ☑️ |
| PV-3 | Every action Posty took is listed with Undo where possible (replaced by IL-9 when it passes) | ❌ |
| PV-4 | Sensitive data (passwords, IDs, numbers) is masked before going to the model | ❌ |
| PV-5 | The app is reachable only from this computer | ☑️ |
| PV-6 | Another agent on this computer can read mail, documents and tasks through NexusAI's Front desk, over stdio (`nexusai-mcp`) or Streamable HTTP (this computer only, or any machine when the person chooses it for that agent), with a key of its own: only the folders shared with it (at first all that Posty reads), back to the date set, and only tasks that came from mail it may read, each marked accepted or suggested; with Attachments and documents on, also the files of that mail and the person's own documents; masked, except pictures, with every call in a log; switched off or removed, it reads nothing. All of it is done in Integrations, under Front desk, where one is ready from the start (what Posty reads, and tasks) and has no key until its setup is copied; the setup is always there to copy again, for stdio or HTTP; its name is changed by clicking it, and its folders open in a menu beside each home, as in the sidebar | ☑️ masking, suggested tasks and the finer limits by `test_mcp_server.py` |

## 16. Desktop app (Windows)

| ID | Feature | Status |
|---|---|---|
| DT-1 | Installs without admin rights; updates itself, keeping data | 🟡 |
| DT-2 | Starts with Windows (if on), and catches up on mail missed while off | 🟡 |
| DT-3 | Closing the window keeps it running in the tray; Quit stops it | 🟡 |
| DT-4 | Quick ask: a global shortcut opens a small Posty window over any app | 🟡 |

## 17. Intelligence layer (Posty, Mail agent, Brief agent)

The plan: `docs/INTELLIGENCE_LAYER.md` (decisions, every place that changes, the design, order of work). This is the only feature list for the layer: rows elsewhere that described the same things were moved here (PM-11 → IL-5 and IL-36, PM-12 → IL-31, PM-13 → IL-37, NY-10 → IL-38), and ST-4, PV-3 and PM-3 are replaced by IL-19, IL-9 and IL-26 once those pass. **Module** names the one module (M1…M10, plan §5; "(page)" means the row's page reads that module) the row belongs to, so a failing check points at it. **Check** is what the row's Playwright test (`frontend/e2e/core/17-intelligence.spec.ts`, fake model) does; a row with no screen yet checks through the API the pages use. Each module also has one pytest file, `backend/tests/test_il_<module>.py`.

| ID | Feature | Module | Check | Status |
|---|---|---|---|---|
| IL-1 | Every agent's prompt is built by one builder from its agent file's `context:` list, in one order: role, shared know-how, pushed rows with a header, task, the input last, `## Output`; the builder names no agent | M6 Context | Snapshot per agent matches; a part added to an agent file shows in its prompt with no builder change; a test fails if the builder names an agent | 🟡 `test_il_context.py`: the builder names no agent; a part left out of the file is off; snapshots refreshed |
| IL-2 | Each agent (Posty, Mail, Brief) has one page listing its parts on a sample email, each folded to one line (name, where it comes from, size, last changed); opening a part shows its text exactly as the model gets it | M6 Context (page) | The page's text equals the builder's prompt for the same email | ❌ page built 2026-12-13 (`/agent/<id>`, Prompt tab: opens on the prompt every run gets, an email adds its parts; one Markdown text with an outline that jumps, Preview/Code; 2026-12-14); missing: where each part comes from and when it last changed; backend: `agent.preview` for all seven agents with each part on or off (`test_il_agent_page.py`) |
| IL-3 | Role, know-how and `## Output` are edited in place on the agent page (the Home copy of the built-in text); saving makes a new version and the next run uses it | M6 Context (page) | Edit → the next run's prompt has the new text | ❌ page built 2026-12-13: role and know-how edited on the Parts tab, the next run has it (checked in `17-intelligence.spec.ts`, "agent page: the role is edited"); missing: `## Output` isn't editable; backend: `agent.editPart` for the role and the shared know-how, used from the next run |
| IL-4 | A part that differs from the built-in shows "Edited" with the difference; one version picker lists every saved version (when, and by you, Posty or an update) with Built-in last, so Reset is picking Built-in; picking one shows its difference with Use this version / Keep current, and using it saves a new version, so nothing is lost | M6 Context (page) | Edit → "Edited" and the difference; pick Built-in → a new version equal to it, earlier ones kept | ❌ page built 2026-12-13: one version picker, Built-in last, picking one restores it; missing: the difference view; backend: `agent.partVersions` with who made each, built-in last; `agent.restorePart` loses nothing |
| IL-5 | Corporate know-how (PLM, Swarm, GitHub/Gerrit, Jira and tickets, CI, newsletters, lists: noise unless they name you or answer your thread) is one shared file read by the Mail and Brief agents, editable like any part | M6 Context | Both agents' snapshots hold it once; one edit shows in both | 🟡 one file, `prompts/knowledge/corp.md`, in the Mail and Brief snapshots once; editing it in the app comes with the screens (step 9) |
| IL-7 | Every run (a turn) keeps the prompt as sent, the memory rows pushed, pulled and cut by the limit (id and version), each part's version and the result; "What it was fed" opens it from any judgement, brief line, chat answer or Feedback row | M6 Context | A run's recorded row ids equal the rows in its stored prompt; a row over the limit is listed as cut; the view lists them | ❌ run view built 2026-12-13 (Runs tab: decision, rows pushed, looked up and cut, changes, Prompt; checked in `zz-chat.spec.ts`); "What it was fed" opens /run/<id> from an email's Details, the brief, a chat answer, a Feedback row (2026-12-13; checked for email and chat in `work.spec.ts`, `zz-chat.spec.ts`); missing: a core check across all four, and per brief line (the link is per brief); backend: each call and tool call keeps its turn and the rows pushed and cut; `run.view` reads it |
| IL-8 | Every judgement and brief line has Why: the reason plus the rows the run used, each linking to the Memory page where it's changed | M6 Context (page) | Why on a judgement shows the instruction that was pushed, linked to its row | ❌ run view shows the reason and rows (2026-12-13); missing: Why on a judgement and a brief line; backend: `run.view` gives the decision, its reason and the rows pushed, pulled and cut |
| IL-9 | Activity lists agent runs, newest first: what started it, what it read, what it changed, with Undo for each change | M6 Context (page), M4 | A triage run shows in Activity; Undo restores the old values | ❌ run view lists changes with Undo (2026-12-13); Activity rows link "What it was fed" (2026-12-13); missing: what started it and what it read on the row, and a core check; backend: activity rows keep their run, so `run.view` lists what it changed with Undo |
| IL-10 | `write_memory` is the one write tool; a row is active only when you're behind it, checked by code: your words quoted exactly from a chat that read no mail, your approval (Save / Change) in a chat that did, or your click; anything else is proposed, whichever agent wrote it. `remember`, `save_preference`, `save_what_i_learned` and `record_triage`'s `learned` are gone | M3 Memory | The same call with your words quoted, without a quote, in a chat that read mail, and from the Mail agent → active, proposed, asks first, proposed | 🟡 no screen; `test_il_memory.py` and the chat traces pass |
| IL-11 | Suggestions aren't approvals: a proposed memory row (instruction or fact) never shows in Approvals or as a prompt; only Posty asks about it (IL-30), and it's listed on the Memory page marked proposed, where an edit resolves it; every path goes through one `resolve`, so once decided it isn't asked again | M3 Memory | A proposed instruction → nothing in Approvals; answered through Posty → its status set, one feedback row, never asked again; edited on the Memory page → active | 🟡 Approvals no longer list them, the Memory page resolves them, and Posty's question goes through the same `resolve` (`test_il_asks.py`) |
| IL-12 | Telling Posty a rule in chat ("Swarm mail isn't important unless it names me") makes an instruction with its agent and sender scope (a topic stays in the text), your sentence quoted as its evidence; in a chat that read mail it's shown before saving (Save / Change); Posty says where it went ("Mail agent › Your instructions") | M9 Posty | Trace: chat → active row with the right kind and agent → in the Mail agent's prompt for a matching email, not an unrelated one → on the agent page | 🟡 trace tests pass, including a sender rule after you replied and one said before mail was connected; in a chat that read mail it's proposed; the Save / Change screen comes later |
| IL-13 | Nothing is moved from the old stores (preferences, learned facts, memory files, Mail's learned notes, memory proposals, the old feedback tables, the old Prompts-tab files, `prompts/personal`): nothing reads or writes them any more, and this version needs a reset (Settings › Reset NexusAI); on a Home that wasn't reset the agents start with no memory and nothing crashes; profile, `me.json` and Smart folders stay settings | M3 Memory | On a Home with every old store filled: the app starts, no prompt holds their contents, and a run writes none of them | 🟡 no screen; `test_il_memory.py` checks nothing reads or writes the old stores; Reset ships with the release |
| IL-14 | Nothing is learned from silence: opening or reading mail, or approving a tool, makes no feedback row | M4 Feedback | Open and read mail, approve a tool → the feedback table is unchanged | ☑️ browser check: opening and reading make no row; approving a tool is checked in `test_il_feedback.py` |
| IL-15 | A new or edited memory row applies from the next run; mail already judged stays as it is, and no model runs because of the change | M3 Memory | Save an instruction → judged mail unchanged, no model call; the next email's prompt has it | 🟡 `test_il_context.py`: saving runs no model and the next prompt has it |
| IL-16 | Credit per row: corrections are tied to the ranked rows their runs used (always-pushed instructions are in every run, so they're left out); a row behind repeated corrections is flagged on the Memory page, and the same counts feed recall's learn-from-use | M5 Recall | A ranked row in 3 corrected runs is flagged; an instruction in the same runs isn't | ❌ round 2 |
| IL-17 | Each brief line's right-click menu (the matter's menu, the same everywhere) has **Not useful for me**, the old "Dismiss: not for me" renamed: it closes the line and its matter as before and makes one feedback row linked to the line's matter, emails and the brief's run; the whole-brief 👍/👎 is gone and the comment box takes their place | M4 Feedback | Right-click a line › Not useful for me → the line closes, exactly one row with its matter, emails and run; no 👍/👎 on the brief | 🟡 `test_il_feedback.py` passes and the 👍/👎 are gone; no brief in the core mailbox for a browser check |
| IL-18 | A hand-made retrieval set (an email or chat line → the rows it should get) is scored with no model: are the expected rows in the top 5; it runs in the checks and gains a case each time a fault is traced to recall | M5 Recall | The score is printed in the checks and fails if it drops below the last kept score | 🟡 scored in `test_il_recall.py` (0.80, today's ranking 0.73), printed, and fails below the kept score |
| IL-19 | The Memory page lists every row with kind, source, status, scope, evidence and versions, untrusted sources marked; it's the one place rows are edited (agent pages link here), and an edit applies from the next run | M3 Memory (page) | Edit a row → a new version, the old one kept, the next run has the new text | ☑️ mockup approved 2026-12-13 (`output/memory-page-mockup/`): the one memory table with tabs Active · Suggested · Stopped and filters (search, kind, agent, about, from, expiring); `memory.list` filters only agent, status and kind today |
| IL-20 | `record_triage` is grouped by intent (what it is, what it wants, how much it matters, where it goes, work it makes, evidence); `category` and `learned` are gone and `groups` lives in its own setup tool | M7 Mail agent | The tool schema has no `category`, `learned` or `groups`; the snapshot diff shows only that | 🟡 no screen; `test_il_outputs.py` passes |
| IL-21 | Each email belongs to at most one matter, with the reason shown; Posty can merge, split, link and unlink matters from chat, and the matter page shows each email and why it's there | M2 Inputs, M7 | An email in two candidate matters joins one, with its reason; Posty's merge shows on the matter page | 🟡 built (`matters.py`: one matter per conversation with its reason, shown on the matter page; Posty can attach, unlink, merge and undo a merge) except split; no check yet |
| IL-22 | Proposed rows are never pushed into a run and a proposed instruction never applies; `read_memory` returns them only when asked for proposed rows, marked untrusted, and Posty asks about them | M5 Recall | A proposed instruction matching the email isn't in the prompt; asked for, it comes back marked untrusted; after you say Yes it's pushed | 🟡 `test_il_recall.py` and the trace tests pass |
| IL-23 | What you write about the brief ("people before projects", "not urgent, Arun owns it") is saved at once as an active instruction for the Brief agent, in your words, and applies from the next brief; it's also one feedback row | M4 Feedback, M3 | Write a line about the brief → one active Brief instruction with your words, one feedback row; the next brief's prompt has it | 🟡 the brief trace in `test_il_trace.py` passes; no brief in the core mailbox for a browser check |
| IL-24 | The Mail agent decides Priority itself: `in_priority` with `priority_reason`, separate from importance, following your instructions in your own words ("mail with [x] in the subject in Priority for 20 days"); Priority shows it beside what the What Priority shows setting brings in, and the reason shows on hover ("In Priority: you asked for [x] mail until Jan 1") | M7 Mail agent | Instruction "[x] in Priority for 20 days" → a matching email is in Priority with that reason on hover; after expiry it isn't | ❌ mockup first; backend built (`ai_priority`, in Priority), hover and expiry left |
| IL-25 | One new `memory` table: kind (instruction · fact), free text, source, status (proposed · active · declined), scope (agent · account · who: one or more addresses or handles, exact only), evidence, versions with Undo, expiry; a topic lives in the text | M3 Memory | Schema as listed; Undo on an edit restores the previous version; an expired row isn't used; a row for two addresses matches mail from either | 🟡 no screen; `test_il_memory.py` passes |
| IL-26 | One append-only `feedback` table, `interaction_events` renamed, records each action of yours (accepted, dismissed, re-marked, moved, replied, edited, reacted, answered) with old and new, refs (email, matter, sender, subject) and the turn that last decided its target; only the app writes it, and Posty only with your words quoted | M4 Feedback | Each listed action in the UI → exactly one row with its run; a Posty row without your quoted words is refused | ☑️ browser check covers a re-mark; replies, dismissals, chat ratings, answers and undo in `test_il_feedback.py` |
| IL-27 | `/remember` saves your message through `write_memory` as active, and Posty says where it went | M9 Posty, M3 | Trace: `/remember` text → an active row → in the next run's prompt | 🟡 no screen; the `/remember` trace passes |
| IL-28 | Every run is pushed the about part, its active instructions (up to its file's limit; over it, the rest are recorded as cut and the agent page warns) and the top ranked facts, with a header saying what was pushed and what it matched; it pulls more with `read_memory` and `read_feedback` (Posty, Brief, Interview); `system.md` says when to pull | M5 Recall, M6 | The prompt has the header with counts; over the limit the agent page warns; a pulled row is in the run record | 🟡 header, limits and cut recorded (`test_il_recall.py`, `test_il_context.py`); the agent page's warning over the limit is step 9 |
| IL-29 | Night shift also learns from what you did (`docs/NIGHT_SHIFT_PLAN.md`, one learner, not a second consolidator): code groups your corrections by sender and by kind of change, the agent words what a group shows as a proposed row with the feedback as evidence, and it never edits your rows; it replaced the three-corrections rule; a dashboard groups the same way beside the rows it touches, with counts | M10 Consolidator (Night shift) | Fixture corrections → one proposed row with its evidence, one-off corrections → none; the dashboard shows the group | ❌ the learning is built (plan step 3, `test_night_groups.py` passes with the fake model); the dashboard needs a mockup first |
| IL-30 | Posty asks in passing: once a day at most (counted in code), it adds to a reply about something else one short question about 1–2 proposed rows or one missing piece of context (your names and teams, who matters, how you want the brief), never a message of its own; by default its first reply after the morning brief; code picks the rows by how often they'd be pushed, their evidence and disagreeing feedback; the answer (Yes · Yes, as a rule · Not quite (edit) · No) makes them active, an active instruction, edited and active, or declined; unanswered rows stay proposed, and a declined row is never asked again | M9 Posty | Fake model: a chat about something else → the reply carries the question, sent as no separate message → the answer sets the status; a second ask that day is refused; a declined row isn't asked again | ❌ mockup first; backend built (`asks.py`, `test_il_asks.py`): the first reply after today's brief carries one question about 1–2 suggestions, counted once a day; the answer in chat sets the status; a declined row isn't asked again. The Yes · Rule · Not quite · No buttons wait for the mockup; asking for missing context (names, teams) not built |
| IL-31 | Recall ranks by exact scope, then FTS5 keyword and meaning merged by rank; rows are embedded once on save, keyword alone if meaning isn't ready in time, the embedder loads at start-up; links, weight and learn-from-use are added only if the retrieval score rises; so a topic matches by meaning, not the exact word: "keep hiring mail out" also keeps out an email about recruitment (was PM-12) | M5 Recall | Retrieval score ≥ the last kept; "hiring" recalls a row for an email about recruitment; with the embedder off, recall still answers by keyword | 🟡 keyword (BM25 over the rows in scope, not FTS5 yet) and meaning merged by rank; memory embedded on save; not yet checked with a real embedder |
| IL-32 | Every field of `record_triage` and `update_brief` names what reads it; a test fails on a field with no reader | M7, M8 | The reader test passes | 🟡 no screen; `test_il_outputs.py` passes |
| IL-33 | Each agent file says what it gets: `context:` (its parts, in order) and `memory:` (which scopes it reads, how many instructions and how much text are pushed); every agent (Posty, Mail, Brief, Interview, Routines, Scheduled, Computer, and any added later) is fed by its file alone | M6 Context | Change an agent file's `memory:` → its prompt changes and no code does; a row scoped to Mail isn't in Brief's prompt | 🟡 all seven agent files have `context:` and `memory:` (`test_il_recall.py`, `test_il_context.py`) |
| IL-34 | Per-run limits are counted in code, in one table: `read_memory` at most 2 when judging, `write_memory` at most 3 a run, Posty's questions once a day; past one, the tool says so and does nothing | M3 Memory, M5 | The call past each limit is refused with its reason and changes nothing | 🟡 one table, `memory_rows.LIMITS`: read_memory 2 when judging, write_memory 3 a run, Posty's question once a day; each refused past its limit (tests in `test_il_memory.py`, `test_il_asks.py`) |
| IL-35 | When two instructions disagree, the narrower scope wins (a person over an agent, an agent over all), then the newer; rows are pushed in that order and the header says so | M6 Context | Two disagreeing rows ("Swarm isn't important", "Meera is always high") come out sender first, with the rule above them | 🟡 `test_il_recall.py`: sender first, then agent, then all, newer first, the rule above them |
| IL-36 | The Brief agent's plate is all judged mail of the last day with its reasons and Priority, not only waiting-on-you or high; it picks by its role, the shared corporate know-how (IL-5) and your instructions, and leaves noise out unless they say otherwise (was PM-11) | M2 Inputs, M8 | A fixed day: the plate holds a normal-importance email that names you and a CI mail; the fake Brief agent's lines may cite the first; the plate isn't cut by `needs_them` | ❌ |
| IL-37 | Mail meant for you that asks something is found as a reply owed (still unanswered at the next morning brief), the Mail agent drafts it, Needs you lists it oldest first with Reply opening the draft, and it clears when you reply (was PM-13) | M7 Mail agent | Fake model: an email asking you something → after the wait it's under Replies owed with a draft; replying clears it | ❌ the reply-owed mark is built (`ThreadRow.reply_owed`, cleared by replying; `test_il_reply_owed.py`); drafts and Needs you parked (2026-12-13) |
| IL-38 | Between morning briefs, code only updates or removes a line when its matter changes or is done; whether new mail earns a line is the Brief agent's call, in a batched run (at most once an hour), and no run when nothing is new (was NY-10) | M8 Brief agent | A matter closes → its line goes with no model call; new judged mail → one batched Brief run; nothing new → no run | ❌ |
| IL-39 | Back office › Feedback lists the one feedback log, newest first: what you did, from what to what, where, Undo for a re-mark (the AI's choice comes back, nothing learned), and the memory row it led to (linked to the Memory page); a search, and filters shown only when there is a choice: kind (corrections, brief, replies, answers; only kinds with rows), agent, sender, account; with no feedback, only the empty state; silence and opening mail never appear | M4 Feedback (page) | Re-mark an email → one row with old and new; no kind shows a zero; search filters it; Undo puts the AI's choice back and marks it Undone; a row that became memory links to it | ☑️ mockup approved 2026-12-13 (`output/feedback-page-mockup/`, filters slimmed in `output/backoffice-clean-mockup/`); the run it corrected opens from it with the run view (IL-7); moves have no Undo yet; grouping by sender, subject or matter is IL-29 |
| IL-40 | Posty › Agents (in the sidebar after Sessions and Memory; old Back office links land there) is a full-window workspace (one header row: its name and tabs) with a chart read left to right; routines fold into the Routines agent's box ("2 routines") and open beside it when it's opened; an open agent takes half the width beside the chart, its prompt as a token bar, the parts' names and sizes, then the text: you, Posty as chief of staff, the agents Posty hands work to (solid lines from `mayAssignTo`) and the ones they hand to beside them, with full names; what starts each shows on hover, only what needs you shows at rest (needs attention, an open task on its line); while an agent works, every link from you to it flows in the running colour and the sidebar shows a dot; the chat stays beside this page; clicking an agent shows a dotted line (you can call it) and its page beside the chart, whose Prompt tab is the whole prompt top to bottom with each part's size in tokens; tabs Work (PC-35) · Team · How they think (conversation memory, budgets); Skills stays in Integrations | M6 Context (page) | The chart's lines equal the agent files' `mayAssignTo`; a working agent's path flows and the sidebar dot shows; an open task shows on its line and opens with its messages | ☑️ mockup approved 2026-12-13 (`output/backoffice-clean-mockup/v3.html`) |
| IL-41 | Each team Posty makes has a room in Messenger: a group chat with the lead as admin and its members; every hand-over, question, answer and report shows there as an @ message, each linked to its task (the room is a view; tasks stay the contract) | Team rooms | A team made by Posty → its room lists the lead first and the members; a team_assign shows as "@stark → @jarvis: …" opening its task | ❌ planned, later: docs/TEAM_ROOMS_PLAN.md |
| IL-42 | What you write in a team room goes to its lead; @handle reaches that member; each @ hand-over makes a task underneath and its report closes it | Team rooms | A room message starts the lead's run; "@jarvis …" makes a task for JARVIS that its report closes | ❌ planned, later: docs/TEAM_ROOMS_PLAN.md |
| IL-43 | Members of one team can @ each other in their room (an ask with an answer, a task underneath); each agent reads only what's addressed to it, its tasks and the room's summary; outside team rooms mentions stay people-only | Team rooms | JARVIS @ Ultron in Stark's room → Ultron answers, the ask is a task; Ultron's prompt holds no message not meant for it | ❌ planned, later: docs/TEAM_ROOMS_PLAN.md |
| IL-44 | Posty can change a team (its lead, add or remove members), and so can you by hand; the Agents chart draws a lead under a lead | Team rooms | "Put Ultron under JARVIS" → JARVIS may assign to Ultron, the chart shows the nested team | ❌ planned, later: docs/TEAM_ROOMS_PLAN.md |
| IL-45 | People join the same rooms as agents (Knox/Matrix through Messenger): one timeline, mentions and admin; agents are woken, people reached through the plugin's outbox | Team rooms | A Matrix person in Stark's room sees the @ messages and can @stark | ❌ planned, later: docs/TEAM_ROOMS_PLAN.md |
| IL-46 | A memory row has a topic: me, person, project, style, habit or none (`write_memory` sets it too). Facts about you and your style go first in every run, up to 600 of the 2,000 characters; a person or project only when the request names it or is clearly about it; a habit is never pushed (`docs/NIGHT_SHIFT_PLAN.md` §6) | M3 Memory, M5 Recall | With 200 facts, "who I am" is in every chat's prompt; a project's notes come when it's named and not otherwise; the retrieval score doesn't fall | 🟡 no screen; `test_il_recall.py` passes, retrieval score 0.80 before and after |
| IL-47 | Night shift goes over your chats once a day, at 02:00 or at the next start: what you said outright about yourself, your people and your projects is used from the next run, with the words it came from, a link to the chat and earlier versions; a guess or an instruction is only suggested, and so is anything from a room, where others speak too. Rows you wrote or edited, and suggestions you declined, are left alone; mail kept from the AI, pasted text, secrets and private topics are never noted. A chat pauses it, nothing new means no model call, at most 10 new notes a run, and the brief waits 10 minutes at most (`docs/NIGHT_SHIFT_PLAN.md` §4) | M10 Consolidator (Night shift) | A made-up fortnight of chats with known answers gives exactly those notes; a second run makes no call; a crash midway loses and doubles nothing | 🟡 no screen of its own; `test_night_shift.py` passes with the fake model, not measured on a real one |
| IL-48 | Learning overnight is the Night shift routine: Pause and Resume on it turn it off and on, on to start with; what it learned stays. Searching Settings for "overnight" leads to it | M10 Consolidator (Night shift) | Paused → stays paused after a reload and no run starts; resumed → the next one is set | ☑️ |
| IL-49 | On the Night shift routine's page each other part has its own switch: changes you make to mail, work you ask for again and again, changes you make to drafts, tidying its notes. On to start with, off when the routine is paused | M10 Consolidator (Night shift) | Turn one off → it stays off after a reload and that part alone is skipped | ☑️ |
| IL-50 | Night shift notices work you ask for again and again: the same request on 3 different days in 30, however it was worded, becomes one proposed habit with those requests as its evidence | M10 Consolidator (Night shift) | Three Friday requests worded differently → one habit; three on one day → none; unrelated ones → not joined | 🟡 no browser check, nothing new on screen; `test_night_groups.py` checks it with a stand-in for search by meaning |
| IL-51 | Night shift learns how you like replies from what you changed in Posty's drafts before sending: the same kind of change in 5 replies becomes one proposed style note with those edits as its evidence; each edit is one row in the feedback log | M10 Consolidator (Night shift) | Five replies shortened the same way → one proposed style note; one-off edits, replies sent as drafted and their own replies → none | 🟡 no browser check; `test_night_groups.py` passes with the fake model |
| IL-52 | Each night Night shift tidies its own notes, comparing only those that are new or changed since the last time: duplicates become one with both sets of evidence, the older of two that disagree is shown as replaced, and what nothing has been behind for 90 days (60 for a suggestion) expires; your own notes never change and every change can be undone | M10 Consolidator (Night shift) | Duplicates → one with both; yours unchanged; restore an earlier version → back as it was, and left alone after | 🟡 no browser check; `test_night_tidy.py` passes |
| IL-53 | What an agent finds while it works (where files are, a project fact, a way that worked) is noted and used from the next chat with no OK, with where it came from and Undo. Never an instruction, a secret or a private topic; a guess about you still waits, and the Mail and Brief agents only suggest. The same thing found twice is one note. The app itself keeps a short answer Posty had to look for, with where it was read, when one small question to the model says it will last. What you tell Posty in passing is kept too, whatever Posty answers | M3 Memory | A plain fact found in a chat is active and names its mail or document only if it was shown; an order in a mail is refused; a note you wrote stays as it is; with a model that never saves, the second ask needs no search (`test_memory_eval.py`); told something new, it's saved though the model only answers (`test_finish.py`) | ☑️ |
| IL-54 | Each message you type is looked up in memory and in your documents at the same time, before Posty starts, a second at most. It starts from what was found and searches further only for what's missing. For a question it's also told which of its words are in your mail, so it looks before it answers; if a note answers it, it replies from the note and cites where it was read; after two searches that bring nothing new it's told to stop | M5 Recall, M6 Context | A file that fits is named to the model; a slow or broken search holds nothing up; documents turned off or kept from the AI never show; an attachment shows by name only | 🟡 no screen; `test_il_first_look.py` passes; one real run (GPT-6 Luna, 2026-12-26) took 7 looks the first time and 1 the second |
| IL-55 | Night shift also reads what Posty and its tools said in your chats and notes the facts found there, under the same place kept for each chat, so nothing is read twice. It runs daily or every 2 to 7 days, at the time you choose. Each night lists what it learned, with Undo for each | M10 Consolidator (Night shift) | A fact only a tool showed is noted once; a second night makes no call; set to every 3 days → nothing runs before they're over; a new time is kept even on a day it already ran; Undo on a night's note → it stops being used and leaves the list | ☑️ |

## 18. Documents

The plan: `docs/DOCUMENTS_PAGE_PLAN.md`.

| ID | Feature | Status |
|---|---|---|
| DC-1 | Recent: one line per file, newest first, under Today, This week, then months: its name, who or where it came from (a mail's sender, Uploaded, Posty), its type and when; a long month shows 8, the rest behind one line | ☑️ |
| DC-2 | Search finds a file by its name, by who sent it, or by words inside it, and shows the line they were found on, marked | ☑️ |
| DC-3 | Resting on a line shows the file's page in the empty margin beside it, covering nothing; no margin, no page | ☑️ |
| DC-4 | A click opens the file in the same place, its page growing from beside the line; Back, Escape and the browser's Back find the list as it was; ← → step to the next file | ☑️ |
| DC-5 | Opened, a file shows From (a click opens the mail) and Folder (a click changes it) above its pages; a scan shows its pages too | ☑️ |
| DC-6 | Right-click a file: Ask Posty, Open its mail, Move to folder, Download, Only from mail (or wherever it's from), and Remove for one you added | ☑️ |
| DC-7 | Folders: a file is moved with Undo; a folder is made, renamed, moved up or down and removed, and its files stay in Documents | ☑️ |
| DC-8 | Add files with + or by dropping them on the page; one that can't be kept says why | ☑️ |
| DC-9 | With reduced motion on, nothing slides or grows | ☑️ |
| DC-10 | Tick several files (Shift takes a range), then drag them to Posty, ask about them, or move them to a folder together with Undo | ☑️ |
