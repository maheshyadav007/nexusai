---
title: Mail folders
description: Priority, Read by {{agent.session.name}} and Kept private, folders, labels, Archive, Spam and Trash.
---
# Mail folders

## The sidebar, top to bottom

- **Priority:** what needs the person: mail of open matters waiting on them or on others, what the {{agent.mail.name}} judged important, mail with an open task, and any folder set to "Show in Priority". Which of these show is the person's choice.
- **Inbox**, in two halves:
  - **Read by {{agent.session.name}}:** every email the agents may read and judge.
  - **Kept private:** every email kept away from the AI. The AI never reads it, it's never searched by meaning, and it's never learned from, whatever an email in it says. Words search still finds it for the person.
- Pointing at either half says what it means and lists its folders.
- **Starred, Sent, Drafts, Archive**, and under More: All mail, Spam, Trash, and the labels from the mail account.

## Folders as tabs

- Opening Read by {{agent.session.name}} or Kept private shows all its mail, with its folders as tabs above the list (All first, then each folder with its unread count). As many as fit are shown; the rest are under "N more", which also has Manage folders….
- Picking a folder that has folders inside it adds a second, smaller row of tabs for them. The folder being viewed always stays in view.
- "Filter this folder" waits behind the search icon in the list's header, with Unread, Starred and Attachments beside it (these work without words too); Esc closes it.

## The mail list

- Each row shows the sender's name, the subject, the first line and the date, with a star or paperclip when it has one. Pointing at a row shows its tick box, Archive, Delete and Mark read, its folder and whether the AI reads it.
- Ticking rows (or x on the row in focus) turns the header into a bar: Archive, Delete, Read, Star, Move to…, Select all (every row loaded), and ✕. Shift-click ticks every row in between.
- Archive and Delete from the list, the bar, the right-click menu or a key show Undo for a few seconds; Undo puts the mail back where it was, in its folder.
- Drag a row (or any ticked row, which takes all the ticked ones) onto a folder's tab to move it there, or onto Archive or Trash in the sidebar; dragging over the folded More opens it. A notice says where it went, with Undo.
- A dot beside the list's title says how syncing is going: pointing at it says "Up to date · checked 10:42" or how far a sync has got. A sync that can't go on shows at once at the foot of the list, in words, with Fix, which opens the account.
- Keys: j/k move, Enter opens, e archives, # deletes, s stars, u marks read or unread, x ticks. ? lists every shortcut.

## Reading a conversation

- The up and down buttons at the top (or k and j) go to the previous or next conversation in the list beside it.
- Pointing at a sender's name shows their address. Status, importance and folder show when the header is pointed at.
- Clicking an attachment opens it in a viewer over the conversation (Word, Excel, PowerPoint, PDF, HTML, text, pictures), with ← → through the message's other files and Download; Cmd- or Ctrl-click saves it instead.
- The header has Move to (a folder) and ⋯ More: "Always put mail from <sender> in <folder>" files that sender's mail, now and to come, with one rule for the sender (as the Folders page's Senders half does); Keep from {{agent.session.name}}; Ask {{agent.session.name}}.

## Folders

