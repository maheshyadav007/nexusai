# What's new in NexusAI

Newest first. Each entry says what changed for the person using the app, in plain words. Updated with every merge into `main`.

## 2027-01-02

**New**
- One wake-up can wait for a time and for a mail or message, such as "remind me Friday at 3, or as soon as Ana answers". It runs once, at whichever comes first, and shows both.

**Changed: Settings**
- Settings is bigger, with icons on the left, and every page is plain rows.
- Mail has three tabs: Account, Folders and rules, and Sending. "Manage folders" opens Folders and rules.
- Permissions has one switch, "Do everything without asking" (messages still go by each chat), and one Off, Ask or Auto for each kind of thing Posty does.
- On a new install everything but sending mail and messages starts on Auto. If you already use the app, what you had stays.
- The overnight learning switches are on the Night shift routine.

**Fixed**
- Two ways a deleted Messenger message could stay on screen are closed, also for messages already stored.
- A message Posty sends has an empty line under its "via … Posty" line.
- Something you type to Posty in private, like "hi", is no longer sent into the chat by itself. It sends at once only when you ask it to.
- Replying in Loom to Posty's message, or writing @posty in your reply, now wakes Posty.
- The test app (4001) no longer stays blank when you open it as `localhost`.

**Changed**
- Posty uses much less of your model allowance in a chat: what the model has already read is reused instead of read again.
- Approvals are now **Ask** or **Auto**, in one place in Settings. New installs start on Ask. If you already use the app, what you had stays.
- Every approval card has one button that says **Allow once** or **Always allow**. Always allow now holds, also after a restart, and in Messenger it means that chat only. "Ask before sending again" in the chat's menu takes it back.
- The "Send Posty's answers to rooms" switch is gone: each chat's Off, Ask or Auto decides. If you had it off, chats that would have been Auto are on Ask.
- Each Messenger chat has **Off, Ask or Auto** for when someone messages you, when someone tags you, and when you tag Posty. Right-click a chat to change it. Direct messages start Off and tags in groups start on Ask, so Posty now wakes when someone tags you in a group.
- Sending into a chat now goes by that chat's setting alone, wherever you ask from: a chat on Auto sends what you ask for at once. If you had set "Send messages" to Ask or Off, your chats ask first.

**Added**
- Right-click a message to **Reply, Forward, Edit or Delete** it, as yourself.
- Reply to something Posty sent and it answers, without @posty. It answers as a reply, and stays quiet when a reply isn't meant for it.
- Today is in two halves: the greeting and the brief above the middle of the page, your day and Posty's below it. The line between them stays put however long the brief is.
- The lines between the two days no longer run into each other, and the "A newer brief is not available yet" line is gone.
- You can drag a to-do onto Posty's day to hand it over, and drag one of Posty's tasks back to your day. A task Posty has now stands in Posty's day only.
- The Search window is bigger and shows more mail and documents, with its own clear button.
- Ask Posty to make a picture. It shows in the chat, opens like a document and is kept in Documents, and you can ask for changes. It needs the ChatGPT sign-in.

