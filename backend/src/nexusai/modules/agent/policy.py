"""Decides what a tool may do: allow, ask or refuse. It never runs anything itself."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from nexusai.contracts.agent import Permissions
from nexusai.kernel.database import Database, Migration
from nexusai.kernel.home import AGENT_READABLE, AGENT_WRITABLE

MIGRATION = Migration(
    "agent_policy_001",
    """
CREATE TABLE tool_permissions (id INTEGER PRIMARY KEY CHECK (id = 1), value TEXT NOT NULL);
CREATE TABLE session_allowances (session TEXT NOT NULL, kind TEXT NOT NULL, PRIMARY KEY (session, kind));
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
    saved = json.loads(rows[0]["value"])
    # A setting saved for a tool before it was renamed holds for its new name.
    from nexusai.modules.agent.tool_errors import RENAMED

    tools = saved.get("tools") or {}
    saved["tools"] = {RENAMED.get(name, name): level for name, level in tools.items()}
    return Permissions.model_validate(saved)


def save_permissions(db: Database, permissions: Permissions) -> None:
    with db.transaction() as tx:
        tx.execute(
            "INSERT INTO tool_permissions (id, value) VALUES (1, ?)"
            " ON CONFLICT (id) DO UPDATE SET value = excluded.value",
            (permissions.model_dump_json(),),
        )


def allowed_for_session(db: Database, session: str, kind: str) -> bool:
    return bool(
        db.fetch_all(
            "SELECT 1 FROM session_allowances WHERE session = ? AND kind = ?", (session, kind)
        )
    )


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


FILES, COMMANDS, MAIL, CATEGORIES, PLANNER, DATA, AGENTS = (
    "Files",
    "Commands",
    "Mail",
    "Categories and rules",
    "Tasks and reminders",
    "Your data",
    "Agents",
)
ASK: Literal["ask"] = "ask"
CONNECTOR_PREFIX = "mcp_"
TOOL_ENTRIES = (
    ToolEntry("list_files", FILES, "See folders", "List what's in a folder.", "read"),
    ToolEntry("search_files", FILES, "Find files", "Find files by name or text.", "read"),
    ToolEntry("read_file", FILES, "Read files", "Open a file on this computer.", "read"),
    ToolEntry("write_file", FILES, "Write files", "Create or replace a file.", "write"),
    ToolEntry("edit_file", FILES, "Edit files", "Change part of a file.", "write"),
    ToolEntry("move_file", FILES, "Move files", "Move or rename a file.", "write"),
    ToolEntry("remove_file", FILES, "Delete files", "Remove a file.", "write", ASK),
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
    ToolEntry("trash_mail", MAIL, "Delete mail", "Move mail to Trash.", "data", ASK),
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
    ToolEntry("list_tasks", PLANNER, "See tasks", "Read your task list.", "read"),
    ToolEntry("create_tasks", PLANNER, "Add tasks", "Add tasks when you ask.", "data"),
    ToolEntry("update_tasks", PLANNER, "Change tasks", "Edit or finish tasks.", "data"),
    ToolEntry("remove_tasks", PLANNER, "Remove tasks", "Delete tasks.", "data"),
    ToolEntry("list_reminders", PLANNER, "See reminders", "Read your reminders.", "read"),
    ToolEntry("create_reminders", PLANNER, "Set reminders", "Set reminders when you ask.", "data"),
    ToolEntry("update_reminders", PLANNER, "Change reminders", "Reschedule or snooze.", "data"),
    ToolEntry("remove_reminders", PLANNER, "Remove reminders", "Delete reminders.", "data"),
    ToolEntry("search_documents", DATA, "Search documents", "Find a document.", "read"),
    ToolEntry("list_documents", DATA, "List documents", "See documents and folders.", "read"),
    ToolEntry("read_document", DATA, "Read documents", "Open a document's text.", "read"),
    ToolEntry("update_documents", DATA, "Organize documents", "Move or tag documents.", "data"),
    ToolEntry(
        "remove_documents", DATA, "Remove documents", "Delete uploaded documents.", "data", ASK
    ),
    ToolEntry("read_database", DATA, "Look up data", "Answer questions from your data.", "read"),
    ToolEntry("list_memory", DATA, "See memory", "Read what's remembered.", "read"),
    ToolEntry("update_memory", DATA, "Change memory", "Edit something remembered.", "data"),
    ToolEntry("forget", DATA, "Forget", "Remove something remembered.", "data"),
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
        ASK,
    ),
    ToolEntry("run_routine", AGENTS, "Run schedules", "Run a schedule now.", "data"),
    ToolEntry(
        "install",
        AGENTS,
        "Install plugins, skills and servers",
        "Fetch a plugin or skill, or connect an MCP server, from what you gave. Asks first unless"
        " you shared it yourself.",
        "send",
        ASK,
    ),
    ToolEntry(
        "add_servers",
        AGENTS,
        "Add plugins' servers",
        "Connect to the MCP servers a plugin brings.",
        "data",
        ASK,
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
        ASK,
    ),
    ToolEntry("remove_routines", AGENTS, "Remove schedules", "Delete schedules.", "data", ASK),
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
    "messages_recent": "read",
    "messages_thread": "read",
    "messages_search": "read",
    # The agents' own jobs, and suggestions that wait for the person's yes.
    "update_brief": "data",
    "record_triage": "data",
    "record_groups": "data",
    "save_what_i_learned": "data",
    "save_preference": "data",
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
    "remember": "data",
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
    chosen = permissions.tools.get(entry.name) or entry.default
    if chosen:
        return chosen
    group: Literal["off", "ask", "allow"] = getattr(permissions, entry.action)
    return group


