---
title: The chat
description: The chat, slash and @ in the box, waiting messages, quick ask and shortcuts.
---
# The chat

## Opening it

- Ask {{agent.session.name}} opens the chat beside the page; its header has New chat, Full screen and Minimize. ⌘N (Ctrl+N on Windows) starts a new chat from anywhere.
- Double-tapping Ctrl (Option on a Mac) with NexusAI in front opens the chat, and again puts it away to the small pill in the corner; the next double tap brings it back as it was, in the panel or full page. In the desktop app the same double tap from any other app opens quick ask. Ctrl+Alt+Space always opens quick ask. Settings › General › Preferences › Quick ask turns either off. On a Mac, double tap needs the Accessibility permission.
- Quick ask is a small box over whatever app is in front; it can include the text selected there.
- The top of the chat shows who the person is talking to, then the chat's title. Clicking it opens the chat list: new answers and chats waiting on the person first, then Pinned, Today and Earlier.
- ⋯ on a chat's row in that list, or right-click on the Sessions page, has Pin, Rename and Delete. Delete asks once, stops the chat if it's working, and removes its messages, wake-ups and working files for good. Tasks, memory, saved documents, usage and Activity stay. No agent can delete a chat; the person does it.
- The agents' own chats are on Agents › Work. They, rooms' chats and routines' chats can't be pinned or deleted.
- A file {{agent.session.name}} makes is linked in its answer, and the link opens it. A chat's working files are in Documents › Folders › Home folder › scratch, under the chat's title.

## In the box

- `/` lists the person's skills, their routines, and what the chat can do: new chat, `/compact` (make room), `/routine` (hand the chat to the {{agent.routines.name}}), `/save-as-skill`, and remember. Picking a skill tells {{agent.session.name}} to use it; picking a routine runs it now.
- `@` picks an agent to ask, or points at an email, matter, task, document or person; what's picked is attached so the agent reads exactly that. A person means "about them", never sending to them. Mail hidden from the AI never shows in the list.
- Mail, documents, Messenger rooms, files from the computer, screenshots and web links can go beside a question, 20 at most. Drag them onto the chat (all the ticked ones go together), right-click one and pick Ask {{agent.session.name}}, which adds it to the chat that's open, paste a screenshot or link, or use + (Upload a file, Mail, Documents, Messenger).
- They show as tiles in the box, and stand with the question once it's sent. The box is then empty, and the chat still knows them. It's the same in the chat of an agent at work on a task.
- A picture (PNG, JPEG, WEBP, GIF, BMP, TIFF) is seen as a picture on ChatGPT, Claude and Gemini; a model on the internal server is told it can't see it. Details in a picture aren't masked. The three newest stay in view; attach an older one again to ask about it.
- Scans too: pages of a PDF that are only pictures, and pictures attached to or pasted in a mail, are looked at when {{agent.session.name}} opens them, five pages at a time. Search can't find words inside them. New mail is sorted by its words only, never its pictures.
- A file that can't be read says why on its tile: a password, damage, or a type it can't open. HEIC photos aren't opened; a JPG or PNG is. A picture inside a Word or PowerPoint file isn't seen, and {{agent.session.name}} is told there is one.
- Pointing at a source number shows the document's exact lines with the words marked. A scan shows only its page. A click opens the file, a PDF at that page.
- An agent picked with `@` at the start stays: the next messages go to it too, until `@{{agent.session.handle}}` or a new chat.
- While an agent works, new messages wait above the box, in order, and go together when it's free. Each can be changed or removed while it waits; Send now stops the agent and sends them at once. They survive a reload and a restart.

## Questions and approvals in the chat

- When an agent needs several answers, they come in one card (`ask_user` with questions): a tab for each, Skip this one, and Review before sending.
- An action that needs a yes shows an approval card, with its details under View details: **Allow once**, **Always allow** (from the button's arrow), or Deny.
- A note an agent posts with `tell` or `suggest` goes to Today, for when nobody is reading the chat.

## Shortcuts

`?` anywhere outside a text box lists every shortcut; Settings › General › Preferences › Keyboard has the same list.
