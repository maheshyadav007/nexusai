# Approvals and Messenger: the agreed model

Agreed with the person on 2027-01-01 and 02. **Nothing is built until the person says start.** Where this differs from to-dos 97 to 108, this is newer.

## Approvals

- Only tools need approval. Each tool is **Ask** or **Auto**; the person sets their own defaults.
- Ask shows a card: **Allow once** or **Always allow**. "Always allow" lasts for that session.
- The two are one button on every approval card in the app. It starts on **Allow once** on each new card, and its arrow offers only the other choice. Picking "Always allow" turns the button into "Always allow", with "Allow once" under the arrow. Nothing is approved until the button itself is pressed. It is the app's button and dropdown menu, reused. The refusing button (Deny, Don't send) stays apart, and a group card works the same ("Allow 3"). Where "Always allow" can't hold, there is no arrow.
- Plan, Confirm and Custom as modes go away. A tool that is off stays off.
- Mail and Messenger sending start on Ask. The one exception is the person's own @posty in a chat, which starts on Auto.
- Messenger uses the approval card the app already has: the **Allow once** button with its arrow, and **Deny**. Today it reads "Approve once" and "Approve for this session".

### "Always allow" sometimes asks again (to-do 127)

Read in the code, not reproduced. The choice is saved in the database (`session_allowances`), so a restart doesn't lose it.

Causes:

1. **Confirm mode, a bug.** The button is shown and the choice saved, but `tools._guarded` never uses it under Confirm, app-wide or as a room's "Direct requests". `can_remember` decides the button and doesn't look at the mode.
2. **The chat read mail, documents or messages after the yes.** Everything except small changes to the person's own data asks again, on purpose. If that happens while the card is waiting, the click counts as once and nothing says so (`runtime._remember`).
3. **It covers less than it sounds.** One session only: a new task, a routine run and a helper agent each have their own. Files and commands are remembered per folder.

And where it isn't offered at all: integration tools (`can_remember` knows only built-in tools), and anything but own-data changes once a chat has read mail or messages. **Every Messenger chat reads as that from the start** (`rooms.py`), so its send card has no "Always allow" today.

General fix:

- One rule in `policy` answers "will Always allow hold here?". The card and the run both use it, so a button that won't hold is never shown, and a click is never quietly downgraded.
- What is remembered names its target: sending into *that* chat, writing in *that* folder. Today a send allowance isn't tied to a room.
- Integration tools can be remembered too, and a helper agent uses its task's choices.
- The card's reason says what was read ("messages" in a chat), not "mail or documents".

**Sending into a Messenger chat:** "Always allow" is offered for that same chat, although it holds other people's words. Mail, commands, files and other chats still ask. The risk: a message there could get Posty to post in that chat without asking. (Read from the person's "always allow in session", which includes Messenger sessions; they have been told and can change it.)

## Sessions

- A session is with Posty unless an @agent started it; then that agent owns it.
- A Messenger chat has many people and one session, Posty's.

## Messenger

Each setting is **Off, Ask or Auto**. Settings has three defaults, and any chat can have its own.

| Setting | Default | What wakes Posty |
|---|---|---|
| When someone messages you (DMs) | Off | Every message in a DM |
| When someone tags you (groups) | Ask | A message that mentions the person |
| When you tag Posty | Auto | The person's own message calling @posty, in any chat |

A chat's menu shows only what fits it: a DM has "When someone messages you" and "When you tag Posty"; a group has "When someone tags you" and "When you tag Posty".

Someone else's @posty is meant for their own Posty and never starts this one (agreed with the person).

- The code already does this: only the person's own message is tagged as calling Posty (`tags.tags_for`, MG-15, `test_matrix.py`).
- New with this plan: in a DM, someone else's message that calls @posty and doesn't name the person isn't a message to them, so it wakes nothing.
- A message that names the person and also has @posty still counts as a mention of the person.

- Ask: Posty prepares the reply and waits. Auto: it sends, also to other people.
- **Off means off.** With "When you tag Posty" Off, @posty typed in that chat is ignored (agreed; it replaces the 2026-12-07 rule for this case). Asking Posty inside Loom still works.
- Only a chat with everything Off is left out of the brief and routines. A DM with "When someone messages you" Off and @posty on Auto is still read.
- The chat's setting decides sending into that chat; every other tool follows the person's tool defaults. That holds wherever the person asks from (2027-01-02): "When you tag Posty" on Auto sends what they type in Loom at once, Ask or Off shows a card or keeps it ready. Approvals and the tool list have no say: the Send messages row only links to Messenger. A run that others' words started sends unasked only into its own chat, by that chat's setting.
- A line typed to Posty isn't a tag (2027-01-02). It is answered where it was typed. A send from it follows the chat's setting only when the line asked for one; otherwise it waits, on Auto and after Always allow too.
- Someone who had Send messages on Ask or Off, or chose Confirm actions or Plan, gets Ask wherever a chat said Auto.

