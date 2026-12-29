"""What the person puts beside a message: mail, documents, Messenger rooms, web pages, pictures and
more, in any mix. One place says what each is called, and what the model reads of it."""

import json
import re
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

from nexusai.contracts.agent import ContextItem, LinkRead
from nexusai.contracts.documents import GetDocument
from nexusai.kernel.database import Migration
from nexusai.kernel.module import CommandError, Context
from nexusai.modules.agent import citations, matters, paging, pictures, tools, web
from nexusai.modules.mail import quotes, store
from nexusai.modules.mail.store import hidden_from_ai
from nexusai.modules.messages import store as messages

# As many as the contract lets one message carry.
MOST = 20
# Of a room, its latest messages: more than a run in the room is told, since it's what's asked about.
ROOM_MESSAGES = 60
# Read again after this, since pages change.
LINK_KEPT = timedelta(hours=1)
PAGES_MIGRATION = Migration(
    "agent_pages_001",
    "CREATE TABLE agent_pages (url TEXT PRIMARY KEY, title TEXT NOT NULL, text TEXT NOT NULL,"
    " problem TEXT, read TEXT NOT NULL);",
)
_HEADING = re.compile(r"^#{1,3}\s+(.+?)\s*#*$", re.M)
_MARKDOWN = re.compile(r"!?\[([^\]]*)\]\([^)]*\)|[*_`]+")


def items(ctx: Context, refs: list[str]) -> list[ContextItem]:
    return [ContextItem(ref=ref, label=label(ctx, ref), detail=_detail(ctx, ref)) for ref in refs]


def pictures_in(ctx: Context, refs: list[str]) -> str:
    """What goes as pictures among them, as a turn saves it: pictures, and the pages of a scan."""
    return json.dumps(
        [
            shown
            for kind, _, key in (ref.partition(":") for ref in refs)
            if kind == "document"
            for shown in pictures.beside(ctx, key, label(ctx, f"document:{key}"))[1]
        ]
    )


def text(ctx: Context, refs: list[str]) -> str:
    """Everything attached, for the model. When it's too much together, the longest are cut, never
    dropped, and each says how to read on."""
    said = [(ref, found) for ref in refs if (found := resolve(ctx, ref))]
    limit = _share([len(found) for _, found in said], ctx.config.agent.max_attached_chars)
    return "\n\n".join(
        found if len(found) <= limit else resolve(ctx, ref, limit) for ref, found in said
    )


def _share(sizes: list[int], total: int) -> int:
    """The longest any may be so that all fit: short ones leave their room to the long ones."""
    left = total
    for at, size in enumerate(sorted(sizes)):
        each = left // (len(sizes) - at)
        if size > each:
            return each
        left -= size
    return total


def _cut(found: str, limit: int | None, more: str) -> str:
    if limit is None or len(found) <= limit:
        return found
    return f"{found[:limit]}\n[Cut here so everything attached fits. Read the rest with {more}.]"


def read_link(ctx: Context, url: str) -> LinkRead:
    """Opens the page and keeps its words, so it's ready when the message goes and the person sees
    beforehand if it can't be read."""
    kept = _link(ctx, url)
    if kept is not None and not kept["problem"]:
        read = datetime.fromisoformat(kept["read"])
        if datetime.now(UTC) - read < LINK_KEPT:
            return LinkRead(url=url, title=kept["title"])
    problem: str | None = None
    try:
        page = web.read(url).strip()
        if not page:
            problem = "The page has no words to read."
    except web.WebUnavailable as error:
        page, problem = "", error.said
    title = _title(page) or _address(url)
    with ctx.bus.db.transaction() as tx:
        tx.execute(
            "INSERT INTO agent_pages (url, title, text, problem, read) VALUES (?, ?, ?, ?, ?)"
            " ON CONFLICT (url) DO UPDATE SET title = excluded.title, text = excluded.text,"
            " problem = excluded.problem, read = excluded.read",
            (url, title, page, problem, datetime.now(UTC).isoformat()),
        )
    return LinkRead(url=url, title=title, problem=problem)


