# To do: Tasks and Reminders as one page

Designed, chosen and built 2026-12-24. Pictures, video and script: `output/todo-redesign-mockup/`.

## The page

- **One page, "To do".** A reminder is a to-do with a time. Two pages made the person look twice to know what today holds. Routines stays apart: that is Posty's work, this is the person's.
- **Two weeks on top**, one mark per to-do: done is grey, late is an amber outline, the next timed one is red. Drop a to-do on a day to move it. Same marks as the Routines ruler. A day says only its name, and its date on hover (2026-12-25: both together were cluttered, and cut off beside Posty).
- **Add** is one line: the words stay as typed, and the day, time, person and note are set by clicking.
- **Day:** Today (late first), Suggested, Later, No date. Later has no month headings; long sections fold.
- **Pinned groups:** a room or person the person pins becomes a group. Nothing else is grouped. See below.
- **One quiet phrase per row**, the first that applies: looks done, Posty's notes ready, waiting N days (from 2 days).
- **A click opens it in place:** what was asked, in the asker's words, then When, Asked by, Notes. Each is edited where it stands.
- **Suggested:** a dashed circle. Click the circle to keep it; right-click to dismiss.
- Right-click for actions. A pinned group replaces the filter (NY-12).

## New in the app

| What | Today |
|---|---|
| Reminders on the same page, ticked off by the person | A reminder counts as done once it goes off. It would stay in Today until ticked. Needs a new state |
| A time on a task | Tasks hold a day only. Kept as a reminder linked to the task (`reminders.task` exists) |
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
- Groups stand in the order pinned, their to-dos by day, late first. Pinned ones with nothing left share one quiet line at the end.
- One person, two addresses: joined when the full name matches exactly, else kept apart; never guessed.

**A. Pinned on top (not chosen).** Each group with its first three and "2 more", then everything else by day. The two weeks count everything, and "2 late" at the top right goes to the late ones. In a small window (24) Today is out of sight below the groups.

**B. Day and Pinned (chosen and built).** Day holds everything in time order; a small pin takes the place of the mail or room icon on a to-do from a pinned group. Pinned shows only the groups, whole, with their own two weeks. The switch is there only when something is pinned, and the page opens on the one used last. What is added on Pinned and belongs to no pinned group goes to Day, and the app says where.

Why B: in A today's work is split over two places and moves down with every pin. In B, Day is always the whole day.

## People who already use the app (run on older data, see the tests)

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

**If the update goes wrong:** each migration is one transaction, so a failed one changes nothing, and the app copies its databases before upgrading (`backups.create(home, "upgrade")`). Two gaps closed with this work:
1. `/api/home/restore` answers only for a damaged Home. A failed upgrade now puts the copy back by itself, and Try again runs it once more.
2. When the drive was too full the copy was skipped and the upgrade went on. It now stops, changes nothing and says so.

An older version won't open upgraded data. Going back means the copy, without what was added since.

**Test before merging:** a Home made by the version before, with every row of the table above, upgraded; nothing rings, nothing new is late, counts match.

## Decided 2026-12-24

Layout B: Day and Pinned tabs. Built.

## Adding a to-do (built 2026-12-24)

Mahesh, 2026-12-24: nothing is read from what's typed. The words stay as they are, and a time is set by clicking.

- **One line.** "What needs doing?" opens with three choices under it: When, Person or room, Note. Enter adds it and the line is ready for the next. The new to-do's square shows on its day before it's added.
- **When:** Today, Tomorrow, Next week, No date or a day in the month, one click each. Under them Time, Repeat (every day, weekdays, week, month, year, chosen days, or through the day) with an end date, and Remind, from at the time to a week before. A time that has passed is said, not changed.
- **Person or room:** people who asked before or have a chat with the person, rooms, or any name typed.
- **Note:** Shift+Enter or the Note choice. A jotted note is a to-do with no date, not a third kind of thing.
- **Posty** sets every part in one call, says back what it set, and asks when the time isn't clear.

Left for later: several lines pasted as several to-dos, and adding one from a mail or a message by right-click. Posty does both when asked.

Pictures 30 to 39 in the mockup folder still show times read from the words; that part wasn't built.
