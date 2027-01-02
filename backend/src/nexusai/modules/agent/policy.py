"""Decides what a tool may do: allow, ask or refuse. It never runs anything itself."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from nexusai.contracts.agent import PermissionMode, Permissions
from nexusai.contracts.messages import RoomPostyRules
from nexusai.kernel.database import Database, Migration
from nexusai.kernel.home import AGENT_READABLE, AGENT_WRITABLE
from nexusai.kernel.module import CommandError

MIGRATION = Migration(
    "agent_policy_001",
    """
CREATE TABLE tool_permissions (id INTEGER PRIMARY KEY CHECK (id = 1), value TEXT NOT NULL);
CREATE TABLE session_allowances (session TEXT NOT NULL, kind TEXT NOT NULL, PRIMARY KEY (session, kind));
""",
)
# The default became Ask (2027-01-02). Someone already using the app who never chose was on Auto,
# and stays there. A new Home has neither, so nothing is saved.
KEEP_AUTO_MIGRATION = Migration(
    "agent_policy_002",
    """
INSERT OR IGNORE INTO tool_permissions (id, value)
SELECT 1, '{"yolo": true}'
WHERE EXISTS (SELECT 1 FROM onboarding WHERE completed = 1) OR EXISTS (SELECT 1 FROM agent_turns);
""",
)
# Sending into a chat goes by that chat's own setting only (2027-01-02). Someone who had the "Send
# messages" row on Ask or Off, or chose to be asked before sending, mustn't start sending by itself.
# Runs after the messages module's own migrations, so the chats' settings are already Off/Ask/Auto.
_ASKED_BEFORE_SENDING = """EXISTS (SELECT 1 FROM tool_permissions WHERE
  json_extract(value, '$.tools.messages_reply') IN ('ask', 'off')
  OR json_extract(value, '$.send') = 'off' OR json_extract(value, '$.mode') IN ('confirm', 'plan'))"""
SEND_ROW_MIGRATION = Migration(
    "agent_policy_003",
    f"""
UPDATE chat_rooms SET posty_rules = replace(posty_rules, '"auto"', '"ask"')
WHERE posty_rules IS NOT NULL AND {_ASKED_BEFORE_SENDING};
UPDATE chat_sources SET manifest = json_set(manifest, '$.settings.posty_defaults', json(replace(
  coalesce(json_extract(manifest, '$.settings.posty_defaults'), '{RoomPostyRules().model_dump_json()}'),
  '"auto"', '"ask"')))
WHERE {_ASKED_BEFORE_SENDING};
""",  # noqa: S608
)
# Everything but sending starts on Auto (2027-01-02), for new Homes only. One already in use keeps
# what it had: the tools that started on Ask, and commands, are saved as Ask unless they chose, even
# where nothing was ever saved. "yolo" is written out because a row without it reads as on.
KEEP_STARTS_MIGRATION = Migration(
    "agent_policy_004",
    """
INSERT OR IGNORE INTO tool_permissions (id, value)
SELECT 1, '{"yolo": false}'
WHERE EXISTS (SELECT 1 FROM onboarding WHERE completed = 1) OR EXISTS (SELECT 1 FROM agent_turns);
UPDATE tool_permissions SET value = json_patch(
  '{"command": "ask", "tools": {"remove_file": "ask", "trash_mail": "ask",
    "remove_documents": "ask", "update_routine": "ask", "install": "ask", "add_servers": "ask",
    "uninstall": "ask", "remove_routines": "ask"}}',
  value);