def _link(ctx: Context, url: str) -> dict[str, str] | None:
    rows = ctx.bus.db.fetch_all("SELECT * FROM agent_pages WHERE url = ?", (url,))
    return dict(rows[0]) if rows else None


def _title(page: str) -> str:
    found = _HEADING.search(page)
    return _MARKDOWN.sub(lambda m: m.group(1) or "", found.group(1)).strip()[:200] if found else ""


def _address(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.netloc.removeprefix('www.')}{parts.path.rstrip('/')}"


def _detail(ctx: Context, ref: str) -> str:
    kind, _, value = ref.partition(":")
    db = ctx.bus.db
    if kind in THREAD and value.isdigit():
        rows = db.fetch_all(
            "SELECT from_name, from_addr FROM messages WHERE thread_id = ? ORDER BY date DESC LIMIT 1",
            (int(value),),
        )
        return str(rows[0]["from_name"] or rows[0]["from_addr"]) if rows else ""
    if kind == "room" and value.isdigit():
        rows = db.fetch_all("SELECT source FROM chat_rooms WHERE id = ?", (int(value),))
        names = {source.id: source.name for source in messages.sources(db)}
        return names.get(rows[0]["source"], "") if rows else ""
    return ""


# "mail" is what the citations call a conversation; both mean the same one.
THREAD = ("thread", "mail")


