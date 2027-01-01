# Approvals and Messenger: the agreed model

Agreed with the person on 2027-01-01 and 02. **Nothing is built until the person says start.** Where this differs from to-dos 97 to 108, this is newer.

## Approvals

- Only tools need approval. Each tool is **Ask** or **Auto**; the person sets their own defaults.
- Ask shows a card: **Allow once** or **Always allow**. "Always allow" lasts for that session.
- Plan, Confirm and Custom as modes go away. A tool that is off stays off.
- Mail and Messenger sending start on Ask. The one exception is the person's own @posty in a chat, which starts on Auto.
- Messenger uses the approval card the app already has, unchanged in design. Its buttons read **Allow once**, **Always allow** and **Deny** (today: "Approve once", "Approve for this session").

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
- The chat's setting decides only sending into that chat; every other tool follows the person's tool defaults.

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
