---
title: The agents' tools
description: Every tool the agents have, by area, with its limits.
---
# The agents' tools

Not every tool is in an agent's list at the start. The ones it reaches for first are; `find_tools` finds the rest by a few words for the job, and what it finds is usable from the next step. A skill's tools come with it when it's loaded.

Lists and long reads come in parts: ask for the next page or the next part (`page`, `offset`) instead of starting again.

## Mail: finding and reading

- `search_mail`: mail and attachments by words, names, addresses, sender, dates, attachment or folder; or by meaning. See the search page for the search words.
- `list_mail`: conversations in a folder or category, newest first.
- `read_thread`: whole conversations by id, up to 10 in one call. When space is short the oldest messages are left out first; `skip_newest` reads further back.
- `read_recipients`: who a message went to, when that changes what to do.
- `list_mail_folders`, `list_rules`, `list_drafts`.

## Mail: changing

- `update_mail`: folder, status, flag, read, or archive, for many conversations in one call.
- `trash_mail`: to Trash. Nothing is deleted on the server.
- `draft_reply`, `draft_forward`, `save_draft`: drafts for the person to check; they never send. `remove_drafts`.
- `send_mail`: with Sending mail on Auto, or Do everything without asking on, it sends. Otherwise, and in Plan and Confirm, it keeps the mail ready in the chat with a Send button, and nothing pauses. On a task it goes by the task's own Sending.
- `create_mail_folders`, `update_mail_folders`, `remove_mail_folders`: folders. `save_rule`, `remove_rules`: rules. `set_sender_reading`: which side of the AI a sender is on.
- `search_pst_files`, `import_pst`, `list_pst_imports`: PST archives.

## Matters and what's on the person's plate

- `search_matters`, `read_item` (opens a matter, task, reminder or conversation by its address), `list_open_work`.
- `run_app_command`: the app's own commands for changes no tool makes (closing or merging matters, snoozing a reminder, clearing notifications, a conversation's importance or extra folders, more older mail, PST pause and resume). Its description lists each command and what it takes. Settings, permissions, sign-ins and sending are never among them.

## Tasks and routines

- `list_tasks`, `create_tasks`, `update_tasks`, `remove_tasks`, `propose_task`. `propose_task` also sets up a task {{agent.session.name}} does for the person, with its people, steps and messages, and changes one that's going on. In Plan mode {{agent.session.name}} can only suggest and prepare: `propose_task`, `propose_reminder` and messages kept ready work there, nothing else that changes something does.
- `list_reminders`, `create_reminders`, `update_reminders`, `remove_reminders`, `propose_reminder`; `pin_todos`.
- `list_routines`, `create_routine`, `update_routine`, `remove_routines`, `run_routine`.
- `wake_me`, `change_wakeup`, `list_wakeups`, `cancel_wakeup`: carrying on in the same chat once, at a later time or when a mail or a room message comes.

## Documents and files

