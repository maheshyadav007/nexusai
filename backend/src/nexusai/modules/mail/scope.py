"""What another agent may read of the mail, checked in one place (docs/NEXUSAI_MCP_PLAN.md).

`Reach.where` is the only test, and it goes inside every query here: a list, a count, a search and
a conversation are all made from mail that passed it, so what's left out can't show in a total, a
page or a date. The folders decide and nothing else: a reply that names the person lets Posty into
Kept private mail (`store.hidden_from_ai`), never another agent.

Anything not known to be allowed is left out: a folder that isn't a real one, mail filed in an
allowed folder and a private one at once, mail only in the server's own folders. What was made
from mail follows it (`sources`).
"""

import json
import re
from collections import Counter
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from nexusai.contracts.mail import SearchMail
from nexusai.contracts.mcp import Place
from nexusai.kernel.database import Database
from nexusai.modules.mail import folders, quotes, store
from nexusai.modules.mail.parse import SNIPPET_LENGTH

# Said in place of quoted mail, where some of the conversation isn't shared.
NOT_SHARED = "[Left out: part of this conversation isn't shared with you.]"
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
# Kept private as a whole.
PRIVATE = (
    f"SELECT name FROM {store.KEPT_FOLDERS}"
    " WHERE name NOT IN (SELECT name FROM mail_categories WHERE proposed = 1)"
)
NAMES = "(SELECT value FROM json_each(?))"
# Unsent, unwanted or thrown away: read only where that place itself is shared.
NEVER = "('drafts', 'junk', 'trash')"
# Mail that came in, in the inbox or archived. The app shows the server's other folders apart from
# Read by Posty, so mail that's only there isn't part of it, nor is what was only ever sent.
CAME_IN = (
    "EXISTS (SELECT 1 FROM messages r JOIN message_locations l ON l.message = r.id"
    " WHERE r.thread_id = m.thread_id AND r.folder_role NOT IN ('sent', 'drafts', 'junk', 'trash')"
    " AND l.role IN ('inbox', 'archive', 'all'))"
)
# A condition on the same rows as the check, and its values: one folder or place.
Part = tuple[str, list[object]]
FROM = "FROM messages m JOIN threads t ON t.id = m.thread_id"
# The places that can be shared beside the folders, and each one's emails. A folder shares its
# conversations; a place shares only the emails in it.
PLACES: dict[Place, str] = {
    "sent": "('sent')",
    "archive": "('archive', 'all')",
    "drafts": "('drafts')",
    "spam": "('junk')",
    "trash": "('trash')",
}
PLACE_NAMES: dict[Place, str] = {
    "sent": "Sent",
    "archive": "Archive",
    "drafts": "Drafts",
    "spam": "Spam",
    "trash": "Trash",
}
# The person's reply to archived mail, which makes no sense without it.
ANSWERED = (
    "(m.folder_role = 'sent' AND EXISTS (SELECT 1 FROM messages r WHERE r.thread_id = m.thread_id"
    f" AND r.folder_role IN {PLACES['archive']}))"
)
# The words for where mail is in a search, on each email rather than its conversation.
SEARCHED = {
    "inbox": "('inbox')",
    "sent": "('sent')",
    "archive": "('archive', 'all', 'other')",
    "drafts": "('drafts')",
    "junk": "('junk')",
    "trash": "('trash')",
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
    places: tuple[Place, ...]
    since: str | None
    attachments: bool
    # Whether it has the mail tools. Without them the same mail still decides what it hears of.
    opens_mail: bool

    def where(self) -> tuple[str, list[object]]:
        """The check, on messages m joined to threads t."""
        shared, harmless = json.dumps(self.folders), json.dumps(self.harmless)
        extras = "SELECT 1 FROM json_each(t.extra_categories) e WHERE e.value"
        unfiled = "OR (t.category IS NULL AND t.extra_categories = '[]')" if self.unfiled else ""
        in_places = "".join(f" OR m.folder_role IN {PLACES[place]}" for place in self.places)
        if "archive" in self.places:
            in_places += f" OR {ANSWERED}"
        # Kept private wins over every way in, so it's checked first and for all of them.
        sql = (
            "m.account = ?"
            f" AND (t.category IS NULL OR t.category IN {NAMES})"
            f" AND (t.extra_categories = '[]' OR NOT EXISTS ({extras} NOT IN {NAMES}))"
            f" AND ((m.folder_role NOT IN {NEVER} AND {CAME_IN}"
            f" AND (t.category IN {NAMES} OR EXISTS ({extras} IN {NAMES}) {unfiled})){in_places})"
        )
        params: list[object] = [self.account, harmless, harmless, shared, shared]
        if self.since:
            sql += " AND m.date >= ?"
            params.append(self.since)
        return sql, params

    def whole(self) -> tuple[str, list[object]]:
        """Whether every email of m's conversation may be read, on the same rows as `where`. Only
        then is the mail its emails quote shown: elsewhere it can be the very mail left out. A
        draft doesn't count, since nobody can have quoted what was never sent."""
        sql, params = self.where()
        other = re.sub(r"\bm\.", "o.", sql)
        return (
            "NOT EXISTS (SELECT 1 FROM messages o WHERE o.thread_id = m.thread_id"
            f" AND o.folder_role != 'drafts' AND NOT COALESCE(({other}), 0))"
        ), params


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
class File:
    message: int
    part: int
    name: str

    @property
    def key(self) -> str:
        """How documents name it."""
        return f"m:{self.message}:{self.part}"


@dataclass(frozen=True)
class Email:
    sender: str
    to: list[str]
    cc: list[str]
    date: str
    text: str
    files: list[File]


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
    all_kept: bool,
    added: list[tuple[str, bool]],
    places: Sequence[Place],
    days: int | None,
    attachments: bool,
    opens_mail: bool,
) -> Reach:
    """`added` is each folder shared by name, and whether it was shared from Kept private."""
    read = [row["name"] for row in db.fetch_all(READ)]
    named = [row["name"] for row in db.fetch_all(ADDED, (json.dumps(added),))]
    if all_kept:
        named += [row["name"] for row in db.fetch_all(PRIVATE)]
    return Reach(
        account=account,
        folders=tuple(sorted({*named, *(read if all_read else [])}, key=str.casefold)),
        harmless=tuple({*named, *read}),
        unfiled=all_read,
        places=tuple(places),
        since=(datetime.now(UTC) - timedelta(days=days)).isoformat() if days else None,
        attachments=attachments,
        opens_mail=opens_mail,
    )


