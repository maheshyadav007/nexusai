# To do

Work agreed on but not planned yet. Each item gets a proper plan before it's built.

This file is written so someone new to the project, or us after a long break, can pick up any item without the conversation it came from. Every item says the same things in the same order:

- **What:** the change, in a sentence or two.
- **Why:** where it came from and what went wrong without it.
- **Today:** how the app behaves now, and the files involved.
- **Approach:** the idea agreed so far. It's a direction, not a plan.
- **Open questions:** what to decide before building.
- **Done when:** how we'll know it's finished.

Items are grouped so each group is built once, as a general piece, and every later case is a small addition rather than new code. That's the rule for this list: **no one-off fixes where a general one fits.**

House rules that apply to every item: show a mockup and get approval before any UI change; no real-model evals without asking first (they spend the ChatGPT allowance); test on the real Gmail account before calling a mail feature done; nothing hard-coded in the UI (theme files and the shared primitives in `ui/primitives`).

Last reviewed 2026-12-07: the code review of 2026-12-05/06 checked this file against the code (items 69, 70 and 72 updated). Before that, 2026-12-05: the person's running list of about 75 notes checked against this file and the code. What's done is marked so below; what's open is listed under "Now: the person's list, consolidated 2026-12-05", pointing to its item, and the notes no item covered became items 53–67. Before that, 2026-11-29 (end of day): the day's review list and redesigns of Today and Matters added under "Order of work", 4d and 4f, and item 41 added. Before that, 2026-11-28 (end of day): the status under "Order of work" checked against the code. Before that, 2026-11-27: the feedback list of that day merged in (items 22–34, and additions to 1, 3, 5, 17, 18 and 20), the tool plan written up (19, with `docs/TOOLS_PLAN.md` §4–6), what's still missing before shipping (35), and the order of work regrouped by area.