def resolve(ctx: Context, ref: str, limit: int | None = None) -> str:
    """The words behind an attached item, such as thread:12, document:u:3, room:4 or text:..."""
    kind, _, value = ref.partition(":")
    if kind == "text":
        return f"Selected text:\n{value}"
    if kind in THREAD:
        view = store.thread_view(ctx.bus.db, int(value))
        if view is None:
            return ""
        most = min(limit or ctx.config.agent.max_thread_chars, ctx.config.agent.max_thread_chars)
        quoted = quotes.kept((m.id, m.text) for m in view.messages if not m.encrypted)
        said = [
            f"From {m.from_name} <{m.from_addr}>\n{quotes.joined(m.own_text, quoted.get(m.id))}"
            for m in view.messages[-ctx.config.agent.max_recent_thread_messages :]
        ]
        # The newest are what's usually asked about, so the oldest go first.
        kept: list[str] = []
        room = most
        for body in reversed(said):
            if kept and len(body) > room:
                break
            kept.insert(0, body)
            room -= len(body)
        left = len(view.messages) - len(kept)
        note = (
            f"[{left} earlier messages aren't here. Read them with read_thread.]\n" if left else ""
        )
        return _cut(
            f"Mail conversation {value}: {view.thread.subject}\n{note}" + "\n\n".join(kept),
            most,
            f"read_thread, conversation {value}",
        )
    if kind == "room":
        try:
            found = messages.get_room(ctx.bus.db, int(value))
        except CommandError:
            return ""
        latest = messages.recent_text(ctx.bus.db, int(value), ROOM_MESSAGES)
        if limit is not None and len(latest) > limit:
            latest = latest[-limit:].partition("\n")[2] or latest[-limit:]
        return (
            f"Message room {value}: {found['name']} ({_detail(ctx, ref)}), put here to ask about."
            " Read more of it with messages_recent, messages_thread or messages_search.\n"
            f"Its latest messages, oldest first (#number, time, who):\n{latest}"
        )
    if kind == "link":
        page = _link(ctx, value)
        if page is None:
            return f"Web page {value}: not read yet. Open it with web_fetch."
        if page["problem"]:
            return (
                f"Web page {value} couldn't be opened: {page['problem']} Try another tool here that"
                " can open it, or tell the person."
            )
        body = paging.part(page["text"], 0, "web_fetch", f'url="{value}"')
        return _cut(
            f"Web page {value}: {page['title']}\n{body}", limit, f'web_fetch, url="{value}"'
        )
    if kind == "document" and pictures.is_picture(name := label(ctx, ref)):
        return (
            f"Picture {citations.mark(citations.DOCUMENT, value)}, attached to this message: {name}"
        )
    if kind == "document":
        try:
            return _cut(
                f"Document {citations.mark(citations.DOCUMENT, value)}: {name}\n{tools.document_said(ctx, value)[0]}",
                limit,
                f'read_document, key="{value}"',
            )
        except CommandError as error:
            return f"Document {value} couldn't be opened: {error.message} Tell the person."
    if kind == "task":
        rows = ctx.bus.db.fetch_all(
            "SELECT title, notes, due, thread FROM tasks WHERE id = ?", (int(value),)
        )
        if not rows:
            return ""
        return f"Task {value}: {rows[0]['title']}\nDue: {rows[0]['due']}\nNotes: {rows[0]['notes']}\nConversation: {rows[0]['thread']}"
    if kind == "matter":
        found = ctx.bus.db.fetch_all("SELECT * FROM matters WHERE id = ?", (int(value),))
        if not found:
            return ""
        shown = matters.row(ctx, found[0])
        # What a folder keeps from the AI stays out, as everywhere else.
        talks = ctx.bus.db.fetch_all(
            "SELECT t.id, t.subject, t.status FROM matter_threads mt JOIN threads t ON t.id = mt.thread"  # noqa: S608
            f" WHERE mt.matter = ? AND NOT {hidden_from_ai('t.category')} ORDER BY t.last_date DESC LIMIT ?",
            (int(value), ctx.config.agent.max_recent_thread_messages),
        )
        lines = [f"[mail:{t['id']}] {t['subject']} ({t['status']})" for t in talks]
        return (
            f"Matter {value}: {shown.title} · {shown.state} · due {shown.due or 'none'}"
            f" · next: {shown.next or 'nothing set'}\nConversations:\n" + "\n".join(lines)
        )
    if kind == "person":
        # About them, never to them: their latest conversations the AI may read.
        talks = ctx.bus.db.fetch_all(
            "SELECT DISTINCT t.id, t.subject, t.last_date, t.snippet FROM messages m JOIN threads t ON t.id = m.thread_id"  # noqa: S608
            f" WHERE m.from_addr = ? COLLATE NOCASE AND NOT {hidden_from_ai('t.category')}"
            " ORDER BY t.last_date DESC LIMIT ?",
            (value, ctx.config.agent.max_recent_thread_messages),
        )
        lines = [
            f"[mail:{t['id']}] {t['last_date'][:10]} {t['subject']}: {t['snippet']}" for t in talks
        ]
        return f"About {value}, their latest mail:\n" + "\n".join(lines)
    return ""


def label(ctx: Context, ref: str) -> str:
    kind, _, value = ref.partition(":")
    if kind in THREAD:
        rows = ctx.bus.db.fetch_all("SELECT subject FROM threads WHERE id = ?", (int(value),))
        return rows[0]["subject"] if rows else value
    if kind == "room":
        rows = ctx.bus.db.fetch_all("SELECT name FROM chat_rooms WHERE id = ?", (int(value),))
        return rows[0]["name"] if rows else value
    if kind == "link":
        page = _link(ctx, value)
        return page["title"] if page else _address(value)
    if kind == "document":
        try:
            return str(tools.get_document(GetDocument(key=value), ctx).document.name)
        except CommandError:
            return value
    if kind == "task":
        rows = ctx.bus.db.fetch_all("SELECT title FROM tasks WHERE id = ?", (int(value),))
        return rows[0]["title"] if rows else value
    if kind == "matter":
        rows = ctx.bus.db.fetch_all("SELECT title FROM matters WHERE id = ?", (int(value),))
        return rows[0]["title"] if rows else value
    return value[:60]
