# Core features: the must-have list

Every feature NexusAI must have, section by section, and nothing more. Each line is one thing a person can do or see, written so it can be tested as it stands: one line, one or more test cases. Anything not here is on the Later list in `docs/UX_MODULES_PLAN.md`.

Written 2026-12-10. Mail is NexusAI's own; messages come from the local Matrix server (`docs/KNOX_MATRIX_BRIDGE.md`).

**Status** (refresh with `node frontend/scripts/core-status.mjs test-results/main-suite.log` after running the checks):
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
| FR-5 | A finish-setup checklist shows what's left and disappears when done | 🟡 |
| FR-6 | Every empty page says what will appear there and how | 🟡 |

## 2. Shell and navigation

| ID | Feature | Status |
|---|---|---|
| SH-1 | Sidebar: Today, Matters, Documents, Messages; Mail: Priority, Read by Posty, Kept private, Starred, Sent, Drafts (when there are some), More (Important, Archive, Trash, All mail last); Posty; Integrations; Settings in the account menu | ☑️ |
| SH-2 | Unread counts beside Read by Posty, Kept private, each folder and Messages | ☑️ |
| SH-3 | Sidebar collapses and expands, and remembers which | ☑️ |
| SH-4 | Back and forward (button, ⌘[ ⌘] in the desktop app) return to the previous page and its scroll position | ☑️ |
| SH-5 | ⌘K opens search from any page | ☑️ |
| SH-6 | Never more than three columns; the chat covers the reader instead of adding a fourth | ☑️ |
| SH-7 | Every page has the same header, loading state, empty state and error state with Retry | ☑️ |
| SH-8 | Losing the backend shows one banner, and the page recovers by itself when it's back | 🟡 no check yet |
| SH-9 | Keyboard: every action reachable by Tab, visible focus, Esc closes the top layer | ☑️ |
| SH-10 | `?` shows the keyboard shortcuts | ☑️ |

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
| ML-1 | Rows show sender name, subject, first line, date, unread dot, attachment and star marks | ☑️ |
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
| ML-15 | A folder's filter has a Tags drop-down: the [tags] in this folder's subjects with counts, tick several to show mail with any of them | ☑️ |

## 5. Reading a conversation

| ID | Feature | Status |
|---|---|---|
| MR-1 | All messages of the conversation in order, newest open, older ones collapsed | ☑️ |
| MR-2 | Quoted text hidden behind "Show quoted text" | ☑️ |
| MR-3 | Sender, recipients, Cc and date for each message; click a name to see their address | ☑️ |
| MR-4 | HTML mail shown safely: no scripts; remote images load by default, and can be turned off per sender | ☑️ |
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

## 7. Folders and rules

| ID | Feature | Status |
|---|---|---|
| FO-1 | Make, rename and delete a folder; folders can be nested | ☑️ |
| FO-2 | Move a conversation to a folder (menu, drag onto a folder tab or Archive/Trash, bulk), with Undo | ☑️ |
| FO-3 | "Always put mail from this sender here" from a conversation, in two clicks | ☑️ |
| FO-4 | Rules by sender or subject (starts with, contains); first match wins, shown in order | ☑️ |
| FO-5 | New mail matching a rule lands in its folder, with "filed by rule X" and "This was wrong" | ☑️ |
| FO-6 | Posty suggests a rule after the person files the same kind of mail a few times; nothing applies until they accept | 🟡 |
| FO-7 | Two groups in the sidebar, Read by Posty and Kept private; pointing at one lists its folders under New folder and Manage folders, with no heading, and never while its right-click menu is open | ☑️ |
| FO-8 | Split inbox: a group's folders as tabs above its list (as many as fit, the rest under "N more"); a folder's own folders as a second row | ☑️ |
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
| NY-1 | Today shows a greeting, the morning brief and the Needs you list | 🟡 brief only |
| NY-2 | Needs you lists everything waiting on the person: replies owed, decisions, tasks, approvals, reminders, in one list | ❌ split over 5 places |
| NY-3 | Each item shows what, from whom, due when, and why | 🟡 |
| NY-4 | Each item has its action in place: Reply, Approve, Decline, Done, Snooze | ❌ |
| NY-5 | Done or replied items leave the list by themselves (sending a reply clears "reply owed") | 🟡 |
| NY-6 | Posty's suggestions appear in the list with Accept and Decline | 🟡 |
| NY-7 | Add a to-do by typing one line, with an optional date | 🟡 (Tasks) |
| NY-8 | The brief's lines open their item; the brief and the list never disagree | 🟡 |
| NY-9 | A due item reminds the person once at its time | 🟡 |
| NY-10 | Between morning briefs, code only updates or removes a line when its matter changes or is done; whether new mail earns a line is the Brief agent's call, in a batched run (every 30 or 60 min, to decide), and no run when nothing is new | ❌ plan: docs/INTELLIGENCE_LAYER_PLAN.md |

