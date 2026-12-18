# Part 1: Matrix messaging and Posty acting for the person

Status: partially implemented, 2026-12-15. Companion to `KNOX_MATRIX_BRIDGE.md` and
`TEAM_ROOMS_PLAN.md`. See `MESSENGER_DEMO.md` for the runnable Matrix-backed fixture service,
configuration, data flow and verified behavior.

Implemented in this branch: messenger UI, a separate SQLite-backed Matrix API fixture service,
a backend Matrix reader with persisted sync/backfill, exact-ID owner/mention detection for Matrix
sources, edits/redactions/reactions/replies and read receipts. The demonstration identifies
`@mahesh.yadav:nexus.local` through `/whoami`; the UI reads app APIs backed by the imported cache.
Posty uses the configured real model by default; scripted walkthroughs are optional.
Room controls persist independent @Posty/@you triggers and references to the shared Tool Permissions presets.
Tool Permissions defines Auto / YOLO, Plan, Confirm actions and Custom in one backend catalog
(`agent/policy.py`); Settings and room menus query `permissions.modes`. Rooms never define modes.
Existing `auto` / `plan` room choices retain their stable IDs. Legacy global YOLO maps to Auto;
legacy non-YOLO granular settings map to Custom. Selecting Custom explicitly unlocks granular edits. Plan removes
mutation tools and enforces read-only actions even under global YOLO; descendants inherit the cap.

Pending: real Knox bridge/homeserver validation, encryption/media/full SDK support, configurable
custom execution profiles, full delegation support in Plan and agent team rooms. The current backend
reader and continued cache reuse differ from the older frontend-SDK/retirement proposal; this is
documented in `MESSENGER_DEMO.md`.

## Outcome and boundary

Closed messengers feed local Matrix through the separately supplied bridge. NexusAI is a
Matrix client, not a reader or writer of the homeserver database. It accurately presents human
rooms and starts the person's Posty under explicit, persisted rules. Part 2 adds agent-created
teams, project rooms and peer collaboration; Part 1 may reuse existing task delegation.

Keep the bridge contract's local-only networking, source database read-only access and existing
NexusAI model gateway. Knox is inbound-only: Matrix-local activity does not mean anything was
sent to Knox. Show a draft/copy/open-source action until a real sending integration exists.

## What exists in this worktree

- `modules/messages`: source-neutral ingest, rooms, timelines, edits, deletes, attachments,
  replies, tags and outbox. A backend Matrix reader now populates this cache; full frontend SDK support remains later.
- `messages/tags.py`: Matrix sources now use exact IDs and structured mentions only.
  Legacy non-Matrix sources retain their existing text/name matching.
- `agent/rooms.py`: room sessions, explicit-owner invocation, a busy-room queue and recorded
  trigger decisions. Persisted room rules can start real Plan work on verified owner mentions.
  Legacy non-Matrix `works_for_me` assignments retain their earlier compatibility behavior.
- Room rules have independent `on_posty` / `on_me` switches and separate direct/on-behalf modes.
  Direct asks default to Auto (YOLO); enabled on-behalf work defaults to Plan.
- Each turn stores its resolved mode. Plan restricts available tools to reads/research/questions
  and refuses mutations at the guarded tool boundary, independently of global YOLO. Modes inherit
  through parent turns, and queued asks in different modes run separately. Custom profiles remain later.

## Identity and parsing

1. Verify the connected Matrix identity with the authenticated account (`/account/whoami`) and
   match it to the supplied handoff. Bind by full Matrix user ID, not display name or first name.
2. `from_me` means event sender equals that verified ID. Additional bridged identities require
   an explicit, trusted bridge mapping; never infer links from matching names or avatars.
3. A direct mention of the person requires their exact ID in `m.mentions.user_ids`, populated
   by the bridge from a source's structured mention. Do not fall back to text, HTML labels,
   quoted text or display names to start a job. Missing identity evidence means no auto-trigger.
