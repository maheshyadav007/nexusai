# Tools: fewer, clearer, and every read in parts

Status: plan, 2026-11-26, agreed in chat ("yes, go ahead"). **Built by 2026-11-28:** §1 paging, §3 skills found when needed, §4–5 the renames and merges, the new tools (web and news search, `web_fetch`, `search_files`, `run_app_command`), and §6 as decided on 2026-11-28 (a failure returns its actual error; wrong arguments say how to fix them). §4 (names and coverage) added 2026-11-27. To do 19, folding in To do 2. Built in steps, each with tests; tool names an eval or a skill uses are updated in the same step.

## Why

- 63 tools in the policy table, plus team, memory and skill tools. A weak model chooses better from fewer tools that each do one clear kind of thing. Anthropic's guidance on writing tools for agents says the same: consolidate, name clearly, return what's useful, and page long results with sensible defaults.
- Several reading tools can't read past their first part (`search_mail`, `list_mail`, `read_document`, `read_file`, `list_documents`). In a real run the agent read the same first part nine times.
- Every installed skill's description sits in every prompt (16 today), whatever the message is about.

## 1. Every read in parts

**Built 2026-11-27** (`paging`): `modules/agent/paging.py` holds the rule (20 rows a page, 18,000 characters a part, and the note with the exact next call). Lists take `page`: `search_mail`, `list_mail`, `semantic_search`, `search_documents`, `list_documents`, `list_folder`, `list_tasks`, `list_reminders`. Texts take `offset`: `read_document`, `read_file`, `list_memory`. `read_database` says when it stopped at 200 rows and how to read on with `LIMIT`/`OFFSET`. The same call with the same long answer gets "Same answer as the last time…" (`ToolFeedback` in `tool_errors.py`). Tests: `tests/test_paging.py`.

One rule for every tool that lists or reads:
- It takes a `page` (lists and searches, 1 is the first) or an `offset` (long text, in characters).
- Its answer ends with where it is and the exact next call: "Showing 21–40 of 134. search_mail with page=3 for more." or "Characters 0–20,000 of 84,000. read_document with offset=20000 for the next part."
- A sensible default size: 20 rows for lists, 20,000 characters for text, as today's cut-off.
- The same call twice in one run answers "Same as before: use page or offset to read further" instead of repeating it.
- A test walks every reading tool and checks it pages and says how.

Applies to: `search_mail`, `list_mail`, `semantic_search`, `search_documents`, `list_documents`, `read_document`, `read_file`, `list_folder`, `list_tasks`, `list_reminders`, `list_memory`, `read_database`. `read_thread` already pages (`skip_newest`) and stays as it is.

## 2. Merge overlapping tools

| Today | After | Notes |
|---|---|---|
| `propose_skill`, `propose_plugin`, `add_mcp_server`, `add_plugin_servers`, `create_plugin` | `install` (a link, a path, pasted settings, or a description to create from), `add_servers` | The kind is worked out from what's given; one-step rules as today |
| `list_plugins`, `remove_plugin`, `export_plugin` | `list_installed`, `uninstall`, `export_plugin` | `list_installed` covers plugins, servers and skills |
| `create_categories`, `update_category`, `merge_categories`, `reorder_categories`, `delete_categories` | `create_mail_folders`, `update_mail_folders` (with an `action`), `remove_mail_folders` | Changed 2026-11-27: create, update and remove stay apart (§4); `list_categories` becomes `list_mail_folders` |
| `search_mail`, `semantic_search` | `search_mail` with `by: words | meaning` | Meaning falls back to words when the model for it is off |
| `search_documents` (and documents in `semantic_search`) | `search_documents` with `by: words | meaning` | |
| `create_schedule`, `update_schedule` | `create_routine`, `update_routine`, taking a time, mail conditions or a check | The Routines agent can then set up every kind. Create and update stay apart (§4) |
| `remove_schedules`, `run_schedule` | `remove_routines`, `run_routine` | |
| `forget_memory` | `forget` | Changed 2026-11-27: `update_memory` stays its own tool, since creating and changing stay apart (§4) |

About 63 to about 45 at first count; §5 (2026-11-27) counts all 88 tools and lands at 86, since create and update stay apart. Old names stay accepted for one release as aliases that answer with the new name, so a run in flight, an eval case or a person's own skill naming an old tool still works and learns the new one.

## 3. Skills found when they're needed

**Built 2026-11-27** (`skills-on-demand`): with more than three skills besides the always-listed ones, the prompt lists only the three that share most words with the message (`skills.matching`, no model call) and `working-with-the-team` (`ALWAYS_LISTED`), then one line saying how many more there are and that `find_tools` finds them; `find_tools` lists skills that fit next to tools. With the four that ship, nothing changes. Matching is by words for now; the meaning index can replace it. Trade-off: once trimming starts, the skills lines change per message, inside the prompt's stable part, so the provider's prompt cache is used less. Tests: `tests/test_skills_on_demand.py`.

