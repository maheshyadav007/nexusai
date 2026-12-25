---
title: Today, matters and approvals
description: The brief, matters, Done and Dismiss, and the Approvals tab.
---
# Today, matters and approvals

## Today

- Today is a letter: the greeting, how many things need the person, then one list of them: the brief's lines, routines that stopped, and to-dos that are late or for any time today. The first four or five show; "more" opens the rest in place. While setup isn't finished, its next step is the first line, with a button; right-click has Later, which moves it to Setup in the sidebar.
- On the right of a line is what its mail asks for: Reply (opens the mail with a draft started), Do, Decide or Read. The circle finishes it, with Undo. A to-do and the matter it belongs to close and open together, whichever is ticked; with other to-dos still open, the matter stays.
- Under the list are the person's day and {{agent.session.name}}'s day side by side (to-dos with a time, and routines and wake-ups), what's to come first and what's done last, in grey.
- **Through the day** holds small repeats, such as Drink water: a click on the round mark fills a step ("3 of 9"). + adds one; right-click has Done once, Take one back, Edit and Remove. A time that passed isn't late. {{agent.session.name}} changes them with `run_app_command`: `habits.save`, `habits.step`, `habits.remove`.
- The {{agent.daily-prep.name}} writes the brief every morning (a built-in routine), after new mail is in and judged. It saves it with `update_brief`; a reply in its chat isn't shown on Today.
- Clicking a line of the brief opens its matter. Right-click on a line has Done and Not useful for me.
- A P.S. says what got done since yesterday, and the red wax seal shows when the brief was last updated. At its foot, on hover: the sources and Tell … what to change. What's written there is saved at once as an instruction for the brief, in the person's words, and the next brief follows it. Its font is Settings › Appearance › Brief font.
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
