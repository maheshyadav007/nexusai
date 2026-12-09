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

- **Profile:** name, role, signature, and About you.
- **This is you:** the names that let a reply through from mail hidden from the AI.

### Mail

- **Email:** the email account (sign-in, sync, mail archives) and MCP servers.
- **Your folders:** folders, and which show in Priority.
- **Rules:** rules that file mail before any model sees it.
- **Send checks:** what's checked before anything is sent, by the person or an agent.

### Privacy

- **Tool permissions:** YOLO, what each tool may do, and folders outside Home.
- **Sensitive data rules:** text swapped for a token before it reaches a model.
- **Network:** NexusAI uses the system's proxy settings.

### Models

- **Every provider in one list:** ChatGPT (signed in here, no API key), Claude (through Claude Code, signed in in a terminal with the company account), Gemini (through Gemini CLI, the same way) and an internal server (an OpenAI-compatible address and key). Each says whether it can be used now; one is the **Default**. When the company sets the model server for everyone, its row says "Set up by your company" and can't be changed here, but the others still show and any of them can be the default.
- **Default:** the default model and how much it thinks (Thinking), plus Send a test message. **Agents:** a model for each agent; one on Default follows the default. Rare actions on a provider (Disconnect, Check again, How to set it up) are under its ⋯. Agents can't change any of this; tell the person where it is.
- **Sign in** on Claude's or Gemini's row starts that CLI's own sign-in with the company's SSO: the browser opens on the company page, and the row updates once it's done. If Claude's page shows a code, it's pasted in the row; if Gemini can only sign in from a terminal, Open Terminal starts it there.
- **Gemini without the CLI:** with `NEXUSAI_GEMINI_MODE=api` in `.env`, Gemini goes straight to Google's service, which is faster. Sign in on Gemini's row opens Google's page; sign in with the company account and paste the code it shows into the row. The row then shows the plan, the project (`NEXUSAI_GEMINI_PROJECT`), how much of each model's allowance is left, and how much of the context window the last message used. If Google wants the account verified, the error names the link to open. It uses Gemini 3.8 Flash unless another model is picked.
- Claude Code and Gemini CLI run with their own tools off; NexusAI's tools and approvals do everything. Gemini calls NexusAI's tools directly (they reach it as its only tools), and its thinking shows in the chat. NexusAI never holds their sign-in.
- Their answers show as they're written. Each NexusAI chat is one Claude Code session: the first message starts it, and later ones resume it with only what's new. Gemini CLI stays running in the background, so each message starts at once; it gets the chat's conversation with each new message. Gemini's model list is the one Gemini CLI offers your account, and how much it thinks is set per chat in the chat's model picker (Thinking: Minimal, Low, Medium, High), else by the agent, else by `NEXUSAI_GEMINI_EFFORT` in `.env`. Gemini offers Gemini 3.8 Flash (the default) and Gemini 3.1 Pro Preview; `NEXUSAI_GEMINI_MODELS` in `.env` can list others, the first being the default.
- The model box under a chat lists the models of the default provider; picking one there is for that chat only.

### This computer

- **Home folder:** where the data lives, and Export everything.
- **This computer:** open when the computer starts.
- **Reset NexusAI:** removes everything and starts setup again, after typing a word to confirm. It can't be undone.

### About and updates

The version and updates. Tapping the version seven times turns on Developer options. What's new is coming and shows as Soon.

## Back office

How the agents work inside, for when the person wants to look.

- **Agents:** the team and what each is doing (the Agent channel), Your agents (every instruction given to each agent, with a box to add one), and when {{agent.mail.name}} looks at new mail.
- **Overview:** mail sync, imports, indexing and connectors, each with its state; what's running and what's next.
- **Activity:** what the agents changed, with Undo where it can be undone.
- **Logs:** the app's log and its events.
- **Panels:** saved views of mail, documents, tasks or reminders.
- **Usage:** Model use (how much the model was used, by agent and routine, and the daily limit, off by default) and Resource use (the memory and processor the app uses now).
- **How {{agent.session.name}} thinks:** Conversation memory (how much of a chat the model is sent) and Search by meaning (the small model on this computer that finds things by what they're about).
- **For developers:** shown once Developer options are on: the agents' map and runs, what each agent is told, and `/prompt` in the chat.
