---
title: Tasks, reminders and routines
description: Tasks and reminders, wake-ups in a chat, and routines that run by themselves on a time, on mail, or on a check.
---
# Tasks, reminders and routines

## Tasks and reminders

- A **task** is something to do, with an optional due date. A **reminder** tells the person something at a time; it does no work.
- {{agent.session.name}} adds, changes and clears them: `create_tasks`, `update_tasks` (title, due date, notes, done), `remove_tasks`; `create_reminders`, `update_reminders` (change, reschedule, snooze), `remove_reminders`. List first with `list_tasks` and `list_reminders`, so nothing is added twice.
- A reminder can repeat every few minutes (5 at the least) or hours, on chosen days, between two times, until a date: "every hour, 10:00 to 20:00, weekdays" is one reminder.
- What the person didn't ask for is suggested instead (`propose_task`, `propose_reminder`) and waits for them to keep it. One from a message in a room also keeps who asked, the room, the message and the run that prepared the work; `list_tasks` and `list_reminders` say who asked and where.
- They show under Planner › Tasks and Reminders, and on their matter.

## Wake-ups

A **wake-up** has {{agent.session.name}} carry on in the same chat at a later time, once, with everything said there: "do this at 2:30", "check again on Friday". {{agent.session.name}} can also set one itself to finish what it promised.

- Tools: `wake_me` (a time, or minutes from now, and what for), `list_wakeups` and `cancel_wakeup`, for the chat it's in.
- Each one shows in its chat, under the answer it was set in: its time, what it's for, and Cancel. Undo puts a cancelled one back, until its time has passed. When one is scrolled out of view, a line above the box says how many are waiting; it opens to a list with a cross on each. Once it has run, its marker sits above that answer.
- If the chat is busy it says Waiting to start and goes next. If the chat was archived, it carries on in a new one and says so. Deleting a chat removes its wake-ups.
- One missed while the app was closed runs at the next start if it's less than a day late, and knows it's late. An older one says Missed and runs only with Run now, and so does one that failed.
- It runs in the chat's mode, and never with more permission than when it was set. Plan mode can't set one, and neither can a run started by someone else's mention.
- At most 10 wait in one chat, and at most 10 can follow one another without the person writing.
- They aren't routines and don't show on the Routines page.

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
- A run ends with a result the app checks: Done, Nothing new, Needs you or Failed. Needs you and Failed send one notification per problem and show on Today until the routine is opened.
- Each routine has its own page: what it does, its inputs, its runs with Run again, and in ⋯ More: Change in the chat, Change when it runs, Versions (put an earlier one back) and Remove. A skill's page shows its inputs and which routines use it.
- Turning a routine off, or removing it, also stops the run it has going.

## Telling the difference

"Remind me to call Arun at 4" is a reminder ({{agent.session.name}}). "At 4, check whether Arun replied and draft a nudge" is a wake-up. "Every Friday at 4, draft my status from this week's mail" is a routine ({{agent.routines.name}}). "Call Arun" with no time is a task.
