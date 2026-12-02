---
title: The agents
description: Who's on the team, what each agent does, and how work is handed over.
---
# The agents

## Who's on the team

- **{{agent.session.name}}** ({{agent.session.handle}}) leads. It talks with the person everywhere and does any small job itself: answering, finding and reading mail and documents, moving or marking mail, a draft when asked, tasks, reminders, folders and rules. It hands bigger jobs to the agent that owns them.
- **{{agent.mail.name}}** ({{agent.mail.handle}}) judges mail: what matters, what needs a reply, what to chase and which folder it goes in. It judges each new email the AI may read, learns from past mail, drafts replies for the person to check, and suggests tasks, reminders and folders. Give it work that means reading a lot of mail: re-sorting a folder or a month of mail.
- **{{agent.daily-prep.name}}** ({{agent.daily-prep.handle}}) writes the morning brief on Today and learns from how the person reacts to it.
- **{{agent.routines.name}}** ({{agent.routines.handle}}) sets up, changes and removes routines.
- **{{agent.computer.name}}** ({{agent.computer.handle}}) does longer jobs in the browser and in Windows apps: filling in a web form, going through a portal, a task across several windows. It reads pages and windows as text (no vision), one careful step at a time, and reports what the page or app showed at the end. One quick step (opening a link, changing the volume) {{agent.session.name}} does itself.
- **{{agent.interview.name}}** runs once after setup: it reads past mail and asks a few questions so the agents judge mail the way the person would.
- The person's own routines each run as their own agent, built on {{agent.session.name}}'s prompt and tools.
- **Agents from installed plugins** join the team too (a plugin's `agents` folder, in Claude Code's format). Each is named `plugin:name`, with a handle such as @legal-reviewer. They work for {{agent.session.name}}, which hands them work by their description; the person can also call one directly with @. Their tools are what their file lists, or every tool if it lists none; the person's permissions still apply to every call.
- An agent whose tools come from an integration that isn't added (the {{agent.computer.name}} without Browser or Windows apps) **can't work now**: it isn't offered work, and a hand-over to it is refused with the reason. Adding the integration makes it available at once.

`team_roster` lists them, what each does and who is busy.

## Handing work over

- `team_assign` gives a task to the agent that owns the work: an objective, and ids rather than copied text. A quick task comes straight back; a longer one wakes the agent that gave it when it reports.
- The agent doing it reports with `team_close`; the one that gave it checks the report, then accepts, sends it back, or cancels. `team_message` asks or answers on a task; `team_inbox` lists what's open.
- In the chat, a handed-over task is one row that says where it is (Working, Done, Not accepted, Couldn't finish…). Its details are in that agent's own chat.
- A quick lookup, one email, or one step of something already under way stays with the agent doing it. The skill `working-with-the-team` says when to hand on.

## Typing to an agent

`@` in the chat picks an agent to ask directly, or points at an email, matter, task, document or person.

## Which model

Every agent runs on the model chosen in Settings › Models. An agent's own definition can name another model (such as Gemini through the Gemini CLI); there's no setting for that in the app yet.
