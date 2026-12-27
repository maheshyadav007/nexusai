---
title: Sorting and rules
description: The Sort page, what still reaches the person, rules, and the order mail is handled in.
---
# Sorting and rules

## The Sort page

Before the AI reads any mail, the person sorts it once, sender by sender. Every sender starts on the side the AI reads or the side it ignores, from how automated its mail looks; the person moves any across. Senders on the ignored side are filed in Kept private: the biggest in folders of their own, the rest in Automated, with rules so their future mail goes the same way. Invitations go to Calendar.

- It's a step of setup, right after mail is connected. Until the person sorts (or chooses to skip), the {{agent.mail.name}} doesn't start learning from past mail.
- To sort again later, or to change what the AI reads: "Change what the AI reads" on Kept private, or the Senders half of the Folders page ("Manage folders…" in any folder menu, then Senders). It opens on the senders as they are now.
- One sender at a time from a chat: `set_sender_reading` moves a sender to the side the AI reads or the side it ignores, as the page does. Its rules are replaced by one, and mail already filed stays where it is.

## What should still reach the person

Right after sorting, setup asks for the names that should still reach the person: their full name, first name and the part of their address before the @, and team names. A reply or forward in hidden mail whose own words name one of them (not the quoted mail below or a signature) still reaches the AI, whoever sent it. A first email never does, even one that greets them by name. Settings › You › Profile changes the list (Also called and Not you).

## Rules

- A rule files matching mail with no model involved: a sender, words in the subject or body; then a folder, mark read, skip the AI, or notify.
- The person's rules run before any agent sees the mail. Order: rules that keep mail from the AI, then other rules, then the {{agent.mail.name}}. Among those, default folders come first, then subject rules, then sender rules; of two of one kind, the person's newest choice wins.
- Hide from AI and Let the AI read (right-click on mail) replace the sender's older rules, and Undo brings them back. The message says how many conversations moved, and what couldn't move and why: another rule keeps it in its folder, the person filed it by hand, or rules are off.
- Built-in header rules sort machine mail (no-reply, mailing lists) and the kinds Promotions, Updates, Forums and Social. Mail from the person's own company is never Promotions.
- Agents use `list_rules`, `save_rule` (makes or replaces one) and `remove_rules`. A folder's own rule is set with `update_mail_folders`. Settings › Mail › Rules shows them all.
- "Sort existing mail" in the New folder dialog (a folder filed by {{agent.session.name}}) has the AI look through older mail for what belongs there; it uses the person's plan. For a folder that already exists: Edit folder… › More settings › File older mail here, which first says how many conversations and about how many tokens.

## Older Homes

A Home set up before sorting existed may never have been sorted, so nothing is in Kept private. The Senders half of the Folders page sorts it now. If the person would rather start clean, Settings › This computer › Reset NexusAI starts setup again (it removes everything NexusAI made, after typing a word to confirm).
