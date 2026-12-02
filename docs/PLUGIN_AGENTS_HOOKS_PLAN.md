# Plugin agents and hooks, as Anthropic does them

Status: plan, 2026-12-02. **Steps 1–3 built the same day** (see TODO 48); step 4 needs a mockup, step 5 (hooks) later, step 6 when the person says. Follows `docs/PLUGIN_FORMAT_PLAN.md` (the format) and `docs/BUILTIN_PLUGINS_SKILLS_PLAN.md` (skills that come with their tools).

## Why

A plugin is skills, MCP servers, agents and hooks. NexusAI uses the first two. A plugin's agents and hooks are read and shown as "not used here". Meanwhile our own agents are half in files and half in code: the Computer agent's tools are a list in `tools.py`, not in its file, and Posty can hand it work even when neither Browser nor Windows apps is added, so it would have no tools. The aim: an agent is defined by its file, as in Claude Code (its tools, servers, skills, model), it's live when what it needs is there, and Posty sees exactly the live agents and hands them work.

## How Anthropic does it (Claude Code docs, read 2026-12-02)

**Agent files** (`agents/*.md`): Markdown with frontmatter; only `name` and `description` are required. Fields: `tools` (allowlist; omitted means every tool the main conversation has), `disallowedTools` (applied first), `model` (`inherit`, an alias or a model id), `effort`, `maxTurns` (at the limit the result comes back marked partial), `skills` (each listed skill's full text is put in at start), `mcpServers` (names of servers already set up, or inline definitions), `hooks`, `permissionMode`, `memory`, `background`, `isolation`, `color`, `initialPrompt`. MCP tools are named `mcp__server__tool`, and `mcp__github__*` gives a server's every tool. If no `tools` entry resolves, the agent fails to start, with an error naming them.

**Delegation:** the main agent picks by `description` ("when Claude should delegate to this subagent"); "use proactively" in a description encourages it. The person can also name one (`@agent-plugin:name`). A subagent starts with a fresh context (its prompt is its body), works, and its result comes back to the main conversation, marked as its output.

**Plugin agents:** live in a plugin's `agents/`, named `plugin:agent`. For security, a plugin's agents may not use `hooks`, `mcpServers` or `permissionMode`; those are ignored at load. A plugin brings servers in `.mcp.json` and hooks in `hooks/hooks.json` instead. Agents are on or off with their plugin.

**Hooks** (`hooks/hooks.json`): handlers on events, among them `SessionStart`, `UserPromptSubmit`, `PreToolUse` (can allow, deny, ask, or change the input), `PostToolUse` (can add context or replace what the model sees), `Stop` and `SubagentStop` (can make it carry on), `PreCompact`, `Notification`, `SessionEnd`. Handler types: `command` (runs a program, the event as JSON on its input; exit code 2 blocks), `http` (POSTs the event), `mcp_tool` (calls a server's tool), `prompt` (asks a model once), `agent` (experimental). Matchers pick tools by name (`Edit|Write`, `mcp__github__.*`). Default time limits: 600 s for command, http and mcp_tool, 30 s for prompt. Command hooks run with the person's full rights.

## What NexusAI has today

- **Cards** come only from built-in plugins' `agents/*.md`: `name`, `description`, `model`, and our `nexusai` block (display name, handle, role, what it can do, lead, `mayAssignTo`, talks to the person, accepts, mascot, `readsUntrustedMail`).
- **Tools per agent** are in code (`tools.allowed_for`: the Brief writer, Routines agent, Mail agent, Computer agent), plus jobs one agent owns (`jobs.py`). Anyone else gets every tool. A limited set can name a whole server (`server:browser`, built 2026-12-02).
- **Hand-over:** Posty's prompt gets a table from the other agents' descriptions (`cards.handovers`) for those in its `mayAssignTo`. `team_assign` gives a task; the agent runs in its own chat; it reports with `team_close`; Posty checks it.
- **Installed plugins:** their agents, commands and hooks are read for the plugin's page and marked "not used here" (`installs.py`).

## The plan

### 1. An agent is its file

The agent's own fields decide its tools, servers, skills and model, for built-in and installed agents alike:

- **`tools`**, in Anthropic's words, mapped to ours: Claude Code's tool names where we have the same thing (`Read` → `read_file`, `Write` → `write_file`, `Edit` → `edit_file`, `Glob` and `Grep` → `list_files`, `search_files`, `Bash` → `run_command`, `WebSearch` → `web_search`, `WebFetch` → `web_fetch`, `Skill` → `load_skill` and `read_skill_file`), our own tool names, our jobs (`triage`, `brief`, `routines`…), and `mcp__<server>__*` or `mcp__<server>__<tool>` for a server's tools. A name with no match here is listed on the agent's page as "not available here".
- **`disallowedTools`**, applied first, as in Anthropic.
- **When `tools` is left out** (open question 1): Anthropic gives every tool. Leaning: the same for built-in agents, and for an installed plugin's agent too, since the tool door still applies the person's permissions, approvals and YOLO to every call.
- **`skills`:** each listed skill's text is put in at the start, as Anthropic does (our companion skills already come in with their tools).
- **`model`, `effort`, `maxTurns`:** `model` as today; `effort` passed to the model where it takes one; `maxTurns` caps the run's steps, and a run that reaches it reports what it did, marked as not finished.
- **Not used, as in Anthropic for plugin agents:** `hooks`, `mcpServers`, `permissionMode` in an agent file are ignored (a plugin brings servers in its `.mcp.json` and hooks in `hooks/hooks.json`), and listed on the page as such. `memory`, `background`, `isolation`, `color`, `initialPrompt` too, for now.
- **Our own fields stay under `nexusai`**, all optional for an installed agent: display name (else from `name`), handle (else `plugin-name`), role (else the description's first sentence), talks to the person (default no), accepts (default the team's: person, assign, ask, note), `mayAssignTo` (default none: an installed agent doesn't hand work on).
- **The built-in agents move their code lists into their files:** the Computer agent's `tools: [mcp__browser__*, mcp__windows__*, read_file, …]`, then the Routines agent and the Brief writer. `allowed_for` reads the file; what's left in code is only the Mail agent's triage run, which depends on how the run started.

### 2. Live means it can do its job

An agent is **live** when its plugin is on, its own switch is on, and every server its `tools` names is added and working. Otherwise it's **waiting**, with the reason in words ("Needs Browser or Windows apps: add one on Integrations"), or **off**.

- If an agent names several servers, any one of them is enough to be live, as long as it has at least one tool (Anthropic fails only when nothing resolves). Leaning: the same, so the Computer agent is live with Browser alone.
- Live is worked out from what's already known (plugins, switches, connector states), with no polling: a change to any of them is an event, and the team's list follows it.

### 3. Posty sees the live agents and hands them work

- **The hand-over table lists only live agents**, from their descriptions, as Anthropic picks by description. A waiting or off agent isn't offered, so Posty never hands work to an agent with no tools (the Computer agent gap).
- **Who Posty may hand work to:** today `mayAssignTo` names each agent. With installed agents, the lead may hand work to any live agent that accepts it (`accepts: assign`), so a new agent needs no change to Posty's file. Other agents keep their own `mayAssignTo`.
- **`team_assign` refuses** an agent that isn't live, saying why, so a stale plan can't send work into nothing.
- **The person can name one:** `@handle` in the chat, as today, and `@plugin:name` for an installed agent (Anthropic's naming).
- **Results** come back as now: the agent's report with `team_close`, which Posty checks before it counts. An installed agent that never calls `team_close` (a Claude Code agent doesn't know it) has its final answer taken as its report.
- **Its prompt:** the agent's body, our team block (who it works for, how to report), its skills, and the rules of the servers it uses (companion skills). Like Anthropic's, it starts fresh: the task is all it knows of Posty's chat.

### 4. Where the person sees them

- **The plugin's page** gets an **Agents** section, one row each: name, handle, what it does, Live / Waiting (why) / Off, and a switch. Tools it asked for that aren't available here are listed under it.
- **The team** (Agent channel page, `@` menu, hand-over rows) shows installed agents beside the built-in ones, marked with their plugin.
- **Integrations list:** a plugin's line says it brings agents, as it already says skills and servers.
- Mockup first for these.

### 5. Hooks (second step, after agents)

Hooks run code, so they come second, on the same review as anything that runs on this computer.

- **Events we can honour**, mapped to ours: `SessionStart` (a chat's run starts), `UserPromptSubmit` (the person sends a message), `PreToolUse` and `PostToolUse` (through the one tool door), `Stop` (a run ends), `SubagentStop` (an agent's task report), `PreCompact` (`/compact` or auto), `SessionEnd` (a chat is archived), `Notification` (a notice to the person). Others are listed as "not used here".
- **Handler types:** `command` and `http` first; `mcp_tool` (calls an added server's tool) next; `prompt` through the model gateway, counted in model use; `agent` not used.
- **What a hook can do,** as in Anthropic: on `PreToolUse`, allow, deny or ask, with a reason, or change the input; on `PostToolUse`, add context; on `UserPromptSubmit`, add context or stop the message; on `Stop`, make the run carry on (capped). Exit code 2 blocks; other failures don't, unless the hook says `onFailure: block`.
- **Safety:** a hook never weakens an approval: our own rules (sending asks, untrusted mail, Off) are applied after any hook's "allow", so a hook can make things stricter, never looser. Command hooks run from the plugin's kept files (as plugin servers do), with `${CLAUDE_PLUGIN_ROOT}` and `${CLAUDE_PLUGIN_DATA}`, a time limit, only the variables they declare, and every run in the log. A hook is off until the person turns it on, on the plugin's page, with what it runs shown.

## Steps

1. **Agent files read in full** (fields above, tools mapped, not-used fields listed), for built-in agents; the Computer agent's tools move into its file. No screen change.
2. **Live and waiting**: worked out from events; the hand-over table and `team_assign` use it (fixes the Computer agent gap). No screen change.
3. **Installed plugins' agents load** as team members, with defaults for our fields, an answer taken as the report, `@plugin:name`. Tests with a Claude Code plugin's agent file.
4. **The plugin page's Agents section and the team showing them**: mockup first.
5. **Hooks**: events and handler types above; mockup for turning them on.
6. **Real-model check** (when the person says): Posty handing a form to the Computer agent; an installed agent picked by its description.

## Decided (the person, 2026-12-02)

1. **An agent file without `tools` gets every tool**, as in Anthropic; the person's permissions, approvals and YOLO still apply to each call.
2. **Hooks later**: step 5 waits until installed agents are in use (TODO 48).
3. **Plugin agents work through Posty, as subagents**: they don't talk to the person on their own. The person can still call one directly with `@` in the chat.
