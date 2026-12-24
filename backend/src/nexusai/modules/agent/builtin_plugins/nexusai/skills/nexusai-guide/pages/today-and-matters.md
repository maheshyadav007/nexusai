---
title: Today, matters and approvals
description: The brief, matters, Done and Dismiss, and the Approvals tab.
---
# Today, matters and approvals

## Today

- Today is the brief: what needs the person, what's due, and what came in since they looked. The counts at the top open Approvals and the matching group of matters.
- The {{agent.daily-prep.name}} writes the brief every morning (a built-in routine), after new mail is in and judged. It saves it with `update_brief`; a reply in its chat isn't shown on Today.
- Clicking a line of the brief opens its matter. Right-click or ⋯ on a line has Done and Not useful for me.
- The brief looks like a letter: one list numbered i., ii., iii., a P.S. for what got done since yesterday, and the envelope's red wax seal shows when it was last updated. At its foot: the sources and Tell … what to change. What's written there is saved at once as an instruction for the brief, in the person's words, and the next brief follows it; under it, how recent the mail it covers is and a link to overdue tasks. Its font is Settings › Appearance › Brief font.
- To change how the brief is written, the person tells the {{agent.daily-prep.name}} (or {{agent.session.name}}) "from now on…", which saves an instruction for it.

## Matters

- A matter is one real thing going on, such as a deal, a request or a trip, with its conversations, tasks, reminders and what happened. The {{agent.mail.name}} puts mail into matters as it judges it.
- The Matters page lists open matters in groups: waiting on the person first, then waiting on others, then worth knowing. One menu picks a group, or done and dismissed. ↑ and ↓ move through the list.
- An open matter shows its title, one line about it (who it waits on, who is in it, how many emails, since when) and ⋯ for what can be done to it, including which conversations are in it and why. Everything suggested for it is one Suggested block at the top, each with Keep and ✕, Draft on the reply, and Keep all and Dismiss all at its foot. What happened runs on one line: who wrote and how the email begins (clicking it opens the email), conversations that were linked and why, a ring for others, a dot for the person, a diamond for an agent.
- **Done** means finished. **Not useful for me** (Dismiss): its mail moves to worth knowing and leaves Priority. The two are kept apart.
- Under the open matter: Dismiss (X), Done (D) and where you are ("3 of 13"); K keeps all of {{agent.session.name}}'s suggestions for it. After any of them the next matter opens, with Undo.
- Agents find matters with `search_matters` and open one with `read_item` (its address, such as a matter's, comes from a search). They close, reopen, merge, link and unlink with `run_app_command`: `matters.done`, `matters.reopen`, `matters.merge`, `matters.unmerge`, `matters.attach`, `matters.unlink`, `matters.closeItems`, `matters.reopenItems`.
- `list_open_work` gives everything on the person's plate at once.

## Approvals

- Matters › Approvals holds everything waiting for the person's yes that isn't part of a matter: agents' questions, actions they ask to take, and suggestions with no matter (to-dos, folders, instructions). The shield at the top right counts the same and opens it.
- A suggestion that belongs to a matter waits on the matter instead.
- To do says who asked and in which room or email. The room opens at the message that asked, and a link opens what {{agent.session.name}} prepared for it. Asked by can be corrected in the opened row. Right-click a room or a person there to pin it, and Pinned shows its to-dos as a group.
- Nothing suggested applies until the person keeps it. Agents suggest with `propose_task`, `propose_reminder` and `suggest`; they do what was asked directly with `create_tasks` and `create_reminders`.