## 10. Posty (chat)

| ID | Feature | Status |
|---|---|---|
| PC-1 | Open the chat from anywhere (button, double-tap Ctrl/Option); it covers the reader, never squeezes it | 🟡 squeezes |
| PC-2 | Ask about mail, messages and files; the answer cites its sources, and a source opens the item | 🟡 |
| PC-3 | Shows clearly: working, waiting for you, done, failed (with why) | 🟡 |
| PC-4 | Questions from Posty appear as choices to click, with "something else" | 🟡 |
| PC-5 | Approvals appear in the chat with what exactly will happen, and Approve / Decline | 🟡 |
| PC-6 | Stop a running answer | 🟡 |
| PC-7 | The current email or room is attached as a visible chip, removable | 🟡 |
| PC-8 | New chat; past chats listed with real titles, searchable; rename, pin, delete | ❌ raw titles |
| PC-9 | Copy an answer; edit and resend a question | 🟡 |
| PC-10 | Model and effort choice under an advanced option, not in the message box | ❌ |

## 11. Posty on mail

| ID | Feature | Status |
|---|---|---|
| PM-1 | Each new email that isn't automated gets importance, status (waiting on you / others / FYI) and a one-line reason | 🟡 |
| PM-2 | Important mail goes to Priority; the rest stays reachable in Inbox | 🟡 |
| PM-3 | The person can change importance or status, and Posty learns from it | 🟡 |
| PM-4 | Summarize a conversation on request; "N new since this summary" with Update | 🟡 |
| PM-5 | Ask Posty about this email, from the email | 🟡 |
| PM-6 | A conversation with a deadline gets a to-do with the date, in Needs you | 🟡 |
| PM-7 | "Hide from AI": Posty never reads that conversation or sender | 🟡 |
| PM-8 | Automated mail (newsletters, notifications) never reaches the model unless it could cost the person something | 🟡 |
| PM-9 | Right-click Hide from AI (or Let the AI read on hidden mail) opens a dialog of one fixed size whose steps slide sideways under the step names Mail › Folder › Name (a finished one goes back to it). Mail: every [tag] in the subject and every sender in the conversation, ticked with counts (first tag ticked); ticked tags must all be in the subject (AND), ticked senders are any of them (OR), and the two groups combine with AND; a long list scrolls inside. Folder: the group itself (no folder) or one of its folders, then Hide; or New folder… slides to Name (prefilled from the tag, Show in Priority), then Create and hide. The group (Kept private / Read by Posty) is a line under the title; the footer has a ticked \"Move 539 now\" box for the mail already there, beside Back and Hide; Only this conversation stays on the first step | ☑️ |
| PM-10 | Code works out how each email reached the person from its headers and their names list: a reply in their thread, named in the new words, in To, Cc while someone else is asked, a plain forward, tool mail; the Mail agent is given it in one line | ❌ plan: docs/INTELLIGENCE_LAYER_PLAN.md |
| PM-11 | The Mail and Brief agents' built-in prompts say direct involvement is what counts and name corporate noise (PLM, Swarm, GitHub/Gerrit, Jira and tickets, CI/build mail, automated systems, newsletters, ads, mailing lists); the Brief agent sees all judged mail, not only waiting-on-you or high, and leaves noise out unless the person's preferences say otherwise | ❌ plan: docs/INTELLIGENCE_LAYER_PLAN.md |
| PM-12 | Each of Posty, the Mail agent and the Brief agent has one page with its three parts: the built-in prompt (read only), the person's preferences, and output style; preferences can be set there, in chat or from a brief line; a topic preference matches by meaning, not the exact word | ❌ mockup first |
| PM-13 | Mail meant for the person that asks something is found as a reply owed (after a wait still to decide), the Mail agent drafts it, Needs you lists it oldest first with Reply opening the draft, and it clears when they reply | ❌ plan: docs/INTELLIGENCE_LAYER_PLAN.md |