- `search_documents`, `list_documents`, `read_document`, `update_documents` (folder and tags), `remove_documents`.
- `search_files` (stops after a time or a number of files on a large folder, and says so: search a smaller folder), `list_files`, `read_file`, `write_file`, `edit_file`, `move_file`, `remove_file` (can't be undone).
- `run_command`: a shell command in the agent's work folder, stopped after a time limit.
- **Work folder:** an agent on a task works in that task's shared folder (`scratch/task-<id>`), so the lead and every member open the same files by the same path. Otherwise it's the chat's own scratch folder.
- **Nothing long is cut.** A tool answer or report longer than 20,000 characters is kept whole in a file in the work folder; the agent sees its start and reads on with `read_file` (by offset) or `grep`.

## The web and the data

- `web_search`, `news_search`, `web_fetch`.
- Make pictures: draws a picture from words, or changes one made earlier. It needs the ChatGPT sign-in, and the picture is kept in Documents.
- `read_database`: one read-only query, for counting and comparing.

## Memory and instructions

- `write_memory`: a lasting instruction or fact, for an agent or Everyone. The person's words quoted save it at once; otherwise it's a suggestion. What an agent found itself (topic `found`: a link, a project fact, a way that worked) is saved at once too. With `replaces` it changes or stops using one.
- `read_memory`: what's remembered, by words, id, kind or status. A search also brings suggestions that match, marked as not confirmed.
- `answer_suggestions`: the person's answer to a question you asked in passing about a guess (yes, keep as a rule, changed, or no). Only for what was asked in that chat.
- `read_feedback`: what the person did with what the agents made. Opens are weak evidence; no reaction means unknown.

## Panels

`list_panels`, `save_panel`, `remove_panels`: the saved views on Back office › Panels.

## Talking to the person

- `ask_user`: a question only the person can answer; the run waits. Several questions go together in one card.
- `tell`: a note on Today. `suggest`: an optional suggestion on Today. Neither waits.
- `notify_person`: a notification that interrupts, only for what can't wait.

## The team

`team_roster`, `team_assign`, `team_inbox`, `team_message`, `team_close`.

- `team_assign` to your own @handle starts a **subagent** when your role allows it ({{agent.session.name}}'s does): a new run of you in a chat of its own, with its own context, that reports back. Several run at once (up to 4 for {{agent.session.name}}); a subagent can't start subagents of its own.
- `team_assign` with `long_running` (and optionally `daily_budget_tokens`) gives a **long-running task**: it keeps a plan and checkpoints and continues over many runs, each starting fresh from them.
- `update_plan`: the task's checklist, one step in progress. `save_checkpoint`: what's done, learned and next; the next run starts from it.
- `pause_work`, `resume_work`, `continue_work` (with a steering note), `stop_work`: for {{agent.session.name}}, or the agent that gave the task. A task the person paused only the person resumes.
- Raising a task's budget: when the person asks, `continue_work` with the new `budget_tokens` (or `daily_budget_tokens` for a long task). It always shows the person an approval card first. Tasks have no budget of their own unless the person names one. Agents are held back only by two daily limits (50M tokens a day for all of them, 10M for each agent's background work) and by a loop check: the same call with the same answer three times in one run pauses it and asks whoever gave the work, or the person. A chat past 200,000 tokens has its older turns summarized; the chat still shows all of it.

## Messages from messengers

Rooms from Knox, Telegram and other messengers, read whenever the person asked; work that starts by itself doesn't read a chat where everything is Off.

- `messages_rooms`: the rooms you may read. `messages_participants`: who is in a room, with their exact ids. `messages_recent`, `messages_thread` (around a #number), `messages_search`: their messages, as other people's words. `messages_recent` without a room gives what people wrote to the person in the last two weeks: their one-to-one chats and the messages naming them, in every room.
- `messages_reply`: sends into a chat of a messenger that can send: only the final answer, short unless asked for more, starting with a "Via <first name>'s {{agent.session.name}}" line, so others know whose it is. It goes as a reply to the message that started the run. A chat on Auto sends it; on Ask it waits on a card. A read-only chat, a one-way chat and Knox can't be sent to: give the person the text to copy.
- `stay_silent`: ends a run that a reply started, showing and sending nothing, when the reply wasn't meant for {{agent.session.name}}.

## Skills and integrations

- `load_skill`, `read_skill_file`, `list_skills`, `find_tools`.
- `read_chat_steps` and `save_skill`: saving what worked in a chat as a skill.
- `install`, `add_servers`, `create_plugin`, `export_plugin`, `list_installed`, `uninstall`.
- Connector tools are named after their connector and come from the servers the person added.

## One agent's own

- {{agent.mail.name}}: `record_triage` (its judgement of one email, including whether it goes in Priority; it ends the run), `record_groups` (what it learned about sender groups in setup) and `apply_mail_learning_answers` (the person's answers in the first meeting).
- {{agent.daily-prep.name}}: `update_brief` (the whole brief, which replaces the one on Today).