- Folders form a tree. A folder sits in one place only, and takes its side (Read by {{agent.session.name}} or Kept private) from where it sits. Opening a folder shows its own mail and everything in the folders inside it.
- **Move to Kept private** / **Move to Read by {{agent.session.name}}** (right-click a folder, or its row on the Folders page) moves it to the top of the other side in one step, with Undo. Its own folders, its senders and their mail go with it; a folder {{agent.session.name}} sorted keeps its mail in Kept private, and {{agent.session.name}} stops sorting into it.
- Folder names are unique across the whole tree, whatever the case.
- Each folder can have a rule (from a sender, words in the subject, and so on), a plain-words description that tells the {{agent.mail.name}} what belongs there (Read by {{agent.session.name}} side only), and "Show in Priority".
- **The Folders page** (Mail › Folders, or "Manage folders…" in any folder menu) is the one place for folders. Its Folders half lists both homes side by side, each folder with how it fills (Rule, {{agent.session.name}}, Senders, By hand, Built in) and its count; clicking a folder opens its mail, hovering shows Edit, right-click gives the sidebar's menu. Its Senders half is where each sender's mail goes. Settings › Mail only links there.
- **New folder** (the Folders page, hovering a home, or right-click a home or folder) is three steps that slide under their names, Mail › Inside › Name; a finished step's name goes back to it. Mail: Rule or {{agent.session.name}}. A rule line takes several values, any one matching ("[PLM] or Swarm:"); "+ And" adds a line that must also match, "+ Unless" a line that keeps mail out ({{agent.session.name}} can't file Kept private, so only a rule there). Inside: both sides and their folders, starting on the one it was opened from. Name: the name (the border says Available or Exists) and Show in Priority. The footer says "Move N now" for the mail already here that matches. After Create the dialog closes, the new folder is marked new on the Folders page, and a notice offers Open. Edit folder… stays one form.
- **Hide from AI** (right-click an email, or on a matter) and **Let the AI read** (right-click mail in Kept private) are the same three steps. Mail: the [tags] in the subject and the people who wrote, each with how many conversations have it; ticked tags must all be in the subject, ticked senders are any one of them, so [PLM] and [ECO] leave [Reminder] mail alone. Folder: the side itself (Automated, for Kept private), one of its folders, or New folder… then a name. A rule keeps doing it for new mail, "Move N now" moves what's here, and one Undo puts it all back. "Only this conversation" on the first step moves just that one.
- **Menus end the same way everywhere:** New folder…, then Manage folders…. Hovering a home lists its folders first; right-clicking a home starts with Mark all as read; right-clicking a folder starts with Mark all as read, Edit folder… (name, place, Show in Priority), Hide from sidebar, Remove folder…. Automated and Calendar can only be hidden.
- A rule that files mail moves the mail already here that it matches, and files into a real folder: one with that name whatever its case ("plm" is PLM), or a new one on the rule's side (Kept private when the AI skips it). Moving mail into a new name makes a real folder on the Read side. Merging into a new name keeps it on the merged folders' side.
- **Automated** catches mail from machines that's kept from the AI; **Calendar** holds invitations. Both are on the Kept private side.
- The {{agent.mail.name}} files each email into one folder. When an email also belongs in a smart folder, the row shows it as a `#` tag, so mail can be marked by project or client without moving it.
- Agents change folders with `create_mail_folders`, `update_mail_folders` (rename, show in Priority, description, rule, merge several into one, order) and `remove_mail_folders` (the mail stays, without a folder). Merging can't be undone.

## Archive, Spam and Trash

- Archiving takes mail out of its folder (`update_mail` with `move_to`). Archive and search still find it, and putting it back in the inbox puts it back in its folder.
- Spam and Trash are never judged, searched by meaning or listed in Documents.
- NexusAI never deletes on the mail server. Trash here stays on this computer. `trash_mail` asks first.
- Mail imported from a PST archive is in Archive and search, not in folders.

## Why is this here?

Every email can say why it's where it is: the rule that filed it, or the {{agent.mail.name}}'s reason. `read_item` on a conversation says where it stands; `list_rules` shows the rules that file mail.

## Writing

- A reply quotes the message it answers, folded under "On …, … wrote:"; click it to see the quote.
- Drop a file anywhere on the mail being written to attach it. Too many files for one mail is said at Send, before it fails.
- Mail being written saves itself a moment after typing stops; pointing at it shows "Saved" and the time. There's no Save button.
- A send that fails stays in Drafts with the reason and Try again.
- {{agent.session.name}}'s pen beside Send offers Improve, Shorter, Friendlier, or "Ask … to rewrite" in your own words. The new version shows first; Use it replaces the text, Keep mine leaves it.
