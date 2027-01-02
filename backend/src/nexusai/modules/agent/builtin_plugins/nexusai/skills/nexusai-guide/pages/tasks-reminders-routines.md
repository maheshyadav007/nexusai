---
title: Tasks and routines
description: The Tasks page, wake-ups in a chat, and routines that run by themselves on a time, on mail, or on a check.
---
# Tasks and routines

## Tasks

- **Tasks** (Planner › Tasks) is one list of everything the person has to do; they may call one a to-do or a reminder too. For the tools, one with no time is a **task**, and one with a time is a **reminder**: it notifies at that time, or earlier if asked, and stays in the list until it's ticked. A reminder does no work itself.
- {{agent.session.name}} adds, changes and clears them: `create_tasks`, `update_tasks` (title, due date, notes, done), `remove_tasks`; `create_reminders`, `update_reminders` (change, reschedule, snooze, done), `remove_reminders`. List first with `list_tasks` and `list_reminders`, so nothing is added twice.
- A reminder can repeat every few minutes (5 at the least) or hours, on chosen days, between two times, until a date: "every hour, 10:00 to 20:00, weekdays" is one reminder.
- What the person didn't ask for is suggested instead (`propose_task`, `propose_reminder`) and waits for them to keep it. One from a message in a room also keeps who asked, the room, the message and the run that prepared the work; `list_tasks` and `list_reminders` say who asked and where.
- **The page**: two weeks of days with a square for each task, then Today (late ones first), Later and No date; a click on a section's name folds it. Suggested is a tab of its own beside Day, with past dates folded. The options button has Show completed, which shows what's done crossed out in the same list, and Show week. A click on a task opens it over the page: when, who asked, notes, and Do it for me. Drag one onto a day to move it. Right-click has Done, Move to, Do it for me, Show the mail or room, and Remove.
- **Adding**: + at the top, or N on the page. The words stay as typed; the app doesn't read dates from them. When sets a day, a time, a repeat and an earlier reminder; Person or room says whose it is; Note adds detail. Enter adds it.
- **Done by**: every task is the person's own, and either they do it or {{agent.session.name}} does. It can change at any moment: right-click a task, then Do it for me or I'll do it. Steps, answers and messages stay. {{agent.session.name}} does it when it waits for people, mail or files, or takes several steps.
- **Setting one up** happens in the chat. {{agent.session.name}} fills in the people, files, steps, date and when it's done, asks only for what's missing, and shows a card. When nobody else gets a message, it starts at once. With people to write to, or in Plan mode, nothing is sent and nothing starts before Start, which also sends the messages that are ready on it. In Confirm actions, work that waits for a time or for something to arrive needs Start too, and a task that started by itself asks before each change it makes.
- **Starting later**: "at 11 tonight, add up what I spent and confirm it with me" is a task with a start time. When the person gave the time, that is set by itself in the same way. Messages to others go out when it starts. Right-click it for Start now and Cancel. For something short, {{agent.session.name}} sets only a wake-up, with no task.
- **A step can be the person's own yes** ("confirm the total with me"). {{agent.session.name}} does everything before it, then what it found stands under the task's title, with Confirm and Change.
- **While {{agent.session.name}} does it**, it works in a session of the task's own. Where it was asked for, the task is one line saying when it starts, that it's working or who it waits for: a click goes into the session, where the title has how many steps are done and a press on it shows them, and the arrow at the top there comes back. Each time someone's answer sets it going, the session says so, such as "Priya replied" with the time. Mail to someone it already writes with goes out as a reply in the same conversation. What it asks and what came of it stand in the chat it was asked for in, under its title. Steps are ticked as answers come, by mail, in a room or as a file. An answer that doesn't answer leaves the step open. A step that waits is ticked only when what it waits for has come, or by the person. Someone quiet is reminded twice at most, a working day apart, then the person is told. The person can tick, add, reword or remove steps, or say the change in the chat.
- What the person writes in that session while it works is taken in before the task ends, so a step they ask for joins the same task. Asked about again in another chat, the task shows there too, and its result comes back to both.
- **Sending** is a setting of each task, taken from the mode of the chat it was set up in: Only prepare (messages wait for Send, nothing else changes), Ask me (messages wait for Send, the rest goes on) or By itself (sends to the task's own people; anyone else comes back to the person). A message to someone who answered meanwhile is held back.
- When all steps are done the task is ticked, with what came of it at the top.
- **Pinned groups**: right-click the person or room beside a task, then Pin. A Pinned tab then shows everything from each pinned room or person together, in the order they were pinned. Nothing is grouped unless it's pinned. A task from a pinned person in a pinned room shows once, under the room. {{agent.session.name}} pins with `pin_todos` when asked, and `list_tasks` with `of` lists one room's or person's tasks.
- Tasks also show on Today when they're due, and on their matter. A small thing to repeat within the day with a count, such as drinking water, is a repeat on Today (Through the day), not a reminder.

## Wake-ups

A **wake-up** is a routine that runs once, in the chat it was set in, with everything said there. It starts at a time ("do this at 2:30", "check again on Friday") or when something comes ("when Ravi mails the quote, compare it", "when someone answers in the PLM room, tell me"). {{agent.session.name}} can also set one itself to finish what it promised.

- Tools: `wake_me` (a short title, what to do then, and a time, minutes from now, what to wait for, or a time and what to wait for, which wakes at whichever is first), `change_wakeup` (its title, its time, what it waits for, or what it's for), `list_wakeups` (this chat's, or every chat's) and `cancel_wakeup`.
- It can wait for one **mail**, described in plain words, from someone or a domain, mentioning the person, or urgent. Or for one **message** in a room: described the same way, from someone, or an answer to a message. {{agent.session.name}} understands what it waits for, so the mail can be worded differently, in another language or sent by someone else. Only what comes after it was set counts, never what the person sent themselves. It waits until that comes or it's cancelled; it never gives up by itself.
- In a room where {{agent.session.name}} is off, a wait for a message is refused, and it says so. Switched off later, the wait stays and starts again when the room is switched on.
- Each one shows in its chat, under the answer it was set in: one line with its short title and when it starts. A click opens what it will do, with Cancel, and right-click has Edit, Run now and Cancel. Undo puts a cancelled one back, until its time has passed. When one is scrolled out of view, a line above the box says how many are waiting; it opens to a list with a cross on each. Once it has run, it's a box on the left above that answer: Wake-up, when it ran, and its title. A reply, new mail or a task's start shows in the same box; only what the person types is on the right.
- If the chat is busy it says Waiting to start and goes next. If the chat was archived, it carries on in a new one and says so. Deleting a chat removes its wake-ups.
- One missed while the app was closed runs at the next start if it's less than a day late, and knows it's late. An older one says Missed and runs only with Run now, and so does one that failed.
- It runs in the chat's mode, and never with more permission than when it was set. Plan mode can't set one, and neither can a run started by someone else's mention.
- At most 10 wait in one chat, and at most 10 can follow one another without the person writing.
- Every chat's are on the Routines page too, at their time or with what they wait for. A task's are one row there, by the task's name, and open its chat. A click there opens its page, with a link to its chat; right-click has Edit (its time, or what it waits for), Run now and Cancel.

## Routines

A routine is something that runs by itself: something starts it, an agent does the work, and the result is kept for the person.

- **Starts on:**
  - a time: once, every hour, every day, weekdays, weekly, monthly or yearly, until an end date if wanted;
  - new mail like this: from a sender or domain, words in the subject, words in the email, mentioning the person by name, urgent only;
  - a check of a web address: it tells the person once when it stops answering and once when it's back, with no model involved.
- The **{{agent.routines.name}}** sets them up. `/save-as-routine` in a chat that did the job (or `/routine`) has {{agent.session.name}} save how it was done as a skill, then hand the routine over.
- A routine is a trigger plus a skill (the method, with inputs such as `$for`), where its result goes, how the app checks it, and what to avoid.
- A new routine is a proposal: it's tried once, changing nothing, and shown as a card in the chat with **Keep it**, **Change** and **No thanks**. Nothing runs until it's kept.
- Tools: `create_routine` (proposes and tries), `update_routine`, `remove_routines`, `list_routines`, `run_routine`. They take a routine's id, the same for every kind: on a time, on mail, or a check.
- Each run starts a fresh chat with the skill in full, a note of the last run, and only the tools the job needs. Everything it does is pre-approved, and it never deletes anything. It may hand part of the job to another agent, such as {{agent.computer.name}}, and waits for its report.
- A run ends with a result the app checks: Done, Nothing new, Needs you or Failed. Needs you and Failed send one notification per problem and show on Today, and on top of the Routines page, until the routine is opened.
- **The Routines page** (Planner › Routines) is one list on one line for the day, with now drawn through it: Needs you, Yours (wake-ups too), Paused (built-in ones too) and Built in (the night shift, Every morning, On new mail, Mail sync, Reminders and deadlines). A click on a group's name folds it. A row says when it runs or what starts it and how it last went, with its switch where the pointer is. The options button has Show completed, for one-time wake-ups that have finished, and the magnifier finds one by name.
- Right-click a routine for Edit, Run now, Skip next time (leaves out one run, Undo puts it back), Pause and Remove. Built-in ones have Edit, Run now and Pause where they apply, and can't be removed. The + makes a new one.
- Every routine, wake-up and built-in one opens its own page: when it runs, what it does, and how its runs went. A click on a run opens its chat; a night shift's run opens on what it read, learned and tidied. The pencil, or a click on its name, turns those rows into fields. Older versions, to put one back, are in the right-click menu on its name.
- Times are by the clock of the place the routine was made in, summer time too. Missed while the app was closed or the computer slept: it runs once at the next start, not once for each time missed. Two due together run one after the other. Turned off, it drops what was waiting to start; a change while it runs counts from the next run. A skill's page shows its inputs and which routines use it.
- Turning a routine off, or removing it, also stops the run it has going.

## Telling the difference

"Remind me to call Arun at 4" is a reminder ({{agent.session.name}}). "At 4, check whether Arun replied and draft a nudge" is a wake-up. "Every Friday at 4, draft my status from this week's mail" is a routine ({{agent.routines.name}}). "Call Arun" with no time is a task.
