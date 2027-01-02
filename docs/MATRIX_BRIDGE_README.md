# Connecting an external Matrix message bridge

This is the connection contract implemented on `codex/team-rooms-plan`. The external bridge
collects messages from a source messenger, maintains its own database and exposes a local
Matrix Client-Server HTTP API. It may instead populate an existing local Matrix homeserver.
NexusAI does not open the bridge database or require a particular database path/schema.

```text
Source messenger → external bridge + database → Matrix HTTP API
                                                    ↓
                                   NexusAI authenticated sync reader
                                                    ↓
                                     NexusAI local cache → UI + Posty
```

## 1. Prepare and start the bridge

Keep the entry script and all its companion `.mjs`, configuration and dependency files together.
Install dependencies and perform any build steps required by that bridge, then launch its entry
script with Node. The specific command and arguments belong to the external bridge; NexusAI
does not provide a production messenger collector in this branch.

The bridge must keep running, persist events and sync cursors across restarts, and serve its
Matrix API on a numeric loopback origin, for example `http://127.0.0.1:8462`.
The current reader rejects remote hosts, `localhost` hostnames, credentials in URLs and URLs
with paths, queries or fragments. The port is configurable, not fixed to 8462.

This is a background message service, not an MCP stdio server. Do not register an ordinary
bridge entry script as an MCP connector unless it actually implements MCP. Automatic installation,
dependency setup, process supervision and restart of external bridges are not implemented yet.
Start and supervise the bridge separately.

## 2. Write a handoff file

The bridge should provision a token for the exact connected Matrix account. Write the token
alone into a private file, and write a JSON handoff alongside it. Example `handoff.json`:

```json
{
  "homeserver_url": "http://127.0.0.1:8462",
  "person_user_id": "@mahesh.yadav:company.example",
  "person_access_token_file": "person.token",
  "source_id": "company-messenger",
  "source_name": "Company messages",
  "agent_user_ids": []
}
```

These identities are examples: use the IDs supplied by the real bridge. `source_id` must match
`^[a-z][a-z0-9-]{1,39}$`. Keep it stable on restart. Use a new source ID when switching the
homeserver URL or owner identity, so existing cursors and history cannot be mixed.
`agent_user_ids` is optional; list only accounts that belong to an agent. Posty sends as the
person, so with no separate Posty account the list stays empty. Never put the person's own id in
it: NexusAI ignores it there and logs a warning.

A relative token path resolves against the handoff file's directory. Use owner-only access
(for example mode `0600` on macOS/Linux, equivalent ACLs on Windows). Never commit the token.
NexusAI sends it as `Authorization: Bearer <token>` to the local API, verifies `/whoami` against
`person_user_id`, and refuses to import under a different account.

## 3. Connect NexusAI

Put the handoff file in the `messengers` folder of the NexusAI Home, one file per bridge, e.g.
`Home/messengers/company.json`. NexusAI watches that folder (file events, no polling):

- **New file:** that bridge connects.
- **File changed** (new agent IDs, token path or port), or its token file changed: it reconnects
  with the new values. Writing the same content again changes nothing.
- **File removed:** that bridge disconnects. Its rooms and history stay.
- **Bad file:** logged, that bridge stays disconnected, the others carry on.

Write the file as `<name>.tmp` and rename it, so it's never read half written. Each file needs
its own `source_id`. Several bridges can be connected at once.

The older environment variable still works for one handoff, read at startup:

```sh
export NEXUSAI_MATRIX_HANDOFF="/absolute/path/to/bridge/handoff.json"
```

Open Messages after startup. The first sync starts nothing and notifies nobody, however new its
messages; after it, only messages sent less than a day ago do. NexusAI verifies identity, syncs rooms and history, then continues
incremental syncing. The UI reads NexusAI's database/API; it does not contact the bridge directly.

## 4. Required Matrix endpoints