**Fixed**
- A picture Posty makes now shows a "Made a picture" step, Posty no longer has to search for the tool first, and the broken link under the picture is gone.
- A tool you switched off can't be reached through a similar one.
- Posty no longer says sending is off when its message went out.
- A wake-up waiting for a direct message no longer depends on how the name is written.
- "A chat finished" no longer pops up each time a run is held for a limit or an unreachable model. You get one note saying why work is waiting, and a chat you typed in that fails tells you too.
- A server error is tried again after 5, 15 and 45 seconds, so a short outage passes by itself.
- The hidden limit of 10 million tokens a day for each agent is off. It's now beside the daily limit in Back office › Usage.
- Opening the chat no longer brings up the brief's or an agent's chat by itself.
- Changing a mail account starts with your username and servers filled in, so an expired password is all you type.
- Documents opens quickly and leaves out browser and temporary files. Nothing on your disk is deleted.
- Typing stays quick in long chats.
- "Remind me" makes a reminder, also when Posty takes the request for a bigger task.
- Posty no longer asks to keep one of the app's own notes as something you said. Names like project-falcon-phase-2-rollout can be remembered; before, they were taken for a secret key.
- A to-do that only mentions someone, such as "review it with Priya", no longer grows a message to them.
- When everyone has answered and a step is still open, the task tells you. Before, it waited without a word.
- A task that waits for an agent shows who it's waiting for, and Posty isn't woken for nothing.
- A change to finished work carries on in the same chat, with the new work as a step.
- A plugin's agents can use that plugin's skills, and setup says which skill an agent can't load.
- A picture you gave goes along to the agent that gets the work.
- The browser goes back to its usual size after a run that changed it.
- Small things: a room is shown by name, not as [room 1 #1]; Posty no longer says a draft has a new subject when it can't set one; a tool that did nothing isn't saved as a step of a skill.

## 2026-12-29

**Fixed**
- Posty reads all of a forwarded email. Before, it saw only what was typed on top, such as "FYI", and not the mail below it. The same goes for mail quoted in a reply when you were added to the conversation late. Earlier mail the conversation already has still isn't repeated.
- Sorting and summaries read the forwarded part too, so new mail that only says "FYI" is judged by what it's about.
- Search finds words inside a forwarded email. Mail you already have is added in the background after the update, which can take a few minutes in a large mailbox.
- The Front desk reads and finds forwarded mail the same way. If part of a conversation isn't shared with an agent, the quoted mail in it is left out and the agent is told so.
- When an email is too long for Posty to read in one go, it's told that the rest is missing.

## 2026-12-28

**Added**
- An agent that uses NexusAI can connect from another machine. On its page, choose Streamable HTTP, then Any machine, and copy the setup. It still needs its key, and only the Front desk is open to the network. The connection isn't encrypted, so use it only on a network you trust.
- Other AI apps on this computer can also connect to NexusAI over Streamable HTTP, not only stdio. They get the same tools and the same limits. It has a port of its own, 19573, and if another program is using that, the agent's row and page say so.
- An agent that uses NexusAI can find and read files: the ones attached to mail it may read, and your own documents. Scans and pictures are shown to it as they are, so private details in them aren't masked. The switch is on its page, now called Attachments and documents, and starts off. An agent that already had Attachments on can read your documents too.
- An agent that connects is told what NexusAI's Front desk is for, which tool to start with, and that some mail may not be shared with it.

**Changed**
- Posty is reminded to save what it found after 10 tool calls, not 4, and only when it's new and will matter another day. A short answer it had to look up is still kept by itself.
- In Integrations, Uses NexusAI is now called Front desk. Agents you already connected keep working.
- An agent's setup is always there to copy, on its page and its row, for stdio or Streamable HTTP. Before, it was shown once. For an agent connected earlier, it appears after that agent is next used.
- Today starts with its greeting: the row that only said "Today" is gone. The page uses the window's width, also between the sidebar and the chat. A thin line stands between Your day and Posty's day, and both read the same way: the name first, the time at the end.
- Smaller, more even text: the brief on Today, the headings of sections, and the times beside tasks, routines and files. The brief is in a slightly stronger letter, and Today has a little more room at its sides. The left bar and the greeting are as they were.
- An email whose sender set no text size now follows Text size in Appearance.
- The time on Today's seal is larger.

**Fixed**
- With Gemini, a chat no longer gets stuck on "Requests ending with a model turn are not supported". It happened when something was said right after Posty used a tool, such as your next message after a Stop. Chats already stuck work again with your next message.
- A file in old mail that has no text to read now says why the first time it's opened, not only the second.
- After midnight, the seal on Today no longer puts today's date beside last night's time. Its date and time are both of the brief's last update.

## 2026-12-27

**Changed**
- Messages between sessions have a look of their own: one line in a rounder box, with the other session's name on a small arc at its corner. Below the box means it went there, above means it came from there. A click opens that session, where you can read all of it. In an agent's own chat, its answers stay plain text, with the arc under them to show where they went.
- Posty's chat shows everything Posty says to an agent, also a note to carry on and the last word when it closes work as not done. Before, those were only in the agent's chat.
- The line where work was handed on says what the agent is doing only while it works. How it ended is in the reply.
- In a chat, only what you type is on the right. Anything else that starts work, a wake-up, a reply, new mail or a task's start, is a grey box on the left that says what it was and when. Posty's work under it looks as before.
- Work an agent couldn't do says "Not done" in place of "Not accepted".
- A task's own chat shows what set Posty going, such as "Priya replied" with the time, the same way a wake-up shows.
- In a task's steps, the one being waited on has a dot, and Posty's plan says how many steps are done.
- On a matter's page, a click on a task opens it. Before, a click on its words marked it done. Right-click has Done, with Undo.
- Tasks has an Overdue group above Today, so Today holds only what's due today. Your day on Today says Overdue for the same ones.
- Sessions and the chat list fold like Tasks and Routines: Today, Yesterday and Earlier, each folded or open as you left it, with the rest behind "more".
- In mail lists, the day sits in the middle of a thin line.
- Work reads the same everywhere now. When Posty or any agent starts a session for something, the chat shows a small curve with its title, and dots while it works. When something comes back, a message, a question or the result, you see that title again. Several that finish together each have their own. Everything stays where it happened, also after you close and open the app.
- Inside a session, the title at the top says how many steps are done. Press it to see them all, with what came of each.
- Steps look the same in chats, in Tasks and in an agent's work, with room between them.
- Agents › Work shows the files a session made under it, and a click opens them.
- Sessions, the chat list and a routine's runs use the same small ring for working, waiting on you and done.
- A wake-up has a small clock, since it only starts work.
- A question asked inside a session comes back to the chat you started from, with its choices. Answer it in either place.
- Work given to an agent has a short title, and a result links the mail and files it's from.
- When you ask Posty for something and it gives part of it to another agent, that agent can also look in folders hidden from AI, as Posty can. The same goes for a task Posty does for you, until it's done. Mail sorting, routines and the night shift still leave them out.
- The three dots are gone. Right-click a chat in the list for Pin, Rename and Delete. The same goes for an open mail's header, a matter's title, a model in Settings and the name of an agent that uses NexusAI. On the keyboard, Shift F10 opens the same menu.

**Fixed**
- An answer about an agent's work no longer shows one of your own tasks as its source because the two had the same number.
- Posty no longer tells you a task's number when it reports what an agent did.
- When Posty writes again to someone it's already mailing, it goes out as a reply in the same conversation, not as a new mail.
- When someone answers and Posty asks them the next thing, the step they answered is done. Before, it stayed open until they answered again.
- Opening a matter again also opens the task that closed it, and the chat it came from no longer says it finished.
- Mail Posty sends for a task stays in the task's matter.
- Hide from AI and Let the AI read: your newest choice wins. A sender's older rule used to keep its mail where it was, while the app said it was done. Now the older rule is replaced, new mail follows too, and Undo brings the old rule back.
- When you hide mail or let it in, the app says how many conversations moved. If some can't move, it says so and names the folder and what keeps them there.
- A new rule, yours or Posty's, comes before an older one of the same kind. Rules by subject still come before rules by sender, and default folders before both.
- Asking several people for something, or for several things later, is set up as a task more reliably, also in other languages. A reminder that repeats is a reminder, not a routine.
- What you ask for is no longer mistaken for something new to remember.
- A right note isn't thrown away for a second sentence such as "Her extension is 4417". A person nobody mentioned is never kept.
- A file is recognised as the one Posty waits for by what its name means, also shortened or in another language.
- Tell Posty something new in passing, such as "the call moved to Monday", and it's kept for the next chat, with Undo. Before, it was often lost when you asked for nothing. Something that won't matter another day isn't kept.
- Posty tells a task, a routine, something for later and something for now apart by what you mean, in any language, and doesn't end its answer before it's set up. A routine it only talked about, or a "do this at 9" it only promised, is now set up as well.
- When a task needs your OK, waits for something or writes to someone, Posty says so for each step instead of the app guessing from English words. Give a time in your own words, in any language, and the task starts by itself then.
- Posty no longer asks which of two people you mean, or for an address, when it only waits for their mail.
- What Posty looked up for you is kept when it's still true another day, in any language. Before, English word lists decided it.
- When the connection to Gemini or Claude Code drops before an answer has begun, Posty tries again by itself, as it does with ChatGPT.
- When the connection to the model drops before an answer has begun, Posty tries again by itself. If it still can't answer, the chat says so.
- A longer job you give Posty is always set up as a task you can see. Sometimes it gave the job to itself instead, and no task showed.
- When Posty waits for something, a mail, a message in a room or a file, it understands what it's waiting for instead of matching words. The mail can come from another address, in other words or another language. If the model can't be reached, what came is looked at later, so nothing is missed.
- A step that waits is ticked only when what it waits for has come, or when you say so. Before, Posty could look, find nothing, and tick it anyway, and the task never came back.
- A message you send at the very moment other work begins in that chat waits its turn. Now and then it was lost without a word.
- When a task stops to ask before it changes something, its chat offers Answer, which opens what it asks. Before, Confirm there could tick another step and leave the task waiting.
- A routine that found the answer but didn't record it no longer counts as failed.
- "When the security office mails the result, tell me": Posty no longer needs their address first. It asks only when it has to write to them.
- Posty no longer asks you for your own mail address when it sets up a task that tells you something.
- A task that ends with telling you something finishes with the answer, instead of looking for a way to write to you.
- "Whenever this kind of mail comes, tell me…" is set up as a routine. Before, Posty often made a one-time task of it, or the Routines agent stopped because it had no skill for it.
- A task's steps keep what they found in full. Before, it was cut after 300 characters, so a report couldn't always be written from them.
- Work that finishes with nothing to read says "No report", instead of coming back as only a title.
- A long question that comes back to a chat is no longer cut short.
- Ask about a task again in another chat and it shows there too. Its result comes back to both.
- Work that waits for the model says why, such as today's limit being used up, instead of looking busy.
- Write to Posty while it works on a task, and the task takes that in before it's done. A step you ask for joins the same task.
- A finished task's answer comes with headings, lists and links.
- A chat no longer mixes in work another chat asked for.
- When matching mail is in a folder hidden from AI, an agent that can't read it says so.
- Every line of Today's letter has its circle now. The first ones had none when they were about no matter, or about a mail that only tells you something. Tick any of them, and Undo puts it back.
- When two emails arrive close together, the second no longer shows up to a minute late.
- Posty no longer asks you for an agent's email address.
- Stop work you gave to an agent and Posty goes on at once, instead of waiting for it.
- When you ask Posty for longer work, it writes the steps and starts at once. It still waits for Start when someone else would get a message.
- In Confirm actions, work that only looks things up and asks you starts at once too. Work that waits for a mail, a message, a file or a time still needs Start there. A task that started this way asks you before each change it makes.
- A task is only done when it has something to show. If its last try failed, it says so instead of ending without an answer.
- When the model sends a broken instruction, Posty asks it to send it again, instead of the whole answer failing.
- Work given to another agent starts again by itself when the model was away for a moment.
- A step that writes to someone must name that person, one person for each step.
- A question like "is it done?" no longer leaves a note in what Posty remembers.
- A wake-up that failed for a task that's already finished no longer waits on you in Agents.

## 2026-12-26

**New**
- Give Posty a time and it starts by itself: "at 11 tonight, add up what I spent in December and confirm it with me". There's no Start to press when nobody else gets a message. For something short it only sets a wake-up; for longer work it makes a list of steps so nothing is missed.
- Ask Posty to confirm something with you and it waits for your OK. The card shows what it found, with Confirm and Change.
- Agents › Work is now one place for everything in hand: Waiting on you, Working, Up next and Done. It has Posty's tasks, wake-ups, questions and routines that need a look as well as the agents' work, and the number beside Agents says how many wait for you.
- Step into a task and back. In the chat where you asked, a task is one line that says when it starts, what it's doing or who it waits for. Click it to see its steps, and use the arrow at the top to come back. When it needs you it's a card there, and once it's done the result is there too.
- Ask Posty about several things at once: mails, documents, Messenger rooms, files from your computer, screenshots and links, in any mix, up to 20 with one message.
  - Drag them onto Posty, one or all the ticked ones. The button in the corner opens Posty when you drag something there.
  - Right-click mail, a document or a room and pick Ask Posty, first in the menu. It goes into the chat you have open instead of starting a new one.
  - Paste a screenshot or a link into the box, or use +, which now lists Mail, Documents and Messenger too.
  - It works in the chats of agents you've given work to as well.
- What you attach shows as small tiles inside the box. Once sent, they stand with your question, and a click opens them. A page or file that can't be read says so before you send.
- Documents can be ticked, with Shift for a range, then asked about, dragged to Posty or moved to a folder together.
- See your agents at work. Each piece of work Posty hands out is one line under a soft curve: what it is, who has it and what they're doing now. Click it to step into that agent's chat, and use the arrow at the top to step back out. An agent with a team of its own shows its team in its own chat, the same way.
- Every agent's chat is its own. What you write there goes to that agent, not to Posty, and whoever gave it the work is told. It works after the agent has finished too: it picks the work up again and its new result comes back up. These chats are no longer locked.
- Each run of the night shift opens, like any routine's: how much it read, which chats, what it learned or only suggested, what it tidied and how long it took. You can also run it now from its right-click menu.

**Changed**
- The Agents page opens on Work: what's waiting on you, what's being worked on and what's done, in one list. It replaces Tasks and Agents' chats, and Posty's chat stays open beside it.
- Cards in Posty's chat share one look: a warm tone darker than the page, no borders, and the buttons always at the left with the main one first. White is left for what you type in or press. Tables, code and other people's messages in a room match.
- Every routine opens the same way: yours, the daily prep, wake-ups, the built-in ones and the paused ones. A click opens its page, with when it runs, what it does and its recent runs. Before, some opened a side panel, some a chat and some nothing.
- The built-in ones have the same right-click menu as yours (Edit, Run now, Pause), and the time of Every morning can be changed.
- What you pause is all in one place on Routines, built-in ones too.
- The top left is cleaner. The button that opens and closes the left bar, Back and a new Forward button sit together at the start of the row under Loom's name, and search is one icon at the right of that row instead of a full field (⌘K or Ctrl+K still works everywhere). With the left bar closed the buttons stay in the same place, and Loom's name still opens it.
- The button for the left bar has a new, softer drawing.
- Loom's icon at the top left is now the final one: the woven disc in a thin ring. The name beside it is drawn with a broad pen, like the left bar's icons.
- What Posty sends ChatGPT now starts the same way each time, with the time, your day and the task at the end, so ChatGPT can reuse more of what it has already read.
- Posty looks in your Messenger rooms as well as your mail when you ask about work, without being told to. It also finds a room message when it doesn't have the exact words.
- Ask "what's waiting on me?" or "what needs my approval?" and Posty reads what people wrote to you in every room over the last two weeks (your one-to-one chats and the messages naming you) with your latest mail, so fewer things are left out.
- Posty remembers better. What you told it comes up when you ask in other words, not only when you say a name that's in the note. When you mention that something changed ("the call is on Monday now"), it saves that, even with no task or mail to update. And when it already knows the answer from memory, it's told to answer from that instead of searching again.
- Swap someone while a task is running ("ask Neha instead of Arun") and the task itself changes: the new person is asked, the others keep their answers, and whoever is out isn't written to or reminded again.
- A task finishes once its answers are in, even when a message Posty prepared was never sent.
- If someone is in a room Posty can't write in, it uses their mail address when it knows it, instead of asking you how to reach them.
- Posty's calls in one chat now go to the same place at ChatGPT, so more of what it has already read is reused. That uses less of your plan.
- An empty time box says "Type any time" when you click it, so it's clear you aren't held to the half hours in its list: 12:35, 1235 or 12:35pm all work.

**Fixed**
- A wake-up in a chat is one light line with a short title and when it starts, instead of a card with Posty's whole instruction to itself. Click it to see what it will do; Cancel is there and on right-click. Agents › Work, Routines and Today show the same short title, also for wake-ups you already have, and you can change the title on its page.
- Several separate things asked for one later time ("at 11 a report, a summary and some trivia") become a task with a step for each, so none is missed. Before, a time made it one wake-up without steps.
- Change a task and say start in one go ("Neha instead of Arun, then start") and the change is saved first. Before, it could be dropped while Posty said it was in, and the person you took out was still written to. If the change writes a message you haven't seen, the card waits for your Start.
- When what a task waits for arrives, it goes on, even if Posty had stopped to ask you to allow something meanwhile. Before, the mail sat there until you answered.
- A message you send just as Posty starts working in that chat by itself now waits its turn. Before, it was lost.
- Today says where a task really is, such as Waiting on you. Before, it said Done as soon as one run of it ended.
- A task from before today's update that stopped at the step for your OK now asks for it, with Confirm and Change. A step that says your name, such as "Wait for Dana's confirmation", counts as yours too.
- When the model's server fails for a moment, Posty tries again after a few seconds, up to three times. Before, the chat stopped with an error.
- Tell Posty that something moved, such as a call from Thursday to Monday, and it's told to note that before it asks you for more. Before, it could ask for the date and then forget the change.
- A task is one row on Routines, Today and Tasks, by its name. Before, each time Posty went back to it was a row of its own.
- When a task stops to ask you something, it says what. Before, it only said that it needed you.
- A task that was finished except for your OK no longer runs again and says it stopped with a step still open.
- When ChatGPT's limit is used up, a routine that's due waits in one chat and tries again less and less often, up to 15 minutes apart. Before, it tried every minute and left an empty chat each time, which filled the Agents page.
- Attach to right panel on Messenger opens the room beside the page. Before, it opened an empty space.
- A question sent while a file is still being read goes by itself as soon as it's done. Before, pressing Enter did nothing.
- A new chat's box is empty again after you send from it.
- Opening a chat at the moment its answer finishes shows the answer. Before, the chat could stay empty below your question.
- An agent that leads others now always passes its final result up. Before, a result given after its team reported back could stay in its own chat.
- A routine that comes due just as the app opens or closes now runs at the next start. Before, it could be skipped until its next time.
- A long task no longer loses a subagent's report that arrives just as its last step ends, which left the task waiting for good.
- A mail waiting for Send in a chat no longer shows its subject twice.
- A task Posty is doing waits for you after a ChatGPT error, such as a used-up limit. Before, it tried again at once, over and over, until its 50 runs for the day were gone.

## 2026-12-25

**New**
- Hand a task to Posty. Say what you want in a chat ("get the budget numbers from Ravi, Ana and Kim by Thursday") and it shows the whole task as one card: when it's done, who and what it needs, and its steps. Nothing starts or goes out before you press Start.
- Posty stays on a task until it's done. Answers by mail or in Messenger find their step by themselves, people who stay quiet get two reminders at most, and you're told when it needs you. What came due while the app was closed is done when you open it.
- Every task is yours, done by you or by Posty, and it can change hands midway: Do it for me, or I'll do it. Your tasks and reminders from before are as you left them.
- Messages Posty writes no longer hold up the chat. They wait where they were written and at the top right, to send, change or drop. Each task can prepare only, ask you, or send by itself; anyone new always comes back to you.
- Posty remembers what it finds. Where a file is, a fact about a project or a way that worked is kept and used from your next chat, without asking. The chat says what was noted, with Undo, and it's all on the Memory page.
- Before it starts on what you typed, Posty looks in its memory and your documents at the same time, so it needs fewer searches. It looks before it answers a question your mail can answer, and says so sooner when something isn't there.
- Night shift now learns from what Posty found in your chats too, not only from what you said, and tidies its notes every night.
- Messages is now called Messenger. Its rooms and links stay as they were.
- To do is now called Tasks. Everything in it, and its links, stay as they were, and you can still say "to-do" to Posty.
- Suggested tasks have a page of their own on Tasks, beside Day and Pinned, so they no longer bury your list. The ones with a past date are folded away, and the same ask from two mails is one line.
- The options button on Tasks and on Routines has Show completed: what's finished shows crossed out in the same list, wake-ups included. Every section on both pages folds when you click its name, and stays that way.
- Night shift is on Routines, under Built in. Open it to see what it learned each night, with Undo for each, and to choose how often it runs (Off, Daily, or every 2 to 7 days) and at what time.
- When something is wrong, an icon at the top right says how many problems there are, and lists them with Fix it.
- The left bar has icons of its own, drawn as if with a fountain pen, all in one ink. Rows are evenly spaced with icons and words in line, and the page you're on has a quiet grey mark and a solid icon. Point at Read by Posty or Kept private to see the arrow for their folders.

**Changed**
- One frame for the whole window: Loom's mark and name at the top left, the sidebar's button on the sidebar's edge and Back over the page. With the sidebar put away its button goes too: point at the left edge or at the name to slide it in, and click the name to keep it open. The pages are flat, and every page starts with the same header: its name, its views, then search, options and add as icons.
- On Read by Posty and Kept private, the page's name opens the full list of folders with their counts, in place of the row of tabs and its "more". Drag mail over the name to drop it on a folder.
- Mail lists have no lines between rows, and Today, Yesterday and Earlier are plain headings with space around them.
- The scrollbar starts under a page's header, and every section's arrow on Tasks and Routines stands in the same place before its name.
- The week on Tasks counts only what's left to do: up to three dots under a day, and a number when there are more.
- Times are picked from the app's own list, in the calendar's style, or typed any way you like: 11:20, 1120 or 3pm. Every date outside a task uses the same calendar as the task's.
- The letter's text on Today is a little smaller, and the numbers of its sources are always there to see.
- Today is a bigger row in the left bar and says how many need you.
- Today's letter has more room. Reply, Do and Decide stand in a column of their own, the signature is gone, and problems are no longer in it. Your day lists every to-do set for today, late ones first, and you can tick them there.
- A task opens in a window over the page, on Tasks and on Today. Close it with its button, Esc or a click beside it.
- Routines is one page instead of Day and All: every row shows when it runs on one line for the day, and how it last went.
- With Posty open, a mail you open takes the list's place, with a way back, so nothing is covered.
- Drafts is a list like your other mail, one line for each conversation.
- On To do, the days above the list say only their names (Mon, Tue, Wed), so none is cut off beside Posty. Point at one for its date.
- What's left of setup, and "Sort my mail" for a new mailbox, are now the first lines of Today's letter, each with a filled button, instead of boxes above it. Right-click a setup line for Later.

**Fixed**
- Reply and Draft reply open the draft you already have for that mail instead of starting another one, and Posty no longer piles up drafts for the same mail.
- No more gap before the full stop at the end of a line in the letter.
- A starred mail's star is filled in.
- A source's number in the letter stays with its sentence when you scroll.
- "More" in the left bar closes on a second click, and the arrow on Read by Posty and Kept private no longer lies over the count.
- The "Done, Undo" note sits under the header, so it no longer covers its buttons.
- On Tasks, two rows no longer stay lit after you close one.
- Windows: the Back button at the top left can be clicked again in the installed app.
- When an update reads files better, your older documents are read again by themselves in the background. Search keeps finding them meanwhile, and Today no longer shows a red "built with older settings" notice for documents.
- The search index line on Today opens Settings › Models, where the index is, instead of the Back office's first page.
- Rebuild on the Documents index no longer empties it first, so search by meaning keeps working while it's built again.

## 2026-12-24

**New**
- Today is a letter you can finish. Under the greeting it counts what needs you, then lists it: mail to answer, to-dos that are late or for today, and routines that stopped. Tick a line and a pen crosses it out, with Undo. On the right is what it asks for (Reply, Do, Decide or Read); Reply opens the mail with a draft started.
- Your day sits beside Posty's day: what's still to come, with the next one's time in red. "More" under a list opens the rest in place, with what's done in grey at the end.
- Through the day, for small things you repeat: tap a round mark and it fills a step. Drink water and Stretch are there to start with. The + adds your own, with an icon, how often, from when to when, and a reminder if you want one. Right-click to change or remove one; removed ones stay removed. The two to start with don't remind you unless you turn that on.
- A to-do and its line in the brief close together, whichever you tick, and Undo opens both. This now includes to-dos from a room and ones with a time.
- Tasks and Reminders are one page, To do. Two weeks sit on top with a mark for each to-do, then Today with what's late first, Suggested, Later and No date. Drop a to-do on a day to move it. Everything you had is there: a reminder is now a to-do with a time.
- Pin a room or a person: right-click their name on a to-do, or the room in Messages. A second tab, Pinned, then shows only the ones you pinned, each as a group. Nothing is grouped by itself.
- Add a to-do in one line. Your words stay as you typed them; When, Person or room, and Note are a click away. When has the day, a time, a repeat and an earlier reminder, such as an hour before.
- Open a to-do to see what was asked, in the asker's own words, and to change any part of it where it stands. Right-click it for Done, Move to, In progress, Do it for me and Remove, each with Undo where it can be taken back.
- Posty sets all of that in one go ("remind me an hour before, every Friday"), answers "what's left for plm-core?", and pins a room or person when you ask.
- Posty can look at scans and pictures in your mail and documents, not only ones you attach: a scanned contract, a signed last page inside a normal PDF, a photo, or a screenshot pasted in an email. It works on ChatGPT, Claude and Gemini, and Posty looks only when it opens the file for you. Details in pictures aren't masked. Search still can't find words inside them.
- Point at a source number in an answer to see the exact lines from the document, with the words marked. For a scan it names the page. Click it to open a PDF at that page.
- Documents is one clean list, newest first: each file's name, who or where it came from, its type and when. Rest on a line and its page appears in the empty margin beside it. A click opens the file in the same place, growing from that page, and Back takes you to the list as you left it.
- Search in Documents also finds a file by who sent it, and shows the line your words are on. In a PDF they're marked on the page.
- Scanned PDFs show their pages, though the words in them can't be searched yet.
- Folders in Documents can be renamed and removed; their files stay. Moving a file has Undo.
- The Routines page shows your day. A ruler has a mark for each run and one for now; under it are Needs you, Today, Later and Waiting. What already ran is behind "2 done". All, beside Day, lists everything by name with how it last went, and finds one as you type. On an empty page there are four routines to start from.
- Wake-ups from every chat are on that page too, at their time. A click opens the chat; right-click has Edit, Run now and Cancel, and Cancel can be undone. You can give one another time there, or ask Posty to.
- Posty can wait for one mail or one room message: "when Ravi mails the quote, compare it with last year's", "when someone answers in the PLM room, tell me". It carries on in the same chat when that comes, once. The wait never ends by itself; cancel it when you no longer need it. In a room where Posty is off, it says it can't wait there.
- Skip next time leaves out one run of a routine and keeps the rest. Posty can do it too: "skip tomorrow's news".
- To-dos say who asked, and in which room or email. Click the room to open it at the message that asked. If a name is wrong, open the to-do and correct Asked by.
- A to-do from a room has a link to what Posty prepared for it, such as Posty's notes.

**Changed**
- The envelope on Today is gone; the wax seal stays, at the top right.
- In Documents, everything a file or folder can do is on right-click, and you can drop files anywhere on the page. The Home folder is a link at the end of Folders. Tags are no longer on this page; the ones you have are kept.
- Right-click a routine for Edit, Run now, Skip next time, Pause and Remove, instead of a switch and a ⋯ menu.
- A routine's page is one short read: when it runs, what it does and its runs. The pencil turns those lines into fields where they stand. Older versions are in the right-click menu on its name.
- A reminder that has gone off stays in Today until you tick it. Ones that went off before this update count as done.
- Before an update changes your data, the app keeps a copy. If the update fails, the copy is put back by itself; if the disk is too full for a copy, the update waits and says so.

**Fixed**
- Accepting a suggested reminder in Approvals keeps how it repeats, such as every hour on weekdays. It lost its days and hours, or couldn't be accepted at all.
- In Approvals, closing a reminder that looks done ticks it instead of deleting it, and keeping it open doesn't make it ring again.
- A line in the brief says the new day when its to-do has a time and you move, snooze or remove it. A note on a to-do no longer replaces the line's words.
- Opening a mail no longer replaces its line in the brief with a plainer one.
- A line in the brief says "updated" only when something in it changed, and Undo always brings back the words it had.
- Undoing Done on a matter also brings back what it asked for, such as Reply.
- Posty says what it couldn't read, and why, instead of answering as if a file were empty: a password, damage, an iPhone photo (HEIC), or the rest of a long file. A file you attach shows it before you send.
- Posty reads PowerPoint tables, grouped text and notes, Word headers, and Excel formulas that have no saved result.
- A screenshot pasted from Outlook, or a small one attached to an email, is no longer hidden as a logo. This applies to new mail.
- Changing a routine's instructions on its page now changes what it does. It showed the new ones and ran the old ones.
- The first change to a routine can be put back; what it was before wasn't kept.
- A routine paused while a run was waiting to start no longer runs it anyway.
- After the computer wakes from sleep, routines notice within a minute that their time has passed.
- Turning a routine back on, or saving one, whose only time has passed is refused with a reason, instead of running at once.

## 2026-12-23

**New**
- Posty sees pictures, on ChatGPT, Claude and Gemini. Attach one with + in the chat (PNG, JPEG, WEBP, GIF, BMP or TIFF) and ask about it. It's shrunk and its hidden data, such as where a photo was taken, is removed before it goes. Details in a picture aren't masked. A model on the internal server says it can't see it.
- In the browser, Posty and the Computer agent can look at a screenshot when a page's text isn't enough, such as an icon with no name or a chart. Only the newest one is sent, and it isn't kept on disk unless you ask for it to be saved. Details in it aren't masked.

**Changed**
- Connecting another agent takes one step. Integrations has one ready under Uses NexusAI, "My agent", set to what Posty reads and your tasks: press Copy setup and paste it into the other agent. Until you do, it has no key and nothing can read through it. Click its name to rename it. Add makes one more the same way; the window with three steps is gone.
- The folders an agent may read open in a menu beside Read by Posty or Kept private, as they do in the sidebar, with a dash where only some are ticked.

**Fixed**
- Night shift reads your chats with Posty again. On its first night it passed over nearly all of them, because one email in your day had since been filed in Kept private. It goes over the last 30 days once more on its next run. A chat that opened such an email still stays out.
- Night shift learns how you like replies only from a reply you sent that came from Posty's draft. A draft you didn't use teaches nothing, and a short reply of your own no longer counts as an edit.
- Night shift tries again when it couldn't reword a suggestion, and keeps notes about someone called Christian.
- The morning brief also waits for Night shift when the app has been closed for days.
- Other agents: an email with nothing but a quote no longer shows the quoted mail in lists, which could be older than you share.
- Other agents find NexusAI after a quick restart.
- Suggestions from the first mail setup are no longer saved again, as a new version each, every time new mail comes in or the app starts.
- Posty no longer says it updated mail, tasks, reminders, folders, documents or routines when nothing was changed. It's told so, and can try again.
- First-run setup no longer says Posty always asks before sending. That depends on the permissions you choose.

## 2026-12-22

**New**
- When someone names you in a room (with that switch on for the room), Posty suggests a task or reminder for what they asked, then prepares the work and a reply you could send. The suggestion remembers who asked, the room and the message, and waits for you to keep it. A thank-you makes nothing.
- Tell Posty "do this at 2:30" or "check again on Friday", and it carries on in the same chat at that time, with everything said there. It can also set a wake-up for itself to finish what it promised. If the app was closed, it runs at the next start when it's less than a day late, and knows it's late. Each one shows in the chat with its time, what it's for, and Cancel, which you can undo. Scrolled past, they become one line above the box, such as "3 waiting". One missed by more than a day says so, with Run now.
- Night shift: Posty goes over your chats at 02:00, or when you next open the app, so you explain less. What you said about yourself, your people and your projects is used from the next chat on; guesses, and anything from a chat that read mail or files, wait as suggestions on the Memory page. Each note shows your words and opens the chat they're from. It never notes health, pay, family, beliefs, passwords or opinions about colleagues, and never changes what you wrote. The first run looks back 30 days. Turn it off in Settings › Privacy › Learning.
- Night shift also learns from changes you make to mail: change the folder, status or importance of three emails from one sender the same way, and it suggests how to treat them. The suggestion now comes overnight instead of on the third change, waits on the Memory page and names the changes behind it. It has its own switch in Settings › Privacy › Learning.
- Night shift notices work you ask for again and again: the same thing asked on three different days in a month, however you worded it, is suggested as a habit on the Memory page. It has its own switch, Work you ask for again and again.
- Night shift learns how you like replies: when you change Posty's drafts the same way in five replies, such as making them shorter or taking the greeting out, it suggests writing them like that. What you changed shows on the Feedback page. It has its own switch, Changes you make to drafts.
- Once a week Night shift tidies its own notes: it joins those that say the same thing, keeps the newer of two that disagree, and stops using what nothing has been behind for 90 days, or a suggestion left for 60. Notes you wrote, changed or answered are never touched, and any change can be undone from the note's versions. It has its own switch, Tidy its notes once a week.
- Pin, rename or delete a chat: ⋯ on its row in the chat list, or right-click on the Sessions page. Pinned chats stay on top. Delete asks once, stops the chat if it's working, and removes its messages and working files for good; tasks, memory and saved documents stay. It takes Archive's place. Agents' own chats don't have it.
- The top of a chat shows who you're talking to: Posty's face and name, or the agent's.
- When Posty makes a file, its answer links to it, and the link opens the file.
- Other agents on this computer can read your mail and tasks through NexusAI, if you connect them. Each gets its own key and reads only what you share: at first everything Posty reads, or the folders you choose, how far back, and attachment names if you allow them. Kept private, Sent, Archive, Drafts, Spam and Trash stay out unless you share them. Tasks say whether you accepted them or they're only suggested, and ones made from mail an agent can't read aren't shown. They can't send or change anything, sensitive details are masked, and every request is in a log. Connect one in Integrations: Add, then Agent that uses NexusAI, tick what it may read, and paste the setup into it (its key is shown once). It's then listed under Uses NexusAI, with a switch, its limits, what it asked for lately, and Remove. NexusAI has to be open. In the installed app, an update can mean connecting it again. They can search for the best match or for the newest.

**Changed**
- Plan mode can now suggest tasks and reminders. It still changes nothing else.
- The brief lists suggested tasks apart from your own, with who asked and where.
- Who you are and how you like things done now go into every chat first. Notes about a project or a person come when you mention them.
- Approval cards, Activity and the steps in a chat name things by title ("Read “Budget review”") instead of numbers.
- Documents › Home › scratch lists only the chats that have files.
- Started with `make`, NexusAI now opens only on this computer. Before, others on the same network could open it without signing in. The desktop app already worked this way.

**Fixed**
- Your brief: when several mornings' briefs couldn't start (mail still coming in, no model), only the latest is written, not all of them.
- Messages: Posty no longer starts on its own reply when the messenger hands it back.
- Messages: connecting a messenger no longer starts Posty or sends notifications for its old messages. After that, only messages from the last day do: a night away is caught up in the morning, with one run for all the mentions in a room.
- Messages: an ask that was waiting when the app closed, or when the model wasn't available, now runs afterwards instead of being lost.

## 2026-12-18

**New**
- Matrix rooms in Messages: room pictures by kind, read-only rooms, a person's card on their avatar, and Call Posty. Posty can send into a room with a "Via Posty" line, answers only its own person, and a send nobody confirms fails after 5 minutes with Retry.
- Settings › Messenger: room defaults, sending and the Via line in one sheet with a live preview. Rooms keep only what you changed for them.

**Fixed**
- "Background handlers: N failed" in the island and at the top of the brief now goes away once the handler works again, instead of staying for good.

## 2026-12-15

**Fixed**
- Scrolling a long mail list no longer stops with "This section hit a problem". It happened when some rows were a pixel or two taller than the rest, as emoji can make them on Linux.

## 2026-12-14

**Changed**
- Every page has the same header row: its name and tabs on the left, search and actions on the right, lined up with the sidebar's Search box. Every button, field, tab and menu on a row is the same height (32px; 28 Compact, 36 Spacious).
- Memory's filters (kind, agent, person, source, expiring) open from one Filter button beside its search.
- Mail lists show the subject first and the sender under it, two lines a mail, under Today, Yesterday and Earlier headings. The preview line shows only in search results. "New message" is now "Compose".
- Sessions: search sits in the header; Today and Earlier show their counts, and each chat has a marker (black when it has an answer you haven't read). The agents' own chats moved to a tab on the Agents page, and messenger rooms stay on Messages.
- Today's brief no longer repeats the next reminder, and a short brief ends a third of the way up the page instead of right under its last line.
- Matters: the list starts at the top, beside a wider matter. Each matter shows its title (two lines at most) and one line about it, with the rest under ⋯. Everything Posty suggests is in one "Suggested" block at the top, each with its own Keep and ✕ (Draft on the reply), with Keep all and Dismiss all at its foot. "What happened" runs on one line: who wrote and how their email begins (click it to open), conversations Posty linked with why, a ring for others, a dot for you and a diamond for Posty. Dismiss, Done and Reopen sit at the left of the bar, clear of the Ask Posty button.
- Text and spacing follow the sizes of everyday work apps: 13px for most text and controls, 18px page titles, and fixed line heights, so pages feel tighter. Small/Compact and Large/Spacious are one step either side, and every size is a whole pixel, so text stays sharp on any screen.
- An agent's Prompt tab opens on the prompt every run gets; pick an email to see the whole prompt as sent for it. The prompt reads as formatted text (or as written, with the code icon), and a short outline beside it jumps to each part. Try it and the Memory tab are gone from agent pages.
- The left sidebar's text is smaller (12px) with tighter rows, so more fits without scrolling.
- Today's brief no longer shows "What it was fed", and the box for telling Posty what to change has no example text.
- Agents judge work mail the way you would at work: tool alerts, company-wide mail and records are noise unless they name you or ask you by a date, and "high" is kept for what needs you today or tomorrow. Posty knows this too.
- Agent prompts read cleaner: each agent is told plainly what it does, in one voice; the Mail agent and Brief writer no longer list your routines as their teammates; the chat-only rules are their own part ("Talking with the person"), which the Mail agent doesn't get; and Brief writer sees its last brief with the emails it cited, not bare numbers.

**Fixed**
- Windows app: Back in the title bar is clickable again, and Back (Alt+Left, the mouse's back button) never returns to the startup screen. Search and other popups open below the title bar instead of under it, and the app's name shows once.
- Settings: "About and updates" is now "Updates": the installed version and the update controls, nothing else. The Sort step's time estimate comes from your own mail count.
- Agent pages no longer hang on a big mailbox, and the Mail agent reads each email much faster: counting how you answered a sender took up to 35 seconds per email.
- PLM and Swarm now come as default folders: mail whose subject starts with `[PLM]` or `[Swarm]` goes there, kept from the AI. The Sort step sorts the rest as before.
- Default folders set in the config (like `[PLM]` and `[Swarm]`) now always win: a subject starting with `[PLM]` goes to PLM, kept from the AI, whoever sent it, even from a sender you sorted elsewhere. A default folder added to the config later reaches Homes that already exist, and one with the name of a folder you have (in any case) uses that folder instead of making a second.
- Writing to an agent (like "@stark what are you doing?") while Posty was still handing work over no longer breaks the chat with "No tool output found for function call". A chat already broken this way works again on its next message.

**Planned**
- Team rooms: each agent team as a group chat with its lead as admin, so you can read the team's work as @ messages. Written up for later in docs/TEAM_ROOMS_PLAN.md (IL-41 to IL-45).

## 2026-12-13

**Changed**
- Agents is in the sidebar under Posty, after Sessions and Memory, and no longer in Back office. The chart reads left to right (you, Posty, its agents) with full names; what starts an agent shows when you point at it. While an agent works, the path from you to it flows in coral and Agents in the sidebar shows a dot.
- Click an agent and its whole prompt opens beside the chart, top to bottom, each part with its size in tokens; the list beside it jumps to a part, and parts that are off fold under one line. Starred and Marked important no longer show the same wrong number.
- Agents are no longer held back by counters. Gone: the 4,000-character report limit, steps per run, messages per run and per hour, tasks per run, open tasks at once, hand-on levels, back-and-forth and refusal counts, and per-task budgets. What stays: 50M tokens a day for all agents and 10M a day for each agent's background work, and a loop check: the same call with the same answer three times pauses the run and asks whoever gave the work, or you.
- Agents on one task share one folder, so a lead opens the file a member saved by the same path. A long tool answer or report is kept whole in a file there instead of being cut; the agent reads it page by page.
- A chat past 200,000 tokens has its older turns summarized for the model, so a long chat stays fast and cheap; you still see all of it. Up to 8 chats and 8 subagents now run at once, and a shell command may run for 10 minutes.
- The Agents chart has more room: straight links with rounded corners, boxes without outlines until they work, a task count inside the box (hover for the task), each team in its own named lane, and agents not on the team set apart. A line at the top says how many are working or need you.
- Each agent's task gets 5,000,000 tokens unless you change it in Agents › How they think, and an agent can no longer give a task less. Before, Posty gave tasks 12,000 tokens and they were refused before starting.
- Open tasks on the Agents chart are a small count on the agent's corner; hover it to see the task. "Waiting on you" takes the agent's second line instead of overlapping it.
- An open agent on the Agents page now takes half the width, and the chart starts a step smaller. Try it sits next to the sample email it runs on.
- Scroll or pinch over the Agents chart to zoom around the pointer; Fit shows the whole team again.
- Ask Posty for a team and its lead can really give the others tasks. Posty gives the team's work to the lead, the members sit beside the lead on the chart, and a lead reaches only its own team, never your Mail or Computer agents. Before, the lead was refused every task it gave.
- Memory and Back office fill the window too: a slim header row instead of a big title, and the table or section uses the whole width and height. Memory's filters stay put while the table scrolls, and an open row's details sit beside it.
- Agents fills the window: its name and tabs share one row, the chart uses the whole height, and an open agent takes the wider side with its prompt as one bar of parts and their sizes. Routines fold into the Routines agent's box until you open it.
- Routines you made sit beside the Routines agent on the Agents chart, and agents Posty made sit under Posty.
- Ask Posty for a new agent and it makes a real one: a plugin with the agent in it, on the team at once with its @handle. Before, it made only a skill and said you could @ it, which you couldn't.
- The chat steps aside on Agents and Back office, so the chart and prompts get the room; the Chat button brings it back.
- Back office › Feedback shows only "No feedback yet" until there is some, then one search and only the filters that have a choice.
- Posty gives side-by-side work and "start subagents" to copies of itself; Mail, Brief, Routines and Computer get only their own kind of work. It passes a file's path instead of retelling it, and checks a report by its evidence instead of doing the job again.
- Tool mail (PLM, Swarm, Gerrit, Jira, CI), automated mail (no-reply, alerts, bank and payment notices, receipts), newsletters, lists and spam are noise by default: never Priority and kept out of the brief, unless they name you or your team, are assigned to you, ask something of you by a date, answer your own thread, or your instructions say to keep them.
- Back office › Agents is now a chart: you on top, Posty under you, and the agents Posty hands work to below, each with what starts it, whether it's running or needs you, and any open task on its line. Click an agent to see who can call it and open its page beside the chart; drag and zoom to move around. Tasks (each with its messages) and How they think (conversation memory, budgets) are tabs beside it. The old team cards, map, runs and agent channel tabs are gone; Skills is in Integrations.
- Each agent has its own page (Open full page from the chart): Parts shows everything it's sent, in order, on an email you pick, and the role and know-how can be changed there, with every version and Built-in to go back. Runs lists its runs; each shows what it decided, the memory it had, what it changed with Undo, and the prompt it was sent. Settings has its name, face and what it does, and for the Mail agent when it runs. Try it runs the Mail agent on the chosen email without saving anything.
- Search by meaning moved from Back office to Settings › Models.
- "What it was fed" opens the run behind something: from an email's Details, under the morning brief, on a chat answer (on hover), on a Feedback row and on an Activity row. It shows what the agent decided and why, the memory it had, what it changed with Undo, and the prompt.
- The Memory page is just the table now. How far the Mail agent has learned from past mail is on its page, under Settings; what it's told is under Parts.
- Back office › Feedback lists everything you did that the agents learn from: corrections, brief reactions, replies and answers, with tabs, a search and filters, and what each led to in Memory. A changed importance, status or folder can be undone there; the AI's choice comes back and nothing is learned from it.
- Memory is now one table: every instruction and fact, with tabs for Active, Suggested and Stopped, a search and filters (kind, agent, who it's about, source, expiring soon). Open a row to edit it beside the list and see its evidence and every earlier version. Back office › Your agents is gone; "See all" in chat opens Memory for that agent.
- Each agent is given only the memory that fits the email or message in hand: your instructions for it first (someone's own before the agent's, before everyone's), then the facts that match by word or meaning, with a line saying what matched. An agent can look up more when something seems familiar.
- A rule about someone ("mail from Meera is always high") now applies to the whole conversation, even after you've replied, and also when you said it before connecting your mail.
- Mail waiting on your reply is marked "reply owed" until you reply.
- Once a day, after the morning brief, Posty may end a reply with one short question about a guess it isn't sure of. Answer in your own words and it's kept, changed or dropped; something you say no to isn't asked again.
- The Mail agent no longer gets your corrections for every sender, your top contacts, or "addressed to you alone" and "names you" labels: measured, they changed nothing. Each is a switch in its agent file and can come back. Tool and list mail (PLM, Swarm, Jira, CI, newsletters) is judged by one shared note the Mail agent and the brief both read.

## 2026-12-12

**Changed**
- Corners are a little rounder (12 and 16 pixels), and the small and large text sizes are whole pixels (12 and 16), so text stays sharp on Windows at 100% scaling.
- Quick ask's box shows a darker edge while you're typing in it.
- The Mail agent can put an email in Priority itself, apart from how important it is, when your instructions ask for it or it needs you soon. It no longer keeps notes about you from each email on its own; that comes back as suggestions you confirm.
- What the agents know about you is one memory: each instruction or fact is a row saying who it's for, where it came from, with every earlier version. What you say in chat ("from now on…", "remember…", `/remember`) is saved at once; what an agent only noticed is a suggestion until you confirm it, and suggestions no longer wait in Approvals. Earlier instructions, notes and memory files aren't carried over: reset NexusAI (Settings › Reset) to start clean.
- The brief's thumbs up and down are gone. What you write under it (Tell … what to change) is saved at once as an instruction for the brief, and the next one follows it. A line's menu says Not useful for me instead of Dismiss.
- What you do (re-mark an email, move it, reply, dismiss a matter, rate an answer, answer a suggestion) is kept in one record the agents can read. Opening or reading mail records nothing.

## 2026-12-11

**New**
- A folder's filter has a Tags list: the [tags] in its subjects, such as [PLM] or [Jenkins], with how many conversations each has. Tick several to see mail with any of them; ticket numbers don't split a tag, so [PLM-1104] counts as PLM. Typing `tag:PLM` in search works too.

**Fixed**
- A folder's filter button shows a funnel, not a magnifier: it narrows the list, it doesn't search everywhere.
- The filter's chips sit on their own line under its field, all one size, so nothing is squeezed or overlaps in a narrow list.
- Mark all as read shows a double tick, so it reads as an action, not a ticked setting.
- Tick boxes in menus (What Priority shows) are square, since you can tick several.
- Switches look clearly off when off: a light track instead of a dark one.
- New folder's Name step says Name once: the field shows "Folder name" inside it.
- A menu's side menu, such as What Priority shows, opens just beside it instead of over its edge.
- Read by Posty's and Kept private's menus look the same: no heading, New folder and Manage folders on top, a line, then the folders. They no longer open beside a right-click menu.
- Menu items read New folder and Manage folders, without the trailing dots.
- New folder and Manage folders sit at the top of Read by Posty's and Kept private's menus, so a long folder list no longer hides them.
- New folder › Inside opens folded on the group you came from, with your pick in view and clearly marked; the other group is one line you can unfold.
- Fields in step dialogs (New folder, Hide from AI) no longer have their edges cut off.
- The mail list no longer turns into an error after a long scroll. A refresh that fails while mail syncs keeps your mail on screen; older mail that fails to load tries again by itself, then says "Couldn't load these" with Try again.
- Notifications from before today can be muted too: Mute this sender mutes whoever last wrote in that conversation.
- A link to one part of Settings, such as "Reached the AI because it named you", opens with that part at the top, even when it's the last one on the page.
- Settings › You starts with your name even when you haven't sent any mail from NexusAI yet: it uses the name people write beside your address, so replies that name you reach Posty from day one.

**Changed**
- Hide from AI is three short steps: Mail › Folder › Name. Tick the subject's tags (all of them must match, so [PLM] and [ECO] leave [Reminder] mail alone) and senders (any of them), choose Kept private itself, one of its folders or a new one, and see how many move now. A rule keeps doing it, and one Undo puts it all back. Let the AI read on hidden mail is the same dialog the other way.
- New folder is the same three steps: Mail › Inside › Name. It opens on the group or folder you started from, and stays one size from step to step.
- An open email files through one place: its folder chips and Add to folder. The separate Category menu is gone; remove a folder with its ×.
- New installs read in the Bookish fonts (Newsreader headings, Inter text) instead of Instrument. A font you already picked stays.
- The bell's panel no longer starts with "Since you last looked". The bell lights only for notifications, not for mail that came in.
- The bell counts only what needs you: urgent mail, Posty asking, mentions, reminders, overdue items and problems. Agent progress, rule matches and usage notes still show in the list, under Earlier.
- Notifications are grouped by kind with plain names, instead of a filter. Pointing at one shows Mark read.
- Mark all read and Clear all are icons, so the panel's header fits on one line. Clear all closes the panel so its Undo is in reach.
- Settings opens on You.
- Pop-ups come only for what needs you, plus a finished chat while you're in another app. Quiet hours hold back everything but urgent mail.
- Point at a notification and choose Mute to stop notifications from that sender. Undo lets them through again.
- The kinds under Settings › Notifications turn off the pop-up as well as the sound.
- A connected mail account has a Test button, and each signed-in model can send a test message from its ⋯ menu.
- This computer shows how much space NexusAI uses.
- Test on a connected mail account answers in seconds: it no longer counts every folder on the server.
- Mute on a notification has its own bell icon, and the kinds in Settings say they cover sound and pop-up.

**Fixed**
- A link to one part of Settings, such as Notifications, lands on it even while the parts above are still loading.

## 2026-12-10

**Fixed**
- Undo after moving a conversation to a folder puts it back exactly as it was, and Posty no longer learns from the move you took back.
- On a narrow window, Settings and Help list their sections above the page instead of squeezing it, and the activity bubble no longer covers Back.
- A Home made before 9 December asked for its recovery key on start. Its key is now found where it was kept and the Home opens as before.

**Moving, syncing, going back and the chat**
- Drag conversations onto a folder's tab to move them, or onto Archive or Trash in the sidebar (More opens as you drag over it). Ticked rows go together, and Undo puts them back.
- A small dot beside the list's title says whether mail is up to date; point at it for when it last checked or how far a sync has got. If sync can't go on, it says why at once, with Fix.
- Back returns to the list exactly where you were. In the desktop app ⌘[ and ⌘] (Ctrl+[ and Ctrl+] on Windows) go back and forward.
- On mail and search the chat now slides over the reading side, so there are never more than three columns.

**Folders**
- Right-click a folder for "Move to Kept private" or "Move to Read by Posty": it moves to the other side in one step, with its own folders, senders and mail, and Undo puts it back.

**Search**
- ⌘K with nothing typed shows your recent searches; point at one and click × to remove it, or Clear for all. They're kept only on this computer.
- A Try line under them adds a search word with one click: from:, has:attachment, is:unread, is:starred.
- When nothing matches, it says what found nothing and offers a looser search in one click: without the filters, just the words, or the other tab.

**Writing**
- A reply quotes the message you're answering, folded under "On …, … wrote:" so it stays out of the way; click to see it.
- Drop a file anywhere on the mail you're writing to attach it.
- Mail you're writing saves itself a moment after you stop typing, and "Saved 10:42" shows when you point at it. The Save draft button is gone.
- If sending fails, the mail stays in Drafts and says why, with Try again.
- Too many files for one mail is said when you press Send, before it fails (a new line under Settings → send checks).
- Posty's pen beside Send: Improve, Shorter, Friendlier, or say how. Posty's version shows first; Use it or Keep mine.

**Reading a conversation**
- Up and down buttons at the top go to the previous or next conversation in the list without going back to it; k and j do the same.
- Click an attachment to read it in a viewer over the conversation: Word, Excel, PowerPoint, PDF, HTML, text and pictures. ← and → go through the message's other files, and Download is in its corner. Cmd- or Ctrl-click still saves it.
- Pointing at a sender's name shows their address.
- New in the header: Move to a folder, and ⋯ More with "Always put mail from this sender in this folder" (their mail now and to come, one rule), Keep from Posty and Ask Posty.
- Status, importance and folder wait until you point at the header, so a conversation opens clean.

**A calmer mail list that does more**
- Rows show the sender's name, also when filtering and in search, where they showed the address before.
- A row at rest is its name, subject, first line and date. Point at it and its tick box, Archive, Delete and Mark read appear, with its folder and whether Posty reads it.
- Tick rows to act on several at once: the header becomes a bar with Archive, Delete, Read, Star, Move to… and Select all. Shift-click ticks every row in between.
- Select all in the bar takes the whole folder, not only the rows loaded so far, and while rows are ticked the reading side says how many.
- Every archive and delete from the list offers Undo for a few seconds, and Undo puts it back in its folder.
- Keys in the list: j and k to move, Enter to open, e to archive, # to delete, s to star, u for read or unread, x to tick. Press ? to see them all.
- The filter behind the search icon gains Unread, Starred and Attachments, which work with or without words.
- The right-click menu shows each action's key and gains Move to….

**Folders as tabs above your mail**
- Open Read by Posty or Kept private and its folders now sit as tabs above the list, with how many are unread. As many as fit are shown; the rest are under "N more", along with Manage folders.
- Pick a folder that has folders inside it and they appear as a second, smaller row of tabs. The folder you're in always stays in view.
- The "Filter this folder" box now waits behind the search icon in the list's header, so the list starts clean. Esc closes it.
- Pointing at Read by Posty or Kept private in the sidebar now also says what that group means, above its folders.

**A cleaner Profile page**
- Settings › You is now one Profile page. Your card at the top shows your name, role, addresses and work ids; click it to change them.
- Below it, short rows in three groups: Writing for you (tone, with a sample line, and your signature), Mail that means you (other names you're called, and look-alike names that aren't you) and What matters most (important people and about your work).
- Edit shows only when you hover a row; click the row to change it. Everything saves as you go, with no Save button.
- People now get a picture: their initials on a soft colour picked from their name, the same every time. Yours shows on your card and the account button.
- Adding several important people or names quickly no longer loses one of them.

**A failed model download shows the other ways in**
- When downloading the search-by-meaning model fails while you watch, the section with a company mirror and "Use files you already have" now opens by itself. Before, it opened only after leaving the page and coming back.

**Rows open from anywhere on them**
- Clicking anywhere on a file or list row now opens it. Before, a click in the gap beside the name or on the date did nothing, which happened most often with the chat open.

**One home for folders**
- A new Folders page (Manage folders…) lists every folder in two panels, Read by Posty and Kept private, each with how it fills and its count. Click a folder to open its mail; hover for Edit; right-click for its menu. Find narrows the list.
- Its Senders half is the old Sort senders page: who goes where.
- Every folder menu ends the same way: New folder…, Manage folders…. "Sort senders…" is gone from the menus; Settings › Mail now just links to the Folders page.
- New folder: View opens the matching mail inside the dialog instead of a floating list, and the dialog no longer jumps. After Create, a notice offers Open and the new folder is marked new.
- The "to move" count in the folder dialog now counts only what saving really moves. Mail that Kept private holds by another rule stays there, and View lists it under "Won't move" (before, the dialog said it would move and nothing did).
- The Folders page says "Rule" for a folder filled by any rule, such as one from sorting senders; before, only the folder's own rule counted and the rest read "By hand". The "to move" count also includes mail another rule of the same folder moves.
- Saving a folder now reports only the conversations it really moved, not ones already in that folder. Typing a folder's name no longer re-counts the whole mailbox at every key; the count waits until you pause, as it does for rule lines.
- Typing a rule before a folder name shows only how many conversations match; "to move" appears once there's a folder to move into.

## 2026-12-09

**A simpler New folder**
- New folder puts Name and Inside side by side; the name's border says Available or Exists.
- Filed by Rule or Posty. A rule line takes several values (any one matches), "+ And" adds a line, "+ Unless" keeps mail out. Room for three lines is kept, so the dialog doesn't jump.
- It shows how many conversations match and how many it would move, and in Kept private how many name you. View lists them.
- Rule lines start with the subject; subject rules win over sender rules when both match.
- Menus are shorter: Show in Priority is in Edit folder, and "Organize by sender…" is now "Sort senders…".

**Folders show their mail, and rules move it**
- A folder in Kept private now lists its mail. Before, it showed a count and an empty page.
- Saving a rule that files mail, in Settings or by Posty, moves the mail already here that it matches, not only new mail.
- A rule that names a new folder makes a real folder, on its side (Kept private when the AI skips it). Folder names stay unique whatever their case: a rule or move to "plm" uses PLM.
- Merging folders into a new name keeps kept mail kept, and the merged folders' rules go with it. Changing a folder's sender or subject moves its mail too. "File older mail here" no longer cuts a rule of several lines down to one.
- Hidden mail reaches the AI when a reply or forward names you in its own words, whoever sent it. A first email never does, and a "mentioned you" subject alone no longer counts.

**Sign out of any model, and a new chat keeps your last pick**
- The old Customize sidebar editor is gone (its button was removed on 5 December), so the sidebar shows its standard order. Hiding folders from the folder menu and the Sort page works as before.
- ChatGPT, Claude and Gemini each have Sign out under ⋯ on their row in Settings › Models. Signing out of Claude also signs out Claude Code on this computer.
- A new chat starts on the model and thinking level you last picked in any chat. The Default in Settings only counts until you pick one.

**Gemini goes straight to Google, without Gemini CLI**
- Gemini no longer needs Gemini CLI installed: sign in on its row, paste the code Google shows, and it's ready. Its row just says Signed in or Not signed in.
- Its models show as 3.8 Flash and 3.1 Pro Preview. A default or agent set to Gemini before keeps it.
- How to set it up, and what goes in `.env`: docs/GEMINI.md.

**A tidier Models page**
- Each provider shows its full status on a second line, with one button; Disconnect, Check again and How to set it up are under ⋯.
- A Default card holds the default model and its Thinking level, and a Send a test message button. Agents are a short list, each Default unless you pick another.

**Pick how much the model thinks, right in the chat**
- The model picker under the message box lists the models of every provider you're signed in to, one group each, and has a Thinking row (Minimal, Low, Medium, High for Gemini). Each chat keeps its own model and thinking level, also after a restart. Models that don't take a level don't show the row.
- Gemini offers two models: Gemini 3.8 Flash (the default) and Gemini 3.1 Pro Preview. `NEXUSAI_GEMINI_MODELS` in `.env` can list others, the first one the default.
- Thinking starts at Medium everywhere. Each model offers the levels its maker supports: Gemini 3.8 Flash Minimal to High, Gemini 3.1 Pro Low to High, ChatGPT and Claude Low to High. A level a model doesn't take becomes the nearest one it does.
- `NEXUSAI_GEMINI_EFFORT` in `.env` changes Gemini's starting level.
- Sign-ins and keys are kept only in `secrets.json` in the app's data folder, never the system keyring, which could make the app hang. Anything that was only in the keyring needs signing in again.

**Gemini without Gemini CLI**
- Put `NEXUSAI_GEMINI_MODE=api` in `.env` (with `NEXUSAI_GEMINI_CLIENT_ID` and `NEXUSAI_GEMINI_CLIENT_SECRET`, Gemini CLI's sign-in app, see `.env.example`) and Gemini goes straight to Google's service instead of through Gemini CLI. Nothing has to start for each message, so it's faster, most of all on Windows.
- Sign in on Gemini's row in Settings › Models: open Google's page, sign in with your company account, and paste the code it shows. No terminal.
- The row shows your plan, your project, how much of each model's allowance is left, and how much of the context window the last message used.
- Thinking, usage, tools and effort work as before. When something goes wrong you see Google's own words, such as a used-up quota (it waits and tries again), a missing licence or project, or an account Google wants you to verify, with its link.
- `NEXUSAI_GEMINI_PROJECT` can now go in `.env` too, for Gemini CLI as well.
- If your company's setup asks for it, `NEXUSAI_GEMINI_USER_AGENT` in `.env` sets what these calls name themselves as (for example as Gemini CLI). Without it they say NexusAI.

**Gemini uses NexusAI's tools properly**
- Gemini through Gemini CLI now calls NexusAI's tools directly, so it no longer tries tools of its own that it can't find, or writes tool calls as text.
- Its thinking shows in the chat as it thinks, and an agent's effort (low to high) sets how much it thinks.
- The models listed for Gemini are the ones Gemini CLI offers your account, not a fixed list.
- Replies start faster: Gemini CLI stays running instead of starting again for every step.
- When something goes wrong, you see what Gemini actually said, not "stopped (code 1)".

## 2026-12-08

**Messages has its own page**
- A Messages row in the sidebar, under Documents, shows your messenger rooms with how many are unread.
- The page lists the rooms on the left (All, Unread or Mentions, and a search) and shows the room you pick on the right, in the same chat as everywhere else.
- It fits the space it has: with less room the list folds to the rooms' initials, and on a narrow window you see one at a time with a back arrow.
- A link to a room, from a notification or the Sessions page, now opens it here.
- Right-click a room to pin it, mark it read, set its AI level, or move it to the side panel.

**Chats are easier to read**
- Your messages are in the accent colour and other people's are on white cards, so who said what stands out.
- Each person's name keeps its own colour, @names are highlighted, and a message that names you has a red edge.

## 2026-12-07

**Sending works like every other tool**
- Sending email and messenger replies can now be set to Allow, Ask or Off, like any other tool. It asks by default; with YOLO on, it sends without asking.

**The chat's model list follows the provider you picked**
- The model box under a chat now lists the models of the default provider in Settings › Models, such as Gemini's or Claude's, instead of always your company's.

**Claude and Gemini answer as they write, in one session per chat**
- Answers from Claude Code and Gemini CLI now appear as they're written, instead of all at once at the end.
- Each NexusAI chat is one Claude Code or Gemini CLI session. Later messages resume it and send only what's new, so replies start sooner.

**Claude and Gemini show beside your company's model server**
- When your company sets the model server for everyone, Settings › Models now lists it as one row, "Set up by your company", next to ChatGPT, Claude and Gemini. Before, every other model was hidden.
- Any of them can be the default, or the model for one agent; the company's server stays as it was set.

**AI off in a room means the AI doesn't act by itself**
- With a room's AI set to Off, your own @posty in that room still gets an answer, and Posty can read the room when you ask, in its chat or any other.
- Off now only stops what runs by itself: routines and the Mail agent can't read the room, and nobody naming you there gets anything prepared.

**Fixes from a review**
- When Posty is busy in a room and you @mention it again, your ask now runs as a room ask once Posty is free: it goes to the agent you named and reads the room up to your message. Before, it went as plain text, and the room's record kept saying "queued". If AI was switched off in the room meanwhile, it doesn't run, and the record says why.
- Back is off again once you've gone back to the first screen of the window, and ⌘[ there no longer leaves the app.
- The put-away sidebar no longer slides in after the pointer has already moved away from the left edge.

## 2026-12-06

**A cleaner Sessions page and clearer edges**
- Sessions is a heading and one short list: each chat is one line, what you asked and when, with no lines between rows. Search and New session are two icons at the top.
- Agents' chats and Messages are two folded groups at the top. A chat's subagents open under it from "3 subagents ›" on its row.
- The sidebar and top bar are a shade darker than the page, with a fine line where they meet, so the sidebar, page and chat no longer run together.
- The island ends with today's model use and a Details link, in place of the link to Background work.

**Lighter, easier to get around**
- The page background is a lighter linen.
- A Back arrow at the top left of every screen goes back to where you were (also ⌘[).
- "Finish setting up" sits right under the greeting on Today, above the brief.
- Clicking the island always opens its list. What needs you (such as a mail problem) is its first row, with everything running below, instead of the click jumping straight to one item.

**Budgets you set once**
- Back office › How Posty thinks › Budgets holds your usual budgets: for a task, a long-running task in all, and per day (empty for no daily cap). Work gets them when Posty doesn't name one.
- Raise them there and every long task waiting for its budget carries on at once. Pressing Resume on one does the same. Tasks you paused stay paused.
- When Resume or Pause can't go ahead, the island says why.

**Rooms read like a chat**
- Other people's messages sit on the left in the same bubble as yours, with their name above when it changes; the same Copy and Ask Posty under each.
- A room's row says what it's about in words (Names you, Names your team, Everyone) until you write there again, pulses while Posty works in it, and marks a new answer from Posty.

**Budgets you can actually set**
- A budget too small for even one run (under 50,000 tokens for a long task, 20,000 for other work or a day) is refused with the reason, instead of the task stopping on its first step.
- Ask Posty to raise a task's budget ("give task 8 300k") and it shows you an approval card; the task carries on once you approve. Only you can raise a budget.

**An agent you write to answers as itself**
- `@computer who are you` now gets the Computer agent's own answer, not "I'm Posty".

**A messenger room is a chat**
- Clicking a room under Messages on the Sessions page opens it in the chat, titled after the room. Your messages are on the right, everyone else's on the left with their names, with replies, edits, deletes and files as in a messenger, and a "New" line where you stopped reading.
- Posty's answers sit among the room's messages, marked as seen only in NexusAI. What you type there goes to Posty, never into the room.
- Hover any message and ask Posty about it: it's quoted in the box for you.
- The room's AI level is at the top of its chat. The separate room page is gone; links to a room open its chat.
- A deleted message no longer counts as something new to read.

**More fixes, found by trying to break tasks and messages**
- Subagents of a long task no longer get stopped before they start. This happened when the long task paused to wait for them.
- A long task can't report until everything it handed out is checked, and a report that comes in late no longer reopens it or marks it blocked.
- Reports that arrive while a long task is paused are picked up when it resumes, and your chat isn't told it's blocked meanwhile.
- Subagents can't pause, resume or stop tasks. That's for whoever gave the work, and for you.
- Giving out many tasks at once with a few over the limit no longer ends the run as "stuck". The agent sees what was given and why the rest wasn't.
- In a chat with your Posty bot, Posty no longer answers its own replies when they come back from the messenger.
- An older edit that arrives late no longer replaces a newer one.
- A deleted message that named you no longer leaves a marker on the room.
- A messages file with one bad batch stores none of it, so sending the fixed file again doesn't repeat anything.
- Pausing or continuing a task just as its run ends is no longer overwritten by "blocked".
- Asks that wait while Posty is busy in a room go to the agent each one names. Before, they all went to the first one's agent.
- An edit that takes your name out of a message takes the room's mention marker away too.
- An agent that uses a task number that doesn't exist is told so as a failure, with where to find the right number.

**Fixes to tasks, budgets and messages**
- When you pause a task, it stays paused until you resume it. Running out of today's budget no longer turns your pause into one that lifts by itself the next day, and Posty can't resume a task you paused.
- A long task is told when its budget is nearly used, so it saves what it found and what's next before it stops. When the budget is back (a new day, or you raise it), it's told it can carry on. This note now comes from NexusAI, not in your name.
- Time a task spends waiting for its budget no longer counts against its subagents' due time, so they carry on afterwards instead of failing.
- Every token a task spends counts towards its budget and its total, including runs that were lost and started again.
- Typing in a room's chat now makes tools ask first, because the room's messages are other people's words.
- A messenger plugin can't take over another messenger's settings. Turning a plugin off or removing it stops its messages coming in, and its source shows up as soon as it's installed.
- Posty no longer offers to send into a room you set to be answered in NexusAI.
- Searching messages for only spaces no longer gives an error.

**Posty can split work into subagents**
- Ask Posty for something with parts that can run side by side ("4 in parallel") and it gives each part to a subagent: another run of Posty in a chat of its own, with its own context. Up to 4 run at once, in a pool of their own, so your chats and the Mail agent are never held up. Each reports back, Posty checks it, and you get one answer.
- On the Sessions page, subagents' chats fold under the chat that started them.

**Long-running tasks**
- A job that takes hours or days becomes a long-running task. It keeps a plan (a checklist) and a checkpoint (what's done and what's next), and every time it wakes it starts fresh from those rather than from the whole chat, so it stays sharp on a small model and survives a restart.
- Pause, Resume, Continue with a note, and Stop are on the task in Back office › Team › Tasks and on its row in the activity island; you can also just tell Posty ("pause the research", "continue it, focus on eviction").
- Budgets are in tokens and cover the task's subagents too. With a daily budget it waits once that's used, tells you once, and carries on by itself the next day. The task shows what it used today and in all.

**An @agent stays with you**
- Start a message with `@computer` (or any agent) and the rest of that chat goes to it too, until you write `@posty` or start a new chat.

**Messages from your messengers (first build)**
- Rooms from messengers come in through each messenger's own plugin (Knox, Telegram and others later) and show under Messages on the Sessions page, pinned first, with unread counts and a marker when someone names you, your team or an agent.
- A room's page shows its messages in order, numbered, with edits and deletes, and Posty's answers in place, marked as only in NexusAI.
- Each room has an AI level: Off (the default; agents can't read it), When I ask (write `@posty` in the room, or ask from its page), and Works for me (a mention of you or your team is assigned to Posty to prepare; the preparing comes later). A chat with Posty's own bot starts at When I ask.
- You're notified when someone mentions you or your team. Posty answers in NexusAI; in a messenger that can send, it can reply into the room, and always asks you first.

## 2026-12-05

**Your brief reads like a letter**
- Today's brief is one list, numbered i., ii., iii. in red in the margin, on a sheet of paper in the theme's colours. Nothing is set apart as "Most important" and there are no headings; what got done since yesterday is a P.S. at the end, signed by Posty.
- It's written in a font that looks hand-written but stays easy to read. Pick another in Settings › Appearance › Brief font: Playpen, Kalam, Book serif, Shantell, Merienda, Cormorant italic or Fraunces soft italic.
- The envelope at the top has a red wax seal pressed with the day and time the brief was last updated.
- 👍, 👎, Tell Posty what to change and the sources sit at the bottom of the letter itself.
- Under the brief: how recent the mail it covers is, and a link to your overdue tasks. Right-click or ⋯ on any line, the first one included, has the matter's menu, and clicking a line opens it.

**A calmer Today and chat**
- Today opens with just "Good afternoon" and your name, and the envelope beside it. Its wax seal is the page's one date: today's, with when the brief was last updated, in bright letters you can read.
- The brief is in a lighter weight with tighter lines, so seven points fit on one screen with the chat open.
- The rolling tips above the chat box are gone, and a new chat starts empty.
- On Today the greeting stays at the top and the P.S., signature and 👍 / 👎 / Tell Posty stay at the bottom; only the brief's lines scroll between them. See them opens what got done at the end of the letter, and Hide them takes you back.
- The sidebar puts itself away completely: no strip of icons. Rest the pointer on the window's left edge, or on the sidebar button at the top left, and it slides in over the page, and away again when you move off. Click the button without moving and it stays open.
- The wax seal shows just today's date and when the brief was updated, large enough to read.
- Sidebar rows, the list on the left of Settings and menu rows are now one size: a little taller, with more room between icon and name. The chosen section in Settings looks like the chosen page in the sidebar.
- The sidebar's header has one button: show or hide the sidebar, drawn as a window with its side pane. The customise button there is gone.
- The line under the brief ("Covers mail up to…", overdue tasks) is gone: the seal says when it was updated, and the sidebar counts your tasks.

**Fixed**
- A long chat opened from the pill shows its last line; it no longer stops a line short, behind the message box.
- Done or dismissed from its menu, the brief's first line now says so and leaves like the others, with Undo. Before, it stayed as it was and lost its menu.
- After making Claude the default, ChatGPT can be made the default again. It comes back on the model you chose for it, and if a change is refused, Settings › Models now says why.

**One background everywhere**
- The sidebar, the page and the chat panel are now one colour, with no border, shadow or line between them. Only the brief's sheet of paper stands out.

**The chat puts itself away to a small pill**
- Minimised, the chat is a small "Ask Posty" pill in the bottom-right corner again, with how many things wait on you, instead of a bar along the bottom of every page.
- Double-tap Ctrl (Option on a Mac) to put the chat away, and again to bring it back as it was: in the side panel, or full page.

**Claude and Gemini next to ChatGPT**
- Settings › Models lists every model provider in one place: ChatGPT, Claude, Gemini and an internal server, each saying whether it can be used now. Any of them can be the default.
- Claude works through Claude Code and Gemini through Gemini CLI, each signed in with your company account. Sign in on their row opens your company's sign-in page; NexusAI never sees the sign-in. They run with their own tools off, so only NexusAI's tools and your approvals act.
- Which model each one uses: the default, and a model for each agent, so Posty can stay on one while another agent uses Claude.
- A ChatGPT model your plan no longer offers now says so, instead of leaving the model list blank.
- When Claude or Gemini isn't signed in, Posty says so and links to Settings › Models.

**A new look**
- A soft dried-rose colour for what you press, with pitch-black words on it, over a quiet grey-brown page. Cocoa, mauve and sage are the other colours in Settings › General, and every colour and font comes from the theme files.
- New icons throughout, filled for the page you're on. Read by AI is now Read by Posty, and Hidden from AI is Kept private.
- The sidebar is calmer: each home is one row, and its folders open in a menu beside it when you point at it. Agents, Activity, Logs and the Cockpit moved out of it.
- Today is your brief, under the date and a letter from Posty: the most important thing first, then what's new and what's still open. What came in since you last looked is behind the bell.
- The chat is in one of three places: the panel on the right, a bar at the bottom of the page when minimised (Esc), or full page. A line above the box rolls through things to ask and ways to use the app.
- Documents, Sessions, Memory, Integrations, Tasks, Reminders and Routines share one layout: search on the left, filters on the right, no icon on every row. Drop files anywhere on Documents to add them; installing from a link is under Add on Integrations.
- Settings has seven sections (General, You, Mail, Privacy, Models, This computer, About and updates) and a search box ("/" jumps to it). What's new is coming and shows as Soon.
- Back office, from the account menu, holds how the agents work inside: the team, the Overview (what was the Cockpit), Activity, Logs, Panels, Usage and How Posty thinks.
- Help and guide, from the account menu, is the same guide Posty reads to answer how the app works.
- The account menu has Settings (⌘, or Ctrl+,), Back office, Help and guide, About and updates with the version, and Dark mode.

**Fixes**
- A link to a file in a chat answer opens it in NexusAI's reader, instead of doing nothing. Pages of the app open in the same window, and from quick ask in the main window; web links open in your browser.
- When an update is waiting to download, Check again looks for a newer one, and Download always fetches the newest.
- Quick ask's box no longer breaks when a routine is waiting for your yes in the last chat. If anything else goes wrong there, the box says so and offers Try again.
- Today says how many tasks are overdue or due today, and when the next reminder is, each a link to its page.
- If you had chosen the cobalt, moss or plum colour, it now becomes the nearest new one (rose, sage or mauve) instead of leaving Settings with no colour chosen.
- Esc while editing a waiting chat message cancels the edit, without also putting the chat away.

## 2026-12-04

**Fixes**
- Stopping NexusAI stops it: with a page open, the backend could wait forever for the page's live updates to end, so it kept running in the background, holding its ports and your Home, and the next start ran beside it. It now gives open requests a few seconds and then shuts down cleanly.

## 2026-12-03

**GitHub does the daily work, not only reading**
- Posty and the other agents can now open issues (bugs, feature requests) with labels, comment on and close them, open pull requests from a branch already on GitHub, comment on and review them (approve, ask for changes), and keep them up to date. They can also read a pull request's checks and a failed CI run's log, search code, and run a failed run again.
- Anything that changes GitHub asks you first and shows exactly what it will post. You can set each tool to Allow on the Integrations page if you'd rather not be asked.
- Nothing deletes, merges a pull request or touches secrets: do those on GitHub itself.

**GitHub checks before it says it's connected**
- GitHub's page now asks your gh first and says what it found: gh not installed (with the command to install it), not signed in, signed in as you on your company's server, or the server not answering (usually the VPN). It also says when no company server is set, so github.com would be used.
- A Sign in with SSO button: it shows a one-time code and opens GitHub's page in your browser, where you enter it and sign in with your company account. The page turns to "Signed in as …" by itself. NexusAI still never sees a password or a token, and your git settings are left as they are.
- Connect is offered only once you're signed in, so GitHub no longer shows as connected when it can't work.

**Fixes**
- Stop always stops: pressing it just as an agent paused to ask for your approval could leave the chat waiting forever.
- Quick ask opens in one smooth step: the box comes up once, at its size, instead of the last chat's box showing and then shrinking into the new one. Its shadow fades out softly instead of ending in a hard line.
- Browser works on a Mac without Chrome or Edge: it uses another plain Chromium, such as Brave or Chromium. With none, it says what to install.
- The text in the island at the top is sharp: it no longer gets the paper's pressed-in line meant for the desk.

## 2026-12-02

**Routines that use skills**
- Type /save-as-routine in a chat that did a job well: Posty saves how it was done as a skill, and the Routines agent turns it into a routine.
- A new routine is tried once first, changing nothing, and shows as a card in your chat with Keep it, Change and No thanks. Nothing runs until you keep it.
- A routine you keep runs without asking, and never deletes anything. It can hand part of the job to another agent, such as the Computer agent for a web form.
- Every run ends with a result the app checks: Done, Nothing new, Needs you or Failed. When one needs you or fails, you get one notification and a line on Today until you open it.
- Each routine has its own page: what it does, its inputs, its runs with Run again, and earlier versions you can put back. A skill's page shows its inputs and which routines use it.
- Your existing scheduled prompts and mail triggers are routines now: each run starts in a fresh chat and ends with a checked result.
- Fixed: approving a skill save no longer stops the chat, and changing when a routine runs from its page can be put back from Versions.
- The morning brief still runs as before, under Built in.

**Agents get what their instructions promise**
- The Computer agent now starts with its browser and Windows tools, and an agent you install has the tools its file lists, so neither has to go looking for them.
- The rules that come with Browser and Windows name each tool exactly as the agent has it.
- Due times and email times are shown to the agents in your local time, so "by Friday" isn't read a day off.
- An agent that's switched off, or waiting for an integration, isn't offered work.
- The Brief writer can save how you want your brief, as its instructions say.
- An agent file that asks for more model effort no longer fails on a company model server that doesn't support it.

**Integrations: each built-in is one plugin**
- Browser, Windows apps, GitHub and the Computer agent are each one row under Plugins, marked Built in, saying what they bring. Their skills no longer show in the Included line.
- Each has its own page, like any plugin's: its server, its skill with a switch, its agents, and its files.
- Every agent a plugin brings has its own switch. One that can't work yet says why, such as the Computer agent before Browser or Windows apps is added. Anything waiting for your yes stays on the Approvals page.

**Agents from plugins join the team**
- A plugin's agents (in Claude Code's format) now work in NexusAI: Posty hands them work by what they say they do, and you can call one directly with @, such as @legal-reviewer.
- Each agent uses the tools, skills, step limit and effort its file gives, as in Claude Code.
- An agent that can't work yet, such as the Computer agent before Browser or Windows apps is added, isn't handed work; Posty is told why instead.

**The browser, Windows apps and GitHub come with their know-how**
- Each comes with a skill that tells the agents how to use it without seeing the screen: read the page or window as text, act on what's there, check, and only then go on. Filling in forms, moving around a site, scrolling, opening and using apps, and Windows settings such as the volume (no more Set-Volume, which is for disks) are all written down.
- The rules come in by themselves whenever an agent has those tools, so they're never used without them.
- A new Computer agent does the longer browser and desktop jobs, such as a web form or a portal, step by step; Posty hands those over.
- Windows apps no longer includes the registry tool.

**Clearer answers**
- The agents answer first, keep short replies short, use lists only when there are several items, and write sources the one right way.

**The quick-ask window reads like the chat**
- It scrolls, your message goes to the top, and nothing moves by itself while the answer writes.
- Its box has a second line like the chat's: attach files and choose the model.
- The cursor is in the box every time: after your first question, and when you go back to the last chat.

**Double-tap Ctrl on Windows**
- The window it opens now gets the keyboard, so you can type at once. (To confirm on Windows.)

**A slow integration puts itself right**
- If Windows apps (or another integration NexusAI runs) takes too long to start the first time, it no longer turns red with "tools changed" and leaves an error on the island. Its tools are taken as its first list once it does start, and one left unfinished is set up again the next time NexusAI opens. Turning it off and on is no longer needed.

**GitHub, through your own gh**
- Integrations has GitHub under Built in. Add it, and Posty and the other agents can find and read issues, pull requests, their diffs and checks, and files, on github.com or your company's GitHub server. It only reads.
- It works through the GitHub CLI (gh) on your computer, which you sign in to yourself with your company's SSO in the browser. NexusAI never sees a password or a token.
- A company install can set its GitHub server and organisation, so nobody has to type them.
- If gh isn't installed or signed in, the agent tells you the exact command to run.

**Copy raw reply (developer options)**
- With developer options on, each answer has Copy raw reply: every model call behind it, exactly as the model sent it (written tool calls and any stray markup included), with the model's name and time. Paste it when an answer looks wrong. Hidden values stay hidden, and only the newest 2,000 calls are kept.

**Reading while Posty writes**
- When you send a message, it slides to the top of the chat and the answer writes itself below it, like an endless page. The chat never scrolls by itself while an answer arrives (it did still follow a long answer before this fix): you scroll when you want. The arrow at the bottom shows there's more below and takes you to the end.

**Full-screen chat, like the panel**
- Attaching the full-screen chat to the right panel goes back to the page you were on. If you had opened Settings while in full screen, it used to open Settings, and closing Settings brought full screen back.
- The full-screen chat has the same chat picker at the top as the panel, in place of "Sessions › name", so an earlier chat or a new one is one click away, even from a new chat.
- `/new`, New chat and picking a chat keep you in full screen. `/new` did nothing there before.

**Cleaner answers from smaller models**
- Some models copied internal wrapping into their answers, showing "<untrusted>" in the chat, or a stray "]" beside a source number. Neither shows any more. Sources written as "<matter:11>" now show as source numbers too, instead of as text.

**Posty knows how NexusAI works**
- Ask Posty "how do I make a routine?", "why is this in Priority?" or "what does the Mail agent do?" and it looks it up in NexusAI's own guide instead of guessing, then tells you where to find it in the app.
- When something an agent tries doesn't work, it reads how that part of the app works and what to try instead, before giving up or asking you.
- Asked about the app ("check the guide", "how do I…"), Posty goes to the guide first instead of searching your own documents.
- The guide comes with the app, as the skill "nexusai-guide" under Integrations › Included.

**Fixes from reviewing yesterday's work** (details in `docs/REVIEW_2026-12-02.md`)
- Web search is quick again: it asks the search engine that last worked first, so most searches are one request, and a search with no results says so without trying every engine twice.
- If a Browser, Windows apps or program integration takes too long, it's stopped and starts fresh next time, instead of finishing the action later or holding up everything after it. Posty is told it may or may not have happened, so it checks before repeating it.
- Integrations you run on this computer start when first used, not every time NexusAI opens. A plugin's server that takes a while to start no longer shows as failed after each launch.
- A plugin that fails to install leaves nothing half done. A plugin skill whose name is already taken twice over is listed as not used instead of stopping the install.
- Stopping an import that had already finished no longer shows it as stopped.
- Double-tap Ctrl puts the cursor in the chat box every time, even when the chat is slow to appear.

**Integrations, simpler**
- A plugin or skill you add yourself is on at once, with no review step, even if something in it looks unusual: each skill has its own switch if you want one off. Skills an agent proposes on its own still wait for you.
- One list instead of tabs: every plugin, connector and skill is a row with its own switch and a ··· menu, under Active and Not active. Search, show All, Connectors or Skills, and Add a connector, a skill or a plugin from the button on the right.
- Each one opens its own page. A plugin's page shows its MCP servers and skills (each skill with its switch), and its agents, commands and hooks with why they aren't used here, plus a Files tab to read anything in it.
- Skills and whole plugins can be turned off and on without removing them.
- A link to a marketplace (a repository of several plugins, such as Glean's) lists its plugins to install. Plugins with a large bundled server now install; Glean's failed before.
- The chat steps aside when you open Integrations.

**Double-tap Ctrl opens the chat**
- With NexusAI in front, double-tapping Ctrl (Option on a Mac) opens its chat with the cursor in the box. Anywhere else it still opens quick ask.

**More room for the page**
- The page and the chat run to the window's right and bottom edges, with no strip of desk left showing. Only the top-left corner stays rounded.

## 2026-12-01

**Many integrations stay cheap**
- Once your integrations bring more than 15 tools, Posty is told their names and loads the ones a task needs, instead of reading every tool's description on every step. Fewer tokens, and better choices from a smaller model.

**Built-in integrations, one click**
- Integrations has a new Built in tab. Browser gives the agents a browser of their own that stays signed in (you sign in yourself; they never see a password). Windows apps lets them see and use the apps on a Windows PC. Add sets everything up; nothing to install or keep running.
- Tools that can run code or reach your files start as Ask (with YOLO off).
- A browser left running after a crash no longer blocks the Browser integration.

**MCP servers that run a program**
- Add server has a third choice, A program on this computer: the command, its arguments one a line, and variables kept as secrets.
- A plugin can run its own server script: its files are kept where agents can't change them.
- Pasting standard MCP settings with a command (such as `npx some-server`) now adds that server; NexusAI runs it and keeps it running. Plugins can bring them too, and their review shows exactly what runs. A server's variables are kept as secrets, and it never gets NexusAI's own settings.

**The island**
- Pure black in light and dark, always the same size, centred on the window.
- When nothing is running, it types what Posty is up to ("Posty is doodling") in soft italic beside a stamp, so it never looks like work is going on. Turn it off in Appearance.
- A paused or running PST import, and a chat waiting for you, can be stopped from the island. A stopped import keeps what it read and resumes from there.

**YOLO switch**
- The first card on Permissions. On by default: nothing asks except sending email.

**Questions**
- When Posty asks several questions at once, you can type and pick on every one, not only the first.

**Newer Python inside the app**
- NexusAI now runs on Python 3.14 (was 3.12). Nothing changes for you; it lets the app use tools that need the newer version, such as Windows apps control.

**Web search works again**
- Web and news search no longer depend on DuckDuckGo alone, which had stopped answering. Several engines are tried in turn until one has results.

**Fewer permission questions**
- A tool or section you set to Allow now stays allowed, even after a chat has read your mail.
- YOLO, on by default: the agents do everything without asking, with full computer access. Sending email still asks, and what you turn off stays off. Turn YOLO off to choose tool by tool. The switch in Settings comes next.

**Reading a folder**
- Asking an agent to read a folder (such as an Obsidian vault) no longer fails with "Permission denied" on Windows. It says it's a folder and lists it instead.

**Quitting keeps your waiting messages**
- A message waiting in line when you quit could start while the app was closing and get lost. Now the agents stop first, and the message is answered after the next start.

## 2026-11-30

**Your chats first**
- The chat's list of conversations now shows only your own chats, with room for ten before it scrolls. An agent's chat appears there only while it's waiting on your answer. "All sessions, with the agents' chats" at the bottom opens the Sessions page.
- On a new chat, the top of the chat now says "New chat ▾", so it's clear you can switch to an earlier one.
- On the Sessions page, the agents' own chats (mail sorting, your brief, routines, hand-overs) are folded into one row at the top. Click it to open them; it stays the way you left it, and opens by itself when a search finds something in them.

**Save what worked as a skill**
- After a chat where you showed Posty how you want something done, type `/save-as-skill` (or say "save this as a skill"). Posty reads back what the chat actually did (what you asked, the tools it used and every correction you made) and writes a skill that does the job your way next time. You see the whole skill and approve it before it's used.
- If the chat covered more than one job, Posty asks which one to keep. A job too simple to need a skill is left as it is, and Posty says so.
- Saving a skill with the same name as one of yours improves it rather than making a second one.

**More reliable as an everyday app** (from a review of what's built)
- The daily backup finishes on a busy, large Home. Before, it started over every time the app saved something, so a Home that was syncing mail could go without a backup. Each kind of backup (daily, before an upgrade) now keeps one copy, which the next one replaces once it's complete, so backups no longer pile up on your computer. Copies cut off by a crash are cleaned away.
- Background work (sorting new mail, the brief, notifications, search) no longer stops for the rest of the day after one passing error, such as a busy disk. It tries again by itself.
- If saving something fails (for example, a full disk), the app no longer refuses to save anything else until it's restarted.
- A message you sent while agents were busy, still waiting in line when NexusAI closed, is answered when it opens again. Before, it was dropped without a word.
- If your mail server leaves a folder out of its list once, the mail in it stays. It's only removed here if the folder is really gone.
- Pages no longer reload everything after a network blip or when the computer wakes from sleep, which redrew the chat while you were in it.
- Background agent work that keeps stopping the app isn't started again after three tries; it shows as failed, so you can try it again yourself. Old in-between steps of finished agent runs are cleared once a day, so the agents' saved work stops growing with every email.
- Quitting NexusAI no longer hangs now and then when the daily backup is starting at that moment, or crashes when an agent is reading the search index as it closes.
- On the desktop app, if a part of NexusAI stops by itself, it starts again on its own instead of closing the app.
- An email the model refuses to read leaves the triage queue at the same moment its error shows, instead of still counting as waiting for a moment. A new to-do with a deadline gets its date as it's made, instead of showing for a moment without one.

**The chat and the page are one sheet**
- With the chat open beside the page, the two now join into one sheet with a straight line between them, instead of two separate rounded cards with a gap. Close the chat and the page gets its rounded corners back.

## 2026-11-29

**Today is your brief**
- Today shows the brief, what's due and what came in since you looked. The lists of matters and decisions have moved to the Matters page, and the counts at the top open them: "For your decision" opens Approvals, "Waiting on you" and "Waiting on others" open that group of matters.
- Clicking a line of the brief opens its matter; right-click or ⋯ has Done and Dismiss in place of the ✓ and × that were there.
- Week is shown only with developer options on, while its use is judged.
- The paper grain is gone from the page and the desk.

**Matters have their own page**
- Matters is in the sidebar, under Today, with the number of open matters. Its page has two tabs: Matters, and Approvals.
- One menu picks what the list shows: all open (waiting on you first, then waiting on others, then worth knowing), one of those groups, or done and dismissed.
- The list rolls like a drum: each notch of the wheel, or a short swipe, ticks the next matter into the middle and opens it, while the ones around it turn away and fade. ↑ ↓ and a click do the same. With reduced motion, the rows stand flat.
- The list and the matter each scroll on their own, once each, and the page stays put; the matters end above the Ask Posty button.
- Under the matter: Dismiss (X), where you are ("3 of 13"), Done (D) and, when Posty has suggestions, Keep all (K). Done is "finished"; Dismiss is "not for me", kept apart from Done so the agents can learn the difference later. After any of them, or after accepting or declining a matter's last suggestion, the next matter rolls in by itself, with Undo.
- A matter with an undecided suggestion from Posty stays in its group, marked "Posty suggests" or "Only Posty's suggestion", so nothing waits unseen. Matters new since you looked are marked New, and ones you're waiting on that went quiet are marked Follow up.
- A reply to draft, or a nudge to send, is offered on the matter itself. A smaller title leaves more room.
- A link to a done matter opens the done list on it.

**Approvals in one place**
- The Approvals tab holds everything waiting for your yes that isn't part of a matter: agents' questions, actions they ask to take, and suggestions with no matter (to-dos, reminders, new folders and preferences). Suggested folders and preferences used to be only on their own pages. Select does several at once.
- The shield at the top right is called Approvals too, counts the same, and opens the tab from its top right.
- Notices such as "Done" with Undo appear at the top right, so they never cover a page's buttons.

**Agents working together**
- A task Posty hands to another agent is one row in the chat that says where it is now (Working, Done, Not accepted, Couldn't finish…) with a mark for each time the agent came back. Opening it lists what happened, one line each with its time; the details are in the agent's own chat, one click away. A task sent back and redone stays on the same row.
- The line where an agent's report wakes Posty reads "Brief writer reported back", with no task number, and the "Closed · nothing left open" line is gone.
- When an agent hands a task to another and the work is saving the brief, writing a draft or making a suggestion, the work is now recognised as done. Before, Posty was told such a run "changed nothing", sent it back, and could tell you the brief wasn't updated when it was.
- When an agent wants to add a skill or plugin that needs your OK, it asks in the chat with the usual approval card, with the skill's text or the plugin's contents under View details. Approve turns it on; Decline leaves nothing behind. No more going to the Agent channel page to approve a skill.
- /routine in the chat hands the conversation straight to the Routines agent.

**Faster clicks and pages**
- Pages no longer wait for each other: reading from your mail and matters used to queue behind every other read and write, so a screen asking for several things at once waited for all of them in turn. On a Home with 15,000 emails, Today, Mail and Matters each waited about 0.6 s; now about 0.2 s.
- The sidebar's folder counts, and the health line at the top, are worked out with far less counting.
- `make start` rebuilds the app only when it changed, and `make run` starts it at once.

**Fixes**
- / and @ in the chat work again after the first message (pressing Esc once kept them shut).
- "Other connectors: 1 of 5 need a look" clears as soon as you fix the connector.
- Web and news search try DuckDuckGo three times before giving up, and say what DuckDuckGo said.
- The quick-ask window no longer goes blank when the answer starts.
- On Windows, the chat panel lines up with the top of the page instead of leaving a gap above it.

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