- No list of skills in the prompt; one line says skills exist and `find_tools` finds them.
- `find_tools` searches skills too and marks them: "Skill: brand-guidelines. Load it with load_skill."
- For each message, local search over skill descriptions (the `semantic` index, no model call) names the two or three closest in that run's prompt. Built-in skills an agent always needs (such as `working-with-the-team` for a hand-over) stay listed for that agent.
- A test: with 20 skills installed, Posty's prompt names at most three, and the right one for a test message is among them.

## 4. Names and coverage

Added 2026-11-27, at the person's request: a set with no overlaps that still covers everything. Proposal only; nothing is renamed until it's agreed.

### Where the names come from

- **Files, commands and the web: Claude Code and Codex.** Models are trained on these tool sets, so a weak model guesses their names right more often. We run on ChatGPT models, so Codex's names count as much as Claude Code's. Claude Code: Read, Write, Edit, Glob, Grep, Bash, WebSearch, WebFetch. Codex: shell, apply_patch, web_search. Where they agree, we use that name.
- **Mail: Gmail's own connector** (the one Claude uses), since it's built around threads as ours is: `search_threads`, `get_thread`, `create_draft`, `reply`, `forward`, `label_thread`, `trash_thread`.
- **Naming rules: Anthropic's guidance on writing tools for agents.** Merge overlapping tools, name each for what it does in plain words, keep one pattern throughout, group a family under one prefix (`team_…`), and page long results.
- **Not Littlebird:** it's a closed app, so its tool list can't be seen reliably. It's useful for seeing which actions it offers, not for names.

### What the frontier guides say (read 2026-11-27)

- **Anthropic, "Writing effective tools for AI agents"** (anthropic.com/engineering/writing-tools-for-agents): "More tools don't always lead to better outcomes"; "Make sure each tool you build has a clear, distinct purpose"; build tools around a whole job (`schedule_event` instead of `list_users` + `list_events` + `create_event`; `search_logs` instead of `read_logs`); namespace by prefix (`asana_search`, `jira_search`), and test the scheme, since "effects vary by LLM"; name inputs unambiguously (`user_id`, not `user`); errors that say exactly what to fix.
- **Anthropic, "Define tools"** (platform.claude.com docs): "Consolidate related operations into fewer tools … (`create_pr`, `review_pr`, `merge_pr`), group them into a single tool with an `action` parameter"; descriptions are "by far the most important factor in tool performance", three or four sentences each; prefix by service (`github_list_prs`).
- **OpenAI, function calling guide:** "Keep the number of initially available functions small", "fewer than 20 functions available at the start of a turn", the rest found through tool search; "Use enums and object structure to prevent invalid states"; "Combine functions that are always called in sequence"; "Don't make the model fill arguments you already know"; strict mode always on, flat arguments.
- **OpenAI, o3/o4-mini guide:** its own file example keeps create and update apart: `file_create` says "Do not overwrite existing files … use `file_update` instead". Under about 100 tools and 20 arguments each is "in-distribution".
- **OpenAI, GPT-5 guide:** a delete tool should have "a much lower threshold" for checking with the person than a search tool; at low reasoning, "disambiguating tool instructions to the maximum extent possible" matters most.
- **Nobody gives a rule for small models** beyond that last point. Both say: decide by testing on the model you run.

**What we take from it:** fewer tools, each with one clear purpose, and few shown at the start (we already show a short list and find the rest with `find_tools`). Make wrong calls impossible by the tool's shape, not by its description. So **creating and changing stay two tools**: the create tool has no `id` at all, so it can never overwrite, and the update tool requires one, so it can never add by mistake. That's OpenAI's `file_create` / `file_update` split and its "prevent invalid states" rule. **Every kind of change folds into one update tool** (rename, move, finish, reschedule, snooze, merge, reorder), which is Anthropic's "fewer tools with one purpose". **Removing stays its own tool**, because it's the one that asks first and has its own permission.

### The rules

1. **`verb_noun`, in the person's words.** The person says "folder", so mail tools say folder, not category. A file folder and a mail folder never share a name.
2. **One verb per kind of action:**

| Verb | Means | Shape |
|---|---|---|
| `search_` | find by words or meaning | takes `by: words \| meaning`; replaces `semantic_search`, `find_matters` |
| `list_` | browse what's there | paged |
| `read_` | open one thing | replaces `open_item` |
| `create_` | add new things | **no `id` field**, so it can't overwrite |
| `update_` | change existing things, any kind of change | **`id` required**; what to change as fields, or an `action` enum where changes differ in kind (merge, reorder) |
| `remove_` | delete or move to Trash | its own tool, its own permission; replaces `delete_` |

   Kept as they are because each says exactly what happens: `send_mail`, `run_command`, `ask_user`, `install`, `uninstall`, `remember`, `forget`.
3. **A family under one prefix** when it's a tool set of its own: `team_…`. A plugin's tools carry its own prefix (`mcp_<server>_…`).
4. **Jobs owned by one agent keep their own names** (`record_triage`, `update_brief`, `apply_mail_learning_answers`, `save_what_i_learned`, `read_feedback`). Only their owner sees them (`jobs.py`), so they don't crowd anyone else's list.
5. **Strict schemas, flat arguments, enums for choices**, and every answer says what happened ("Added …", "Changed 'Call Priya': date moved to Friday") so a mistake shows and can be undone.
6. **Old names stay accepted for one release** as aliases that answer with the new name (§2).

