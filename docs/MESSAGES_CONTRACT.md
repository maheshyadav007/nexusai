# The messages contract: how a messenger plugin talks to NexusAI

For anyone building a source plugin (Knox, Telegram, WhatsApp, Teams, a fake for tests). The core
never knows a messenger's format and a plugin never imports NexusAI code: they meet only at the
contracts below (`backend/src/nexusai/contracts/messages.py`; TypeScript and JSON Schema are
generated from them). The plan and its reasons are in `SUBAGENTS_RESEARCH_MESSAGES_PLAN.md` Part C;
this page is what to follow. Last checked against the code on 2026-12-06.

## 1. Declare the source

Either in the plugin's manifest (`plugin.json`, section `nexusai.messageSource`), registered when
the plugin is installed and on every load, or with the `messages.sources.save` command.

```json
{
  "name": "knox",
  "version": "1.0.0",
  "nexusai": {
    "messageSource": {
      "name": "Knox Messenger",
      "transport": "inbox",
      "capabilities": ["threads", "replies", "edits", "deletes", "reactions", "mentions", "attachments"],
      "identity": { "person_id": "mahesh.yadav", "display_name": "Mahesh Yadav", "handles": ["mahesh.yadav"] },
      "installs": ["company"],
      "reply_where": "nexusai"
    }
  }
}
```

| Field | Rule |
|---|---|
| `id` | **Always the plugin's own name.** An `id` in the manifest is ignored, so a plugin can't take over another source. Lowercase, `[a-z][a-z0-9-]{1,39}`. |
| `transport` | `inbox` (files in a folder) or `push` (calls the local API). Any polling or open connection to the messenger lives in the plugin's own process, never in NexusAI. |
| `capabilities` | What the messenger has. **`send`** means NexusAI may ask it to send; without it nothing is ever sent from NexusAI and agents give the person text to copy. |
| `identity` | How the person is known there. NexusAI decides **"from me" from this**, whatever the plugin says about a message. Fill it in, or the person's own messages read as other people's. |
| `installs` | `company`, `personal` or both. Telegram and WhatsApp are personal only. |
| `reply_where` | Where Posty's answers go by default: `nexusai` (in the room's chat only) or `source` (sent into the room, after approval; only with `send`). The person can change it per room. |

A plugin that's switched off or removed takes its source away: nothing more is ingested or sent
for it, while its rooms stay readable. `messages.sources.forget` removes a source **and everything
from it** (rooms, messages, people, outbox): for a messenger the person no longer uses, and for
loading test data afresh.

## 2. Send what arrives

One unit is a **batch**: `source`, `batch_id`, `rooms`, `people`, `messages`.

- **Inbox:** write `Home/messages/inbox/<source>/<name>.tmp`, then rename it to `.json` (one
  batch) or `.jsonl` (one batch per line). Never write the final name directly: a half-written
  file would be read. The whole file is checked first, every batch in it, and only then stored, so
  **one bad batch means none of the file is stored**. It moves to `done/`, or to `failed/` with a
  `.reason.txt` beside it and one notification for the person. Fix it and send it again.
- **Push:** `POST http://127.0.0.1:<port>/api/commands/messages.ingest` with header
  `x-nexusai-token` (the install token in the app-data folder). Only from this computer.

Sending the same batch twice, or the same message in two batches, is safe: each message is stored
once.

## 3. Rules for each message