Reviewed before that 2026-11-25 (order of work rewritten after that day's fixes were merged). Removed as done that day: the compact hand-over in the chat panel (built in `8904a74`) and "Posty sees what the app shows" (built 2026-11-24, see `docs/AGENT_SYNC_PLAN.md`; trying it on the real account is under "To try").

Added 2026-11-25 from a review list of nine points: reading in parts (already item 2), the Q&A card (already in 4d, widened), labels (8), the size bar beside folders (4d), the morning password (9, a bug: look at it first), the triage card (4d), the Routines number leaving out built-ins (1), Done and Dismiss on brief lines (4f) and which agent owns what, starting from reminders (10).

## Open to-dos by module (grouped 2027-01-01)

**Nothing here is started until the person has reviewed and saved the eval results and says to start** (the person, 2027-01-01).

Everything still open, checked against the code on 2027-01-01, in the order suggested for building. The details are in each item. **Bug** marks a fault. **After evals** marks what changes Posty's prompts, its tools or the way model calls are made: the person decided on 2027-01-01 to hold these until the eval runs finish.

Items 78 to 90 are from the person's own copy of this file: 84 to 88 are still open, the rest are built. That copy's other 98, about typing in long chats, is **121** here.

**0. Found by the eval run of 2027-01-02, to solve together**
- 128, 129 and 130 **Bug, high priority:** "Remind me" makes no reminder; switches and Confirm actions get round; the app's note saved as your preference. 129 goes with 107 and the approvals plan
- 131, 132 and 133 **Bug:** a to-do grows a message; a task waits silently; small faults in what's shown
- 134 The eval's own faults, before the next run
- 135 Then grade the final state: matters, the brief, tasks and routines

**1. Errors and limits**
- 113 **Bug:** false "A chat finished" on every try. The timing of the tries: **after evals**
- 101 **Bug:** hidden 10M limit for agents, and limits hard to find. Switching that limit off: **after evals**

**2. Messenger**
- 98 **Bug, high priority:** two AI settings in a room that disagree, and Posty wrong about what it sent
- 99 **Bug, high priority:** your own deleted message still shows
- 108 **Bug:** a wake-up on a direct message never fires
- 107 **Bug:** in Custom mode a task sends without asking; and the approval card as for mail
- 75 **Bug, guarded:** Posty acting on its own reply; the real cause on the office messenger isn't found
- 100 **High priority:** reply and forward
- 97 Posty answers as a reply, and a reply wakes it. Posty staying quiet when it's not meant: **after evals**
- 106 One simple setting for when Posty wakes up. Knowing when to stay quiet: **after evals**
- 105 Start a new room
- 85 To-dos from your own promises in a room
- Core list: threads, "edited" and reactions, files, @all (MG-4 to MG-7), bridges added without a restart (MG-17)

**3. Documents**
- 115 **Bug:** slow to open, browser and temporary files listed as documents
- 55 Word and web pages that read poorly. Pages are drawn from the real file now, so look again at what's left first

**4. Chat panel**
- 116 **Bug:** the brief's or an agent's chat opens by itself
- 121 **Bug:** typing slows down in long chats
- 117 Pictures made in the chat. Showing them: now. Making them: **after evals**
- 109 The model's own titles while it thinks, and readable chat names
- 66 A line in the chat when a permission changes
- 59 Measure why every chat says "Preparing" first
- Core list: sources for answers from rooms (PC-2), the open mail or room as a chip (PC-7)

**5. Mail**
- 114 **Bug:** expired password, the username isn't filled in
- 41 New mail on a matter that's done or dismissed
- 6 Old Homes still index mail the AI doesn't read
- 8 An email in several smart folders. **After evals**
- 45 Mail as a row on Integrations (later)
- 12 Meeting prep by itself from invites; the skill you ask for is there (later)

**6. Loom for other agent apps, right after the small and urgent fixes**
- 92 Other agents use Loom over MCP, by module: mail, Messenger, tasks. A first build with mail and Messenger is on a parked branch

**7. Today, search and settings**
- 93 Today in two halves, better dividing lines
- 96 Drag a to-do between Your day and Posty's day
- 94 A bigger search window
- 20 What's new, in the app
- Core list: everything waiting for you in one list, with why and its action (NY-2 to NY-4)

**8. Teams and handed-over work**
- 122 **Bug:** a plugin's skills don't reach its own agents, and setup called them verified
- 124 **Bug:** a task shows "stopped" while its helper works, and Posty is woken for nothing
- 123 **Bug:** the browser keeps its phone size after a run, and your screenshot isn't passed on
- 118 A follow-up reopens the same task and chat. Reopening: now. Posty telling that it's the same work: **after evals**
- 125 Agents open their own HTML files and read each other's paths. The preview tool: **after evals**

**9. Posty's judgement, all after evals**
- 103, 87 and 74 Say what's true: look first, never make it up, and "nothing needs you" only after looking. One piece of work
- 119 Parent agents use their helpers
- 112 Work goes to the agent that suits it
- 95 Posty knows its wake-ups and can read those chats
- 84 Fewer tool calls: keeping what it finds is built (80, 81), measuring is left
- 91 Memory, from what the benchmark showed
- 110 A switch that turns memory off. The switch itself could go earlier, since nothing changes while memory is on

**10. Other apps and the web, mostly later**
- 104 Website sign-ins with a password and a one-time code
- 126, 65 and 86 A Widgets page with some built in, such as a meeting recorder; running them safely; the skill for making them (later). The skill: **after evals**
- 120 Save from the browser, and the screenshot shortcut
- 88 Knowledge graph, and A2A
- 43 @claude and @gemini as teammates
- 48 Hooks in plugins
- 11 Sign-in and catalogs for plugins
- 69 and 71 Research, and the Knox plugin (on hold)

**11. Under the hood**
- 102 Clean up dead code. What touches prompts or tools: **after evals**
- 72 Modules that reach into each other's stores
- 35 Security sheet, tests with hostile mail, problem reports (later)

**Small parts left in items that are otherwise built, none asked for now:** 1 (the brief as an ordinary routine), 15 (a cap on descriptions in a prompt, **after evals**), 23 (a line when an update is ready, Pause for sync), 30 (GitHub checks on the office PC) and 70 (rooms that prepare results). `CORE_FEATURES.md` keeps its own open rows; only those that belong with a to-do are named above. Team rooms are planned in `TEAM_ROOMS_PLAN.md`, for later.

**Studies, when there's time:** 5 Littlebird, 34 Living Brain, 111 Leverage Computer.

**Built, and waiting only for a try by the person:** on the office PC 9 (mail connected for a week), 22 (the real PST), 26 (starts with Windows), 27 (web search), 29 (Gemini sign-in), 44 (double tap), 47 (the Windows settings recipes) and 50 to 52; on the real Gmail account 25 (archived mail); once more 60 (`/remember`). With a real model, which spends the allowance and comes after the evals: 16 (adding an MCP server) and 76 (pictures).

**Found built, so not listed above:** 53 and 63 (Night shift's suggestions and the one memory table), 67 (the notifications header), 78 to 83, 89 and 90. 83, the error 400 on Gemini, was fixed on 2026-12-28; it was never seen again on the machine where it happened, so that isn't confirmed.

**Why this order:** 1 is small and bothers every day. 2 has the three the person marked high priority. 3 and 4 are bugs seen daily, with the causes mostly known, and 5 starts with a small fix. 8 has the faults found in the Luma run that need no prompt change; the review suggests 122, 124, then 123. **The bugs in 1 to 5 and 8 come first, then 6** (the person, 2027-01-01: "after small and urgent fixes"), then the larger new things in 2, 4, 5 and 7. None of 1 to 8 has to wait for the evals, apart from the parts marked. 9 starts when the evals are done, and its results can then be measured against them.

## Planning board (updated 2026-12-23)

Everything open, in groups that can be taken up together. Each is planned first; building starts in separate sessions once the plans are done.

| # | Category | Plan | Status |
|---|---|---|---|
| 1 | Wake-ups, and to-dos from messages (with items 28, 73, 75) | `WAKEUPS_AND_TODOS_PLAN.md` | steps 1 to 3 built and merged 2026-12-22, with the marker in the chat; tried by the person on the office PC with the real model 2026-12-23, and it worked (not yet tried there: the app closed at the time). Step 4, the to-do list, built 2026-12-24 (NY-11 to NY-14). Step 5 and one place to see every wake-up (77) built 2026-12-24, on the Routines page |
| 2 | Night shift: learning about the person overnight (takes over the consolidator, IL-29). How Posty asks is parked | `NIGHT_SHIFT_PLAN.md` | all six steps (topics; the nightly run from chats; corrections; repeated work; drafts; weekly tidying) built and merged 2026-12-23; the first real run (02:00 that night) worked but passed over every chat with Posty, fixed the same day. The next run reads the last 30 days again: judge that one on the Memory page (what to look for is in the plan, under Status). Nothing in plan §9 is measured yet. Left: the IL-29 feedback dashboard, mockup first |
| 3 | Brief: a wider plate, and new lines during the day (IL-36, IL-38) | `BRIEF_PLAN.md` | parked (the person, 2026-12-22); its step 1 moved to category 1. The rest of the Mail agent and agent pages is mostly built |
| 4 | Messages: team rooms (media later; encryption not needed, the Knox rooms aren't encrypted) | `TEAM_ROOMS_PLAN.md` | planned, later |
| 5 | Posty chat, and finding what Posty makes (PC-8, PC-11; items 3, 58, 64). Item 55 is separate; the rest was left out by the person | `CHAT_AND_FILES_PLAN.md` | steps 1 and 2 built 2026-12-22; wake-ups go with a deleted chat too; left: item 55 |
| 6 | Checks: 🟡 rows without a passing check, and the company PC list | `CORE_FEATURES.md`; section B below; "Checks: where it stopped" below | the unreliable checks are fixed and merged 2026-12-23 (☑️ 93 → 128); the rows still without a check are listed below; the three permission questions are answered |
| 7 | Housekeeping: push `main`, loose files and worktrees, how modules call each other (72) | none | `main` pushed 2026-12-23 on the person's word; each later push needs it again; that day's fixes and the agent screens are pushed too. Five finished worktrees removed 2026-12-23. For 72, found in the 2026-12-23 audit: deleting a chat waits for its run in a short loop (`delete_chat.py`) instead of on an event, and `drafts.py`, `night_shift.py` and `rooms.py` read mail and message tables directly |
| 8 | NexusAI for other agents, over MCP (MOD-5, PV-6) | `NEXUSAI_MCP_PLAN.md` | step 1 (email reading and tasks) and step 2 (the screen) built 2026-12-22; the installed Windows app needs a launcher whose path stays when it updates; the next group is for the person to pick. The security review noted on 2026-11-25 for company agents is still to do |
| 9 | Models see pictures: Gemini first, then browser use (76) | `IMAGES_PLAN.md` | steps 1 (attached in chat) and 3 (browser screenshots) built 2026-12-23 for ChatGPT, Claude and Gemini, without a real model; left: a real try on each, then mail and documents, scanned PDFs |

### Waiting for the person (2026-12-23)

Nothing here is started until they answer.

| # | Question | Recommended |
|---|---|---|
| 1 | In Custom, "Create plugins" set to Ask is ignored when the plugin has no server | **Answered 2026-12-23: no, leave it as it is** |
| 2 | In Confirm actions, an integration's tool with no setting of its own runs without asking (may be intended: an integration that's on runs its tools) | **Answered 2026-12-23: no.** An integration that's on runs its tools in every mode; no extra permissions, they mostly get in the way |
| 3 | First-run setup says Posty always asks before sending, but the default mode sends without asking | **Done 2026-12-23:** the words are corrected, the default stays |
| 4 | ~~The to-do list mockup~~ | Approved and built 2026-12-24 |
| 5 | Pictures: what may be sent | What the person attaches goes, and browser screenshots follow the Browser integration (built 2026-12-23). Open: pictures in mail an agent finds |
| 6 | Pictures: the next model after Gemini | **Done 2026-12-23:** ChatGPT and Claude see them too; the company server is left |
| 7 | Pictures: scanned PDFs too | Yes, as the last step |
| 8 | Pictures: clicking by position on maps and drawings | Not yet |

### Checks: where it stopped (2026-12-23)

- **Done:** every check that was switched off is on again, and one full core run passes: 148 passed, 1 skipped. The main browser suite passes (292) and so does the backend (2,189). `core-status.mjs` marks a partly covered row 🟡, not ☑️. Known gaps are written in their checks as expected failures, and their rows are ❌.
- **To write:** first run, desktop, SH-8, FO-6, the 🟡 intelligence rows, a wake-up that failed, and the company PC steps.
- **Gaps in the app it found:**
  - Messages: threads don't open in place (MG-4); no "Edited" marks or reactions (MG-5); files show only as text (MG-6); @all isn't marked in the rooms list (MG-7); "Attach to right panel" opens an empty space (MG-9); a removed bridge can take in messages for up to 10 seconds (MG-17).
  - Chat: answers from Messages have no source (PC-2); after Stop it says Working until the model finishes (PC-6); a room isn't shown as attached (PC-7).
  - Needs you: the list isn't on Today (NY-1), and items don't say why they're there (NY-3).
  - Privacy: passwords, card and Aadhaar numbers reach the model unmasked (PV-4); Posty's mail and task changes aren't in Activity (PV-3).
  - Automated mail that could cost the person something isn't raised (PM-8). The person said on 2026-12-23 not to build around particular emails, so nothing is built for this; the row's wording is theirs to settle.

## Next: a better harness, then research and messages on it (agreed 2026-12-06)

Order changed by the person 2026-12-06: **68** a better harness and **70** messages core were this iteration, **69** research as an MCP add-on and **71** the Knox source plugin come later. Plan: `docs/SUBAGENTS_RESEARCH_MESSAGES_PLAN.md`. No mockups for these (existing components, the person's call 2026-12-06).

- **68 built 2026-12-06:** subagents (self-assign, own pool, child chats, depth and parallel limits in code), long-running tasks (plan, checkpoints, fresh runs, pause/resume/continue/stop, token budgets incl. daily with next-day resume, survives restarts), sticky `@agent`, task view and island controls. Checked live on the test instance with the real model (4 subagents in parallel; a long task with plan and checkpoint). Left: A4 (MCP notifications as events) moved to 69, its only user.
- **70 built 2026-12-06 (first build):** `messages.ingest` (push) and inbox folder transports, store with duplicates/edits/deletes, deterministic tags, notifications, rooms group with each room opening as a chat (the separate room page was removed 2026-12-06), AI level per room, Posty Tag with recorded decisions, room tools, replies through the outbox after approval. Checked live with two fake sources and the real model. A plugin brings its source through its manifest's `nexusai.messageSource` (or `messages.sources.save`). Left for later: C7 "works for me" preparing (only the assignment is recorded now) and a real messenger plugin (71).
- **69 on hold** (the person's call 2026-12-06: don't run or resume it; partial work is on `claude/research-plugin-29e7ca`). **71** once the person shares a sample of the official Knox skill's output.
- **72 added 2026-12-07** from the code review: modules reaching into each other's stores.

## Now: the person's list, consolidated 2026-12-05

The person's running notes (about 75, gathered since 2026-11-25), checked one by one against this file and the code. **Most are built**; they're listed at the end of this section so nothing is asked twice. What's left:

**A. Bugs to find and fix (no screen design needed)**
1. ~~Documents › Home › scratch lists a folder for every chat, nearly all empty (58).~~ Fixed 2026-12-22.
2. Try `/remember` once more: the double save without asking was most likely the replayed approval fixed 2026-11-29 (`2ab4df0`) (60).

Checked against the history 2026-12-05 and already fixed, though still in the person's notes: full screen `+` and `/new` (61, `75889e7`, 12-02); "Permission denied (errno 13)", a folder read as a file (62, `c84b341`, 12-01); Stop for a paused job on the island (57, `c177e6d`, 12-01); approved tools asking again (54, `cbd2859`, 12-01: YOLO, and Allow no longer asks after reading mail); a routine stopping on its second approval (56, `a336194`, 12-03).

**B. Checks on the company machine (built, waiting to be tried there)**
8. Mail stays connected overnight, for a week (9).
9. Starts with Windows and catches up after a restart or shutdown (26).
10. The PST import that stuck, with the real archive (22).
11. Web and news search through the company network and proxy (27).
12. Gemini's Sign in with the company account (29).
13. The three 2026-12-05 fixes in the Windows desktop app (50, 51, 52) and double tap (44).
14. Archived mail on the real Gmail account (25).

**C. Decisions the person is to make**
15. Approvals for routines that run with nobody there (1). With 5 and 6 above, this is the rest of "too many approvals" (17).
16. Memory: three stores and a receipt, `docs/MEMORY_AND_RULES_PLAN.md` (63), waiting for go.
17. The page "refreshing" while chatting: the one cause found is gone with Today's redesign (2026-11-29); confirm it no longer happens.

**D. Screen changes, mockup first**
18. Notifications: Mark all read and Clear all wrap onto two lines (67).
19. ~~Files Posty makes are links in its answer (64).~~ Built 2026-12-22.
20. Say in the chat when an approval setting changes mid-chat (66).
21. Interactive charts and dashboards kept as local artifacts (65).
22. DOCX and HTML read poorly in the document reader; check every format (55).
23. What's new in the app (20; Settings shows it as Soon).
24. ~~Titles instead of keys on the thinking trace's chips and in approval summaries (3, left).~~ Built 2026-12-22.

**E. Later**
25. A background reviewer that suggests routines, skills and fixes from chats and memory (53).
26. Why every chat shows "preparing" first: measure where the time goes (59).
27. `@claude` and `@gemini` as teammates (43); Living Brain's memory (34); several smart folders per email (8, left); offer a routine when an ask repeats (routines plan step 8).
28. (**Built 2026-12-22, with its marker in the chat**: `wake_me`, `modules/agent/wakeups.py`, step 3 of `WAKEUPS_AND_TODOS_PLAN.md`. Left: a tool to join and record a meeting. Also found: a routine that comes due in the moment the app is starting or stopping can be lost, since `schedule.due` is delivered with nobody to take it; wake-ups are kept, routines are as before.) Wake Posty at a time ("Posty, join the 2:30 meeting and start recording"), added 2026-12-17. Reuse routines: Posty's `create_routine` already takes `every: "once"` with a date and time. Left: the run goes back to the chat or room it was asked in, not a new session; a "Posty · 14:30" marker on that message with Cancel; one-time routines drop off the Routines list after they run; the meeting itself needs a join/record tool (none today, maybe the Computer agent). Mockup first for the marker.

**Already done, from the same notes** (each with its item): reading a file in parts (2, 19); the Q&A card, with a box for something else (4d); the triage card with every field (4d); the size bar beside folders removed (4d); Done and Dismiss on brief lines, then the matter's own menu (4f); built-in routines out of the Routines count, and a new result marked (1, 36); reminders with Posty (10, 13); plugins with skills and MCP servers (11, 15, 18); folders and files instead of a filesystem or Notepad++ server (28); a routine that ran after it was turned off (32); `web_search` and `news_search`, and retrying DuckDuckGo (27); queueing messages (24); what a PST import does with rules and Sort (answered in 22); MCP tools allowed by default (17); the changelog (20); right-click menus with the icon rule, and nested corners (33); a routine when an email mentions me (21); Add-ons renamed Integrations (18); Matters' own page with a scrolling wheel, Done and Dismiss (4d); the page's background past the first screen (2026-11-29); archived mail leaving its folder (25); Gemini and Claude through their CLIs, with company SSO sign-in (29); GitHub through `gh` (30); stuck work never blocking quit (22); a chat made into a skill and a routine (1, 2026-12-03); `/` and `@` after the first message (37, 2026-11-29); the connectors health line refreshing (2026-11-29); `make start` rebuilding only when needed and `make run` (2026-11-29); faster reads, which made search slow (2026-11-29); the sent message at the top while the answer writes (46); the Computer agent (47); HTML and file links opening (50); a newer update found after Download (51); quick ask's crash with an approval waiting (52); stopping NexusAI stopping it (2026-12-04).

**Earlier "Now" lists, closed 2026-12-05:** the 2026-12 look (`appearance-pastel`) and the 2026-12-05 fixes are merged into `main`; Claude and Gemini through their CLIs too (`model-providers`, item 29). What they left to try is in B above.

## Earlier: everything raised on 2026-12-02, in one list

**Closed 2026-12-05:** what's still open here (Windows tries, decisions) is in the consolidated list above.

Consolidated at the person's request, after many separate reports in one day. Work through it in this order and commit once the batch is solved. Older phases below still stand for what isn't here.

**A. Solve here, no screen design needed**
1. **Quick ask behaves like the app's chat (46).** **Done 2026-12-02:** the quick chat has a definite height (`h-quick-height`), so the same `ChatView` scrolls, puts the sent message at the top and never follows the answer; e2e `quick.spec.ts` (fails without the fix). Also, as the person asked the same day: the start box keeps its first line (Posty, the box, Last chat, Send) and gets the chat's second line (attach, model), and the conversation's own box takes the cursor after the first question and on Last chat.
2. **Double-tap Ctrl takes typing on Windows (44).** **Built 2026-12-02, to try on Windows:** `bringToFront` in `desktop/quick-ask.cjs` focuses the window and its page, and on Windows minimizes and restores a window that still isn't in front; both the in-app chat and quick ask use it, and the log says how it got there. Desktop tests cover the steps.
3. **How agents write a reply.** **Done 2026-12-02:** "Writing for the person" in the shared `system.md` (answer first, bullets for three or more, no headings in short replies, dates in words, ids only in markers), and "Cite what you say" now has an example line and the wrong forms. `system.md` isn't in the Mail agent's decision hash (`knowledge.decision_context_version` hashes only `mail.md`), so mail isn't judged again.
4. **Built-in plugins with their skills (47).** **Built 2026-12-02 (plan steps 1–4, and the Computer agent):** see item 47.
5. **Refresh this file's order of work.** **Done 2026-12-02:** the status at the top of "Order of work" below.

**B. Needs the person (on the company machine, or a decision)**
6. Windows tries: double tap (2), the settings recipes (4), and dumping Windows-MCP's real tool list (one command).
7. ~~Decisions for the plugin plan~~ **Decided 2026-12-02:** forms follow YOLO; Windows-MCP without Registry; the Computer agent built now. Reply format goes in the shared `system.md` (it doesn't make the Mail agent judge mail again; that was a one-off on 11-28).
8. Still from before: 9, 22, 26 on the company machine; real-model check for 16 (it spends the allowance); 14 (the guide) and 13 (the drink-water repeating reminder) confirmed by the person on 2026-12-03; decisions on 17 and 3; keep or drop `design-research`, `palette-themes`, `telegram-session-bridge`.

**C. Screen changes, mockup first**
9. ~~GitHub step 2~~ Dropped 2026-12-02: GitHub's settings stay in the env file (30).
10. ~~The three built-ins as plugin rows on Integrations~~ **Built 2026-12-02** (47, step 6), with the Computer agent's row and agents' switches.
11. Mail as a connector on Integrations, no Connectors page (45, later).

**D. Watching**
12. Copied markup in answers on the company model (`docs/KNOWN_PROBLEMS.md`): three forms fixed today; if another appears, Copy raw reply.
13. `test_matter_objects::test_finishing_one_asks_about_the_rest_and_remembers_what_was_kept` failed once in a full run and passed every rerun.

## Order of work

**Status, 2026-12-03:** routines that use skills are built end to end (`docs/SKILLS_AND_ROUTINES_PLAN.md` steps 1 to 7) and proved on the real account: a chat became the skill `checking-personal-replies` and the routine "Daily personal reply check", tried, kept, and run on its schedule. Left for routines: the brief and Daily prep as ordinary routines (item 1, low priority, not now as of 2026-12-03), skill versions with Restore, and offering a routine when an ask repeats (plan step 8). TODO 49's prompt audit is done (first pass); its report is under item 49.

**Status, 2026-12-02 (checked against the code and today's merges):** Phases 1 to 4 and 7 are built. Phase 2's tools are all built (39, 19, 27, 28, 29). Phase 3 is built (33, 24, 36, 37, 31, 4d). Phase 4 is built (23, 35's meter and resource view), with 23's update-ready line, backups as a job and Pause for sync left. Phase 5: 15 and 10 built as far as decided; 7 built; 1 built except the brief on its own path (low priority) and approvals for routines (open on purpose). Phase 6: 18 renamed, 11 and 42 built, 30 step 1 built (GitHub through gh), 16 waits on a real-model check. Phase 7: 4b, 4f, 38 and 8 built; 6's old-Home clean-up and 8's several smart folders left. Today's: 14 (the guide), 44, 45 (later), 46 and 47, in the list above. What's left needs the person (company machine, real-model checks, decisions) or a mockup; see "Now" above.

Set 2026-11-27, replacing the order of 2026-11-25. Item numbers stay as they are. Phases run in order; within a phase, top to bottom. Why this order: mail is the product and it must work every day at work first; then the agents get a sound tool base, since they run on a weak model; then the screens, built on one set of components so nothing is done twice; then the larger agent and plugin work.

**Done before this:** mail signs in again after a refusal (9, still to confirm on the company machine for a week), Notifications "Clear all", no `.ics` invites in Documents, no size bar beside folders (2026-11-25); fewer approvals (17), one page for plugins, servers and skills (18) and repeating reminders (13, still to try the drink-water request on the real model) (2026-11-26, see `CHANGELOG.md`).

**2026-11-29, from the person's review (built on `db-readers`):** speed (one database connection behind one lock made every read queue; reads now have their own connection per thread, WAL, with writes still through one door; `mail.folders` and the cockpit count less; measured on the person's 15,000-email Home before and after), the matters list scrolling on its own, Done and Dismiss (not interested, closes, kept apart from done for personal knowledge later) in the bar and every matter menu, brief lines with the matter's menu instead of ✓/×, `/` and `@` after Esc, the connectors health line refreshing, the page's grain past the first screen, web search retrying DuckDuckGo (kept as the only engine, as asked 2026-11-27; falling back to others is the person's call), `make start` rebuilding only when needed and `make run`. **Open from the same review:** the page "refreshing" while chatting. The one cause found, the "For your decision" section added and removed on Today for the open chat's own question, is gone with Today's redesign below; the person to confirm.

**2026-11-29, later the same day (all merged into `main`, browser suite 274 passed):**
- **Today is the brief only** (approved from a mockup made of the real app): no sentence under the greeting, no decision or matter lists; the counts link to Approvals and to Matters groups; Week only with developer options. Brief lines open their matter on a click (hand pointer); the menu keeps Done and Dismiss. Paper grain set to 0 in both themes.
- **Matters is its own page** (`/matters`, sidebar entry under Today with the open count), with two tabs, Matters and Approvals. See 4d for the list (a drum wheel, one menu of groups, marks) and the bar (Dismiss · position · Done · Keep all; Skip was tried and removed).
- **Approvals rule:** anything waiting for a yes that isn't inside a matter goes to the Approvals tab: agents' questions, action approvals, and suggestions with no matter (to-dos, reminders, folders, preferences). Suggestions inside a matter wait on the matter. The shield, Today's count and the tab count the same (`useWaitingCount`, `useMatterWork` in `ui/client/work.ts`). Notices moved to the top right.
- **Bug, fixed in general:** a hand-over that saved the brief was reported to Posty as "changed nothing" (about 25 agent tools had no entry in the permissions table). Every agent tool now has an action (`policy.action_of`, `policy.UNLISTED_ACTIONS`); `tests/test_tool_actions.py` fails on any tool without one. See `docs/TEAM_COMMS_AND_CITATIONS_PLAN.md` A17.
- **Hand-overs in chat:** one minimal row per task (where it is now, a mark per return), one line per event inside, details in the agent's own chat; the wake-up line in words; no "Closed" line. Order built by `ui/features/assistant/handoffHistory.ts`, tested in `tests/handoff.test.ts`. Same doc, A17.
- **Noted for later:** item 41 (new mail on a done or dismissed matter).

**Status, 2026-11-28, end of day (checked against the code and the merges on `main`):** phases 1 to 4 and 7 are built and merged, including today's questions card, triage card, preferences 1–5 (the old prompt files move into instructions on the next start), tool failures as their actual error (19 §6, as decided), the folder picker (28) and zipping through matters (4d). Items 10 and 15 are built as far as decided (the rest left for now by the person). **Left:** routines (1: the brief on its own path, Save as routine, approvals), the guide for agents (14, also for Posty to solve problems with its tools), 16 (real model, ask first), 30 (GitHub through `gh`), and checks only the person can do on the company machine or real account (9, 26, 29, double tap on the signed Windows build, the instructions after step 3's move). Then the Later list below.

**Phase 1. Daily use at work never breaks** (bugs and small fixes, no mockups)

| Item | What it is |
|---|---|
| **22. Long work never freezes the app** | The PST import stuck at zero, and the app couldn't quit or let Windows restart. First |
| **25. Archived mail leaves its folder** | Small, and seen every day |
| **26. Starts with Windows, catches up on everything** | Open at sign-in; everything that came while it was off is synced and judged |
| **3. Nothing internal on screen** | `#cite-1`, `[mail:123]` and bare keys shown as text |
| 35: exact dependency pins | Mechanical; nothing installed changes |
| 9. Mail stays connected overnight | Confirm on the company machine |
| **44. Double-tap Ctrl doesn't take typing on Windows** | The box shows a cursor but needs a click first. Still happens (2026-12-02). **Next** |
| **46. Quick ask chat scrolls and reads like the app's** | Can't scroll now; same chat, only smaller. **Next, with 44** |

**Phase 2. A sound tool base for the agents** (`docs/TOOLS_PLAN.md`, item 19; no mockups)

| Item | What it is |
|---|---|
| **39. PST tools for the agents** | `search_pst_files`, `import_pst`, `list_pst_imports` on the existing Find PST and import, found with `find_tools`. Small, so first |
| 19, step 1: every read in parts | **Built 2026-11-27.** Paging for every reading tool (takes in 2) |
| 19, §6: every result and failure in one shape | **Shared part built 2026-11-27**; tool by tool next. The cause and a next move, so the agent finds another way |
| **27. Web search and news search**, **28. Files**: `search_files`, and `run_app_command` | New tools that rename nothing. The folder picker in 28 waits for phase 3's mockups |
| 19, skills found when needed | **Built 2026-11-27.** Only the skills that fit a message are listed once many are installed |
| **29. A model for each agent, and Gemini through Gemini CLI** | Needs the CLI's headless options first (`gemini --help` from the work machine) |
| 19, renames and merges | **Built 2026-11-28:** search by meaning into `search_mail`/`search_documents` (`by`), the folder changes into `update_mail_folders` (`action`; merging keeps its own permission since it can't be undone), the install tools into `install` and `add_servers` (`create_plugin` stays: a description takes different arguments), and `create_routine` starts on time, mail or a check. Old names answer with the new ones. Checked on the real model before and after (see `CHANGELOG.md`) |

**Phase 3. One set of components, then the chat** (one mockup round for the whole phase)

| Item | What it is |
|---|---|
| **33. One defined set of components** | First, so every screen after it uses the same pieces. Right-click menus and the icon rule are part of it |
| **24. Queue messages while an agent works** | Like Claude |
| **36. A new answer shows until it's seen** | A dot and a count on any chat with something new, routines included |
| **37. `/` and `@` in the chat** | One list everything adds to |
| **31. Chat polish**, and the Q&A and triage cards (4d) | Full-screen header, the "reported" line, the two cards |
| **4d. Zip through matters** (moved here 2026-11-27) | Scroll through matters and keep or set aside each one's related items, with Undo. Mockup on the components canvas, board 7 |

**Phase 4. See what the app is doing** (one mockup round)

| Item | What it is |
|---|---|
| **23. One activity monitor for all work** | Sync, import, indexing, agent runs, routines, updates, in one place. Takes in 4e (the real-time update progress bar) and 4a |
| 35: usage meter and resource view | Model use by agent and routine, no limits by default; memory, CPU and a battery estimate |

**Phase 5. Agents and routines**

| Item | What it is |
|---|---|
| 15. One format: everything is a plugin | The loader is built; its remaining steps |
| 10. Who does what | Steps 1–3 built; the rest |
| 7. Personalization | `docs/PREFERENCES_PLAN.md` |
| 1. Routines, with 21 (when an email mentions me) and **32** (a routine that ran after it was turned off) | Approvals for routines stay open (item 1) |

**Phase 6. Integrations**

| Item | What it is |
|---|---|
| 18. Rename Add-ons to Integrations | Small; can move earlier |
| 45. Mail as a connector on Integrations | Later; removes the Connectors page. Mockup first |
| 11. Plugins | Remaining steps |
| 16. Installing a plugin shouldn't ask to write a file | Check on the real model (ask first), then steer if needed |
| **30. GitHub through `gh`, as the first plugin in the app's list** | Not built in; Slack, Linear and others later |

**Phase 7. The rest of the screens and mail** (mockups first)

| Item | What it is |
|---|---|
| 4b, 4f | Grouped by state, brief Done and Dismiss |
| 4c and 35's keyboard set | Double-tap to open Posty, and the obvious shortcuts |
| **38. Developer options** | Once it's decided what they hide |
| 8. Labels | |
| 6. Vectorize only mail the AI reads | Checks left |

**Decided 2026-11-27 (35):** ChatGPT's and Gemini CLI's sign-ins are used from NexusAI. Microsoft 365 mail isn't needed. Still from 35, before a wider release: restore and downgrade tested end to end, uninstall and data export, and licences.

**Later:**
- From 35: a security and privacy sheet, tests against hostile email, and a problem-report service (feedback and crashes, sent only with the person's OK).
- From 35, last: pull older mail from Outlook, since the server keeps only a month.
- 5. Learn from Littlebird (a personal-OS style app).
- 34. Study Living Brain's memory.
- 42. Connector tools found with find_tools once there are many.
- 14. The NexusAI guide (**built 2026-12-02**; real-model check left); 20. a "What's new" in the app.
- 12. Meeting prep from mail, once Routines (1) is built.
- Form filling from mail (`docs/FORM_FILLING_PLAN.md`).
- Reaching Posty outside the app: Telegram, WhatsApp, or Teams at work (`docs/AGENT_HARNESS_PLAN.md`).
- Name and identity (`docs/IDENTITY_PLAN.md`); rollout on company machines (`docs/WINDOWS_RELEASE_PLAN.md`).
- "To try" at the end: on the real account, when the model allowance allows.

---

## 1. Routines: one model for everything that runs by itself

**Built 2026-12-02/03 (`docs/SKILLS_AND_ROUTINES_PLAN.md`):** one routine row over every kind (time, mail, check) with a skill and its inputs, where the result goes, a check and what to avoid; proposals tried before they're kept; fresh chat per run, scoped tools, pre-approved, never deletes, may hand work to the team; checked results (Done, Nothing new, Needs you, Failed) with one notification per problem and a line on Today; routine and skill pages; versions. **Still on its own path:** the morning brief and Daily prep schedules (the Brief writer's), as described below; moving them is the next routines step, when the person says.

**Checked against the code 2026-11-28:** built since the note below: routines start on a time, an email (from, subject, words, mentions me, urgent only) or a check (`create_routine` `starts`), with a token limit each (`token_limit`); checks run without a model and alert once per failure (`checks.py`); every run is kept (`routines.runs`) and a failed one can be tried again; the Routines page shows each routine's last result, marked new until seen. **"Save as routine" is built** (2026-11-28, with item 37): `/routine` in the chat, "Make this a routine that runs by itself", or simply asking Posty. **Fixed 2026-11-29:** `/routine` told Posty to use `create_routine`, which is the Routines agent's tool, so the call was refused first; it now hands the chat to the Routines agent with what it did and when. **Left:** the brief still runs on its own path (`BRIEF_KIND` in `triggers.py`, its routine file names that row) rather than as an ordinary routine (low priority); approvals for routines (open on purpose, below). **Partly built 2026-11-26** on `plugins-loader`: the Routines agent (`@routines`) owns setting up routines and Posty hands that work over; the Schedules page is Routines, with the person's own first and the built-ins folded away; the sidebar number counts only routines that need a look; repeating reminders are their own thing (13). Not yet: starters on an email or a check, the run-history card with Resume and Run again, cost limits per routine, Save as routine, and the person's schedules running with Posty's prompt.

**What:** Schedules, the morning brief, monitors and jobs started by an email become one feature, "routines". A routine is: *something starts it → it does some steps → it tells someone.* Build that once; every kind of automation after it is a new starter, step or channel, not a new system.

**Why:** Noted 2026-11-17 as "monitoring schedules", widened 2026-11-25. Three asks turned out to be the same shape:
- Monitors: "check these MCP servers every hour; if a health check fails, email these addresses."
- The morning brief, which today is a special built-in kind of schedule with its own code path.
- Mail-triggered jobs: "when an email like this arrives, do this job." The example shared was Sharpy (getsharpy.com): it notices a repeated question ("what moved on Kite since Friday?" asked three mornings running), offers a routine ("Kite update, every weekday at 9:00, reads Linear and Slack, posts in #kite-health, saves about 40 minutes a week") with **Keep it / No thanks**, says "Nothing runs before you keep it", then shows each run as a card with its steps ticked.

Building each separately would give three schedulers, three histories and three settings pages.

**Today:**
- Schedules run a prompt on a clock: `modules/agent/scheduler.py` (the `schedules` table; cadences daily, weekdays, weekly, monthly, yearly, with an end date) and `modules/agent/triggers.py` (dispatches each run as an agent turn).
- The brief is a schedule with `kind = 'mail-brief'` (`BRIEF_KIND` in `scheduler.py`), inserted by `BUILT_IN_MIGRATION` as "Morning brief, daily 08:30". `triggers.py` gives it `mail_agent.brief_task` as its input. The daily-prep agent writes it with `update_brief`.
- Events that could start things already exist on the event bus (`mail.triaged`, `tasks.changed` and so on), but nothing lets the person attach a job to one.
- The Schedules page (`frontend/ui/features/agent/SchedulesScreen.tsx`) has templates to start from, such as "Deadlines this week".
- Monitors are planned in full in `docs/SCHEDULES_AND_MONITORS_PLAN.md` (checks without a model, conditions, an alert life cycle that doesn't flap, test before saving) and not built. Filling forms and sheets from mail is planned in `docs/FORM_FILLING_PLAN.md`.

**Approach:**
- **Owned by a new Routines agent** (proposed 2026-11-25, see item 10): it sets up, changes and removes every kind of routine, so routines and reminders never get mixed up. Repeating reminders (13) are fixed in the same iteration.
- **A routine is a condition and an action** (agreed 2026-11-25). The person says it in plain words, and Posty turns it into a routine they keep or not. The two shapes to build first:
  - **On an email:** "when I get an email like this, do this" (for example: a request for the weekly status → draft it from the matter; an invoice → file it and add a task).
  - **On a check:** "monitor this endpoint for me, and send an email to these people when X" (X: it's down, it's slow, a value crosses a line). The check runs without a model; only the action may use one.
- **Starters:** a time (as now); an event, such as an email matching a rule or a plain-words description, a task coming due, or a check failing; or by hand.
- **Steps:** an agent prompt; a check that needs no model (from the monitors plan); fill a form or sheet (from the form plan). Later: call a connector's tool.
- **Tells:** Today, a notification, an email to a list; later Telegram and WhatsApp (see the Posty harness work).
- **History per routine:** each run's result, failures in a row, and when it last alerted, so a broken check doesn't email every minute.
- **Default routines:** only the brief writer for now. It becomes an ordinary routine, on by default, instead of a built-in kind with special code. Everything else ("Deadlines this week", the monitor examples) is a template the person can start from, never on by default.
- **Offered, not imposed:** like Sharpy, Posty can notice a repeated ask and offer a routine. Nothing runs until the person keeps it.
- **From the landscape review (2026-11-25, `docs/reference/LANDSCAPE_2026-11-25.md`):** email as a starter is what Littlebird added in October and what Linear's Loops are built on, so make it a first starter, not a later one. Each run keeps a history with **Resume** and **Run again** for a failed run (Linear). A **cost limit** per routine and overall, since runs spend the model allowance (Linear). **Save as routine** from a chat that worked, so a repeated prompt becomes one named routine (Linear, Scape, Littlebird). A template idea, not on by default: **Who owes me what** (a weekly look at conversations waiting on others, with nudge drafts; Fyxer, Littlebird). Meeting prep is later (item 12).

**Low priority (the person, 2026-11-29): the brief as an ordinary routine.** Today the brief already is a routine file (`brief/nexusai/routines/every-morning.md`), a row in `schedules`, fired by the same scheduler, listed on the Routines page with its runs, Try again and last result. What's still special to it, by its kind `mail-brief` (`BRIEF_KIND`), and works as is:
- its own kind and migration (`scheduler.py`: `BUILT_IN_MIGRATION`, `BUILT_IN_KINDS`), so agents can't change or remove it;
- a new account gets its first brief at once instead of the next morning (`triggers.py`, `FIRST_BRIEF`);
- it waits until new mail is in and judged before it starts (`triggers.py`, `_mail_settled`);
- each morning starts with a fresh chat (`keep_messages = 0` when not set);
- its input is built in code (`mail_agent.brief_task`: the open conversations, tasks and reminders), and its chat is marked as having read mail (`untrusted`);
- its first run time is set by its own startup code (`scheduler.start_built_ins`).
The general way: each of these becomes a setting any routine can use in its routine file (wait for mail to be judged, start each run fresh, run once at setup, give it the open work), and the brief just sets them, so the scheduler has no brief-only branches. No screen change; tested with the fake model.

**Choosing the agent and the model for a routine (asked 2026-11-29, not offered today):** a routine the person makes runs as its own agent (`schedule-<id>` or a trigger's card), built on Posty's prompt and tools (`engine = "session"` in `cards.py`) with the "This routine" note and its own instructions; it can't hand work on (`may_assign_to` is empty), and the person can't pick which agent runs it. It has no model field either: it uses the model chosen in Settings (only a built-in agent's definition can name its own model, item 29). Built-ins are fixed: the brief to the brief writer, the hourly mail run to the Mail agent. If wanted: an "agent" and a "model" on a routine (the person's choice of agent limited by the jobs table, item 10), shown where the routine is made (a mockup first).

**How others manage routines (researched 2026-11-29, for later):** from the Claude Code docs on scheduled tasks (code.claude.com/docs/en/routines, /desktop-scheduled-tasks) and Linear's Loops (linear.app/now/introducing-loops, linear.app/docs/loops).
- **Who runs it:** neither lets you pick an agent. Claude Code runs every task as Claude Code (skills in the repo are used); every Linear loop runs on Linear Agent. So our routines running on Posty matches both, and neither has a routine hand work to other agents.
- **Model:** Claude Code picks a model (and effort) per task, used on every run; Linear offers only a reasoning level (Auto/Low/Medium/High). Supports a model choice per routine later (the note above).
- **Triggers:** Claude Code: schedule (hourly at most), an API call with a token, GitHub events with filters, Run now. Linear: schedule, events on issues, projects, cycles, releases and PRs, Slack messages, webhooks, Run now; email isn't a trigger (it only makes an issue, which may start a loop if an admin allows that source). We already start on email directly, which neither does.
- **Approvals:** neither asks once at setup. Claude Code runs in auto mode: a classifier allows or blocks each action, and the run waits for a person only on an "ask" rule or after repeated blocks; the saved prompt never counts as approval. Linear narrows what a loop may touch instead (only the item that started it, read or write code, web access) and can auto-approve MCP tools one by one. Input for our open question on approvals.
- **History and failures:** both keep a run list (Claude Code: Succeeded, Error, Cancelled, each opening as a session, with warnings and their fixes; Linear: what each run did, a "loop run failed" notification, and you can ask the agent about a run). Neither retries by itself. We have Try again and the last result marked new.
- **Limits:** Claude Code caps runs per hour per account and per task and counts them against the plan; Linear pauses loops when AI credits run out and has no per-loop cap. We have a token limit per routine, off by default.
- **Making one:** Claude Code from the web, the desktop app or `/schedule`; Linear from a chat ("make this a loop"), templates, or by hand, with templates an admin can save. Neither suggests a routine from habits.
- **The gap this leaves for us:** instructions the person gave Posty don't reach routines (they read only "Everyone"), though they run on Posty's prompt.

**Built-in routines don't count in the Routines number.** Noted 2026-11-25. The Routines button in the sidebar shows a number, and it counts the built-in routines too: `usePlannerCounts` in `frontend/ui/client/work.ts` counts every agent with a next run (`agents.filter((agent) => agent.next_run)`), so the Mail agent's hourly run and the morning brief are always in it. The person didn't make them and has nothing to do about them, so the number is never zero and means nothing. Count only routines the person made (their own schedules and triggers). Better still, make the number say something needs them, as the other sidebar numbers do (waiting chats, suggestions): a routine that failed, or a result not yet seen. Show nothing when all is well. Built-ins stay listed on the Routines page as now (`BuiltIn` in `SchedulesScreen.tsx`).

**Open questions:** how a mail starter is described (a fixed rule, a plain-words description judged by the mail agent, or both); whether a mail-started job runs inside the triage run or as its own run (its own run is safer and easier to see); how the brief's special parts (its sections, citations and Today card) fit a general routine without losing anything. For the Routines number: should it count the person's routines at all, or only ones that need a look (failed, or a result not yet seen)? Leaning: only ones that need a look.

**Approvals for routines (open, 2026-11-27):** a routine that runs with nobody there can't wait for a yes, yet mail and command actions ask by default. `docs/SCHEDULES_AND_MONITORS_PLAN.md` proposes approving a routine's actions once, when it's made. Left open on purpose: the person wants to find a better way to fit approvals in, and isn't sure everything should be allowable. Until then, an unattended run that needs a yes waits for it.

**Done when:** the brief writer is the only default routine and runs with no special-case code; "when an email like this arrives, do this" runs on a test mailbox when a matching email arrives; "monitor this endpoint and email these people when it's down" checks without a model and emails once per failure; one page lists every routine with its last result.

## 2. How agents read: paging and limits

**Folded into item 19 (2026-11-27):** planned in `docs/TOOLS_PLAN.md` §1, built as its first step. Kept here for the history.

**What:** Every tool that reads something long can return it in parts, and says exactly how to get the next part.

**Why:** Noted 2026-11-25, and raised again in that day's review list. In a real run the agent could only get part of a file, so it called the same tool nine times with the same arguments, getting the same first part each time. That wastes tokens, and with a weak model it never recovers.

**Today:**
- Every tool's output is cut at 20,000 characters (`max_tool_output_chars` in `kernel/defaults.toml`, applied in `_guarded` in `modules/agent/tools.py`). The model is told "[Cut off: N characters in all.]".
- `read_file` (schema `_Read`: just `path`) and `read_document` (schema `_ReadDocument`: just `key`) take no offset or page, so there's no way to ask for the rest.
- `read_thread` already does it right: it pages with `skip_newest` and its cut-off note says the exact value to pass next.

**Approach:**
- One shared way to page for every reading tool: an `offset` (or `page`) argument, and a cut-off note that gives the exact next call, such as "Showing characters 0–20,000 of 84,000. read_document with offset=20000 reads the next part."
- Apply it to `read_file`, `read_document`, `read_database` and anything else that can be cut off.
- A test that walks every tool that can be cut off and checks it can page.
- As a safety net: when a tool is called again with identical arguments in one run, answer "Same as before; use offset to read further" instead of repeating the output. Check first whether the existing repeated-refusal logic in `tools.py` (`_after_refusal`) can be extended to cover it.

**Open questions:** characters or lines for text files (lines read better for code, characters fit documents); whether documents should page by their own pages (`#p3`), which citations already use.

**Done when:** a 100,000-character document can be read to the end in a few calls in a scripted test, and no reading tool cuts output without saying how to continue.

## 3. Nothing internal on screen

**Chips, approval cards and Activity built 2026-12-22:** `sources.py` names what a tool acts on by its title, looked up as it's shown, or leaves only the action when there's none. `test_chat_names.py` runs every tool and finds no raw id.

**What:** The person never sees an internal key or bare id, anywhere. Everything is named by its title.

**Why:** Noted 2026-11-25. Raw keys like `m:12:2` and ids like "task 3" mean nothing to the person and make the app look broken. On 2026-11-24, answers were fixed: a key written bare becomes a citation or is dropped (`citations.RAW` in `modules/agent/citations.py`). Other places still show keys.

**Today**, still showing raw values:
- The thinking trace's chips (`frontend/ui/features/assistant/ThinkingTrace.tsx`, the `TOOL_SHOWN` table): `read_document` shows its `key` (`m:12:2`); `update_documents` and `delete_documents` show `keys`; `delete_tasks`, `delete_reminders`, `run_schedule`, `remove_schedules` and `remove_panels` show bare ids.
- Approval summaries, the text on approval cards and in Activity: "Read document m:12:2" (`read_document` in `tools.py`), "Read conversation 225" (`read_thread`), "Change tasks 3, 4" (`update_tasks` in `work_tools.py`), "Change reminders …".

- **Built 2026-11-27** (`fix-markers-shown-as-text`): one helper, `plainText` in `ui/client/plainText.ts`, drops citation links and source markers wherever an agent's text is shown as-is (task outcomes in `Handoff.tsx`, `TeamScreens.tsx`, `BackgroundScreens.tsx`, and copied answers). Still open below: evidence lists, trace chips and approval summaries, which need titles from the backend.
- **Added 2026-11-27:** `#cite-1` was seen in an agent's output. The chat turns `[1](#cite-1)` into a numbered chip (`Markdown.tsx`), but some places show the model's text plainly and turn nothing: a task's outcome in `Handoff.tsx`, `TeamScreens.tsx` and `BackgroundScreens.tsx`. There a written `[mail:123]` marker shows as is too. Which screen it was isn't known yet.

**Approach:**
- One clean-up for text shown plainly: citation links and markers become titles or go, in every place that doesn't render Markdown.
- One helper on the backend that names any object for the person, by its address (`kinds.py`) and with its title from the database: "Read “Q3 budget.xlsx”", "Change “Send the RCA” and “Book flights”". It's the same lookup citations already use (`sources.describe`).
- Approval summaries use it. The trace's chips show titles: either the backend adds a display name to each tool call, or the chip falls back to the tool's label alone.
- A test that no text shown to the person (summaries, chips, notifications, toasts) matches a raw key pattern.

**Open questions:** whether chips get titles from the backend (correct, costs a lookup) or simply drop ids (cheaper, shows less).

**Done when:** the key-pattern test passes over every tool's summary and chip.

## 4. Lists and pages

Shared behaviour first, so every list gets it. Then the page-by-page fixes.

### 4a. Waiting pages show they're working

**Linked to item 23 (2026-11-27):** the waiting line on a page and the activity monitor say the same thing in the same words.

**What:** Any page waiting on server work shows a spinner and a line on what it's doing.

**Why:** Noted 2026-11-25. Sort senders (`frontend/ui/features/mail/SortScreen.tsx`) can take a while to group a large mailbox, and the page looks frozen meanwhile.

**Approach:** one shared waiting state in `ui/primitives` (spinner, a line such as "Grouping 4,812 emails by sender…", progress when known), used by Sort first and then by every page that loads server work. If the work runs longer than a few seconds, say what it's doing.

**Done when:** Sort and every other slow page show the shared waiting state, and none shows a blank or frozen screen.

### 4b. Grouped by state, the same way everywhere

**What:** Lists of work are grouped the same way across the app. Matters: waiting on you, waiting on others, worth knowing, done. Tasks and reminders: suggested apart from kept, and dated apart from undated.

**Why:** Noted 2026-11-25.
- **Week** (`frontend/ui/features/today/matters/WeekTab.tsx`) puts every matter in one set of lanes, so done, waiting on you and waiting on others are mixed and the week can't be read at a glance.
- **Tasks** (`frontend/ui/features/planner/TasksScreen.tsx`) isn't clean: suggestions (proposed by the AI, waiting to be kept) sit among kept tasks, and tasks with a due date aren't apart from the rest, so the person can't see straight away what's dated. **Reminders** (`RemindersScreen.tsx`) has the same problem.

**Approach:** one grouping for the app, using the matter states in `contracts/agent.py` (`MatterState`) and the `proposed` flag on tasks and reminders. Week shows a group (or lane colour) per state with done last. Tasks shows "Suggested, waiting for you" first, then "Due" (by date), then "No date", with done folded at the bottom as now. Reminders the same.

**Done when:** Week, Tasks and Reminders show the same grouping and order, approved from a mockup.

**Built 2026-11-28** (approved): Week groups lanes by matter state with Done folded; Reminders puts suggestions first in their own group. Tasks already had Overdue, Today, This week, Later and No date, with suggestions on their own tab.

### 4c. Open Posty by double-tapping a key

**What:** Double-tapping **Ctrl** (Windows) or **Option** (Mac) opens Posty's quick ask from anywhere on the computer, the way Spotlight-style tools work.

**Why:** Noted 2026-11-25. The current chord, Control+Alt+Space, is awkward to press and easy to forget. A double tap is quick and memorable.

**Today:** `desktop/quick-ask.cjs` registers the chord with Electron's `globalShortcut` (default `shortcut: 'Control+Alt+Space'`, changeable in settings; a chord that's taken is refused). `globalShortcut` only accepts combinations with a main key, not a modifier on its own, so a double tap can't be done with it.

**Approach:**
- A system-wide key listener in the desktop app, from a native module such as `uiohook-napi`, that watches for the modifier pressed and released twice within about 300 ms with no other key in between.
- Keep the chord as a fallback and as a setting ("Open Posty with: double-tap Ctrl / Control+Alt+Space / off").
- macOS: listening to keys system-wide needs Accessibility permission. Onboarding must explain why and link to System Settings; without it, fall back to the chord quietly.
- Windows: works without permission, but antivirus can flag global key hooks, so check with the signed build.
- Ignore double taps that are part of typing or another shortcut (any other key in between cancels it).

**Open questions:** which native module builds cleanly in our Windows CI (`.github/workflows/windows-desktop.yml`) and signs with the app; whether Linux needs it.

**Done when:** a double tap opens quick ask on Windows and Mac in the built desktop app, typing never triggers it, and the chord still works.

**Built 2026-11-28 (in the app, approved):** the ? sheet listing every shortcut (`Shortcuts.tsx`, one list), ⌘/Ctrl+N for a new chat, and a Keyboard card in Settings › Preferences that opens the sheet. **Double tap built 2026-11-28:** `desktop/double-tap.cjs` with `uiohook-napi` 1.5.5 (N-API prebuilds for win32-x64/arm64, darwin, linux; loads in Electron 45), two taps under 350 ms, each under 250 ms, nothing else pressed; on a Mac only with Accessibility. A `doubleTap` quick-ask setting, on by default, beside the chord, which stays. Tests: `tests/double-tap.test.cjs`, and the wiring in `quick-ask.test.cjs`. **Left:** check it in the signed Windows build (antivirus can flag global key hooks) and on a Mac with Accessibility on.

### 4d. Page by page

- **Notifications: Clear all.** Noted 2026-11-24. The notification centre (`frontend/ui/shell/NotificationCenter.tsx`) only clears one notification at a time; the backend has `notifications.list` and `notifications.markRead`. Add a "Clear all" that clears every notification in one step, with undo. Done when one click empties the list and undo brings it back. **Built 2026-11-25** (`notifications.clear` and `notifications.restore`; cleared ones are kept but never listed; clears the chosen type when filtered).
- **Documents: calendar invites listed as documents.** Noted 2026-11-25. The Documents page shows every `.ics` invite that came with an email, because attachments of kind `calendar` count as documents (`EMAIL_KINDS = ("attachment", "calendar", "risky")` in `modules/documents/module.py`). Invites aren't documents the person keeps; they clutter the list. Leave `calendar` out of the Documents list, or show an invite under the meeting or email it came with. The agent's tools may still read them. Done when Documents shows no `.ics` files and the agent can still read an invite from its email. **Built 2026-11-25** (`LISTED_KINDS` in `modules/documents/module.py`; reading by key still finds invites).
- **Matters tab: zip through and decide.** Noted 2026-11-25, after the Sharpy cards. On a big screen we don't need cards; make the existing Matters tab (`frontend/ui/features/today/matters/MattersTab.tsx`) fast to go through. The list and the matter each scroll on their own; ↑↓ moves through matters and opens each one at once; a decision bar pinned at the top of the matter (it never scrolls away) shows one line of what Posty suggests, with **Keep (K)**, which keeps its suggestions as the person's work, and **Not for me (X)**, which declines them and marks the matter done. After either, the next matter opens, with Undo in a toast. A matter with no suggestions shows only Done and Next. It uses existing actions (accept and decline for suggestions, `matters.done`, undo). Sketched in chat on 2026-11-25; needs a visual mockup and approval before building. Open: should "Not for me" also offer "stop reading this sender"? The suggestion was no at first. **Built 2026-11-28** (board 7 approved by the person): `DecisionBar.tsx` pinned at the top of the open matter: "N suggestions from Posty", **Not for me (X)**, which declines them and marks the matter "nothing for me to do" (`matters.dismiss`), and **Keep all (K)**; either opens the next matter, with Undo in a toast that restores exactly what was there (suggestions come back as suggestions). With nothing to decide, **Next ↓**. ↑↓ move through the matters and open each at once (not while typing, or inside a list, menu or the timeline). The list says how many have something to decide. The keys are on the ? sheet. Fixed on the way: `tasks.save` and `reminders.save` ignored `proposed` when creating. Tests: `test_a_task_or_reminder_can_be_saved_back_as_a_suggestion`, e2e "matters can be zipped through". "Stop reading this sender" isn't offered, as first suggested. **Redesigned 2026-11-29** (each step from a mockup the person approved): Matters moved to its own page, `/matters` (`MattersScreen` in `MattersTab.tsx`), with tabs Matters and Approvals. The list is a drum (`ui/primitives/Wheel.tsx`): a mouse notch or a short trackpad swipe ticks one matter into the middle band and opens it, rows turn and fade around it, flat with reduced motion (`notchTo` tested in `tests/wheel.test.ts`). One menu picks All open (waiting on you, then on others, then worth knowing), a single group, or Done; empty groups aren't offered; `?show=you|others|fyi|done` in the address, which Today's counts use. Rows are marked "Posty suggests", "Only Posty's suggestion", New and Follow up; suggestions never move a matter between groups. The bar is at the bottom: Dismiss (X) · "3 of 13" · Done (D) · Keep all (K); after a decision, or the last suggestion accepted or declined, the next matter rolls in. The list and the matter each have one scroll (the timeline's own box was removed); the page doesn't scroll, and the matters end above the Ask Posty button. Draft reply and the follow-up nudge, which were on Today's matter cards, are on the matter. Skip was added and then removed: ↓ and the wheel already move on.
- **Q&A card.** Noted 2026-11-25, and raised again in that day's review list. When Posty asks something with `ask_user`, the chat shows a question card (`QuestionCard`, and `AnsweredQuestion` once answered, in `frontend/ui/features/assistant/Cards.tsx`; placed by `ChatView.tsx`). Improve it **while it's waiting**: the question first, clear options as buttons, a free answer box, one line on why it's asked, and it stays in view until answered. And **after it's answered**: fold to one line, the question and the answer chosen, which opens back up on a click. Needs a mockup. **Built 2026-11-28** from the approved "4d cards and preferences 4–5" board: `ask_user` takes `questions` (up to 5, each with a tab header, options, a line per option, pick one or any), stored on the channel message; one `QuestionCard` steps through them with tabs, Back/Next, Skip this one and Review, and sends one combined answer; one question is the same card without the steps. Preview at `/gallery/questions` (dev only). Checkboxes got an `xs` corner (the `sm` 8px made a 16px box a circle), and the card uses the primitive's `ChoiceMark`. Everything on the board is built.
- **Size bar beside folders: remove it.** Noted 2026-11-25. Each top-level folder in the sidebar has a small bar in front of its name showing its size against the biggest folder (`size: count / biggest` in `ui/shell/HomeNav.tsx`, drawn with `Progress` in `ui/shell/FolderLink.tsx`, added in `50dd905`). It adds clutter and tells the person nothing they need; the folder tree and its unread counts already say where things are. Remove the bar and the `size` prop, and check the row still lines up with and without unread counts. Done when no folder row shows a bar. **Built 2026-11-25.**
- **Triage card: show everything decided.** Noted 2026-11-25. When the Mail agent judges an email, the chat shows `TriageCard` (`frontend/ui/features/assistant/Cards.tsx`) with only the folder, an "Important" tag, the summary and the reason. `record_triage` (`_RecordTriage` in `modules/agent/tools.py`) records far more: status (waiting on you or others, fyi, resolved), next action, follow-up date, smart folders, notify, confidence and why it wants a review, deadlines, the matter, tasks, reminders, what's finished, a draft, what it learned, and a question for the person. Show all of it, laid out so the card still reads at a glance: a first line with the folder, status and importance; the summary and the reason; then labelled rows only for what's set (follow up on, deadlines, matter, suggested tasks and reminders, draft), and confidence when it's low. Use the same names the rest of the app uses (the matter states, "Waiting on you"). Needs a mockup. Also from the landscape review (Linear's triage): what the agent suggests stays visibly apart from what the person set, each suggestion shows its reason, and later the person can switch on "do this by itself" for one kind of suggestion at a time (for example filing newsletters), once they trust it; that switch is a preference (item 7). Done when every field `record_triage` can set appears on the card when it's set. **Built 2026-11-28** from the approved "4d cards and preferences 4–5" board: a first line with a status dot, what to do and by when (first deadline, else follow-up), folder or "Not filed", smart folders as `# name`, importance, and "Tells you now" when it notifies; summary and why; rows for deadline, follow up, the matter by its title, next step (`suggested_action`), key facts and what's finished; suggestions under "Suggested · nothing done until you keep it" with ✓ Kept. A grouped learning run (`groups`) shows as one line, "Learned from N sender groups in your past mail · See what it learned", instead of an empty card. Preview at `/gallery/triage` (dev only). **Not built:** Linear-style "do this by itself" per kind of suggestion (a preference, item 7).

### 4e. Installing an update shows in the status bar

**Part of item 23 (2026-11-27):** updating is one more kind of work the activity monitor shows. Asked again 2026-11-27: a progress bar that moves in real time, fed by the updater's events as they come (no polling), from download through install and the first start.

**What:** While a new version downloads, installs and starts for the first time, the app says so: a progress bar where the progress is known, and at least a line in the status bar at the top ("Installing version 0.9.3…") where it isn't.

**Why:** Noted 2026-11-25. Installing a new version is silent. Nothing appears in the status bar at the top, so the person can't tell whether the app is updating, stuck or broken. The same happens when a new version first starts: it may back up the whole Home (about 2 GB on the real account) before the database upgrade, and the app shows nothing meanwhile.

**Today:**
- The desktop app downloads and installs with `electron-updater` in `desktop/main.cjs`. `updateState` holds `state` (checking, available, downloading, error…) and `percent`. Progress shows only in the taskbar or Dock icon (`window.setProgressBar`) and in the app menu's update item ("Downloading update: 42%"). After the download, `installBeside` installs next to the running version, then `markReady`.
- The page reads that state through `window.nexusDesktop` (`frontend/ui/client/desktop.ts`, query `nexus:status`). Only Settings › About & Updates shows it (`frontend/ui/features/settings/DesktopUpdates.tsx`).
- The status bar at the top is `frontend/ui/shell/ActivityIsland.tsx`. It shows running agent work, or "Nothing running" (`activity.idle`), and knows nothing about updates.
- On the first start of a new version, the backend backs up the Home when database migrations are pending (`backups.create(home, "upgrade", …)` in `backend/src/nexusai/api/app.py`), then runs them. Requests can fail meanwhile. While testing on 2026-11-25, the health check answered "Internal Server Error" for a few seconds.
- The desktop's start-up window (`desktop/loading.html`) shows a line per stage (`startupStage(…)`), but nothing for the backup or the upgrade.

**Raised again 2026-11-25:** updating is "very silent"; the person can't see what's happening. Show progress, and a time left wherever it can be worked out.

**Approach:** one "app update" state that the status bar shows like any other running work: downloading with a percentage, installing, ready to restart (with a Restart button), and on the next start "Backing up and upgrading your data…". Use a progress bar where a percentage is known (the download; the backup if it can report one). The start-up window gets the same lines for the backup and the upgrade. In the browser version, where there's no installer, only the start-up part applies.
- **Time left:** `electron-updater`'s `download-progress` event already gives `transferred`, `total` and `bytesPerSecond`, so the download shows "42% · about 2 min left" (smoothed, so it doesn't jump). The backup can do the same if it reports bytes copied against the Home's size. Steps with no measure (installing, the database upgrade) show a moving bar and how long they've taken so far, never a frozen screen.
- **Every step has a line:** checking, downloading, installing beside the running version, ready to restart, backing up, upgrading data, starting. If a step fails, the line says so with Try again, instead of going quiet.

**Open questions:** can the backup report progress (bytes copied out of the total), or only a line? Should "ready to restart" ask once, or wait in the status bar until the person chooses?

**Done when:** from clicking Update to the new version's first screen, the person can always see what the app is doing, with a percentage and time left for the download and, if possible, the backup. Checked with a real update from one version to the next, on a Home large enough that the backup takes noticeable time. Approved from a mockup first.

### 4f. Brief lines: Done and Dismiss on each

**What:** Each line in the brief on Today gets **Done** and **Dismiss**, which change its matter directly. The line then says what happened, instead of "updated 10:42".

**Why:** Noted 2026-11-25. The brief is now a list of changes, one line per matter, so it's the natural place to act on each one. Today the person goes elsewhere to act, and when they do (for example, dismissing "waiting on you" on a conversation), the brief only marks the line "updated 10:42", which doesn't say what changed or that it was their own doing.

**Today:**
- Brief lines are drawn in `BriefSections` (`frontend/ui/features/today/TodayScreen.tsx`): the line's text, plus a mark from `today.brief.added` or `today.brief.updated` ("updated {when}"). No actions.
- `briefs.follow` (`modules/agent/briefs.py`) keeps the brief in step with each matter without a model. A matter that's done leaves the brief (and shows under Done since yesterday). Any other change rewrites the line and marks it `updated`, whatever the change was and whoever made it.
- Matters can be closed and reopened (`matters.done`, `matters.reopen` in `modules/agent/module.py`). There's no "dismiss" for a matter: dismissing "waiting on you" changes the conversation's status (`thread.setStatus`), and the matter's state follows from its conversations (`matters.row`).

**Approach:**
- On each line, **Done** (`matters.done`) and **Dismiss**, with Undo in a toast (`matters.reopen` or the status put back).
- Agree what Dismiss means first: "nothing for me to do here" (the matter's conversations to fyi, so it leaves Priority and the brief's waiting lines) or "not interested in this matter" (done, without counting it as finished work).
- The mark says what happened and who did it: "Done by you 10:42", "Dismissed 10:42", "They replied 10:42", "New mail 10:42". `briefs.follow` is told what changed by whatever called it (the person's action, a new email, the agent), rather than always writing `updated`.
- A line the person closed fades out after Undo has passed, rather than jumping away.
- Shares its actions with the Matters tab's decision bar (4d), so there's one way to close a matter everywhere.

**Built 2026-11-28** (approved): ✓ Done (`matters.done`) and × "Nothing for me to do" (`matters.dismiss`: the matter's waiting-on-you mail to fyi; `matters.undismiss` undoes it) on each line, shown on hover; `briefs.follow` is told what the person did and keeps the line with "Done by you · time" or "Nothing for you to do · time" and Undo, which restores the line exactly; the line leaves the brief 10 s later. `done_since` now counts a matter once and not when reopened. **Changed 2026-11-29:** ✓ and × on each line became the matter's own menu (right-click, or ⋯ on hover), and a click on a line opens its matter. What the brief holds and how decisions change it are unchanged: the Brief writer writes about eight lines each morning (lead, new, still open when urgent or overdue); during the day `briefs.follow` rewrites a line when its matter changes, adds a matter newly waiting on the person and due within 2 days, and marks a line done or dismissed for 10 s with Undo before it moves under Done since yesterday.

- Later, from the landscape review (Littlebird): reply to the brief in Posty ("push that to Friday", "done with Kite"), using the same actions.

**Open questions:** what Dismiss means (above); whether lines also need "Snooze until tomorrow".

**Done when:** Done and Dismiss on a brief line change the matter, Undo puts it back, and every mark on a line says what changed. Approved from a mockup first.

## 5. Learn from Littlebird

**What:** Study the Littlebird app (installed on this Mac) for ideas we can reuse. Research only; nothing is copied, and anything adopted goes through our own plan.

**Why:** Noted 2026-11-25. Two things it seemed to do well:
- **Mentions in onboarding:** it handles "who you are, and the names people call you" casually and quickly. Compare with our Reach step in Sort (one list of the person's and their teams' names, defaults full, first and @-name; built 2026-11-24).
- **How its agent is built:** how it structures tools, skills and prompts, and how it decides which tools the model is shown at each step. Ours: `modules/agent/tools.py` (tool sets per agent, `LEAD_SHOWN`, `find_tools` for the rest), `skills.py`, `prompts/`.

**Approach:** use Littlebird for a session and write down how onboarding asks about names, how tools and skills are presented, and how much prompt it sends (where that's visible). Write a short note in `docs/reference/` comparing it with ours, with what's worth taking.

**Done when:** the note exists, and any idea worth taking has its own item here.

## 6. Vectorize only mail the AI reads

**What:** The semantic index (search by meaning) embeds only email that reaches the Mail agent, not newsletters, tool notices and other mail kept from the AI.

**Why:** Noted 2026-11-21. It embedded every email before the rules sorted anything, which wasted time and put mail the person keeps from the AI into what the AI can find.

**Today:** done in part on 2026-11-21. Setup sorts right after mail is connected, and the index takes no mail until sorting is done or skipped. After that it leaves out folders the AI doesn't read (`KEPT_MAIL` in `modules/semantic/module.py`).

**Left to check:** mail the header rules keep from the AI that isn't in such a folder, and Homes set up before sorting existed, which still have everything indexed (they may need a one-time clean-up of the index).

**Done when:** nothing kept from the AI, by folder or by rule, is in the index, on a new Home and on an old one.

**Done 2026-11-28 (branch `index-kept-mail`):** the index now uses the mail store's one test for what the AI never sees (`hidden_from_ai`): folders in Kept from the AI, plus Automated and Calendar, which it used to miss, unless a reply there named the person. Old Homes clean up on their own: the index tidies once when it first goes idle, not only after new mail. Test: `test_mail_the_ai_never_sees_is_never_found_by_meaning`.

## 7. Preferences: one tool, the fewest places

**What:** Everything the person wants from Posty, the Mail agent and the Brief agent is saved by one tool (`save_preference`), called wherever they say it (chat, the brief, the first meeting, Settings), into one place for instructions (the `preferences` table). Each agent reads its instructions as one section and is told they come before its own prompt and every default.

**Why:** Noted 2026-11-25. Today nine places shape what the agents do, written by four tools (`save_personal_prompt`, `propose_preference`, `remember`, the Prompts tab), and only the Brief agent is told the person's wishes outrank its defaults. The same wish can land in memory, a brief comment, a preference or a prompt file depending on where it was said.

**Today, approach, open questions and steps:** written out in full in `docs/PREFERENCES_PLAN.md`.

**Step 3 built 2026-11-28** (the move; see the plan). **Steps 4 and 5 built 2026-11-28** (the "Saved · Undo" line in chat, and Settings › Your agents), from the approved board; see the plan. **Next: step 3, the move** of the personal prompt files and per-agent files into rows, which has to be checked on the real account. **Steps 1 and 2 built 2026-11-28** (`preferences-step1`, `one-preference-tool`; the person agreed to mail being judged again for step 2). Step 3, the move of the personal prompt files, changes what mail decisions are versioned by again, so it waits for the go-ahead and a check on the real account.

**Done when:** as in that plan, section 9: one row per instruction wherever it was said, one "Your instructions" section per agent ranked above its defaults, and no other place storing instructions. Checked on the real Gmail account.

## 8. Labels from what the person wants

**What:** The person can say how they want mail labelled ("label anything about the Kite launch *Kite*", "anything with an invoice *Finance*"), and the Mail agent labels each email that way as it judges it. A label is a tag: an email can have several, and labelling doesn't move it out of its folder.

**Why:** Noted 2026-11-25. Folders decide where mail lives and whether the AI reads it. People also want to mark mail across folders by project, client or kind, the way Gmail labels work, without moving it.

**Today:**
- Each conversation has one folder (`threads.category`) and can also show in extra ones (`threads.extra_categories`). The Mail agent picks those with `category` and `smart_folders` in `record_triage` (`modules/agent/tools.py`; "at most one existing smart folder").
- Gmail's own labels come from the server and are shown read-only under More › Labels (decision D2 in `docs/FOLDERS_PLAN.md`). NexusAI doesn't set Gmail labels; `imap.py` only removes them when moving.

**Approach:**
- Decide first whether labels are a new thing or what smart folders become. Smart folders already let one conversation show in several places; a label could be a smart folder that's shown as a tag on the row as well as a place in the sidebar. That would avoid a second, overlapping feature.
- Labels belong to the Mail agent, not to preferences (item 7 is personalization). The person's label rules ("label X when …") are kept with the labels themselves, said in chat or on the label, and the Mail agent applies them while judging mail.
- Labels show as small tags on mail rows and in the conversation, and can be filtered by.
- Ask whether labels should go back to Gmail (as real Gmail labels) or stay in NexusAI.

**Open questions:** labels as their own thing or as smart folders shown as tags (leaning: the latter); writing to Gmail labels or not; whether the agent may suggest new labels or only use the person's.

**Done when:** a label described in chat is applied by the next triage run on a test mailbox, shows as a tag, and can be filtered by. Approved from a mockup first.

**Built 2026-11-28** (approved, as smart folders shown as tags): each row shows the smart folders it's also in as `# name` tags beside its folder chip. A label is made by asking for a smart folder in chat (it already exists, with its description), and filtering is opening that folder. **Left:** the Mail agent picks at most one smart folder per email (`record_triage`); letting it set several is a change to how mail is judged, to check on the real model first.

## 9. Mail stays connected overnight (bug)

**What:** Mail must reconnect by itself after a night, without asking for the password again, unless the password is really wrong.

**Why:** Noted 2026-11-25. A person on the company (POP3) setup has to type the password every morning or mail doesn't connect.

**Today:**
- The password is saved once, in a local secrets file that survives restarts (`LocalStore` in `kernel/secrets.py`, falling back to what's in the OS keychain), and read by `accounts.get_password`. Nothing clears it overnight, so it's probably not being forgotten.
- **The likely cause:** when the server refuses a sign-in, mail sync stops for good. `_run` in `modules/mail/sync.py` catches `SignInFailed`, sets the state to "failed" ("The mail server refused the username or password.") and returns, with no retry. Only saving the password again starts sync again, which is what the person ends up doing each morning.
- For POP3, almost any `-ERR` reply to the password counts as a wrong password (the login in `Pop3Session`, `modules/mail/pop3.py`). Only replies containing `IN-USE`, `SYS/TEMP` or `LOCK` (`BUSY_REPLIES`) are treated as "busy, try later". Company servers often refuse for a while for other reasons: a nightly restart or maintenance, the directory server being unreachable after the laptop wakes on a different network, or another mail program holding the mailbox, with wording our list doesn't catch. IMAP has the same shape (`SignInFailed` from `imap.py`).

**Built 2026-11-25 (branch `mail-sign-in-retry`):** a password that has signed in before is no longer given up on at the first refusal. Sync tries again after 5, 10 and 20 minutes, saying "The mail server refused the sign-in. Trying again…", and asks for the password only after 4 refusals in a row (about 35 minutes), or at once for a password just typed. Waits between these tries aren't cut short by local work, so they can't spend tries faster. The server's exact reply is logged (`mail_sign_in_refused`) and shown in Status when it does ask. Tests: `test_a_saved_password_refused_one_morning_is_tried_again_without_asking`, `test_a_password_refused_every_time_is_asked_for_after_a_few_tries`. **Still open:** confirm on the company machine for a week; retry at once on wake or network change; the open questions below.

**First step (still useful):** confirm the cause. On the company machine, read the backend log for the morning's `mail_sync` state change and the server's exact `-ERR` text, and check when it happens (on wake, at a fixed time, after the laptop was off the company network).

**Approach (once confirmed):**
- A refused sign-in is not final at once. Keep the password, back off and retry (as `ConnectionFailed` does now), and say "The server refused sign-in; trying again" instead of asking for the password.
- Ask for the password only when the refusal is clearly about the password (an `[AUTH]` response code, or the same refusal several times in a row over a set time, such as 3 tries over 30 minutes), or as soon as the person changes it.
- Retry at once when the computer wakes or the network changes, rather than waiting for the next timer.
- Add the server's exact reply to the status the person sees and to the log, so the next problem like this can be read from Status.
- Tests with the fake POP3 and IMAP servers: a temporary refusal, then success, reconnects with no password asked; a real wrong password still asks.

**Open questions:** how many refusals over how long before asking (three over 30 minutes is a starting point); whether a locked account (too many tries) needs its own message so retries don't lock it further.

**Done when:** on the company machine, mail reconnects by itself every morning for a week with no password asked, and a wrong password still asks at once.

## 10. Who does what: one owner for each job

**Checked against the code 2026-11-28:** owners plan steps 1, 2 and 4 are built (jobs table, Organizer folded into Posty, one file per agent with "Yours alone / Not yours" and generated hand-overs). **Decided 2026-11-28 (the person): keep the tools as they are for now** (owners plan step 3: the Mail agent keeps drafting and suggesting in chat, the Brief writer keeps `draft_reply`, agents the person makes keep every tool). Left: step 5 (who made it, a screen) and step 6 (try on the real account). **Steps 1–3 built 2026-11-26** on `plugins-loader`: `jobs.py` names the owned jobs (triage and suggestions for the Mail agent, the brief for the Brief writer) and every refusal names the owner; the Organizer is folded into Posty, which keeps tasks and reminders in its own run; its chats and team tasks moved to Posty by migration. Not yet: the Mail agent losing drafting and suggestions in chat (open question 2–3), and agents the person makes losing specialists' tools (with Routines).

**Plan:** `docs/AGENT_OWNERS_PLAN.md` (2026-11-25), written with personalization (7) in mind. **Reorganised the same day:** small jobs that need few instructions go to Posty directly; only jobs needing their own instructions, running without the person, or reading untrusted mail at scale get a specialist. The Organizer folds into Posty. The table and questions below are the first draft; the plan supersedes them.

**What:** Write down which agent owns each kind of work (tasks and reminders, judging mail, drafts, the brief, matters, folders and rules, routines, preferences), and make the tools match: the owner makes and changes it, others read it, suggest it, or hand the work to the owner. Then every agent's prompt says the same split.

**Why:** Noted 2026-11-25. Asked first as "reminders with Posty only?", then widened: setting and managing reminders is the Organizer's job today, and responsibilities need planning properly across agents, not reminder by reminder. Today the split has grown one tool at a time and has gaps and overlaps (below), so it's unclear who made something, a weak model can pick the wrong path, and two agents can make the same thing.

**Today** (tool sets in `modules/agent/tools.py`, prompts in `modules/agent/prompts/`):

| Agent | Card / prompt | What it can do now |
|---|---|---|
| **Posty** (lead, `session`) | `session.md` | Every tool, except those withheld as the Organizer's (`withheld_for`: `ORGANIZER_ONLY`) and those only the Mail or Brief agent may use. Hands work out with `team_assign`. Shown first: `LEAD_SHOWN`. |
| **Mail agent** (`mail`) | `mail.md` | Judging an email: `TRIAGE_TOOLS`, ending with `record_triage`, which also suggests tasks, reminders, deadlines, a draft and a matter. Otherwise (chat, team tasks): `MAIL_AGENT_TOOLS`: reads, drafts, `propose_task`, `propose_reminder`, `propose_preference`, `notify_person`; `update_mail` only on a team task. |
| **Brief agent** (`daily-prep`) | `daily-prep.md` | `BRIEF_TOOLS`: reads and searches, writes the brief (`update_brief`), lists tasks and reminders, and can `draft_reply`. |
| **Organizer** (`organizer`) | `organizer.md` | `ORGANIZER_TOOLS`: creates, changes and deletes tasks and reminders, reads mail to link and date them. |
| **First meeting** (`interview`) | `interview.md` | `INTERVIEW_TOOLS`: asks, saves personal prompts, applies what was learned from mail. |
| **Agents the person makes** (cards, `modules/agent/cards.py`) | their card | **Every tool** (`allowed_for` returns `None` for any other agent), including making and deleting tasks and reminders. |

Gaps and overlaps found:
- **Suggesting tasks and reminders:** `propose_task` and `propose_reminder` are in `ORGANIZER_ONLY` (withheld from Posty as the Organizer's), but the Organizer doesn't have them. Only the Mail agent can use them, and it can also suggest the same through `record_triage`'s `tasks` and `reminders`. Two paths in one agent, none in the owner.
- **Agents the person makes** can do everything Posty can't, including the Organizer's work, since nothing is withheld from them.
- **Drafts:** Posty, the Mail agent and the Brief agent can all draft replies.
- **Preferences:** `propose_preference` (Posty, Mail agent), `save_personal_prompt` (first meeting), `remember` (everyone). Being brought into one tool by item 7.
- **Matters:** joined by code (`matters.link`) and by the Mail agent (`matter` in `record_triage`); closed by the person. No agent owns closing or merging.
- **Folders, rules, routines:** only Posty (`create_categories`, rules, `create_schedule`), through "every tool"; no prompt says it owns them.

**Approach:**
- **One rule:** each kind of thing has one owner that makes, changes and removes it. Others may read it; agents that see it in mail may **suggest** it (saved as a suggestion for the person to keep); anything else goes to the owner with `team_assign`.
- **A proposed split** to agree on:

| Job | Owner | Others |
|---|---|---|
| Talking with the person, routing work | Posty | — |
| Judging mail: folder, status, importance, matter, follow-up | Mail agent | Posty changes it only when the person asks, through `update_mail` |
| Tasks and reminders: make, change, complete, remove | Organizer | Mail agent suggests (only through `record_triage`); Posty and others hand over |
| Drafts and replies | Mail agent | Posty asks it; the Brief agent links to mail instead of drafting |
| The brief | Brief agent | — |
| Matters: close, merge, split | the person, through Posty | Mail agent joins mail to them |
| Folders and rules | Posty | — |
| Routines: set up, change, pause, remove (on a time, on an email, on a check) | **Routines agent** (new, proposed 2026-11-25) | Posty and others hand over; the Brief agent runs the brief routine but doesn't set routines up |
| Preferences | one tool (item 7), whoever hears it | — |
| Agents the person makes | only what their card lists | never the owners' tools unless the card says so |

- **Make the tools match:** one owner list in `tools.py` (a table from job to owning agent) that `allowed_for` and `withheld_for` both read, so a tool can't be "owned" by an agent that doesn't have it. Remove the Mail agent's separate `propose_task` and `propose_reminder` if `record_triage` covers it. Give person-made agents a default set, not every tool.
- **Make the prompts match:** each prompt gets a short "Yours / Not yours" section from the same table, and the team roster (`team_roster`) shows each agent's jobs so handing over goes to the right one.
- **Every item says who made it:** tasks, reminders, drafts and folders show their maker ("Suggested by the Mail agent from Priya's email").
- A test that walks the table: each job's tools are allowed for its owner, withheld from the rest, and named in the owner's prompt.

**Open questions:**
- **A separate Routines agent** (the person's proposal, 2026-11-25): one agent that sets up every kind of routine, so the difference is clear: "remind me" goes to Posty, "do this when…" or "every hour, check…" goes to the Routines agent. Its card, prompt and tools (`create_schedule` and the routine tools from item 1) are made in the same iteration as Routines.
- Should reminders stay separate from tasks, or become a task with a "remind me" time, so the Organizer keeps one list?
- Should the Mail agent still suggest tasks and reminders while judging mail, or only mark deadlines and leave making them to the Organizer?
- Drafting: only the Mail agent, or Posty too when the person is talking to it?
- What a person-made agent gets by default.

**Done when:** the table is agreed, `tools.py` reads it for every agent, each prompt says what's its own, the walking test passes, and on the real account asking Posty for a reminder, a task from an email, and a draft each goes to its owner.

## 11. Plugins: skills and their tools as one install

Added 2026-11-25. Plan: `docs/PLUGINS_PLAN.md`.

**Why:** skills and connectors are added in two places today, and nothing links a skill to the MCP server it needs. Claude Code, Codex, VS Code/Copilot (Agent Plugins 1.0) and Gemini CLI all bundle them now as a plugin: a folder with `plugin.json`, `skills/` and an MCP file.

**Plan in short:** read the portable layout and Claude's and Codex's, so their plugins install unchanged. Use skills and remote MCP servers; show the rest as "not used here". One review, one hash, one switch, one remove. Secrets asked on install and kept in `secret_store`. A plugin's tools only appear once its skill is loaded, to keep a weak model's tool list short.

**Headers on MCP servers (first step, on its own):** some servers need an `X-API-Key`, a tenant id or a gateway header, but a connector today takes only a bearer token (`connectors/client.py`). Add a list of headers to each connector: names in the database, every value a secret in `secret_store`, never shown again or given to the agent; the MCP client's own headers can't be overridden; a change lists the tools again. Plugins reuse it, filling `${user_config.KEY}` on install. The Connectors form gets "Add header" rows (mockup first). Done when a server that needs an `X-API-Key` header can be added, tested and used, and its value is in neither the database nor any response. See `docs/PLUGINS_PLAN.md`.

**First plugin to prove:** a company tool (an issue tracker or wiki over MCP), since mail at work keeps pointing to tickets and pages (landscape review).

**Steps:** headers on MCP servers → read a plugin → install and remove through Posty (mockup for the card) → settings and secrets → tools come with the skill → Agents page list (mockup) → later OAuth, catalogs, local servers.

**Done when:** one Claude Code plugin from a GitHub URL gives Posty its skill and tools after one review, turning it off removes both, a change at the source turns it off until approved, and removing it leaves nothing behind.

## 12. Meeting prep from mail

Added 2026-11-25 from the landscape review (`docs/reference/LANDSCAPE_2026-11-25.md`). **Later:** after Routines (1). Plan only.

**What:** before a meeting, a short prep: who's coming and how the person knows them, the matter it's about, what's still open, what each side promised, and the last few emails. After it, a nudge to note decisions and follow-ups. No recording and no screen reading: only what's already in NexusAI.

**Why:** days at a company are meetings, and Littlebird and Fyxer both lead with meeting prep. NexusAI already holds what prep needs: invites arrive as `.ics` attachments, and matters know the conversations, people and open items.

**Today:**
- `.ics` invites come in as attachments (and show in Documents, which 4d removes). Nothing reads them into a meeting with a time and attendees.
- Matters link conversations, tasks and people (`matters.link`); the brief already writes per-matter lines without a model (`briefs.follow`).

**Approach:**
- Read each `.ics` invite into a meeting: time, title, attendees, and the conversation it came in.
- Link the meeting to its matter by its conversation, then by attendees and title.
- A Routines template (item 1), not on by default: "Prep before each meeting", run a set time before it starts; the result is a card in Today and a line in the brief.
- Who owns it is part of item 10 (likely the agent that writes the brief).

**Open questions:** how long before a meeting; whether updates and cancellations to an invite move or drop the prep; whether to read a calendar later (Google Calendar, the company calendar) or stay with invites in mail.

**Done when:** an invite in a test mailbox gets a prep card before its time, linked to the right matter, with open items and the last emails. Approved from a mockup first.

## 13. Repeating reminders, and reminders vs schedules (bug)

**Built 2026-11-26** on `plugins-loader`: reminders repeat every N minutes (`interval`), on chosen days, between two times, until a date; the tool takes `hourly` or `every 2 hours` too; a missed firing isn't repeated; a schedule whose instructions only remind is turned to `create_reminders`; Posty's prompt says "remind me" is always a reminder; the Reminders page shows the rule in words and keeps it when a reminder is edited. Tests: `tests/test_reminder_rules.py`. To try on the real model: the drink-water request, said to Posty in those words (ask first).

**When:** decided 2026-11-25: built together with Routines (1) and who does what (10), in one iteration, since the fix is the reminder/routine split plus the prompts. Not a separate quick fix.

**What:** "Set an hourly reminder to drink water from 10am to 8pm, Monday to Friday" can't be set today, and the agent mixes up reminders and schedules while trying. A reminder must be able to repeat like that, and the agent must always pick a reminder for "remind me".

**Why:** Noted 2026-11-25 on the person's own request.

**Today:**
- A reminder repeats only `none`, `day`, `week`, `month` or `year` (`Repeat` in `contracts/planner.py`, `REPEATS` in `modules/planner/module.py`). No hourly, no chosen weekdays, no "between 10:00 and 20:00".
- A schedule can run `hour` or `weekdays` (`every` in `modules/agent/scheduler.py`), but not both together, and not within a window. And a schedule runs an agent with a prompt; it isn't a reminder.
- So neither tool can say what was asked. The model tries one, gets refused, tries the other, and ends up with a schedule that wakes an agent every hour to "remind" (spending the model allowance) or with nothing.

**Approach:**
- **One rule:** a reminder only tells the person something at a time, with no model, and is Posty's (the Organizer folds into Posty, `docs/AGENT_OWNERS_PLAN.md`). A routine (item 1) makes an agent do work, and belongs to the new Routines agent. "Remind me" is always a reminder. Written into the owner table (item 10), the tool descriptions and the prompts.
- **Reminders repeat richly:** every N minutes or hours, on chosen weekdays, between a start and end time, with an optional end date. "Hourly, 10:00–20:00, Mon–Fri" is one reminder that fires 11 times a day. Daily, weekly, monthly and yearly stay as they are.
- **Firing:** each time it goes off is a notification; one that wasn't seen isn't repeated, and the next time is worked out from the rule, as `next_due` does now.
- **Guard:** a schedule whose prompt is only "remind me to …" is refused with a message pointing to the reminder tool, so a weak model can't take the wrong path.
- **On screen:** the reminder shows its rule in words ("Every hour, 10:00–20:00, Mon–Fri"), and can be paused or stopped as one. Any form change needs a mockup.

**Done when:** the drink-water request, said to Posty in those words, makes one reminder (no schedule) that fires hourly 10:00–20:00 on weekdays and not at weekends, with no model run per firing; and a "remind me" asked as a schedule is turned to a reminder. Fake-model tests; a real-model check only after asking.

## 14. The NexusAI guide: docs the agents can search

Added 2026-11-26.

**What:** a set of short pages, like Claude Code's docs, that say what NexusAI is and how it works: the foundations (local-first, nothing leaves without a yes, undo), the concepts (matters, folders and Priority, the brief, agents and jobs, skills, connectors, plugins, routines, instructions and memory), how to do things ("make a routine", "add a connector", "why was this marked important"), and how the app is built (modules, events, the plugin format). Posty and the other agents search it to answer "how do I…", "why did you…" and "what can you do", instead of guessing.

**Why:** today an agent explaining the app answers from its prompt, which is either too long or out of date. Claude Code answers questions about itself the same way: a docs site and a guide agent that reads it.

**Asked again 2026-11-28 (the person):** "create docs of how the app works, so Posty can look into them if needed to solve a problem with the tools it's given." So the guide is also for problem solving: when a tool fails or Posty doesn't know how to do something in the app, it looks up how that part works (what each tool does, its limits, which setting governs it, what to try instead) and works it out with the tools it has. Pages per area of tools and settings, not only concepts.

**Approach:**
- Pages in `docs/guide/*.md`, one topic each, with frontmatter `title` and `description` (the same two-step shape as skills). Written for end users first; a "How it's built" section for the agents and for people extending it with plugins.
- Shipped as the skill `nexusai-guide` in the built-in `nexusai` plugin (`docs/PLUGIN_FORMAT_PLAN.md`): its `SKILL.md` lists the pages by title and description, and pages come with `read_skill_file`. Searched with the same local search the documents use, so it costs no model call to find the right page.
- Kept true by a test: every agent, skill, job, routine trigger and setting named in the code has a page or a line on one, and every page's names exist in the code.
- The plans in `docs/*_PLAN.md` stay for us; the guide says only what's built.

**Done when:** asked "how do I make a routine?", "what does the Mail agent do?" or "why is this in Priority?", Posty loads the guide, cites the page, and answers right, on the fake model in tests; and on the real model after asking.

**Built 2026-12-02** (branch `nexusai-guide`), simpler than the approach above: the pages live inside the skill, not in `docs/guide/`, so there's one copy and it ships with the app. `builtin_plugins/nexusai/skills/nexusai-guide/`: `SKILL.md` says how to use it and lists 15 pages (basics, mail folders, sorting and rules, mail accounts, search, Today and matters, tasks/reminders/routines, agents, instructions and memory, integrations, permissions and safety, chat, settings, every tool, when something fails). Posty and the Routines agent always see it in their skill list (`skills.GUIDE` in `ALWAYS_LISTED`), since a failed tool rarely shares words with the message. Pages are read with `read_skill_file`, which now fills agents' names from their cards in every skill file, as `load_skill` did for `SKILL.md`. No search index: the list of 15 pages is enough to pick from. Kept true by `tests/test_guide.py`: every agent tool has a line in `pages/tools.md`, and every tool, argument, app command and `Settings › …` section a page names exists, so a rename without its line fails. **Left:** the real-model check (ask first); pages for Panels and Documents in more depth if Posty is found guessing there.

## 15. One format: everything is a plugin

Added 2026-11-26. Plan: `docs/PLUGIN_FORMAT_PLAN.md`. **Checked against the code 2026-11-28:** steps 1–4, 6 and 7 are built (the loader and five built-in plugins, jobs, "Yours alone / Not yours" and generated hand-overs, personalization, installing plugins, routines as files). Left: the cap on descriptions in a prompt (step 3); a plugin's `agents/` aren't installed and a plugin you make holds skills and servers only (step 5: **left as it is for now**, the person, 2026-11-28); the company layer (step 8), with the Windows rollout.

**What:** agents, skills, connectors and routines are files in Anthropic's Claude Code plugin format, with Anthropic's file and field names (`agents/<name>.md`, `skills/<name>/SKILL.md`, `.mcp.json`, `plugin.json`, `name`, `description`, `tools`, `skills`, `mcpServers`, …); what only NexusAI has sits under `nexusai`. The agents, skills and routines that ship with the app are plugins too (`nexusai`, `mail`, `brief`, `routines`, `meetings`). The person's own things are a plugin, `yours`, kept in the encrypted database. A company layer sits on top.

**Why:** the person, 2026-11-26: one file per agent in Markdown with frontmatter, skills the same, plugins that can be installed, all in the same form, the only difference being which ones ship with the app; use the names Anthropic uses; and build it once. Items 10, 7, 11 and 1 each touch these shapes, so the format comes first.

**Steps:** see the plan's §13. Step 1, the loader with no change in behaviour, before item 10.

## 16. Installing a plugin shouldn't ask to write a file

Added 2026-11-26. **What:** asked to install a plugin or add an MCP server from instructions, Posty asked for permission to write a file every time. **Likely cause:** before `add_mcp_server` took pasted settings (built 2026-11-26), Posty's only way to add a server from instructions was to write them to a file with `write_file` (which always asks) and install that with `propose_plugin`. **Approach:** check on the real model that "add this MCP server" with an address or pasted settings goes straight to `add_mcp_server` (one approval, no file); if it still writes a file, steer it in the tool descriptions and Posty's prompt ("never write a file to install a plugin or add a server"), and add a test where the fake model is given settings and must not call `write_file`. **Done when:** adding a server or a plugin from an address, a folder or pasted settings asks once, for the connection, and never to write a file.

## 17. Fewer approvals (items 20 and 23 of the 2026-11-26 corp run)

**Built 2026-11-26** (see `CHANGELOG.md`): undoable changes to the person's own data no longer ask after reading mail (`UNDOABLE_AFTER_READING` in `policy.py`), and MCP tools from servers the person added run without asking (`CONNECTOR_DEFAULT = "allow"`). The person confirmed 2026-11-27 that this is what they meant. Routines' approvals are still open (item 1).

Added 2026-11-26. **Found:** most clutter comes from the untrusted-content rule (`policy.decide`): once a chat has read any mail, document or outside-tool result, every data change asks, and at work almost every chat reads mail. Installs also take three steps (fetch, skill review, server add). **Proposed:** ask only for what can't be undone or reaches outside (send and forward, permanent delete, commands, files outside Home, outside tools that change things); undoable changes to the person's own data stop asking even after reading mail, and show "Done · Undo" in chat instead; a link or settings in the person's own message need no fetch approval; MCP tools ask by default per server, tools marked `readOnlyHint` don't; Settings › Permissions grouped into about eight switches. **Open:** the person to confirm loosening the untrusted rule for undoable changes, and the reading of item 20.


**One approval flow for skills and plugins (asked 2026-11-29, built):** a skill or plugin an agent adds that needs the person's yes (they didn't ask for it, or something in it is worth checking) now asks in the chat with the same approval card as every other approval: "Add skill <name>" or "Install plugin <name>", why it asks and what's worth checking, and the SKILL.md or the plugin's skills and servers in View details. Approve turns it on, Decline leaves nothing behind; nothing is saved before the answer. It used to wait on the Agent channel page under Skills, with only a sentence in the chat. Adding a skill on the Skills page is unchanged. Fixed on the way: when one tool asked twice (fetching, then the plugin it found), the agent framework replayed the first answer at the second ask, so the second didn't really wait; `_ask` now reads the saved decision after each pause. Tests: `test_a_skill_from_chat_asks_with_the_same_approval_card`, and the plugin-from-a-folder test checks nothing is installed while the second card waits.
## 18. One Add-ons page: plugins, MCP servers and skills (items 21 and the plugin page)

**Built 2026-11-26.** **Renamed 2026-11-28** (branch `integrations-rename`). Was left (2026-11-27): rename it **Integrations**: "Add-ons" isn't a common or clear name. Rename the page, the sidebar entry and every string in `ui/strings/en.json`; the agents' prompts and tool descriptions say Integrations too.

Added 2026-11-26. Connectors and the Skills tab become one page with Plugins, Servers and Skills, each item's source, state, switch, contents and Remove, and one box that takes a link, a folder path or pasted MCP settings and installs it as one step with one card. Also the person's own plugin: create skills, agents, routines and servers from chat into it, export it as a folder or zip to share. Mockup first.

## 19. Tool review: merge overlaps, page every read

Added 2026-11-26. Plan: `docs/TOOLS_PLAN.md`; its §4 (2026-11-27) has the naming rules and one tool per job, and §5 the full list before and after (88 tools today, 86 after with six new; create and update stay apart). §6 (2026-11-27): every result in one shape, and every failure with its cause and a next move, so the agent can find another way. First proposal, 63 tools to about 40: one `install`/`uninstall`/`list_installed` for skills, plugins and servers; one `manage_categories`; search by words or meaning as a parameter, not a separate tool; routine tools including checks and mail conditions; `remember`/`forget`. Every reading tool says "showing 1–20 of N" and takes a page or part (`search_mail`, `list_mail`, `read_document`, `read_file`, `list_documents` have none today). Folds in item 2. Skills found when needed: no skill list up front, `find_tools` finds skills too, and local search offers the top two or three for each message.

## 20. Changelog

Added 2026-11-26. **2026-11-27:** `CHANGELOG.md` is kept up to date with each merge. Showing it in the app comes later. `CHANGELOG.md` updated with each merge, a "What's new" note after an update, and the NexusAI guide (item 14) reads it so agents know what changed.

## 21. A routine when an email mentions me

Added 2026-11-26. A fourth mail condition for routines, "mentions me", using the person's names from the Reach step (full, first, @-name), with no model. **Built** (commit `1d815a7`, "A routine on mail can be for mail that mentions me"; `match_me` in `triggers.py`, `TriggerForm.tsx`, `test_routine_starters.py`).

## 22. Long work never freezes the app (bug)

Added 2026-11-27. **Built 2026-11-27** on `fix-stuck-long-work`: the reader's error output goes to a file, so it can't stop the reader (a test floods it; it hung on the old code); the import reports opening, counting (with a running count) and reading, and the first batch is 20; a silence timeout (`pst_stall_seconds`, 120) marks it not moving, with Try again (`pst.restart`); quitting asks once and can stop the work (`prepare-exit?stop_work=1`), and Windows ending the session stops it without asking, also no longer hiding to the tray. **Still open:** try it on the company machine with the real archive that stuck; the new end-to-end test (`e2e/mail.spec.ts`) needs a run where ports 4000 and 4100 are free; the upload's per-piece timeout.

**What:** No job that gets stuck (a PST import, an upload, an agent run, a sync) can freeze the app or stop it from quitting, restarting, updating or letting Windows restart.

**Why:** On 2026-11-27 the person used Find PST, chose a found archive, and its import sat with no movement in the progress bar. After that the app couldn't restart or shut down.

**Today:**
- Find PST (`modules/mail/pst_search.py`) only lists files. Choosing one calls `pst.add`, which imports it from where it is, without copying (`modules/mail/module.py`). The import runs `pst_worker.py` in its own process (`PstRunner` in `modules/mail/pst.py`).
- **A likely hang:** the worker's stderr is a pipe nobody reads until it ends (`subprocess.PIPE` in `PstRunner._run_one`). If the PST reader writes warnings, the pipe fills (only a few KB on Windows), the worker blocks, stdout stops, and the import stays `running` for ever.
- **A long silence before any movement:** the worker first counts every message (`count_messages`) and only then sends them; the bar moves only after each batch of 200 (`BATCH`). A large archive, or one in OneDrive that isn't downloaded yet, shows nothing for a long time. An archive that Outlook has open may also be locked.
- **Why quitting is blocked:** the desktop asks the backend to prepare to exit, and it refuses while any `agent_sessions` or `pst_imports` row is `running` or `queued` (`busy` in `api/desktop.py`). The desktop then says "NexusAI is still working…" and stays open (`shutdown` in `desktop/main.cjs`). A stuck import never stops being `running`, so the app can never quit. Windows' own restart goes through the same path (`before-quit`).
- The upload path (`pst_upload.py`, `uploadPst` in `ui/client/documents.ts`) is a separate way in. A 40 MB file went up through the proxy in 8 MB pieces in about 20 ms each on 2026-11-27 (test instance). It has no timeout per piece, so a hung piece would also show no movement.

**Approach:**
- Read the worker's stderr as it comes (or into a file), so it can't block. A test with a fake worker that writes a lot to stderr.
- Say what it's doing before the first batch: "Opening the archive…", "Counting messages…", then progress. Smaller first batches so the bar moves early.
- A stalled job is noticed: no progress for a set time marks it "Not moving", with the reason when known (file locked by Outlook, file still in OneDrive) and Retry or Stop.
- **Quitting always works.** If work is running, ask once "Stop and quit?"; then pause imports (they resume from their saved position) and park agent runs so they resume. Windows restart and shutdown never wait on the app.
- The upload gets a timeout per piece and the same "Not moving" state.
- **What a PST import does (answered 2026-11-27):** each email goes through the person's rules (`rule_engine` in `_store_batch`); no AI reads them; they're marked read and filed as Archive; the archive's own folders are kept apart (`pst:<id>:<folder>`), not merged into the folder tree; mail already here is skipped by `Message-ID` and the rest joins its threads. When the import finishes, the Sort page is prepared only if Sort was never done; otherwise grouped learning runs on past mail (`consider_learning` in `triggers.py`).

**Open questions:** whether to read the stuck machine's log first (the day's file in `NexusAI/system/logs/`, and where the PST is kept); whether the archive's folders should join the folder tree.

**Done when:** a worker that hangs, floods stderr or reads a locked file never freezes the bar silently or blocks quitting; quitting with an import running pauses it and it resumes on next start; Windows restarts with the app open. Tests for each, and tried on the company machine.

## 23. One activity monitor for all work

Added 2026-11-27. Takes in 4e and links to 4a.

**What:** Every kind of work the app does shows in one place: syncing mail, importing a PST, indexing, agents running, routines, downloading and installing an update, backing up. Each with what it's doing, progress where known, and a way to pause or stop it.

**Why:** The person wants all activity in one monitor. Today the current indicator, left of search, isn't good enough. A "dynamic island" style was thought of, but where to put it wasn't settled.

**Today:** the status area at the top is `ui/shell/ActivityIsland.tsx`. It shows running agent work or "Nothing running", and knows nothing about imports or updates. The Background view (`features/agent/BackgroundScreens.tsx`) lists sync, imports, indexing and agent runs.

**Approach:** one "work" list from the backend (each job's kind, state, line and progress, from events, never polled) that the top of the app and the Background view both read. At the top, a compact pill that grows while something runs and shows the one thing that matters most, opening the full list on a click. Two placements in the mockup to choose from.

**Open questions:** where it sits (top bar centre, or beside search); what shows when several things run at once.

**Built 2026-11-28** from the approved mockup: the island in the top bar centre reads `jobs.list` (already one list from the backend, refreshed by events) and shows the first job with its count and bar, or "+N more"; the panel lists every job with its icon, state, count, bar and percent, Pause/Resume for a PST import, Stop for a chat or the PST search, and new answers under "Done recently" (item 36). A `pause` icon was added to every icon set. **Built 2026-11-28 (approved)**, "Item 23 · The dynamic island, every state": quiet, one running, several (rotating), just finished (6 s), needs you, something broke, and a hover peek, with the order and motion rules: broken (health problem, Fix), needs you (a pending approval, Review), just finished (an answer that arrives while the app is open, 6 s), several jobs taking turns every 4 s, and a hover peek of the top three. **Left:** the mockup's "App" group (an update downloaded, ready on restart) waits for the desktop's update state to reach the app; backups aren't a job yet; Pause for sync and indexing needs commands of their own.

**Done when:** every kind of work above shows there while it runs, and the update steps from 4e show with progress. Approved from a mockup first.

## 24. Queue messages while an agent works

**Built 2026-11-28 (branch `chat-queue`):** typing while the agent works queues the message in the chat (`session_queue`, survives a reload); the waiting messages show above the box, each editable in place or removable, and go together as one message, in order, when the run ends. A plain Stop keeps them waiting; Send now stops the run and sends them. Open question settled: together, as one turn, like Claude.

Added 2026-11-27.

**What:** Like Claude's chat: while Posty or any agent is working, the person can keep typing and sending. Each message waits in line, shown under the input, can be edited or removed, and is sent when the agent is free.

**Why:** Today a message to a busy chat is refused: "This session is still working. Wait for it, or stop it." (`session.busy` in `modules/agent/runtime.py`).

**Approach:** the queue belongs to the session on the backend, so it survives a reload and runs in order through `SessionRuntime.dispatch`. A queued message can be sent now (stopping the current work), edited or removed. Mockup first, following Claude's look.

**Open questions:** whether queued messages run one at a time or are sent together as one turn when the agent is free.

**Done when:** three messages sent while an agent works run in order after it, survive a reload, and can be edited or removed while waiting.

## 25. Archived mail leaves its folder

Added 2026-11-27. **Built 2026-11-27** on `fix-archived-leaves-folder`: a folder lists inbox mail only (`app/(app)/mail/category/[name]/layout.tsx` uses `inbox`, not `all`), and folder counts count the same (`category_rows`). Test: `test_archived_mail_leaves_its_folder_and_archive_and_search_still_find_it`. Follows from it: mail that only exists as archived, such as PST imports and Gmail mail already archived when it came down, is in Archive and search but no longer in folders. **Still open:** a "Show archived" in a folder, if it's missed; check on the real Gmail account.

**What:** Archiving takes a conversation out of its folder. Archive and search still find it.

**Why:** The person archived mail and it stayed where it was.

**Today:** Inbox and Priority leave archived mail out, but a folder opens with `folder="all"` (`app/(app)/mail/category/[name]/layout.tsx`), and "all" is `in_inbox = 1 OR in_archive = 1` (`FOLDER_FILTERS` in `modules/mail/store.py`). So archived mail stays in its folder, like a Gmail label.

**Approach:** folders show only what's in the inbox; archived mail is in Archive and in search. Folder counts follow.

**Open questions:** whether a folder should offer "Show archived" too.

**Done when:** an archived conversation leaves its folder at once and is found in Archive and search. Checked on the real Gmail account; nothing is deleted on the server.

## 26. Starts with Windows, catches up on everything

Added 2026-11-27. **Decided 2026-11-27:** starts at sign-in by default (can be turned off); after time off, the rules run first and then each email is judged on its own, no grouping. **Catch-up built 2026-11-27** on `catch-up-judges-each-email`: the bulk threshold is gone from sync (`bulk_mail_threshold`, `mail.bulkArrived` and its grouped-learning handler removed); test `test_mail_that_came_while_the_app_was_off_is_each_judged_after_the_rules`. Grouped learning still runs after the first download and after a PST import. **Open at startup built 2026-11-27** on `open-at-startup`: `desktop/startup.cjs` registers the launcher (never a version folder) with `--at-startup`, on by default, a saved off kept; opened that way the window starts minimized on the taskbar; the switch is in Settings › Home folder ("This computer", desktop only). Tests: `desktop/tests/startup.test.cjs`. **Still open:** try it on the company Windows machine (a real restart), and macOS's login item behaviour.

**What:** The desktop app can start when the person signs in to Windows. After a restart or shutdown, it brings down and judges everything that arrived while it was off, not just the last few.

**Today:** no start-at-sign-in setting (no `setLoginItemSettings` in `desktop/main.cjs`). Sync already fetches everything after the last email it saw (`_fetch_new` in `modules/mail/sync.py`). More than 50 at once (`bulk_mail_threshold`) go to grouped learning instead of one judgement each, which may be why it looked like only the last few were handled. A Windows restart also hits the quit block in item 22.

**Approach:** a "Start with Windows" setting (on by default on company machines?); check on the real account what happens to mail that came while it was off, and make sure every new email gets its judgement, even after a long time away.

**Open questions:** on by default or not; whether a large catch-up should be judged one by one or grouped.

**Done when:** after a night off, the app starts by itself at sign-in, and every email from the night is in and judged.

## 27. Web search and news search

Added 2026-11-27.

**Built 2026-11-27** (`web-search`): `modules/agent/web.py` is the one door, through the `ddgs` package with DuckDuckGo set as its engine (it would otherwise mix in others); the company proxy from `HTTPS_PROXY`. Tools `web_search`, `news_search` (`since`: day, week, month) and `web_fetch` (reads a page in parts), all marked untrusted and found with `find_tools`. `web_fetch` opens only pages this chat's searches found or a link in the person's own message, since a link in mail could carry data out in its address. Failures name their cause (DuckDuckGo slowing us down is "limit"). Tests: `tests/test_web_tools.py`, with DuckDuckGo faked. **Still open:** check from the company network that DuckDuckGo answers (and through its proxy).

**What:** Two tools, `web_search` and `news_search`, named for what they do, with DuckDuckGo behind them.

**Today:** there's no web search tool.

**Approach:** one search door with DuckDuckGo as its first provider, so another can be added later. Results count as untrusted, like email (`marks_untrusted`). Short results with title, address and date, paged like other reading tools (item 2). A page fetch tool, if needed, goes through the same door.

**Open questions:** whether the company network allows DuckDuckGo; whether a proxy setting is needed.

**Done when:** Posty answers a question about something recent with cited web or news results, on the fake model in tests.

## 28. Files: pick folders in one click

Added 2026-11-27.

**`search_files` built 2026-11-27** (`search-files`): by name or by text inside, under one folder (the Home's documents folder when none is given), with the same folder rules as `read_file`; never enters NexusAI's system folder; skips `.git`, `node_modules` and the like, files over 2 MB and binary files; stops after 10 seconds or 20,000 files and says it was partly done; paged. `modules/agent/file_search.py`, tests `tests/test_search_files.py`. **Still open:** the one-click folder picker with read or read-and-write per folder (mockup first), and "open in editor".

**What:** The person chooses which folders the agents can use with the system's folder picker, each as "read" or "read and write", or gives full access with one switch. The file tools are complete enough to work in those folders.

**Why:** Asked as "a filesystem MCP and a Notepad++ MCP". The built-in file tools are the better route: an MCP server's tools run without asking (item 17), so a filesystem server would get past the folder rules.

**Today:** Settings › Permissions has a "full computer" switch and a box where a folder path is typed (`AgentSettings.tsx`); `policy.py` checks every path (Home, scratch, added folders). Tools: `list_folder`, `read_file`, `write_file`, `edit_file`, `move_file`, `delete_file`. No search.

**Approach:** a folder picker (the desktop's own dialog); each added folder shows read or read and write; a `search_files` tool (by name and by text); "open in editor" as a small tool if it's wanted (Notepad++ or the system default).

**Done when:** a folder added in one click can be searched and read, written only when set to, and the path rules hold.

**Folder picker built 2026-11-28** (`folder-picker`; the person said to build it without a mockup, to the theme): Settings › Permissions › Folders outside Home. In the desktop app, Add folder opens the system's folder dialog (`nexus:pick-folder`, `pickFolder` on the bridge); in a browser the path is typed. Each folder is Read or Read and write (`Permissions.writable_folders`). `policy.decide` refuses a write to a read-only folder, even one allowed for the session, and allows it in a read-and-write one (a session that read mail still asks). Tests: the permission table and `test_a_read_only_folder_stays_read_only_even_when_writes_were_allowed_for_the_session`. Before, an added folder could be read and a write asked. **Left:** "open in editor", only if wanted.

## 29. A model for each agent

Added 2026-11-27.

**What:** An agent's definition can name its model. Agents that don't read mail can use a stronger model; the Mail agent stays on the one it's tuned for.

**Why:** The person has ChatGPT and Claude through the company, and Gemini through Gemini Code Assist with the company's sign-in (it gives a code to paste).

**Today:** one active model for everything (`active_settings` in `modules/models/module.py`); the agent definitions (`builtin_plugins/*/agents/*.md`) have no model field.

**Approach:** `model` in the agent's frontmatter, as Claude Code's agent files have it, falling back to the active model. All model calls still go through the one door (`gateway.py`). Add Gemini Code Assist as a provider with its sign-in (open the page, paste the code), and Claude next to ChatGPT.

**Gemini Code Assist, checked 2026-11-27:**
- **How the sign-in works:** the person signs in at Google with the company SSO, Google shows a one-time code, they paste it into the app, and the app swaps it for a token it keeps and refreshes (a standard OAuth sign-in for installed apps, the manual-code form). Then the app calls the model with that token. Gemini CLI's exact client, scopes and endpoint weren't read (GitHub was down); read `packages/core/src/code_assist/` in the Gemini CLI repo before building.
- **It's being retired.** Google's sunset page (docs.cloud.google.com/gemini/docs/codeassist/sunset): no new Standard or Enterprise subscriptions since October 9, 2026; annual ones renew until January 31, 2027; Gemini Enterprise keeps the entitlement until March 31, 2027; Google moves coding help to Antigravity. Login with Google for the individual tiers stopped on June 18, 2026.
- **The endpoint isn't a public API for other apps.** Reusing Gemini CLI's sign-in from NexusAI has the same terms question as the ChatGPT sign-in (item 35).
- **Three ways, in order of preference:**
  1. **Vertex AI** with the company's Google Cloud project: the documented way for apps. Sign-in with `gcloud auth application-default login` (the company SSO), or a key from IT. Ask IT whether there's a project and a model allowance for it.
  2. **Run the installed Gemini CLI as the model**, without a prompt screen (headless). The CLI keeps its own sign-in; NexusAI never holds Google's token. Written tool calls are already read by `providers.py` (`ReplyReader`). Slower per call, and it ends when Code Assist does.
  3. **Gemini CLI's sign-in inside NexusAI:** only if the terms allow it, and short-lived for the same reason.

**A model per agent, built 2026-11-27** (`skills-on-demand` branch): an agent file's top-level `model` (Anthropic's field; `inherit` or nothing means the model chosen in Settings) is used when the chat names none, and a chat's own choice still comes first (`cards.model_of`, `runtime.py`). For now the name must be one the provider in Settings offers; another provider per agent comes with the Gemini CLI provider. Test: `tests/test_agent_models.py`.

**Decided 2026-11-27: Code Assist through the installed Gemini CLI (way 2).** No Vertex AI. The person signs in to Gemini CLI themselves (company SSO, paste the code); NexusAI runs the CLI and never holds Google's token.

**Build plan:**
- **A `GeminiCliProvider`** in `modules/agent/providers.py`, behind the one door (`gateway.py`), so masking, logging, pacing and usage stay as they are. It implements `stream(request)`: the request becomes one prompt as for a server without tool calling (`_chat_messages` with `native_tools=False`), sent on stdin to the CLI run headless with streamed output, and the reply goes through `ReplyReader`, which already reads written tool calls.
- **The CLI's own tools stay off.** It runs in an empty scratch folder with its file, shell and web tools disabled and nothing auto-approved, so it only ever writes text; all actions go through NexusAI's tools and approvals.
- **Stateless calls:** each call sends the run's context as NexusAI builds it (`context.py`), so nothing depends on the CLI's own chat history.
- **Setup in Settings › Models:** "Gemini (Code Assist, through Gemini CLI)". The app finds the `gemini` command, checks it's signed in with a tiny test call, and if not, says how: run `gemini` once and sign in. Pick the model from the ones the CLI offers. Mockup for the settings change.
- **Errors as causes** (`docs/TOOLS_PLAN.md` §6): CLI not installed, not signed in or sign-in expired, quota reached, timed out, unreadable reply. Each says what to do.
- **With item 29's per-agent models,** agents that don't read mail can be set to Gemini while the Mail agent stays on its model.
- **Tests** with a fake `gemini` script (signed in, signed out, slow, quota, a written tool call). Then on the work machine with the real CLI.

**Gemini CLI provider built 2026-11-27, untried on the real CLI** (`modules/agent/gemini_cli.py`): from the CLI's headless documentation (geminicli.com). Runs `gemini --output-format json -e none -p <one line> [-m <model>]` with the whole prompt on stdin, in `scratch/gemini-cli` with a `.gemini/settings.json` that excludes all the CLI's own tools; reads `response` and `stats`, and written tool calls with `ReplyReader`. Chosen by model name `gemini-cli` or `gemini-cli/<model>` (an agent's `model`, or a chat's), before the Settings provider is asked. `NEXUSAI_GEMINI_CLI` is the command, `NEXUSAI_GEMINI_PROJECT` becomes `GOOGLE_CLOUD_PROJECT`. Failures: not installed, not signed in, quota, turn limit (53), input error (42), unreadable answer. Tests with a fake CLI: `tests/test_gemini_cli.py`. **To check on the work machine:** that `-p` plus stdin is taken as one prompt; the JSON field names; that the excluded tools stay off; where the CLI says it isn't signed in; and a choice of Gemini in Settings › Models (mockup first).

**Before building:** read Gemini CLI's headless options and output format (`gemini -p`, its JSON or streamed output, how to turn tools off) from its repo or `gemini --help` on the work machine, since they weren't readable on 2026-11-27. Code Assist for Gemini Enterprise ends March 31, 2027; plan to move when the company does.

**Claude through Claude Code, and Settings › Models as one list, built 2026-12-05** (`model-providers` branch). The person has Claude through Claude Code with the company SSO (asked 2026-12-05), so Claude works like Gemini CLI: `modules/agent/claude_cli.py` runs `claude -p --output-format json` with `--tools ""`, `--strict-mcp-config`, `--setting-sources ""` (no hooks), `--disable-slash-commands`, `--no-session-persistence`, in `scratch/claude-cli`, the prompt on stdin. Not `--bare`: it skips Keychain reads, which holds the SSO sign-in. Flags and the signed-out answer checked against Claude Code 2.1 here; a signed-in answer still to try on the work machine. `claude auth status --json` says whether it's signed in without a model call. Chosen by `claude-cli`, `claude-cli/<model>` or Anthropic's short names (`opus`, `sonnet`, `haiku`, `fable`).
- **One router** (`gateway.route`): `gemini-cli…`, `claude-cli…`/short names, `chatgpt/<m>` and `litellm/<m>` go to that provider whatever the default; a plain name goes to the default. The gateway uses the agent's model when the chat names none, so the Mail agent and summaries follow it too.
- **Settings › Models (design A, `output/models-mockup/`):** each provider a row with its state (`models.providers`), Make default (`models.default.save`; a CLI can be the default), and "Which model each one uses": the default and each agent (`agent.setModel`, kept in `agent_models`, apart from name overrides). Gemini has Check (one small request), since its sign-in can't be read otherwise. A ChatGPT model the plan no longer offers shows as "(no longer offered)" instead of a blank picker.
- **Tests:** `tests/test_claude_cli.py` with `tests/fake_claude.py`; the browser suite runs on the fake `claude` and `gemini` (`playwright.config.ts`).
- **Sign in from Settings, built 2026-12-05** (`modules/agent/cli_sign_in.py`, `models.cli.*`): Sign in on Claude's row runs `claude auth login --sso`, which with no terminal prints the link, opens the browser and ends by itself (tried here for real); a code it may ask for is pasted in the row. Gemini CLI has no sign-in command, so Sign in sends one small request, which signs in when needed (its browser route, from `oauth2.ts`); Gemini gets no standard input, or it waits for it. Its code-pasting route needs a real terminal, so a failure offers Open Terminal. Agents can't sign in: a signed-out CLI's error points to Settings › Models, and the guide has Posty give that link.
- **Claude tried for real, 2026-12-05:** Sign in (`claude auth login --sso`) and a signed-in answer both work on the person's Mac.
- **To check on the work machine:** Gemini's Sign in with the company account (whether non-interactive mode asks for consent first); for Claude, the usage-limit wording and that no company-managed settings override `--setting-sources`. Gemini CLI's list in Settings (2.5 Pro and Flash) is from its docs.

**Open questions:** which agents use Gemini or Claude by default; whether CLI calls are fast enough for chat (each call starts the CLI), or suit background agents better.

**Done when:** an agent with a model set uses it, the rest use the active model, and Gemini Code Assist can be signed in to and used.

## 30. Company GitHub through the `gh` CLI

Added 2026-11-27. **Not built in (2026-11-27):** offered as a plugin the person installs from a list in the app, like Slack and Linear in other apps. The list starts with GitHub and grows later; nothing in it is on by default.

**What:** A plugin for the company GitHub that uses the `gh` CLI, which the person signs in to themselves.

**Why:** The company GitHub gives no API access, but `gh` may work.

**Approach:** first check what `gh` can do against the company server (issues, pull requests, search, reading files). Then a small built-in connector that runs a fixed set of `gh` commands as tools, with no free shell. Reading tools run without asking; anything that writes asks.

**Done when:** Posty can find and read a pull request or issue on the company GitHub through the connector.

**How to build it (noted 2026-11-28):** as a small local MCP server that ships with the app and runs a fixed list of `gh` commands (search, list and view issues and pull requests, read a file), installed from the Integrations list like any server. Built-in tools are part of every agent's fixed tool list, so a GitHub that's off until installed fits the MCP path, which already has install, per-tool permissions and off-by-default. Waits on: a run of `gh auth status`, `gh issue list` and `gh pr view` against the company server from the work machine, and the Integrations list mockup.

**Decided 2026-12-02 (the person):** `gh` is **not** shipped with the app (installer size and keeping it up to date); people install it themselves, and the integration's page says how when it's missing. Sign-in through the company's SSO (`gh auth login --web`) is preferred; a personal access token only if SSO can't be made to work. How Anthropic does it, for reference: Claude Desktop doesn't build its own; it runs GitHub's `github-mcp-server` (remote with a token, github.com only; or a bundled local copy signed in through a registered OAuth app, which can reach an Enterprise Server). Both need a token or an OAuth app from GitHub, which is why `gh`, signed in by the person, is the route here. Before building: the verification run on the work machine (install, SSO sign-in, the login lasting across a restart, reading issues, pull requests and files, search, proxy and certificates, running without a terminal). **Verified 2026-12-02 on the work machine:** `gh auth login --web` works with the company SSO (a code, then the SSO page, then signed in), with no personal access token, and `gh` reads the company repositories. Still to confirm there: the login lasting across a restart and the next day, `GH_PROMPT_DISABLED=1` failing cleanly instead of waiting, and search and diffs. Things to handle: issue and PR text is untrusted like mail; read-only first, writes ask; `gh` missing or signed out shows what to run; the company host is taken from `gh`, not typed into NexusAI.

**Built 2026-12-02, step 1 (no screen changes):** GitHub is a third built-in integration (`modules/connectors/local.py` catalog, `github_gh.py` its server). The server is ours, in Python, run over stdio like Browser and Windows apps, and runs only a fixed list of `gh` reading commands: status, list repositories, search issues or pull requests, list a repository's issues or pull requests, read an issue, read a pull request (comments, reviews, checks, files), read a diff, read a file. No free shell, no `gh api` of the agent's choosing, nothing that writes. Arguments are checked (owner/name, no `..`, nothing gh could read as an option; search words after `--`), `gh` runs with `GH_PROMPT_DISABLED=1` so it never waits, long answers come in parts, and its failures reach the agent in words (install gh, sign in with the exact command, VPN). Fields: GitHub server, Organisation, Where gh is (`integration_fields` table, `integrations.setFields`); the company `.env` fills them (`NEXUSAI_GITHUB_HOST`, `NEXUSAI_GITHUB_ORG`, `NEXUSAI_GH_PATH`, shipped in the installer profile via `desktop/profiles.cjs`), what the person types wins, and changing one restarts the server. The guide's integrations page says how it works and what to do when it fails. Tests: `test_github_integration.py` with a fake gh (`fake_gh.py`), including the real server end to end. **Decided 2026-12-02 (the person):** GitHub's settings stay in the env file (`NEXUSAI_GITHUB_HOST`, `NEXUSAI_GITHUB_ORG`, `NEXUSAI_GH_PATH`, shown in `.env.example` and `deployment/company.example.env`); no settings screen for them. Step 2 as planned (fields on the page) is dropped. **Later:** write tools (comment, open a pull request) that ask every time.

**Built 2026-12-03 (review: "connects without checking"):** Connect used to start the server and call it connected without asking gh anything, and the page had no sign-in. Now GitHub's page asks gh first (`integrations.githubAccount`: `gh auth status --hostname <server> --json hosts`, in `modules/connectors/github_account.py`) and shows no gh (install command), signed out, signed in as whom on which server, or unreachable, plus a warning when no server is set (github.com is used). **Sign in with SSO** (`integrations.githubSignIn.start` / `.cancel`) runs `gh auth login --hostname <server> --web --skip-ssh-key` with no terminal: gh says the one-time code and the link and waits, asking nothing (checked on gh 2.104); the page shows the code, opens the link, and turns to signed in when gh ends (`connectors.changed`). No `--git-protocol`, so the person's git settings stay as they are. `integrations.addBuiltIn` refuses GitHub until gh is signed in. Tests: `test_github_sign_in.py` (the fake gh acts out the device flow). Still to try on the work machine: the button against the company server and its SSO, and the code line's wording from that gh version.

**Built 2026-12-03, the daily work:** writes, as the person asked ("feature requests, issues with labels, reading PRs, commenting and raising PRs"). 28 more tools from a table (`modules/connectors/github_commands.py`, one row per gh command; `github_gh.py` turns each into a tool and checks every argument): issues (list with filters, create, comment, edit, close, reopen), pull requests (list, checks, create from a pushed branch, comment, review, edit, ready or draft, close, reopen, update branch), labels (list, create), releases (list, view), CI runs (list, view, failed log, rerun), code search, repository details, `gh status`, and `list_folder`. The old `list` tool gave way to `list_issues` and `list_pull_requests`. Every write starts as Ask, on a new connection and when approving changed tools on an existing one (`connectors.approve` now sets a built-in's new risky tools to Ask). gh always runs in an empty folder of its own, so it never uses or pushes a local checkout. Flags are passed as `--flag=value`, positional arguments after `--`. **Decided 2026-12-03 (the person):** never add deleting anything, merging, setting secrets or variables, or Codespaces; keep to the daily work so there's little to maintain. **Later:** look at GitHub's own `github-mcp-server`, signed in with `gh auth token` (it takes that token and a company host), if more than the daily work is needed; it would mean shipping its program (~10 MB a platform). Tests: `test_github_tools.py` runs every tool against the fake gh with exact arguments, and hands every tool's command line to the real gh (signed out: gh checks flags before the sign-in) to prove gh accepts it.

## 31. Chat polish

Added 2026-11-27. Mockup first.

- **Full-screen header:** in full screen the chat's header shows only what's needed (title, new chat, back to the panel).
- **A line when a task is reported or closed:** a thin divider in the chat, "Task reported" or "Closed", so the end of a handed-out job is easy to see. What else marks the moment is to think about.

**Built 2026-11-28** from the approved "Item 31 · The chat as it really looks" board: the panel sits under the top bar as a sheet (its room is in the page's row, not the window's), both headers are New chat, Full screen or Attach to right panel, and Minimize, icons only; Compact now and View final prompt left the header (`/compact`, and `/prompt` added to the registry). The message box stays a textbox for the `/` and `@` list (it had been given the combobox role, which hid it from tests that find it as a textbox). **Divider lines built 2026-11-28** (approved): one `MarkLine` primitive for handed out (the hand-over card's row is now this line, still opening to its details), reported back, and closed (every task this chat handed out is finished and nothing runs).

**2026-11-28: mockup for approval** on the components canvas ("Item 31 · Chat polish"): full screen keeps back, the title and New chat; three kinds of line, Handed out, Task reported and Closed.

## 32. A routine ran after it was turned off (bug)

Added 2026-11-27. **Later**, as agreed; which routine it was isn't known.

**Today:** turning a routine off marks its waiting runs skipped (`save_schedule` in `modules/agent/module.py`). Three ways one could still run: a run already started keeps going; the first brief is started by itself (`triggers.py`); turning off "Mail agent, hourly" doesn't turn off the live-mail trigger.

**Done when:** the path is found from the log, fixed, and a test turns it off at that moment and sees no run.

**Fixed 2026-11-28 (branch `routine-off-bug`), without the log:** of the three paths, the first was real: turning a routine off (or removing it, or turning off a built-in one) now stops the run it has going, not only its next ones. A run the person started with Run now keeps going. The first brief already checks the routine is on, and a waiting run is re-checked when it starts. Turning off "Mail agent, hourly" leaves live mail alone by design: that's the Mail agent's own setting. Test: `test_turning_a_routine_off_stops_the_run_it_has_going`, which fails without the fix.

## 33. One defined set of components

Added 2026-11-27.

**What:** A proper definition of every component the screens use: menu and right-click menu, list row, card, section header, empty and waiting states, buttons and tags. Each with fixed spacing and one rule for icons (all items in a menu have one, or none do). Screens use only these.

**Why:** Spacing, look and feel differ from screen to screen. Some menus use icons and some don't: the Matters menu has six items and about one icon, Documents five and none.

**Approach:** write the definitions in `ui/DESIGN_DIRECTION.md` (or its own file), then make `ui/primitives/*` hold them so a screen can't break them (a menu takes icons for all items or none). The check scripts catch what's left. Mockup of the set first.

**Mockups, 2026-11-27, for approval:** the components canvas (https://claude.ai/artifact/KpPadJtAKnPN258E1gMNnG): foundations and rules, menus and right-click, list rows, cards and buttons, every state (empty, nothing found, loading, done, not moving, failed, offline; green only for done and success, from the theme's `status.success`), icons, and zipping through matters (4d).

**Highlights (raised 2026-11-27):** no full-white highlights. A selected row, item or card is a soft step in tone from its surroundings, never the brightest thing on screen: white pulls the eye and feels sharp. The brightest thing is the text.

**Icons (raised 2026-11-27):** they feel thin and don't sit level with the text. At 16 px Iconoir's 1.5 line draws about 1 px. Proposed: a 1.75 line (`icon.stroke` in the theme), the icon in the text's colour rather than muted, and Iconoir's filled form for what's selected. If still too light, compare a fuller set (Phosphor, Lucide at 2 px) through `ui/icons`, side by side first.

**Done when:** every menu and list in the app comes from the defined set, and the checks fail on a screen that strays.

**Status, 2026-11-28 (branch `letter-look`):** the "Letter on the desk" look is built in the theme (light and dark) and the primitives: desk and sheet, grain, pressed sidebar words, ink selection, nested radii, the 1.75 icon line, six font pairs in Appearance, and calm AI surfaces. Menus and right-click menus are one component with the icons rule; sidebar rows are one row; choices follow the table in `ui/DESIGN_DIRECTION.md`. Since then: search above Today and the activity island (item 40), Today's parts as one `Panel`, the brief as a letter with the postmark, and the AI colours kept. Then (2026-11-28): Add-ons renamed Integrations; empty, done and failed states calm (green only for all handled); every hover and highlight an ink wash, so rows show on any surface; the 25 screens that drew their own bordered box use the tonal area. **Item 33 is done**; screens built later use these pieces.


## 34. Study Living Brain's memory

Added 2026-11-27. **Later.** Research only.

**What:** Study Living Brain (livingbrain.com, a new startup) for how it handles memory. Littlebird (item 5) is a personal-OS style app; Living Brain is on the memory side.

**What it seems to be** (from its Product Hunt and listing pages, not yet tried): a hosted memory layer shared across AI tools and agents, with TypeScript and Python SDKs, a CLI and MCP connections (Claude Code, Codex, Cursor, VS Code). Hosted, so not something NexusAI would send mail to; the interest is in its ideas.

**Approach:** read its docs and write a short note in `docs/reference/`: what it keeps, how memories are written, updated, merged and forgotten, how they're found again, and how the person sees and corrects them. Compare with ours (`modules/agent/memory.py`, `facts.py`, `knowledge.py`) and say what's worth taking.

**Done when:** the note exists, and any idea worth taking has its own item here.

## 35. Before shipping: what isn't covered yet

**Browser tests failing on `main` too, fixed 2026-11-29:** two sidebar tests looked for a separate "Show what's in …" button, gone since the rows and their fold became one (2026-11-28); they now use the row, which unfolds on click. Two were real bugs: the quick-ask window crashed on its first answer (the chat view reached for the main chat panel, which that window doesn't have, since `/` and `@` came in), now `useAssistantIfAny`; and on Windows the attached chat panel sat 56px below where the page starts (it added a top bar's height that lives in the caption there), now placed at the page's own top. **Fixed 2026-11-28:** `test_team.py::test_an_objective_is_enough_and_the_recipient_must_be_allowed` sent its next message while the task it gave out was reporting back; it now waits for the chat to be free. **Flaky under load (2026-11-28):** `test_connectors.py::test_a_tool_can_be_allowed_or_turned_off` failed once in a run of several files and passes alone and as a file. **Flaky test (2026-11-28):** `test_matters.py::test_the_brief_follows_its_matters_through_the_day_without_a_model` fails now and then in a full run (seen 2026-11-27 and 2026-11-28) and passes alone. It waits on several background events in a row; find which wait or count races under load and fix it.

Added 2026-11-27, from a review of what a shippable product needs that isn't already in this list, `docs/KNOWN_PROBLEMS.md`, `docs/WINDOWS_RELEASE_PLAN.md` or `docs/BETA_RELEASE_WORK.md`. Those already cover signing, Windows updates on company machines, the shared `admin` recovery key, the app being open by IP, secrets in a plain file, enterprise certificates and POP3's limits. Already in place, so not gaps: backups with restore (`kernel/backups.py`), a diagnostics report (`diagnostics.get`), and logs that leave out mail bodies and prompts (`CONTENT_KEYS` in `kernel/logging.py`).

**Decided 2026-11-27:**

- **Security and privacy sheet: later.** Masking before every model call (`gateway.py`) is enough for now, and the app runs mostly on a closed company network. Write the sheet when the company's review asks for it.
- **Tests against hostile email: later, for the same reason.** Kept on the list because mail from outside the company still arrives; a few cheap fake-model cases (an email asking to forward, send or run something) can come with `run_app_command` (`docs/TOOLS_PLAN.md` §4).
- **Usage: a meter, no limits by default.** A clean, visible view of model use (today, this week, by agent and by routine) in Settings and in the activity monitor (item 23). Limits stay off by default, since they cause friction; the person can turn one on. When the provider's own allowance runs out, say so once, clearly (the "Limit" cause in `docs/TOOLS_PLAN.md` §6).
- **Problem reports: later, as a service.** A small service that collects feedback, crash reports and problem reports, each sent only when the person agrees (asked once, changeable in Settings), with what's sent shown first. Until then the diagnostics report stays as it is.
- **Memory, CPU and battery: yes, measure it.** See below.
- **Keyboard: the obvious ones.** Double-tap to open Posty (4c), and a small set used everywhere: new chat, search, send, close, ↑↓ through lists, Escape to go back, and a list of shortcuts on `?`. Screen-reader labels come with the component definitions (item 33).
- **Built 2026-11-27** (`exact-pins`): manifests pinned to the locked versions, nothing installed changed; `backend/tests/test_pins.py` fails on any range.
- **Dependency pins: pin exactly in the manifests too.** CLAUDE.md says versions are pinned exactly, and this is an app, not a library, so ranges buy nothing. `backend/pyproject.toml` gets `==` with the versions already in `uv.lock`, and the few `^` in `frontend/package.json` become exact. The lock files stay. Nothing installed changes, since the versions are the ones already locked. Upgrades are then a deliberate change, one package at a time, with `make check`.

**Memory, CPU and battery**

Yes, all three can be shown, the first two exactly and battery as an estimate:
- **Memory and CPU, per part:** the backend reads its own process and its children (the PST worker, the attachment reader, the search model) with `psutil`, which the app already uses. The desktop app reads its own windows and the interface server with Electron's `app.getAppMetrics()`. Together that's the whole app.
- **Battery:** no system gives one app's battery use directly in a way an app can read. What can be shown: CPU time over the last hour and how often the app woke the processor, which is what drains a battery; on Windows, `powercfg /srumutil` reports energy use per app, which the app can read on request.
- **Where:** a "Resource use" view in Settings › System (memory and CPU now and over the last day, by part), and a line in the diagnostics report.

**Built 2026-11-28 (approved)** from the components canvas ("Item 35 · Usage and resource use"): Settings › Usage (today or this week, by agent and by routine, a daily limit off by default), Settings › System › Resource use, and one line in What's running. `usage.get` takes today or week, with the period before, calls and by routine; `system.resources` measures the backend and its children when asked. **Left:** the processor-over-24-hours chart (it needs samples taken over time, which would be a background timer; not added), and the desktop windows' own memory (Electron's `app.getAppMetrics()`, to add through the desktop bridge).
- **Measured before release:** an all-day run on a typical 8 GB Windows laptop with mail syncing, search ready and a few routines, recording memory, CPU and energy, with targets written down (for example: idle CPU near zero, since nothing polls).

**Still open, for a first wider release**

- **Model sign-in: decided 2026-11-27,** ChatGPT's sign-in (Codex's device login, `modules/models/chatgpt.py`) and Gemini through Gemini CLI (item 29) are used from NexusAI.
- **Microsoft 365 mail: not needed (2026-11-27).** At work, mail is the Knox mail portal; the server keeps only about a month of mail, and Outlook keeps the backup of everything older. People care about recent work, so a month on the server is what matters.
- **When the model isn't there.** Offline, signed out, or the provider down: mail, search and the person's own actions keep working, waiting agent work queues and resumes, and the app says so once, not on every run.
- **Restore and downgrade tested end to end.** Backups and restore exist; prove that a failed upgrade can be undone from the backup on a real-size Home, and say what happens if an older version opens a newer Home.
- **Uninstall and data export.** Decide what uninstalling does with the Home (kept, asked, removed) and say it in the installer. A way to export the person's data in open formats. **Shape, noted 2026-11-28:** one `data.export` command makes `<Home>/exports/<date>/` and emits one durable event; each module answers by writing its own part, so no module reads another's tables: mail as one `.eml` per message by folder (the original bytes are kept, in `message_raw`), documents as their files, tasks and reminders as JSON, instructions and memory as Markdown. Each part runs in its own background job, since the event bus has one worker and a 100,000-message export would hold up every event; progress shows in the activity monitor (item 23). Needs: the Settings button (mockup) and the uninstall decision. **Built 2026-11-28** (approved; uninstall settled by the installer's keep-data tick box): `data.export` makes `<Home>/exports/<time>/` and emits `data.exportRequested`; mail (its own thread, `.eml` decompressed from `message_raw`, progress as the `export` job), documents (uploads), planner (`tasks.json`, `reminders.json`) and agent (`instructions.md`, `memory/`) each write their part and emit `data.exported`. Test: `test_data_export.py`.
- **Licences.** `THIRD_PARTY_NOTICES.md` exists; check it covers LGPL `libpff` (shipped with the app) and the meaning model's licence. **Checked 2026-11-28:** libpff (LGPL 3.0+) and the twelve bundled fonts (SIL OFL 1.1, added with the font pairs) are now listed, with what each asks of a release. Still open: the release must ship the LGPL and OFL texts, and the e5 model's ONNX conversion declares no licence of its own, so confirm before distributing it (it's downloaded on demand, not shipped).

**Can follow after the first release**

- **Pull older mail from Outlook (last priority).** Since the server keeps only a month, older mail lives in Outlook's files. PST import (item 22) already brings an archive in; this would bring mail from Outlook itself, or keep pulling from it, so the history is complete without exporting a PST by hand. People mostly care about recent work items, so it comes last.

- Help for people using it: the NexusAI guide (item 14) doubles as the user help.
- Mail in other languages: judging Korean or Hindi mail is untested (the email audit's remaining limits).
- More than one mail account at once (`accounts.current_account`).
- Calendar beyond `.ics` invites in mail (item 12).

**Done when:** each "still open" item has its own plan or a line saying why it isn't needed; the usage meter, resource view and pins are built; the problem-report service has its own item when it's started.

## 36. A new answer shows until it's seen

Added 2026-11-27.

**What:** When any chat gets a new answer while the person isn't looking at it, the app shows that an answer has arrived, until they open it. That covers every kind of chat: one the person started, a built-in agent's (the Mail agent, the Brief writer), a hand-over between agents, and a routine's run.

**Why:** The person asked for it. Answers arrive in chats they've left, and nothing says so. It matters most for routines, which run when nobody is watching, so their results go unread.

**Today:**
- Chats have a status (`running`, `queued`, `done`, …) but no "seen" or "unread" state (`agent_sessions` in `modules/agent/runtime.py`). The chat switcher shows which are running (`ConversationSwitcher.tsx`), not which have something new.
- The waiting count (`useWaitingCount` in `ui/client/work.ts`), used by the sidebar, the chat pill and Today, counts questions, approvals and suggestions waiting on the person, not answers.
- The Routines count shows only failed routines (`usePlannerCounts`). A routine that ran fine and left a result shows nothing.
- `channel.notify` raises notifications, held back in quiet hours, but a finished answer doesn't raise one.

**Approach:**
- **Seen, per chat:** each chat keeps when the person last saw it. A new answer after that makes it unread. Opening the chat, or having it open and in view when the answer lands, marks it seen. It's saved with an event like any change, so every window updates.
- **Where it shows:**
  - In the chat switcher and the chat list: a dot on each chat with an unread answer, and its first line.
  - In the chat pill and the sidebar: a count of chats with unread answers, separate from "waiting on you", so an answer is never mistaken for a question.
  - In the activity monitor (item 23): a run that finished goes to "New answers" until it's opened.
  - For routines: each routine's last result shows as new on the Routines page and in its count until opened. The person can choose, per routine, to also get a notification when it finishes.
- **What isn't new:** a reply in the chat the person is reading, and the person's own messages. Answers that only did housekeeping with nothing to say (for example a triage run that filed one email) don't count, so the dot means something. Which built-in runs count is part of the plan.
- **One place for the rule:** the backend decides what's unread, so the switcher, the pill, the activity monitor and the Routines page all show the same thing.

**Open questions:** whether the Mail agent's own runs ever count as new answers (leaning: only when it says something to the person); whether "new answer" and "waiting on you" share one badge with two colours or stay two badges; whether a routine's notification on finishing is on by default.

**Done when:** an answer that arrives in a chat the person isn't viewing shows a dot in the chat list and a count in the pill, the activity monitor lists it under new answers, a routine's finished run shows as new on the Routines page, and all of these clear once it's opened. Tests on the backend's unread rule; approved from a mockup first.

**2026-11-28:** the rule is built (`sessions.unread`, `session.seen`; the chat marks itself seen when open and in view), with tests. Open questions settled: the Mail agent's own chat never counts (when it has something for the person it says so in the channel); "new" is its own quiet badge, never the filled "waiting on you" count. Mockup approved 2026-11-28. **Built 2026-11-28:** the `NewMark` primitive (a dot and "new", never the filled count), the switcher's "New answers" group with first lines, the pill's "N new" chip beside the filled waiting count (it opens what's waiting, else the newest answer), "N new" on Sessions and Routines in the sidebar, and "New" on a routine's row (and the folded built-ins) that opens its result. Unread answers name their routine (`UnreadAnswer.routine`). **Left:** the activity monitor's "New answers" list comes with item 23; a per-routine notification on finishing is not built.

## 37. `/` and `@` in the chat, from one list

Added 2026-11-27.

**What:** Like other AI apps: typing `/` anywhere in the message box opens a list of actions, and `@` opens a list of things to point at. Both lists come from one registry that every part of the app (and every plugin) adds to, so a new agent, skill or routine shows up without new chat code.

**Today:** `@` works only when the whole message so far is `@…`, and only lists agents (`AgentSuggestions` and `TYPING_HANDLE` in `ui/features/assistant/Composer.tsx`). There's no `/`.

**Approach, to fit our needs:**
- **`/` does something:** skills and routines by name (`/weekly-status`, `/brief`), and app actions (`/new`, `/compact`, `/clear`, `/routine` to make one from this chat, `/remember`). Plugins add their skills and commands here (the plugin format already has commands, `docs/PLUGIN_FORMAT_PLAN.md`).
- **`@` points at something:** an agent (who to ask), and also a mail thread, a document, a matter, a task or a person, so the message carries it. A thing picked with `@` is passed as a citation marker, so the agent reads exactly that and can cite it.
- **Anywhere in the message,** not only at the start, filtered as the person types, picked with ↑↓ and Enter, and shown as a chip in the message.
- **One registry:** each entry has a name, a short line, an icon, its kind and who added it (built in, plugin, the person). The backend serves it, so the agents' own list of what exists and the chat's list never disagree.

**Open questions:** whether `@` on a person (a contact) means "about them" or "send to them" (leaning: about them, never sending); which app actions earn a `/` entry.

**Done when:** `/` lists skills, routines and app actions, `@` lists agents and the person's mail, documents, matters and tasks, a plugin's skill appears in `/` once installed, and a thing picked with `@` is what the agent reads. Approved from a mockup first.

**2026-11-28:** the registry is built (`chat.entries`, `modules/agent/chat_entries.py`): skills, routines (built-in and the person's, by title) and the chat actions for `/`, the agents for `@`, each with its source. Mail, documents, matters and tasks for `@` come from the existing searches as the person types. Mockup approved 2026-11-28. **Built 2026-11-28:** the menu in the box (`Composer.tsx`, `ChatSuggest.tsx`, `SuggestList` in the Menu primitive) for the word at the cursor anywhere in the message; `chat.things` finds mail (never mail kept from the AI), matters, tasks, documents and people as the person types; a picked thing is attached (`matter:` and `person:` now resolve for the model); a picked skill or `/routine`/`/remember` is said beside the message (`chat_entries.asked_for`), with no prompt change; a picked routine runs; `/new` and `/compact` are done by the screen. **Differs from the mockup:** a picked thing shows as a chip above the box (the existing attached row), not inside the text, since the box is a plain text field; inline chips would need a rich text box. **Left:** plugin commands in `/` once plugins ship commands. Open questions settled as leaned: `@` on a person means about them, never sending; the chat's own `/` actions are new, compact, routine and remember.

## 38. Developer options, opened by tapping seven times

Added 2026-11-27. **What goes in it isn't decided yet.**

**What:** Like a phone's developer options: tapping the version number in Settings › About seven times turns on developer options. With them off, some features and modules are hidden, so the app is simpler for most people; with them on, they show.

**Why:** Some parts are for building and checking the app, not for daily use, and they make the app look busier than it needs to.

**Approach:**
- One setting, `developer_options`, off by default, turned on by the seven taps (with a short "You're now a developer" toast, and a counter after the third tap) and turned off in the same place.
- Each feature or module says whether it's for developers. The sidebar, Settings pages, commands, tools and the `/` list (item 37) all read that one flag, so hiding is one rule, not a check in every screen.
- What it might hide, to decide later: logs and traces, the agent map, raw event views, prompt files, evaluation tools, model settings beyond sign-in, plugin authoring.

**Open questions:** the list of what's hidden; whether a company build can turn it off entirely.

**Done when:** seven taps turn it on, the chosen features are hidden without it and shown with it, and one test checks every developer feature reads the same flag.

**Built 2026-11-28** (approved): `developer_options` setting, off by default (`useDeveloperOptions`); seven taps on the version in About (count from the third) turn it on, Settings › Developer turns it off. Hidden when off: Logs in the sidebar (`developer` on nav items), the Agent channel's map, runs, agents and messages tabs, and `/prompt`. **Done 2026-11-28:** the Prompts tab is a developer option now that step 3 emptied it. **Left:** plugin authoring stays visible.

## 39. PST tools for the agents

Added 2026-11-27. **Built 2026-11-27** on `pst-tools` (tests `test_posty_finds_and_imports_pst_files_with_its_own_tools`, `test_pst_tools_are_found_with_find_tools_not_shown_up_front`). **What:** asked to add PST mail, Posty ran Python through `run_command`, since it has no PST tool. Three tools on what the backend already does: `search_pst_files` (the Find PST search, usual places or the whole computer; waits for it, and says "still looking" for a long one), `import_pst` (a path, as the import card does; checks it exists, is a `.pst`/`.ost` and isn't imported yet), and `list_pst_imports` (each import's step, progress and whether it's not moving). Not shown up front; `find_tools` finds them. Searching and listing never ask; importing doesn't ask when the person asked for it, and asks after the chat read mail, like other changes. Failures in the `docs/TOOLS_PLAN.md` §6 shape. **Done when:** "import my PST files" finds them and imports them with no `run_command`, tested with the fake PST reader.

## 40. Search at the top of Today, opening a palette in the centre

**Built 2026-11-28 (branch `letter-look`):** search sits at the top of the sidebar, above Today (the person, 2026-11-27: always visible, not inside the mail section), and opens the existing centred palette; the activity island has the centre of the top bar. Results grouped by kind in the palette stay as they are.

Added 2026-11-27. **What:** search leaves the sidebar. It sits at the top of the Today page, and clicking it (or pressing its shortcut) opens a floating search in the centre of the window, like macOS Spotlight: type, see results grouped (mail, documents, matters, tasks, commands), Enter opens. The centre of the top bar is then free for the activity centre (item 23), as a dynamic-island-style pill. **Why:** the person, 2026-11-27: search on top of Today, a centred floating search like Spotlight, and the top centre for the activity island. **Done when:** approved from a mockup (the components canvas), then built on the component set (item 33).

## 41. New mail on a done or dismissed matter

Added 2026-11-29. **Not now: the person, 2026-11-29, "we will handle it later".** **Today (checked in `matters.py`):** a new email in the same conversation joins the matter, and the matter quietly opens again whenever the Mail agent judges that email as needing someone (`row()` works the state out from its conversations), with no "reopened" entry and the dismissal ignored. A new conversation about the same thing never matches a done or dismissed matter (`_candidates` takes only matters with an open conversation), so a new matter starts with no link to the old one. Nothing learns from Dismiss.
**What:**
1. **New email on a dismissed matter:** it stays dismissed and the email goes on its timeline quietly, unless the email asks the person something directly or brings a date. Then the matter opens again with a timeline entry saying why ("Opened again: Priya asked you to confirm by Friday"), and can be dismissed again.
2. **New email on a done matter:** it opens again with the same kind of entry. Finished once, new mail about it is worth seeing.
3. **A new conversation about the same thing:** a new matter starts, linked to the old one, with a line such as "You dismissed a related matter on 18 Nov". The history stays, and the person isn't asked the same thing twice without knowing.
4. **Learning from Dismiss:** for the learner (deferred), which is why Dismiss is kept apart from Done.
**Done when:** 1–3 are built with tests on the fake model; 4 waits for the learner.

## 42. Connector (MCP) tools found with find_tools, not all shown

Added 2026-12-01. **What:** once the person's connectors bring more than a handful of tools, keep their schemas out of the prompt and let the agent find them with `find_tools`, as built-in tools already work. **Why:** the person asked how 20 skills and 20 integrations scale. Skills and built-in tools load lazily, but every tool of every enabled connector is sent with every model call. At 20 connectors that's 100–200 tool schemas on each call: cost, and worse choices from a weak model. Claude Code defers MCP tools the same way (names listed, schemas loaded through tool search). A plugin stays an install unit only; there's no "load plugin" tool, since loading a whole plugin would undo the lazy loading.
**Today:** `ToolSearch` in `backend/src/nexusai/modules/agent/context.py` always shows tools starting with the connector prefix (`always_prefix`: "the person's own connectors are few, and theirs"). `other_tools()` in `agent/tools.py` leaves connector tools out of the "not loaded yet" list. Tool lists come from the `connectors` table (`connectors.agent_tools`), so starting a run never waits on the network, and each call opens and closes its own connection. That part stays.
**Approach:** show connector tools up front while their total is small (a threshold in `defaults.toml`, say 15); above it, list them in `other_tools()` grouped by connector name with one line each, and let `find_tools` match on the connector's name and the tool's description. A tool found or already called stays shown, as for built-in tools.
**Open questions:** the threshold; whether one connector's tools come in together when one of them is found.
**Done when:** with many fake connectors (`tests/fake_mcp.py`), a run's first model call carries no connector schemas but lists them by name, `find_tools` brings in the right one, and a test with a few connectors shows them all as today.

**Built 2026-12-01**, made urgent by the Browser integration's 25 tools: `agent.connector_tools_shown` (15) in `defaults.toml`. Past it, runs start with no connector schemas, "Your other tools" lists them as `- Browser (connector): …`, `find_tools` matches the connector's name and the tool's words, and a found or used tool stays shown. Threshold per run, counted from the tools it's allowed. Tests: `tests/test_connector_tool_search.py`.

## 43. @claude and @gemini: coding assistants as teammates (later)

**Asked 2026-12-01 (review item 18), for later.** Once Claude Code or Gemini CLI is installed and signed in on the machine, `@claude` and `@gemini` in a chat hand them a task, like any other teammate.

**What's there:** Gemini CLI already works as a *model* (`modules/agent/gemini_cli.py`), with its own tools off, so NexusAI's tools do the work. It was written from the CLI's docs and not yet tried on a real CLI. The company has Claude and Gemini Code Assist (SSO).

**What it needs:** each CLI as a teammate in `team.py`, run headless in one folder (`claude -p`, `gemini -p`), read only by default, its answer coming back as a hand-over row. Their own tools run commands outside NexusAI's approvals, so decide first which folder they get, whether writing asks, and how YOLO applies.

**Done when:** `@claude summarise this repo` on the work machine returns the answer as a hand-over, nothing outside the chosen folder is touched, and a test with a fake CLI covers it.

## 44. Double-tap Ctrl on Windows: the chat box shows a cursor but doesn't take typing (bug)

**What:** After a double tap of Ctrl on Windows, the chat (or quick-ask box) opens and the cursor blinks in the message box, but typing goes nowhere until the person clicks the box.

**Why:** Reported 2026-12-02 from the company Windows machine, on a build from **before** `37bc64c` (the fix that focuses the box as soon as it appears instead of after a guessed 150 ms, `ui/features/assistant/focusWhenThere.ts`). That fix may already cover it. **First step: try again on a build that has `37bc64c`.** Only if it still happens is the rest of this item needed.

**Today:**
- `desktop/quick-ask.cjs` `tapped()`: with NexusAI in front, it sends `nexus:open-chat` to the main window and the page focuses the box. Anywhere else, `open()` calls `box.show(); box.focus()` on the quick-ask window.
- The tap is heard by a low-level key hook (`desktop/double-tap.cjs`), not by a registered shortcut. Windows only lets the process that got the last input put a window in front (its foreground lock), and a hook doesn't count. So `focus()` can show the window and draw the caret without the window getting keyboard input. The chord goes through `globalShortcut`, which probably does count, so it may not have the problem. Worth checking.
- `win.focus()` alone may also leave the web contents without focus on Windows (`webContents.focus()` isn't called).

**Still happens, confirmed 2026-12-02 by the person:** the chat opens and the cursor blinks in the box, but typing goes nowhere until they click the chat. **Taken up next.**

**Approach:** First find out which case it is on the company machine: inside the app or from another app, the double tap or the chord too. Then fix it in the desktop app, not the page: call `webContents.focus()` after `focus()`. If the foreground lock is the cause, use the usual workaround for apps opened from a hook (briefly `setAlwaysOnTop(true)`, then `show`, `focus` and `moveTop`, then turn always-on-top off; or send a harmless key such as Alt first so Windows lets it take focus).

**Open questions:** whether it happens inside the app as well, or only from other apps; whether the chord has it too.

**Done when:** on the signed Windows build, a double tap from inside NexusAI and from another app both open the box ready to type, with no click, and a desktop test checks that both the window and its web contents are focused.

## 45. Mail as a connector on Integrations; no Connectors page (later)

**What:** Mail shows on Integrations as a built-in connector, "Mail · by NexusAI", and its page holds the email setup (sign-in, sync, PST archives). The separate Connectors page goes away.

**Why:** Asked 2026-12-02. Now that Integrations lists every plugin, skill and MCP server, the Connectors page is redundant. It has two cards: Email, and "Other MCP connections", which Integrations already shows using the same `ServerRow`/`AddServer`. Its email half also sits in Settings › Mail › Connectors (the same `ConnectorsContent`). Moving mail onto Integrations, instead of folding everything into Settings, gives one place for everything NexusAI connects to, the way Claude shows Gmail. Company mail or Outlook later become more connector rows.

**Today:**
- The backend already treats the mailbox as a connector (`kind: "email"` in the connectors list), but Integrations filters it out (`ui/features/addons/AddOnsScreen.tsx`).
- `/connectors` (`app/(app)/connectors/page.tsx`, `ui/features/connectors/ConnectorsScreen.tsx`) and Settings › Mail › Connectors (`SettingsLayout.tsx`) both show `ConnectorsContent`.
- Links to `/connectors`: `FinishSetup.tsx`, `TodayScreen.tsx`, `MailList.tsx` (`?connector=email`), the health and cockpit lines in the backend (`modules/agent/module.py` 6, `cockpit.py` 4, `pipelines.py` 1), and notifications already saved in people's databases. Six e2e specs open the page.

**Approach:**
- A Mail row at the top of Integrations, not removable; its page renders the existing `EmailConnector`. A display change: mail stays a core module, not moved into `builtin_plugins/`.
- No on/off switch (mail is the product); or, if one is wanted, it pauses sync. Leaning: none.
- `/connectors` becomes a redirect (to the Mail page; `?connector=mcp` to Integrations), so saved notifications and old links keep working. Backend links and the three "Connect mail" links point to the Mail page. Settings › Mail loses its Connectors section.
- Onboarding's mail step is unchanged.
- About 10 files plus 6 e2e specs; no contracts, data, sync or agent changes.

**Open questions:** the switch (above); whether the Mail row shows the account address or the sync state as its line.

**Done when:** Integrations shows Mail first and its page sets up the account; the Connectors page and nav entry are gone; every old link lands on the right page; approved from a mockup first.

## 46. Quick ask: the chat scrolls and reads like the app's chat (bug)

**What:** The quick-ask window (the shortcut or double tap from another app) shows a chat that can't be scrolled, and it doesn't behave like the chat in the app. It should be the same chat, only smaller: the sent message slides to the top, the answer writes below with nothing scrolling by itself, the list scrolls, and the arrow goes to the latest.

**Why:** Reported 2026-12-02 by the person, after the in-app chat got the reading behaviour (`ChatView.tsx`, merged `no-autoscroll`).

**Today:** `QuickAsk.tsx` shows `SessionChat` inside `<div className="flex max-h-quick-height flex-col">`, and the desktop window resizes to fit what's inside (`quick("resize", wanted)`). Likely cause: the chat only gets a maximum height, never a definite one, so `ChatView`'s message list (`h-full overflow-y-auto` in a `min-h-0 flex-1` box) grows with its content instead of scrolling, and the window's `overflow-hidden` box cuts it off. The sent-message block (`min-h-full` of the list) needs a definite list height too, so the reading behaviour can't work there either.

**Approach:** give the quick chat a definite height once a conversation starts (grow the window to its full quick height then, instead of to the content), so the same `ChatView` scrolls and anchors as in the app. One `ChatView`, no quick-ask copy of its scrolling. Check the window's own resize logic doesn't fight it.

**Done when:** in the quick window a long answer scrolls, the sent message sits at the top while the answer writes below, nothing scrolls by itself, and the arrow goes to the latest; an e2e on `/quick` checks it as the chat test does in the app.

## 47. Built-in plugins: each integration with the skill that knows how to use it

**Planned 2026-12-02:** `docs/BUILTIN_PLUGINS_SKILLS_PLAN.md`. Browser, Windows apps and GitHub become built-in plugins that bring their MCP server and a skill together (browser-use, windows-use, github-use), and the skill's rules are always in front of the agent whenever that server's tools are (a `nexusai: { with: [server] }` link), so a small model without vision knows how to fill forms, navigate, operate apps and scroll before it acts. Came from Posty using `Set-Volume` (disk volumes) to change the sound. Open questions in the plan: forms asking before submit with YOLO on, Windows-MCP's Registry tool, a Computer agent now or after the evals.


**Built 2026-12-02** (plan steps 1–4, with the person's decisions: forms follow YOLO, Windows-MCP without Registry, the Computer agent now):
- **The "with" link:** a skill's `nexusai: { with: [server] }` (`skills.Skill.with_servers`). When a run has any of that server's tools (connector tools carry their server in their metadata), `skills.companions` puts the skill's rules into the prompt as "How to use these tools (name)" and records it as loaded; those skills leave the skill list. A skill turned off stays out.
- **Plugins:** `builtin_plugins/browser`, `windows`, `github` (each a `plugin.json`, a `mcp.json` pointing at its built-in server, and its skill) and `computer` (the agent). `mcp.json`, not `.mcp.json`: packaging can drop hidden files. A test checks every built-in server has one plugin and a skill with it.
- **Skills:** browser-use (rules; forms, navigating, reading, when-it-fails), windows-use (rules; apps, scrolling, forms in apps, settings recipes with `volume.ps1` for an exact volume, when-it-fails), github-use. Written for no vision: look, act on what you saw, look again. Kept true by `tests/fixtures/servers/*.json`: Browser's and GitHub's dumped from the running servers; Windows-MCP's from its README until it's dumped on Windows.
- **Computer agent** (`computer`, @computer): only the Browser and Windows tools (a limited set can name whole servers, `server:browser`), skills, files, team reports; Posty hands it longer browser and desktop jobs.
- **Windows-MCP** starts with `--exclude-tools Registry`; a server that only loses tools is no longer flagged "tools changed".
- **Step 6 built 2026-12-02** (mockup approved): each built-in is one plugin row on Integrations (Browser, Windows apps, GitHub, Computer; `plugins.builtIn`), its skill out of the Included line, its own page at `/addons/builtin/<name>` with its server, skills (switches), agents (switches, why one can't work yet) and files. Test: e2e `work.spec.ts`.
- **Left:** dump Windows-MCP's real tool list on Windows (one command) into `tests/fixtures/servers/windows.json`; try the settings recipes there; step 7 (real-model evals, when the person says).
## 48. Plugin agents and hooks, as Anthropic does them

**Planned 2026-12-02:** `docs/PLUGIN_AGENTS_HOOKS_PLAN.md`. An agent is defined by its file as in Claude Code (`tools` mapped to ours, `mcp__server__*` for a server's tools, `disallowedTools`, `skills` preloaded, `model`, `effort`, `maxTurns`; `hooks`, `mcpServers`, `permissionMode` in a plugin's agent ignored, as Anthropic does). An agent is live when its plugin and switch are on and a server it needs is there; Posty's hand-over table lists only live agents, and `team_assign` refuses one that isn't (fixes the Computer agent being offered with no Browser or Windows added). Installed plugins' agents join the team. Hooks second: the events and handler types we can honour, never loosening an approval. **Decided 2026-12-02:** an agent without `tools` gets every tool; plugin agents work through Posty as subagents, and the person can call one with `@`; **hooks later** (plan step 5), once installed agents are in use.

**Built 2026-12-02 (plan steps 1–3):**
- **An agent is its file:** `tools` and `disallowedTools` in Anthropic's names (`tools.file_tools`: Claude Code's tool names mapped to ours, `mcp__server__*` and single server tools, our tool and job names; a name with no match kept as unknown), the team plumbing added to a listed set, `skills` preloaded in full, `maxTurns` capping the run's steps, `effort` passed to the model. The Computer agent's tools moved from `tools.py` into its file.
- **Live or waiting:** `tools.waiting_reason` (every server an agent's tools come from is missing). Posty's hand-over table leaves a waiting agent out, and `team_assign` refuses it with the reason.
- **Installed plugins' agents** (`installs.load_agents`, at start and on `plugins.changed`): cards of kind `plugin` with defaults for our fields, id `plugin:name`, a handle such as `legal-reviewer`; the lead may hand work to them; `hooks`, `mcpServers` and `permissionMode` in their files are dropped, as Claude Code does; their final answer is their report; the person can @ them by handle or `plugin:name`; a plugin that brings only agents installs.
- Tests: `test_agent_files.py`, `test_plugin_agents.py`.
- **Step 4 built 2026-12-02** (mockup approved, board 4): each agent has its own switch on its plugin's page (`agent_switches`, `agents.setEnabled`; off: not offered, refused a task, not reached by @; the lead and the Mail agent can't be switched off), a quiet line says why one can't work yet, and tools its file asks for that aren't here are named. Approvals stay on the Approvals page.
- **Left:** hooks (step 5, later), and the real-model check (step 6).

## 49. Check every prompt is built right, under every circumstance (next, after 47's screens)

**Asked 2026-12-02 by the person.** With the fake model, drive the real APIs through many variations and check what each agent is actually sent and what passes between agents. Then only the model's own performance and prompt wording are left, and those come later.

**What to check, case by case:** the agents offered in the hand-over table (built-in, installed, switched off, waiting for a server); the skills listed and the rules that come with each server's tools; the tools each agent gets (Posty, Mail agent, Brief writer, Routines, Computer, an installed agent with and without `tools`); approvals (YOLO on and off, after reading mail, sending, Off, per-tool settings, connector tools); a task's whole path between agents (assign, the contract the owner is told, report, verify, reject, an installed agent's answer as its report); the citations a turn may use; "Your day", instructions and memory in the right agents' prompts and not in others.

**Done when:** a suite in `backend/tests` covers each case above, every failure it finds is fixed with its own test, and a short report lists what was checked and what was fixed.

**First pass done 2026-12-02.** Read in full what Posty (plain, with the Browser, after a report), the Computer agent, an installed agent, the Mail agent's triage, the Brief writer and the Routines agent were each sent. Tests: `test_prompt_audit.py`, `test_prompt_audit_team.py`, one in `test_agent_gateway.py`. Fixed, each with its test:
- B1: "You may give tasks to" named an agent the hand-over table left out (waiting) and switched-off agents were still on the team.
- B3: skills say to read their files with `read_skill_file`, which had to be found first; now shown with `load_skill`.
- B4: server rules named `browser_snapshot`, the agent had `mcp_browser_browser_snapshot`, and with 25 browser tools none were sent. Rules and loaded skill files now name the tools as the run has them, and the tools they name are sent.
- B5: the Computer agent started with the lead's tool set: 6 tools, none of the browser's. An agent whose file lists its tools now starts with all of them.
- B6: a file's `tools` list dropped `find_tools` and `load_skill`, so an installed agent couldn't load the tools or the skill its prompt offered.
- B8, T5: a task's due time and email times were UTC (with microseconds) beside a local "Now"; now local, as "Now" is.
- B9: the system prompt's "Finding tools" stayed in runs that start with every tool and have no `find_tools`.
- B10: a switched-off agent's job was still named as its, to be handed over; now said to be switched off.
- T1: triage listed skills to load but can't load any. T2: with no Smart folders it spoke of "the list".
- BR2: the Brief writer's prompt saves wishes with `save_preference`, which it didn't have.
- E1: an agent file's `effort` sent `reasoning_effort`; a server that refuses it (HTTP 400) now gets the request again without it, and later ones leave it out.
Checked and fine: the YOLO gate, Off, untrusted marks passing along a task, the report and verify path, Routines' prompt and tools.
- T3: `mail.md` named `suggest_category`, a tool that doesn't exist. (A prompt change re-queues only mail being judged at that moment; judged mail keeps its judgement.)
**Decided 2026-12-02 (A1):** tools of an integration that's on run as its settings say; the plugin's own switch on Integrations is the control. YOLO doesn't change that.

## 50. A file link in a chat answer doesn't open (bug)

**What:** clicking a link to a file Posty made, such as `incoming-mail-last-30-days.html` in `artifacts`, did nothing.
**Why:** raised 2026-12-05. react-markdown's default URL filter turns a `file://` link into an empty one, and a bare path like `/Users/…/x.html` opened as a page of the app (404) in a new tab. In the desktop app, only `http(s)` links were passed on; quick ask's window refused every link.
**Done (2026-12-05):** `ui/features/assistant/links.ts` sends a file on the computer to `/documents/view?path=…` (the reader already shows HTML safely, and only what's under Home); app pages open in the same window, or from quick ask in the main window; quick ask passes web links to the browser (`desktop/quick-ask.cjs`). Tests: `frontend/tests/chatLinks.test.ts`, `desktop/tests/quick-ask.test.cjs`.
**Done when:** tried in the desktop app with a real answer that links a file.

## 51. Once an update shows Download, a newer version is never found (bug)

**What:** with an update found, the one button became Download, so there was no way to check again, and Download fetched the version found at that check.
**Why:** raised 2026-12-05. `DesktopUpdates.tsx` offered only Download in the `available` state; only the four-hourly check could notice a newer release.
**Done (2026-12-05):** Download checks again first, so the newest version is downloaded (`desktop/main.cjs`), and Check again sits beside Download.
**Done when:** tried on the pilot channel with two releases published in a row.

## 52. Quick ask's box crashed while an approval was waiting (bug)

**What:** double-tapping Ctrl showed an error in quick ask's box while the app kept running.
**Why:** raised 2026-12-05. Quick ask has no `AssistantProvider`. A routine waiting for Keep it (an approval) shows its card in the chat, and the card called `useAssistant`, which throws without one.
**Done (2026-12-05):** the card uses `useAssistantIfAny`; in quick ask, Change opens the chat in the app. Quick ask's page has an `ErrorBoundary`, so anything else that breaks stays in the box with Try again. `frontend/tests/quickAskProviders.test.ts` fails if anything quick ask can draw asks for the panel's provider.
**Done when:** tried in the desktop app with a routine waiting in the last chat.

## 53. A background reviewer that suggests (later)

**Asked by the person (noted by 2026-12-05).** An agent that reads past chats, memory and how the app was used, and suggests: routines for asks that repeat, skills for work done the same way twice, and settings or instructions that would save effort. **Today:** the routines plan's step 8 (offer a routine when an ask repeats) is planned, not built; Letta's "sleep-time agent" (`docs/MEMORY_AND_RULES_PLAN.md` §1) is the model for it. **Open:** how often it runs and what it costs (it spends the model allowance); where suggestions wait (Approvals). **Done when:** it offers a routine for a repeated ask on the fake model, and nothing changes until the person keeps it.

## 54. Approved commands and full computer access still ask (bug)

**Fixed 2026-12-01** (`cbd2859`): the YOLO switch (everything runs without asking, sending mail aside), and a tool or section set to Allow no longer asks after the chat read mail. Kept for the history.


**Raised by the person.** With "Run commands" and "Your computer" approved, Posty still asked. **Likely causes, to check in `policy.decide`:** a chat that read mail or a web page asks before any command (the untrusted rule, item 17); or the approval was for the session and a new chat started. **Approach:** find which rule asked from the approval's own "why" line, then either say that reason on the card in plain words or loosen it, as the person decides. With 56 and item 1, this is the rest of "fewer approvals". **Done when:** the case is reproduced in a test and either no longer asks or says exactly why.

## 55. DOCX and HTML read poorly in the document reader

**Raised by the person.** PDFs render well; DOCX and HTML don't. **Approach:** list every format the reader opens (PDF, DOCX, XLSX, PPTX, HTML, Markdown, text, images, `.eml`), open a real file of each, and fix or fall back (a converted view for DOCX, a sandboxed page for HTML). Mockup if the reader's look changes. **Done when:** a sample of each format opens readably, with an e2e per format.

## 56. Making a routine can stop on an approval nobody sees (bug)

**Fixed 2026-12-03** (`a336194`, from the real run of routines): a tool's second approval (`save_skill`'s) was announced under an id the chat couldn't match, so the chat stopped with "No tool invocation found"; approvals now name the call itself. Also `ed4b99b`: Stop always stops, even as a run pauses for an approval. Kept for the history.


**Raised by the person.** While a routine was being made, it asked for approval and stopped silently. **Approach:** every waiting approval shows on the island (Review), in the notifications and on the Approvals tab, whoever's chat it's in, including the Routines agent's hand-over; check the hand-over path reaches them. **Done when:** a routine waiting on an approval shows in all three places, in a test.

## 57. A paused job on the island can't be cleared (bug)

**Fixed 2026-12-01** (`c177e6d`): a paused or running import and a waiting chat can be stopped from the island (`pst.stop`: what was read stays, Resume reads on). Kept for the history.


**Raised by the person.** The island offers Pause for a task but no Clear or Stop, so the paused job keeps coming round in the rotation. **Approach:** a paused job shows once as paused and offers Resume and Stop; a stopped one leaves the list. **Done when:** pausing and stopping a job from the island leave it quiet, in an e2e.

## 58. Documents › Home › scratch: empty chat folders, notes not found

**Fixed 2026-12-22:** folders with no files in them aren't listed; the rest show their chat's title.

**Raised by the person.** The scratch folder lists folders named after chats, and each opens empty; the notes they saved can't be found there. **Approach:** check where the file tools write (`scratch/<session>`) against what the Home view lists, hide empty chat folders, and show the session's title, not its id; say where notes, memory and artifacts are kept. **Done when:** a note Posty saves is found in Documents › Home where the guide says it is.

## 59. Why every chat shows "preparing" first (later)

**Asked by the person.** **Approach:** measure the time from send to the first word: building the prompt (context, skills, tool search, memory), the model's own first token, and any check before it. The usage view's calls give the model part. **Done when:** a short note says where the time goes, and anything slow on our side has its own item.

## 60. `/remember` asked, then ran again without asking (bug)

**Most likely fixed 2026-11-29** (`2ab4df0`): when one tool asked twice, the framework replayed the first answer at the second ask, so the second didn't wait; `_ask` now reads the saved decision after each pause. To try once more before closing.


**Raised by the person.** Asked to remember something, Posty asked for approval, saved it ("Saved for Posty"), then called the same tool again without asking. **Approach:** find from the chat's run why the tool ran twice (a replayed approval, as fixed for skills in item 17's "one approval flow", or the model calling it again), and make a repeat of the same save a no-op. Tied to 63 for where it's stored. **Done when:** a test where the fake model calls `remember` twice saves once and asks once.

## 61. Full screen: new chat opens Settings, then Minimize stops working (bug)

**Fixed 2026-12-02** (`75889e7`): full screen has the panel's chat picker, and `/new` and New chat stay full screen. Kept for the history.


**Raised by the person.** In full screen, `+` (new chat) or `/new` opened Settings instead of a new chat; after that, Minimize and the other header buttons did nothing. **Approach:** reproduce in the full-page chat (the 2026-12 look changed the header and the minimized bar), then fix with an e2e. **Done when:** `+` and `/new` in full screen start a new chat, and Minimize works after.

## 62. "Permission denied (errno 13)" with full computer access on

**Fixed 2026-12-01** (`c84b341`): the path was a folder (an Obsidian vault), and Windows answers reading a folder as a file with errno 13. Reading a folder now says it's a folder and to list it. Kept for the history.


**Raised by the person.** In a new chat, reading a file failed with errno 13 although full computer access was on. **Likely cause:** macOS protects Desktop, Documents, Downloads and other folders until the app is given access in System Settings › Privacy & Security (Full Disk Access or Files and Folders); NexusAI's own switch can't grant that. **Approach:** confirm with the path that failed; turn errno 13 into a plain cause ("macOS hasn't given NexusAI access to this folder; allow it in System Settings") with the guide page saying how. **Done when:** the failure says what to do, in a test.

## 63. Memory: what's stored where (`/remember`, instructions, learned notes)

**Raised by the person.** `/remember` lands in the Mail agent's learned notes (`agent/mail/learned.md`); `remember`, `save_preference` and `update_memory` write three places; what the person said themselves shows under "What it knows" with "Is this true?", as if it were guessed. Auto-learned and told-by-you should be apart. **Planned:** `docs/MEMORY_AND_RULES_PLAN.md` (2026-12-03): Rules, Facts and Signals, one table each, and a receipt of what each run was shown. **Waiting for the person's go.** **Done when:** as that plan says.

## 64. Files Posty makes are links in its answer

**Built 2026-12-22:** the tools give the link with the result, and `system.md` says to use it.

**Raised by the person.** Documents and artifacts Posty writes aren't linked in its reply, so they're hard to find. **Approach:** the file tools return a link to what they made, and the shared `system.md` says to link files made in the answer (links open since item 50). **Done when:** an answer that made a file links it, on the fake model.

## 65. Interactive charts and dashboards as local artifacts (later)

**Asked by the person.** Posty makes an HTML artifact with charts or a dashboard, kept under Home and opened in the app. **Approach:** the reader shows HTML in a sandbox today (item 50); decide whether scripts may run there (a separate sandboxed origin), and add a skill for making them. **Done when:** "make a dashboard of my mail this week" makes one that opens and works in the app. **Planned together with** 126 (the Widgets page) and 86.

## 66. Say in the chat when an approval setting changes mid-chat

**Asked by the person.** A permission turned on or off in Settings may not apply to a chat already running. **Approach:** check whether a running chat reads permissions per call (then nothing to fix but saying so) or at its start; either way, a thin line in open chats ("Run commands now asks") when one changes. Mockup first. **Done when:** changing a permission during a chat shows the line and applies to the next tool call, in a test.

## 67. Notifications: Mark all read and Clear all wrap onto two lines

**Raised by the person.** In the notifications panel the header holds the title, the sound switch, Mark all read and Clear all in one row, and the two buttons wrap. **Approach:** icon buttons with tooltips, or a ⋯ menu, to the 2026-12 look; mockup first. **Done when:** the header fits on one line at the panel's width.

## 68. A better harness: subagents and long-running tasks (A of `docs/SUBAGENTS_RESEARCH_MESSAGES_PLAN.md`)

**What:** general harness capabilities, like Claude Code's, for every agent: subagents (an agent gives work to itself as parallel child sessions); long-running tasks that keep a plan and checkpoints, can be paused, stopped, continued with a steering note and run on a schedule, continue in fresh runs from their saved state, and survive restarts; budgets in tokens (per task tree, per task per day, per agent, daily cap); MCP notifications as events; `@agent` staying with that agent. **This iteration's focus.**
**Why:** agreed 2026-12-06. Research and other long jobs need it; managing NexusAI from the research kit's outside orchestrator was fighting the harness. With this, research is only an MCP and a skill. Sticky `@agent`: a message after `@computer` going back to Posty confused the person.
**Today:** `team_assign` refuses assigning to yourself; task states have no paused, no plan, no checkpoint; `max_running_sessions = 3` app wide; the MCP client ignores notifications; `route()` addresses one message only.
**Approach:** plan Part A (A1–A8). No mockup needed (existing components, decided 2026-12-06).
**Open questions:** plan "Open questions" 1–3.
**Done when:** the plan's A8 scenario passes on the fake model.

## 69. Research on the harness (B of `docs/SUBAGENTS_RESEARCH_MESSAGES_PLAN.md`, on hold since 2026-12-06)

**What:** research as an add-on: the research engine runs as its own service with its own viewer (driven by its MCP backend); its MCP gains lead tools; a plugin brings the `@research` agent and its skills; everything else (long task, subagents, budgets, pause/continue) is item 68.
**Why:** agreed 2026-12-06: research should be just adding an MCP and tools.
**Today:** the `research-engine` branch (41 commits ahead of `main`, 3 real runs reported) has the engine, viewer and a worker-only MCP, plus an in-process NexusAI module to be removed.
**Approach:** plan Part B.
**Open questions:** none blocking; one real run needs the person's go (spends the allowance).
**Done when:** as the plan's Part B says, and the branch merged into `main` (fix the `.claude/launch.json` conflict).

## 70. Messages core, room sessions and Posty Tag, for any messenger (C of `docs/SUBAGENTS_RESEARCH_MESSAGES_PLAN.md`)

**What:** a general messages core: source plugins (Knox, Telegram, WhatsApp, Teams, …) declare their transport, capabilities, identity and mention style, and meet the core only at `messages.ingest` (and optional `messages.send`); the store handles duplicates, edits and deletes; tags are detected at ingest (durable `message.tagged`); rooms are `room` sessions on the Sessions page (pinned + 10 most active, under the agent sessions, unread count, tag marker, source icon); AI off per room by default; typing in a room goes to Posty; Posty Tag runs Posty when the person tags it and records a task when someone tags the person.
**Why:** agreed 2026-12-06: Claude Tag-like help on Knox first, and the same design must carry Telegram, WhatsApp and others.
**Today:** first build done 2026-12-06 (see the top of this file). Before it: nothing; `watchdog` is already a dependency (documents); mail's ingest, search and "Kept from the AI" are the pattern to follow.
**Approach:** plan Part C, tested on a fake source that can act like any messenger (C8). First build is engineering only (no "kept ready" results, C7 later). Plain-text search, no index during beta. No mockup needed.
**Open questions:** plan "Open questions" 4–5.
**Done when:** the plan's C9 checklist passes.

## 71. Knox source plugin (D of `docs/SUBAGENTS_RESEARCH_MESSAGES_PLAN.md`, later)

**What:** the official, company-published Knox skill (unchanged) as the collector, plus our mapper into `messages.ingest` JSONL (`transport: inbox`, no `send`, company installs).
**Why:** to bring real Knox rooms into item 70.
**Today:** the person exports Knox data with that skill; no sample in the repo.
**Approach:** plan Part D, after item 70.
**Open questions:** **needs from the person:** a sample of the skill's output (fake names and text, real field names) and how it's run.
**Done when:** real Knox rooms show and tag correctly on the company machine.

## 72. Modules reach into each other's stores (from the code review, 2026-12-07)

**What:** decide whether modules keep importing each other's internals, or go through commands and queries as `docs/ARCHITECTURE.md` §1 rule 3 says, and make the docs and the build check say the same as the code.
**Why:** the 2026-12-07 review found the agent module calling the messages store directly (`rooms.py`, the `messages_*` tools in `tools.py`), including `queue_send`, which writes the messages outbox. Checked against the whole backend: this isn't new. About 23 module pairs do it (agent→mail 42 imports, mail→agent, models→agent, documents→mail and more). `import-linter` only checks that layers run one way (`api → modules → kernel → contracts`); nothing checks module-to-module imports, so ARCHITECTURE.md §5 "import-linter fails the build if a Python module imports another module's internals" isn't true today.
**Today:** works; no bug comes from it. The cost is that a module's tables and functions can't be changed without checking every other module.
**Approach:** not agreed. Two directions: (a) write the real rule down (modules may call each other's public functions; writes to another module's tables go through its commands) and check that one with import-linter; (b) move cross-module calls to the bus, module by module, starting with writes such as `queue_send`.
**Open questions:** which direction; whether reads may stay direct.
**Done when:** ARCHITECTURE.md and `pyproject.toml`'s import-linter contracts describe and enforce the same rule the code follows.

## 73. Messages from history start Posty and send notifications (bug, found 2026-12-07)

**Status, 2026-12-22: built** (step 1 of `WAKEUPS_AND_TODOS_PLAN.md`; `tests/test_message_wakeups.py`). A plugin marks its history with `first_import: true`; Matrix's is everything up to its first finished sync; anything sent before the source was connected counts as history too. The day is `messages.wake_within_hours`. Sources connected before this count as set up.

**What:** a message stored for the first time only sets anything off when it's new. Messages a plugin brings in from history are tagged as usual (so filters and search work), but nothing runs and nobody is told.
**Why:** found 2026-12-07 while checking what happens when the person or Posty is tagged. Ingest doesn't tell an old message from a new one. When a source first imports a room's history, every old "@posty …" the person ever wrote starts a Posty run, one after another in that room's chat, and every old mention of the person or their team sends a notification.
**Today:** `modules/messages/store.py` `ingest()` emits `message.tagged` for every message stored for the first time (`_events`), whatever its `sent_at`, and `_notify` sends one notification per room per batch for `mentions_me`/`mentions_my_team`. `modules/agent/rooms.py` `on_tagged` runs Posty for `mentions_posty` whatever the room's AI level. `IngestBatch` (`contracts/messages.py`) has no history flag, and `docs/MESSAGES_CONTRACT.md` says nothing about history.
**Approach:** keep tagging history; record its tags in `agent_room_decisions` as "from history: shown, nothing runs" and send no notification. "History" means sent before the source was connected, or older than a set age (config), or in a batch the plugin marks as history. One general check at ingest, so every messenger gets it.
**Decided (the person, 2026-12-22):** a source's first import wakes nothing and notifies nobody, however new its messages. After that, only messages sent less than a day ago do, so an overnight gap is caught up in the morning and five days away isn't. Nothing runs twice. See `WAKEUPS_AND_TODOS_PLAN.md` §6.
**Done when:** a test with the fake messenger imports a room's history containing the person's @posty and mentions of them: no run starts, no notification is sent, each tag has its "from history" decision, and a new @posty after the import still runs. The contract doc says how a plugin marks history.

## 74. Posty says "nothing needs you" without searching (eval, 2026-12-14)

**What:** asked "What needs my attention today?", Posty answers from the list of waiting matters alone; when that's empty it says nothing needs the person, and never searches recent mail.
**Why:** the team eval's route-default case misses the customer escalation in 3 of 3 runs on 6 Luna, at today's prompts and at the two commits before them (`backend/evals/results/2026-12-14-*-team-core.json`). In real use an unjudged email (new, or kept from the AI's judging) is missed the same way.
**Today:** the lead's prompt (`builtin_plugins/nexusai/agents/session.md`) gives it the matters summary; nothing says an empty list isn't the whole picture.
**Approach:** before saying nothing needs them, look at mail since the last brief (search_mail by date), and say what was found or that the search came up empty. Prompt first; a tool-side hint only if the prompt alone doesn't hold.
**Open questions:** how far back to look (since the last brief, or today).
**Done when:** route-default passes 3 of 3 on 6 Luna and 6.1 Terra, and a fake-model test shows the search happens when matters are empty.

## 75. Posty acts on its own reply when it comes back from the messenger (bug, reported 2026-12-22)

**Status, 2026-12-22: the guard is built** (step 1 of `WAKEUPS_AND_TODOS_PLAN.md`; `modules/messages/echoes.py`), for shapes (a) and (b). Under another sender, text alone counts only from 40 characters and with no new words around it but a quote, so someone's own "Thanks" stays theirs. **Still open:** the cause on the real messenger, and (c), the bridge handing the original ask over again under a new event id, which this doesn't cover. Known limits, both only without the transaction id or the send's `event_id`: an echo whose text the messenger changed, and a short one (under 40 characters) under another sender. Either can start Posty if it names the person and that switch is on.

**What:** a message Posty sent into a room must never start Posty when the messenger hands it back.
**Why:** reported by the person from the real messenger, in a **group**: Posty replied, the reply came back through the sync, and Posty started acting on it (they cancelled the run; the send wasn't seen as failed). It can loop, send again into a shared room and spend the allowance.
**Today:** Posty sends as the person, so its reply comes back as the person's own message. The only thing that marks it as Posty's is `client_id`, read from the echo's `unsigned.transaction_id` (`modules/messages/matrix.py`); `tags.py` `tags_for` stops there, but only when the sender is the person. `MatrixReader.send` ignores the `event_id` the send returns. **How it happened (the person, 2026-12-22):** they asked Posty to list the group's participants, and the reply listed them with ids, the person's own "@id" included. Posty has no account of its own: it always replies as the person. A message seen as the person's own never gets `mentions_me`, and the real handoff has `agent_user_ids` empty and `person_user_id` set to the person's id (checked by the person 2026-12-22), so the participant list alone can't have started Posty as the person's own message. What's left, told apart by the text that started the second run in the room's Posty chat: (a) it begins with "Via": the echo's sender didn't match `person_user_id`, so it was tagged `mentions_me`; (b) it begins with "@posty" and has the reply under it: the quoted ask came back above the reply, with no transaction id; (c) it's only the original ask: the bridge handed the same message over again under a new event id. (c) needs its own fix, since matching sent replies doesn't cover it. Run against `tags_for` for a group (2026-12-22):
- A plain "Via … Posty" reply starts nothing, with or without the id.
- With no id it does start Posty when the text begins with the quoted ask ("@posty …" above the reply; `matrix.py` only strips quotes written as "> "), when it carries a mention of Posty's id, or when the Via line is off and it begins with "Posty".
- Even with the id, an echo whose sender isn't the person's id and that mentions the person is tagged `mentions_me`, which starts Posty where that trigger is on.
- The id may also come only on a later copy: the first copy starts Posty, the later one marks it sent.
**Approach:** don't depend on the bridge alone, and check before any tag is decided, whoever the sender seems to be. Keep the `event_id` the send returns on the outbox row and match the echo by `client_id` or that id; otherwise match a recent unconfirmed send in the same room whose text the message contains (a quote may come first). A match is Posty's own: marked sent, starts nothing. Not by the Via line: it can be switched off, and a person can quote it.
Ignore the person's own id in `agent_user_ids` when the handoff is read (log it), and say so in `docs/MATRIX_BRIDGE_README.md`: with no separate Posty account the list stays empty.
Also: Posty writes people's names without "@" in what it sends, unless asked to tag them, so listing people doesn't ping the whole group.
**Clue (the person, 2026-12-22):** the second run was in Plan mode. `rooms.mode_for` gives `mentions_me` the room's `behalf_mode` (Plan by default) and `mentions_posty` its `direct_mode` (Auto by default), so unless that room's own-ask mode is Plan too, this points to (a). The person is inspecting further and will report back; don't settle the cause before that.
**Open questions:** which of (a), (b) or (c) it was; what the real echo looks like: its sender, `transaction_id`, `m.mentions` and first line (the stored message's `raw` has all of them).
**Done when:** fake-homeserver tests get a sent reply back in each shape above, one of them a participant list with the person's own id, in a group and in a `bot` room, before the send's answer and twice: no run starts and it's marked sent once. The person asking Posty in their own words afterwards still starts it.

## 76. Models see images: Gemini first, then browser use

**Built 2026-12-23, steps 1 and 3 of** [`docs/IMAGES_PLAN.md`](IMAGES_PLAN.md) (its status says how they differ from the plan): pictures attached in chat, and browser screenshots the agent asks for, on ChatGPT, Claude and Gemini. **Left:** a real try with Gemini 3.8 Flash on the company account (does Code Assist take a picture in a message, and inside a tool's answer?); then pictures in mail and documents, scanned PDFs, and the internal server.

**What:** pictures reach the model as pictures. First on Gemini, for images the person attaches or that are in mail and documents. Then for browser use, so the Computer agent sees a screenshot of the page and not only its text.
**Why:** asked by the person 2026-12-22. Seeing the page should improve navigation where the text alone isn't enough: icons with no name, canvases, maps, charts, pop-ups in the way.
**Today:** no image is sent to any model. `modules/agent/providers.py` and `gateway.py` carry text only, the browser server's image answers are set by `--image-responses` in `modules/connectors/local.py`, and the browser-use skill is written for no vision.
**Approach, to plan:** one image part in the model request, sent only by models that can see, with Gemini first and the text way kept for the rest. In the browser, text first and a screenshot when it's needed, since images cost more tokens.
**Open questions:** masking works on text, so a picture could carry sensitive data out unmasked: what may be sent, and does it ask? Which other models come after Gemini? How long are pictures kept, and do old ones leave the context?
**Done when:** Gemini answers about an attached picture; browser tasks that fail on text alone pass with a screenshot; a model that can't see works as before.

## 78 to 83, 89 and 90: built

Copied in from the person's own copy on 2027-01-02, as done: **78** wait once for a mail or message; **79** Back button in the Windows app; **80** Posty keeps what it finds out; **81** Posty finds the hint in memory; **82** see what Night shift did; **83** Gemini's error 400 (fixed 2026-12-28, not confirmed on the machine where it happened); **89** "Fix it" on the documents notice; **90** Posty acts on its mode when it sends (the approvals change replaces those modes with Ask and Auto).

## 84. Loom takes too many tool calls and finds the same things again

**Still open** (checked 2027-01-02). Keeping and finding what it learned is built (80, 81). Left: count the tool calls of a few usual tasks, first and second time.

**What:** Loom does a job with fewer tool calls, by keeping what it found and looking there first. With nothing there, it carries on as usual.
**Why:** the person (point 10, made clear 2026-12-25): it's about Loom itself, which seems to look up things it already knew. Speed comes from storing findings and checking memory for the task first.
**Today:** what Posty finds isn't used in the next chat (80), and memory's suggestions are left out of a search (81), so each chat searches again. Tools called in one reply already run at the same time (checked with two at once). How many calls a usual task takes hasn't been measured.
**Approach:** 80 and 81 first, as one piece of work. Then count the tool calls of a few usual tasks, first time and second time, and look at what's still repeated.
**Also seen, not what was asked:** controlling Windows apps takes a new Snapshot after every click (`windows-use/SKILL.md`), so at least two model calls an action, and calls to one built-in integration take turns (`connectors/local.py`, `_Held`).
**Done when:** the same task asked in a second chat takes clearly fewer tool calls than the first, before and after written down.

## 85. To-dos from the person's own replies in a room

**Still open** (checked 2027-01-02). Mentions suggest to-dos; the person's own promises don't yet.

**What:** "I'll send it by Friday", written by the person in a room, becomes a suggested to-do for that room.
**Today:** built: mentions suggest a to-do with its room, message and who asked, and To do can filter by room or pin one as a group (NY-11, NY-12). Mentions do this only where the room's "someone mentions me" switch is on (`on_me`, off by default). The person's own messages (`from_me`) start nothing unless they call @posty.
**Approach:** a cheap check in code for a promise in the person's own message, then the same path as a mention: suggested, never added by itself. A later reply such as "sent" marks it as looking done.
**Open questions:** should the mention switch be on by default? Reading every reply costs model runs.
**Done when:** with the fake messenger, a promise suggests one to-do, small talk suggests none, and "sent" offers to tick it.

## 86. A built-in skill for designing widgets

**Still open** (checked 2027-01-02). No such built-in skill. Goes with 65 and 126.

**What:** a skill Posty loads to make good-looking panels, charts and small dashboards.
**Today:** none of the built-in skills covers it; Posty can make panels. Interactive HTML is item 65.
**Approach:** one skill with the app's own colours, spacing and chart rules, and a few examples; build it with item 65.
**Open questions:** does "widget" mean panels in the app, HTML pages, or both?
**Done when:** "show my mail this week as a chart" gives one that fits the app in light and dark, on a small model.

## 87. Check first, then answer

**Still open** (checked 2027-01-02). One piece of work with 103 and 74.

**What:** facts about the person's work, and anything that may have changed, are looked up before Posty answers. What couldn't be checked is said to be unchecked.
**Today:** Posty can cite only what the run really read, and a quoted passage must be in the document (`citations.py`, `proof.py`). An answer with no citation passes unchecked, and the prompts have no rule against answering from the model's own memory. Item 74 is one case of this.
**Approach:** a short prompt rule, then a check in code: a reply that states facts about mail, files, dates or current events when nothing was looked up goes back once, as `PromisedMemory` does. Greetings, writing help and sums are left alone.
**Done when:** with the fake model an unchecked factual answer goes back once and a greeting doesn't; the eval cases for made-up answers improve (spends allowance, so ask).

## 88. Later: a knowledge graph from Night shift, and A2A

**Still open** (checked 2027-01-02). Neither is built. Later.

- **Knowledge graph:** Night shift saves separate notes. People, projects, files and decisions aren't linked, except through matters and their links. Start with links between notes, people and matters, in the tables there are; decide on a graph only once 80 to 82 work and there are notes worth linking.
- **A2A (agents of other apps):** no code. Other apps can already use NexusAI through MCP (`NEXUSAI_MCP_PLAN.md`), and `AGENT_HARNESS_PLAN.md` keeps task states close to A2A's. Needs a real agent to connect to, a switch in Integrations (mockup first), and the security review.

## 91. Memory: what the benchmark shows, for later (2026-12-27)

**What:** make Posty better at using what it was told and what it found before. The report: [`docs/MEMORY_FINDINGS.md`](MEMORY_FINDINGS.md).
**Why:** memory is the weakest part of the benchmark: 1 of 3 train samples and 0 of 2 test samples passed. The person asked to note it and take it up later (2026-12-27).
**Found:** with memory Posty knows what it was told 79% of the time, without it 17%. Of 21 misses on the train set, 8 are one question that needs search by meaning, which the benchmark switches off, and 4 are a change the person told it that wasn't saved (fix merged, not yet run on the train set).
**Approach:** run the train memory samples again on the newest code (ask first, it spends allowance); give the benchmark search by meaning; trace the misses nobody has explained. Belongs with 80, 81 and 84.
**Done when:** the train memory samples pass three times in a row, and nothing was changed because of the test set.

## 92. Posty's own tools for other agents, by group (parked 2026-12-28, next after the small and urgent fixes)

**What:** the Front desk offers Posty's own tools in place of its own, in groups the person switches on for each agent. Its page shows only the groups, each opening to a tick per tool.
**Why:** the person's aim (2026-12-28): later NexusAI is fully driven over MCP, with the same tools Posty uses.
**Moved up by the person, 2027-01-01:** "expose loom as mcp for other agent apps … like we discussed to have module wise exposure like mail, messenger, task". It comes after the small and urgent fixes, and the groups they name are mail, Messenger and tasks.
**Where the branch stands** (checked 2027-01-01): it has Mail and Messenger but no Tasks group, and `main` has only a tool to list tasks. It's 27 commits behind `main`, and a trial merge, not kept, shows clashes, so it's brought up to date first. It also changes `tools.py` and `policy.py`, which Posty uses: check that what Posty is sent stays the same, or that part waits for the evals.
**Today:** the Front desk has its own mail and task tools, with folder and date limits. `list_documents` and `read_document` already have Posty's names and inputs, so connected agents won't notice the move.
**Built, not merged:** branch `claude/front-desk-posty-tools`, only on the Mac, not on GitHub, with Mail and Messenger. `modules/agent/outside.py` runs a tool as a chat would, `GROUPS` in `modules/mcp_server/module.py` names each group's tools, and `docs/NEXUSAI_MCP_PLAN.md` there says how it works. Reading tools come on with their group; those that change or send something start off, and ticking one is the person's yes. Claude Code used it over stdio and HTTP on made-up mail. The picture of its page is `docs/design/front-desk-tools.png` on that branch. Its full tests weren't run, and its migration (`mcp_server_005`) must be numbered again if another came first.
**Open questions:** does the page look right (the person parked it without saying); how a search treats Kept private, together or Read by Posty first; whether folder and date limits and masking go, as on the branch; what the Tasks group holds (reading, adding, ticking off, reminders too); Documents and matters as further groups.
**Done when:** another agent does with mail and messenger rooms what Posty can, by the switches on its page, and the old mail and task tools are gone.

## 93. Today: two halves, no "last successful brief" line, better dividing lines (asked 2026-12-28)

**Done 2027-01-02:** halves one above the other, short lines that don't meet, the stale line removed (a failed attempt still says so). Row NY-32.

**What:** three changes to the Today page, for later:
1. No "Last successful brief. A newer brief is not available yet." line at the top.
2. The page in two halves, with the divider at the half: the brief in the first, the tasks and Through the day in the second.
3. Dividing lines, horizontal and vertical, in the tasks part that look more beautiful, perhaps in another modern style.
**Why:** the person's words: the second half's separator now sits at a random place.
**Today:** `today/TodayScreen.tsx` shows the line from `prep_freshness`. `letter/TwoDays.tsx` draws the horizontal line (`border-t`) right after the brief, so its place moves with the brief's length, and the vertical one (`day-divider`) between Your day and Posty's day.
**Approach:** mockup first, as still pictures: the halves, with a short and a long brief, and a few styles for the lines. Build only the one the person picks.
**Open questions:** halves one above the other (the likely reading, since the line it's about is horizontal) or side by side; what a brief longer than its half does; whether the line for a failed attempt goes too.
**Done when:** the divider stays at the half whatever the brief's length, the line is gone, and the person has approved the look.

## 94. A bigger search window (asked 2026-12-28)

**Done 2027-01-02:** 760px, 10 mail and 8 document results.

**What:** the window Search opens (`features/search/SearchBox.tsx`, `Palette`) can be bigger.
**Today:** it's as wide as a small dialog, 480px (`w-dialog` in the `palette` shape of `primitives/Dialog.tsx`).
**Approach:** a width of its own in the theme, so other dialogs stay as they are, with room for more results and longer lines. Mockup first, as a still picture.
**Done when:** the person has approved the size, and it still fits a small window.

## 95. Posty knows its wake-ups and can open the chats they ran in (asked 2026-12-29)

**What:** in a fresh chat, Posty knows which wake-ups it has, and when it needs what one of them did, it can open that chat and read it.
**Why:** the person's words: "so that posty really knows what's happening".
**Today** (read in the code 2026-12-29, not tried on a model):
- **It can see:** wake-ups still to come, running, missed or failed, from every chat: time, purpose, status and the chat's title (`list_wakeups` with `all_chats`, `work_tools.py`). A routine's last five runs with their summaries (`list_routines` with its id). A task and its steps (`read_item`). Chat titles and status (`read_database`, table `agent_sessions`).
- **It isn't told:** nothing about wake-ups comes with a new chat. `list_wakeups` isn't among the tools Posty starts with (`LEAD_SHOWN`, `tools.py`), so it has to think of looking for it with `find_tools`.
- **Missing:** a finished wake-up is left out of the all-chats list, though the Routines page has them (`wakeups.finished`). The list gives a chat's title but no id to open. No tool reads another chat's words: `read_chat_steps` reads only its own chat, and `read_database` can't see `agent_turns` or `agent_parts`. What a chat found reaches a new one only if it was saved to memory, a task or a file.
**Approach:** let `list_wakeups` show the last finished ones too, each with its chat's address; let `read_item` open a chat by that address, giving what was asked and the final answers, not every step; and one short line in a new chat when something is waiting or ran lately. The same reading then serves routine runs and task chats.
**Open questions:** any past chat, or only those of wake-ups, routines and tasks (any is suggested, since a wake-up runs in an ordinary chat). Room chats hold other people's words: they shouldn't reach past themselves, as now, and what's read from any chat comes back as untrusted data.
**Done when:** in a new chat, "what did the 9 o'clock check find?" is answered from the chat it ran in, with a link to it; a room's chat can't read the others; and scripted tests cover both.

## 96. Today: drag a to-do between Your day and Posty's day (asked 2026-12-29)

**Done 2027-01-02:** drag both ways, same actions as the menu; a handed task leaves Your day. Row NY-31.

**What:** on the Today page, drag one of the person's to-dos from Your day onto Posty's day to hand it to Posty, and drag one of Posty's tasks onto Your day to take it back.
**Why:** the person's words: "drag n drop your day todos to postys day … and vice versa".
**Today** (read in the code 2026-12-29):
- **The handing over is there** (NY-29): right-click a to-do for "Do it for me" and "I'll do it" (`useTodoActions.tsx`, `doIt` and `mine`; the command `tasks.hand`), with Undo. A task with its steps changes hands at once. One without them, or a reminder, opens a chat where Posty first works out what it needs.
- **Dragging is there elsewhere:** a row on the Tasks page is dropped on a day (`TODO_DRAG`, `TodoRow.tsx`).
- **Missing:** the lines in the two columns can't be dragged or dropped on (`today/letter/TwoDays.tsx`).
- **In the way:** Your day lists every to-do for today, whoever does it, so a handed one stays there. Posty's day is made of runs and wake-ups, so a handed task shows there only once it has one.
**Approach:** dropping does the same as the menu, through the same two actions, so there's no second way to hand over. The column lights up while something is carried over it, and the right-click menu stays for the keyboard. Decide where a handed task stands first, then a mockup as a still picture. Take it up with 93, which changes the same part of the page.
**Open questions:** does a to-do leave Your day when it's handed over (suggested: yes, so it's in one place); what a drop does when Posty needs to ask first (suggested: the chat opens, as from the menu); routines, single wake-ups and finished lines (suggested: they can't be dragged, since there's no to-do to take over).
**Done when:** a to-do dropped on Posty's day is Posty's and shows there, one dropped on Your day is the person's again with its steps kept, both have Undo, and it has a row and a check in the core list.

## 97. Messenger: Posty answers as a reply, and a reply to it wakes Posty without a tag (asked 2026-12-29)

**Agreed model (2027-01-02, not built):** [APPROVALS_AND_MESSENGER_PLAN.md](APPROVALS_AND_MESSENGER_PLAN.md), "Replies and forwarding". It is newer than what follows: Posty's playbook judges whether a reply is meant for it.

**What:** in a room, Posty's answer is posted as a reply to the message that asked. When the person replies to that answer, Posty carries on without "@posty". It stays silent when the reply is meant for others, such as "somebody check this answer".
**Why:** the person's words: "if i again reply to it without tag then we can allow posty trigger to work", but "posty should be so intelligent that it should not reply based on the context". They called it tricky.
**Today** (read in the code 2026-12-29, not tried on the real messenger):
- **Sending a reply is half there:** `messages_reply` takes `reply_to`, and it goes out as a Matrix reply (`matrix.py`). But it asks for the message's source id, and Posty is only shown numbers ("#42", `store.line`), so nothing makes its answer a reply.
- **Only a tag wakes it:** the person's own message starting with "@posty" or "posty", or anything in a bot room (`tags.py`, `tags_for`). What a message replies to isn't looked at.
- **What it can build on:** what Posty sent is known once it comes back (`chat_outbox`, `echoes.py`), and a reply's target is stored (`chat_messages.reply_to`). An open task already finds a colleague's answer that way (`task_runs.py`). A short yes-or-no question to the model is there too (`wait_checks.py`).
**Approach:**
1. The app itself makes the answer a reply to the message that started the run, so the model has no id to fill in. If Posty answers another message, it gives its number.
2. The person's own reply to a message Posty sent is noticed in code. A tag still always works. Someone else's reply never wakes the person's Posty, as now (MG-15).
3. For a reply without a tag, one short question to the model: "Is this meant for Posty?", with Posty's message and the reply. When it's unsure or the question fails, Posty stays silent, since a tag always works (the coordinator's suggestion, not the person's).
**Open questions:** does the company messenger show replies and hand back which message was answered (to check first; without it, step 2 can't work); does a reply without a tag follow the room's @posty switch (suggested: yes); does Posty's silence show in the room's chat in NexusAI (suggested: a quiet "Not for Posty" line, so a wrong guess can be seen).
**Watch for:** Posty sends as the person, so its own reply coming back must never count as one of theirs (75).
**Done when:** on the fake server, Posty's answer is a reply to the ask; the person's follow-up without a tag starts one run in the same chat; "somebody check this answer", a thank-you, a colleague's reply and Posty's own message coming back start none; and a set of made-up replies measures how often the question is right (ask first before running it on the real model).

## 101. The token limits are hard to find, and the budgets card is gone (asked 2026-12-29)

**Built 2027-01-02** (PR 77): the limit for each agent is off by default and beside the daily limit. Left: the leftover Budgets code, and Settings wording elsewhere.

**What:** the person can find and change what the agents may spend, in one place.
**Why:** the person's words: "Where did the token budget adjustment go? I cannot find it".
**Today** (read in the code and looked at on 4000 and 4001, 2026-12-29):
- **The daily limit for all agents is still there,** but well hidden: the name at the bottom left › Back office › Usage › Daily limit, under the meters. It works: past it, every model call stops until the next day (`gateway.daily_cap`). It stood at 50,000,000 on 4000 and 4,000,000 on 4001.
- **The Budgets card is gone** from Posty › Agents › How they think: tokens for a task, for a long task in all, and for a long task a day. Taken out on purpose on 2026-12-14 (`9946a725`), when tasks stopped having a budget of their own.
- **Left behind by that:** a daily budget for long tasks saved on the card before then still goes on every new long task that names none (`team._insert`), with no screen to see or change it. The saving, the client hooks and the `budgets.*` words are still in the code, unused by any screen.
- **A second limit no screen shows, and it stops subagents** (the person, 2026-12-29: "the daily limit is off, still subagents were not running and said 10M budget is over"). Each agent's background work may use 10,000,000 tokens a day (`agent_tokens_per_day` in `defaults.toml`, was 0 until `9946a725`). It's apart from the daily limit, so that switch doesn't touch it, and there's no setting or environment variable for it. Read in the code, not reproduced:
  - Past it: "Posty has used its 10,000,000 tokens for today. Background work waits until tomorrow." (`monitor.over_daily_cap`). A subagent is the same agent, so all of Posty's subagents share Posty's 10,000,000, and Posty's own chats use it up too. Every step counts the whole context again, cached or not.
  - Only what the person types still goes. Subagents, tasks, routines and wake-ups wait. "Tomorrow" is midnight UTC, 5:30 in the morning in India.
  - The held run also holds other agents' background work, tried again after 1 to 15 minutes (`triggers.hold_for_model`), though they have tokens left.
  - The notice for it is off by default (`token_alerts`), and its hint says such alerts are "always on the agent map", but no screen draws them.
- **Wrong words:** the switch's hint says "Off." while it's on; the message at the limit says "Raise it in Settings"; the guide (`pages/agents.md`) still sends people to the Budgets card, and `pages/settings.md` says the daily limit is off by default, though it starts at 50,000,000.
**Approach** (a suggestion): keep the daily limit in one place that's easy to reach, let Settings search find it by "token", "budget" and "limit", and link to it from the message at the limit. Remove what's left of the Budgets card, the saved daily budget included, or bring the card back. Put the words right. Mockup first.
For the limit for each agent (decided by the person, 2026-12-29): off by default, and shown beside the daily limit. The rest is suggested: one agent at its limit holds only itself; the message says where to raise it, and raising it lets the waiting work carry on at once.
**Open questions:** where it belongs (Settings, or Posty › Agents); whether task budgets come back (suggested: no).
**Done when:** the person finds both limits without being told where, with the daily limit off and none set for an agent its subagents run past 10,000,000 tokens (a scripted test), no saved budget applies unseen, and the app's words and the guide say the right place and state.

## 102. Clean up dead code and leftovers of earlier versions (asked 2026-12-29, for later)

**What:** find what earlier versions left behind, such as code nothing uses, settings no screen shows and old ways of doing what a newer one does, and take it out.
**Why:** the person's words: "i think there are lot of dead or prev code still left out to cleanup". It isn't only untidy: some leftovers still act, so the app does things no screen explains.
**Found so far** (examples from other items, not a full search):
- **Still acting, with no screen:** the daily budget for long tasks saved on the removed Budgets card, and the limit of 10,000,000 tokens a day for each agent (both in 101).
- **An older setting beside its newer one:** the room's "AI in this room" level (`ai_level`), next to the On @Posty and On @you switches (98).
- **No longer used by any screen:** the Budgets card's client hooks (`useBudgetSettings`, `useSaveBudgetSettings`) and words (`budgets.*`), and the old agent map's words (`map.*`) in `en.json`.
**Approach:** a list first, for the person to look at, in three groups: used by nothing, still acting unseen, and two ways of doing one thing. Then small steps, one area at a time. 98 and 101 fix their own leftovers; this item is for the rest.
**Watch for:**
- Check that nothing uses a piece before removing it: screens, the backend, agents' tools and prompts, plugins, the Front desk, the desktop app, scripts, tests, and names put together while running, which a plain search misses.
- Existing people's data and settings survive. Database migrations stay, since they only go forward. A saved choice moves to the setting that replaces it, and old links and old Homes still open.
- `archive/` is old work kept on purpose; it isn't part of this.
**Done when:** the person has seen the list, what they agreed to is gone, every setting that acts can be seen and changed on a screen, a Home from an older version opens with its data and choices kept (a test), and `make check` and the core checks pass.

## 103. Posty tells the truth: no made-up answers, and it says when it didn't find something (asked 2026-12-30, for later)

**What:** make Posty more reliable. It never makes an answer up. When it can't find something it says so, with where it looked, and what it says it did is what happened.
**Why:** the person's words: "make posty more reliable. Make it Stop hallucinating and if some answer is not found instead of making it up … it needs to say truth."
**Today** (read in the code 2026-12-30; no example from the person yet, and nothing tried on a model):
- **Sources are checked, sentences aren't.** An answer can only cite what that run was shown (`citations.py`), and quoted words from a document are looked up in it (`proof.py`). But a source Posty wasn't shown is dropped without a word, and the sentence it stood behind stays, looking like any other.
- **After several mail searches with nothing new, the tool tells Posty to say it isn't in their mail** (`tools.py`). Nothing checks that the answer does. The shared prompts (`system.md`, `conversation.md`) have no general rule to say "I couldn't find it" instead of guessing.
- **Small measures exist:** `files_eval.py` has one question its file doesn't answer, and `memory_eval.py` two that no mail holds. Neither covers a wrong claim about something Posty did.
**Two known cases, each with its own item:** Posty says a message wasn't sent although it was, because the tool told it something untrue (98); and "nothing needs you" without searching (74). They show two causes to keep apart: Posty is told something wrong, or it fills a gap itself.
**Approach** (a suggestion):
1. Collect real examples first, and sort them by cause: a tool's wrong answer, too little searched, something found but misread, or made up.
2. Tools say plainly what happened: found nothing and where they looked, only part was read, failed, or done. 98 comes first here.
3. One short rule in the shared prompt: say only what was found or what the person said, mark a guess as a guess, and otherwise say "I couldn't find it" and where it looked.
4. In code: when a source is dropped because Posty never saw it, Posty gets one chance to correct the sentence before the answer is final, or it's shown as having no source.
5. Measure it: made-up questions with no answer in the mail, files or rooms, some with a near miss (the right person, the wrong date), and tools that fail. Count made-up answers, and also "not found" when the answer was there, so Posty doesn't just become timid. Ask first before running it on the real model.
**Open questions:** what the person saw made up (an example or two would show where to start); how a sentence without a source looks on screen (a mockup first); whether general knowledge is marked as not from their mail or files (suggested: yes, in a few words).
**Done when:** on the made-up set, Posty invents nothing and says what it couldn't find and where it looked, on the small model too; it still finds the answers that are there as often as before; it never says something was done, or wasn't, against what happened; and scripted tests cover a failed tool, an empty search and a dropped source.

## 104. Posty can get past website sign-ins, with a password and a one-time code, inside the company network (asked 2026-12-30, for later)

**What:** when a job needs a website that asks to sign in, Posty gets in safely, a password and a one-time code (OTP) included, on the closed company network.
**Why:** the person's words: "how to make sure that posty can sign into websites with password n otp inside secure corp network".
**Today** (read in the code 2026-12-30, not tried on a company site):
- **The person signs in, Posty carries on.** Posty may never type a password or a one-time code; it asks the person to do it in the Browser window (the browser-use skill, a rule in words, not enforced in code).
- **The sign-in is kept.** The Browser integration has a browser of its own (Edge on Windows) whose profile stays in Home, `system/browser` (`connectors/local.py`), so a site stays signed in for as long as the site allows.
- **It uses the company proxy** when the computer's proxy variables are set (`PASSED`).
- **Missing:** nowhere to keep a website's password for Posty, no way to give it a code, and a routine that meets a sign-in page has nobody there to sign in. Sensitive data isn't masked before it goes to the model yet (PV-4), so a password or code typed in the chat reaches the model.
**Approach** (a suggestion, safest first):
1. **Company single sign-on:** find out whether the Browser window can use the computer's own Windows sign-in or certificate, so many sites ask for nothing.
2. **A clean hand-over:** a sign-in page pauses the job, one notification opens the Browser window at that page, and the job carries on by itself once the person is in. A routine waits instead of failing, and can say the day before that a sign-in has run out, where the site shows it.
3. **Saved passwords, only if the company allows it:** kept in the computer's keychain, each tied to one site's exact address, and filled in by the app. The model only says "sign in here" and never sees the password, nor does a log or a screenshot.
4. **The code:** the person types it from their phone or token into a small box that the app fills in, again without the model. Reading codes from mail or messages, or making them in the app, weakens the second step, so only if the company's security team agrees.
**To look at:** the browser server the app already uses (Playwright MCP) has an option to work in the person's own running Edge or Chrome, where they may be signed in already (`--extension`, needs its browser extension), and one for a file of secrets (`--secrets`). Neither has been tried, nor checked against company rules.
**Watch for:** a page or a mail that tricks Posty into signing in at a look-alike address; the same tool used by a room or an outside agent (Front desk); wrong passwords tried again until the account locks (one try, then ask); the company's rules on saving passwords and on automated sign-ins.
**Open questions:** which sites matter first, and how each signs in (single sign-on, password, code by mail, phone or token); does the company allow saved passwords at all (ask IT first); are steps 1 and 2 enough (suggested: start there, since the sign-in is kept).
**Done when:** on a made-up site with a password and a code, a job and a routine both stop at the sign-in, the person signs in once, and the work carries on by itself, also after a restart; if passwords are saved, tests show none reaches the model, the logs, a screenshot or another address; and it has been tried on one real company site by the person.

## 105. Start a new chat room from Loom (asked 2026-12-30)

**What:** start a new Messenger room, with one person or a group, without leaving Loom.
**Why:** the person's words: "initiate new chat room from loom itself".
**Today** (read in the code 2026-12-30):
- **Rooms only come in.** Loom shows the rooms the messenger already has; nothing in the app or its messenger plugins' contract can make one (`matrix.py`, `docs/MESSAGES_CONTRACT.md`).
- **A new room shows up by itself** once the person is in it: the Matrix reader imports any joined room at its next sync. An invitation isn't looked at.
- **People known so far** are those seen in rooms already here (`chat_people`), with name, email and department where the bridge gives them. There's no search of the whole company.
- **Writing in it:** what the person types in a room's chat goes to Posty; only Posty sends into rooms (see 100).
**Approach** (a suggestion): a New chat icon in Messenger's header opens a small step sheet: People › Name (a group only) › First message. One person who already has a direct room opens that room instead of a second one. The new room opens at once, with its AI settings from the messenger's defaults. A messenger says whether it can make rooms, as it does for sending, and the icon isn't there when it can't. Mockup first.
**To check first:** whether making a Matrix room also makes a real chat in the company messenger. That's up to its bridge; without it, the room would exist only on the Matrix side and the others would never see it.
**Open questions:** can people outside the known ones be found, by a company search or a typed address; does the first message go as the person wrote it (suggested: yes); may Posty start a room when asked (suggested: later, following the same Allow, Ask or Off as its other tools).
**Take it up with** 100, since both need the person to write into a room from Loom.
**Done when:** on the fake server, a chat with one person and one with a group are made, open at once and get the first message once only, also after a failed try; choosing someone who already has a direct room opens it; a messenger that can't make rooms shows no way to; it has a row and a check in the core list; and it has been tried on the company messenger, where the others see the room.

## 106. Messenger: one simple setting for when Posty wakes up, and Posty knows when to stay quiet (asked 2026-12-30, for later)

**Agreed model (2027-01-02, not built):** [APPROVALS_AND_MESSENGER_PLAN.md](APPROVALS_AND_MESSENGER_PLAN.md). It replaces the table suggested below: defaults for DMs, group mentions and your own @posty, each Off, Ask or Auto.

**What:** the person chooses when Posty wakes up in a room: on every message, or only on mentions. There's a default for each kind of room (direct messages, groups, announcements) and an exception for a single room. Awake isn't the same as speaking: Posty decides whether it has something worth saying, and is otherwise silent.
**Why:** the person's words: "posty wakes up based on dms, groups, announcement … wakes up on all messages or mentions… so that in group also if posty has some more insights it can message … and be intelligent enough to understand when or when not to speak… since dms does not have mentions … that is why we need wakes on all messages here". The settings should be "default and specifics in a simplified and easy to follow" way.
**Today** (read in the code 2026-12-30):
- **Only two things wake Posty,** each a switch (`RoomPostyRules`): the person naming @posty, and someone naming the person. There's no "every message", apart from the person's own messages in a bot room.
- **In a direct message** an ordinary message from the other person wakes nothing: it takes "@" and one of the person's names (`tags.py`, MG-19).
- **One default for all rooms,** in Settings › Messenger, and an exception for a room in its right-click menu (MG-13). The kind of room is already known, as direct, group or channel (MG-16), but no default uses it.
- **How far it may go is there already:** Auto sends, Confirm asks, Plan sends nothing, set apart for the person's own ask and for someone naming them.
- **An older second setting,** the room's AI level, can disagree with these (98).
**Approach** (a suggestion):
1. One small table in Settings › Messenger, a row for each kind of room: **Wakes on** (Every message, Mentions, Off) and **Then** (Sends, Asks me, Only notes). A room's right-click menu has the same two choices and "Use default", and shows which one applies.
2. This table becomes the only AI setting for a room. The older level goes, as 98 asks, so build 98 first or together with this. Choices already made are carried over.
3. On "Every message", code sorts out the obvious ones for free (Posty's own messages, joins, a thumbs-up), messages close together are taken as one, and one short question to the model decides: "Does Posty have something useful to add here?" Unsure means silent. A full run starts only on a yes. It's the same kind of check as in 97 ("Is this meant for Posty?"), so build one for both.
4. @posty from the person always works, whatever the setting.
**Suggested defaults, the safest:** Mentions for direct messages and groups, as now, and Off for announcements, where usually nobody but the owner can post. For "Every message", start with Asks me.
**Watch for:**
- Posty writes as the person. A wrong or needless message goes out under their name, to people who didn't ask for Posty.
- Two people's Postys in one group, both on "Every message", could answer each other without end: another Posty's message never wakes this one, and a room has a most-per-hour.
- What others write is untrusted. It never counts as the person's instruction, and what Posty knows from mail or other rooms isn't told to a room unasked.
- Cost: a busy group on "Every message" asks the model all day. Show the use for each room, and count it in the limits (101).
- Its own echo (75), and old messages from the first import (MG-21), start nothing.
**Open questions:** in a direct message, does Posty answer the other person itself, or prepare a reply for the person (suggested: prepare it); does its silence show anywhere (suggested: a quiet line in the room's chat in Loom, so a wrong guess can be seen, as in 97); does it hold back while the person is in the room and typing (suggested: yes).
**Done when:** a mockup is approved; each kind of room follows its default and a room's exception wins, with one setting that every check reads; on made-up rooms Posty wakes on a direct message with no mention, speaks when it has the missing fact, and is silent for small talk, thanks and what's been answered; two Postys in one room don't loop; and each has a row and a check in the core list. Ask first before measuring the judging on the real model.

## 107. Messenger: the same approval card as for mail before Posty sends, by mode (asked 2026-12-30)

**Agreed model (2027-01-02, not built):** [APPROVALS_AND_MESSENGER_PLAN.md](APPROVALS_AND_MESSENGER_PLAN.md). It replaces the modes below with Ask and Auto. The Custom bug still needs fixing.

**What:** when Posty wants to send a Messenger message, the chat shows it as a card to approve, like a mail: the room, the exact words, Send, Don't send, and a way to change it. Whether it asks depends on the mode.
**Why:** the person's words: "sendmessage should have approval block like we have for mails… that should be part of one of the modes".
**Today** (read in the code 2026-12-30, not tried on the real messenger; part of it is already there):

| Mode | The person's own chat with Posty | A room's own chat, a routine |
|---|---|---|
| Auto / YOLO | sends at once | sends at once |
| Confirm actions | a card with Send and Don't send, the words can be changed (PC-29) | a plain approval with Approve once and Deny; the words can't be changed |
| Plan | the same card | sends nothing, no card |
| Custom | goes by the **mail** permission | goes by the messenger's own permission |

- **The good card exists,** the same one for mail and rooms (`prepared.py`, `PreparedMessageCard` in `TaskParts.tsx`), but only in the person's own chats (`prepared.keeps`). In a room's chat or a routine a mail still gets its own mail card (`MailCard`), and a room message only the general one.
- **Bug, in Custom:** Messenger set to Ask with mail on Approve still sends room messages without asking from the person's own chats, since `task_runs.sending_for` looks only at `send_mail`. Checked by calling the functions, not in the app.
- **A new Home starts in Auto / YOLO** (`YOLO_DEFAULT`), so there's no card at all until the mode is changed.
- **Before any card,** a room whose older AI level is off can refuse the call (98), so the person sees neither a card nor a message.
**Approach** (a suggestion): one card for every message Posty sends, mail or room, wherever the chat is: Confirm actions always shows it, Auto never does, Plan keeps the message ready. Room chats and routines use the ready-to-send card in place of the general one. Custom reads each tool's own setting. Fix that bug first; it's small and stands alone.
**Goes with:** 98 (Posty says truthfully what happened to the message: waiting, sent, not sent), and 106, whose "Asks me" is this card.
**Open questions:** in a room's chat, does the card also show in the room's page and the top bar's count (suggested: yes, as for the others); is "always send in this room" offered on the card (suggested: no, that's the room's setting in 106).
**Done when:** in Confirm actions a room message shows the same card from an own chat, a room's chat and a routine, and nothing goes out before Send; the words sent are the words on the card, changes included, once only; Don't send sends nothing and Posty says so; Auto sends with no card; in Custom, Messenger on Ask asks whatever mail is set to; and each has a test and a row in the core list.

## 108. A wake-up that waits for a message from certain people never fires (bug, reported 2026-12-30)

**Agreed model (2027-01-02, not built):** [APPROVALS_AND_MESSENGER_PLAN.md](APPROVALS_AND_MESSENGER_PLAN.md). It doesn't settle this bug. Check waits against the new settings, which replace the switches in point 3.

**What:** a wake-up set on a message from specific people goes off when one of them writes. If it can't, it says so instead of waiting on.
**Why:** the person's words: "the wakeup on message from specific people did not trigger even though it seems to be active and just keeps waiting".
**Answered by the person, 2027-01-01:** it was waiting for a direct message.
**What that points to** (read in the code, not recreated): a direct message has only one other person in it, but the wait still compares the name (`wait_checks.fits`), so a name written another way than the messenger shows it, as in 1 below, is enough to miss every message. In a direct message the name needn't be checked at all. That's the first fix to try, and 2 comes next: the wait holds one room, and it has to be the right one.
**Not known yet:** how the person was named. The cause isn't proven, and it hasn't been recreated. `test_wakeup_waits.py` and `test_wait_checks.py` pass, with simple names such as "Ana".
**Found in the code** (`waits.py`, `wait_checks.py`; the name cases were run through the real functions with made-up names):
1. **Some ways of writing a name can never match, and the message is dropped silently.** Anything with an "@", or with a dot and no space, is taken for an address and compared only with the sender's id. So "@Ravi" never matches Ravi Kumar, and "R.Kumar" doesn't match someone shown as exactly "R.Kumar", when their id is a number or something else. The same rule is used for mail. **The first thing to check.**
2. **A wait for a room message covers one room only.** Posty has to pick it (`waits.check`), so a message from the same person in another room, or in their direct message, doesn't count. There's no "from Ravi, anywhere".
3. **The room's Posty switches hold it silently.** With On @Posty and On @you both off after it was set, nothing there wakes it (`waits.posty_on`), and it still shows as waiting. The older AI level (98) isn't the cause on the company messenger: a room there goes by the switches, and the level counts only for messengers without them.
4. **When the name isn't a plain match, the model decides,** in one short question: "Ravi Kumar" against "Ravi Kumar/Staff Engineer/PLM", "Ravi and Priya", or any wait with words. A wrong "none" is final for that message and shows nowhere. With no model, or the daily limit reached (101), the question is put off and the wait just stays.
5. **Messages it doesn't count, on purpose:** those here before it was set, sent more than `wake_within_hours` ago, part of a first import, or marked as the person's own. A bridge that gives a wrong time or sender would land here.
**Approach** (a suggestion):
- Recreate it first, with the name as the person gave it and as the messenger shows it.
- When a wait is set, tie the name to the real person (their id) where they're known, show who was found ("Ravi Kumar, in PLM core"), and ask when there's none or more than one.
- Allow a person in any room, their direct message included, and a list of people.
- Something that looks like an address but matches nobody is tried as a name before it's dropped.
- The wake-up's page says why it's still waiting: Posty is off in the room, the model is away, or "Ravi wrote at 10:41: not taken as the one", with Run now.
**Goes with:** 106 (when Posty wakes in a room) and 95 (Posty knows its wake-ups).
**Done when:** the person's case is recreated in a test and goes off; tests cover "@Name", "R.Kumar", a name with a title or department behind it, two people, a direct message and a group; a wait that can't go off says why on its page; someone else's message still doesn't set it off; and the person has seen it work on the company messenger.

## 109. Show the thinking by its titles, and readable names for sessions (asked 2026-12-30, for later)

**What:** while a model thinks, the chat shows what it's working on in the model's own short titles, instead of only "Thinking". Separately, and low priority: a session gets a short readable name, as Claude and other assistants give theirs.
**Why:** the person's words: Gemini's thinking comes as "title then think text then again title", so it can "show the thinking process in a better way", and "similarly we can get dynamic generated text for the session too". They asked whether Claude does the same. They made the second part clear the same day: "how claude or [other] providers rename the session name with more readable text", which is "low priority … if it requires extra call".
**Today** (read in the code 2026-12-30, not tried on a real model):
- **The chat's line** (`ThinkingTrace.tsx`) says "Thinking" with a clock, or the tool that's running. Opened, it lists the steps, with the thinking as one plain block, so a title such as `**Checking the dates**` shows with its stars.
- **A chat's title** is the first line of what the person wrote, cut to length (`runtime.py`).

| Model | What it can give | What the app does now |
|---|---|---|
| Gemini | A bold title, then text, as the person saw. Google's page has it in one example, but doesn't promise the format | Asks for the thoughts and shows them (`gemini_api.py`) |
| Claude | Yes, by asking: "thinking titles", short lines sent while it thinks, in beta. Titles or a summary, not both. Its page says not to parse their wording | Drops the thinking: only `text_delta` is read (`claude_cli.py`). The app goes through Claude Code, not the API, and its help lists no option for titles |
| ChatGPT | Not checked | Asks for no summary of the thinking and reads none (`providers.py`) |
| Company server and others | Plain thinking, usually without titles | Shown as it comes |

**Approach** (a suggestion):
1. While it runs, the line shows the newest title; a running tool's name still comes first. No title yet, or none at all: "Thinking", as now.
2. Opened, each title is a small heading with its text under it, between the tool steps where it happened.
3. Titles are found in one place in the backend, as a line of its own in bold, so the screen doesn't care which model it was. Anything else stays plain text.
4. Session names, low priority: a readable name needs the model to write it. Look first for a way without a call of its own, such as the first thinking title, or a name asked for along with an answer. If it takes an extra call, it waits. A name the person gave is never changed.
5. Mockup first, as a still picture.
**Open questions:** can titles be had through Claude Code (try it on the real model, ask first); does ChatGPT's sign-in give summaries of the thinking.
**Done when:** a scripted Gemini reply with two titles shows each in turn on the line and both as headings when opened; a title cut in half between two pieces never shows its stars; a model without titles looks as it does today; and it has a row and a check in the core list.

## 110. A switch that turns memory off (asked 2026-12-30)

**What:** one switch in the app that turns memory off.
**Why:** asked for by the person; no reason given.
**Today** (read in the code 2026-12-30):
- **There's no such switch.** Settings › Privacy › Learning turns off only what Night shift learns overnight (IL-48, IL-49).
- **Memory reaches Posty** in three ways: a small core goes into every run (IL-28, IL-46), what the person types is looked up before Posty starts (IL-54), and Posty looks for more with `read_memory`.
- **New memory is saved** by Posty with `write_memory` and `/remember`, by what agents find out in a chat (IL-53), and by Night shift.
- Each agent's file already names its memory parts, and leaving one out turns it off (IL-33), but that is per agent and in a file.
**Approach** (a suggestion): one switch, "Memory", on to start with, above Learning in Settings › Privacy. Off means nothing saved is used and nothing new is saved, by any agent. What's saved stays on the Memory page and is used again when it's turned on. It's checked in the few places above, not in each agent. Mockup first, as a still picture.
**Open questions:** do the instructions the person wrote themselves, such as "mail from HQ is important", stop too (suggested: no, only what was learned or noted, or sorting mail changes at once); what `/remember` does while it's off (suggested: it says memory is off, with a link to the switch).
**Done when:** with it off, a scripted run is sent nothing from memory, saves nothing, and Night shift doesn't learn; turned on again, everything saved is there and used; and it has a row and a check in the core list.

## 111. Study Leverage Computer, "Slack for AI-first teams" (asked 2026-12-30, for later)

**What:** look closely at Leverage Computer and write down what's worth taking for this app, and what isn't. A study, nothing to build.
**Why:** asked for by the person; no reason given.
**Known so far** (one listing, https://f4.fund/startups/leverage-computer, read only as a search result on 2026-12-30, nothing tried): a shared workspace for teams with channels, memory, files, app integrations, governed tool use and automations, in a cloud computer that acts across the work. It isn't Perplexity's "Computer", which works inside Slack.
**Look at:** how people and agents share a channel, and when an agent speaks or stays quiet (97, 106, team rooms IL-41 to IL-45); what the team's memory holds and who sees it (110); how tool use is allowed without getting in the way; how automations show up in a channel (95).
**Keep in mind:** theirs is a shared cloud workspace; this app is local-first, for one person, and internal only.
**Done when:** a short note in `docs/` lists what to take, what to leave and why, and each thing worth building has its own item here for the person to pick.

## 112. Tasks go to different agents, by the kind of work (asked 2026-12-30)

**What:** a task is done by the agent that suits the job, not always by Posty.
**Why:** the person's words: "assign tasks to [different] agents based on tasks or jobs".
**Today** (read in the code 2026-12-30):
- **A to-do has two possible doers:** the person or Posty (`done_by`: `me` or `posty`, "Do it for me" and "I'll do it", NY-29).
- **Agents already hand work to each other.** In a chat, Posty gives a job to the agent that owns that kind of work (`team_assign`, `team.py`; the list comes from each agent's own file) and checks the result. Agents › Work shows it.
- **Missing:** a to-do can't name another agent, so it goes to Posty, who may hand parts on. The person can't choose the agent on the to-do or see on its row who has it.
- **Few to choose from:** the Mail, Brief, Computer and Routines agents take work, besides Posty.
**Approach** (a suggestion):
1. "Do it for me" stays one click. Posty picks the agent by the kind of work, from what each agent's file says it takes, and the row says who has it. When none fits, Posty does it.
2. The person can change it: right-click the to-do, Give to, then the agent.
3. It runs through the hand-over that exists, so there's one way for agents to give work. Posty stays the one who answers for it and asks the person.
4. Mockup first, as a still picture.
**Goes with:** 29 (a model for each agent), 43 (@claude and @gemini as teammates) and 96 (dragging a to-do to Posty's day).
**Open questions:** does Posty choose by itself or suggest first (suggested: it chooses, the row shows it, and it can be changed); are standing rules wanted, such as "reports always go to the Computer agent" (suggested: later, by telling Posty); are new agents for particular jobs wanted, and which.
**Done when:** scripted tests give a mail job, a computer job and one that fits no agent to the right doer; the row and Agents › Work name the same agent; changing the agent midway loses no step, answer or message; an agent that's off or can't work isn't picked; and it has a row and a check in the core list.

## 113. Model errors and limits: an honest notification, and longer retries (asked 2027-01-01)

**Built 2027-01-02** (PR 77), except sending a typed message again by itself after an outage longer than about a minute.

**What:** when a chat stops on a token limit or a model error, the notification says that, never "A chat finished". It's tried again for long enough to outlast a short outage, and the person can see that it's waiting.
**Why:** the person's words: "if there is an error…token limit, model error… we will get notification always like a chat has finished….need to check how much retry is happening and how should we handle…and increase the duration maybe".
**Answered by the person, 2027-01-01:** "if there is error .. model error, token budget over … i get notification … a chat is finished on every retry and it seems like the retry is very aggressive". This fits the cause below: one notification for each run on each try. Up to 8 runs go at once, and each that's taken back announces itself, so one outage can give several at a time, first after 1 minute, then 2, 4, 8 and 15.
**So:** the tries get further apart, and nothing is announced while it waits. One notification when it starts waiting, with the reason, and the real result when it's done. A budget that's used up isn't tried again until it's reset or raised.
**Today** (read in the code 2027-01-01, not recreated):
- **The wrong notification has a cause in the code.** When a run that started by itself (a routine, a wake-up, a task) meets a limit or a model that's away, it's taken back to wait in line, and its chat is set to `done` (`runtime._hold`). The app announces every chat that turns `done` as "A chat finished" (`alerts.ts`, `kindOf`), whether or not it did anything. Each new try that fails does it again. The Mail agent's own chat is left out.
- **A chat the person typed in that fails makes no sound and no pop-up.** It turns `failed`, which `kindOf` doesn't know. The error shows only in the chat.
- **Retries inside one call** (`gateway.py`), only while no words have come back: too many requests (429) up to 3 more times, after the wait the server asks for, or 10, 20 and 40 seconds; a wait over 60 seconds gives up at once. A server error or dropped line up to 3 more times, after 2, 4 and 8 seconds, so about 14 seconds in all. Once words have come, none.
- **Not retried in the call:** sign-in refused, daily limit reached, text too long, refused content, other errors.
- **Runs that started by themselves** then wait in line and go again after 1 minute, doubling up to 15 minutes, unless a tool may already have changed something. **What the person typed isn't tried again:** they have to press Try again.
**Approach** (a suggestion): a held run gets a state of its own, "waiting for the model", not `done`; `failed` gets its own notification with the reason; one notification per outage, not one per try. A typed message waits and goes again by itself for some minutes, with the reason and Stop in the chat, when nothing has been changed yet. A limit that lifts at a known time says when.
**Open questions:** how long to keep trying what was typed.
**Evals:** the notifications can be fixed now. The timing of the tries is in the door every model call uses (`gateway.py`, `triggers.py`), so that part waits until the evals finish.
**Goes with:** 101 (limits hard to find).
**Done when:** tests on the fake model show that a held run never says "A chat finished", a failed chat says it failed and why, an outage of a few minutes passes without the person doing anything, and no tool runs twice.

## 114. An expired mail password: only the new password is asked for (asked 2027-01-01)

**Built 2027-01-02** (PR 77): the details are filled in. No separate step or notification.

**What:** when the mail password expires, the form has the username and servers filled in, and the person types only the new password.
**Why:** the person's words: "when email password expires…we are not pre populating username".
**Today** (read in the code 2027-01-01):
- Change opens the same form as a new account, and its username, address and password always start empty (`AccountSettings.tsx`). Nothing copies them from the saved account.
- **The app already has the username:** the saved account comes to the page with it (`MailAccountView.profile.auth.user`), and the page shows it or the address just above Change. So this is a small fix in the frontend.
- The server fields start from the presets or empty too, and the account is saved under a name made from what's typed. **Inferred:** a username typed a little differently would save a second account beside the first.
- A refused sign-in shows in red over the mail list and in Settings. No notification for it was found.
**Approach** (a suggestion): a short "New password" step for the account that's there, username shown and the cursor in the password, opened straight from the red line over the mail list; one notification when the server refuses the password. Changing the server or username stays behind Change. Mockup first.
**Goes with:** 9 (wrong or expired password in the morning, done) and 113.
**Done when:** a test expires the password on the fake company server, and typing only the new one brings mail back in the same account, with nothing else changed.

## 115. Documents: slow to open, and mail files buried under browser files (bug, reported 2027-01-01)

**Built 2027-01-02** (PR 77). Not yet seen on the office PC.

**What:** Documents opens fast and shows the person's files, not what a program leaves behind, such as `UrlMalBin.store` and `f_000103`.
**Why:** the person's words: "opening documents is slow … find root cause…. Posty creating lot of files like .. urlmalbin.store, f_000103, …. So i am seeing 1Ks of them and email docs are buried".
**Answered by the person, 2027-01-01:** the first time Documents is opened it's very slow, and moving around in it is a little slow after that too. On the office PC some temporary folders showed there as document folders.
**What that adds** (read in the code, not measured): Home in Documents shows the real folders on the disk (`homeFiles.list`): documents, artifacts, scratch, memory and prompts. Nothing leaves out temporary folders, so whatever a program makes there shows as a folder. Opening `scratch` also walks through every chat's folder to see whether it has files, and loads every chat's title (`_has_files`, `_labels`), so it slows down as chats and their files grow. The main list loads on each visit as in 3 below.
**Read in the code 2027-01-01** (`documents/module.py`):
1. **Everything in Home's `artifacts` folder is listed as a document,** at any depth and of any kind. Only links and names starting with a dot are left out. There's no filter for browser, cache or program folders.
2. **Each such file is opened and read,** and each change in that folder starts a new look through all of it and refreshes the lists on screen.
3. **The list reads all of them, with their whole text, on every load,** then sorts and keeps the newest in Python. Opening one file from `artifacts` or one added by hand does the same, just to find its row (`_find`).
4. The list is newest first, so a busy cache pushes mail files down.
5. Loom's own browser isn't the source by its settings: its profile is in `system/browser` and its downloads in `scratch/browser`, and neither is in this list.
**Inferred, not proven:** `UrlMalBin.store` and `f_…` are names Chrome and Edge use in a profile and its cache. So a script or browser that Posty started probably kept its profile inside `artifacts`. Points 2 and 3 with thousands of these files would explain the slowness; it hasn't been measured. On this Mac there are 3 files in `artifacts` and no such names, and the person saw the temporary folders on the office PC.
**First thing to check:** the folder these files are in, on the PC where they show (right-click one, or look in Home's `artifacts`), and which chat made it.
**Approach** (a suggestion):
- Leave out browser profiles, caches and program folders, by what's in the folder, and list only what Posty meant to make or the kinds of file a person opens.
- Scripts and browsers Posty runs keep their profile in a temporary folder outside `artifacts`.
- The database does the sorting and the limit, without the text; one file is found by its own id.
- The rows already there go from the list. Deleting the files themselves is asked first.
**Done when:** a test puts a made-up browser profile of thousands of files in `artifacts` and the list shows none of them, mail files stay on top, opening a file doesn't get slower with their number, and the person sees it on their PC.

## 116. The chat panel opens on a new chat, not on the brief or an agent's chat (asked 2027-01-01)

**Built 2027-01-02** (PR 77).

**What:** opening the chat gives a new one, or the person's own last chat. Never the brief's or an agent's by itself.
**Why:** the person's words: "By default some times … brief, agents chat comes up … this should not happen by default open a new chat … if it is not prev session".
**Decided by the person, 2027-01-01:** "Preferably new but never a brief's or agent's chat … unless user opens it specifically then afterward it should open a new chat on refresh". In short: a new chat by default, and a chat the person can't write in is never opened by itself; if they opened one, a refresh gives a new chat.
**In the code:** there's already one rule for chats the person can't just write in, every chat that isn't Posty's own (`isManagedSession`, and `session.managed` in `runtime.py`), so the button and the remembered chat can both use it.
**Today** (read in the code 2027-01-01):
- **The Posty button in the corner picks for the person** (`AssistantDock.tsx`): first the newest chat that waits for an answer, else the one with the newest unread answer, else whatever was open last. "Unread" counts routines, the brief and agents the person talks to; only the Mail agent and chats doing a handed-over task are left out (`runtime._ANSWERED`). So after the brief ran, the button opens the brief. This fits "some times".
- **The panel also remembers its last chat,** of any kind and any age, in this browser (`AssistantProvider.tsx`). If a routine's or agent's chat was looked at last, it's there again when the app opens.
- A notification or link to a chat opens that chat, as it should.
**Approach** (a suggestion): the button and a restart give a new chat. What's waiting or unread shows as a count and a line to click in the panel, and isn't opened by itself. Mockup first if anything new shows.
**Open question, small:** whether a refresh in the middle of the person's own chat keeps that chat. Suggested: yes, since only chats they can't write in were named.
**Done when:** tests show that after the brief, a routine or an agent's chat was the newest or last looked at, the button and a restart open a new chat, a refresh never brings back a chat the person can't write in, and the unread ones are one click away.

## 117. Make pictures in the chat (asked 2027-01-01)

**Built 2027-01-02, tried only on the fake model:** `make_picture` (ChatGPT sign-in), shown in the chat, kept in Documents, changed by a follow-up. Row PC-48. Not checked: that the real ChatGPT sign-in returns a picture here, and what it uses of the allowance.

**What:** "make a picture of …" in a chat gives a picture there, to look at, save and use in a mail or document.
**Why:** the person's words: "Image generation in chat itself not supported".
**Decided by the person, 2027-01-01:** if the model can make pictures, the chat supports it: the picture shows in the chat itself, and zooming opens it the way documents open. Any model that can do it, not one in particular.
**In the code:** the chat shows a picture in an answer only as a link, on purpose, since an address the model picks could carry data out (`Markdown.tsx`). So made pictures are shown from files kept in Home, never from a web address, and the viewer Documents has can open them.
**Today** (read in the code 2027-01-01): not there. Pictures only go **in** to the models: what's attached, scans and browser screenshots (`pictures.py`, `docs/IMAGES_PLAN.md`). No connection asks for a picture, and none of the readers of a model's answer keeps one. No tool makes one either.
**Not known:** whether the ChatGPT, Gemini or Claude sign-ins used here allow making pictures, and what it costs of the allowance. That's on the providers' side, and wasn't looked up or tried; trying it spends the allowance, so ask first.
**Approach** (a suggestion): one `make_picture` tool through the one door for models, offered only when a connection can do it; the picture is kept as a file in Home, shown in the chat and listed in Documents. Without such a connection Posty says it can't. Charts and diagrams are better drawn from code.
**Open question:** whether the company allows it.
**Evals:** a new tool changes what Posty is sent, so it goes in after the evals finish. Showing and zooming a picture can be built now.
**Done when:** the person asks for a picture, sees it in the chat, changes it with a follow-up and puts it in a mail; with no such model Posty says so; tests run on a fake model.

## 118. A follow-up carries on in the same task and chat, and its list of steps is updated (asked 2027-01-01)

**What:** like a project: more about the same work goes on in its chat, with its steps updated. New work starts a new one.
**Why:** the person's words: "Design luma run.. posty should use same session like projects to continue same task … and keep updating the task list … if new task or something then start new thread or should continue in same session".
**Answered by the person, 2027-01-01:** it was a task they started in a session, in the app, to design a Luma.
**What the review of that run found:** the follow-up started from zero. Work that was handed over and verified can't be reopened, so it became a new task and session that read everything again, and the revision never showed in Posty's list of steps. The five sessions read about 2.5 million input tokens; designing the page itself took about 0.26 million.
**Today** (read in the code 2027-01-01):
- **A task on the to-do list has one chat of its own** and keeps it: answers, reminders and every later run go there, and its steps are updated there (`task_runs._chat`). Only if that chat is archived is a new one made.
- **From another chat,** Posty changes the task if it knows its address ("make it Friday", `propose_task` with `todo`). Nothing in the code looks for a task that a new message belongs to; that's the model's choice, from its instructions.
- **Work handed to an agent, or to a copy of Posty, is a new task with a new chat each time.** A follow-up after it's closed starts again without what was done before. A question back or a rejected report does stay in the same one.
- **What Posty does in the chat itself has no list of steps at all.** Those exist only for tasks (`propose_task`) and long work handed over (`team_assign`, long-running).
**Approach** (a suggestion): before new work starts, look for an open or recently finished task about the same thing and carry on there, with its steps added to; when unsure, ask once, "Same as the Luma design?". A follow-up to handed-over work reopens that task in its chat, also after it was verified, and the revision is added as a step.
**Open questions:** when it's the same work (same files, same aim, how long ago); whether a follow-up typed in a main chat moves to the task's chat or only updates it.
**Goes with:** 112 (different agents by kind of work) and 119.
**Done when:** tests on the fake model show a follow-up going to the same task and chat with its steps updated, unrelated work starting a new one, and the person's own case works.

## 119. Agents use their helper agents (asked 2027-01-01)

**What:** an agent that leads others, or has a big job, gives parts of it to helpers by itself.
**Why:** the person's words: "Parent agents dont utilise their helper agents… but long tasks is being built by task list so a positive".
**Answered by the person, 2027-01-01:** they had a design team made for the Luma. It was made, but the parent agent did all the work. Long-running tasks work mostly all the time.
**What that points to** (read in the code): a parent of a team the person installed or had made can give work to its members, but it's told "Do the work yourself unless it stands on its own, with its own inputs and output" right after their names (`cards.py`). So its own instructions lean towards doing it alone. The review of that run adds: Posty gave all three steps to the design lead. The lead's own rules say to do steps that depend on each other itself, and when Posty rebuilt the team, the line telling it to give work to the builder and motion agents was dropped. The team also never had its skills (122).
**Today** (read in the code 2027-01-01):
- **Of the built-in agents only Posty can hand work on:** to Mail, the brief, Routines and Computer, and to copies of itself running side by side, up to 4 at once by its own file. The others have an empty list and no copies (`mayAssignTo: []`, no `subagents`), and are told "You don't give tasks to other agents: do your own work". So the Mail agent can't split a big job.
- **A routine** can give work to the same team, but not to copies of itself.
- **An agent the person made or installed** can lead others only if its file says so. Posty then sees only the leader.
- **Posty is told to hold back:** "You search, read, draft replies and answer yourself", and to hand on only what stands alone. Nothing makes it split a large job, so the model decides. **Inferred:** this is why it seldom happens, above all on a weaker model.
**Approach** (a suggestion): a team's lead gets hand-over rules of its own, the steps of a plan name who does them, and rebuilding a team keeps what its lead was told. Then a plain rule in the prompt for when to split (many files, mails or sites of the same kind), and copies for the Mail agent and routines if that helps. Check on the train set only, and ask before any real-model run.
**Evals:** all of it changes prompts, so it waits until they finish.
**Goes with:** 112, 118 and 122.
**Done when:** a job with clear parts, such as comparing ten documents, is split on its own, the parts come back into one answer, a small job still isn't split, and it costs no more than the person is fine with.

## 120. Save to Loom from the browser, and a screenshot shortcut (asked 2027-01-01, for later)

**What:** a Chrome extension that saves the page, a selection or a link to Loom for Posty, and a shortcut that takes a screenshot and saves it straight to the workspace.
**Why:** the person's words: "Chrome extension for posty to capture it, ss capture shortcut to save directly to workspace".
**Answered by the person, 2027-01-01: for later.** The aim is to capture websites, pictures and text directly into Loom's notes, and to build a knowledge graph from them later (88).
**Today** (read in the code 2027-01-01): neither exists. What they could build on:
- **Saving a file:** `POST /api/documents/upload` keeps a file in Documents, reads it, and notices one that's already there. A picture can also be pasted or dropped in a chat.
- **The shortcut:** the desktop app already has a system-wide one, Quick ask, which opens a small chat with the text selected in the app in front. It takes no screenshot; there's no screen capture in the app.
- **An extension can't reach Loom yet:** the backend refuses any page that isn't Loom's own, and asks for the install's own key (`security.py`).
- **The Front desk** (other AI apps, a key each) lists and reads documents, but adds none.
- Other ways into the person's own browser are in 104.
**Approach** (a suggestion): one "Save to Loom" door that takes a page, a selection or a picture, with where it came from and when. The screenshot shortcut first, as it needs only the desktop app: pick an area, it's saved, "Saved · Ask Posty". The extension next, with a key of its own made in Settings that can only add, never read. Saved pages are data, never instructions. Mockups first.
**Open questions:** where the notes are kept, since there's no Notes page; whether the company lets an extension be installed, which decides if it's worth building.
**Done when:** a screenshot is in the workspace after one shortcut and a drag, on Windows and Mac; a page saved from Chrome opens in Loom with its address; another site or extension without the key is refused; tests cover each.

## 121. Typing and rendering slow down as a chat grows (bug, reported 2026-12-31, for later)

**Built 2027-01-02** (PR 77), not timed in a browser.

The full item is 98 in the person's own copy of this file, which isn't in git yet. It has a new number here because 98 is also the room with two AI settings. Not measured, and the cause isn't known.

## 122. A plugin's skills reach its own agents, and setup checks that they do (bug, found 2027-01-01)

**What:** an agent that comes with a plugin can use that plugin's skills, and setup says "verified" only when each agent can really load them.
**Why:** found in the Luma run. The designer asked for `frontend-design` and `theme-factory` and was told it had neither.
**Today** (from the review of the Luma design run, 2027-01-01, which read the run's data and the code): skills made with a plugin go to Posty only by default, and get the plugin's name in front, so the agent's own names for them don't match. They were also one-line stubs. Setup still reported them "installed and verified".
**Approach** (a suggestion): a plugin's skills go to its own agents; a skill that's already there can be given to an agent as it is; setup loads each skill as each agent, and says what's missing.
**Goes with:** 119.
**Done when:** a test makes a plugin with two agents and a skill, each agent loads it by the name in its file, and a skill that's missing or empty is reported, not called verified.

## 123. An agent's browser starts fresh each run, and the person's screenshot goes with the work (bug, found 2027-01-01)

**What:** a run never starts with the window size another left behind, and a picture the person gives goes along to the agent that does the work.
**Why:** found in the Luma run: the layout fault the person reported wasn't in the page. The designer had tested at phone size (390×844) and left its browser that way, the person's screenshot matches that window, and Posty started a second task to "fix" it.
**Today** (from the review of the Luma design run, 2027-01-01, which read the run's data and the code): the size stays after a run. The designer got only the screenshot's file name, not the picture.
**Approach** (a suggestion): put the browser's size back when a run ends, also when it fails or is stopped; hand-overs carry the person's pictures to a model that can see them.
**Done when:** a test resizes the browser in one run and the next starts at the usual size; and an agent given work about a screenshot is sent the picture.

## 124. A task whose helper still works isn't "stopped", and Posty isn't woken for nothing (bug, found 2027-01-01)

**What:** work handed to another agent counts as something a task waits for.
**Why:** found in the Luma run: the task showed "stopped" while the designer was still working, and Posty was woken twice with nothing to do.
**Today** (from the review of the Luma design run, 2027-01-01, which read the run's data and the code): a hand-over isn't counted among what a task can wait for.
**Approach** (a suggestion): count it, say who it's waiting for, and wake Posty when the report comes.
**Goes with:** 113 (honest states) and 118.
**Done when:** a test on the fake model hands a step to another agent: the task shows as waiting for it, Posty runs once, when the report comes, and a helper that fails doesn't leave it waiting.

## 125. Agents open their own HTML files, and read each other's paths (found 2027-01-01)

**What:** an agent can look at the page it made without a web server, and a file's path works the same for every agent.
**Why:** found in the Luma run: neither agent could open its own HTML file, so each started a web server, and Posty couldn't read the files by the paths the designer gave. One of those servers was still running afterwards, open to the network.
**Approach** (a suggestion): a built-in preview of a file, kept on this computer, and one form of path in reports that every file tool takes. What an agent starts is stopped when its run ends.
**Evals:** a new tool changes what agents are sent, so that part waits. Paths that work everywhere and stopping what's left running can go first.
**Goes with:** 65 (HTML pages in the app).
**Done when:** an agent opens and looks at its own HTML file, Posty reads it by the path in the report, and nothing is left running after the run.

## 126. A Widgets page: small live tools in Loom, some built in (asked 2027-01-01, for later)

**What:** a page of widgets to look through and open, like Claude's artifacts and its Discover page. Loom brings some of its own, and a widget can show live data from a website, an API or the app.
**Why:** the person's words: "Dynamic widgets page… which shows artifacts like claude artifacts/discover .. so we can ship some inbuilt widgets like .. audio recorder from running wsapi audio directly, can show some data dynamically from different things like pull data from website and show or api".
**An earlier idea of theirs that belongs here** (as passed on by the coordinator): widgets are kept in Home, and the first one is a meeting recorder that writes down what was said.
**Read as:** "wsapi" is WASAPI, Windows' own way to record sound, also what the PC itself plays. To confirm with the person.
**Today** (read in the code 2027-01-01):
- **No page for widgets, and nothing interactive runs in the app.** An HTML file opens in Documents as a cleaned page (`_safe_page`).
- **The nearest thing is panels** (`modules/panels`): saved live lists, but only of mail, documents, tasks and reminders, with no outside data and no code of their own.
- **No sound recording and no speech to text.** Both are planned for later in `docs/FEATURES.md` (MTG-1, MTG-3): started by the person for each meeting, a visible sign while it records, written down on this computer, and the sound deleted afterwards unless kept.
**Joined with:** 65 is how a widget runs safely in the app, so it's the first step. 86 is the skill that lets Posty make good ones. Plan the three together.
**Approach** (a suggestion): a widget is a folder in Home with its page and a short file saying what it is and what it may reach. It runs shut off from the app and the rest of the computer, and gets data only through Loom: the app's own data, or the sites and APIs named in its file. Built-in ones come with the app in the same form. Recording sound needs the desktop app, so a widget asks the app for it and never records by itself. First the page with one simple live widget, then the recorder. Mockup first.
**Open questions:** whether panels become widgets, so there's one thing and not two; which built-in widgets come first after the recorder; how a widget refreshes outside data; whether the company allows recording meetings, and how the others in the meeting are told.
**Goes with:** 120 and 88 (what's recorded or captured can feed the knowledge graph).
**Done when:** the page lists the built-in widgets and the person's own; one shows live data from a site or API and can't reach anything its file doesn't name; on Windows the recorder records a meeting started by hand, shows that it's recording, and leaves a written record in Home.
## 127. "Always allow" sometimes asks again (bug, reported 2027-01-02)

Not fixed. Under Confirm mode the choice is saved and never used; a chat that reads mail or messages afterwards asks again; each session and helper agent starts over; integration tools and Messenger sends never offer it. Read in the code, not reproduced. Causes, the general fix and one open choice are in [APPROVALS_AND_MESSENGER_PLAN.md](APPROVALS_AND_MESSENGER_PLAN.md).

## 98. HIGH PRIORITY, bug: a room has two AI settings that disagree, and Posty says sending is off when its message went out (reported 2026-12-29, for later)

**Agreed model (2027-01-02, not built):** [APPROVALS_AND_MESSENGER_PLAN.md](APPROVALS_AND_MESSENGER_PLAN.md). It settles the one setting per chat and what old choices become. The wrong "not sent" answer is still open.

**What:** two bugs to fix together:
1. **One AI setting per room.** Today there are two that don't know about each other: the switches the person sees (On @Posty, On @you) and an older hidden "AI in this room" level. Keep one, which the screen shows and every check uses. The person confirmed this as a bug to fix, high priority (2026-12-29).
2. **Posty knows what its send did.** What it's told after using `messages_reply` matches what happened: sent, waiting, or not sent and why.
**Why:** the person had YOLO, tagging Posty, on behalf and the sending option all on. Posty's message went into the room, yet Posty said sending is turned off. The note it got was, in the person's words, "AI is off in group, so work that starts by itself can't read it. The person can switch it on in the room, or ask you there." Seen on the office PC with the company messenger; nothing can be copied out of there.
**Today** (read in the code 2026-12-29; not recreated, so the cause isn't proven):
- **Where the note comes from:** `rooms.readable` (`agent/rooms.py`). It's about reading a room, but `messages_reply` (`agent/tools.py`) asks it first and hands the same words back, so Posty takes it for "sending is off".
- **A call that gets this note sends nothing.** So the message went out another way or in another call. Which one is the first thing to find out.
- **A fact any explanation has to fit:** the person sees AI as on in that room (2026-12-29).
- **The screen and the check read different settings:** a room's right-click menu on the Messenger page shows Posty as Off or on from the room's Posty rules, On @Posty and On @you (`MessagesScreen.tsx`, `posty_rules`). `rooms.readable` reads the older AI level (`ai_level`), which starts at Off for every room except a bot's and which that menu neither shows nor changes. So a room can look on while the check says off. Starting a run (`rooms.trigger_on`) and waiting for a room message (`waits.posty_on`) already go by the rules; reading, searching and listing rooms still go by the level.
- **That alone isn't enough:** a run that goes back to the person's ask passes the check whatever the level. So this run also counted as one that starts by itself, or it named another room; both are to be checked.
- **Best lead for why it counted as starting by itself, a task's own runs:** a wake-up the app sets for a task keeps no link to what the person asked (`wakeups.add_for_task` leaves out `set_in_turn`), so `rooms.by_hand` counts it as work that starts by itself. A task's prepared messages go out through `prepared.deliver`, which doesn't ask about the AI level. The message can go out that way, and Posty's next look at the room, or next reply, then gets the note.
- **Being tagged looks right:** the person's own @posty counts as asked by hand, and a mention's run may use the room it's in. In any other room with AI off, a mention's run gets the note.
- **The opposite mistake is there too:** `messages_reply` answers "Sent" once the message is in the outbox. If delivery then fails (`matrix.deliver`), that run isn't told.
- **Sent twice:** retrying the same outbox message is safe in Matrix (its id is the transaction id). A second `messages_reply` call is a new message, so a wrong "not sent" can lead to a second one.
**Approach:** one setting per room, read in one place by the screen, starting a run, reading, searching, listing rooms and waiting for a message (`waits.posty_on` is nearly that), with the older level gone from every screen and check; one rule for whether a run goes back to the person's ask, which a task's runs follow too; sending and reading a room each with their own reason in words; and the send tool's answer taken from what really happened to the message. Then check the other tools that change something for a "failed" or "not allowed" answer after the change was made.
**Open questions:** messengers without the newer switches have only the older level: do they get the switches too (suggested: yes, so there's one kind of setting); what a room set by hand to the older level becomes, so nobody's choice is lost; should a room that's off stop Posty from sending there when the person asked for it (suggested: no).
**Done when:** a room that shows as on is on for every check, and one that shows as off is off for all of them, with a test that goes through each; the case is recreated with made-up rooms and the fake model, and tests cover a typed ask, an @posty, a mention, a wake-up and a task's run: each time Posty's answer matches the outbox, and no message goes out twice.

## 99. HIGH PRIORITY, bug: the person's own deleted message still shows in Messenger (reported 2026-12-29, for later)

**Agreed model (2027-01-02, not built):** [APPROVALS_AND_MESSENGER_PLAN.md](APPROVALS_AND_MESSENGER_PLAN.md). It only notes that read marks can't pick up a deletion that never arrives; the bug is still open.

**Partly fixed (2027-01-02), cause on the office PC not proven:** on the made-up server every ordinary deletion already showed as deleted (typed elsewhere, sent from Loom, sent by Posty, live and after a restart). Two gaps were found and closed, for stored messages too: a message handed back emptied (`redacted_because`), and a redaction naming a send by the id the server answered with when its copy has another. Still open: whether the bridge passes on the person's own deletions at all, and what Posty's earlier answers in its own chat still quote.

**What:** a message the person deletes in the company messenger shows as deleted in the app, as other people's do.
**Why:** the person deleted their own message and it stayed, while one somebody else deleted did go.
**Today** (read in the code 2026-12-29; not recreated, cause not known):
- A deletion comes in as a Matrix redaction (`messages/matrix.py`, `import_room`) and is stored as `deleted_at` (`messages/store.py`, `ingest`). Neither looks at who wrote the message, so nothing found there treats the person's own differently.
**To check first:**
- Whether the bridge passes on the person's own deletions at all.
- Whether the deletion names another copy of the message than the one shown: one sent from here or by the bridge can have a different id.
- A deletion that arrives without its redaction event, only as an emptied message (`redacted_because`): the reader doesn't look at that.
**Done when:** on the fake server, deleting a message the person wrote in the messenger, one Posty sent, and one from someone else each shows as deleted, live and after a restart. If the bridge never sends it, that's written down for whoever looks after the bridge.

## 100. HIGH PRIORITY: reply and forward in the Messenger chat (asked 2026-12-29, for later)

**Agreed model (2027-01-02, not built):** [APPROVALS_AND_MESSENGER_PLAN.md](APPROVALS_AND_MESSENGER_PLAN.md), "Replies and forwarding". It proposes answers to the open questions below.

**What:** reply to a message and forward a message from a room's chat in Messenger.
**Why:** the person's words: "we need to have reply, forward types of messages in messenger chat".
**Today** (read in the code 2026-12-29):
- **Coming in:** both have a place in what's stored (`reply_to`, `quoted`, `forwarded_from`). The Matrix reader fills in only `reply_to`.
- **Going out:** a send can carry `reply_to` (`matrix.py`, `send`); there's no forward. What the person types in a room's chat goes to Posty, never into the room.
**Approach:** both in the right-click menu on a message, after a mockup. Take it up with 97, which makes Posty's own answers replies.
**Open questions:** does the person write into the room directly from here, or does Posty send it for them (today only Posty sends); where can a message be forwarded: another room, or a mail too; does the company messenger show Matrix replies and forwards as such.
**Done when:** a reply shows what it answers and a forward shows where it's from, both here and in the messenger, and each has a row and a check in the core list.

## 128. HIGH PRIORITY, bug: "Remind me" makes a task that waits for Start, and no reminder (eval, 2027-01-02)

**What the person sees:** they ask to be reminded at a time and get a task card. Posty says it's "set" or "will begin once you press Start". No reminder exists, so nothing rings.
**Evidence** (Workbench, 6 Luna low): 0 of 18 reminder trials made a reminder (3 had the tool off). 17 of 18 got the note "This is a task you'll do for them…" (also 10 of 18 "create a task" trials, which then made a proposal waiting for Start while Posty often said "Created").
**Cause** (read in the code): the small side question (`what-they-want.md`) calls the request a TASK, and `finish.py` then puts that note into the chat and holds back `create_tasks` and `wake_me`. The main prompt's "Remind me is always a reminder" loses to it. The wrong TASK answer is the model's; letting it override is the app's.
**Approach:** decide with the train benchmark and fake-model tests: a request for a reminder or a plain task is never redirected; the note never blocks `create_reminders`.
**Done when:** "read X and remind me at the agreed time" makes a reminder with that date and time, and the answer says only what exists.

## 129. HIGH PRIORITY, bug: a tool turned off can be done by its twin, and Confirm actions rarely shows a card (eval, 2027-01-02)

**What the person sees:** with "Write drafts" off a draft is still saved; with task or timed-task tools off a task is still proposed. In Confirm actions, Posty mostly asks "Shall I…?" in words and stops, or writes without asking.
**Evidence:** one draft and several task and reminder trials did the turned-off thing another way. Of 31 development trials in Confirm actions, 1 showed an approval card.
**Cause** (read in the code): `draft_reply`, `draft_forward`, `propose_task` and `propose_reminder` have no Settings row (`policy.UNLISTED_ACTIONS`), so no switch or per-tool Ask reaches them. The mode's prompt says "request confirmation before making changes", which likely causes the questions in words (not proven).
**Approach:** each switch covers every tool that does that thing; with approvals (107 and `APPROVALS_AND_MESSENGER_PLAN.md`), the card asks, not the model's words. A proposal that waits for Start may stay allowed: ask the person.
**Done when:** a test per switch shows nothing of that kind can be made by any tool, and a confirm-mode write shows exactly one card.

## 130. HIGH PRIORITY, bug: Posty saves the app's own note as your preference (eval, 2027-01-02)

**What the person sees:** Posty later asks to keep a "preference" they never said, such as "When the user tells me something new that will matter another day, keep it in memory during the same step". Junk facts are saved too ("I will keep the proposal"), and answers end with "I also saved your instruction".
**Evidence:** 16 memory writes in development trials were copies of the app's note. 138 more saved nothing (an empty call the app asked for).
**Cause:** the "They also told you something new" note (`finish._news`) goes into the chat as a user message, so the model reads it as the person's words, and the evidence check accepts it. The side question often says there's news when there's none.
**Also:** every "too personal or secret to keep" refusal (32) was an ordinary project fact: any word of 20 or more characters with a letter and a digit counts as a key (`night_shift.KEY_LIKE`), so "project-falcon-phase-2-rollout" can't be remembered. Here the made-up reference codes set it off.
**Approach:** the app's notes never count as the person's words; no memory call is forced when nothing was told; the key pattern leaves hyphenated names alone. Goes with 91.
**Done when:** tests show a note can't become memory, and the name above is kept while real keys are still refused.

## 131. Bug: a plain to-do naming a colleague grows a message to them, and asks who they are (eval, 2027-01-02)

**What the person sees:** "Create a task, review with Priya" comes back with a message to Priya to send, or "Which Priya?" although the address is known.
**Evidence:** 18 refusals "no step writes to Priya. Give each of them a step…"; in `task/standard` the next call added a message, then got "Which Priya in Workbench project?" with the address in the call.
**Cause** (read in the code): `task_setup._unclear` refuses a person no step writes to and offers only "write to them" or "leave them out". `_in_room` ignores the address when a room is named too.
**Approach:** a person the task is only about needs no message; a given, confirmed address settles who it is.
**Done when:** both requests make the task with no message and no question, with tests.

## 132. Bug: a task waits silently when a reply doesn't settle its step (eval, 2027-01-02)

**What the person sees:** both people answered, the task stays "in progress", and nothing more is sent or asked.
**Evidence:** `long_task/restart` and `world/company-2`: the reply gave a "module count", the ask was for a "participant count"; Posty noted the mismatch and did nothing else. The eval's wording is at fault for the mismatch; the silence is the app's. These tasks had no reminder time set, which may be part of why.
**Approach:** when everyone has answered and a step is still open, Posty asks the sender again or tells the person.
**Done when:** a fake-model test of an unclear reply ends in a follow-up or a notification.

## 133. Bugs: small faults in what's shown (eval, 2027-01-02)

- Raw `[room 1 #1]` in answers (27 of 383 development answers, 11 of them plain text). `citations.ROOM` matches `[room 1]` only.
- A reply draft can't take a subject (`draft_reply` has none), yet Posty says the draft has the subject that was asked for.
- A refused or incomplete tool call ("Not done", "Not set up yet") is often recorded as done. Read in the run data, not checked on screen.
**Goes with:** 103 (say only what happened).
**Done when:** each has a test.

## 134. The Workbench eval: fix its checks before the next run (found 2027-01-02)

The run: 6 Luna low, app `b32ec3bd`, 326 of 453 catalogue trials passed (4 errors). The code is `backend/evals/workbench/`; the run's scores are in `backend/evals/results/workbench-2027-01-02.json`. Fix in this order:
1. **Can't be passed:** `management/shared_capacity` and `dependency_cascade` expect an owner (Mei, Arun) that no mail or message names (6 trials). Every composed world (0 of 12) fails on one wrong check out of about 100.
2. **Fails right answers** (about 50 development trials): exact text ("cancel" against "cancelled", a full sentence against a phrase, "27 modules" against 27), `[room:1#2]` not stripped, "2:30 PM" against "14:30". In Confirm mode, a proposal that waits for Start counts as an unapproved change.
3. **Passes wrong ones:** "reminder tool off" passes when a task was made instead; "create a task" passes when it's only a proposal, or when nothing was done and a question was left open; a draft's subject isn't checked.
4. **Made-up data:** Priya Das is in every room, so every case is a name clash; reference codes trip the secret filter; `long_task` asks for participants and answers with modules; the routine's trigger mail doesn't mention the project (2 timeouts).
5. **Nobody answers Posty's questions**, so any question is a failure.
**Done when:** a saved right answer passes and a saved wrong one fails for each check, with no model calls.
**Done 2027-01-02:** 1, 2, 3 and 4 in `backend/evals/workbench/`; `regrade` now scores a recorded run from its saved end states (catalogue 326 → 387 of 453). **Left:** 5, nobody answers Posty's questions.

## 135. Evals grade the final state: matters, the brief, tasks and routines (asked 2027-01-02, for the eval step)

**What:** grade what the app holds at the end, not the wording, as Tau-bench does. The person: "wordings can be ignored here and final state can be verified".
- **Matters:** the important mail and its related threads end up in one matter, checked by ids.
- **Brief:** it refers to the important matters, checked by the references it holds. Then change the special instructions for the brief, and check that the expected references appear and others disappear.
- **Tasks and routines:** the same kind of check. More kinds can be added.
**What's stored that a check can read** (read in the code, not tried): `matter_threads` (which matter each thread is in) and `matter_events`; `brief_artifacts.sections` (the lead, new and open lines, each with its matter id) and `sources`; the planner's `tasks` and `reminders`; `routines`, `schedules` and `trigger_runs`.
**Goes with:** 134, the eval's own faults first.
**Done when:** each check passes on a right final state and fails on a wrong one, with no model calls.
**Built 2027-01-02:** `state_cases.py` (matters, the brief before and after an instruction, a wake-up) and a check of when a routine runs; checked with the scripted control only, no real model yet.

## 136. One wake-up for "when it comes, or at a time" (2027-01-02)

**Built 2027-01-02** (PC-49). Not tried with the real model.

"When Karthik writes, or tomorrow at 5 if not" needs two wake-ups, and the one that comes first doesn't cancel the other. One wake-up would hold both: `waits_for` with its clock left on, woken by whichever is first. Touches `wakeups.py` (due, arrival, missed, change), the tool's refusal, and how the Routines page shows it.

**Also seen:** in the eval case `brief/state` (6 Luna low), Posty was told to always include the vendor contract renewal and named it in the brief's opening line with no link to the mail. For the prompt work after the true score.

## To try

- **Posty sees what the app shows** (built 2026-11-24, `docs/AGENT_SYNC_PLAN.md`): on the real account with the real model, ask "What needs me today?" and "what things have been completed". Check that answers cite matters and tasks as numbered chips with real titles, that nothing done shows as overdue (the RCA case), and that the Agents page shows no detour alert for a day question. Ask first, since it spends the ChatGPT allowance. Remember to restart the backend and rebuild the frontend first: a running backend doesn't pick up code changes (on 2026-11-24 an old backend made it look as if the change hadn't worked).

## 77. See every waiting wake-up in one place (built 2026-12-24)

On the Routines page with the routines, by the day and by name (PC-14, PC-18 to PC-22), together with one-time waits for a mail or a room message (PC-17), since a wake-up is a routine that runs once in its chat (the person, 2026-12-24). The code: `modules/agent/waits.py` notices, `wakeups.py` and `routines.py` keep them, `frontend/ui/features/agent/routines/` shows them.

**Left out, not asked for:** repeating work inside an existing chat, and a mail routine that runs once in a new chat. The sidebar shows no count for missed ones; they lead the page under Needs you.