### Coverage: one tool per square

Rows are what the agents work on; columns are what they can do with it. Each square has one tool, or is empty on purpose with the reason. Two in one square is a repeat to merge; an empty square with no reason is a gap. Names in **bold** change; the old names are in brackets.

| Thing | Find | List | Read | Create | Update | Remove | Other |
|---|---|---|---|---|---|---|---|
| Mail | `search_mail` (+`semantic_search`) | `list_mail` | `read_thread` | — mail arrives | `update_mail` (file, flag, mark, archive) | `trash_mail` | `read_recipients` |
| Drafts | in `search_mail` | `list_drafts` | in `read_thread` | **`create_draft`** (`draft_reply`, `draft_forward`, new from `save_draft`; with `reply_to` or `forward_of`) | **`update_draft`** (changes from `save_draft`) | **`remove_drafts`** (`delete_drafts`) | `send_mail` |
| Mail folders | — | **`list_mail_folders`** (`list_categories`) | in `list_mail_folders` | **`create_mail_folders`** (`create_categories`) | **`update_mail_folders`** (`update_category`, `merge_categories`, `reorder_categories`; `action: rename \| set_rule \| priority \| merge \| reorder`) | **`remove_mail_folders`** (`delete_categories`) | |
| Mail rules | — | `list_rules` | in `list_rules` | **`create_rule`** (new from `save_rule`) | **`update_rule`** (changes from `save_rule`) | **`remove_rules`** (`delete_rules`) | **`set_sender_reading`** (`move_sender`) |
| Matters | **`search_matters`** (`find_matters`) | in `search_matters` | **`read_item`** (`open_item`, also tasks and reminders) | — the Mail agent links mail in `record_triage` | **`update_matter`** (new: `state: done \| open`, undoable) | — | **`list_open_work`** (`read_plate`) |
| Tasks | — | `list_tasks` | `read_item` | `create_tasks` | `update_tasks` (edit, finish, reopen, move date) | **`remove_tasks`** (`delete_tasks`) | |
| Reminders | — | `list_reminders` | `read_item` | `create_reminders` | `update_reminders` (reschedule, snooze, pause) | **`remove_reminders`** (`delete_reminders`) | |
| Suggestions | — | — | — | **`suggest`** (+`propose_task`, `propose_reminder`; `kind: task \| reminder \| note`) | — | — the person keeps or declines | |
| Telling the person | — | — | — | **`tell`** (+`notify_person`, with `interrupt: true`) | — | — | `ask_user` |
| Documents | `search_documents` (+documents in `semantic_search`) | `list_documents` | `read_document` | — the person adds them | `update_documents` (move, tag) | **`remove_documents`** (`delete_documents`) | `read_database` |
| Files | **`search_files`** (new: by name and text) | **`list_files`** (`list_folder`) | `read_file` | `write_file` | `edit_file`, `move_file` | **`remove_file`** (`delete_file`) | `run_command` |
| Web | **`web_search`**, **`news_search`** (new) | — | **`web_fetch`** (new) | — | — | — | |
| Memory | — | `list_memory` | in `list_memory` | `remember` | `update_memory` | **`forget`** (`forget_memory`) | `save_preference` (item 7, replaces `propose_preference`) |
| Panels | — | `list_panels` | in `list_panels` | **`create_panel`** (new from `save_panel`) | **`update_panel`** (changes from `save_panel`) | `remove_panels` | |
| Routines | — | **`list_routines`** (`list_schedules`) | in `list_routines` | **`create_routine`** (`create_schedule`; a time, mail conditions or a check) | **`update_routine`** (`update_schedule`: edit, pause, resume) | **`remove_routines`** (`remove_schedules`) | **`run_routine`** (`run_schedule`) |
| Integrations | — | **`list_installed`** (`list_plugins`) | in `list_installed` | **`install`** (`propose_skill`, `propose_plugin`, `create_plugin`), **`add_servers`** (`add_mcp_server`, `add_plugin_servers`) | — reinstall | **`uninstall`** (`remove_plugin`) | `export_plugin` |
| Skills | `find_tools` (finds skills too) | — | `load_skill`, `read_skill_file` | — through `install` | — | — through `uninstall` | |
| Team | — | `team_roster`, `team_inbox` | in `team_inbox` | `team_assign` | `team_message` | — | `team_close` |

