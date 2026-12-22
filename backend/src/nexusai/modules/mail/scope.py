"""What another agent may read of the mail, checked in one place (docs/NEXUSAI_MCP_PLAN.md).

`Reach.where` is the only test, and it goes inside every query here: a list, a count, a search and
a conversation are all made from mail that passed it, so what's left out can't show in a total, a
page or a date. The folders decide and nothing else: a reply that names the person lets Posty into
Kept private mail (`store.hidden_from_ai`), never another agent.

Anything not known to be allowed is left out: a folder that isn't a real one, mail filed in an
allowed folder and a private one at once, mail only in the server's own folders.
"""

import json
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from nexusai.contracts.mail import SearchMail
from nexusai.kernel.database import Database
from nexusai.modules.mail import folders, store

# The folders Posty reads.
READ = (
    "SELECT name FROM mail_categories WHERE ai_reads = 1 AND proposed = 0"
    f" AND name NOT IN {folders.KEPT_WHOLE}"
)
# The folders shared by name and everything under them. One shared while Posty read it stops being
# shared if it's moved to Kept private; one shared from Kept private was chosen as private mail.
ADDED = f"""WITH RECURSIVE added(name, kept) AS (
  SELECT c.name, json_extract(g.value, '$[1]') FROM json_each(?) g
    JOIN mail_categories c ON c.name = json_extract(g.value, '$[0]') WHERE c.proposed = 0
  UNION SELECT c.name, added.kept FROM mail_categories c JOIN added ON c.parent = added.name
    WHERE c.proposed = 0)
SELECT DISTINCT name FROM added WHERE kept = 1 OR name IN ({READ})"""  # noqa: S608
NAMES = "(SELECT value FROM json_each(?))"
# Unsent, unwanted or thrown away: never read.
NEVER = "('drafts', 'junk', 'trash')"
# Mail that came in, in the inbox or archived. The app shows the server's other folders apart from
# Read by Posty, so mail that's only there isn't part of it, nor is what was only ever sent.
CAME_IN = (
    "EXISTS (SELECT 1 FROM messages r JOIN message_locations l ON l.message = r.id"
    " WHERE r.thread_id = m.thread_id AND r.folder_role NOT IN ('sent', 'drafts', 'junk', 'trash')"
    " AND l.role IN ('inbox', 'archive', 'all'))"
)
FROM = "FROM messages m JOIN threads t ON t.id = m.thread_id"
# The person's words for where mail is, on each email rather than its conversation.
PLACES = {
    "inbox": "('inbox')",
    "sent": "('sent')",
    "archive": "('archive', 'all', 'other')",
}


@dataclass(frozen=True)
class Reach:
    """What one connection may read, worked out from its settings as the folders are now."""

    account: str
    # The folders it may read and name.
    folders: tuple[str, ...]
    # Those, and the ones Posty reads: a conversation also filed anywhere else stays out.
    harmless: tuple[str, ...]
    # Mail in no folder, which is part of everything Posty reads.
    unfiled: bool
    since: str | None
    attachments: bool

    def where(self) -> tuple[str, list[object]]:
        """The check, on messages m joined to threads t."""
        shared, harmless = json.dumps(self.folders), json.dumps(self.harmless)
        extras = "SELECT 1 FROM json_each(t.extra_categories) e WHERE e.value"
        unfiled = "OR (t.category IS NULL AND t.extra_categories = '[]')" if self.unfiled else ""
        sql = (
            f"m.account = ? AND m.folder_role NOT IN {NEVER} AND {CAME_IN}"
            f" AND (t.category IS NULL OR t.category IN {NAMES})"
            f" AND (t.extra_categories = '[]' OR NOT EXISTS ({extras} NOT IN {NAMES}))"
            f" AND (t.category IN {NAMES} OR EXISTS ({extras} IN {NAMES}) {unfiled})"
        )
        params: list[object] = [self.account, harmless, harmless, shared, shared]
        if self.since:
            sql += " AND m.date >= ?"
            params.append(self.since)
        return sql, params


