# NexusAI for other agents: one MCP server

Status, 2026-12-22: **step 1 is built; step 2 has a mockup (`output/nexusai-mcp-mockup/`) waiting for approval; the rest is a list to pick from.** This is MOD-5 in `FEATURES.md` and PV-6 in `CORE_FEATURES.md`.

**Asked by the person:** internal agents should be able to connect to NexusAI's data and intelligence, over stdio, with the person choosing what each may read. Email reading comes first, and by default covers the mail Read by Posty. NexusAI will be running.

## 1. Shape

```
Internal agent ──stdio──> nexusai-mcp ──its own key──> NexusAI on 127.0.0.1 ──> what it's allowed
```

- **One server, `nexusai-mcp`, for everything offered.** Abilities come in groups (mail, then the others in §6). An agent sees only the tools of the groups switched on for it.
- **The stdio program holds no logic.** It passes calls to the running app and never opens the database, which is encrypted with a key that opens everything. If the app isn't running, it says so.
- **The app decides.** Every limit is checked in the backend on every call, so changing a setting works at once and the program can't widen it.
- **One connection per agent**, each with a name, a key, a switch and its own limits. Only a hash of the key is stored. The key opens the MCP route only, never the app's other API, and the app's own install token isn't used or accepted there.

## 2. What a connection may read

| Setting | Default |
|---|---|
| Folders | Read by Posty, all of it. Can be narrowed to chosen folders, or a Kept private folder added by name |
| How far back | Everything. Can be 30, 90 or 365 days |
| Attachments | Off |
| On | On when made |

- A new folder under Read by Posty is included by itself. A new one under Kept private never is.
- **Folders decide, and nothing else.** Mail in Kept private stays out even where someone's reply names the person, which is an exception made for Posty only.
- Mail moved out of an allowed folder is gone for the agent on its next call.
- Something not allowed answers exactly like something that doesn't exist: in search, counts, folder names and guessed ids.
- In a conversation, messages older than the limit are left out.

### What step 1 settled

- **Archived mail counts.** Read by Posty means the inbox and what was archived from it, including Gmail's All Mail and imported PST files: archiving puts mail away, it doesn't make it private. Junk, Trash, unsent drafts, mail the person sent that nobody answered, and mail only in the server's own folders are left out. The person's replies inside an allowed conversation are shown.
- **A conversation in two folders** stays out if either is Kept private.
- **When part of a conversation is left out,** its count, dates, people and subject come only from the rest, and its summary, importance and status aren't given: they were worked out from all of it.
- **Folders that change:** a renamed one is followed. A deleted or merged one, or one moved to Kept private, stops being shared. A connection left with no folders reads nothing, not everything.
- **Search is by words.** It doesn't correct typing mistakes, since corrections come from the whole mailbox. Search by meaning belongs to the Intelligence group.
- **The log** is kept 30 days, and outlives its connection. Calls with a wrong key, a switched-off connection or over the rate (60 a minute each, `[mcp]` in `defaults.toml`) aren't in it.

## 3. Mail tools (read only)

| Tool | Gives |
|---|---|
| `list_folders` | The allowed folders, with counts of what's allowed |
| `search_mail` | Words, sender, dates; the search the app already has. Paged |
| `list_mail` | Newest first in a folder. Paged |
| `read_thread` | One conversation, newest first, paged back; attachment names only when attachments are on |

Nothing sends, moves, deletes or marks as read. Lists also carry what NexusAI already worked out about a conversation: its summary, importance and whether it's waiting on the person.

## 4. Safety

- **Masking:** what goes out passes the same sensitive-data rules as a model call, since the other agent sends it to its own model.
- **Untrusted text:** email text is marked as data, as it is for Posty. The other agent has to respect that; NexusAI can't make it.
- **Log:** each call is recorded with the agent, tool, what was asked, how many results and which conversations were opened. Never the text of the mail.
- **Limits:** a page size and a rate per connection, so a looping agent can't slow the app.
- **What this doesn't stop:** a program running as the person can read the app's own files, the install token included. The limits hold for agents that use the MCP, not against a hostile program on the computer.

## 5. Setting one up

With NexusAI open:

```sh
nexusai-mcp add "Research agent" --folder Projects --days 90
```

From a checkout, that's `uv run nexusai-mcp …` in `backend/`. It prints what to paste into the other agent's MCP settings, with the full path of the program and the key, shown this once:

```json
{
  "mcpServers": {
    "nexusai": {
      "command": "/path/to/backend/.venv/bin/nexusai-mcp",
      "args": [],
      "env": { "NEXUSAI_MCP_KEY": "nxa_…" }
    }
  }
}
```

Then:

```sh
nexusai-mcp list
nexusai-mcp change "Research agent" --all-folders --days all
nexusai-mcp change "Research agent" --switch off
nexusai-mcp log "Research agent"
nexusai-mcp remove "Research agent"
```

**Code:** the check is `Reach.where` in `modules/mail/scope.py`; the door (keys, rate, masking, log) is `modules/mcp_server/module.py`; the tools are `mail_tools.py` beside it, and another group is another file like it. The program is `api/mcp_program.py`.

## 6. What could come next

Each is a group of its own, off until switched on. **Anything worked out from mail follows the mail limits:** a task, matter or note that came from a conversation the agent can't read isn't shown either.

1. **Intelligence:** what needs the person today, matters and where they stand, search by meaning.
2. **Planner:** tasks and reminders, to read; then to suggest one, which waits for the person to keep it.
3. **Messages:** rooms, chosen one by one.
4. **Documents.**
5. **Memory:** what NexusAI knows about the person. The most personal, so last.
6. **Ask Posty:** hand Posty a question or a job, under Posty's own permissions.

## 7. Steps

### Step 1. The server and email reading (no screen): built 2026-12-22

- Connections, keys, the MCP route, the permission check, the four tools, masking, the log, and the stdio program.
- Until step 2, a connection is made and changed with a command from the terminal.
- **Done when** a real MCP client over stdio, against a made-up mailbox, reads what's allowed; and tests that try to reach the rest all fail to: search, counts, folder names, guessed ids, a moved conversation, a Kept private one that names the person, too old, attachments off, a switched-off connection, a wrong key, and the key on the app's other API.

### Step 2. The screen (mockup first)

- Under Integrations: the connected agents, their limits, switch and log, and "Copy setup" with the lines to paste into the other agent.
- **The mockup** (`output/nexusai-mcp-mockup/index.html`) calls them "Outside agents", since Agents is already the page for the app's own. The key can't be shown again, so "Copy setup" is the last step of adding one, and ⋯ has New key.
- **Backend still needed for it:** a command that replaces a key, and the subjects of the conversations opened, for the log.
- **The installed Windows app** (not a checkout) has the program but no `nexusai-mcp` command: it's `resources\python\python.exe -m nexusai.api.mcp_program`, with `NEXUSAI_APP_DATA` set to the app's data folder for the Beta build. That path has the version in it, so an update would break the other agent's setup. The screen's setup needs a path that stays, such as a small launcher beside NexusAI's own, before this is given to people on installed builds. It must not hand on `NEXUSAI_PORT`, which is new at each start there.

### Step 3. The next group

- Picked by the person from §6.