**Left as they are:** `find_tools`, `ask_user`, `save_personal_prompt` (the first meeting's), and the owned jobs in rule 4.

**Count:** 88 today (65 in the permission table, 23 outside it). After: 80, and 86 with the six new ones (counted in §5). Inside OpenAI's "under about 100"; the list shown at the start of a turn stays short, under 20, with the rest found by `find_tools`.

**Not built in (2026-11-27):** company apps such as GitHub, Slack and Linear aren't built-in tools. Each is a plugin the person can install from a list in the app, the way other apps offer them, and its tools come with it. GitHub through the `gh` CLI is the first (TODO item 30).

### Gaps and questions

- **Matters can't be closed by an agent** today. `update_matter` with `state: done`, undoable and shown as "Done · Undo", fills it.
- **`update_mail_folders` with an `action`:** folder changes differ in kind (rename, merge, reorder), so they take Anthropic's `action` pattern inside the one update tool. Check on fake-model tests that a weak model fills `action` right; if not, merge and reorder become their own tools.
- **Reply and forward** fold into `create_draft` with `reply_to` or `forward_of`, as Gmail's connector's drafts work. Checked with fake-model tests, then an eval (ask first).
- **Decided 2026-11-27: read-only SQL for reads, `run_app_command` for changes, never SQL writes.** The person: "we need not break the flow"; handing over SQL writes would lose traceability.
  - **Reads:** `read_database` stays the fallback when no tool fits a question: one read-only SQL query, with the guide (TODO item 14) describing the tables. Today it runs on a connection that can't write, only on listed tables, one SELECT, 5 seconds, 200 rows (`run_read_only` in `work_tools.py`). Add matters, documents and memory to its tables (`READABLE_TABLES`), never secrets, sign-ins or the vault.
  - **Built 2026-11-27** (`app-commands`): `modules/agent/app_commands.py` holds the allowlist (28 commands: matters, a conversation's importance and extra folders, notifications, snoozing, PST imports, chats' names); `create_app` hands it the commands; the tool's description lists each with the fields it takes; a wrong input gets the fields back; the answer includes what the command returned, since a command can do nothing without failing (closing a matter that isn't there). Logged like any call. Tests: `tests/test_app_commands.py`. Not yet: `find_tools` listing app commands one by one (they're in the tool's description for now), and counting uses per command.
  - **Changes:** `run_app_command` (new) takes the name of one of the app's own commands, the same ones the screens send to `/api/commands/{name}` (about 176, registered with `@m.command` in each module), and its input. So a change goes through its module as if the person had clicked it: checked against the command's Pydantic contract, saved with its durable event in one transaction, shown on screen through SSE, undoable where the command is, and done on the mail server where it should be. Every call is logged as a tool call with the command name and input, and traced (`traceId`), so nothing is lost.
  - **Why not SQL writes:** a write there would skip the one door for changes: no event, so the screen and other modules never hear of it; no undo; nothing done on the mail server; thread columns and the search index left out of date; and no record of what was changed or why.
  - **Which commands:** an allowlist, not all of them. Never: anything that changes permissions or approvals (an agent must not loosen its own rules), secrets and sign-ins, model and provider settings, the Home folder, onboarding, desktop control, deleting accounts. Each allowed command has a permission like any tool (read, data, send, command), and the untrusted-content rule and approvals apply the same way.
  - **Finding them:** `find_tools` also finds app commands, with each one's input as a short schema, so the model sees only the two or three that fit. The guide (item 14) names them.
  - **It's a fallback:** when a dedicated tool exists, the tool is used (it has the better description and errors). A test that no allowed command duplicates a tool in the table above, and each use of `run_app_command` is counted, so a command used often gets its own tool.

### Done when

- Every square in the table has one tool or a stated reason; a test checks the table against the tools each agent is given, so a new tool must find its square.
- Old names answer as aliases for one release, and prompts, skills and eval cases use the new names.
- On fake-model tests, the agents pick the right tool for a set of plain requests at least as often as before the rename.

## 5. The full list, before and after

**Renames built 2026-11-27** (`tool-renames`): the 22 plain renames in the tables below (every row marked "renamed" except `propose_preference`, which waits for item 7). For one release an old name is answered with its new one (`RENAMED` in `tool_errors.py`), saved per-tool settings carry over (`load_permissions`), and the trace shows both. Prompts were updated except the Mail agent's, which names none of them and is hashed into its judgements. Merges and splits (`create_draft`, `update_mail_folders`, `suggest`, `tell`, `install`, `add_servers`, `search_*` with `by`) are still to do. Checked with `evals/tool_eval.py` before and after (`docs/EVALS.md`).

Added 2026-11-27. Every tool today (88) and what it becomes, by area. Proposal, as §4.

- **Change:** kept, renamed, merged (several into one), split (one into two), or new.
- **Permission:** the section on Settings › Permissions where it's set (`SECTIONS` in `policy.py`). That page puts every reading tool under Reading, so reading is one switch.
- **Asks first:** by default. "Outside Home" means only writes outside the NexusAI Home ask. After a chat has read mail, the untrusted-content rule still makes more ask (§2 of the approvals work, `tools.py`).
- **Who has it:** "Any" means any agent given it. A name means only that agent has it (`jobs.py`); others hand that job over.

### Mail