@dataclass(frozen=True)
class Card:
    """A conversation as far as it may be read. Everything comes from the emails that may be, so
    one that's too old or in Trash doesn't show in the count, the date or the sender."""

    id: int
    subject: str
    sender: str
    date: str
    snippet: str
    emails: int
    unread: int
    has_attachments: bool
    folders: list[str]
    # None when part of the conversation is left out: they were judged from all of it.
    status: str | None
    importance: str | None


@dataclass(frozen=True)
class Email:
    sender: str
    to: list[str]
    cc: list[str]
    date: str
    text: str
    files: list[str]


@dataclass(frozen=True)
class SharedFolder:
    name: str
    parent: str | None
    count: int


def reach(
    db: Database,
    account: str,
    *,
    all_read: bool,
    added: list[tuple[str, bool]],
    days: int | None,
    attachments: bool,
) -> Reach:
    """`added` is each folder shared by name, and whether it was shared from Kept private."""
    read = [row["name"] for row in db.fetch_all(READ)]
    named = [row["name"] for row in db.fetch_all(ADDED, (json.dumps(added),))]
    return Reach(
        account=account,
        folders=tuple(sorted({*named, *(read if all_read else [])}, key=str.casefold)),
        harmless=tuple({*named, *read}),
        unfiled=all_read,
        since=(datetime.now(UTC) - timedelta(days=days)).isoformat() if days else None,
        attachments=attachments,
    )


def folder_named(within: Reach, name: str) -> str | None:
    """The shared folder with this name. One that isn't shared is no different from none."""
    wanted = " ".join(name.split()).casefold()
    return next((folder for folder in within.folders if folder.casefold() == wanted), None)


def shared_folders(db: Database, within: Reach) -> tuple[list[SharedFolder], int]:
    """Each shared folder with how many conversations opening it shows, those under it included,
    and how many there are in all."""
    where, params = within.where()
    rows = db.fetch_all(
        f"SELECT DISTINCT t.id, t.category, t.extra_categories {FROM} WHERE {where}",  # noqa: S608
        params,
    )
    above = {
        row["name"]: row["parent"]
        for row in db.fetch_all("SELECT name, parent FROM mail_categories WHERE proposed = 0")
    }
    counts: Counter[str] = Counter()
    for row in rows:
        inside: set[str] = set()
        for name in [row["category"], *json.loads(row["extra_categories"])]:
            while name and name not in inside:
                inside.add(name)
                name = above.get(name)
        counts.update(inside)
    return [
        SharedFolder(
            name=name,
            parent=above[name] if above.get(name) in within.folders else None,
            count=counts[name],
        )
        for name in within.folders
        if name in above
    ], len(rows)


def listing(
    db: Database, within: Reach, folder: str | None, offset: int, limit: int
) -> tuple[list[int], int]:
    """Conversations, newest first, and how many there are. A folder holds those under it too."""
    where, params = within.where()
    if folder:
        where += f" AND {folders.in_tree('t.')}"
        params += [folder, folder]
    rows = db.fetch_all(
        "SELECT t.id, MAX(m.date) AS last, COUNT(*) OVER () AS total"  # noqa: S608
        f" {FROM} WHERE {where} GROUP BY t.id ORDER BY last DESC, t.id DESC LIMIT ? OFFSET ?",
        (*params, limit, offset),
    )
    return [row["id"] for row in rows], rows[0]["total"] if rows else 0


