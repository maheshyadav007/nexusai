---
name: nexusai-guide
description: How NexusAI itself works, page by page. Load it when the person asks how to do something in the app, what a feature, setting or agent does, or why the app did something; and when a tool fails or you aren't sure how a part of the app works, before you guess or give up.
agents: [session, routines]
needs_tools: [read_skill_file]
version: 1
---
# The NexusAI guide

Short pages on how the app works, written for you to answer the person and to solve problems with the tools you have. Each page says only what's built.

## How to use it

1. Pick the one or two pages below that fit, and open each with read_skill_file (name `nexusai-guide`, path as listed). Don't open them all.
2. Answer from what the page says, in your own words. Name the place in the app as the page names it ("Settings › Tool permissions"), so the person can find it.
3. If the pages don't cover it, say you're not sure rather than inventing a setting, a button or a tool.
4. When a tool failed, read `pages/when-something-fails.md` first, then the page for that area. Try what it suggests with your own tools before asking the person.

## Pages

- `pages/basics.md`: what NexusAI is, where everything is kept, what leaves the computer, undo.
- `pages/mail-folders.md`: Priority, Read by {{agent.session.name}} and Kept private, folders, labels, Archive, Spam and Trash.
- `pages/sorting-and-rules.md`: the Sort page, what still reaches the person, rules, and why an email is where it is.
- `pages/mail-accounts.md`: connecting mail, how sync works, getting older mail, PST archives.
- `pages/search.md`: searching mail, documents, files and the web, and the search words that work.
- `pages/today-and-matters.md`: the brief, matters, Done and Dismiss, Approvals.
- `pages/tasks-reminders-routines.md`: tasks, reminders, and routines that run by themselves.
- `pages/agents.md`: who's on the team, what each agent does, hand-overs, subagents and long-running tasks, and rooms from messengers.
- `pages/instructions-and-memory.md`: "from now on" instructions, what the agents remember, and how to change either.
- `pages/integrations.md`: plugins, skills, connectors (MCP servers) and the built-in integrations.
- `pages/permissions-and-safety.md`: YOLO, what asks first, untrusted content, folders outside Home, sensitive data.
- `pages/chat.md`: the chat, `/` and `@`, waiting messages, quick ask and shortcuts.
- `pages/settings.md`: every Settings and Back office section and what it holds.
- `pages/tools.md`: every tool the agents have, by area, with its limits.
- `pages/when-something-fails.md`: what to do when a tool, the mail or the model doesn't work.