| Previous | New | Change | Permission | Asks first | Who has it |
|---|---|---|---|---|---|
| `search_mail`, `semantic_search` (mail) | `search_mail` (`by: words \| meaning`) | merged | Reading | No | Any |
| `list_mail` | `list_mail` | kept, pages | Reading | No | Any |
| `read_thread` | `read_thread` | kept | Reading | No | Any |
| `read_recipients` | `read_recipients` | kept | Reading | No | Any |
| `update_mail` | `update_mail` | kept | Mail | No | Any |
| `trash_mail` | `trash_mail` | kept | Mail | Yes | Any |
| — | `search_pst_files` | new (2026-11-27, TODO 39) | Reading | No | Any |
| — | `import_pst` | new (2026-11-27, TODO 39) | Mail | No | Any |
| — | `list_pst_imports` | new (2026-11-27, TODO 39) | Reading | No | Any |

### Drafts and sending

| Previous | New | Change | Permission | Asks first | Who has it |
|---|---|---|---|---|---|
| `list_drafts` | `list_drafts` | kept | Reading | No | Any |
| `draft_reply`, `draft_forward`, `save_draft` (new) | `create_draft` (`reply_to` or `forward_of`) | merged | Mail | No | Any |
| `save_draft` (change) | `update_draft` | split | Mail | No | Any |
| `delete_drafts` | `remove_drafts` | renamed | Mail | No | Any |
| `send_mail` | `send_mail` | kept | Sending | Always | Any |

### Mail folders and rules

| Previous | New | Change | Permission | Asks first | Who has it |
|---|---|---|---|---|---|
| `list_categories` | `list_mail_folders` | renamed | Reading | No | Any |
| `create_categories` | `create_mail_folders` | renamed | Folders and rules | No | Any |
| `update_category`, `merge_categories`, `reorder_categories` | `update_mail_folders` (`action: rename \| set_rule \| priority \| merge \| reorder`) | merged | Folders and rules | No | Any |
| `delete_categories` | `remove_mail_folders` | renamed | Folders and rules | No | Any |
| `list_rules` | `list_rules` | kept | Reading | No | Any |
| `save_rule` (new) | `create_rule` | split | Folders and rules | No | Any |
| `save_rule` (change) | `update_rule` | split | Folders and rules | No | Any |
| `delete_rules` | `remove_rules` | renamed | Folders and rules | No | Any |
| `move_sender` | `set_sender_reading` | renamed | Folders and rules | No | Any |

### Matters, tasks and reminders

| Previous | New | Change | Permission | Asks first | Who has it |
|---|---|---|---|---|---|
| `find_matters` | `search_matters` | renamed | Reading | No | Any |
| `open_item` | `read_item` | renamed | Reading | No | Any |
| `read_plate` | `list_open_work` | renamed | Reading | No | Brief writer |
| — | `update_matter` (`state: done \| open`) | new | Tasks and reminders | No, undoable | Any |
| `list_tasks` | `list_tasks` | kept, pages | Reading | No | Any |
| `create_tasks` | `create_tasks` | kept, no `id` | Tasks and reminders | No | Any |
| `update_tasks` | `update_tasks` | kept, `id` required | Tasks and reminders | No | Any |
| `delete_tasks` | `remove_tasks` | renamed | Tasks and reminders | No | Any |
| `list_reminders` | `list_reminders` | kept, pages | Reading | No | Any |
| `create_reminders` | `create_reminders` | kept, no `id` | Tasks and reminders | No | Any |
| `update_reminders` | `update_reminders` | kept, `id` required | Tasks and reminders | No | Any |
| `delete_reminders` | `remove_reminders` | renamed | Tasks and reminders | No | Any |

### Telling and asking the person

| Previous | New | Change | Permission | Asks first | Who has it |
|---|---|---|---|---|---|
| `suggest`, `propose_task`, `propose_reminder` | `suggest` (`kind: task \| reminder \| note`) | merged | — | No; waits for the person | Any (tasks and reminders from mail: Mail agent) |
| `tell`, `notify_person` | `tell` (`interrupt: true` to notify) | merged | — | No | Any |
| `ask_user` | `ask_user` | kept | — | — | Any |

### Documents

| Previous | New | Change | Permission | Asks first | Who has it |
|---|---|---|---|---|---|
| `search_documents`, `semantic_search` (documents) | `search_documents` (`by: words \| meaning`) | merged | Reading | No | Any |
| `list_documents` | `list_documents` | kept, pages | Reading | No | Any |
| `read_document` | `read_document` | kept, pages | Reading | No | Any |
| `update_documents` | `update_documents` | kept | Documents and memory | No | Any |
| `delete_documents` | `remove_documents` | renamed | Documents and memory | Yes | Any |

### Fallbacks (§4)

| Previous | New | Change | Permission | Asks first | Who has it |
|---|---|---|---|---|---|
| `read_database` | `read_database` | kept, more tables | Reading | No | Any |
| — | `run_app_command` (an allowed app command and its input) | new | that command's own | as that command | Any |

### Files and your computer

| Previous | New | Change | Permission | Asks first | Who has it |
|---|---|---|---|---|---|
| — | `search_files` (by name and text) | new, built 2026-11-27 | Reading | No | Any |
| `list_folder` | `list_files` | renamed | Reading | No | Any |
| `read_file` | `read_file` | kept, pages | Reading | No | Any |
| `write_file` | `write_file` | kept | Your computer | Outside Home | Any |
| `edit_file` | `edit_file` | kept | Your computer | Outside Home | Any |
| `move_file` | `move_file` | kept | Your computer | Outside Home | Any |
| `delete_file` | `remove_file` | renamed | Your computer | Yes | Any |
| `run_command` | `run_command` | kept | Your computer | Yes | Any |

