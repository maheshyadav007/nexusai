# Today: the letter you can finish

Status 2026-12-24: the final proposal (160 to 163) was approved and is built (NY-20 to NY-23). The rest of this file is how it got there. Pictures and scripts: `output/today-letter-mockup/` (1 to 7 the letter, 30 to 35 the lists opened, 40, 41 and 43 a full day and the two to start). 110 and up are the current look; 30 to 43 show how the lists open.

## The page

- **The letter stays:** greeting, one sentence on what matters most, the envelope, P.S. and signature. The envelope is open while something needs the person, and closes and is sealed again when the last one is done.
- **Needs you:** one list of replies owed, to-dos due or late, approvals, and routines that stopped. A tick on the left; on the right the saved action (see What the app knows). A click opens the line's matter, as today: no card. Five show, then "N more".
- **Your day / Posty's day:** two short lists of what is still to come, three each, then "N more".
- **Through the day:** small things that repeat within the day (drink water, stretch) are one round mark each. It fills a step per click and never becomes a row per time. A missed time is not late: the mark just stays lower.
- Rejected: the day as written paragraphs (too much to read), the ruler with two rows, everything on one line (names collide on a busy day).

## The look (waiting for Mahesh's yes)

Mahesh, 2026-12-24: no pictures (90 to 115). Too risky, and too much upkeep across tabs and views. Out before that: the ribbon, the card, the front page, the sun (50 to 85).

**Proposed: the page in 110 without the landscape.** The greeting in the centre with the seal beside it, what needs you, your day beside Posty's day, the small repeats in a row, the P.S. and the signature.

- Changes the Today page only. The sidebar, the chat and other tabs stay as they are.
- Uses the seal, fonts, colours and rows the app has. New to draw: only the small repeats.
- Follows the page's own width: one column with the chat open (540 px wide in a 1280 window), the two days beside the list when there is room.

### Not the opening (120 to 129)

A sealed envelope to open each morning. Mahesh, 2026-12-24: too much, one more click every day. The beauty comes from motion and look and feel, never from opening the content.

### Moving light (waiting for Mahesh's yes)

Everything is on the page at once, nothing to click. Behind the words, soft light lies on the paper, and the shadows of a few leafy branches sway slowly through it. To try: `output/today-letter-mockup/living.html`.

- In light mode the light follows the clock: pale in the morning, warm in the evening. The slider is only for trying it.
- In dark mode it is moonlight all day, on the same dark page; only the angle of the shadows moves with the clock (130). A dimmed sun was tried and looked muddy brown.
- Shadows are strongest in the empty space at the bottom and right, faint behind the words.
- One small drawing program (a shader), no pictures. If the computer can't draw it, the plain page shows.
- With Reduce motion on, the light stays still. In the app it must also stop when Today isn't showing, and have a switch in Appearance.
- `ui/DESIGN_DIRECTION.md` bans looping animations and gradients, so this needs to be written there as the one exception.

### One light for the whole window (140 to 148, waiting for Mahesh's yes)

Mahesh likes the light, but not on Today alone: the panels and the other screens must be in harmony with it. So it belongs to the window, not to a page. Drawn on the app's real screens with `draw-light.cjs`; `living.html` switches between screens.