These are the endpoints the current NexusAI reader calls. Authenticate all of them, and enforce
the connected account's room access. Room and event IDs are URL-encoded in requests.

| Method | Path | Required behaviour |
| --- | --- | --- |
| GET | `/_matrix/client/v3/account/whoami` | Return the authenticated `user_id`. It must equal the handoff owner. |
| GET | `/_matrix/client/v3/sync` | Accept `since`, `timeout` and JSON `filter`; return `next_batch`, joined/left rooms, state and timeline events. The reader requests 100 timeline events and up to 10 seconds of long polling. |
| GET | `/_matrix/client/v3/rooms/{roomId}/messages` | Backfill limited timelines. Accept `from`, `dir=b`, `limit=100`; return newest-first `chunk` and an `end` cursor until history is exhausted. |
| POST | `/_matrix/client/v3/rooms/{roomId}/receipt/m.read/{eventId}` | Accept `{}` and record the owner's read receipt when NexusAI marks a room read. |

A minimal `/whoami` response is:

```json
{"user_id":"@mahesh.yadav:company.example"}
```

A minimal `/sync` envelope is:

```json
{
  "next_batch": "opaque-persistent-cursor",
  "rooms": {
    "join": {
      "!team:company.example": {
        "state": {"events": []},
        "timeline": {"events": [], "limited": false},
        "ephemeral": {"events": []},
        "account_data": {"events": []}
      }
    },
    "leave": {}
  }
}
```

The empty arrays above describe the shape, not usable room content. Initial sync must supply
room names (`m.room.name`), optional topics (`m.room.topic`) and member state (`m.room.member`,
with full user ID as `state_key`, `membership` and `displayname`). Subsequent syncs must include
state changes. Messages need stable `event_id`, exact `sender`, `type`, millisecond
`origin_server_ts` and `content`. Include a valid `prev_batch` whenever a timeline is limited.
Do not silently truncate history. Cursors are opaque to NexusAI and must remain usable on restart.

Example message event:

```json
{
  "event_id": "$source-message-123",
  "type": "m.room.message",
  "sender": "@ana:company.example",
  "origin_server_ts": 1797379200000,
  "content": {
    "msgtype": "m.text",
    "body": "@mahesh.yadav please review the release plan.",
    "m.mentions": {"user_ids": ["@mahesh.yadav:company.example"]}
  }
}
```

Populate `m.mentions.user_ids` from verified source-messenger mention IDs mapped to Matrix IDs.
Never infer a mention from a matching display name. The one exception is a DM, where people rarely add a structured mention: there
NexusAI itself reads `@` + one of the owner's names or ids (their Matrix name, and the names and ids
on their mention list, minus "Not you") as a mention, since only two people are in the room. A plain
name without `@` isn't one. NexusAI uses these full IDs internally and
renders the member's display name inline, for example **@Mahesh Yadav**.

Preserve replies/threads via `m.relates_to`, edit replacements via `m.replace` and `m.new_content`,
redactions via `m.room.redaction`, and reactions via `m.reaction`. Supply `m.receipt` ephemeral
and/or `m.fully_read` account-data events for read state. Only joined members should appear in
the current participant list. Attachments currently import metadata; media downloading is absent.

### Room kind, read-only rooms and profiles

NexusAI works out each room's kind, in this order:

1. A `com.nexusai.room_kind` state event (`state_key` `""`, content `{"kind": "direct" | "group" |
   "channel"}`): the bridge saying it outright wins.
2. **Direct:** the room is in the owner's `m.direct` account data (global `account_data` in
   `/sync`, `{user_id: [room_ids]}`), or the owner's member event has `"is_direct": true`.
3. **Channel:** the owner can't post (below), or `m.room.join_rules` is `public`.
4. **Direct:** no `m.room.name` and exactly two joined members. Its name is the other person's.
5. Otherwise **group**.