## 12. Messages (Matrix)

| ID | Feature | Status |
|---|---|---|
| MG-1 | Rooms list: name, last message, time, unread count, mention mark; newest first | 🟡 |
| MG-2 | Filter rooms: all, unread, mentions; search rooms by name | 🟡 |
| MG-3 | A room shows messages in order, others left and the person right, with names and times | 🟡 |
| MG-4 | Replies show the message they answer; a thread opens in place | 🟡 |
| MG-5 | Edited messages say "edited"; deleted ones say "deleted"; reactions shown | 🟡 |
| MG-6 | Files and images open in the app's reader | 🟡 |
| MG-7 | Mentions of the person, their team and @all are marked, and counted in the rooms list | 🟡 |
| MG-8 | Opening a room marks it read | 🟡 |
| MG-9 | AI per room: Off (default), When I ask, Works for me; @posty in a room asks Posty there | 🟡 |
| MG-10 | Posty's answers in a room are seen only in NexusAI, never sent to Knox | 🟡 |
| MG-12 | New Knox messages appear within 5 seconds | 🟡 |

## 13. Notifications

| ID | Feature | Status |
|---|---|---|
| NT-1 | A desktop notification for important mail, a mention, a finished chat and a due item; clicking opens it | ☑️ urgent mail, mentions and finished chats by tests/alerts.test.ts |
| NT-2 | Bell shows the count of things that need the person now, not everything | ☑️ |
| NT-3 | Notification list: newest first, grouped by source, act from the list | ☑️ |
| NT-4 | Mark all read and Clear all, on one line | ☑️ |
| NT-5 | Quiet hours: no sounds or pop-ups in them, except urgent | ☑️ |
| NT-6 | Mute notifications from one room or sender, older ones too (their sender is the conversation's) | ☑️ senders; rooms wait for Messages |

## 14. Settings

| ID | Feature | Status |
|---|---|---|
| ST-1 | Opens on You: name, role, signature, what matters to you (Posty's personal prompt) | ☑️ |
| ST-2 | Accounts: mail account, Knox connection status, model sign-in; each with status and Test | ☑️ Knox waits for Messages |
| ST-3 | Posty: model, what it may do without asking (send, move, delete: Allow / Ask / Off) | ☑️ |
| ST-4 | What Posty knows about you: see, edit and remove each item | ☑️ |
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
| PV-1 | All data stays on this computer, encrypted; only the model call leaves, through NexusAI's own code | 🟡 |
| PV-2 | Nothing is sent, moved or deleted by Posty without the person's setting allowing it | 🟡 |
| PV-3 | Every action Posty took is listed with Undo where possible | 🟡 |
| PV-4 | Sensitive data (passwords, IDs, numbers) is masked before going to the model | 🟡 |
| PV-5 | The app is reachable only from this computer | 🟡 |

## 16. Desktop app (Windows)

| ID | Feature | Status |
|---|---|---|
| DT-1 | Installs without admin rights; updates itself, keeping data | 🟡 |
| DT-2 | Starts with Windows (if on), and catches up on mail missed while off | 🟡 |
| DT-3 | Closing the window keeps it running in the tray; Quit stops it | 🟡 |
| DT-4 | Quick ask: a global shortcut opens a small Posty window over any app | 🟡 |