- The light lies once, behind everything (`AppShell`'s desk). The sidebar, top bar, page and chat have no colour of their own and let it through; the hairlines between them stay.
- On Today the leaves move, at full strength. On every other screen they fade to under half and come to rest, and nothing is drawn again until something changes.
- A screen adds nothing for it. What you type in or press (the message box, search, buttons) stays solid.
- The one special case: where the chat floats over the page (Mail in a 1440 window), it paints its own part of the same light, or the email shows through.
- Still to check when building: open documents, Messages, long threads, sticky headers (they need the same treatment as the floating chat), and battery use.

Mahesh, 2026-12-24: no, the window still doesn't feel like one piece. No more backgrounds of any kind.

### Living threads across the page (150)

From the name Loom. Every panel and every other screen stays exactly as it is. On Today, the thin line between the to-dos and the day loosens into two strands of fine threads, yours (seal red) and Posty's (ink), that weave slowly around each other. To try: `output/today-letter-mockup/weave.html`.

- They grow out of the page's hairline and end in it, so they belong to the lines the app already has.
- Finishing a to-do, or touching the threads, sends a ripple through them.
- On any other screen they settle into the straight line under the title and stop drawing.
- About 90px in the middle of the page, no background, no picture, nothing to click. A small canvas drawing in theme colours, light and dark. With Reduce motion on, the threads stay still.
- A full day needs that room for lines: check it with the busy day before building.
- It is a motion that never stops, so `ui/DESIGN_DIRECTION.md` would name it as the one exception.

Mahesh: it feels like it's in the middle of the page, and look at the Loom logo.

### The living logo (151, waiting for Mahesh's yes)

The Loom logo is a woven disc of two strands, one dark and one grey: you and Posty. It sits at the top right of Today in the wax seal's place, drawn as fine threads, so nothing is left in the middle of the page. To try: `output/today-letter-mockup/mark.html`. The shapes are the logo's own (`output/loom-icon/svg` in the main folder).

- The page opens and the disc weaves itself in about a second. Nothing to click.
- Your strands are loose while your to-dos are open and ripple slowly together. Posty's are nearly tight, because its night's work is done.
- Finish a to-do: a thread leaves its circle, goes into the disc, and your strands pull tighter. With everything done it is exactly the Loom logo.
- The same logo sits still beside the name in the sidebar on every screen. All other screens stay as they are.
- The seal's date and "updated" time move to the disc's tooltip.
- Depends on the rename to Loom, which is on hold until the weekend of 2026-12-26.
- A slow motion that never stops: the one exception to write in `ui/DESIGN_DIRECTION.md`. With Reduce motion on, it stays still.

Mahesh: the logo is repetitive (it is already in the sidebar). Finalise.

### Final proposal (160, approved and built 2026-12-24)

Only what he liked, `final.html`: the app's look unchanged, the title in the centre, the wax seal at the top right, the to-dos, "Your day" beside "Posty's day", two small repeats. No background, threads, envelope or logo. Two small motions, only when the person does something: a pen stroke through a finished line, and the level rising in a repeat's circle. No motion runs by itself, so the design rules stay as they are.

Mahesh asked for clearer spacing and the "more" buttons (161, 162). Three parts with real room between them: 40px under the greeting, one hairline before the days, 46px a line in what needs you and 32px a line in the days. "N more" sits under each list, in line with its words, and works as below. On a 1366 by 768 laptop with the chat open, the P.S. is a short scroll away.

## Opening "more"

- It opens in place. Nothing above the new lines moves; the rest of the letter slides down.
- "More" under either day opens both, so the columns stay level. One "Show less" closes both.
- What is still to come is first, then what is done, in grey: a tick for the person's, the result in words for Posty's.
- An opened list ends at about ten lines; past that, one link to Matters, To do or Routines.
- Nothing shows twice: a routine that stopped is in Needs you only.

## When there is a lot and little room

- **The letter fits the window.** Shut, it never needs scrolling, however much there is. On a small laptop (1366 × 768) the greeting and envelope get smaller, four lines and two times a day show, and the round marks sit in one row without a heading. On a big screen: five and three.
- **The lead stays two lines** and says what can't wait, not how many there are. Each line is one sentence: one line on a small window, two at most on a big one.
- **What shows first:** due soonest, then late, then someone waiting longest, then the rest. The app orders it, not the model.
- **"N more"** opens up to ten lines, which fills a small screen; the rest is one link, "13 more in Matters". Today never becomes a second To do page.
- If the window is shorter still, the page scrolls; the lists don't get scrolls of their own.

## What the app knows about a line

Mahesh, 2026-12-24: no card on a click, and no labels the app doesn't have ("Reply ready", "Notes ready" and "Summary ready" are gone). Read in the code the same day:

| Shown | Source |
|---|---|
| The line's words | The brief: one plain sentence, with its matter (`BriefLine`) |
| Tick | The matter's Done, today in the right-click menu |
| **Reply, Do, Decide, Read** | Mahesh, 2026-12-24: label the line with the saved action. The Mail agent stores one per email (`threads.next_action`). The brief line doesn't carry it; the matter has it only as words (`MatterRow.next`), and an open to-do's title replaces them, so it needs to be its own field. With several emails in a matter, the newest one's action |
| **Open** | A routine that failed or needs the person (`RoutineAttention`, today under the brief) |
| No label | No saved action (none), or a to-do that didn't come from mail |

Reply opens the mail with a draft started, as the existing Draft reply link does. The other three open the matter, the same as a click on the line. When a new email changes the action, the label follows.

The greeting's sentence is a count made by the app, so it never repeats the brief's first line. Routines show their names only.

**How well the action is detected**, from saved test results on invented work mail, no new run (the action field alone):

| Run | Right |
|---|---|
| 6.1 Terra, Medium, 2026-12-14 | 15 of 15 |
| 6 Luna, Light, 2026-12-14 | 13 of 15; both misses were HR broadcasts hiding something to do. The two passed in a rerun of the 3 HR cases after the prompt was changed |
| 6 Luna, Medium, whole mailbox, 2026-11-15 | 35 of 37; both misses were code review mails, left without an action |

Not measured: real mail, and whether the brief's lines match the actions, since no test covers the brief on a real model.

To-dos open on the To do page, which is where their fields are edited.

## Through the day: two to start

Mahesh, 2026-12-24: two by default (drink water, stretch), which the person can remove and add again.

- Right-click: Done once, Edit, Remove (with Undo). Adding one offers the two first, then the other icons.
- Removed stays removed: an update or a restart never brings one back.
- A + after the last one opens the small card: name, icon, every, from, on (163). Mahesh asked for it, so with none left the title and the + stay.
- Proposed: the two starting ones have no pop-up until the person turns it on in Edit, so nobody gets reminders they didn't ask for. One the person adds has it on.
- The app can already repeat a reminder by the minute within set hours; the count per day, the icon and the mark are new.

## Closing one closes the other

Mahesh, 2026-12-24: a to-do can belong to a matter or a line of the brief; when one closes, the other closes by itself.

- To-do done: its brief line closes. Its matter closes when that was the last open thing in it; with others still open the matter stays, and says what is left.
- Matter or brief line done: every open to-do and reminder in it closes.
- The message says what closed with it, and one Undo opens all of it again.
- Suggested to-dos that were never kept don't hold a matter open.
- An agent finishing something still doesn't close the rest by itself, as today.

How it was before this was built, read in the code on 2026-12-24. Every row now closes both ways (`backend/tests/test_closing_together.py`):

| Case | Today |
|---|---|
| Matter done, to-do from one of its emails | Closes (`matters.done` → `conversations.close_work`) |
| Last to-do of an email conversation done | The conversation closes when it was waiting on the person (`conversations.task_finished`), and the brief follows |
| Matter done, to-do filed on the matter with no email, such as from a room | Stays open: `close_work` looks only by conversation |
| To-do with no email done | Neither the matter nor the brief line follows: `brief_follows_task` needs a conversation |
| To-do with a time (a reminder) ticked | Neither follows: nothing listens to `reminders.changed` for this |
| Suggested to-do still open in the conversation | Holds it open: `task_finished` counts it |

On a phone the two days stand one under the other: beside each other, names broke in the middle of a word.