| Topic | Do this |
|---|---|
| Ids | `source_message_id` is unique within your source and never reused. `source_room_id` names the room. |
| Times | ISO 8601 with a timezone (`2026-12-06T09:30:00+05:30`). A time that can't be read fails the batch. |
| Edits | Send the message again with a **new `version`** (a counter or a hash) and its **`edited_at`**. The old text is kept. An edit older than the one stored (arriving late) is ignored, so always send `edited_at`. |
| Deletes | Send it again with `deleted_at`. A delete is final: later edits are ignored, and it shows as deleted. A message first seen already deleted is stored as deleted, with no tags. |
| Reactions, read counts | Send the message again with the same `version`: these update without counting as an edit. |
| Replies, threads | `reply_to` and `thread_root` are other messages' `source_message_id`. |
| Mentions | Resolve them to person refs in `mentions`; `mentions_all` for @all/@here/@everyone; `mentioned_groups` for team names. NexusAI also reads names in the text. |
| Rooms | Describe a room in `rooms` (name, `kind`: `direct`, `group`, `channel`, `notice`, `bot`). A message for a room not described yet makes it, named by its id; describe it later to rename it. A `bot` room is the person's chat with Posty's own bot: everything they write there asks Posty. |
| History | While you bring in what was there before the source was connected, set **`first_import: true`** on each batch. Its messages are stored and tagged, but start nothing and notify nobody, however new they are. Leave it out once you're live. |
| Anything else | Put it in `meta`. It's kept and shown, never dropped. |
| What NexusAI sent | When you ingest back a message NexusAI asked you to send, set **`client_id`** to the outbox item's id. It's marked sent, and it's never read as the person asking Posty (in a `bot` room that would make Posty answer itself). If you can't, NexusAI recognises it by the id the send returned or by its text (a quote may come first), but `client_id` is the sure way. A `client_id` that isn't one of the outbox's counts for nothing. |

## 4. What NexusAI does with it (so you know what not to do yourself)

- **Tags, decided without a model:** `from_me`; `mentions_posty` (the person starts a message
  with an agent's `@handle`, or writes in a `bot` room); `mentions_me` (someone names the person,
  but not a look-alike on their "not me" list); `mentions_my_team`; `mentions_all`. An edit's tags
  follow its new text.
- **The room's AI level**, set by the person: **Off** (the default: nothing runs by itself, and
  work that starts by itself, such as the Mail agent or a routine, can't read it; the person's own
  `@posty`, or asking in a chat, still works), **When I ask** (the person's own `@posty`, or
  typing in the room's chat, starts Posty with the room's latest messages), **Works for me**
  (someone naming the person is assigned to Posty to prepare; later).
- **What's old starts nothing.** A message from a first import, or sent before the source was first
  connected, or sent more than a day ago (`messages.wake_within_hours`) keeps its tags and unread
  mark, but starts no run and sends no notification. Several mentions of the person in one room in
  the same batch are one run. Sending a message again starts nothing again.
- **Notifications:** one per room per batch for mentions of the person or their team, never for a
  muted room.
- **The room's chat:** each room is a chat in NexusAI, titled after it, with the room's messages
  and Posty's answers among them. Its row on the Sessions page shows unread counts and, in words,
  what it was about until the person writes there again. Room text is other people's words, so in
  that chat tools that change things ask first.
- **Search:** plain text; `%` and `_` are taken as text. A search of only spaces finds nothing.

## 5. Sending (only with `send`)

1. An agent calls `messages_reply`. It's refused for a source without `send`, a room with AI off
   (unless the person asked), or a room set to be answered in NexusAI. Otherwise the person always approves it first.
2. Approved, it's put in `chat_outbox`, raised as the `message.outgoing` event, and written to
   `Home/messages/outbox/<source>/<id>.json` for plugins that watch a folder.
3. Your plugin sends it, then ingests the sent message back with `client_id` = that id.
   `messages.outbox` lists what's waiting and what's sent.

## 6. Checklist

- [ ] The source's `identity` is filled in, so "from me" is right.
- [ ] Inbox files are written as `.tmp`, then renamed.
- [ ] Every edit has a new `version` and an `edited_at`.
- [ ] Deletes use `deleted_at`, not removal from your feed.
- [ ] Messages NexusAI sent come back with `client_id`.
- [ ] Batches of history have `first_import: true`; live ones don't.
- [ ] Mentions are resolved to person refs where the messenger knows them.
- [ ] No polling or connection inside NexusAI: it lives in your process.
- [ ] Without `send`, you never send anything.

## 7. Testing a source

- `backend/tests/fake_messages.py`: a fake source over either transport, with Knox-like and
  Telegram-like capabilities.
- `backend/tests/message_worlds.py`: three made-up worlds (personal, developer, manager) loaded
  into the test instance through the real API, with planted facts and an answer sheet.
  `make test-messages WORLD=developer`, then `make test-say ROOM="release-4.2" TEXT="@posty …"`.
- `backend/tests/test_messages.py` and `test_messages_scenarios.py` hold the rules above as tests:
  replays, concurrent batches, late edits, deletes, bad files, Posty's own replies, muted rooms,
  look-alike names.