**Read only:** from `m.room.power_levels`. The owner can post when their level (`users[owner]`,
else `users_default`, default 0) is at least the level for `m.room.message` (`events`, else
`events_default`, default 0). A read-only room keeps everything local: nothing is sent, and
Posty answers in NexusAI.

**Profiles:** put a block in each `m.room.member` event's content. Every field is optional:

```json
"com.nexusai.profile": {
  "email": "ana@company.example", "department": "Sync platform", "dept_code": "SP-42",
  "role": "Lead", "company": "Company", "location": "Bangalore", "timezone": "Asia/Kolkata",
  "employee_id": "E1234", "nickname": "Ana", "user_type": "human"
}
```

`user_type` is `human` or `bot`; IDs in the handoff's `agent_user_ids` are always bots. The
standard `m.tz` in the member content is read as the time zone when `timezone` is missing.

Encrypted rooms are skipped (logged, the other rooms still sync): this reader has no Matrix
E2EE/decryption support.

### Sending (the runner's part)

NexusAI sends only when the person turned sending on (the source's `reply_where` is `source`, or
a room's own setting), and only what the person or Posty's mode allowed. Posty's messages start
with a `Via Posty · …` line unless that switch is off; Posty's thinking never goes out.

```
PUT /_matrix/client/v3/rooms/{roomId}/send/m.room.message/{txnId}
{"msgtype": "m.text", "body": "…", "m.relates_to": {"m.in_reply_to": {"event_id": "$…"}}}
→ 200 {"event_id": "$…"}
```

The runner must:

1. Send through the messenger's `sendMessage` action, as the token's owner.
2. Treat `txnId` as once-only: the same `txnId` again returns the first `event_id` and sends
   nothing. NexusAI retries with the same `txnId` after a failure.
3. Answer with an error status (4xx/5xx) when the messenger refused or failed; NexusAI marks the
   message failed.
4. Put the sent message in the next `/sync` like any other, with
   `"unsigned": {"transaction_id": "<txnId>"}` on it. That marks it sent in NexusAI and keeps it
   from being stored twice. NexusAI also recognises its message by the returned `event_id` or by
   its text, so an echo without the transaction id doesn't start Posty; still send the id, as text
   that the messenger changed, or a short text under another sender, can't be matched.
   If that echo hasn't come within 5 minutes of the `200`, NexusAI marks the message failed
   (with Retry, as the same `txnId`).

Read receipts (`POST …/receipt/m.read/{eventId}`) are the other outbound request.

**Deletions:** pass on every one, the person's own included, including for messages NexusAI sent:
an `m.room.redaction` naming the event id that `/sync` showed. NexusAI also accepts the id the send
returned, and a message handed back with `unsigned.redacted_because`.

## 5. Verify the connection

1. Check that the token's `/whoami` returns the configured owner.
2. Confirm that initial `/sync` returns real room/member state and existing messages.
3. Open Messages: verify room details, participant IDs, history and inline mentions.
4. Add a new source message: it must appear without reloading the page.
5. Mention a different account with a similar name: it must not count as the owner.
6. Restart the bridge and NexusAI: history must remain and messages must not duplicate.
7. Check that marking a room read updates the Matrix receipt.

Room triggers select the shared presets in Tool Permissions: Auto / YOLO, Plan, Confirm actions
or Custom. Direct owner requests default to Auto / YOLO; on-behalf mentions default to Plan
when that trigger is enabled. Connecting a bridge does not itself enable every room trigger.

## Local development reference

For a working, persistent fixture API and isolated NexusAI instance, follow
[the messenger demo instructions](MESSENGER_DEMO.md). The fixture is an unencrypted Matrix API
subset with corporate sample data, not a production homeserver or real messenger collector.

Implementation: [reader and handoff validation](../backend/src/nexusai/modules/messages/matrix.py),
[fixture HTTP service](../backend/tests/matrix_demo.py),
[reader tests](../backend/tests/test_matrix.py), and
[product plan](MATRIX_MESSAGING_PLAN.md).
