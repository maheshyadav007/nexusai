---
title: Settings and Back office
description: Every Settings section and every Back office section, in order, and what each holds.
---
# Settings and Back office

Both open from the account menu at the bottom of the sidebar (Settings also with ⌘, or Ctrl+,). Settings has a search box at the top of its list; "/" jumps to it. Agents can't change settings, permissions or sign-ins; when one needs changing, tell the person where it is.

## Settings

### General

- **Look:** light, dark or follow the system; the accent colour; and whether the island types what {{agent.session.name}} is up to while nothing runs.
- **Fonts, density and text size**, and the **Brief font** the brief on Today is written in (Playpen by default).
- **Preferences:** default screen, date and time format.
- **Notifications:** what interrupts the person, and quiet hours.
- **Quick ask:** the shortcut, double tap, reading the selection.
- **Keyboard:** every shortcut.

### You

- **Profile:** one page. A card at the top shows the name, role, addresses and work ids; click it to change them. Below it, rows grouped as Writing for you (tone, with a sample line, and signature), Mail that means you (Also called: the other names that let a reply through from mail hidden from the AI; Not you: look-alike names that don't count) and What matters most (important people, whose mail goes to Priority, and About your work). Hover a row for Edit; click it to change it. Changes save as they're made, with no Save button.
- **Reached the AI because it named you:** replies that got through because they named the person, each with "Not about me".

### Mail

- **Email:** the email account (sign-in, sync, mail archives) and MCP servers.
- **Your folders:** folders, and which show in Priority.
- **Rules:** rules that file mail before any model sees it.
- **Send checks:** what's checked before anything is sent, by the person or an agent.

### Messenger

- **Connected messenger:** whether it's connected (hover for who and how many rooms), and any message that didn't send, with **Retry** (it goes again as the same message, never twice). A message the messenger took but never showed back within 5 minutes counts as not sent. Bridges connect by a handoff file in `Home/messengers/` (one per bridge): adding, changing or removing it takes effect at once, no restart.
- **{{agent.session.name}} in chats:** Off, Ask or Auto for each of: when someone messages you (DMs; starts Off), when someone tags you (groups; starts Ask), and when you tag {{agent.session.name}} (starts Auto). Off starts nothing by itself. Ask shows a card with exactly what would be sent. Auto sends. A chat's right-click menu sets its own; a channel you can't post in has one choice, whether {{agent.session.name}} reads it.
- **Calling {{agent.session.name}}:** your own message starting with one of the **Call {{agent.session.name}} with** words (`@posty` and `posty` to start) asks your {{agent.session.name}}. Someone else writing it asks their own, never yours. In Messenger, a room you can't post in says **Read only**; clicking a person's avatar shows their card.
- **"Via {{agent.session.name}}" line:** whether what {{agent.session.name}} sends into a chat starts with it. What is sent, and whether it waits for a yes, is each chat's Off, Ask or Auto; a question typed to {{agent.session.name}} in a chat is answered there and sent only if the person asks. When they ask from anywhere in NexusAI, only that chat's **when you tag {{agent.session.name}}** decides: Auto sends at once, Ask or Off waits for their yes (a card, or the message kept ready with Send). Settings › Approvals has no say, and neither does anything someone else wrote: that never sends into another chat without a yes.
- **Chats with their own choice:** the chats that overrode these, each with Use defaults.

### Privacy

- **Learning:** Learn about you overnight, whether the person's chats are gone over at 02:00 for what to remember (see Instructions and memory). Under it, a switch for each other part: Changes you make to mail, Work you ask for again and again, Changes you make to drafts, and Tidy its notes once a week. All on to start with; turned off, what was learned stays.
- **Tool permissions:** Ask or Auto, what each tool may do, and folders outside Home.
- **Sensitive data rules:** text swapped for a token before it reaches a model.
- **Network:** NexusAI uses the system's proxy settings.

### Models

- **Every provider in one list:** ChatGPT (signed in here, no API key), Claude (through Claude Code, signed in in a terminal with the company account), Gemini (signed in to Google here with the company account) and an internal server (an OpenAI-compatible address and key). Each says whether it can be used now; one is the **Default**. When the company sets the model server for everyone, its row says "Set up by your company" and can't be changed here, but the others still show and any of them can be the default.
- **Default:** the default model and how much it thinks (Thinking), plus Send a test message. **Agents:** a model for each agent; one on Default follows the default. Rare actions on a provider (Sign out, Check again, How to set it up) are under its ⋯; signing out of Claude also signs out Claude Code on the computer. A new chat starts on the model and thinking level last picked in any chat; the Default only counts until one is picked. Agents can't change any of this; tell the person where it is.
- **Sign in** on Claude's row starts Claude Code's own sign-in with the company's SSO: the browser opens on the company page, and the row updates once it's done. If the page shows a code, it's pasted in the row. On Gemini's row, Sign in opens Google's page; sign in with the company account and paste the code it shows into the row, which then says Signed in. If Google wants the account verified, the error names the link to open. Gemini's settings go in `.env` (docs/GEMINI.md).
- Claude Code runs with its own tools off; NexusAI's tools and approvals do everything. Gemini calls NexusAI's tools directly, and its thinking shows in the chat.
- Answers show as they're written. Each NexusAI chat is one Claude Code session: the first message starts it, and later ones resume it with only what's new. How much Gemini thinks is set per chat in the chat's model picker (Thinking: Minimal, Low, Medium, High), else by the agent, else by the Default card, else by `NEXUSAI_GEMINI_EFFORT` in `.env`. Gemini offers Gemini 3.8 Flash (the default) and Gemini 3.1 Pro Preview; `NEXUSAI_GEMINI_MODELS` in `.env` can list others, the first being the default.
- The model box under a chat lists the models of the default provider; picking one there is for that chat only.

### This computer

- **Home folder:** where the data lives, and Export everything.
- **This computer:** open when the computer starts.
- **Reset NexusAI:** removes everything and starts setup again, after typing a word to confirm. It can't be undone.

### About and updates

The version and updates. Tapping the version seven times turns on Developer options. What's new is coming and shows as Soon.

## Back office

How the agents work inside, for when the person wants to look.

- **Agents:** a chart of the team: the person on top, {{agent.session.name}} under them, and the agents it hands work to below, each with what starts it and whether it's running or needs the person. Clicking an agent shows who can call it and opens its page: Parts (everything it's sent, in order, on a chosen email; its role and know-how can be changed, with every version and Built-in), Runs (each run with what it decided, the memory it had, what it changed with Undo, and its prompt), Memory, and Settings (name, face, what it does; for {{agent.mail.name}}, when it runs and how far it has learned from past mail). "What it was fed" opens one run on its own page: from an email's Details, the brief, a chat answer, a Feedback row or an Activity row. Tabs: Agents, Tasks (work the agents gave each other, with their messages) and How they think (conversation memory and budgets). Instructions and memory are on the Memory page.
- **Feedback:** everything the person did that the agents learn from, newest first: corrections to an email, reactions to the brief, replies, answers to a question. Tabs by kind, a search, and filters by agent, sender, account and whether it led to memory; a row that became memory links to it. A changed importance, status or folder has Undo: the AI's choice comes back and nothing is learned from it.
- **Overview:** mail sync, imports, indexing and connectors, each with its state; what's running and what's next.
- **Activity:** what the agents changed, with Undo where it can be undone.
- **Logs:** the app's log and its events.
- **Panels:** saved views of mail, documents or tasks.
- **Usage:** Model use (how much the model was used, by agent and routine, the daily limit for everything, and a limit for each agent, off by default) and Resource use (the memory and processor the app uses now).
- **For developers:** shown once Developer options are on: `/prompt` in the chat.
