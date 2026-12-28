# The Front desk: NexusAI for other agents

**Changed 2026-12-28** (the person's call). This is what holds where the text below differs:

- **It's called the Front desk** on the screen and in the setup (`front-desk`). The program is still `nexusai-mcp`, the key still `NEXUSAI_MCP_KEY` and `/api/mcp` still its route, so setups pasted before keep working.
- **Streamable HTTP beside stdio**, at `http://127.0.0.1:19573/mcp` with the key as `Authorization: Bearer`. One set of tools and one door for both: `modules/mcp_server/protocol.py` is the MCP side, `http.py` the HTTP one. Only POST, each request on its own.
- **A port of its own, 19573** (`[mcp] port`; the person's call, 2026-12-28), the same on every computer. `modules/mcp_server/network.py` listens there while an agent that's on has a key, with only `/mcp` on it. An app on another port than 4100 has it as far from 19573, so the test one on 4101 has 19574. It never moves to another port, since the setups name it. If another program has it, that's waited for (3 seconds) when the app starts, then every agent's row and page say so, and choosing Any machine is refused with the port's number. stdio finds the app by itself.
- **An agent is told what this is when it connects** (`protocol.py`: title, one line about it, instructions): what it's for, which tool to start with, what may be missing and why, and how to read the answers. Under 2,000 characters, since some agents cut the rest off. Each tool and each input has its own description.
- **This computer only, unless an agent is set to Any machine** (`network` on the connection, off at first; the person's call, 2026-12-28). It listens on 127.0.0.1, and on every address only while an agent that's on allows it. Each agent still needs its key, one set to this computer is refused from elsewhere, and so is anything a web page sends. It isn't encrypted, which the screen says. Its setup names this computer's address, so it has to be copied again if that changes.
- **The app's own port has it too** (`/mcp`), for setups copied before 19573. There a caller from another machine is refused, even when the app was started open to the network, and so is a page from another site (Host and Origin are checked, as the MCP specification asks).
- **The setup can be copied any time**, for either way. The key is kept in the encrypted database for that. One given out before has only its hash, so its setup shows after its next use, or a new key is made.

Status, 2026-12-22: **steps 1 and 2 are built; the rest is a list to pick from.** This is MOD-5 in `FEATURES.md` and PV-6 in `CORE_FEATURES.md`.

**Asked by the person:** internal agents should be able to connect to NexusAI's data and intelligence, over stdio, with the person choosing what each may read. Email reading comes first, and by default covers the mail Read by Posty. NexusAI will be running.

## 1. Shape

```
Internal agent ──stdio──> nexusai-mcp ──its own key──> NexusAI on 127.0.0.1 ──> what it's allowed
```

- **One server, `nexusai-mcp`, for everything offered.** Abilities come in groups (mail, tasks, then the others in §7). An agent sees only the tools of the groups switched on for it.
- **The stdio program holds no logic.** It passes calls to the running app and never opens the database, which is encrypted with a key that opens everything. If the app isn't running, it says so.
- **The app decides.** Every limit is checked in the backend on every call, so changing a setting works at once and the program can't widen it.
- **One connection per agent**, each with a name, a key, a switch and its own limits. Only a hash of the key is stored. The key opens the MCP route only, never the app's other API, and the app's own install token isn't used or accepted there.

## 2. What a connection may read

| Setting | When made |
|---|---|
| Mail | On |
| Tasks | On |
| Folders | Read by Posty, all of it |
| How far back | Everything. Can be 30, 90 or 365 days |
| Attachments and documents: names, and what they say | Off |
| The connection itself | On |

**Folders** (the person's call, 2026-12-22): any can be shared, and only Read by Posty is at first.

- **Read by Posty** as a whole, folders added to it later included, or chosen folders in it.
- **Kept private** the same way: as a whole, later folders included, since the person picked it by name; or chosen folders in it.
- A chosen folder brings the ones inside it, and nothing beside it.
- **Sent, Archive, Drafts, Spam and Trash**, each by itself.

Rules:

- **Kept private wins.** A conversation filed in a Kept private folder that isn't shared stays hidden, even when Sent, Archive or another shared folder holds it too. So do its tasks. A reply that names the person lets Posty in, never another agent.
- **A folder shares its conversations; a place such as Sent shares only the emails in it.** The person's own replies come with a readable conversation, and with archived mail.
- **Drafts, Spam and Trash show only when chosen themselves**, also inside a conversation that can be read.
- Mail moved out of reach is gone for the agent on its next call.
- Something not allowed answers exactly like something that doesn't exist: in search, counts, folder names and guessed ids.
- In a conversation, messages older than the limit are left out.

### What step 1 settled

- **Archived mail counts as Read by Posty**, including Gmail's All Mail and imported PST files: archiving puts mail away, it doesn't make it private. Sharing Archive is for the rest: archived mail in folders of Read by Posty that weren't chosen. Mail the person sent that nobody answered needs Sent. Mail only in the server's own folders can't be shared.
- **A conversation in two folders** stays out if either is Kept private.
- **When part of a conversation is left out,** its count, dates, people and subject come only from the rest, and its summary, importance and status aren't given: they were worked out from all of it.
- **Folders that change:** a renamed one is followed. A deleted or merged one, or one moved to Kept private, stops being shared. A connection left with no folders reads nothing, not everything.
- **Search is by words.** It doesn't correct typing mistakes, since corrections come from the whole mailbox. Search by meaning belongs to the Intelligence group.
- **The log** is kept 30 days, and outlives its connection. Calls with a wrong key, a switched-off connection or over the rate (60 a minute each, `[mcp]` in `defaults.toml`) aren't in it.

## 3. Mail tools (read only)

| Tool | Gives |
|---|---|
| `list_folders` | The allowed folders, with counts of what's allowed |
| `search_mail` | Words, sender, dates; the search the app already has, best match first. `newest_first` gives only what has every word, newest first. Paged |
| `list_mail` | Newest first in a folder. Paged |
| `read_thread` | One conversation, newest first, paged back; attachment names only when attachments are on, each with its number |
| `list_documents` | The person's own documents and the files attached to mail it may read, newest first, or by words. Only with Attachments and documents on, and Mail on. Added 2026-12-28 |
| `read_document` | One of them, in parts, read as Posty reads it: scans and pictures go as pictures, which can't be masked. A file from an email opens only if its email may be read, by the same check. The person's own documents have no folder or date limit. Names and inputs are Posty's, so nothing changes for a connected agent when Posty's own tools replace these (`TODO.md` 92). Added 2026-12-28 |

Nothing sends, moves, deletes or marks as read. Lists also carry what NexusAI already worked out about a conversation: its summary, importance and whether it's waiting on the person.

## 4. Tasks tool (read only)

`list_tasks` gives accepted tasks, suggested ones or both, open or done, 20 to a page, accepted first. Each line starts with ACCEPTED by the person or SUGGESTED by NexusAI, not accepted by the person, then its status, due date, who asked, its conversation's id and its title. It can't add, accept, change or finish one. Reminders aren't part of v1.

**A task shows only if everything it came from may be read,** by the same check as the mail (`scope.sources`), and one that doesn't show isn't counted:

- **From an email:** that email may be read. When only the conversation is known, all of the conversation may be (a reply being written doesn't count).
- **In a matter:** every conversation in the matter may be read too.
- **From a room:** never, until rooms are offered.
- **Typed by the person, with no source:** always.
- **Made by an agent with no source,** such as one Posty added when asked in chat: left out, since nothing says what it came from.
- **With mail switched off,** the mail limits still decide, and the conversation's id isn't given.

Not given: a task's notes, and why it looks done, which can quote mail.

## 5. Safety

- **Masking:** what goes out passes the same sensitive-data rules as a model call, since the other agent sends it to its own model.
- **Untrusted text:** email text is marked as data, as it is for Posty. The other agent has to respect that; NexusAI can't make it.
- **Log:** each call is recorded with the agent, tool, what was asked, how many results and which conversations were opened. Never the text of the mail or a task.
- **Limits:** a page size and a rate per connection, so a looping agent can't slow the app.
- **What this doesn't stop:** a program running as the person can read the app's own files, the install token included. The limits hold for agents that use the MCP, not against a hostile program on the computer.

## 6. Setting one up

With NexusAI open, in Integrations, under Uses NexusAI: **Copy setup**. Or from a terminal:

```sh
nexusai-mcp add "Research agent" --folder Projects --days 90
```

From a checkout, that's `uv run nexusai-mcp …` in `backend/`. It prints what to paste into the other agent's MCP settings, with the full path of the program and the key, shown this once:

```json
{
  "mcpServers": {
    "nexusai": {
      "command": "/path/to/backend/.venv/bin/nexusai-mcp",
      "env": { "NEXUSAI_MCP_KEY": "nxa_…" }
    }
  }
}
```

Then:

```sh
nexusai-mcp list
nexusai-mcp change "Research agent" --all-folders --days all
nexusai-mcp change "Research agent" --kept HR --place sent --place archive
nexusai-mcp change "Research agent" --tasks off
nexusai-mcp change "Research agent" --switch off
nexusai-mcp log "Research agent"
nexusai-mcp remove "Research agent"
```

`--all-kept` shares all of Kept private, `--no-folders` nothing Posty reads, and `--no-kept` and `--no-places` take those away. `nexusai-mcp add --help` lists them all.

**Code:** the check is `Reach.where` in `modules/mail/scope.py`; the door (keys, rate, masking, log) is `modules/mcp_server/module.py`; the tools are `mail_tools.py` beside it, and `task_tools.py` too; another group is another file like them, a line in `GROUPS` and a switch. The program is `api/mcp_program.py`.

## 7. What could come next

Each is a group of its own, off until switched on. **Anything worked out from mail follows the mail limits:** a task, matter or note that came from a conversation the agent can't read isn't shown either.

1. **Intelligence:** what needs the person today, matters and where they stand, search by meaning.
2. **More of the planner:** reminders, to read; then to suggest a task, which waits for the person to keep it.
3. **Messages:** rooms, chosen one by one.
4. **Documents.**
5. **Memory:** what NexusAI knows about the person. The most personal, so last.
6. **Ask Posty:** hand Posty a question or a job, under Posty's own permissions.

## 8. Steps

### Step 1. The server, email reading and tasks (no screen): built 2026-12-22

- Connections, keys, the MCP route, the permission check, the tools, masking, the log, and the stdio program.
- A connection is made and changed with a command from the terminal, or on the screen (step 2).
- **Done when** a real MCP client over stdio, against a made-up mailbox, reads what's allowed; and tests that try to reach the rest all fail to: search, counts, folder names, guessed ids, a moved conversation, a Kept private one that names the person, too old, attachments off, a switched-off connection, a wrong key, and the key on the app's other API.
- **For folders:** each side as a whole and by folder, each place alone, and Kept private winning over all of them.
- **For tasks:** accepted and suggested told apart; each switch alone; and none shown or counted from a private, old, unchosen or deleted email, through a matter, from a room or from an unknown source.

- **Fixed 2026-12-23:** the preview in a list is the email's own words only. One with nothing but a quote used to show the quoted mail, which could be older than what's shared. And an app that closes after a newer one has started leaves the newer one's port, so agents still find it.

### Step 2. The screen: built 2026-12-22

- In Integrations: the **Uses NexusAI** group, an agent's page (Mail, Tasks, folders, how far back, attachments, Recent, Remove) and the sheet that connects one, as drawn in `output/nexusai-mcp-mockup/v1.png`.
- **Unticking one folder inside a ticked one** leaves the others ticked by name, so folders added later aren't shared. Nothing ticked but tasks connects it with Mail off.
- **Recent** shows the subject of a conversation it opened, looked up when the page is shown. The log itself still holds no mail.
- **Done when** an agent can be connected, narrowed to some folders, switched off and removed on the screen, and its key reads only what's ticked at each step (`PV-6` in `e2e/core/15-privacy.spec.ts`).
- **Left: the installed Windows app.** Its setup is `resources\python\python.exe -m nexusai.api.mcp_program`, and that path has the version in it, so an update breaks the other agent's setup until it's connected again. It needs a small launcher beside NexusAI's own, whose path stays, checked on Windows.
- **Not built:** replacing a lost key. Remove the agent and connect it again.

**Changed 2026-12-23** (the person's call, `output/nexusai-mcp-mockup/v2.png`):

- **One is ready from the start**, "My agent", with the limits in §2. It has no key until **Copy setup** (`mcp.connect`), so it reads nothing before that. Removed, it stays removed. A Home that already had connections doesn't get one.
- **Add makes "Agent 2"** and so on the same way (`mcp.prepare`) and opens its page. The three-step sheet is gone: one page makes and changes a connection.
- **Copy setup also shows the lines this once**, so a copy that failed loses nothing. Then the switch takes its place.
- **Its name** is changed by clicking it.
- **Folders** open in a menu beside each home, as in the sidebar.

### Step 3. The next group

- Picked by the person from §7.
