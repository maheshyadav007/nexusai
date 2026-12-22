# NexusAI for other agents: one MCP server

Status, 2026-12-22: **step 1 being built; step 2 needs its mockup approved; the rest is a list to pick from.** This is MOD-5 in `FEATURES.md`, moved up from Later.

**Asked by the person:** internal agents should be able to connect to NexusAI's data and intelligence, over stdio, with the person choosing what each may read. Email reading comes first, and by default covers the mail Read by Posty. NexusAI will be running.

## 1. Shape

```
Internal agent ──stdio──> nexusai-mcp ──its own key──> NexusAI on 127.0.0.1 ──> what it's allowed
```

- **One server, `nexusai-mcp`, for everything offered.** Abilities come in groups (mail, then the others in §5). An agent sees only the tools of the groups switched on for it.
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

## 5. What could come next

Each is a group of its own, off until switched on. **Anything worked out from mail follows the mail limits:** a task, matter or note that came from a conversation the agent can't read isn't shown either.

1. **Intelligence:** what needs the person today, matters and where they stand, search by meaning.
2. **Planner:** tasks and reminders, to read; then to suggest one, which waits for the person to keep it.
3. **Messages:** rooms, chosen one by one.
4. **Documents.**
5. **Memory:** what NexusAI knows about the person. The most personal, so last.
6. **Ask Posty:** hand Posty a question or a job, under Posty's own permissions.

## 6. Steps

### Step 1. The server and email reading (no screen)

- Connections, keys, the MCP route, the permission check, the four tools, masking, the log, and the stdio program.
- Until step 2, a connection is made and changed with a command from the terminal.
- **Done when** a real MCP client over stdio, against a made-up mailbox, reads what's allowed; and tests that try to reach the rest all fail to: search, counts, folder names, guessed ids, a moved conversation, a Kept private one that names the person, too old, attachments off, a switched-off connection, a wrong key, and the key on the app's other API.

### Step 2. The screen (mockup first)

- Under Integrations: the connected agents, their limits, switch and log, and "Copy setup" with the lines to paste into the other agent.

### Step 3. The next group

- Picked by the person from §5.
