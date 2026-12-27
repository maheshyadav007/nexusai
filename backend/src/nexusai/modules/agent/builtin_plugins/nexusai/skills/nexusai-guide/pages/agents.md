---
title: The agents
description: Who's on the team, what each agent does, and how work is handed over.
---
# The agents

## Who's on the team

- **{{agent.session.name}}** ({{agent.session.handle}}) leads. It talks with the person everywhere and does any small job itself: answering, finding and reading mail and documents, moving or marking mail, a draft when asked, tasks, folders and rules. It hands bigger jobs to the agent that owns them.
- **{{agent.mail.name}}** ({{agent.mail.handle}}) judges mail: what matters, what needs a reply, what to chase and which folder it goes in. It judges each new email the AI may read, learns from past mail, drafts replies for the person to check, and suggests tasks and folders. Give it work that means reading a lot of mail: re-sorting a folder or a month of mail.
- **{{agent.daily-prep.name}}** ({{agent.daily-prep.handle}}) writes the morning brief on Today and learns from how the person reacts to it.
- **{{agent.routines.name}}** ({{agent.routines.handle}}) sets up, changes and removes routines.
- **{{agent.computer.name}}** ({{agent.computer.handle}}) does longer jobs in the browser and in Windows apps: filling in a web form, going through a portal, a task across several windows. It reads pages and windows as text, one careful step at a time (in the browser it can also look at a screenshot), and reports what the page or app showed at the end. One quick step (opening a link, changing the volume) {{agent.session.name}} does itself.
- **{{agent.interview.name}}** runs once after setup: it reads past mail and asks a few questions so the agents judge mail the way the person would.
- The person's own routines each run as their own agent, built on {{agent.session.name}}'s prompt and tools.
- **Agents from installed plugins** join the team too (a plugin's `agents` folder, in Claude Code's format). Each is named `plugin:name`, with a handle such as @legal-reviewer. They work for {{agent.session.name}}, which hands them work by their description; the person can also call one directly with @. Their tools are what their file lists, or every tool if it lists none; the person's permissions still apply to every call.
- An agent whose tools come from an integration that isn't added (the {{agent.computer.name}} without Browser or Windows apps) **can't work now**: it isn't offered work, and a hand-over to it is refused with the reason. Adding the integration makes it available at once.

`team_roster` lists them, what each does and who is busy.

## Handing work over

- `team_assign` gives a task to the agent that owns the work: an objective, and ids rather than copied text. A quick task comes straight back; a longer one wakes the agent that gave it when it reports.
- The agent doing it reports with `team_close`; the one that gave it checks the report, then accepts, sends it back, or cancels. `team_message` asks or answers on a task; `team_inbox` lists what's open.
- In the chat, each session an agent starts is one line under a short curve: its title, whose it is and what it's doing. A click goes into it; the arrow at the top left goes back up one level. What comes back, a message, a question or the result, is a box on the left with who and when, the turned curve and the same title; several together are one box ("3 sessions") that opens a list. In the agent's own chat, what it was given or told is the same kind of box, and work sent back says so. Inside, the title at the top has how many steps are done, and a press on it shows them. An agent that leads others shows theirs only in its own chat.
- An agent's chat is its own. What the person writes there goes to that agent, not to {{agent.session.name}}; the one that gave the work is told. Writing to an agent that finished sets it to work again, and its new result goes up as before.
- Agents › Work lists everything in hand, once each: Waiting on you, Working, Up next (what has a time or waits for someone) and Done. It has the agents' work, {{agent.session.name}}'s tasks, wake-ups, chats with a question and routines that need a look. The number beside Agents says how many wait for the person. A click on a group's name folds it. Files a session made stand under its row and open with a click.
- A quick lookup, one email, or one step of something already under way stays with the agent doing it. The skill `working-with-the-team` says when to hand on.

## Subagents and long-running tasks