""",
)
Verdict = Literal["allow", "ask", "deny"]
Action = Literal["read", "write", "command", "send", "data"]


@dataclass(frozen=True)
class Decision:
    verdict: Verdict
    reason: str


def load_permissions(db: Database) -> Permissions:
    rows = db.fetch_all("SELECT value FROM tool_permissions")
    if not rows:
        return Permissions()
    saved = upgraded(json.loads(rows[0]["value"]))
    # A setting saved for a tool before it was renamed holds for its new name.
    from nexusai.modules.agent.tool_errors import RENAMED

    tools = saved.get("tools") or {}
    saved["tools"] = {RENAMED.get(name, name): level for name, level in tools.items()}
    return Permissions.model_validate(saved)


def upgraded(saved: dict[str, Any]) -> dict[str, Any]:
    """A setting saved while there were modes (Auto, Plan, Confirm, Custom), as Ask or Auto."""
    if "mode" not in saved:
        # Rows from before the switch existed ran as it was then: on.
        saved.setdefault("yolo", True)
        return saved
    mode = saved.pop("mode")
    saved["yolo"] = mode == "auto" or (mode is None and saved.get("yolo", True))
    if mode in ("confirm", "plan"):
        # Changing tools ask. What was off stays off.
        defaults = Permissions()
        for group in ("write", "command", "data", "send"):
            if saved.get(group, getattr(defaults, group)) != "off":
                saved[group] = "ask"
        saved["tools"] = {
            name: "ask" if level != "off" and action_of(name) != "read" else level
            for name, level in (saved.get("tools") or {}).items()
        }
    return saved


# What a run may do. "auto" and "ask" are the person's own switch; the other two are never picked:
# a task that only prepares, and one that began asking before each change.
PERMISSION_MODES = (
    PermissionMode(
        id="auto",
        instructions="Carry out the person's request using enabled tools. Auto is selected.",
        yolo=True,
    ),
    PermissionMode(
        id="ask", instructions="Follow the person's configured tool and folder permissions."
    ),
    PermissionMode(
        id="plan",
        instructions="Read, research, propose findings, and suggest tasks and reminders only. Do not change data, run commands or delegate actions.",
        read_only=True,
        levels={"write": "off", "command": "off", "data": "off", "send": "off"},
    ),
    PermissionMode(
        id="confirm",
        instructions="Follow the person's configured tool permissions. Call the tool you need: the app asks them itself.",
        confirm_actions=True,
        levels={"write": "ask", "command": "ask", "data": "ask", "send": "ask"},
    ),
)


def permission_mode(mode_id: str) -> PermissionMode:
    # Stored turns from before Ask and Auto call it "custom".
    mode_id = "ask" if mode_id == "custom" else mode_id
    for mode in PERMISSION_MODES:
        if mode.id == mode_id:
            return mode
    raise CommandError("permissions.unknown_mode", "That permission preset does not exist.", 422)


def active_mode_id(permissions: Permissions) -> str:
    return "auto" if permissions.yolo else "ask"


def mode_for_context(db: Database, context: dict[str, Any]) -> PermissionMode:
    if snapshot := context.get("permission_preset"):
        # A run saved before the update carries a name and description too.
        known = {k: v for k, v in snapshot.items() if k in PermissionMode.model_fields}
        return PermissionMode.model_validate(known)
    # Read old room turns without inventing a second definition or changing their behavior.
    mode_id = context.get("permission_mode") or context.get("room_mode")
    return permission_mode(mode_id or active_mode_id(load_permissions(db)))


def bind_mode(
    db: Database, context: dict[str, Any] | None, parent_turn: int | None
) -> dict[str, Any]:
    bound = dict(context or {})
    if parent_turn:
        parent = db.fetch_all("SELECT context FROM agent_turns WHERE id = ?", (parent_turn,))
        inherited = json.loads(parent[0]["context"] or "{}") if parent else {}
        mode = mode_for_context(db, inherited)
    else:
        mode = mode_for_context(db, bound)
    bound.pop("room_mode", None)
    bound.update(permission_mode=mode.id, permission_preset=mode.model_dump())
    return bound


# What they add waits for the person to keep it, so a read-only mode allows them too.
SUGGESTING = frozenset({"propose_task", "propose_reminder"})

# In the person's own chats, a message is kept ready for their Send (prepared.py), and a task's own
# steps are its record: neither changes anything of theirs.
PREPARING = frozenset({"send_mail", "messages_reply", "update_plan", "save_checkpoint"})


def mode_allows_tool(mode: PermissionMode, name: str, own_chat: bool = False) -> bool:
    return (
        not mode.read_only
        or action_of(name) == "read"
        or name == "ask_user"
        or name in SUGGESTING
        or (own_chat and name in PREPARING)
    )


def permissions_for_mode(permissions: Permissions, mode: PermissionMode) -> Permissions:
    changes: dict[str, Any] = {"yolo": mode.yolo}
    # Off remains off. Presets do not re-enable a tool or group the person disabled.
    changes.update(
        {key: value for key, value in mode.levels.items() if getattr(permissions, key) != "off"}
    )
    if mode.confirm_actions:
        changes["tools"] = {
            name: "ask" if level != "off" and action_of(name) != "read" else level
            for name, level in permissions.tools.items()
        }
    return permissions.model_copy(update=changes)


def save_permissions(db: Database, permissions: Permissions) -> None:
    with db.transaction() as tx:
        tx.execute(
            "INSERT INTO tool_permissions (id, value) VALUES (1, ?)"
            " ON CONFLICT (id) DO UPDATE SET value = excluded.value",
            (permissions.model_dump_json(),),
        )


def allowed_for_session(db: Database, session: str, kind: str) -> bool:
    """ "Always allow" holds for its session, and for the helper agents it hands work to."""
    for _ in range(10):
        if db.fetch_all(
            "SELECT 1 FROM session_allowances WHERE session = ? AND kind = ?", (session, kind)
        ):
            return True
        giver = db.fetch_all(
            "SELECT assigner_session FROM team_tasks WHERE owner_session = ? AND subagent = 1"
            " ORDER BY id DESC LIMIT 1",
            (session,),
        )
        if not giver or not giver[0]["assigner_session"]:
            return False
        session = str(giver[0]["assigner_session"])
    return False


def send_kind(room: int) -> str:
    """What "Always allow" remembers for a send: into that chat, and no other."""
    return f"messages_reply:room:{room}"


def allow_for_session(db: Database, session: str, kind: str) -> None:
    with db.transaction() as tx:
        tx.execute(
            "INSERT OR IGNORE INTO session_allowances (session, kind) VALUES (?, ?)",
            (session, kind),
        )


def _inside(path: Path, folder: Path) -> bool:
    return path.is_relative_to(folder.resolve())


def _scope(path: Path, home: Path, folders: list[str]) -> str:
    root = home.resolve()
    if _inside(path, root):
        if _inside(path, root / "scratch"):
            return "scratch"
        if any(_inside(path, root / name) for name in AGENT_WRITABLE):
            return "home"
        if _inside(path, root / "skills"):
            return "skills"
        if any(_inside(path, root / name) for name in AGENT_READABLE):
            return "prompts"
        return "system"
    if any(_inside(path, Path(folder)) for folder in folders):
        return "added"
    return "rest"


@dataclass(frozen=True)
class ToolEntry:
    name: str
    group: str
    label: str
    description: str
    action: Action
    # When it isn't the same as its group, like creating an agent, which runs by itself later.
    default: Literal["off", "ask", "allow"] | None = None
    # Deleting, installing or changing what runs later: after a chat read mail, "Always allow"
    # isn't offered for it.
    careful: bool = False


FILES, COMMANDS, MAIL, CATEGORIES, PLANNER, DATA, AGENTS = (
    "Files",
    "Commands",
    "Mail",
    "Categories and rules",
    "Tasks",
    "Your data",
    "Agents",
)
CONNECTOR_PREFIX = "mcp_"
TOOL_ENTRIES = (
    ToolEntry("list_files", FILES, "See folders", "List what's in a folder.", "read"),
    ToolEntry("search_files", FILES, "Find files", "Find files by name or text.", "read"),
    ToolEntry("read_file", FILES, "Read files", "Open a file on this computer.", "read"),
    ToolEntry("write_file", FILES, "Write files", "Create or replace a file.", "write"),
    ToolEntry("edit_file", FILES, "Edit files", "Change part of a file.", "write"),
    ToolEntry("move_file", FILES, "Move files", "Move or rename a file.", "write"),
    ToolEntry("remove_file", FILES, "Delete files", "Remove a file.", "write", careful=True),
    ToolEntry(
        "run_command", COMMANDS, "Run commands", "Run a command with your rights.", "command"
    ),
    ToolEntry("search_mail", MAIL, "Search mail", "Find mail and attachments.", "read"),
    ToolEntry("read_thread", MAIL, "Read mail", "Open a conversation.", "read"),
    ToolEntry(
        "read_item",
        MAIL,
        "Open matters and work",
        "See a matter, task or reminder and what it links to.",
        "read",
    ),
    ToolEntry("search_matters", MAIL, "Find matters", "List the things going on.", "read"),
    ToolEntry(
        "read_recipients",
        MAIL,
        "See who mail went to",
        "Look through a message's recipients.",
        "read",
    ),
    ToolEntry("list_mail", MAIL, "List mail", "See what's in a folder or category.", "read"),
    ToolEntry(
        "apply_mail_learning_answers",
        MAIL,
        "Apply mail learning answers",
        "Update learned group importance from interview answers.",
        "data",
    ),
    ToolEntry("update_mail", MAIL, "Organize mail", "File, flag, mark and archive mail.", "data"),
    ToolEntry("trash_mail", MAIL, "Delete mail", "Move mail to Trash.", "data", careful=True),
    ToolEntry("list_drafts", MAIL, "See drafts", "Read your saved drafts.", "read"),
    ToolEntry(
        "search_pst_files",
        MAIL,
        "Find PST archives",
        "Look for PST files on this computer.",
        "read",
    ),
    ToolEntry(
        "import_pst", MAIL, "Import a PST archive", "Bring an archive's old mail in.", "data"
    ),
    ToolEntry("list_pst_imports", MAIL, "See PST imports", "How each import is going.", "read"),
    ToolEntry("make_picture", FILES, "Make pictures", "Draw a picture from words.", "write"),
    ToolEntry("web_search", DATA, "Search the web", "Look things up on the web.", "read"),
    ToolEntry("news_search", DATA, "Search the news", "Recent news from the web.", "read"),
    ToolEntry("web_fetch", DATA, "Read web pages", "Open a page a search found.", "read"),
    ToolEntry(
        "run_app_command", DATA, "Use the app's commands", "Small changes no tool covers.", "data"
    ),
    ToolEntry("save_draft", MAIL, "Write drafts", "Create or change a draft.", "data"),
    ToolEntry("remove_drafts", MAIL, "Delete drafts", "Remove saved drafts.", "data"),
    ToolEntry("send_mail", MAIL, "Send mail", "Send an email.", "send"),
    ToolEntry(
        "messages_reply",
        DATA,
        "Send messages",
        "Reply in a messenger's room.",
        "send",
    ),
    ToolEntry(
        "list_mail_folders", CATEGORIES, "See categories", "See your mail categories.", "read"
    ),
    ToolEntry("create_mail_folders", CATEGORIES, "Create categories", "Add categories.", "data"),
    ToolEntry(
        "update_mail_folders",
        CATEGORIES,
        "Change categories",
        "Rename one, set its rule, show it in the Priority inbox, or set their order.",
        "data",
    ),
    # Part of update_mail_folders, with its own say: merging can't be undone.
    ToolEntry(
        "merge_mail_folders", CATEGORIES, "Merge categories", "Fold categories into one.", "data"
    ),
    ToolEntry(
        "remove_mail_folders", CATEGORIES, "Remove categories", "Mail stays, unlabeled.", "data"
    ),
    ToolEntry("list_rules", CATEGORIES, "See rules", "Read your mail rules.", "read"),
    ToolEntry("save_rule", CATEGORIES, "Write rules", "Create or change a mail rule.", "data"),
    ToolEntry(
        "set_sender_reading",
        CATEGORIES,
        "Move senders",
        "Choose whether the AI reads a sender.",
        "data",
    ),
    ToolEntry("remove_rules", CATEGORIES, "Remove rules", "Delete mail rules.", "data"),
    ToolEntry("list_tasks", PLANNER, "See tasks", "Read your tasks.", "read"),
    ToolEntry("create_tasks", PLANNER, "Add tasks", "Add tasks when you ask.", "data"),
    ToolEntry("update_tasks", PLANNER, "Change tasks", "Edit or tick tasks.", "data"),
    ToolEntry("remove_tasks", PLANNER, "Remove tasks", "Delete tasks.", "data"),
    ToolEntry("pin_todos", PLANNER, "Pin groups", "Pin a room's or person's tasks.", "data"),
    ToolEntry("list_reminders", PLANNER, "See timed tasks", "Read tasks with a time.", "read"),
    ToolEntry(
        "create_reminders",
        PLANNER,
        "Add timed tasks",
        "Add tasks with a time when you ask.",
        "data",
    ),
    ToolEntry(
        "update_reminders", PLANNER, "Change timed tasks", "Reschedule, snooze or tick.", "data"
    ),
    ToolEntry(
        "remove_reminders", PLANNER, "Remove timed tasks", "Delete tasks with a time.", "data"
    ),
    ToolEntry("search_documents", DATA, "Search documents", "Find a document.", "read"),
    ToolEntry("list_documents", DATA, "List documents", "See documents and folders.", "read"),
    ToolEntry("read_document", DATA, "Read documents", "Open a document's text.", "read"),
    ToolEntry("update_documents", DATA, "Organize documents", "Move or tag documents.", "data"),
    ToolEntry(
        "remove_documents",
        DATA,
        "Remove documents",
        "Delete uploaded documents.",
        "data",
        careful=True,
    ),
    ToolEntry("read_database", DATA, "Look up data", "Answer questions from your data.", "read"),
    ToolEntry("read_memory", DATA, "See memory", "Read what's remembered.", "read"),
    ToolEntry("list_panels", DATA, "See panels", "Read your panels.", "read"),
    ToolEntry("save_panel", DATA, "Write panels", "Create or change a panel.", "data"),
    ToolEntry("remove_panels", DATA, "Remove panels", "Delete panels.", "data"),
    ToolEntry("list_routines", AGENTS, "See schedules", "See what runs on a schedule.", "read"),
    # It only proposes: the routine is tried changing nothing, and runs once the person keeps it
    # on its card, which is the yes (2026-12-02).
    ToolEntry(
        "create_routine",
        AGENTS,
        "Propose routines",
        "Suggest something that runs by itself; it waits for you to keep it.",
        "data",
        "allow",
    ),
    ToolEntry(
        "update_routine",
        AGENTS,
        "Change schedules",
        "Edit, pause or resume a schedule.",
        "data",
        careful=True,
    ),
    ToolEntry("run_routine", AGENTS, "Run schedules", "Run a schedule now.", "data"),
    ToolEntry(
        "install",
        AGENTS,
        "Install plugins, skills and servers",
        "Fetch a plugin or skill, or connect an MCP server, from what you gave. A skill or plugin"
        " you didn't ask for is shown to you before it's added.",
        "data",
        careful=True,
    ),
    ToolEntry(
        "add_servers",
        AGENTS,
        "Add plugins' servers",
        "Connect to the MCP servers a plugin brings.",
        "data",
        careful=True,
    ),
    ToolEntry("list_installed", AGENTS, "List plugins", "See the installed plugins.", "read"),
    ToolEntry(
        "create_plugin",
        AGENTS,
        "Create plugins",
        "Make your own plugin from what you describe, saved in your Home.",
        "data",
    ),
    ToolEntry("export_plugin", AGENTS, "Export plugins", "Save your plugin as a zip.", "data"),
    ToolEntry(
        "uninstall",
        AGENTS,
        "Remove plugins",
        "Take out a plugin and what it added.",
        "data",
        careful=True,
    ),
    ToolEntry(
        "remove_routines", AGENTS, "Remove schedules", "Delete schedules.", "data", careful=True
    ),
    ToolEntry(
        "wake_me",
        AGENTS,
        "Set wake-ups",
        "Carry on in the same chat at a later time.",
        "data",
    ),
    ToolEntry("list_wakeups", AGENTS, "See wake-ups", "See the chat's wake-ups.", "read"),
    ToolEntry(
        "change_wakeup", AGENTS, "Move wake-ups", "Change a wake-up's time, or run it now.", "data"
    ),
    ToolEntry("cancel_wakeup", AGENTS, "Cancel wake-ups", "Cancel one in the chat.", "data"),
)
TOOLS_BY_NAME = {entry.name: entry for entry in TOOL_ENTRIES}

# Every agent tool says what it does (2026-11-29). TOOL_ENTRIES have a row in Settings, where the
# person can switch them; these don't, because there's nothing to switch: reading, talking and
# notes, the agents' own jobs (the brief, judging mail), suggestions that wait for a yes, and
# changes that ask through their own card. tests/test_tool_actions.py fails if a tool has
# neither, so "could this run have changed something?" never has to guess.
UNLISTED_ACTIONS: dict[str, Action] = {
    # Reading and finding.
    # A routine's run saying how it went: a record of its own, not a change to their data.
    "report_run_result": "read",
    "list_open_work": "read",
    "read_feedback": "read",
    "find_tools": "read",
    "load_skill": "read",
    "read_skill_file": "read",
    "read_chat_steps": "read",
    "list_skills": "read",
    "team_inbox": "read",
    "team_roster": "read",
    "messages_rooms": "read",
    "messages_participants": "read",
    "messages_recent": "read",
    "messages_thread": "read",
    "messages_search": "read",
    # The agents' own jobs, and suggestions that wait for the person's yes.
    "stay_silent": "read",
    "update_brief": "data",
    "record_triage": "data",
    "record_groups": "data",
    # A skill saved from a chat always asks with the skill approval card first.
    "save_skill": "data",
    "propose_task": "data",
    "propose_reminder": "data",
    # A draft is saved in the person's mail; nothing is sent without their approval.
    "draft_reply": "data",
    "draft_forward": "data",
    # Talking and notes: each writes a message or a note in the app.
    "ask_user": "data",
    "tell": "data",
    "suggest": "data",
    "notify_person": "data",
    # What's said to be kept; code decides whether it's active (memory_rows).
    "write_memory": "data",
    # The person's answer to Posty's question, relayed: only rows asked in that chat (IL-30).
    "answer_suggestions": "data",
    "team_assign": "data",
    "team_message": "data",
    "team_close": "data",
    # A task's own plan and checkpoint, and the controls of tasks the agent gave.
    "update_plan": "data",
    "save_checkpoint": "data",
    "pause_work": "data",
    "resume_work": "data",
    "continue_work": "data",
    "stop_work": "data",
}


def action_of(tool: str) -> Action | None:
    """What a tool does, from its Settings row or its unlisted entry; None if it has neither."""
    if tool.startswith(CONNECTOR_PREFIX):
        # Tools from servers the person added can do anything, so they count as changes.
        return "data"
    entry = TOOLS_BY_NAME.get(tool)
    return entry.action if entry is not None else UNLISTED_ACTIONS.get(tool)


def changes_something(tool: str) -> bool:
    """Whether a call to this tool may have changed something. A tool with no entry counts as a
    change: a check must never say "nothing happened" because a tool wasn't listed."""
    return action_of(tool) != "read"