### Web

| Previous | New | Change | Permission | Asks first | Who has it |
|---|---|---|---|---|---|
| — | `web_search` | new, built 2026-11-27 | Reading | No | Any |
| — | `news_search` | new, built 2026-11-27 | Reading | No | Any |
| — | `web_fetch` (open one page) | new, built 2026-11-27; only pages a search found or the person gave | Reading | No | Any |

### Memory, preferences and panels

| Previous | New | Change | Permission | Asks first | Who has it |
|---|---|---|---|---|---|
| `list_memory` | `list_memory` | kept, pages | Reading | No | Any |
| `remember` | `remember` | kept | — | No | Any |
| `update_memory` | `update_memory` | kept | Documents and memory | No | Any |
| `forget_memory` | `forget` | renamed | Documents and memory | No | Any |
| `propose_preference` | `save_preference` | renamed (item 7) | Documents and memory | No | Any |
| `save_personal_prompt` | `save_personal_prompt` | kept | Documents and memory | Yes | First meeting |
| `list_panels` | `list_panels` | kept | Reading | No | Any |
| `save_panel` (new) | `create_panel` | split | Documents and memory | No | Any |
| `save_panel` (change) | `update_panel` | split | Documents and memory | No | Any |
| `remove_panels` | `remove_panels` | kept | Documents and memory | No | Any |

### Routines

| Previous | New | Change | Permission | Asks first | Who has it |
|---|---|---|---|---|---|
| `list_schedules` | `list_routines` | renamed | Reading | No | Any |
| `create_schedule` | `create_routine` (a time, mail conditions or a check) | renamed | Routines | Yes | Routines agent |
| `update_schedule` | `update_routine` (edit, pause, resume) | renamed | Routines | Yes | Routines agent |
| `remove_schedules` | `remove_routines` | renamed | Routines | Yes | Routines agent |
| `run_schedule` | `run_routine` | renamed | Routines | No | Routines agent |

### Integrations and skills

| Previous | New | Change | Permission | Asks first | Who has it |
|---|---|---|---|---|---|
| `propose_skill`, `propose_plugin`, `create_plugin` | `install` (a link, a path, pasted settings, or a description to create from) | merged | Integrations | Yes, unless it's in your own message | Any |
| `add_mcp_server`, `add_plugin_servers` | `add_servers` | merged | Integrations | Yes | Any |
| `list_plugins` | `list_installed` (plugins, servers and skills) | renamed | Reading | No | Any |
| `remove_plugin` | `uninstall` | renamed | Integrations | Yes | Any |
| `export_plugin` | `export_plugin` | kept | Integrations | No | Any |
| `find_tools` | `find_tools` (also finds skills and app commands) | kept | — | — | Any |
| `load_skill` | `load_skill` | kept | — | — | Any |
| `read_skill_file` | `read_skill_file` | kept | — | — | Any |
| `mcp_<server>_…` | `mcp_<server>_…` | kept | Integrations, per tool | No (set per tool) | Any |

### Team

| Previous | New | Change | Permission | Asks first | Who has it |
|---|---|---|---|---|---|
| `team_roster` | `team_roster` | kept | — | — | Any |
| `team_inbox` | `team_inbox` | kept | — | — | Any |
| `team_assign` | `team_assign` | kept | — | — | Any |
| `team_message` | `team_message` | kept | — | — | Any |
| `team_close` | `team_close` | kept | — | — | Any |

### Jobs owned by one agent

| Previous | New | Change | Permission | Asks first | Who has it |
|---|---|---|---|---|---|
| `record_triage` | `record_triage` | kept | — | — | Mail agent |
| `save_what_i_learned` | `save_what_i_learned` | kept | — | — | Mail agent |
| `apply_mail_learning_answers` | `apply_mail_learning_answers` | kept | Mail | No | First meeting |
| `read_feedback` | `read_feedback` | kept | — | — | Mail agent, Brief writer, First meeting |
| `update_brief` | `update_brief` | kept | — | — | Brief writer |

### Count

Counted from the tables above, 2026-11-27.

| Change | Tools after | From today's |
|---|---|---|
| Kept | 44 | 44 |
| Renamed | 23 | 23 |
| Merged (many into one) | 8 | 21 (`semantic_search` folds into two) |
| Split (one into two) | 5, plus `create_draft` | `save_draft`, `save_rule`, `save_panel` |
| New | 6 | — |
| **Total** | **86** (80 without the new ones) | **88** |