4. Match Posty by its registered identity. Every message the owner types in a NexusAI room
   composer invokes their Posty; no @posty is required and there are no separate Human/Ask
   Posty composer targets. Record this as a trusted owner command, not a guess based on prose.
   Imported own-message history is not equivalent to typing a fresh command in NexusAI.
5. Preserve reply/thread relations, membership, source IDs and timestamps, attachments, edits,
   redactions and receipts. Display names are labels only. @room is distinct from a personal
   mention and does not grant permission to run on the person's behalf.
6. Ignore historical backfill, own-output echoes, reactions and bot/system events as new jobs.
   Persist the initial sync boundary so a restart does not turn history into fresh work.

Acceptance example: mentioning Mahesh Kumar's ID never starts Mahesh Hada's Posty, regardless
of shared first names, changed labels or a copied mention in a quote.

## Activation, execution and publishing are independent

Activation policy per person and room:

- `manual_only`: nothing starts from other people's messages; explicit owner invocation works.
- `verified_mentions`: an exact mention of the person can start Posty to prepare their work.
- Existing AI Off remains the default for autonomous access. Explicit owner invocation permits
  the scoped request. Muting notifications and disabling AI are separate controls.

| Trigger | Proposed execution default | Meaning |
|---|---|---|
| Owner types any message in a NexusAI room, or otherwise invokes their Posty | Auto (YOLO), selectable Plan or a user-defined profile | Owner-requested work; no @ required |
| Another member mentions the owner's exact ID | Plan | Prepare work for the owner, when enabled |
| General chatter, similar name, @room | No run | Human conversation only |

The owner confirmed on 2026-12-15: Auto IS YOLO, not a separate intermediate mode. Auto
(YOLO) is the direct-invocation default; Plan and user-defined profiles are selectable.
Every message they type in a room starts Posty.
There are no separate Human/Ask Posty composer targets. This does not itself authorise sending
the typed message or Posty's answer into the source messenger. Owner commands and any Matrix
echo must correlate to one job, never execute twice.

| Mode | Permitted behaviour |
|---|---|
| Plan | Read allowed context, search/research, analyse, delegate read-only research, produce local findings/drafts and proposed actions; no external sends or operational changes |
| Auto (YOLO) | Execute using existing YOLO confirmation behaviour within enabled tools and hard room/source/resource boundaries; the default for owner-requested work |
| User-defined profile | Owner-authored configuration and, where needed, policy code defining the allowed actions, confirmation rules and instructions |

Modes are named profiles, not a closed enum of three choices. Ship `auto` (YOLO semantics)
and `plan`; allow the owner to create, inspect, edit and select further profiles. A profile
defines its permissions, confirmation rules, delegation restrictions and model instructions.
Support user-authored policy code through an explicit local extension interface; its format
and loading mechanism are implementation choices still to be specified. Treat code as an
owner-installed extension, never code supplied by a room message or an agent-generated edit.
Validate profiles, version changes and record the resolved profile on each job. Instructions
describe behaviour; backend checks enforce its action permissions. Unknown or invalid profiles
must not silently fall back to Auto. Custom profiles need not form a linear permission order;
delegated work is limited by the intersection of applicable parent and child permissions.

Plan may persist its own job, draft and artifact records. That does not authorise edits to
business data, repositories, calendars, messages, settings, credentials or external systems.
Research may use approved search/model services through NexusAI; it does not publish drafts
or change systems. Generic commands and mixed-effect tools require an enforced read-only
execution surface in Plan, or are unavailable. A prompt saying "read only" is insufficient.

A mention is a request to the person, not authority from the sender to use the person's tools.
Keep caller identity, owner identity, trigger event and mode distinct. Only the owner can approve
execution, promote Plan to Auto, or change their stored policy. External room prose cannot.

Resolve policy at job creation and record its version. Descendants inherit the same or narrower
cap: Plan cannot bypass its restrictions through team_assign, plugins, routines or global YOLO.
Queued jobs re-check current access before execution. Downgrades/revocations take effect before
the next tool action; upgrades require an owner action, never silently promote existing work.