def inside(within: Reach, name: str) -> Part | None:
    """The mail in the shared folder or place with this name. One that isn't shared is no
    different from none."""
    wanted = " ".join(name.split()).casefold()
    for folder in within.folders:
        if folder.casefold() == wanted:
            return f" AND {folders.in_tree('t.')}", [folder, folder]
    for place in within.places:
        if PLACE_NAMES[place].casefold() == wanted:
            return f" AND m.folder_role IN {PLACES[place]}", []
    return None


def shared_places(db: Database, within: Reach) -> list[tuple[str, int]]:
    """Each shared place, with how many conversations have an email in it."""
    where, params = within.where()
    return [
        (
            PLACE_NAMES[place],
            db.fetch_all(
                f"SELECT COUNT(DISTINCT t.id) AS held {FROM} WHERE {where}"  # noqa: S608
                f" AND m.folder_role IN {PLACES[place]}",
                params,
            )[0]["held"],
        )
        for place in within.places
    ]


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
            parent=above.get(name) if above.get(name) in within.folders else None,
            count=counts[name],
        )
        for name in within.folders
    ], len(rows)


def listing(
    db: Database, within: Reach, part: Part | None, offset: int, limit: int
) -> tuple[list[int], int]:
    """Conversations, newest first, and how many there are."""
    where, params = within.where()
    if part:
        where += part[0]
        params += part[1]
    rows = db.fetch_all(
        "SELECT t.id, MAX(m.date) AS last, COUNT(*) OVER () AS total"  # noqa: S608
        f" {FROM} WHERE {where} GROUP BY t.id ORDER BY last DESC, t.id DESC LIMIT ? OFFSET ?",
        (*params, limit, offset),
    )
    return [row["id"] for row in rows], rows[0]["total"] if rows else 0


def search(
    db: Database, within: Reach, query: SearchMail, part: Part | None, *, newest: bool = False
) -> list[tuple[int, str]]:
    """Conversations by how well they match, or newest first, each with the words around the
    match. `query` has had its operators read, and its folder found."""
    where, params = within.where()
    if part:
        where += part[0]
        params += part[1]
    # in: and is:starred ask about the whole conversation elsewhere, which would tell of a
    # deleted or older email in it. Here they're about the emails that may be read.
    if query.folder:
        where += f" AND m.folder_role IN {SEARCHED.get(query.folder, '()')}"
    if query.starred is not None:
        where += " AND m.flagged = ?"
        params.append(int(query.starred))
    if query.has_attachment and not within.attachments:
        return []
    whole, whole_params = within.whole()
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
        store.Within(where, tuple(params), within.attachments, whole, tuple(whole_params)),
        newest=newest,
    )
    return [(hit.thread.id, hit.excerpt) for hit in found.hits]