def tool_level(permissions: Permissions, entry: ToolEntry) -> Literal["off", "ask", "allow"]:
    """What this tool is set to: its own setting, its default, or its group's."""
    if entry.name == "messages_reply":
        return "ask"  # Each chat's own setting decides (Settings › Messenger), not this one.
    chosen = permissions.tools.get(entry.name) or entry.default
    if chosen:
        return chosen
    group: Literal["off", "ask", "allow"] = getattr(permissions, entry.action)
    return group


def can_remember(tool: str, untrusted: bool, kind: str = "", room: int | None = None) -> bool:
    """Whether "Always allow" will hold, for the card and the run alike. Mail in a session could be
    what's asking, so a session that read mail can only be granted changes to the person's own
    data, which are easily undone. Sending into the chat it is in is the exception: that chat's
    words are others' from the start. Commands, files and anything that runs later ask again."""
    if tool.startswith(CONNECTOR_PREFIX):
        return True
    if room is not None and kind == send_kind(room):
        return True
    entry = TOOLS_BY_NAME.get(tool)
    if entry is None:
        return False
    if not untrusted:
        return True
    return entry.action == "data" and entry.default is None and not entry.careful


# A second tool that does what a listed one does follows that one's switch.
TWINS = {
    "draft_reply": "save_draft",
    "draft_forward": "save_draft",
    "propose_task": "create_tasks",
    "propose_reminder": "create_reminders",
}


