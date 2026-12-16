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
  "agent_user_ids": ["@posty:company.example"]
}
```

These identities are examples: use the IDs supplied by the real bridge. `source_id` must match
`^[a-z][a-z0-9-]{1,39}$`. Keep it stable on restart. Use a new source ID when switching the
homeserver URL or owner identity, so existing cursors and history cannot be mixed.
`agent_user_ids` is optional; list only actual agent identities.

A relative token path resolves against the handoff file's directory. Use owner-only access
(for example mode `0600` on macOS/Linux, equivalent ACLs on Windows). Never commit the token.
NexusAI sends it as `Authorization: Bearer <token>` to the local API, verifies `/whoami` against
`person_user_id`, and refuses to import under a different account.

## 3. Connect NexusAI

Set this environment variable in the process that starts the NexusAI backend, then start or
restart that backend using your usual launcher:

```sh
export NEXUSAI_MATRIX_HANDOFF="/absolute/path/to/bridge/handoff.json"
```

On PowerShell:

```powershell
$env:NEXUSAI_MATRIX_HANDOFF = 'C:\path\to\bridge\handoff.json'
```

Setting it only for the frontend does not connect the reader. Changing the handoff requires a
backend restart. The current runtime supports one configured handoff/reader per backend instance.
Open Messages after startup. NexusAI verifies identity, syncs rooms and history, then continues
incremental polling. The UI reads NexusAI's database/API; it does not contact the bridge directly.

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
Never infer a mention from a matching display name. NexusAI uses these full IDs internally and
renders the member's display name inline, for example **@Mahesh Yadav**.

Preserve replies/threads via `m.relates_to`, edit replacements via `m.replace` and `m.new_content`,
redactions via `m.room.redaction`, and reactions via `m.reaction`. Supply `m.receipt` ephemeral
and/or `m.fully_read` account-data events for read state. Only joined members should appear in
the current participant list. Attachments currently import metadata; media downloading is absent.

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
   from being stored twice.

Read receipts (`POST …/receipt/m.read/{eventId}`) are the other outbound request.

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
