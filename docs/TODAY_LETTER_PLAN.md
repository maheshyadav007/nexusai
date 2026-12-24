# Today: the letter you can finish

Status 2026-12-24: designed, not approved to build. Pictures and scripts: `output/today-letter-mockup/` (1 to 7 the letter, 30 to 35 the current lists).

## The page

- **The letter stays:** greeting, one sentence on what matters most, the envelope, P.S. and signature. The envelope is open while something needs the person, and closes and is sealed again when the last one is done.
- **Needs you:** one list of replies owed, to-dos due or late, approvals, and routines that stopped. A tick on the left, what Posty has ready on the right. A click opens the line in place. Five show, then "N more".
- **Your day / Posty's day:** two short lists of what is still to come, three each, then "N more".
- **Through the day:** small things that repeat within the day (drink water, stretch) are one round mark each. It fills a step per click and never becomes a row per time. A missed time is not late: the mark just stays lower.
- Rejected: the day as written paragraphs (too much to read), the ruler with two rows, everything on one line (names collide on a busy day).

## Opening "more"

- It opens in place. Nothing above the new lines moves; the rest of the letter slides down.
- "More" under either day opens both, so the columns stay level. One "Show less" closes both.
- What is still to come is first, then what is done, in grey: a tick for the person's, the result in words for Posty's.
- An opened list ends at about ten lines; past that, one link to To do or Routines.
- Nothing shows twice: a routine that stopped is in Needs you only.

## Through the day: on or off by default

Open question for Mahesh. Recommended: nothing is on by itself, and the section is not there until the first one is added. Adding offers icons (water, stretch, eyes, walk, …), a name, how often, from when to when, which days. The app can already repeat a reminder by the minute within set hours; the count per day, the icon and the mark are new.

## Closing one closes the other

Mahesh, 2026-12-24: a to-do can belong to a matter or a line of the brief; when one closes, the other closes by itself.

- To-do done: its brief line closes. Its matter closes when that was the last open thing in it; with others still open the matter stays, and says what is left.
- Matter or brief line done: every open to-do and reminder in it closes.
- The message says what closed with it, and one Undo opens all of it again.
- Suggested to-dos that were never kept don't hold a matter open.
- An agent finishing something still doesn't close the rest by itself, as today.

Read in the code on 2026-12-24 (not run):

| Case | Today |
|---|---|
| Matter done, to-do from one of its emails | Closes (`matters.done` → `conversations.close_work`) |
| Last to-do of an email conversation done | The conversation closes when it was waiting on the person (`conversations.task_finished`), and the brief follows |
| Matter done, to-do filed on the matter with no email, such as from a room | Stays open: `close_work` looks only by conversation |
| To-do with no email done | Neither the matter nor the brief line follows: `brief_follows_task` needs a conversation |
| To-do with a time (a reminder) ticked | Neither follows: nothing listens to `reminders.changed` for this |
| Suggested to-do still open in the conversation | Holds it open: `task_finished` counts it |

Each row needs a test, both directions, with Undo.

## Before building

New rows in `docs/CORE_FEATURES.md` for the envelope, the opened lists, Through the day and closing together. Replies prepared ahead ("Reply ready") are new and spend the model allowance each morning.
