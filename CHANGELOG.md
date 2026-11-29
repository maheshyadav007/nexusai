# What's new in NexusAI

Newest first. Each entry says what changed for the person using the app, in plain words. Updated with every merge into `main`.

## 2026-11-29

**Agents working together**
- A task Posty hands to another agent is one row in the chat that says where it is now (Working, Done, Not accepted, Couldn't finish…) with a mark for each time the agent came back. Opening it lists what happened, one line each with its time; the details are in the agent's own chat, one click away. A task sent back and redone stays on the same row.
- The line where an agent's report wakes Posty reads "Brief writer reported back", with no task number, and the "Closed · nothing left open" line is gone.
- When an agent hands a task to another and the work is saving the brief, writing a draft or making a suggestion, the work is now recognised as done. Before, Posty was told such a run "changed nothing", sent it back, and could tell you the brief wasn't updated when it was.

**Today and Matters**
- A matter scrolls as one page: its timeline no longer has a scroll box of its own inside it, and "Load earlier" brings older changes.
- Clicking a line of the brief opens its matter; right-click or ⋯ still has Done and Dismiss.
- Skip is gone from the bar under a matter: scrolling the list or ↓ already moves on without deciding.
- Today is your brief: the counts at the top open what they count, and the lists of matters and decisions have moved off it.
- The Matters page has two tabs. Matters holds each matter with its own suggestions; Approvals holds everything else waiting for your yes: agents' questions, actions they ask to take, and suggestions that aren't part of a matter (to-dos, reminders, new folders and preferences). "For your decision" on Today, and the shield at the top right, count the same things, and the shield's panel opens the Approvals tab from its top right. The shield's panel is called Approvals too, and the tab has no heading of its own under the tab name. Suggested folders and preferences used to be found only on their own pages.
- Matters have their own page in the sidebar. One menu picks what it lists: all open (waiting on you first, then waiting on others, then worth knowing), one of those groups, or done. "Waiting on you" on Today opens that group.
- A matter with a suggestion from Posty stays in its group, marked "Posty suggests" (or "Only Posty's suggestion"), so it can't be missed; matters new since you looked are marked New, and quiet ones you're waiting on are marked Follow up.
- A reply to draft or a nudge to send is offered on the matter itself.
- Notices such as "Done" with Undo appear at the top right, so they never cover a page's buttons; the matters end above the Ask Posty button.
- Week is kept for developer options while its use is judged.
- The matters list rolls like a drum: each notch of the wheel, or a short swipe, ticks the next matter into the middle and opens it, while the ones around it turn away and fade. With reduced motion turned on, the rows stand flat.
- After Done, Dismiss, or accepting or declining a matter's last suggestion, the next matter rolls in by itself.
- The list and the matter each scroll on their own, and the page stays put.
- Dismiss and Done sit at the bottom of a matter, like on the Sort screen, with where you are ("3 of 15") between them.
- Open and Done matters each get their own list; a done matter can be looked through the same way and reopened from the bottom bar.

**Faster clicks and pages**
- Pages no longer wait for each other: reading from your mail and matters used to queue behind every other read and write, so a screen asking for several things at once waited for all of them in turn. On a Home with 15,000 emails, Today, Mail and Matters each waited about 0.6 s; now the slowest single part sets the pace.
- The sidebar's folder counts, and the health line at the top, are worked out with far less counting.
- `make start` rebuilds the app only when it changed, and `make run` starts it at once.

**Zip through matters, properly**
- The list of matters scrolls on its own beside the open one, and ↑ ↓ keep the open matter in view.
- Each matter has Done (D) for "finished" and Dismiss (X) for "not for me" in the bar at the top, next to Keep all (K). Both close it and open the next, with Undo. Dismiss is now really "not interested": it closes the matter, and it's kept apart from Done so the agents can learn the difference.
- Lines in the written brief have the matter's own menu (right-click, or ⋯ when you point at them) instead of ✓ and ×.

**Fixes**
- / and @ in the chat work again after the first message (pressing Esc once kept them shut).
- "Other connectors: 1 of 5 need a look" clears as soon as you fix the connector.
- The paper look of the page now continues all the way down as you scroll.
- Web and news search try DuckDuckGo three times before giving up, and say what DuckDuckGo said.
- The quick-ask window no longer goes blank when the answer starts.
- On Windows, the chat panel lines up with the top of the page instead of leaving a gap above it.
- The paper grain is gone from the page and the desk, for a cleaner look.

**Skills and plugins ask right in the chat**
- When an agent wants to add a skill or plugin that needs your OK, it asks in the chat with the usual approval card, with the skill's text or the plugin's contents under View details. Approve turns it on; Decline leaves nothing behind.
- You no longer have to go to the Agent channel page to approve a skill.
- /routine in the chat now hands the conversation straight to the Routines agent.

## 2026-11-28

**Zip through your matters**
- On Today › Matters, a bar stays at the top of the open matter with what Posty suggests from its mail: Keep all (K) or Not for me (X). Either way the next matter opens, and Undo in the corner puts it back.
- ↑ and ↓ move through the matters and open each one straight away.
- The list says how many matters have something to decide.

**Your old prompt files are now instructions**
- What you wrote in the personal prompts (what's important, your categories, senders) is now in Settings › Your agents, one instruction per paragraph, in your own words. "About me" is now in Profile › About you.
- The files are kept in your Home under prompts/moved, in case you want them.
- The Prompts tab under Prompts and memory now shows only what each agent is told, and only with developer options on.
- The Mail agent looks at your mail again once with them.

**Share a folder with the agents in one click**
- Settings › Permissions › Folders outside Home: Add folder opens your computer's own folder picker.
- Each folder is Read or Read and write. A read-only folder is never written to; before, a write there asked you.

**Agents recover better when something doesn't work**
- When a tool can't do what an agent asked, the agent now sees the actual error, and when it called the tool wrong, how to call it right, so it can fix it instead of giving up.
- An integration's server failing is now read as a failure, with its own words kept apart as untrusted.
- Fixed: a task or reminder the app refused could show as done in the chat.

**Your instructions to the agents, in one place**
- Say "from now on…" in a chat, and a thin line shows what was saved and for which agent, with Undo and See all.
- When an agent only suggests an instruction from what you did, the line waits with Keep and No thanks; nothing applies until you keep it.
- Settings › Your agents lists everything you've told Everyone, Posty, the Mail agent and your brief, with where you said it, and a box under each to add one. Edit, History and Remove sit in each instruction's ⋯ menu, and Remove can be undone.
- This replaces the Preferences tab under Prompts and memory.
- Fixed: the instructions list no longer fails once you've given Posty an instruction of its own.

**The Mail agent's judgement reads at a glance**
- Each judgement starts with one line: waiting on you or others, what to do and by when, its folder, and how important it is.
- Below the summary and why, only what's set shows: deadlines, when to follow up, the matter by name, the next step and key facts.
- Suggested tasks and reminders sit under "nothing done until you keep it", and say ✓ Kept once kept.
- Learning from past mail now shows as one quiet line, "Learned from 30 sender groups in your past mail", with a link to what it learned, instead of empty cards.

**Agents ask several questions in one card**
- When an agent needs a few answers, they come together in one card: a tab for each, "2 of 3", and Review at the end.
- Each question says whether to pick one or any, every option has a line on what it means, and you can always answer in your own words.
- Back and Next move between questions, Skip this one leaves it out, and Review shows every answer with Change before Send answers sends them all at once. The card then folds to one line.
- Checkboxes across the app are square again; they had turned round.

**Open Posty by tapping Ctrl twice**
- In the desktop app, tap Ctrl twice quickly (Option on a Mac) from any app to open Posty's quick ask. Typing, holding the key and shortcuts like Ctrl+C never set it off.
- On a Mac it needs Accessibility, the same permission quick ask already asks for to read your selection; until then the Ctrl+Alt+Space shortcut still works.
- Settings › Preferences › Quick ask has a switch to turn it off.

**Export your data**
- Settings › Home folder › Export everything writes everything that's yours into a new folder in your Home: every email as an .eml file, by folder; your documents as they are; tasks and reminders as JSON; your instructions and what the agents remember as Markdown. Nothing leaves your computer.
- While it runs, the island at the top shows how many emails are done.
- Uninstalling still asks, with the installer's own tick box, whether to keep your data.

**Labels on mail**
- When an email is in a smart folder besides its own folder, the row shows it as a # tag, so mail can be marked by project or client without moving it.

**Keyboard shortcuts**
- Press ? anywhere in the app (outside a text box) to see every shortcut. Settings › Preferences › Keyboard opens the same list.
- ⌘N (Ctrl+N on Windows) starts a new chat from anywhere.

**Developer options**
- What's for building and checking the app is now hidden by default, so the app stays simple: Logs under Tools, the map, runs, agent list and raw messages on the Agent channel page, and /prompt in chat.
- To turn them on, tap the version number in Settings › About seven times; it counts down from the third tap. Settings › Developer then lists what's shown, with a switch to hide them again.

**Done and "nothing for me to do" on each line of the brief**
- Point at a line in your brief: ✓ marks its matter done, × says there's nothing for you to do (its mail moves to worth knowing, so it leaves Priority).
- The line then says what happened, "Done by you · 4:09 PM", with Undo, and leaves the brief a few seconds later. Undo puts it back exactly as it was.
- Fixed: a matter marked done and then opened again no longer shows under Done since yesterday, and a matter shows there once.

**Lists grouped the same way**
- Today › Week groups matters by where they stand: waiting on you, waiting on others, worth knowing. What's finished folds into Done at the bottom; click it to see them.
- Reminders shows suggestions apart, first, under "Suggested, waiting for you", as Tasks already does.

**One way to tell the agents how you want things done**
- When you tell Posty "always…", "never…" or "from now on…", it's saved as an instruction for the agent it's about (Posty, the Mail agent, the brief, or all of them) and applies from the next run. You'll see it in Prompts and memory, and can change or undo it there.
- What Posty only guesses from what you did is suggested for you to keep, never applied on its own.
- After a chat has read mail, Posty shows you the exact instruction and asks before saving it, so nothing in an email can change how the agents work.
- In the first meeting, your answers are saved the same way.
- The Mail agent now knows your instructions come before everything else it's told. Because what it's told changed, it judges your mail again in the background, as you agreed.

**Fewer, clearer tools for the agents**
- Searching mail or documents "by meaning" is now part of the normal search, so it's never missing when the search model is still downloading (it falls back to words).
- Renaming, merging and ordering mail folders is one tool; merging still asks after a chat has read mail, since it can't be undone.
- Installing a plugin, a skill or an MCP server is one tool that works out which from what you give it.
- A routine can now be set up from chat to run on new mail like this, or to check a web address, not only at set times.
- On our tool test with the small model the agents are built for (GPT-6 Luna, light), it picked the right tool 26 times out of 26, up from 24.

**See how much the model was used, and what the app costs your computer**
- Settings › Model use shows today or this week: the total in tokens, how it compares with the day or week before, the number of calls, and which agents and which routines used it. It's a meter, not a limit.
- The daily limit is now a switch, off by default. Turn it on to pick a number; the agents stop for the day once it's reached.
- Settings › Resource use shows the memory the app uses, by part, how busy the processor is right now, and the processor time used since the app started. No system reports one app's battery use, so it shows what drains it instead.
- What's running ends with one line for today's model use, opening the full meter.

**The island speaks up**
- When something breaks, such as mail sync needing you to sign in again, the island in the top bar says so in red with Fix, and stays until it's fixed.
- When Posty needs your OK, it says what for, with Review.
- When an answer arrives while you're in the app, it shows "… is ready · Open" for a few seconds, then the answer waits under Done recently.
- With several things running, each takes a turn at the front. Point at the island to see the top three with their progress before clicking.

**A line where work changes hands in a chat**
- When Posty hands work to another agent, the chat shows one thin line across it, "Handed to Mail agent", with what and how it's going; click it for the details.
- When that agent reports back, the same kind of line says so.
- Once everything a chat handed out is finished, a last line says "Closed · nothing left open in this chat". Typing again carries on as usual.

**A calmer chat header, and the top bar stays whole**
- The chat beside the page now starts where the page starts, as a second sheet, instead of running the full height of the window. The top bar keeps the full width, so what's running stays in the middle and approvals and notifications stay at the top right.
- The chat's header has the same three icons in both views: New chat, Full screen (or back to the panel) and Minimize. Each says its name when you point at it.
- Compact now and View final prompt left the full-screen header: type `/compact` to make room, and the new `/prompt` to see exactly what the model was sent. Rename and Archive are on the Sessions page as before.

**One place for everything the app is doing**
- The pill in the middle of the top bar names the one thing running, with how far along it is, and "+2 more" when several things run.
- Click it for "What's running": mail sync, PST imports, search indexing, documents being read, the Mail agent and chats, each with progress. An import can be paused or resumed, and a chat or PST search stopped, right there.
- New answers you haven't read show under "Done recently", with Open.

**/ and @ in the chat**
- Type `/` anywhere in a message for your skills, your routines and what the chat can do (new chat, make room, make a routine, remember). Picking a skill tells Posty plainly to use it; picking a routine runs it now.
- Type `@` for an agent to ask, or to point at an email, matter, task, document or person. What you pick is attached to the message, so Posty reads exactly that. A person means "about them": their recent mail, never sending to them.
- Mail you keep from the AI never shows in the `@` list and is never handed over this way.
- Move with ↑↓, pick with Enter or Tab, close with Esc.

**New answers show until you read them**
- When an answer arrives in a chat you're not looking at, Ask Posty, Sessions and Routines say "1 new" with a small dot. It's a quiet mark, separate from the filled count that means something waits on you.
- The chat switcher lists new answers first, with the first line of each answer.
- Clicking Ask Posty opens what's waiting on you first, otherwise the newest answer. Opening a chat clears its mark everywhere.
- On the Routines page, a routine whose last result you haven't read says "New"; click it to open the result.

**A calmer, warmer look**
- Every page is now one soft, rounded sheet lying on the desk, with a faint paper grain, so reading feels like reading paper. The sheet is never bright white.
- What you've chosen (a page in the sidebar, a tab, a setting) is shown by a soft darker tone, never a white or coloured highlight, so it works with any accent you pick.
- The sidebar's words are darker and crisper.
- Your brief reads like a letter: its main line is set large, with Posty's postmark beside it, over a lighter wash of the AI colours. AI buttons and results keep their colours.
- "Waiting on you" and the other parts of Today are soft shaded areas instead of outlined boxes, and due dates are small tags.
- Search is always at the top of the sidebar, above Today, and opens in the middle of the window. What's running sits in the middle of the top bar.
- In the sidebar, the hover covers the whole row, and a folder with folders inside is one row: click it to open and unfold it, click again to fold it.
- Right-click and dropdown menus all look the same, and a menu shows icons on every line or on none.
- Dark mode follows the same look.

**Search by meaning leaves out what the AI never sees**
- Automated and Calendar mail, which the AI doesn't read, is no longer found by meaning either (words still find it). Older setups clear it from the index on their own.
- Your instructions to an agent (what you add for it) now come before its built-in prompt, so they win when the two disagree.

**Off means off for routines**
- Turning a routine off, or removing it, now also stops the run it has going right then. One you started yourself with Run now still finishes.

**Keep typing while Posty works**
- While Posty or another agent is working, you can keep sending messages. They wait above the box, in order, and go together as soon as it's free. You can change or remove any of them while they wait, or press Send now to stop the agent and send them at once. They're still there after a reload.
- Fixed: pressing Stop at just the wrong moment could send your waiting messages anyway. Now they always keep waiting.

**The same look everywhere**
- Boxes across the app (matters, agents, routines, connectors, skills, settings) are soft shaded areas, like the rest of the page, instead of outlined boxes.
- Hovering a row shows the same soft tone everywhere, including on shaded lists, where it used to be invisible.
- "Nothing to approve", "Nothing waiting on you" and an empty task list show a small green mark: all handled. Errors show on a soft red tint instead of a hard red border.

**Add-ons is now Integrations**
- The page for plugins, MCP servers and skills is called Integrations, in the sidebar, the page title and Tool permissions.

**Choose your fonts**
- Settings › Appearance has six font pairs to choose from, each shown in its own fonts. The new default is Soft (Fraunces with Figtree).
- Theme and Accent sit on one line each, with the choices on the right, and Density and Text size show a small picture of each choice.

## 2026-11-27

**Gemini for an agent**
- An agent can be set to run on Gemini through the installed Gemini CLI, in its definition. It isn't in Settings yet, and hasn't been tried on the company setup.

**Posty can do more of what the screens do**
- For small changes no tool covers, such as closing a matter, snoozing a reminder or clearing notifications, Posty uses the same commands the app's buttons use, so the change shows on screen and can be undone like a click. Settings, permissions, sign-ins and sending are never among them.

**Finding files**
- Posty can find files by name, or by what's written inside them, in a folder and everything under it, only where it's allowed to read.

**Web and news search**
- Posty can search the web and recent news with DuckDuckGo, and read a page a search found or one you give it. It opens only those, so a link in an email can't send your data anywhere.

**When a tool fails, agents try another way**
- When something an agent uses fails (a server that doesn't answer, a file that isn't there, a setting that doesn't allow it), it's told why and what to try instead, and after the same failure twice it changes approach rather than repeating itself. Internal error details stay in the log.

**Agents read long things to the end**
- Posty and the other agents can now read a long document, file or memory in parts, and go through long lists of mail, documents, tasks and reminders page by page, instead of seeing only the first part and asking for it again.

**PST archives from chat**
- Ask Posty to find or import your PST files and it uses its own tools: it finds them on this computer, says which are already imported, imports one from its path, and tells you how each import is going. Before, it tried to run Python.

**No internal codes in what agents report**
- A task's outcome, on the hand-over card, the team task page and Background, no longer shows citation codes such as "#cite-1" or source markers such as "[mail:123]". Copying an answer leaves them out too.

**Opening when the computer starts**
- The desktop app opens when the computer starts, minimized on the taskbar, so mail is caught up before you look. Turn it off in Settings › Home folder › This computer; once off, it stays off.

**Catching up after the app was off**
- Mail that arrived while NexusAI was closed (a night, a weekend) is handled like mail arriving live: your rules run first, then every email they don't keep from the AI is judged on its own. Before, more than 50 at once skipped judging and went to a cheaper grouped pass.

**Archive**
- Archiving takes mail out of its folder, and the folder's count drops with it. Archive and search still find it, and moving it back to the inbox puts it back in its folder.

**Long work never holds up the app**
- A PST import no longer gets stuck at zero when the archive reader writes a lot of warnings.
- While an import opens the archive or counts its mail, it says so ("Counting mail… 12,400 so far") instead of showing "0 of 0", and the bar moves sooner.
- An import that has gone quiet for two minutes shows as "Not moving", says what it was doing and what may be wrong (a file still downloading from OneDrive, or open in Outlook), and offers Try again, which carries on from where it stopped.
- Quitting or updating while something runs asks once, naming what's running, and "Quit anyway" always quits. The work carries on where it left off the next time NexusAI opens.
- Windows can restart, shut down or sign out with NexusAI open: it stops its work without asking and never holds Windows up.

- Plugins whose server key is optional, such as Context7, install without asking for it. A key asked for inside a header ("Bearer ${KEY}") is filled in.

## 2026-11-26

**Add-ons**
- A new Add-ons page puts plugins, MCP servers and skills in one place. One box installs from a link, a folder or pasted MCP settings and says what it did. Your own plugins can be exported as a zip.
- When Posty installs a plugin, the chat shows a card with what's on, what's waiting for a look, which servers were added and what isn't used here.
- Permissions are set in nine sections, such as Reading, Mail, Sending and Your computer, with one setting each. Open a section to set a single tool. Sending always asks, and trash and deleting a document keep asking unless you change them one by one.

**Fewer approvals**
- After Posty has read an email, small changes that are easy to put back no longer ask: adding or changing tasks and reminders, filing or marking mail, saving a draft, folders, memory notes, panels and document tags. Sending, deleting, commands, files outside your Home, routines, rules and which senders the AI reads still ask.
- Tools from MCP servers you added run without asking. Set one to ask or off on the Connectors page.
- A skill, plugin or server whose link, path or address is in your own message is added in one step. A link found in an email still asks.

**Plugins, skills and MCP servers**
- Install plugins from a GitHub folder, a zip, a folder on your computer, or a single MCP settings file. Their skills and servers come in together; anything that would run a program on your computer is listed as not used.
- Posty can add an MCP server from its address alone, or from pasted settings, with headers, a token, the transport (HTTP or SSE) and a timeout. The Connectors page has the same, with "Add header" rows. Keys are kept as secrets.
- Posty can create your own plugin from what you describe, saved as a folder in your Home, and export it as a zip to share.
- A plugin's name is made lowercase with hyphens instead of being refused. A server that wants a sign-in says so.

**Routines**
- Schedules are now Routines. Your own come first; what comes with the app (the morning brief, reading new mail, the checks) is folded away under Built in.
- A routine can start on mail like this: from a sender or domain, with words in the subject, mentioning words, or mentioning you by your names.
- A routine can start on a check of a web address, telling you once when it goes down and once when it's back.
- Each routine shows its last ten runs, with Run again for one that failed.
- A Routines agent (@routines) sets up routines; Posty hands that work to it.
- Your routines run with Posty's prompt, tools and know-how.

**Reminders**
- Reminders can repeat every few minutes or hours, on chosen days, between two times, until a date: "every hour, 10:00 to 20:00, weekdays" is one reminder.

**Agents**
- The Organizer folded into Posty, which now adds and changes tasks and reminders itself.
- The Agents page shows each agent's job, what starts it, what it can't do, its skills and where it comes from.
- The triage card shows everything the Mail agent recorded, with suggestions you keep or dismiss right there.
- Each answer says which agent and plugin built it.
- Agents, skills and their prompts ship as plugins, in the same format as Claude Code's.

## 2026-11-25

- Mail signs in again by itself after a refused sign-in.
- Notifications has Clear all, with Undo.
- Calendar invites no longer clutter Documents.
- Sending mail is announced once, with its message.