### DM, group or announcement

The chat list icons and the settings use the same answer (`matrix.room_kind`), in this order:

1. The bridge says so in `com.nexusai.room_kind`.
2. A DM, if Matrix lists the room in `m.direct` or marks the invite as direct.
3. A channel, if the person can't post or anyone can join.
4. A DM, if it has no name and exactly two members.
5. Otherwise a group.

How far to trust it (read in the code, not tried on the real messenger):

- A DM stays a DM when a third person joins, because the member count isn't checked at step 2. With DMs Off, mentions there would be missed. **Change:** a room with three or more people is a group unless the bridge says otherwise. Bots don't count.
- A named chat of two people is a group. That is usually right.
- An open group that anyone can join is shown as a channel. **Change:** settings go by whether the person can post, so one they can post in gets the group menu.
- `docs/KNOX_MATRIX_BRIDGE.md` tells the bridge to send `io.nexusai.room_kind`, but the code reads `com.nexusai.room_kind`. If the bridge follows that document, its label is ignored. **Change:** read both, and check the other `io.nexusai.` fields there too.

**Announcement channel the person can't post in:** nothing can be sent, so its menu has one item, "Posty reads it", on by default. Off keeps it out of the brief.

## Replies and forwarding (to-dos 97 and 100)

Asked by the person on 2027-01-02: a reply to Posty's reply starts Posty without a tag, and Posty ignores it when it wasn't meant for Posty (an FYI to someone else). That judgement is in Posty's playbook, not in code. The rest of this section is Claude's proposal.

### Today (read in the code, not run)

- A reply coming in is stored (`chat_messages.reply_to`) and shown as a quote. What it replies to starts nothing.
- A send can carry `reply_to` (`matrix.send`), but Posty is shown numbers ("#42"), not the id it needs, so its answers aren't replies.
- The chat's message menu has Copy and "Ask Posty about this". What the person types goes to Posty, never into the chat. There is no forward.
- Matrix marks thread messages as replies for older apps (`is_falling_back`). The reader doesn't check, so each would look like a reply.
- A send carries only the words and the reply link, not `m.mentions`, so an @name Posty writes may notify nobody.
- **The Knox bridge is one-way** (`KNOX_MATRIX_BRIDGE.md`): nothing sent from Loom reaches Knox until Knox has a send API. Replies written in Knox do come in, as Matrix replies.

### When a reply starts Posty

| What happens | Starts Posty | Setting |
|---|---|---|
| You reply to a message Posty sent for you | Yes. It may stay silent | When you tag Posty |
| The same, with @posty | Yes, and it answers | When you tag Posty |
| The same, tagging a colleague | Yes. Usually silent | When you tag Posty |
| You reply to an older Posty message | Yes. Only the reply's age counts | When you tag Posty |
| You reply to your own or someone else's words, no @posty | No | |
| Someone replies to a message of yours, typed or sent by Posty | Yes | When someone tags you (DMs: When someone messages you) |
| The same reply also tags you | Once, not twice | |
| Someone replies to somebody else | No | |

- "A message Posty sent" is known from the outbox (`chat_outbox`, `echoes.py`), not from its words. Posty's own message coming back never starts anything.
- Counting replies to anything you wrote, not only Posty's messages, is a choice made here: it is what a reply means in every messenger.
- Off still means off, and another Posty's "Via" message is never answered on Auto.

**While Posty is busy.** A new reply waits, and the next run gets everything together. If a card is waiting for your answer and you reply again, the card is withdrawn unsent, and the next run, which is told what the draft said, offers a new one or stays silent. A reply edited before the run is read as it now is; a deleted one starts nothing.

### What the app gives Posty

The reply, the message it answers (and who wrote each), who is tagged, the lines around them and what came since, and a tool `stay_silent` that ends the run. A silent run leaves no message, card, notification or unread mark. Posty's read mark still moves, and the run is in the session's history.

### How Posty answers

The app makes the answer a reply to the message that started the run (the newest, if several), so the model fills in no id. It stays in the thread, lists that person in `m.mentions`, and goes as a plain message if the original was deleted.

### Playbook wording (draft; not applied until the evals are done)

> **Replies in a chat.** You were started by a reply. Read it, the message it answers and the lines after.
> It is for you if it asks you for something, corrects you, or answers something you asked. It is for {person} if someone else expects an answer from them.
> It is not for you if it is meant for someone else (an FYI, a colleague tagged with nothing asked of you), or only thanks or agrees. Then call `stay_silent` and do nothing else.
> If {person} wrote @posty, it is for you. When unsure, stay silent: they can tag you.

