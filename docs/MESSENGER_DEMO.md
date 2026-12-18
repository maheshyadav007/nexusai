# Matrix-backed corporate messenger demo

The source is a **separate SQLite database served over Matrix Client-Server HTTP endpoints**.
NexusAI never opens that database. Its Matrix reader authenticates, fetches `/whoami`, reads
`/sync`, backfills `/rooms/{room}/messages`, and keeps a local cache for the existing messenger UI.
The browser does not import fixtures or know the source database schema.

```
Matrix fixture database → Matrix HTTP API → NexusAI Matrix reader → local cache → app API → UI
```

The fixture service seeds the existing developer/manager scenarios as Matrix state and events:
**22 rooms and 1,099 messages**, plus any live messages added afterward. Cases include releases,
incidents, hiring, customer escalation, approvals, leave, manager updates, 1:1s and ordinary chat.
Posty uses the real configured model by default. Connect ChatGPT in Settings → Models and
select a model. Questions, tools, run states and controls use the NexusAI agent runtime.
The optional `--scripted` flag enables labelled deterministic UI walkthroughs.

## Identity and source data

- Owner: `@mahesh.yadav:nexus.local` (localpart `mahesh.yadav`). The fixture service's `--user`
  option determines it; the production reader contains no person's name or ID.
- Authentication: random bearer token, hashed in the source DB; the user's token file is mode
  `0600`. The handoff supplies its location. Tokens are never sent to the browser or logged.
- NexusAI checks `/whoami` against the configured owner before importing anything.
- `from_me` compares the exact Matrix sender ID. Text, display names and handles cannot claim it.
- Mentions use `content.m.mentions.user_ids`. Same first names, name lookalikes, plain `@name`
  text and forged display names cannot produce a verified mention.
- A dedicated Identity verification room includes Mahesh Kumar with display name Mahesh Yadav,
  a mention of Kumar, and a genuine structured mention of the owner.
- Replies/threads, edit replacements, redactions, reactions, attachment metadata, member names
  and room names come from Matrix events. Only the original author can replace a message.
- Raw events, member/room state and `next_batch` are persisted. A failed import does not advance
  the cursor; replay does not duplicate messages. Read receipts travel back to Matrix.
- The generic public `messages.ingest` endpoint refuses a Matrix-owned source; it is populated
  only by the authenticated Matrix reader.

## Start the isolated demo

From the repository root, start the Matrix fixture service:

```sh
uv --directory backend run python tests/matrix_demo.py --port 8462 --user mahesh.yadav
```

It writes these files under `.test-instance/matrix-demo/`:

- `matrix.db`: source database, with rooms, users, events, receipts and transactions.
- `handoff.json`: server URL, exact owner ID, source label and token-file location.
- `person.token`: local credential (never commit or share).
- `scenarios.json`: demo room IDs and counts; used only to choose walkthrough rooms.

In a second terminal, start NexusAI's demo backend:

```sh
uv --directory backend run python tests/messenger_demo.py
```

It reads `NEXUSAI_MATRIX_HANDOFF`, defaulting to the file above, and uses its own isolated Home
at `.test-instance/messenger-demo/home`. The normal user Home and accounts are untouched.
Live mode archives previous scripted walkthroughs and preserves real conversations. It does not
start model work until asked. Add `--scripted` to create the four deterministic walkthrough jobs.

In a third terminal, from `frontend`:

```sh
NEXUSAI_NEXT_DIR=.next-messages \
NEXUSAI_APP_DATA="$PWD/../.test-instance/messenger-demo/app-data" \
NEXUSAI_DESKTOP_BACKEND_URL=http://127.0.0.1:4162 \
NEXUSAI_ALLOWED_ORIGINS=http://127.0.0.1:4062 \
npx next dev -p 4062
```

Open http://127.0.0.1:4062/messages. Imported rooms show their names; internal source labels are omitted.
For an external bridge, see [the setup and endpoint README](MATRIX_BRIDGE_README.md).
The standard backend also supports a handoff: set `NEXUSAI_MATRIX_HANDOFF` before starting it.
Changing to another server or owner requires a new `source_id`, preventing cursor/cache mixing.