**What this means:** keeping create and update apart (§4) took away most of the shrinking, so the count barely drops. The gain is elsewhere: one name pattern, one tool per job with no overlaps, wrong calls made impossible by each tool's shape, and a short list shown at the start of each turn (under 20, the rest found by `find_tools`), which is what OpenAI's guide measures. If the list itself must be shorter, the next candidates are folding each `list_` into its `search_` (Anthropic's `search_contacts` instead of `list_contacts`) and the five `team_` tools into fewer.

Plugin tools (`mcp_…`) aren't counted; they come with what the person installs.

## 6. Every result says what happened, and every failure says why

**Every tool says what it does (2026-11-29).** Each agent tool is classed as reading, changing the person's data, writing files, running commands or sending: by its Settings row in `policy.TOOL_ENTRIES`, or, for tools with nothing for the person to switch, in `policy.UNLISTED_ACTIONS`. `policy.action_of` and `policy.changes_something` are the only way code asks; a new tool without an entry fails `tests/test_tool_actions.py`. Why: a tool missing from the table was taken as "changed nothing" (see `TEAM_COMMS_AND_CITATIONS_PLAN.md`, A17).

> **Decided 2026-11-28 (the person), replacing the cause labels below:** a failure returns the actual error: "Not done:" and what really went wrong, including a crash's own exception text, and the run carries on. Only wrong arguments add guidance (how to call it right), since that's what the agent can fix. No label or generic next move in front of every failure: it was too much and could contradict the app's own message. `results.guided` (cause named, what changed, next move) stays for a complicated tool if a real problem shows it's needed; none uses it yet. Causes are still recorded per call, out of sight, so repeats are noticed and failures can be counted. Tool results to the model are masked by the gateway like every message, so a real error carrying marked data is masked. Below is the earlier design, kept for the history.

**Built 2026-11-27, the shared part** (`tool-results`): `modules/agent/results.py` names the twelve causes and the next move for each. A tool that raises, in `ToolFeedback` or in `_guarded`, tells the agent its cause and next move, never the exception's text (the log keeps it). The same cause twice from one tool, with different arguments, points to another way (`SAME_CAUSE`). `tool_calls.cause` records every call's cause (declined, not allowed, nothing found, partly done, and the crash causes). Tests: `tests/test_tool_results.py`. **Still to do, tool by tool:** each tool's own "Not done" replies name a cause and a next move (the rows of the table above), starting with the most used; the MCP connector's "That didn't work" passes the server's error and should name a cause too. **2026-11-28, tool by tool started** (`tool-results-each`): `results.not_done(said, cause, changed=, next_move=)` writes every failure as "Not done, <cause>: <what happened>. <what changed>. <next move>", and `cause_of_reply` reads the cause back from that label. A `CommandError` a tool lets through now gets its cause from its status (404 not found, 409 already there, 422 wrong arguments, 403 not allowed…) and passes its own message, which is written for people; before, the agent was told "a fault in NexusAI" and stopped. Done so far: the tools in `work_tools.py` (mail updates and folders, rules, sending, PST import, routines: create, change, run, remove, read-only queries). Also, "Not changed", "Not created", "Not removed", "Not added", "Not moved", "Not fetched" and "Not exported" weren't counted as failures by the middleware (`REFUSED_START`), so a repeat got no warning; they are now. Then the tools in `tools.py` (files, skills and plugins, servers, preferences, memory, suggested tasks and reminders, forwards, web, app commands); wrong arguments no longer count toward stopping a run that keeps being refused. Then `team.py` (handing out, messaging on and closing tasks: the cause replaces "Not assigned/sent/done", the sentence and next move stay). Fixed on the way: the chat's result card counted only "Not allowed" as not done, so a refused task showed as done (`saidNotDone`). Then the MCP connector: `connectors.call` returns an `Answer` with how it failed (unreachable, too slow, wants a sign-in, or the server's own call failed), and the agent's tool writes the outcome and cause outside the untrusted marking, the server's words still inside it; before, a failure sat inside the marking and wasn't read as one.

Added 2026-11-27, at the person's request: success and especially failure handled well, so that with the right cause the agent can find another way to do the job instead of stopping or repeating itself. Both guides say the same: errors should "clearly communicate specific and actionable improvements, rather than opaque error codes or tracebacks" (Anthropic), and a function with no return value should "return a string that indicates success or failure" (OpenAI).

### Today

- `tool_errors.py` (`ToolFeedback`) already turns these into messages the agent can act on, and the run carries on: an unknown tool (with the closest names, or the owner to hand over to), bad arguments (the right shape with an example call, never repeating the wrong one), a tool that crashes ("It may not have finished. Check with a list or read tool…"), and the same failing call made twice ("Don't make it again. Try another way…").
- A run refused again and again stops and tells the person (`_after_refusal` in `tools.py`).
- Searching by meaning with its model missing falls back to words and says results may be incomplete (`semantic_search`): a good example of the agent being given another way.
- **Gaps:** a failure is recognised by how its text starts (`REFUSED_START`: "Not run", "Not allowed", "Error"…), which each tool writes its own way. A crash passes on the exception's own text ("database is locked", a socket timeout), which doesn't say whether to wait, retry or try something else. A batch that half worked (five tasks, two failed) has no standard answer. Whether anything changed before the failure is often unsaid.

### One shape for every result

Every tool answers in the same order, in plain words, so a small model always finds the same things in the same place:

