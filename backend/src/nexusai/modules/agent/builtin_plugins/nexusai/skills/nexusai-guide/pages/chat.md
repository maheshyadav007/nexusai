---
title: The chat
description: The chat, slash and @ in the box, waiting messages, quick ask and shortcuts.
---
# The chat

## Opening it

- Ask {{agent.session.name}} opens the chat beside the page; its header has New chat, Full screen and Minimize. ⌘N (Ctrl+N on Windows) starts a new chat from anywhere.
- Double-tapping Ctrl (Option on a Mac) with NexusAI in front opens the chat, and again puts it away to the small pill in the corner; the next double tap brings it back as it was, in the panel or full page. In the desktop app the same double tap from any other app opens quick ask. Ctrl+Alt+Space always opens quick ask. Settings › General › Preferences › Quick ask turns either off. On a Mac, double tap needs the Accessibility permission.
- Quick ask is a small box over whatever app is in front; it can include the text selected there.
- The list at the top of the chat ("New chat ▾") switches to an earlier chat. Sessions lists them and renames or archives them; the agents' own chats are on Agents › Agents' chats.

## In the box

- `/` lists the person's skills, their routines, and what the chat can do: new chat, `/compact` (make room), `/routine` (hand the chat to the {{agent.routines.name}}), `/save-as-skill`, and remember. Picking a skill tells {{agent.session.name}} to use it; picking a routine runs it now.
- `@` picks an agent to ask, or points at an email, matter, task, document or person; what's picked is attached so the agent reads exactly that. A person means "about them", never sending to them. Mail hidden from the AI never shows in the list.
- An agent picked with `@` at the start stays: the next messages go to it too, until `@{{agent.session.handle}}` or a new chat.
- While an agent works, new messages wait above the box, in order, and go together when it's free. Each can be changed or removed while it waits; Send now stops the agent and sends them at once. They survive a reload and a restart.

## Questions and approvals in the chat

- When an agent needs several answers, they come in one card (`ask_user` with questions): a tab for each, Skip this one, and Review before sending.
- An action that needs a yes shows an approval card, with its details under View details.
- A note an agent posts with `tell` or `suggest` goes to Today, for when nobody is reading the chat.

## Shortcuts

`?` anywhere outside a text box lists every shortcut; Settings › General › Preferences › Keyboard has the same list.
