"""What an email thread, a document, a matter or its work is called, from the database, for
anything that points to one: citations, approval cards, Activity and the chat's trace."""

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any
from urllib.parse import quote

from nexusai.contracts.agent import SourceRef
from nexusai.contracts.documents import GetDocument
from nexusai.kernel.module import CommandError, Context
from nexusai.modules.agent import kinds
from nexusai.modules.documents import module as documents
from nexusai.modules.mail.source import thread_source

MAIL, DOCUMENT = "mail", "doc"
MATTER, TASK, REMINDER = "matter", "task", "reminder"
# Named here too, though nothing cites them.
DRAFT, PANEL, ROOM, ROUTINE = "draft", "panel", "room", "routine"
WORK, CHAT, FILE, ADDRESS = "work", "chat", "file", "address"
PST = "pst"
# What it's called when it has no title or is gone, so an action still reads without its id.
NOUNS = {
    MAIL: ("a conversation", "conversations"),
    DOCUMENT: ("a document", "documents"),
    TASK: ("a task", "tasks"),
    REMINDER: ("a reminder", "reminders"),
    DRAFT: ("a draft", "drafts"),
    PANEL: ("a panel", "panels"),
    WORK: ("a task", "tasks"),
}
SHOWN_IN_SUMMARY = 3
WORK_TITLE_CHARS = 80


def describe(
    ctx: Context, kind: str, ref: str, *, message: int | None = None, page: str | None = None
) -> SourceRef | None:
    """None when it no longer exists, so nothing points to a thread or document that's gone."""
    if kind in (MATTER, TASK, REMINDER):
        return _work_source(ctx, kind, ref)
    if kind == MAIL:
        found = thread_source(ctx.bus.db, ref, message)
        return found.model_copy(update={"page": page}) if found and page else found
    if kind != DOCUMENT:
        return None
    try:
        result = documents.get_document(GetDocument(key=ref), ctx)
    except CommandError:
        return None
    row = result.document  # type: ignore[attr-defined]
    return SourceRef(
        kind=DOCUMENT, ref=ref, page=page, title=row.name, detail=row.source, date=row.date
    )


def thread(ctx: Context, thread_id: int | None) -> SourceRef | None:
    return thread_source(ctx.bus.db, thread_id)


def _work_source(ctx: Context, kind: str, ref: str) -> SourceRef | None:
    """A matter, or a task or reminder with the matter it belongs to, so it can open there."""
    from nexusai.modules.agent import matters

    if not ref.isdigit():
        return None
    db = ctx.bus.db
    if kind == MATTER:
        rows = db.fetch_all("SELECT title, updated FROM matters WHERE id = ?", (int(ref),))
        if not rows:
            return None
        return SourceRef(
            kind=MATTER, ref=ref, title=rows[0]["title"], date=rows[0]["updated"], matter=int(ref)
        )
    table, when = ("tasks", "due") if kind == TASK else ("reminders", "due_at")
    rows = db.fetch_all(f"SELECT title, {when} AS at FROM {table} WHERE id = ?", (int(ref),))  # noqa: S608
    if not rows:
        return None
    owner = matters.home(db, kind, int(ref))[0]
    return SourceRef(kind=kind, ref=ref, title=rows[0]["title"], date=rows[0]["at"], matter=owner)


