# To do: Tasks and Reminders as one page

Design drawn 2026-12-24, waiting for the person's yes. Nothing is built. Pictures, video and script: `output/todo-redesign-mockup/`.

## The page

- **One page, "To do".** A reminder is a to-do with a time. Two pages made the person look twice to know what today holds. Routines stays apart: that is Posty's work, this is the person's.
- **Two weeks on top**, one mark per to-do: done is grey, late is an amber outline, the next timed one is red. Drop a to-do on a day to move it. Same marks as the Routines ruler.
- **Add** is one line: "Book the lift inspection Tue 3pm". The date is read in code, shown before Enter, and never by a model.
- **Day:** Today (late first), Suggested, Later, No date. Later has no month headings; long sections fold.
- **Pinned groups:** a room or person the person pins becomes a group. Nothing else is grouped. See below.
- **One quiet phrase per row**, the first that applies: looks done, Posty's notes ready, waiting N days (from 2 days).
- **A click opens it in place:** what was asked, in the asker's words, then When, Asked by, Notes. Each is edited where it stands.
- **Suggested:** a dashed circle. Click the circle to keep it; right-click to dismiss.
- Right-click for actions. a pinned group replaces the filter (NY-12).

## New in the app

| What | Today |
|---|---|
| Reminders on the same page, ticked off by the person | A reminder counts as done once it goes off. It would stay in Today until ticked. Needs a new state |
| A time on a task | Tasks hold a day only. Kept as a reminder linked to the task (`reminders.task` exists) |
| Reading the date from the typed line | Pickers only |
| Two weeks on top, and moving by dropping | Not there. The right-click menu does the same for the keyboard |
| "Waiting N days" and the asker's words | The message is known; its time and text aren't sent with the task |
| Pinned rooms and people | A filter by room and by person exists |

## Kept

Both tables, Posty's task and reminder tools, "Do it for me", "Posty's notes", repeats and their rules, opening the room or mail at the message. Old links to either page open this one. Motion follows the reduced-motion setting.

## To check while building

Repeating to-dos: ticking one finishes today's and leaves the next. Hundreds of to-dos. A narrow window (the two weeks become one).

## Pinned groups

Mahesh, 2026-12-24: no groups made by themselves; what the person pins becomes a group. The layout is theirs to choose. The row of names beside All is dropped. Pictures 1 to 11 still show the old switch; 20 to 24 are the current ones.

Same in both:
- Right-click the name on a to-do, or the room in Messages, to pin it. "Jin in plm-core" offers both. Unpin the same way, or on the group's heading.
- With nothing pinned there is only the list by day.
- A to-do from a pinned room by a pinned person sits once, under the room.
- Groups stand in the order pinned, their to-dos by day, late first. A pinned one with nothing to do shows no heading.
- One person, two addresses: joined when the full name matches exactly, else kept apart; never guessed.

**A. Pinned on top.** Each group with its first three and "2 more", then everything else by day. The two weeks count everything, and "2 late" at the top right goes to the late ones. In a small window (24) Today is out of sight below the groups.

**B. Day and Pinned (recommended).** Day holds everything in time order; a small pin takes the place of the mail or room icon on a to-do from a pinned group. Pinned shows only the groups, whole, with their own two weeks. The switch is there only when something is pinned, and the page opens on the one used last. What is typed on Pinned goes to Day.

Why B: in A today's work is split over two places and moves down with every pin. In B, Day is always the whole day.

## People who already use the app (read in the code 2026-12-24, not yet run)

Both tables stay and nothing is copied between them. The page shows them together, so no row can be lost in a move.

| Today | After the update |
|---|---|
| Open tasks, notes, dates, who asked | The same. A late task stays late |
| A task in progress | Still so, set in the opened to-do |
| Reminders still to come | To-dos with that time. They ring as before |
| Reminders that already went off (`fired = 1`) | Marked finished by the migration (new `reminders.completed`, filled from `due_at`), so none shows as late. They can't ring again: ringing looks only at `fired = 0`, which isn't touched |
| Repeating | Keep their rule and next time. The latest ring stays for its day, then gives way to the next; missed ones never pile up |
| A task with its own reminder (`reminders.task`) | One row: the task, with the next reminder's time |
| Suggestions | Still waiting under Suggested |
| Finished | Kept. Reminders are listed for 30 days, as now |
| Links and old notifications to `/planner/reminders` | Open To do |
| Posty, other agents, connected apps | The same tools, names and permissions, so skills and routines keep working. Lists also say when a reminder went off but isn't ticked |

Code that reads `fired = 1` as finished has to read `completed` instead: `briefs.py` (what got done), `matters.py`, `mail_agent.py`, `work_tools.py` (list_reminders), `agent/module.py`, `planner/module.py` (a task's reminders, and the list).

**If the update goes wrong:** each migration is one transaction, so a failed one changes nothing, and the app copies its databases before upgrading (`backups.create(home, "upgrade")`). Two gaps to close with this work:
1. `/api/home/restore` answers only for a damaged Home. It should also work when an upgrade failed.
2. When the drive is too full the copy is skipped and the upgrade goes on. It should stop and say so.

An older version won't open upgraded data. Going back means the copy, without what was added since.

**Test before merging:** a Home made by the version before, with every row of the table above, upgraded; nothing rings, nothing new is late, counts match.

## Decided 2026-12-24

Layout B: Day and Pinned tabs. Being built.

## Adding a to-do (drawn 2026-12-24, waiting for a yes)

Pictures 30 to 38 and the video 39 in `output/todo-redesign-mockup/`, drawn by `draw-add.cjs`.

- **One line.** "What needs doing?" opens with three quiet choices under it: When, Person or room, Note. The words it read as a time or a person are tinted in the line, and the choice below says what it understood. The new to-do's square shows on its day before Enter. Clicking a tinted part makes it plain words again.
- **By clicking.** When opens Today, Tomorrow, Next week, No date, a month, then Time, Repeat and Remind. The same fields, no separate form.
- **Note.** Shift+Enter or the Note choice writes under the title. A jotted note is a to-do with no date, not a third kind of thing.
- **Time passed.** Says so and offers the next one that makes sense. An unclear time stays plain words, with no date, instead of a guess.
- **Several lines pasted.** Shown as that many to-dos, each with what it understood, or kept as one with a note.
- **From a mail or message.** Right-click, Add to do: the same line, with the title, person and link filled in.
- **Languages.** Titles in any language. Time words in English, and the common Korean ones (내일, 월요일 9시, 매주).
- **Posty.** One reader in the backend, used by the line and by Posty's tools, so the same words give the same to-do. Posty says back the day and time it set, with Undo, and asks only when the time can't be known.

| Time | Today | To build |
|---|---|---|
| None, a day | Tasks | |
| A day and time | Reminders | |
| Every day, week, month, year, chosen days, every N minutes, until a date | Reminders | |
| Last day of the month | A monthly one on the 31st falls on the last day | Reading the words |
| "in 2 hours", "next Friday" | | Reading the words |
| Due at one time, reminded earlier | A task's day with a separate reminder | One to-do that has both, repeating too |
| Notes on one with a time | Tasks only | Reminders too |
| Choosing a room | Filled in only from a message | By hand |
