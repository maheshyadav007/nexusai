# What the app says to an agent during a run

The model sees these; the chat doesn't show them. Each is there because a small model skipped the step without it. Add a row here with any new one.

## A message of its own

| Note | When | How often | Where |
|---|---|---|---|
| **Keep what you found**, only if it's new and will matter another day | Posty, after 10 tool calls, counting each call when several run at once. Not when it saved something already | Once a run | `context.py` `KeepFindings` |
| **What this message asks for**: it's a task, it's a routine, or they told you something new | Posty, when a person wrote. As soon as a small question to the model says so | Once each | `finish.py` `Owed.early` |
| **Not done yet**: set up the task, the routine or the wake-up; or save what they told you | Posty, when it ends its reply without having done it | Once; twice for a task | `finish.py` `Owed.ask` |
| **Report your run** | A routine's run that ends without reporting | Once | `finish.py` `reported` |
| **New note on your task** from the person or whoever gave the task | An agent working on a task, at its next step | Each new note | `context.py` `TaskNotes`, `team.py` `take_notes` |
| **Budget nearly used**: finish the step, save a checkpoint, end | A long task's run | Once per limit, once a day for the daily one | `team.py` `budget_near_note` |

## Inside a tool's answer

| Note | When | How often | Where |
|---|---|---|---|
| **Set it up first** instead of doing it piece by piece | Posty sends, asks or hands out before the task, routine or wake-up is set up | One step held back | `finish.py` `Owed.instead` |
| **Same answer as last time** | The same call gave the same long answer | Each time. The third time the run pauses | `tool_errors.py`, `tools.py` `_after_call` |
| **This has failed N times**, try another way | The same call, or the same cause, failed twice | Each time | `tool_errors.py` |
| **Nothing new found**, stop searching | Two mail searches in a row brought nothing new | Each further one | `tools.py` `_nothing_new` |
| **This brief cites nothing** | A brief is saved without sources | Each time | `tool_checks.py` |

A tool that fails or can't run says so in its answer too (`tool_errors.py`, `results.py`). That's an answer, not a note.

## With the person's message, from the start

- **A skill or action picked with `/`**, in words (`chat_entries.py`).
- **What started the run and the time now** (`runtime.py` `ORIGIN_NOTES`).
- **What may help:** memory, documents, the day, chat rooms, open work (`runtime.py`, `prompts_builder.py`).
- **One thing to ask in passing**, once a day at most (`asks.py`).

## Saved without a note

A short answer Posty had to look up is kept by the app, however few calls it took (`found_answer.py`). Night shift reads the chats for the rest (`NIGHT_SHIFT_PLAN.md`).

On Gemini, a message right after a tool's result is sent inside that result (`gemini_api.py` `_contents`).