Publishing is separate: internal draft/result, local Matrix message, and source-messenger send
are different destinations. A mode change cannot manufacture a missing source send capability.

## Persistence and job contract

Use NexusAI's backend database as the authority for execution policy and jobs. Scope room
policy by `(owner Matrix ID, homeserver/account, room ID)`, not room ID alone. Store defaults
for explicit invocation and mention-triggered work separately, with per-room overrides and an
explicit per-job override. Record resolved values so "why did it run?" is answerable.

Private room presentation preferences may later sync through Matrix account data. Do not put
personal mode choices, approvals, secrets or private findings in shared room state. Any such
sync is an adapter around one policy authority, not a second independently writable truth.

Minimum room job record:

```text
id, owner_id, room_id, trigger_event_id, trigger_event_version
trigger_kind (owner_request | verified_mention), sender_id
thread_root, task_id, session_id, parent_job_id
requested_mode, effective_mode, policy_version
status, summary, result_ref, created_at, updated_at
```

Use stable event identity and a durable processing record for idempotency, including replay and
restart. Edits update/reassess the existing obligation rather than blindly start another one.
Redaction prevents new work; if work started, surface that its source was removed and stop or
request owner direction as appropriate. Do not claim completed external actions were undone.
Each delegated task belongs to its room job and carries the policy cap and origin. Don't merge
jobs from different triggers/modes merely because they share the same room session.

## Room management and clean presentation

- Rooms list: name/avatar, source, unread/verified-mention counts, connection state, last-human
  activity, pin/mute/archive, and Posty working/needs-you indicator. Respect room membership.
- Room: accurate human timeline with replies/threads, attachments, edits and deleted markers;
  search, pagination, members, read state and clear sync/reconnect errors.
- Posty appears as one compact activity item attached to the triggering message/thread:
  `Queued`, `Reading`, `Researching`, `Working`, `Needs you`, `Ready`, `Failed`, `Stopped`.
  These labels derive from real job/run state; never display fake activity.
- Collapse Posty's details by default. Expand for findings, citations, proposed actions,
  delegated tasks and actual tool history. Do not expose private model reasoning.
- Keep findings and status private to the owner in NexusAI by default. In-room display does
  not imply posting a message visible to every Matrix member. Explicitly sharing a result is
  a separate action. Collapse is a NexusAI presentation choice, not a Matrix-wide guarantee.
- Useful actions: Ask Posty, choose mode for this job, review/execute a proposal, stop, retry,
  open task, copy draft/open original messenger, and room automation settings.
- Badge `Local only` where a source cannot send; never show Sent without transport confirmation.

## Build order and meaningful acceptance checks

1. Matrix client against a fake local homeserver/bridge: authenticated identity, one sync owner,
   checkpoint/reconnect, timeline accuracy, media and relation mapping. Define the single
   background execution owner so reopening UI tabs cannot duplicate jobs. Preserve existing
   history during migration; retire legacy ingest only after parity and explicit cutover.
2. Exact-ID triggers and durable decision logs; no autonomous execution for old/backfilled data.
3. Persisted room policies and per-job execution caps; complete mention-triggered preparation.
4. Existing task delegation integrated with inherited mode, safe queueing and owner approvals.
5. Room activity and collapsed result presentation; screen mockup approval before UI building,
   consistent with the existing team-rooms plan.

Acceptance must cover: same-name people, changed display names, forged textual mentions,
missing structured mentions, message edits/redactions, sync gaps/backfill, echo/replay/restart,
busy jobs with different modes, global YOLO while the room job is Plan, a write attempted by a
Plan descendant, owner promotion, permission revocation, reconnect recovery, and an inbound-only
source never claiming to have sent a reply. A new live verified mention in an enabled room
produces one Plan job, a real room activity indicator and one expandable evidence-backed result.

## Reference

- Matrix Client-Server API: https://spec.matrix.org/latest/client-server-api/
- Existing local bridge and handoff contract: `KNOX_MATRIX_BRIDGE.md`.
- Agent-team/project-room collaboration, later: `TEAM_ROOMS_PLAN.md`.