def title(ctx: Context, kind: str, ref: object) -> str | None:
    """What one thing is called, for the person. None when it's gone or has no name."""
    db, text = ctx.bus.db, str(ref)
    if kind == ADDRESS:
        kind, _, text = text.strip().strip("[]").partition(":")
        kind = MAIL if kind == "thread" else kind
        if kind not in (MAIL, DOCUMENT, MATTER, TASK, REMINDER):
            return None
        text = text if kind == DOCUMENT else text.partition("#")[0]
    if kind in (MAIL, DOCUMENT, MATTER, TASK, REMINDER):
        found = describe(ctx, kind, kinds.key_of(text) if kind == DOCUMENT else text)
        return found.title if found else None
    if kind == PANEL:
        from nexusai.contracts.panels import GetPanelBoard
        from nexusai.modules.panels import module as panels

        board: Any = panels.get_board(GetPanelBoard(), ctx)
        return next((panel.title for panel in board.panels if panel.id == text), None)
    if kind == CHAT:
        rows = db.fetch_all("SELECT title FROM agent_sessions WHERE id = ?", (text,))
        return rows[0]["title"] if rows else None
    if not text.isdigit():
        return None
    if kind == ROUTINE:
        from nexusai.modules.agent import routines

        routine = routines.get(db, int(text))
        return routines.title_of(db, routine) if routine else None
    if kind == DRAFT:
        rows = db.fetch_all("SELECT body FROM mail_drafts WHERE id = ?", (int(text),))
        return (json.loads(rows[0]["body"]).get("subject") or None) if rows else None
    if kind == PST:
        rows = db.fetch_all("SELECT name FROM pst_imports WHERE id = ?", (int(text),))
        return rows[0]["name"] if rows else None
    if kind == ROOM:
        rows = db.fetch_all("SELECT name FROM chat_rooms WHERE id = ?", (int(text),))
        return rows[0]["name"] if rows else None
    if kind == WORK:
        rows = db.fetch_all(
            "SELECT COALESCE(NULLIF(title, ''), objective) AS title FROM team_tasks WHERE id = ?",
            (int(text),),
        )
        return rows[0]["title"].strip().split("\n")[0][:WORK_TITLE_CHARS] if rows else None
    return None


def titles(ctx: Context, kind: str, refs: Iterable[object]) -> list[str]:
    return [name for name in (title(ctx, kind, ref) for ref in refs) if name]


def brief(items: Iterable[str]) -> str:
    """A few by name, so a summary stays one line however many there are."""
    names = list(items)
    if len(names) <= SHOWN_IN_SUMMARY:
        return ", ".join(names)
    return f"{', '.join(names[:SHOWN_IN_SUMMARY])} and {len(names) - SHOWN_IN_SUMMARY} more"


def listed(ctx: Context, kind: str, refs: Iterable[object]) -> str:
    """Things by title, as in “Budget review”, “Offsite”; without one, "a conversation"."""
    wanted = list(refs)
    names = [f"“{name}”" for name in titles(ctx, kind, wanted)]
    if names and len(names) == len(wanted):
        return brief(names)
    one, many = NOUNS[kind]
    what = one if len(wanted) == 1 else f"{len(wanted)} {many}"
    return f"{what}: {brief(names)}" if names else what


# Files


def place(ctx: Context, session: str, requested: str | Path) -> str:
    """A file by where the person would find it. Chats' folders are named after their ids, so they
    go by the chat's title. A file outside Home keeps its whole path: that's what's approved."""
    from nexusai.modules.agent import team

    home = ctx.config.home.resolve()
    own = team.work_folder(ctx, session).resolve()
    path = (own / Path(requested).expanduser()).resolve()
    if path == own:
        return "its own files"
    if path.is_relative_to(own):
        return path.relative_to(own).as_posix()
    if not path.is_relative_to(home):
        return str(path)
    parts = path.relative_to(home).parts
    if len(parts) > 1 and parts[0] == "scratch":
        kind, ref = (WORK, parts[1][5:]) if parts[1].startswith("task-") else (CHAT, parts[1])
        return "/".join([title(ctx, kind, ref) or "another chat", *parts[2:]])
    return "/".join(parts) or "NexusAI Home"


def link(ctx: Context, path: Path) -> str:
    """A markdown link that opens the file from the chat, or nothing if the reader can't open it."""
    home, target = ctx.config.home.resolve(), path.resolve()
    if not target.is_relative_to(home):
        return ""
    relative = target.relative_to(home)
    if not relative.parts or relative.parts[0] not in documents.READABLE_FOLDERS:
        return ""
    name = target.name.replace("[", "\\[").replace("]", "\\]")
    return f"[{name}](/documents/view?path={quote(relative.as_posix(), safe='/')})"