def search(
    db: Database, within: Reach, query: SearchMail, folder: str | None
) -> list[tuple[int, str]]:
    """Conversations by how well they match, each with the words around the match. `query` has
    had its operators read, and its folder found."""
    where, params = within.where()
    if folder:
        where += f" AND {folders.in_tree('t.')}"
        params += [folder, folder]
    # in: and is:starred ask about the whole conversation elsewhere, which would tell of a
    # deleted or older email in it. Here they're about the emails that may be read.
    if query.folder:
        where += f" AND m.folder_role IN {PLACES.get(query.folder, '()')}"
    if query.starred is not None:
        where += " AND m.flagged = ?"
        params.append(int(query.starred))
    if query.has_attachment and not within.attachments:
        return []
    found = store.search(
        db,
        within.account,
        query.model_copy(
            update={
                "folder": None,
                "starred": None,
                "category": None,
                "has_attachment": query.has_attachment if within.attachments else None,
            }
        ),
        store.Within(where, tuple(params), within.attachments),
    )
    return [(hit.thread.id, hit.excerpt) for hit in found.hits]


def cards(db: Database, within: Reach, threads: list[int]) -> list[Card]:
    """These conversations, in this order."""
    where, params = within.where()
    marks = ",".join("?" * len(threads))
    # SQLite takes the other columns from the row MAX picked, the newest email.
    rows = db.fetch_all(
        "SELECT t.id, t.category, t.extra_categories, t.status, t.importance, m.subject,"  # noqa: S608
        " m.from_name, m.from_addr, m.snippet, MAX(m.date) AS last,"
        " COUNT(DISTINCT m.message_id) AS emails, SUM(m.read = 0) AS unread,"
        " SUM(m.has_attachments) AS files,"
        " (SELECT COUNT(DISTINCT a.message_id) FROM messages a WHERE a.thread_id = t.id) AS every"
        f" {FROM} WHERE {where} AND t.id IN ({marks}) GROUP BY t.id",
        (*params, *threads),
    )
    found = {}
    for row in rows:
        whole = row["emails"] == row["every"]
        filed = dict.fromkeys([row["category"], *json.loads(row["extra_categories"])])
        found[row["id"]] = Card(
            id=row["id"],
            subject=row["subject"],
            sender=_person(row["from_name"], row["from_addr"]),
            date=row["last"],
            snippet=row["snippet"],
            emails=row["emails"],
            unread=row["unread"],
            has_attachments=within.attachments and bool(row["files"]),
            folders=[name for name in filed if name in within.folders],
            status=row["status"] if whole else None,
            importance=row["importance"] if whole else None,
        )
    return [found[thread] for thread in threads if thread in found]


def emails(db: Database, within: Reach, thread: int) -> list[Email]:
    """The emails of one conversation that may be read, newest first."""
    where, params = within.where()
    rows = db.fetch_all(
        "SELECT m.id, m.message_id, m.from_name, m.from_addr, m.to_json, m.cc_json, m.date,"  # noqa: S608
        f" m.own_text, m.encrypted {FROM} WHERE {where} AND t.id = ? ORDER BY m.date DESC, m.id",
        (*params, thread),
    )
    # The same email can be stored twice, from two folders.
    once = {row["message_id"]: row for row in reversed(rows)}
    return [
        Email(
            sender=_person(row["from_name"], row["from_addr"]),
            to=json.loads(row["to_json"]),
            cc=json.loads(row["cc_json"]),
            date=row["date"],
            text="[Encrypted: can't be read]" if row["encrypted"] else row["own_text"],
            files=file_names(db, row["id"]) if within.attachments else [],
        )
        for row in reversed(once.values())
    ]


def file_names(db: Database, message: int) -> list[str]:
    return [
        row["filename"]
        for row in db.fetch_all(
            "SELECT filename FROM message_parts WHERE message = ?"
            " AND kind IN ('attachment', 'calendar', 'risky') ORDER BY part_index",
            (message,),
        )
    ]


def thread_file_names(db: Database, thread: int) -> list[str]:
    ids = db.fetch_all("SELECT id FROM messages WHERE thread_id = ?", (thread,))
    return [name for row in ids for name in file_names(db, row["id"]) if name]


def _person(name: str, address: str) -> str:
    return f"{name} <{address}>" if name else address