### Reply and forward for the person

Everything done to a message is in its right-click menu (and the keyboard's menu key), the app's own `ContextMenu`. Today it has Copy and "Ask Posty about this".

| Line | Shown on | Needs building |
|---|---|---|
| Reply | Any message, where you can send | Yes |
| Forward | Any message, where some chat can be sent to | Yes |
| Copy | Any message with words | No |
| Edit | Your own words, where you can send | Yes: Matrix `m.replace` is read, not sent |
| Ask Posty about this | Any message | No |
| Delete | Your own, where you can send. Last, apart, in the danger colour, and asks first | Yes: a Matrix redaction is read, not sent |

A deleted message has no menu. Reactions come in and show, but are left out of the menu: sending them needs an emoji picker the app doesn't have.

**One-way chats (Knox).** Nothing that sends is shown: no Reply, Edit or Delete, and Forward only if another chat can be sent to. Loom can't tell a bridged chat is one-way today, since Matrix says it can post there. **Change:** the bridge marks such rooms `io.nexusai.one_way`, Loom reads it as "can't send", and `KNOX_MATRIX_BRIDGE.md` says so.

- **Reply:** "Replying to Neha Rao" appears above the box, and the box reads "Message sync-platform-dev". Enter sends into the chat as you, with no approval card, since they are your own words. Esc or × goes back to asking Posty. It lasts for one message.
- **Forward:** pick a chat, add a line if you like, Forward. Matrix has no forwarding, so a copy is sent that starts "Forwarded from Neha Rao" and carries `io.nexusai.forwarded_from`, which Loom reads. Files go along. Forwarding into a mail is for later.
- **Edit:** the same line above the box reads "Editing your message", with your words in the box.

**Done when** (fake server): each row of the table starts what it says; an FYI reply leaves no trace in the chat; Posty's answer and the person's reply show as replies in another Matrix app; a thread message isn't taken as a reply. How often Posty judges right needs the real model, so ask first.

## Read marks

Two readers, two marks per chat: **read by me** and **read by Posty**.

Today (read in the code, not run):

- The person's mark exists (`chat_messages.seen`) and doesn't change.
- Posty has none. A reply reads the chat's last 30 messages again; the brief reads the last days again. The night shift's positions (`night_cursors`) are for Posty's own chats, not Messenger.
- Edits and deletions of older messages do reach Loom: they arrive in the Matrix sync and change the stored message (`matrix.import_room`, `store.ingest`, `test_matrix.py`). A change to a message from before the first import has nothing to change. The person's own deletions are reported not to show (to-do 99, cause unknown).

Recommended: **one mark on screen, one bookmark per reader underneath.**

- Each stored message gets a change number that rises when it arrives, is edited or is deleted.
- The chat reply, the brief and each routine keep their own last number per chat. One shared mark would let a chat reply hide a message from the brief.
- A run gets what's new, edited (marked so) or deleted since its number, plus a few earlier lines for context. The number moves only when the run succeeds, and only past what it was actually given.
- "Read by Posty" is the furthest of these.
- The brief still carries open items forward from the last brief. Asking by hand can read anything.

## Existing users

Nothing is re-read or answered from before the update: Posty's marks start at the newest message.

| Today | Becomes |
|---|---|
| A DM, with On @you on | When someone messages you: Ask |
| A DM, otherwise | When someone messages you: Off |
| A group, On @Posty or On @you on (@you is off by default) | When someone tags you: Ask |
| On @Posty and On @you both off | Everything Off |
| On @Posty on (the default) | When you tag Posty: Auto |
| On @Posty on with "Direct requests" set to Confirm or Plan (only by choice) | When you tag Posty: Ask |
| On @you with "On your behalf" set to Auto (only by choice) | That chat's message setting: Auto |
| A messenger with no switches, AI level Off | Everything Off |
| App-wide Confirm or Plan | Changing tools on Ask |
| App-wide Auto | Auto |
| Custom | Each tool keeps its own choice |

- The new app-wide default is Ask. Today it is Auto (`YOLO_DEFAULT`), so an update first saves each existing user's current choice.
- What people will notice: mentions in groups now wake Posty, and DMs start nothing until switched on. Their own @posty asks still send straight away.

## Smaller choices, made by Claude and easy to change

- In a DM, wait for a quiet minute, then write one reply. Skip emoji-only messages.
- If the person answers first, drop the waiting reply.
- One reply per chat; on Auto, anything over an hour old waits; over a day old starts nothing (as now).
- Never auto-answer a "Via Posty" message, so two Postys can't loop.
- An @agent inside a Messenger chat handles that one message; the chat stays Posty's.
- "Always allow" in a chat never expires by itself, so the chat's menu gets "Ask before sending again".
- Routines stay pre-approved, as agreed 2026-11-30.
