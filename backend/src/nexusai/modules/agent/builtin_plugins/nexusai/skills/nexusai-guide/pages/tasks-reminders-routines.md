---
title: Tasks, reminders and routines
description: Tasks and reminders, and routines that run by themselves on a time, on mail, or on a check.
---
# Tasks, reminders and routines

## Tasks and reminders

- A **task** is something to do, with an optional due date. A **reminder** tells the person something at a time; it does no work.
- {{agent.session.name}} adds, changes and clears them: `create_tasks`, `update_tasks` (title, due date, notes, done), `remove_tasks`; `create_reminders`, `update_reminders` (change, reschedule, snooze), `remove_reminders`. List first with `list_tasks` and `list_reminders`, so nothing is added twice.
- A reminder can repeat every few minutes (5 at the least) or hours, on chosen days, between two times, until a date: "every hour, 10:00 to 20:00, weekdays" is one reminder.
- What the person didn't ask for is suggested instead (`propose_task`, `propose_reminder`) and waits for them to keep it.
- They show under Planner › Tasks and Reminders, and on their matter.

## Routines

A routine is something that runs by itself: something starts it, an agent does the work, and the result is kept for the person.

- **Starts on:**
  - a time: once, every hour, every day, weekdays, weekly, monthly or yearly, until an end date if wanted;
  - new mail like this: from a sender or domain, words in the subject, words in the email, mentioning the person by name, urgent only;
  - a check of a web address: it tells the person once when it stops answering and once when it's back, with no model involved.
- The **{{agent.routines.name}}** sets them up. {{agent.session.name}} hands routine work to it, and `/routine` in the chat hands the conversation over. It asks the person before making one.
- Tools: `create_routine`, `update_routine` (change, pause or resume), `remove_routines`, `list_routines`, `run_routine` (run one now, in its own chat).
- A routine runs with {{agent.session.name}}'s prompt and tools, in its own chat. It can have a token limit (`token_limit`), off by default.
- The Routines page lists the person's own routines first, and folds away the built-in ones: the morning brief, reading new mail, and the checks. Each shows its last ten runs, with Run again for one that failed, and "New" until its last result is read.
- Turning a routine off, or removing it, also stops the run it has going.
- While a routine runs, nobody may be there to say yes. With YOLO off, a step that asks waits until the person answers.

## Telling the difference

"Remind me to call Arun at 4" is a reminder ({{agent.session.name}}). "Every Friday at 4, draft my status from this week's mail" is a routine ({{agent.routines.name}}). "Call Arun" with no time is a task.
