# Approvals and Messenger: the agreed model

Agreed with the person on 2027-01-01 and 02. **Nothing is built until the person says start.** Where this differs from to-dos 97 to 108, this is newer.

## Approvals

- Only tools need approval. Each tool is **Ask** or **Auto**; the person sets their own defaults.
- Ask shows a card: **Allow once** or **Always allow**. "Always allow" lasts for that session.
- Plan, Confirm and Custom as modes go away. A tool that is off stays off.
- Mail and Messenger sending start on Ask.
- A message Posty wants to send shows the same card as mail: the exact words, editable, Send, Don't send.

## Sessions

- A session is with Posty unless an @agent started it; then that agent owns it.
- A Messenger chat has many people and one session, Posty's.

## Messenger

Two settings per chat, each **Off, Ask or Auto**, both Ask by default, with app-wide defaults and an exception per chat.

| Setting | What wakes Posty |
|---|---|
| Messages to me | Every message in a DM; a mention of the person in a group |
| When you write @posty | The person's own message calling @posty |

Someone else's @posty is meant for their own Posty and never starts this one (agreed with the person).

- The code already does this: only the person's own message is tagged as calling Posty (`tags.tags_for`, MG-15, `test_matrix.py`).
- New with this plan: in a DM, someone else's message that calls @posty and doesn't name the person isn't a message to them, so it wakes nothing.
- A message that names the person and also has @posty still counts as a mention of the person.

- Ask: Posty prepares the reply and waits. Auto: it sends, also to other people.
- Both Off: Posty is off in that chat, and the brief and routines don't read it.
- Reading of the above, to confirm: the chat's setting decides sending into that chat; every other tool follows the person's tool defaults.
- Reading of the above, to confirm: "When you write @posty" on Off ignores @posty typed in the messenger. This narrows the 2026-12-07 rule that @posty always works. Asking Posty inside Loom still works.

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
| On @Posty and On @you both off | Both Off |
| On @Posty on (the default) | When you write @posty: Ask |
| Otherwise, whether On @you is on or off (off is the default) | Messages to me: Ask |
| On @you with "On your behalf" set to Auto (only by choice) | Messages to me: Auto |
| A messenger with no switches, AI level Off | Both Off |
| App-wide Confirm or Plan | Changing tools on Ask |
| App-wide Auto | Auto |
| Custom | Each tool keeps its own choice |

- The new app-wide default is Ask. Today it is Auto (`YOLO_DEFAULT`), so an update first saves each existing user's current choice.
- What people will notice: DMs and mentions now wake Posty, and their own @posty asks wait before sending. "Direct requests" is Auto by default today and can't be told apart from a choice, so it becomes Ask. To confirm.

## Smaller choices, made by Claude and easy to change

- In a DM, wait for a quiet minute, then write one reply. Skip emoji-only messages.
- If the person answers first, drop the waiting reply.
- One reply per chat; on Auto, anything over an hour old waits; over a day old starts nothing (as now).
- Never auto-answer a "Via Posty" message, so two Postys can't loop.
- An @agent inside a Messenger chat handles that one message; the chat stays Posty's.
- "Always allow" in a chat never expires by itself, so the chat's menu gets "Ask before sending again".
- Routines stay pre-approved, as agreed 2026-11-30.