1. **Outcome first:** `Done`, `Partly done`, `Nothing found`, or `Not done`.
2. **What happened:** for success, what changed and where, by name ("Added 'Call Priya' for Friday"), with Undo where there is one. For a failure, the cause.
3. **What changed:** "Nothing was changed", or exactly what did, so the agent never redoes half-done work.
4. **Next:** one or two concrete next moves, named by tool and arguments.

Tools return it as a small result object (outcome, cause, changed, next, text). The middleware writes the text and records the outcome and cause in `tool_calls`, so nothing depends on how a sentence starts.

### Causes, each with its own next move

| Cause | Example | Told to the agent next |
|---|---|---|
| Bad input | a date it can't read; an id that isn't a task | the right shape with an example (as today) |
| Not found | no task 88; the file isn't there | look it up first (`search_…`, `list_…`), then retry with what was found |
| Nothing found | a search matched nothing | widen it: other words, `by: meaning`, a longer date range, another folder; then say so plainly |
| Not allowed | turned off in Settings; a folder not shared | the setting by name, so the person can change it; or another way that is allowed (a document instead of a file) |
| Declined | the person said no | don't retry or ask again this run; ask what they'd like instead, or stop |
| Conflict | already exists; changed since it was read | read it again, then decide: use the existing one or update it |
| Unavailable | mail server offline; the model for meaning not on this computer; a plugin's server down | another tool that works now (local search instead of the server), or tell the person and stop |
| Timed out | a query ran past 5 seconds; a server didn't answer | narrow it (fewer rows, a filter), or retry once later |
| Limit | the model allowance for today; more sending than allowed in an hour | stop and tell the person when it resets; never retry |
| Too big | output cut off | the exact next page or offset (§1) |
| Partly done | three of five tasks added | which worked and which didn't, each with its cause; redo only the ones that didn't |
| Broken | a fault in the app | "This is a fault in NexusAI, not your call." Don't retry the same way; tell the person; the log gets the full error |

Rules for all of them:
- **Specific enough to choose another way.** "Couldn't read C:\Reports\q3.xlsx: that folder isn't shared with NexusAI. Ask the person to add it in Settings › Permissions, or look for it in Documents with search_documents" lets a small model act. "Permission denied" doesn't.
- **Never a traceback, never internals.** No stack traces, table names, SQL errors, keys or secrets. The full error goes to the log under the run's `traceId`.
- **The outside world's words stay marked.** A mail server's or a plugin server's reply is passed on inside the untrusted marking, never as an instruction.
- **The same cause twice stops the guessing.** A second failure with the same cause points to a different move; a third ends with telling the person what was tried. This extends `REPEATED` and `_after_refusal` from "same arguments" to "same cause".
- **`run_app_command`** passes on its command's own error code and message (`CommandError`), mapped to a cause above.

### The person sees it too

When a run ends without doing what was asked, the chat says what was tried and why it didn't work, in the same words, with what they can do ("Turn on Reading for that folder", "Try again after 5:30"). The approvals and Activity views show the cause, not "failed".

**Status, 2026-11-28 (`tool-results-each`):** every tool's own failure now reads "Not done, <cause>: …" (work tools, `tools.py`, team, the MCP connector, the placeholder check), and its cause is recorded in `tool_calls` (test: `test_a_tools_own_failure_is_counted_by_its_cause`). "Not allowed: …" replies stay as they were, since they already map to a cause and name the setting. **Left:** a test that walks every tool's declared failures (tools don't declare them yet; the replies are strings, not result objects); the fake-model check that the agent takes the other way, which only the real model can show (an eval, so ask first); and "the person sees it too" in Approvals and Activity: **dropped 2026-11-28**, the person decided the cause is for guiding the agent, so no screen shows it. **Checked 2026-11-28 that no label misleads** (`tool-causes-honest`): every `CommandError` status was read against its messages. 409 covers many states (already exists, changed, busy, not ready, no account yet, already decided), so its label is now "not possible now" with a neutral move (look at how things are, then use, change or wait), not "already there"; an MCP server's own failure has its own cause, "failed on its side", instead of being called wrong arguments. 404 (gone), 403 (not allowed) and 422 (what was given) read true.

### Done when

- Every tool returns the result object; a test walks every tool and checks each declared failure gives an outcome, a cause from the table, what changed, and a next move.
- Each tool has tests for its own failure cases (missing, not allowed, offline, partly done), on the fake servers in `tests/`.
- A fake-model test: given a "not allowed" failure with another way named, the agent takes the other way instead of repeating the call.
- `tool_calls` counts failures by tool and cause, so the most common causes get fixed first.

## Order

1. Paging (high value, no names change).
2. Skills found when needed.
3. Names and coverage (§4): agree the table, then add the new tools (`search_files`, `web_search`, `news_search`, `web_fetch`, `update_matter`, `run_app_command`; items 27, 28), which need no renames.
4. Results and failures (§6): the result object and the causes, first in the middleware, then tool by tool. It can go alongside step 1, since paging is the 'Too big' cause.
5. Merges and renames, one family at a time, each with its aliases, prompt and skill text updated together.

Each step: unit tests, the affected suites, `make check`, e2e, then merge.