def switched_off(permissions: Permissions, tool: str) -> bool:
    entry = TOOLS_BY_NAME.get(TWINS.get(tool, tool))
    return entry is not None and tool_level(permissions, entry) == "off"


# Decided 2026-11-26: changes to the person's own data that are small and easy to put back don't
# ask, even after a chat read mail. What sends, deletes, runs, writes files, sets up something that
# runs later, or changes which mail the AI or the person sees (rules, senders) still asks there.
UNDOABLE_AFTER_READING = frozenset(
    {
        "create_routine",
        "create_tasks",
        "update_tasks",
        "create_reminders",
        "update_reminders",
        "update_mail",
        "save_draft",
        "create_mail_folders",
        "update_mail_folders",
        "save_panel",
        "update_documents",
        "apply_mail_learning_answers",
    }
)


# Decided 2026-11-26: tools from MCP servers the person added don't ask by default, even after a
# chat read mail. Each can still be set to ask or off in Settings.
CONNECTOR_DEFAULT: Literal["off", "ask", "allow"] = "allow"


SECTIONS: tuple[tuple[str, str], ...] = (
    ("Reading", "Mail, documents, tasks, memory, web"),
    ("Organising", "Filing, folders, rules, tasks, documents"),
    ("Deleting", "Mail to Trash, files, documents, tasks, rules"),
    ("Routines and integrations", "Scheduled work, plugins, servers, skills"),
    ("Your computer", "Files outside your Home, commands"),
    ("Sending mail", ""),
    # Nothing is set here: messages go by the Messenger choices and each chat's own.
    ("Sending messages", ""),
)