# What a tool call acts on, in the chat's trace: the argument that names it, and its kind.
ACTS_ON: dict[str, tuple[str, str]] = {
    **dict.fromkeys(("read_thread", "update_mail", "trash_mail"), ("thread_ids", MAIL)),
    "read_recipients": ("thread_id", MAIL),
    "read_document": ("key", DOCUMENT),
    **dict.fromkeys(("update_documents", "remove_documents", "delete_documents"), ("keys", DOCUMENT)),
    **dict.fromkeys(("update_tasks", "remove_tasks", "delete_tasks"), ("task_ids", TASK)),
    **dict.fromkeys(
        ("update_reminders", "remove_reminders", "delete_reminders"), ("reminder_ids", REMINDER)
    ),
    **dict.fromkeys(("remove_drafts", "delete_drafts"), ("draft_ids", DRAFT)),
    "remove_panels": ("panel_ids", PANEL),
    **dict.fromkeys(("run_routine", "update_routine"), ("routine_id", ROUTINE)),
    "remove_routines": ("routine_ids", ROUTINE),
    "read_item": ("address", ADDRESS),
    "open_item": ("address", ADDRESS),
    **dict.fromkeys(("list_files", "list_folder", "read_file", "write_file"), ("path", FILE)),
    **dict.fromkeys(("edit_file", "remove_file", "delete_file"), ("path", FILE)),
    "move_file": ("destination", FILE),
}  # fmt: skip


def acts_on(ctx: Context, session: str, tool: str, given: object) -> str | None:
    """What a call acts on, by title. None when nothing it names has one."""
    if tool not in ACTS_ON or not isinstance(given, dict):
        return None
    field, kind = ACTS_ON[tool]
    refs = given.get(field)
    if refs is None and isinstance(given.get("changes"), list):
        one = field.removesuffix("s")
        refs = [change.get(one) for change in given["changes"] if isinstance(change, dict)]
    if refs is None or refs == "":
        return None
    if kind != FILE:
        return brief(titles(ctx, kind, refs if isinstance(refs, list) else [refs])) or None
    try:
        return place(ctx, session, str(refs))
    except OSError, ValueError, RuntimeError:
        return None


# Arguments that hold ids, wherever they turn up. One without a title is counted, never left out:
# this is what the person approves.
FIELDS = {
    "thread": MAIL, "thread_id": MAIL, "thread_ids": MAIL, "matter": MATTER, "task": WORK,
    "task_id": TASK, "task_ids": TASK, "reminder_id": REMINDER, "reminder_ids": REMINDER,
    "draft_id": DRAFT, "draft_ids": DRAFT, "panel_id": PANEL, "panel_ids": PANEL, "room": ROOM,
    "routine_id": ROUTINE, "routine_ids": ROUTINE, "key": DOCUMENT, "keys": DOCUMENT,
    "attachments": DOCUMENT, "ref": ADDRESS, "refs": ADDRESS, "trigger": ADDRESS,
    "close": ADDRESS, "keep": ADDRESS, "references": ADDRESS, "evidence": ADDRESS,
    "id": "", "ids": "", "reply_to": "", "replaces": "",
}  # fmt: skip


def fields(ctx: Context, given: dict[str, Any], about: str | None = None) -> str:
    """A call's arguments, one a line, with what they point to by title. `about` is the kind of
    thing its bare id is."""
    lines = []
    for name, value in given.items():
        if value is None or value in ("", [], {}):
            continue
        kind = FIELDS.get(name)
        if about and name in ("id", "into") and isinstance(value, int | str):
            kind = about
        if kind is not None:
            refs = value if isinstance(value, list) else [value]
            names = titles(ctx, kind, refs)
            unnamed = f"{len(refs) - len(names)} without a name" if len(names) < len(refs) else ""
            shown = "; ".join(part for part in (brief(names), unnamed) if part)
        else:
            shown = value if isinstance(value, str) else json.dumps(value, default=str)
        if shown:
            lines.append(f"{'it' if name == 'id' else name.replace('_', ' ')}: {shown}")
    return "\n".join(lines)
