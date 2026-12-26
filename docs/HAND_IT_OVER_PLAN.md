# Hand it over: tasks Posty can do

Decided 2026-12-25. Built 2026-12-26 (part B). Every task is the person's own. The person does it, or Posty does, and that can change at any moment. There is no other kind: To do and Routines are views of the same thing, and the word is always "task".

## The record

- `tasks` (planner) also holds: done by, done when, sending, its chat, the chat it was set up in, started, the next reminder time, what came of it, and why it needs the person. Everything has a default, so a task from before reads as it did.
- Beside it: `task_people`, `task_steps`, `task_files`, `task_messages`, `task_answers`. `removed_tasks` keeps a removed one for Undo. Read in `planner/parts.py`, changed by the commands in `planner/work.py` and `planner/outgoing.py`.
- "Working", "waiting for you" and "waiting for others" are worked out from the steps and messages, never stored.

## How Posty works on one (`agent/task_runs.py`)

- `sync` looks at every task Posty is doing and starts what can go on. It's called on any change, when a run ends and when the app starts, so a restart, a tick and an answer all end in the same place.
- A run is a wake-up in the task's own chat, one at a time. It ends when all that's left is an answer or a Send.
- What comes (a mail, a room message, a file) is noted on the task before anything runs, and read by the next run. A wait ends only when its step is done.
- Reminders: one time per task, two per person at most, a working day apart, never on a weekend. Then the person is told.
- Two runs in a row that move nothing, or 50 runs in a day (`wakeups.max_per_task_a_day`), and the person is asked instead.

## Setting one up (`agent/task_setup.py`)

- `propose_task` in the person's own chat takes the whole task. Code checks each person: an address counts only when the person gave it, a note in memory has it, or just one person fits. Everything missing comes back in one answer, for one `ask_user` call.
- Nothing starts before Start. Start also sends the messages that are ready on it.

## Starting at a time, and the person's yes (2026-12-26)

- A wake-up is the small unit: one run at a time. Posty picks a wake-up alone for something short, or a task when it's long, and the task wakes itself.
- `tasks.start_at` (local time) is set while the start hasn't come: stage `planned`. `task_runs._look` keeps one START wake-up at that time; `task_runs.begin` clears it as the run starts and sends what Start approved. Nothing else starts a run before then (`pulse`).
- `task_setup._starts_itself`: no Start to press when the person's own words have a time, nobody gets a message, and the mode doesn't ask first.
- A step with `waits_for.on = "you"` is the person's yes. Posty can't tick it. The app keeps Posty's last words as `result` and asks; Confirm ticks the step, and the task goes on or ends.
- A task is one row wherever wake-ups are listed (`wakeups.one_each`), and one line in the chat it was asked for in (`placeTasks`). Its chat has the way back (`TaskHeader`).
- `client/workRows.ts` is the one list of everything in hand, for Agents › Work and the count beside Agents.

## Sending (`agent/prepared.py`)

| Sending | Mode of the chat it's set up in | What happens |
|---|---|---|
| Only prepare | Plan | Messages wait for Send, nothing else changes |
| Ask me | Confirm, or Custom with sending on Ask | Messages wait for Send, the rest goes on |
| By itself | Auto, or Custom with sending on Allow | Sends to the task's own people. Anyone else waits for Send |

A message kept ready never pauses the chat. It goes once, however often Send is pressed, and not to someone who has answered meanwhile. The same holds for a single message asked for in a chat, without a task. A room's own chat, routines and helpers ask as before.

## Later

- Writing first to someone on a messenger with no shared room.
- Long work, wake-ups, reminders and routines move onto the same record, one stage at a time (part C).