| Room | Walkthrough |
| --- | --- |
| release-4.2 | Owner's source message, colleague's quoted reply, private request and expandable review |
| sync-platform-team | Completed private action list covering approvals, dependencies and team cover |
| zentrix-escalation | Active scripted turn, Working indicator and Stop control |
| hiring-sync-backend | Pending `ask_user`, choices/custom answer and Waiting for you indicator |
| Identity verification | Exact Matrix IDs versus matching names; live owner messages arrive on the right |

In optional scripted mode, the working provider streams for up to 15 minutes or until Stop.
In default live mode, Posty uses the configured model and real tools. The Matrix service itself
contains no AI provider or agent code.

## Verification

From `frontend`:

```sh
node scripts/capture-messenger-demo.mjs
node scripts/verify-matrix-demo.mjs
```

The first captures the scripted walkthroughs (start the backend with `--scripted` for these),
with no intercepted API responses.
The second sends a **new event through Matrix's HTTP send endpoint**, keeps the browser open,
waits for the message to arrive without a reload, checks its exact sender and `from_me` flag,
and rejects the same-display-name account. It writes `matrix-proof.json` and
`matrix-live-update.png` under `.test-instance/messenger-demo/screenshots/`. No token is included.

Backend tests additionally cover full history backfill, bearer authentication, exact-ID mentions,
incremental updates, transaction replay, edit authorship, reactions/redactions, persisted cursors,
restart, import failure recovery and configured-owner mismatch.

## Scope

This is a persistent **Matrix-compatible fixture service implementing the unencrypted API subset
used by the client**, not a full homeserver. Federation, end-to-end encryption, real media serving,
account registration/login, appservices and the Knox collector are not implemented. Encrypted
rooms produce a clear sync error; ciphertext is not treated as readable text. Matrix-local sends
remain local and do not reach Knox.

The client is currently a Python backend reader, rather than the matrix-js-sdk frontend proposed
in the earlier bridge brief. This keeps the access token and persistent sync state on the backend
beside the job runtime; the UI stays on its existing app APIs. Full SDK/E2EE integration is separate.

Existing non-Matrix source adapters remain supported. This demo does not retire the generic
messages module; it uses that module as the local cache. Room Plan/Auto modes and inherited enforcement are implemented; custom profiles and
agent-created team rooms remain planned.

Matrix format references: [sync and events](https://spec.matrix.org/v1.16/client-server-api/#syncing),
[structured mentions](https://spec.matrix.org/v1.16/client-server-api/#user-and-room-mentions).

## Messenger controls

Click a room avatar to inspect its topic and current joined participants. Names and readable
handles come from synced Matrix membership state; full IDs remain the internal identity keys. `messages_participants` gives
Posty the same roster through a read tool; source messages supplied to tools carry sender IDs
and structured mention IDs. The composer does not yet offer participant mention autocomplete.

Replies open in full by default, with optional manual folding. Room settings stay in the room
context menu; human messages offer Copy and Ask Posty. Room pins use pushpin icons.

Rows distinguish mentions of you and Posty. The top bar totals unread incoming messages with a
verified mention of either identity across all unarchived rooms (a message mentioning both counts
once). Read/deleted messages and your own messages do not count. Matrix references come from
`m.mentions.user_ids`; matching names and plain `@name` text alone do not count.

The room context menu's Posty submenu now has independent On @Posty and On @you checkboxes.
Off disables both source mention triggers; private direct requests remain explicit instructions.
Each trigger has Plan/Auto mode selection stored in `chat_rooms.posty_rules`. Matrix rooms default
to On @Posty, Auto for direct asks, and Plan when On @you is enabled. Legacy adapters keep their
old activation behavior until room rules are explicitly saved. Plan reads/researches and proposes
findings; it cannot write, send, run commands or delegate mutations. Unknown connector tools are
unavailable in Plan. Auto uses YOLO locally to the run without changing global permission settings.
The model remains the model selected for that chat or in Settings.