def can_remember(tool: str, untrusted: bool) -> bool:
    """Whether "for this session" can hold. Mail in a session could be what's asking, so a session
    that read mail can only be granted changes to the person's own data, which are easily undone.
    Commands, files and anything that runs later still ask every time."""
    entry = TOOLS_BY_NAME.get(tool)
    if entry is None:
        return False
    if not untrusted:
        return True
    return entry.action == "data" and entry.default is None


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
        "update_memory",
        "save_panel",
        "update_documents",
        "apply_mail_learning_answers",
    }
)


# Decided 2026-11-26: tools from MCP servers the person added don't ask by default, even after a
# chat read mail. Each can still be set to ask or off in Settings.
CONNECTOR_DEFAULT: Literal["off", "ask", "allow"] = "allow"


SECTIONS: tuple[tuple[str, str], ...] = (
    ("Reading", "Search and read mail, documents, tasks and memory."),
    ("Mail", "File, mark and draft. Trash asks."),
    ("Sending", "Emails and messenger replies that leave."),
    ("Tasks and reminders", "Add, change and finish."),
    ("Folders and rules", "Folders, and the rules that file mail."),
    ("Documents and memory", "Tags, notes, panels and your prompts. Deleting a document asks."),
    ("Routines", "Things that run by themselves."),
    ("Integrations", "Installing plugins, servers and skills."),
    ("Your computer", "Files outside your Home, and commands."),
)


def section_of(entry: ToolEntry) -> str:
    """Where a tool is set on the permissions page: by what it does to the person, so reading is
    one switch and sending stands alone."""
    if entry.name in {"send_mail", "messages_reply"}:
        return "Sending"
    if entry.action == "read":
        return "Reading"
    if entry.group in (FILES, COMMANDS):
        return "Your computer"
    if entry.group == AGENTS:
        if "schedule" in entry.name or "routine" in entry.name:
            return "Routines"
        return "Integrations"
    return {
        MAIL: "Mail",
        CATEGORIES: "Folders and rules",
        PLANNER: "Tasks and reminders",
    }.get(entry.group, "Documents and memory")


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