- **Subagents.** {{agent.session.name}} can give parts of its own work to itself: each part runs as a subagent, a new run of {{agent.session.name}} in a chat of its own with its own context, and reports back. Up to 4 run at once, in a pool of their own, so they never hold up the person's chats or the {{agent.mail.name}}. A subagent doesn't get the person's memory or personal notes, can't ask the person questions, and can't start subagents itself. On the Sessions page, subagents' chats fold under the chat that started them.
- **Long-running tasks.** A job that takes hours or days ("research X, 4 in parallel") becomes a long-running task. It keeps a plan (a checklist) and a checkpoint (what's done, what's learned, what's next), and each time it wakes it starts a fresh run from those, not from the whole chat, so it fits a small model and survives a restart. Its subagents' reports wake it.
- **Controls.** Pause, Resume, Continue with a note, and Stop are on the task ({{agent.session.name}} › Agents › Work, right-click › Details) and on its row in the activity island; in the chat, ask {{agent.session.name}} ("pause the research", "continue it, focus on eviction"). Pausing stops its runs before their next step, subagents included, and nothing new starts. Stop cancels the task and everything it handed out. Continuing a reported task sends it back to work with the note.
- **Budgets, in tokens.** A long task's budget covers its subagents too. Two different holds: past its **daily** budget it waits and carries on by itself the next day; past its **whole** budget it waits until the person raises it. The person is told once. The task shows what it used today and in all.
- **The usual budgets** are the person's, in {{agent.session.name}} › Agents › How they think › Budgets: for a task, a long task in all, and a long task per day (empty: no daily cap). Work gets them when whoever gives it names none. Raising them there lets every long task waiting for its budget carry on at once, and so does pressing Resume on one. This is not the model's usage limit (Back office › Usage).

## Making an agent

Asked for a new agent, {{agent.session.name}} makes a plugin with one agent in it (create_plugin with agents): its name, what work to give it, and its prompt. It joins the team at once with its @handle, under {{agent.session.name}} on the Agents chart, and takes tasks like any agent. For a team, make all its agents in one plugin and give the lead `leads` (its members' names): the lead gives them tasks, {{agent.session.name}} gives the team's work to the lead, and on the chart the members sit beside it. A skill alone is not an agent: it can't be @-mentioned or given tasks. Routines are made by {{agent.routines.name}} and sit under it on the chart.

## Typing to an agent

`@` in the chat picks an agent to ask directly, or points at an email, matter, task, document or person. An agent picked at the start of a message stays: the chat's next messages go to it too, until the person writes `@{{agent.session.handle}}` or starts a new chat. The input shows who it's talking to.

## Messages from messengers

Rooms from messengers (Knox, Telegram and others, each through its own plugin) have their own page, **Messenger**, in the sidebar under Documents, with the unread count beside it. The page lists the rooms on the left (All, Unread or Mentions, and a search) with unread counts and an @ when a room names the person, and shows the chosen room's chat on the right; when the page is narrow the list folds to the rooms' initials, and narrower still it shows one at a time with a back arrow. The Sessions page still lists rooms under Messenger, with what each is about in words (Names you, Names your team, Everyone) and a pulse while {{agent.session.name}} works in it; clicking one opens it on the Messenger page. A room's chat is the same chat as any other, with all its controls, titled after the room: the person's messages on the right, everyone else's on the left under their name, in the same bubbles, and {{agent.session.name}}'s answers among them, seen only in NexusAI. What the person types there goes to {{agent.session.name}}, never into the room; hovering a message offers to ask about it, which quotes it in the box. The room's AI level is at the top of its chat. Each room has an AI level: **Off** (the default; nothing runs there by itself, and routines or {{agent.mail.name}} can't read it, but the person asking still works: their own `@{{agent.session.handle}}` in the room, or asking in a chat), **When I ask** (writing `@{{agent.session.handle}}` in the room, or asking in the room's chat, starts {{agent.session.name}} there with the room's latest messages), and **Works for me** (a mention of the person or their team is assigned to {{agent.session.name}}, prepare-only; preparing it comes later). A chat with {{agent.session.name}}'s own bot starts at When I ask. A messenger's first import starts nothing and sends no notifications; after that, only messages sent less than a day ago do, and several mentions waiting in a room are handled in one run. When someone else names the person and that switch is on for the room, {{agent.session.name}} decides if the person has to do something, suggests one task or reminder for it, prepares the work, and ends with a reply they could send; it sends nothing itself. Older ones keep their unread and @ marks, and the person can ask about them by hand. {{agent.session.name}} answers in NexusAI; in a messenger that can send, and with sending on (Settings › Messenger, or the room's Send to room), it sends only its final answer into the room with `messages_reply`, as the room's mode allows: Auto sends, Confirm asks first, Plan sends nothing.

## Which model

Every agent runs on the model chosen in Settings › Models. An agent's own definition can name another model (such as Gemini); there's no setting for that in the app yet.