def section_of(entry: ToolEntry) -> str:
    """Where a tool is set on the permissions page: by what it does to the person, whether it's
    mail, a message or anything else."""
    if entry.name == "send_mail":
        return "Sending mail"
    if entry.name == "messages_reply":
        return "Sending messages"
    if entry.action == "read":
        return "Reading"
    if entry.group == AGENTS:
        return "Routines and integrations"
    if entry.name.startswith(("remove_", "trash_")):
        return "Deleting"
    if entry.group in (FILES, COMMANDS):
        return "Your computer"
    return "Organising"


def connector_level(permissions: Permissions, tool: str) -> Literal["off", "ask", "allow"]:
    return permissions.tools.get(tool) or CONNECTOR_DEFAULT


def for_tool(permissions: Permissions, tool: str) -> Permissions:
    """The permissions a decision should see, with this tool's setting in place of its group's."""
    if tool.startswith(CONNECTOR_PREFIX):
        # Tools from servers the person added run without asking, unless they set one to ask.
        return permissions.model_copy(update={"data": connector_level(permissions, tool)})
    entry = TOOLS_BY_NAME.get(tool)
    if entry is None:
        return permissions
    return permissions.model_copy(update={entry.action: tool_level(permissions, entry)})


def decide(
    action: Action,
    *,
    path: Path | None,
    home: Path,
    permissions: Permissions,
    untrusted: bool,
    session_allowed: bool = False,
) -> Decision:
    """The table in the plan, then the untrusted content rule, which nothing can loosen."""
    if action == "send":
        # Like any other tool: Allow, Ask or Off, as the person set it (2026-12-07).
        if permissions.send == "off":
            return Decision("deny", "Sending is turned off in Settings.")
        if session_allowed or permissions.send == "allow":
            return Decision("allow", "Allowed by your settings.")
        if untrusted:
            return Decision(
                "ask", "This session has read mail or documents, so sending asks you first."
            )
        return Decision("ask", "This asks first, by your settings.")
    if action == "data":
        if permissions.data == "off":
            return Decision("deny", "This is turned off in Settings.")
        if session_allowed:
            return Decision("allow", "You allowed this for this session.")
        if untrusted:
            return Decision(
                "ask", "This session has read mail or documents, so changes ask you first."
            )
        if session_allowed or permissions.data == "allow":
            return Decision("allow", "Allowed by your settings.")
        return Decision("ask", "This asks first, by your settings.")
    if action == "command":
        if permissions.command == "off":
            return Decision("deny", "Commands are turned off in Settings.")
        if untrusted:
            return Decision(
                "ask", "This session has read mail or documents, so commands always ask."
            )
        if session_allowed or permissions.command == "allow":
            return Decision("allow", "Allowed by your settings.")
        return Decision("ask", "Commands ask first, by your settings.")

    assert path is not None
    resolved = path.resolve()
    scope = _scope(resolved, home, permissions.folders)
    setting = permissions.read if action == "read" else permissions.write
    if setting == "off":
        return Decision("deny", f"{action.capitalize()} is turned off in Settings.")
    if scope == "system":
        return Decision("deny", "The agent can't touch NexusAI's system folder.")
    if action == "write" and scope == "prompts":
        return Decision("deny", "Prompts change only through the prompt editor.")
    if action == "write" and scope == "skills":
        return Decision(
            "deny", "Skills change only when the person approves them. Use propose_skill instead."
        )
    writable = scope == "added" and any(
        _inside(resolved, Path(folder))
        for folder in permissions.writable_folders
        if folder in permissions.folders
    )
    if action == "write" and scope == "added" and not writable:
        return Decision(
            "deny",
            "This folder is shared for reading only. The person can allow writing to it in"
            " Settings › Permissions.",
        )
    if action == "write" and untrusted and scope != "scratch":
        return Decision(
            "ask", "This session has read mail or documents, so writes outside scratch always ask."
        )
    if session_allowed:
        return Decision("allow", "You allowed this for the session.")
    if setting == "ask":
        return Decision("ask", "This asks first, by your settings.")
    if action == "read":
        if (
            scope in {"scratch", "home", "prompts", "skills", "added"}
            or permissions.full_computer_access
        ):
            return Decision("allow", "Allowed by your settings.")
        return Decision("ask", "This file is outside your NexusAI Home.")
    if scope in {"scratch", "home"} or permissions.full_computer_access:
        return Decision("allow", "Allowed by your settings.")
    if scope == "added" and writable:
        return Decision("allow", "This folder is shared for reading and writing.")
    return Decision("ask", "This file is outside your NexusAI Home.")
