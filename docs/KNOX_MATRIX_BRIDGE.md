# Knox → Matrix bridge: brief and contract

Agreed 2026-12-10. Mail stays as it is. Messages come from the Knox Messenger database, are turned into a local Matrix server's rooms by a bridge, and NexusAI reads them as an ordinary Matrix client.

Two builders work from this one file and never need to talk:

- **Bridge side** (built separately, where the Knox database is): the Matrix server and the bridge. Part A.
- **NexusAI side** (this repo): a Matrix client that shows rooms and runs Posty. Part B.

The channel between them is the **Matrix Client-Server API, current stable spec** (https://spec.matrix.org/latest/client-server-api/). Part C pins every choice the spec leaves open. If the spec and this file disagree, the spec wins for wire format, this file wins for what is used. Neither side adds anything that isn't here without updating this file first.

---

## Part A: what the bridge side builds

### A1. Pieces

1. **A Matrix homeserver** on the same computer. Prefer **Tuwunel** (the stable successor of conduwuit, from the Conduit family: one Rust program, light). Fall back to **Synapse** (the reference server, AGPL, fine for internal use) only if Tuwunel can't run on the company laptop or pass the checks in A6, and say why. Conduit itself is blocked on the company network and still beta, so don't use it. First confirm the chosen server runs natively on Windows as a normal user, and check its license.
2. **The bridge**: a Matrix **Application Service** (https://spec.matrix.org/latest/application-service-api/) that reads the Knox database **read-only** and writes rooms and events into the homeserver.

### A2. Hard rules

- **Never write to the Knox database.** Open it read-only. If Knox holds a lock while running, read a copy.
- **Never send anything to Knox.** The bridge is one-way: Knox → Matrix. Events that NexusAI or Posty post into a room stay in Matrix and are ignored by the bridge.
- **Nothing leaves the computer, ever.** This is the first rule; anything that conflicts with it loses.
  - Homeserver and bridge listen on `127.0.0.1` only, never `0.0.0.0` or a LAN address.
  - Off: federation, registration, guest access, URL previews, remote media fetching, identity server, push gateway and push notifications, email or phone verification, TURN/VoIP, presence to other servers, telemetry and usage stats, crash reporting, update checks, `.well-known` lookups, room directory publishing.
  - Nothing is downloaded at run time. The server binary, the bridge and everything they need are installed once from files the person provides; no package manager, no auto-update.
  - No AI, bot, translation or integration features of the server or any library are used, even local ones that could call out. Model calls belong to NexusAI alone (Part B).
  - Any setting not listed here that could open a connection outward is turned off and noted in the test report.
  - Checked in A6 by watching every connection the processes open: the only allowed addresses are `127.0.0.1` and the Knox database file.
- **Windows company laptop, no admin rights.** Everything runs as the user, from a folder it is given.
- **Survives restarts.** It remembers what it has bridged and carries on from there. Bridging the same Knox message twice must never make two events.
- **Reacts to change, doesn't poll in a tight loop.** Watch the database file (or its WAL) for changes; a slow safety re-check (minutes) is allowed.

### A3. Identities

| Who | Matrix user ID | Notes |
|---|---|---|
| A Knox user | `@knox_<knoxUserId>:nexus.local` | Created by the bridge, display name and avatar from Knox |
| **The person using NexusAI** | `@knox_<theirKnoxUserId>:nexus.local` | Same namespace. The bridge posts their own Knox messages as this user, so "from me" is right. The bridge creates an **access token for this user** for NexusAI (A5) |
| Posty and other agents | `@posty:nexus.local`, `@<agent>:nexus.local` | **Not** created by the bridge. NexusAI creates them later through its own registration (Part B) |

`<knoxUserId>` is the Knox user's stable ID, lowercased, with characters outside `[a-z0-9._=-]` replaced by `_`. Server name is always `nexus.local`.

The bridge's namespace is `@knox_.*` users and `#knox_.*` aliases, both exclusive.

### A4. How Knox data maps to Matrix

| Knox | Matrix | Must |
|---|---|---|
| A room or chat | A room, alias `#knox_<knoxRoomId>:nexus.local` | `m.room.name`, `m.room.topic` if any, `m.room.avatar` if any |
| Room kind | `io.nexusai.room_kind` state event, content `{"kind": "direct" \| "group" \| "channel" \| "notice" \| "bot"}` | Direct chats also go in the person's `m.direct` account data |
| A chat the bridge can't send to | `io.nexusai.one_way` state event (empty key, content `{}`) | Loom then offers nothing that sends there |
| Members | `m.room.member` join for each, with display name | Leaves and joins as Knox has them |
| A text message | `m.room.message`, `msgtype: m.text`, `body` plain, `format: org.matrix.custom.html` + `formatted_body` when Knox has formatting | |
| A file or image | Upload to the media repo, then `m.file` / `m.image` / `m.video` / `m.audio` | Original file name and size |
| Reply to a message | `m.relates_to.m.in_reply_to.event_id` | Points at the bridged event of the Knox parent |
| Thread | `m.relates_to` `rel_type: m.thread`, `event_id` of the root, `is_falling_back: true` plus `m.in_reply_to` | Only if Knox has threads |
| Edit | New event with `rel_type: m.replace`, `m.new_content`, and `* new text` in `body` | Each Knox edit once, in order |
| Delete | Redaction of the bridged event | Final |
| Reaction | `m.reaction`, `rel_type: m.annotation`, `key` = the emoji | Removing a reaction = redact the reaction event |
| **Mention of a person** | `m.mentions.user_ids` with their Matrix IDs, **and** a pill in `formatted_body`: `<a href="https://matrix.to/#/@knox_x:nexus.local">Name</a>` | Use Knox's structured mentions; never guess from text |
| @all / @here / @everyone | `m.mentions.room: true` | |
| Mention of a team or group | `io.nexusai.mentioned_groups: ["<team name>", …]` in the content | No Matrix standard for this |
| Read state of the person | `m.read` receipt and `m.fully_read` for the person's user, at the last message they read in Knox | So unread counts match Knox |
| Original send time | **Always** `io.nexusai.origin_ts` (ms since epoch) in content. Also use the appservice `ts` query parameter if the server supports it | NexusAI sorts by `io.nexusai.origin_ts` when present |
| Knox's own message ID | **Always** `io.nexusai.knox_id` in content | For tracing and duplicates |

Knox fields with no row in this table are left out. If Knox has something important that doesn't fit, add a row here first (with a `io.nexusai.` field if Matrix has no standard).

### A5. Handoff to NexusAI

On first start the bridge writes `handoff.json` in its data folder (path given in its config):

```json
{
  "contract": "knox-matrix-bridge/1",
  "homeserver_url": "http://127.0.0.1:8448",
  "server_name": "nexus.local",
  "person_user_id": "@knox_mahesh.yadav:nexus.local",
  "person_access_token_file": "C:/…/person.token",
  "agent_registration_file": "C:/…/nexusai-agents.yaml",
  "bridge_status_url": "http://127.0.0.1:8449/status"
}
```

- `person.token`: the access token NexusAI uses as the person. Readable only by this user.
- `nexusai-agents.yaml`: a second Application Service registration with namespace `@posty:nexus.local` and `@agent_.*`, which NexusAI uses to create and act as its agents. Registered with the homeserver by the bridge setup.
- `/status`: JSON `{"state": "starting" | "backfilling" | "live" | "error", "rooms": n, "messages": n, "last_bridged_at": "…", "error": "…" | null}`.

### A6. Done when (the bridge side proves this itself)

Using a **fake Knox database with the real schema** (made-up names and text, kept with the bridge's tests):

1. Every room, member, message, file, reply, thread, edit, delete, reaction, mention and read state in the fake database appears in Matrix as in A4. Checked by a script that reads back through the Client-Server API as the person.
2. A message the person wrote in Knox shows `sender` = the person's user.
3. Restarting the bridge mid-way, or replaying the same rows, makes no duplicate events.
4. A new row in the fake database appears in Matrix within 5 seconds, without restarting.
5. **No connection leaves the computer** during all of the above (checked with the OS's network tools, written into the test report).
6. The Knox database file is byte-for-byte unchanged afterwards.
7. Runs on Windows as a normal user from a given folder; one command starts the server and the bridge; one stops them.

Deliver: the code, the run and stop commands, the fake database, the test report, and a `sync-sample.json`: the person's full `/sync` response after loading the fake database, with nothing secret in it.

---

## Part B: what NexusAI builds (this repo)

- **Same first rule: nothing leaves the computer.** The client talks only to `homeserver_url` from `handoff.json`: no server discovery, no identity server, no URL previews, no outside avatars or fonts. Media comes from the local server only.
- **Only NexusAI's own code talks to a model.** The homeserver, the bridge, `matrix-js-sdk` and any other open-source part never call a model, a bot service or any outside API, even if they offer it (no AI features, bots or integrations inside them).
- **The one exception is the model.** When Posty reads a room, those messages go to the chosen model (company ChatGPT, Claude or Gemini) through NexusAI's one model door (masking, logging). That's why a room's AI level is **Off by default**: no Knox message reaches a model unless the person turns a room on or asks Posty themselves. A local model removes even this.
- Reads `handoff.json`, connects as the person with `matrix-js-sdk`, and keeps one `/sync` running (the server pushes changes; no polling of our own).
- Shows rooms in its own Messages page, in its own look. Unread and mention counts come from the server (`unread_notifications`, `highlight_count`), not our code.
- Posty joins rooms as `@posty:nexus.local` through `nexusai-agents.yaml`. Posty's answers stay in Matrix only (they're never sent to Knox), and the room's AI level still decides when Posty acts.
- Built and tested against **our own fake bridge**: a small script that loads the existing message worlds (`backend/tests/message_worlds.py`) into a local homeserver following Part A4 exactly, so NexusAI can be finished before the real bridge arrives. Swapping in the real bridge is then only a different `handoff.json`.
- The current messages core (`messages.ingest`, inbox folder) is retired once this works.

## Part C: open points (decide before building)

1. The company open-source office: OK for the chosen homeserver (Tuwunel, or Synapse under AGPL for internal use)?
2. IT's OK to read the Knox database and keep a copy in the local Matrix server.
3. The homeserver's database is not encrypted. Acceptable only if the laptop's disk is (BitLocker). Otherwise decide where the server's data folder lives.
4. Sending into Knox: not possible from the database. Replies open Knox until a Knox send API exists.