def cards(db: Database, within: Reach, threads: list[int]) -> list[Card]:
    """These conversations, in this order."""
    where, params = within.where()
    marks = ",".join("?" * len(threads))
    # SQLite takes the other columns from the row MAX picked, the newest email.
    rows = db.fetch_all(
        "SELECT t.id, t.category, t.extra_categories, t.status, t.importance, m.subject,"  # noqa: S608
        " m.from_name, m.from_addr, m.own_text, MAX(m.date) AS last,"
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
            # Not the stored snippet: with no words of its own, that one shows the mail it quotes.
            snippet=" ".join((row["own_text"] or "").split())[:SNIPPET_LENGTH],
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
    whole, whole_params = within.whole()
    rows = db.fetch_all(
        "SELECT m.id, m.message_id, m.from_name, m.from_addr, m.to_json, m.cc_json, m.date,"  # noqa: S608
        f" m.own_text, m.text, m.encrypted, {whole} AS whole"
        f" {FROM} WHERE {where} AND t.id = ? ORDER BY m.date DESC, m.id",
        (*whole_params, *params, thread),
    )
    quoted = quotes.kept((row["id"], row["text"]) for row in reversed(rows) if not row["encrypted"])
    if rows and not rows[0]["whole"]:
        quoted = dict.fromkeys(quoted, NOT_SHARED)
    # The same email can be stored twice, from two folders.
    once = {row["message_id"]: row for row in reversed(rows)}
    return [
        Email(
            sender=_person(row["from_name"], row["from_addr"]),
            to=json.loads(row["to_json"]),
            cc=json.loads(row["cc_json"]),
            date=row["date"],
            text="[Encrypted: can't be read]"
            if row["encrypted"]
            else quotes.joined(row["own_text"], quoted.get(row["id"])),
            files=files(db, row["id"]) if within.attachments else [],
        )
        for row in reversed(once.values())
    ]


@dataclass(frozen=True)
class Sources:
    """Which mail may be read, for something that was made from mail."""

    # Conversations with an email that may be read, and those with none left out.
    readable: set[int]
    whole: set[int]
    # Each email that may be read, and who sent it: None when the person did.
    senders: dict[int, str | None]


def sources(db: Database, within: Reach, threads: Collection[int]) -> Sources:
    where, params = within.where()
    asked = json.dumps(sorted(threads))
    shown = db.fetch_all(
        "SELECT m.id, m.thread_id, m.message_id, m.folder_role, m.from_name, m.from_addr"  # noqa: S608
        f" {FROM} WHERE {where} AND m.thread_id IN {NAMES}",
        (*params, asked),
    )
    # The same email can be stored twice, so it's known by its Message-ID.
    copies = {(row["thread_id"], row["message_id"]) for row in shown}
    readable = {row["thread_id"] for row in shown}
    # A reply still being written isn't what anything was made from.
    partly = {
        row["thread_id"]
        for row in db.fetch_all(
            f"SELECT thread_id, message_id FROM messages WHERE thread_id IN {NAMES}"  # noqa: S608
            " AND folder_role != 'drafts'",
            (asked,),
        )
        if (row["thread_id"], row["message_id"]) not in copies
    }
    return Sources(
        readable=readable,
        whole=readable - partly,
        senders={
            row["id"]: None
            if row["folder_role"] in ("sent", "drafts")
            else _person(row["from_name"], row["from_addr"])
            for row in shown
        },
    )


def subjects(db: Database, threads: Collection[int]) -> dict[int, str]:
    """For the person's own screen, so nothing is checked: never for another agent."""
    rows = db.fetch_all(
        f"SELECT id, subject FROM threads WHERE id IN {NAMES}",  # noqa: S608
        (json.dumps(sorted(threads)),),
    )
    return {row["id"]: row["subject"] for row in rows}


def files(db: Database, message: int) -> list[File]:
    return [
        File(message, row["part_index"], row["filename"])
        for row in db.fetch_all(
            "SELECT part_index, filename FROM message_parts WHERE message = ?"
            " AND kind IN ('attachment', 'calendar', 'risky') ORDER BY part_index",
            (message,),
        )
    ]


def messages(within: Reach) -> tuple[str, tuple[object, ...]] | None:
    """The emails whose files may be seen, as a query for their ids."""
    if not (within.attachments and within.opens_mail):
        return None
    where, params = within.where()
    return f"SELECT m.id {FROM} WHERE {where}", tuple(params)  # noqa: S608


def file(db: Database, within: Reach, key: str) -> tuple[File, int] | None:
    """One file and its conversation, if the email it came with may be read."""
    named = re.fullmatch(r"m:(\d{1,12}):(\d{1,12})", key)
    if not named:
        return None
    message, part = int(named[1]), int(named[2])
    where, params = within.where()
    rows = db.fetch_all(
        f"SELECT m.thread_id {FROM} WHERE {where} AND m.id = ?",  # noqa: S608
        (*params, message),
    )
    if not rows or not within.attachments:
        return None
    found = next((file for file in files(db, message) if file.part == part), None)
    return (found, rows[0]["thread_id"]) if found else None


def thread_file_names(db: Database, thread: int) -> list[str]:
    ids = db.fetch_all("SELECT id FROM messages WHERE thread_id = ?", (thread,))
    return [file.name for row in ids for file in files(db, row["id"]) if file.name]


def _person(name: str, address: str) -> str:
    return f"{name} <{address}>" if name else address
