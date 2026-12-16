# Team rooms: agent teams as group chats

Status: planned, not started. Agreed 2026-12-14; to be taken up later. Rows IL-41 to IL-45 in `CORE_FEATURES.md` §17.

Scope split proposed 2026-12-15: Part 1 is Matrix-backed human messaging, verified mentions,
Posty's execution modes and room activity (`MATRIX_MESSAGING_PLAN.md`). This document covers
Part 2, agent-team collaboration, after that messaging foundation. Nothing is marked built.

## The idea

NexusAI's agents work like an organisation. Posty is the chief of staff (the "CEO" of the team); it makes teams, each with a lead and members (Stark leads JARVIS, Ultron, Friday and Veronica). Each team gets a **room**: a group chat like a human team's, where the lead is the admin.

- What you write in a room goes to its **lead**. `@handle` reaches any member.
- Every hand-over, question, answer and report shows in the room as an `@` message ("@stark → @jarvis: open the debate…"), so the team's work reads like a team chat.
- Later, **people** join the same rooms (Knox/Matrix through the Messages module), on the same timeline, mentions and admin. Agents first, people second, one framework.

## The one rule: the room is the view, tasks are the contract

Agreed with the person: the room is a readable view, and the backend stays as it works today.

- A task records who owes whom what, when it's done and who checks it (`team_tasks`, `agent_channel`, wake, verify). Free chat on its own makes weak models lose track of who owes what, and it loops.
- So each `@` hand-over in a room creates a task underneath, and each report closes one. The room renders task events; it never replaces them.
- The loop check (same call, same answer, three times) and the daily limits already cover agents talking freely.

## What exists and what changes

| Piece | Today | Change |
|---|---|---|
| Rooms, timeline, `@` mentions, outbox | Messages module: rooms from source plugins, room sessions, `@posty` tags (`docs/MESSAGES_CONTRACT.md`) | A team is one more kind of room, with agents as members beside the person |
| Who leads | `mayAssignTo` in the agent file; `create_plugin` `leads` | The room's admin is the lead; Posty makes the room when it makes the team |
| Your message reaching the lead | You talk to Posty, Posty assigns | A room message goes to the lead (`SessionRuntime.dispatch`, the same wake path); `@x` goes to x |
| Agents talking | `team_assign` / `team_message`, seen under Tasks | Each task event is also a room message; tasks stay one click behind each |
| Teammates talking | Not possible: only the giver and the one doing a task message about it | Members of one team may `@` each other: an ask with an answer, a small task underneath |
| Changing a team | Posty can only create a plugin | An edit-team tool (lead, add, remove) and the same by hand; the chart draws nested teams |
| What each agent reads | Its task and thread | Only messages to it, its tasks, and a running summary of the room, never the whole room |

Rules that move: "Mentions: people only" holds outside team rooms; inside them agents may `@` each other.

## Steps (each needs its screen's mockup approved first)

1. **Team room made with each team** (IL-41): lead as admin, members listed; task events shown as `@` messages.
2. **Writing in the room** (IL-42): to the lead by default, `@` to anyone; each hand-over makes a task, each report closes it.
3. **Teammates `@` each other** (IL-43), each agent reading only what's addressed to it plus the room's summary.
4. **Edit a team and nested teams** (IL-44): Posty's edit-team tool, the same by hand, the chart drawing a lead under a lead.
5. **People in the same rooms** (IL-45): Knox/Matrix members alongside agents; agents are woken, people reached through the plugin's outbox.

## Related fix to make first

A message to another agent sent while a tool call is still running can leave the chat's history out of order. Since 2026-12-14 a call with no result gets a stand-in before each model call. The full fix is to queue a message to another agent until the running call finishes, shown as waiting. Rooms make this common, so it comes before step 2.
