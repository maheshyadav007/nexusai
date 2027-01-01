"""One library across uploaded files and mail attachments. Signature images never appear."""

import hashlib
import json
import mimetypes
import os
import re
import shutil
import sqlite3
import threading
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast
from urllib.parse import quote

import structlog
from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

from nexusai.contracts.documents import (
    DocumentDone,
    DocumentLibrary,
    DocumentLook,
    DocumentPreview,
    DocumentReader,
    DocumentRow,
    GetDocument,
    GetPageText,
    HomeEntry,
    HomeFolder,
    ListDocuments,
    ListHomeFolder,
    LookAtDocument,
    PageBox,
    PageSize,
    PageText,
    ReadDocument,
    ReadDocumentAgain,
    ReaderKind,
    RemoveDocument,
    RemoveFolder,
    RenameFolder,
    SaveFolders,
    UpdateDocument,
)
from nexusai.contracts.events import AppEvent
from nexusai.kernel.database import Migration
from nexusai.kernel.module import CommandError, Context, Module
from nexusai.modules.documents import pages
from nexusai.modules.mail import store
from nexusai.modules.mail.attachments import RISKY_EXTENSIONS
from nexusai.modules.mail.extract import EXTRACTOR_VERSION, Extraction, extract_safely
from nexusai.modules.mail.parse import part_bytes
from nexusai.modules.mail.pst import PST_PART_OFFSET
from nexusai.modules.mail.pst_worker import read_attachment
from nexusai.modules.mail.safe_html import sanitize
from nexusai.modules.semantic import module as semantic

log = structlog.get_logger()
documents_module = Module(
    name="documents",
    migrations=[
        Migration(
            "documents_001",
            """
CREATE TABLE documents (
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, stored_name TEXT NOT NULL,
  content_type TEXT NOT NULL, size INTEGER NOT NULL, added TEXT NOT NULL, text TEXT);
CREATE TABLE document_meta (key TEXT PRIMARY KEY, folder TEXT, tags TEXT NOT NULL DEFAULT '[]');
CREATE TABLE document_folders (name TEXT PRIMARY KEY, position INTEGER NOT NULL);
CREATE VIRTUAL TABLE document_search USING fts5(name, text, tokenize = 'unicode61');
""",
        ),
        Migration(
            "documents_status_001",
            """
ALTER TABLE documents ADD COLUMN status TEXT NOT NULL DEFAULT 'ready';
ALTER TABLE documents ADD COLUMN status_reason TEXT;
ALTER TABLE documents ADD COLUMN sha256 TEXT;
CREATE INDEX documents_sha256 ON documents (sha256);
ALTER TABLE message_parts ADD COLUMN extraction TEXT;
ALTER TABLE message_parts ADD COLUMN extraction_reason TEXT;
""",
        ),
        Migration(
            "documents_home_files_001",
            """
CREATE TABLE home_files (
  id INTEGER PRIMARY KEY AUTOINCREMENT, path TEXT NOT NULL UNIQUE, name TEXT NOT NULL, size INTEGER NOT NULL, modified REAL NOT NULL,
  added TEXT NOT NULL, status TEXT NOT NULL, status_reason TEXT, text TEXT NOT NULL DEFAULT '');
""",
        ),
        Migration(
            # Which version of the file reader each text came from. 0: before this was kept.
            "documents_reader_version_001",
            """
ALTER TABLE documents ADD COLUMN reader_version INTEGER NOT NULL DEFAULT 0;
ALTER TABLE home_files ADD COLUMN reader_version INTEGER NOT NULL DEFAULT 0;
ALTER TABLE message_parts ADD COLUMN reader_version INTEGER NOT NULL DEFAULT 0;
""",
        ),
    ],
)
# Pictures inside a mail are part of it. They're seen there, and aren't documents.
EMAIL_KINDS = ("attachment", "calendar", "risky")
# Invites belong to their email, not the Documents list. The agent can still read one by its key.
LISTED_KINDS = ("attachment", "risky")
READER_IDLE_SECONDS = 30.0
BETWEEN_OLD_ATTACHMENTS = 0.1
# How good a match is, best first.
IN_NAME = 3
IN_TEXT = 2
BY_MEANING = 1
FILE_TYPES = {
    "pdf": {"pdf"},
    "word": {"doc", "docx", "docm", "odt", "rtf", "hwp", "hwpx"},
    "sheet": {"xls", "xlsx", "xlsm", "ods", "csv", "tsv"},
    "slides": {"ppt", "pptx", "pptm", "odp"},
    "image": {"png", "jpg", "jpeg", "gif", "webp", "bmp", "svg", "tif", "tiff", "heic"},
}
# What agents make is searched. Scratch is only working files, so it can be looked at but isn't.
INDEXED_FOLDER = "artifacts"
BROWSABLE_FOLDERS = ("documents", "artifacts", "scratch", "memory", "prompts")
# Opened from a link, though not listed: a plugin saved as a zip.
READABLE_FOLDERS = (*BROWSABLE_FOLDERS, "exports")
LISTING_LIMIT = 2000
READ_LIMIT_BYTES = 50_000_000
INLINE_TYPES = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".bmp": "image/bmp",
}
TABLE_TYPES = {".csv", ".tsv", ".xlsx", ".xlsm", ".xls", ".ods"}
MARKDOWN_TYPES = {".md", ".markdown"}
HTML_TYPES = {".html", ".htm"}
DOCUMENT_TYPES = {
    ".doc", ".docx", ".docm", ".odt", ".rtf", ".hwp", ".hwpx", ".ppt", ".pptx", ".pptm", ".odp", ".eml", ".msg", ".ipynb",
}  # fmt: skip
# What a person opens. Anything else a program left among the artifacts isn't a document.
OPENED_TYPES = {
    *INLINE_TYPES, *TABLE_TYPES, *MARKDOWN_TYPES, *HTML_TYPES, *DOCUMENT_TYPES,
    ".txt", ".json", ".xml", ".yaml", ".yml", ".toml", ".tex", ".mmd", ".ics", ".vcf",
    ".py", ".js", ".ts", ".tsx", ".sh", ".sql", ".css",
    ".svg", ".tif", ".tiff", ".heic", ".zip", ".mp3", ".mp4", ".wav",
}  # fmt: skip
# Folders of caches, packages and temporary files, by name.
PROGRAM_FOLDERS = {
    "cache", "caches", "code cache", "gpucache", "shadercache", "node_modules", "__pycache__",
    "site-packages", "venv", "tmp", "temp",
}  # fmt: skip
# A file that marks its folder as a browser's profile (Chrome and Edge, then Firefox).
PROFILE_MARKS = ("Local State", "Preferences", "prefs.js")
_home_changed = threading.Event()


def _file_folder(ctx: Context) -> Path:
    return ctx.config.home / "documents"


def _meta(ctx: Context) -> dict[str, tuple[str | None, list[str]]]:
    rows = ctx.bus.db.fetch_all("SELECT key, folder, tags FROM document_meta")
    return {row["key"]: (row["folder"], json.loads(row["tags"])) for row in rows}


def _email_parts(
    ctx: Context,
    where: str = "",
    params: tuple[object, ...] = (),
    kinds: tuple[str, ...] = EMAIL_KINDS,
    newest: int = -1,
) -> list[DocumentRow]:
    meta = _meta(ctx)
    marks = ",".join("?" * len(kinds))
    rows = ctx.bus.db.fetch_all(
        "SELECT p.extraction, p.extraction_reason, p.message, p.part_index, p.filename, p.content_type, p.size, p.kind, m.date, m.thread_id, m.from_name, m.from_addr"
        f" FROM message_parts p JOIN messages m ON m.id = p.message WHERE p.kind IN ({marks}) AND m.folder_role NOT IN ('junk', 'trash') {where}"  # noqa: S608
        " ORDER BY m.date DESC LIMIT ?",
        (*kinds, *params, newest),
    )
    documents = []
    for row in rows:
        key = f"m:{row['message']}:{row['part_index']}"
        folder, tags = meta.get(key, (None, []))
        documents.append(
            # Not checked again: it's the database's own, and a library can hold tens of thousands.
            DocumentRow.model_construct(
                sender=f"{row['from_name']} {row['from_addr']}",
                from_name=row["from_name"] or row["from_addr"],
                key=key,
                name=row["filename"],
                content_type=row["content_type"],
                size=row["size"],
                date=row["date"],
                source="email",
                folder=folder,
                tags=tags,
                thread_id=row["thread_id"],
                risky=row["kind"] == "risky",
                status=row["extraction"] or "ready",
                status_reason=row["extraction_reason"],
            )
        )
    return documents


def _email_count(ctx: Context) -> int:
    marks = ",".join("?" * len(LISTED_KINDS))
    rows = ctx.bus.db.fetch_all(
        "SELECT count(*) AS n FROM message_parts p JOIN messages m ON m.id = p.message"
        f" WHERE p.kind IN ({marks}) AND m.folder_role NOT IN ('junk', 'trash')",  # noqa: S608
        LISTED_KINDS,
    )
    return int(rows[0]["n"])


def _uploads(ctx: Context, only: int | None = None) -> list[DocumentRow]:
    meta = _meta(ctx)
    documents = []
    for row in ctx.bus.db.fetch_all(
        "SELECT id, name, content_type, size, added, status, status_reason FROM documents"
        " WHERE ?1 IS NULL OR id = ?1 ORDER BY added DESC",
        (only,),
    ):
        key = f"u:{row['id']}"
        folder, tags = meta.get(key, (None, []))
        documents.append(
            DocumentRow(
                key=key,
                name=row["name"],
                content_type=row["content_type"],
                size=row["size"],
                date=row["added"],
                source="upload",
                folder=folder,
                tags=tags,
                status=row["status"],
                status_reason=row["status_reason"],
            )
        )
    return documents


def _home_rows(ctx: Context, only: int | None = None) -> list[DocumentRow]:
    meta = _meta(ctx)
    documents = []
    for row in ctx.bus.db.fetch_all(
        "SELECT id, name, size, added, status, status_reason FROM home_files"
        " WHERE ?1 IS NULL OR id = ?1 ORDER BY modified DESC",
        (only,),
    ):
        key = f"h:{row['id']}"
        folder, tags = meta.get(key, (None, []))
        documents.append(
            DocumentRow(
                key=key,
                name=row["name"],
                content_type=mimetypes.guess_type(row["name"])[0] or "application/octet-stream",
                size=row["size"],
                date=row["added"],
                source="home",
                folder=folder,
                tags=tags,
                status=row["status"],
                status_reason=row["status_reason"],
            )
        )
    return documents


def _all_words(column: str, count: int) -> str:
    return " AND ".join([f"{column} LIKE ?"] * count)


def _search_keys(ctx: Context, query: str) -> dict[str, int]:
    """Each match and how good it is: its name says more than a word somewhere inside."""
    words = store.plain_words(query)
    if not words:
        return {}
    match = " ".join(f'"{word}"*' for word in words)
    found = {
        f"u:{row['rowid']}": IN_TEXT
        for row in ctx.bus.db.fetch_all(
            "SELECT rowid FROM document_search WHERE document_search MATCH ?", (match,)
        )
    }
    needles = [f"%{word}%" for word in words]
    # A file from mail is also found by who sent it, alone or with words from its name.
    mail = "message_parts JOIN messages m ON m.id = message"
    who = "(filename || ' ' || m.from_name || ' ' || m.from_addr)"
    tables = (
        (mail, "message, part_index", who, "message_parts.text", "m:{message}:{part_index}"),
        ("home_files", "id", "name", "text", "h:{id}"),
    )
    for table, ids, name, body, key in tables:
        named = _all_words(name, len(words))
        inside = _all_words(body, len(words))
        rows = ctx.bus.db.fetch_all(
            f"SELECT {ids}, {named} AS named FROM {table} WHERE ({named}) OR ({inside})",  # noqa: S608
            (*needles, *needles, *needles),
        )
        for row in rows:
            found[key.format(**dict(row))] = IN_NAME if row["named"] else IN_TEXT
    return found


def _phrases(query: str) -> list[str]:
    """What to look for on a page: the words together, then each of them."""
    words = store.plain_words(query)
    return list(dict.fromkeys([query.strip().strip('"'), " ".join(words), *words])) if words else []


def _line(ctx: Context, key: str, phrases: list[str]) -> str | None:
    """The line with the words, starting close enough to them to be seen in a narrow row."""
    kind, *ids = key.split(":")
    table, where = {
        "u": ("documents", "id = ?"),
        "h": ("home_files", "id = ?"),
        "m": ("message_parts", "message = ? AND part_index = ?"),
    }[kind]
    for phrase in phrases:
        rows = ctx.bus.db.fetch_all(
            f"SELECT substr(text, max(1, at - {LINE_BEFORE}), {LINE_LENGTH}) AS piece, min(at - 1, {LINE_BEFORE}) AS before"  # noqa: S608
            f" FROM (SELECT text, instr(lower(text), lower(?)) AS at FROM {table} WHERE {where}) WHERE at > 0",
            (phrase, *(int(part) for part in ids)),
        )
        if not rows:
            continue
        piece, at = rows[0]["piece"], rows[0]["before"]
        start = piece.rfind("\n", 0, at) + 1
        end = piece.find("\n", at)
        line = piece[start : end if end >= 0 else None]
        # Cut mid-sentence, it starts at a whole word.
        if not start and at == LINE_BEFORE:
            line = line.split(" ", 1)[-1] if " " in line[: at + 1] else line
        return " ".join(line.replace("|", " ").split()).lstrip("#*->• ") or None
    return None


@documents_module.query("documents.list")
def list_documents(query: ListDocuments, ctx: Context) -> DocumentLibrary:
    documents: list[DocumentRow] = []
    if query.source in {None, "upload"}:
        documents += _uploads(ctx)
    if query.source in {None, "home"}:
        documents += _home_rows(ctx)
    unseen = 0
    if query.source in {None, "email"}:
        narrowed = query.model_dump(exclude={"source", "limit"}, exclude_defaults=True)
        if query.folder or query.tag or query.filed:
            # Only what the person has filed or tagged, which is little of a large mailbox.
            kept = json.dumps([key.split(":")[1] for key in _meta(ctx) if key.startswith("m:")])
            where = "AND m.id IN (SELECT CAST(value AS INTEGER) FROM json_each(?))"
            documents += _email_parts(ctx, where, (kept,), LISTED_KINDS)
        elif narrowed:
            documents += _email_parts(ctx, kinds=LISTED_KINDS)
        else:
            mail = _email_parts(ctx, kinds=LISTED_KINDS, newest=query.limit)
            documents += mail
            unseen = _email_count(ctx) - len(mail)
    tags = sorted({tag for _, named in _meta(ctx).values() for tag in named})
    if query.filed is not None:
        named = {row["name"] for row in ctx.bus.db.fetch_all("SELECT name FROM document_folders")}
        documents = [d for d in documents if (d.folder in named) == query.filed]
    if query.folder:
        documents = [d for d in documents if d.folder == query.folder]
    if query.tag:
        documents = [d for d in documents if query.tag in d.tags]
    if query.file_type:
        documents = [d for d in documents if _file_type(d.name) == query.file_type]
    if query.sender:
        who = query.sender.lower()
        documents = [d for d in documents if d.sender and who in d.sender.lower()]
    if query.date_from:
        documents = [d for d in documents if d.date >= query.date_from]
    if query.date_to:
        documents = [d for d in documents if d.date <= query.date_to]
    ranks: dict[str, int] = {}
    if query.query.strip():
        ranks_by_words = _search_keys(ctx, query.query)
        engine = semantic.engine()
        # Words always work. Meaning only joins in if the person chose to download its model.
        places: dict[str, str | None] = {}
        if engine is not None and engine.is_ready():
            places = {
                hit.ref: hit.place
                for hit in engine.search(query.query, {"document"}, MEANING_CANDIDATES)
            }
        ranks = {key: ranks_by_words.get(key, BY_MEANING) for key in {*ranks_by_words, *places}}
        documents = [
            d.model_copy(update={"place": places.get(d.key)}) for d in documents if d.key in ranks
        ]
    documents.sort(key=lambda d: d.date, reverse=True)
    # Sorted again and stable, so within each kind of match the newest comes first.
    documents.sort(key=lambda d: ranks.get(d.key, 0), reverse=True)
    folders = ctx.bus.db.fetch_all("SELECT name FROM document_folders ORDER BY position")
    shown = documents[: query.limit]
    if ranks:
        phrases = _phrases(query.query)
        shown = [d.model_copy(update={"line": _line(ctx, d.key, phrases)}) for d in shown]
    return DocumentLibrary(
        documents=shown,
        folders=[row["name"] for row in folders],
        tags=tags,
        total=len(documents) + unseen,
    )


def shared(
    ctx: Context, words: str, mail: tuple[str, tuple[object, ...]] | None
) -> list[DocumentRow]:
    """What an agent outside the app is shown: the person's own documents, and the files that came
    with the messages `mail` selects. Best match first, or newest first without words."""
    documents = [*_uploads(ctx), *_home_rows(ctx)]
    if mail is not None:
        documents += _email_parts(ctx, f"AND m.id IN ({mail[0]})", mail[1], LISTED_KINDS)
    ranks = _search_keys(ctx, words) if words.strip() else None
    if ranks is not None:
        documents = [d for d in documents if d.key in ranks]
    documents.sort(key=lambda d: ((ranks or {}).get(d.key, 0), d.date), reverse=True)
    return documents


def _own_text(ctx: Context, key: str) -> str:
    """What an uploaded file, or one made in Home, says."""
    kind, identifier = key.split(":")
    table = {"u": "documents", "h": "home_files"}[kind]
    rows = ctx.bus.db.fetch_all(f"SELECT text FROM {table} WHERE id = ?", (int(identifier),))  # noqa: S608
    return str(rows[0]["text"] or "") if rows else ""


# How many files with the most of the words are read to check them.
LOOKED_INTO = 20
LOOK_LINE = 200


def look(ctx: Context, words: list[str], text: str, limit: int) -> list[DocumentRow]:
    """The few documents that stand out for what the person wrote, best first, for the look an
    agent is given before it starts. Unlike the search, not every word has to be there, and
    nothing is given rather than a weak match: a name holding one of the words, a text holding at
    least two and half of them, or one that stands out by meaning. Mail's attachments are found by
    name and meaning only, and never when the mail is kept from the AI.
    shortcut: home files' text is scanned, not indexed; move it to FTS5 if a Home holds thousands."""
    if not words:
        return []
    db = ctx.bus.db
    uploads = db.fetch_all("SELECT id, name FROM documents")
    homes = db.fetch_all("SELECT id, name FROM home_files")
    any_name = " OR ".join(["p.filename LIKE ?"] * len(words))
    visible = f"m.folder_role NOT IN ('junk', 'trash') AND NOT {store.hidden_from_ai('t.category')}"
    mail = (
        "message_parts p JOIN messages m ON m.id = p.message JOIN threads t ON t.id = m.thread_id"
    )
    parts = db.fetch_all(
        f"SELECT p.message, p.part_index, p.filename AS name FROM {mail}"  # noqa: S608
        f" WHERE p.kind IN ('attachment', 'risky') AND {visible} AND ({any_name})"
        " ORDER BY m.date DESC LIMIT 200",
        [f"%{word}%" for word in words],
    )
    names = {
        **{f"u:{row['id']}": row["name"] for row in uploads},
        **{f"h:{row['id']}": row["name"] for row in homes},
        **{f"m:{row['message']}:{row['part_index']}": row["name"] for row in parts},
    }

    def held(content: str) -> set[str]:
        """Which of the words start a word in it."""
        found = set(re.findall(r"[^\W_]+", content.casefold()))
        return {word for word in words if any(piece.startswith(word) for piece in found)}

    in_name = {key: held(name) for key, name in names.items()}
    # A word in the name of many files ("report", "plan") says nothing about which one, alone.
    common = {
        word
        for word in words
        if sum(word in found for found in in_name.values()) > max(limit, len(names) // 5)
    }
    ranks: dict[str, tuple[int, int]] = {
        key: (IN_NAME, len(found))
        for key, found in in_name.items()
        if found - common or len(found) > 1
    }
    # In the text, one word is chance unless it's all there is to go on.
    enough = max(min(2, len(words)), (len(words) + 1) // 2)
    some = {
        f"u:{row['rowid']}"
        for row in db.fetch_all(
            "SELECT rowid FROM document_search WHERE document_search MATCH ? ORDER BY rank LIMIT ?",
            (" OR ".join(f'"{word}"*' for word in words), LOOKED_INTO),
        )
    }
    many = " + ".join(["(text LIKE ?)"] * len(words))
    some |= {
        f"h:{row['id']}"
        for row in db.fetch_all(
            f"SELECT id, {many} AS held FROM home_files WHERE held >= ?"  # noqa: S608
            " ORDER BY held DESC, modified DESC LIMIT ?",
            (*(f"%{word}%" for word in words), enough, LOOKED_INTO),
        )
    }
    for key in some - ranks.keys():
        count = len(held(_own_text(ctx, key)))
        if count >= enough:
            ranks[key] = (IN_TEXT, count)
    meant: dict[str, str] = {}
    engine = semantic.engine()
    if engine is not None and engine.is_ready():
        meant = {hit.ref: hit.excerpt for hit in engine.search(text, {"document"}, limit)}
    order = list(meant)
    for key in order:
        # Both by its words and by its meaning is better than either.
        kind_of, count = ranks.get(key, (BY_MEANING, 0))
        ranks[key] = (kind_of, count + 1)
    best = sorted(
        ranks,
        key=lambda key: (*ranks[key], -order.index(key) if key in meant else -len(order)),
        reverse=True,
    )[:limit]
    found = []
    for key in best:
        try:
            document = _find(ctx, key)
        except CommandError:
            continue
        line = None
        if document.source != "email":
            # The line with the most of the words, or the part that means the same.
            lines = _own_text(ctx, key).splitlines()
            fits = max(lines, key=lambda one: len(held(one)), default="")
            line = " ".join((fits if held(fits) else meant.get(key, "")).split())[:LOOK_LINE]
        found.append(document.model_copy(update={"line": line or None}))
    return found


def _file_type(name: str) -> str:
    extension = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    return next((kind for kind, known in FILE_TYPES.items() if extension in known), "other")


def _part_data(ctx: Context, message: int, index: int) -> bytes | None:
    if index >= PST_PART_OFFSET:
        rows = ctx.bus.db.fetch_all(
            "SELECT i.path, m.folder, m.item FROM pst_messages m JOIN pst_imports i ON i.id = m.import_id"
            " WHERE m.message = ?",
            (message,),
        )
        if not rows:
            return None
        try:
            return read_attachment(
                rows[0]["path"], rows[0]["folder"], rows[0]["item"], index - PST_PART_OFFSET
            )
        except OSError, FileNotFoundError:
            return None
    raw = store.raw_of(ctx.bus.db, message)
    found = part_bytes(raw, index) if raw else None
    return found[0] if found else None


def part_text(ctx: Context, message: int, index: int) -> str:
    """The attachment's text, read once and kept. Mail search then finds it too."""
    rows = ctx.bus.db.fetch_all(
        "SELECT filename, kind, text FROM message_parts WHERE message = ? AND part_index = ?",
        (message, index),
    )
    if not rows or rows[0]["kind"] == "risky":
        return ""
    if rows[0]["text"] is not None:
        return str(rows[0]["text"])
    data = _part_data(ctx, message, index)
    found = extract_safely(rows[0]["filename"], data) if data else Extraction("", "empty")
    with ctx.bus.db.transaction() as tx:
        _save_part(tx, message, index, found)
    return found.text


def _save_part(tx: sqlite3.Connection, message: int, index: int, found: Extraction) -> None:
    tx.execute(
        "UPDATE message_parts SET text = ?, extraction = ?, extraction_reason = ?, reader_version = ?"
        " WHERE message = ? AND part_index = ?",
        (found.text, found.status, found.reason, EXTRACTOR_VERSION, message, index),
    )
    combined = tx.execute(
        "SELECT group_concat(text, ' ') FROM message_parts WHERE message = ? AND text != ''",
        (message,),
    ).fetchone()[0]
    tx.execute("UPDATE mail_search SET attachments = ? WHERE rowid = ?", (combined or "", message))


def extract_message(ctx: Context, message: int) -> None:
    parts = ctx.bus.db.fetch_all(
        "SELECT part_index FROM message_parts WHERE message = ? AND kind = 'attachment' AND text IS NULL",
        (message,),
    )
    for part in parts:
        part_text(ctx, message, part["part_index"])
    if parts:
        with ctx.bus.unit_of_work() as work:
            work.emit(
                "document.indexed", {"message": message}, source="documents", trace_id=ctx.trace_id
            )


@documents_module.on("data.exportRequested", "documents.export")
def export_documents(event: AppEvent, ctx: Context) -> None:
    """The person's uploaded documents, as they are. Attachments go with their mail."""
    target = Path(str(event.payload["folder"])) / "documents"
    target.mkdir(parents=True, exist_ok=True)
    copied = 0
    for row in ctx.bus.db.fetch_all("SELECT name, stored_name FROM documents"):
        source = _file_folder(ctx) / row["stored_name"]
        if source.exists():
            name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", row["name"]) or row["stored_name"]
            place = target / name
            if place.exists():
                place = target / f"{place.stem}-{row['stored_name']}{place.suffix}"
            shutil.copyfile(source, place)
            copied += 1
    with ctx.bus.unit_of_work() as work:
        work.emit(
            "data.exported",
            {"part": "documents", "count": copied},
            source="documents",
            trace_id=ctx.trace_id,
        )


@documents_module.on("mail.received", "documents.extract_new_mail")
def extract_new_mail(event: AppEvent, ctx: Context) -> None:
    """New mail is read now. History waits until someone opens it."""
    extract_message(ctx, int(event.payload["message_id"]))


@documents_module.on("thread.opened", "documents.extract_opened")
def extract_opened(event: AppEvent, ctx: Context) -> None:
    for row in ctx.bus.db.fetch_all(
        "SELECT id FROM messages WHERE thread_id = ?", (event.payload["thread_id"],)
    ):
        extract_message(ctx, row["id"])


def _find(ctx: Context, key: str) -> DocumentRow:
    if key.startswith(("u:", "h:")):
        number = key[2:]
        rows = _uploads if key.startswith("u:") else _home_rows
        found = rows(ctx, int(number)) if number.isdigit() else []
    else:
        parts = key.split(":")
        if len(parts) != 3:
            raise CommandError("document.not_found", "That document no longer exists.", 404)
        found = _email_parts(
            ctx,
            "AND p.message = ? AND p.part_index = ?",
            (int(parts[1]), int(parts[2])),
            # A picture pasted in a mail isn't in the library, but its mail names it.
            kinds=(*EMAIL_KINDS, "inline"),
        )
    if not found:
        raise CommandError("document.not_found", "That document no longer exists.", 404)
    return found[0]


@documents_module.query("documents.get")
def get_document(query: GetDocument, ctx: Context) -> DocumentPreview:
    document = _find(ctx, query.key)
    if query.key.startswith("u:"):
        rows = ctx.bus.db.fetch_all(
            "SELECT text FROM documents WHERE id = ?", (int(query.key[2:]),)
        )
        text = rows[0]["text"] or "" if rows else ""
    elif query.key.startswith("h:"):
        rows = ctx.bus.db.fetch_all(
            "SELECT text FROM home_files WHERE id = ?", (int(query.key[2:]),)
        )
        text = rows[0]["text"] if rows else ""
    else:
        _, message, index = query.key.split(":")
        text = part_text(ctx, int(message), int(index))
        # Read just now, it may say why there is no text or not all of it.
        document = _find(ctx, query.key)
    return DocumentPreview(document=document, text=text)


@documents_module.command("documents.update")
def update_document(command: UpdateDocument, ctx: Context) -> DocumentDone:
    _find(ctx, command.key)
    with ctx.bus.unit_of_work() as work:
        work.tx.execute(
            "INSERT INTO document_meta (key, folder, tags) VALUES (?, ?, ?)"
            " ON CONFLICT (key) DO UPDATE SET folder = excluded.folder, tags = excluded.tags",
            (command.key, command.folder, json.dumps(command.tags)),
        )
        work.emit(
            "documents.changed",
            # Filed in a folder: for whatever waits for one there, it just came.
            {"key": command.key, **_came(ctx, command.key, command.folder, datetime.now(UTC))},
            source="documents",
            trace_id=ctx.trace_id,
        )
    return DocumentDone()


def _folder_of(ctx: Context, key: str) -> str | None:
    rows = ctx.bus.db.fetch_all("SELECT folder FROM document_meta WHERE key = ?", (key,))
    return rows[0]["folder"] if rows else None


def _came(ctx: Context, key: str, folder: str | None, when: datetime) -> dict[str, Any]:
    """Which file changed, in words: its name, the folders it's in and when it got there."""
    row = _find(ctx, key)
    folders = [folder] if folder else []
    if key.startswith("h:"):
        path = ctx.bus.db.fetch_all("SELECT path FROM home_files WHERE id = ?", (int(key[2:]),))
        folders.append(str(Path(path[0]["path"]).parent.as_posix()))
    return {"name": row.name, "folders": folders, "changed": when.astimezone(UTC).isoformat()}


@documents_module.command("documents.saveFolders")
def save_folders(command: SaveFolders, ctx: Context) -> DocumentDone:
    with ctx.bus.unit_of_work() as work:
        work.tx.execute("DELETE FROM document_folders")
        for position, name in enumerate(dict.fromkeys(command.folders)):
            work.tx.execute(
                "INSERT INTO document_folders (name, position) VALUES (?, ?)", (name, position)
            )
        work.emit("documents.changed", {"key": None}, source="documents", trace_id=ctx.trace_id)
    return DocumentDone()


def _folder_named(ctx: Context, name: str) -> None:
    if not ctx.bus.db.fetch_all("SELECT 1 FROM document_folders WHERE name = ?", (name,)):
        raise CommandError("folder.not_found", "That folder no longer exists.", 404)


@documents_module.command("documents.renameFolder")
def rename_folder(command: RenameFolder, ctx: Context) -> DocumentDone:
    _folder_named(ctx, command.name)
    to = command.to.strip()
    if not to:
        raise CommandError("folder.no_name", "A folder needs a name.", 422)
    if to != command.name and ctx.bus.db.fetch_all(
        "SELECT 1 FROM document_folders WHERE name = ?", (to,)
    ):
        raise CommandError("folder.exists", f"There's already a folder called {to}.", 409)
    with ctx.bus.unit_of_work() as work:
        work.tx.execute("UPDATE document_folders SET name = ? WHERE name = ?", (to, command.name))
        work.tx.execute("UPDATE document_meta SET folder = ? WHERE folder = ?", (to, command.name))
        work.emit("documents.changed", {"key": None}, source="documents", trace_id=ctx.trace_id)
    return DocumentDone()


@documents_module.command("documents.removeFolder")
def remove_folder(command: RemoveFolder, ctx: Context) -> DocumentDone:
    _folder_named(ctx, command.name)
    with ctx.bus.unit_of_work() as work:
        work.tx.execute("DELETE FROM document_folders WHERE name = ?", (command.name,))
        work.tx.execute("UPDATE document_meta SET folder = NULL WHERE folder = ?", (command.name,))
        work.emit("documents.changed", {"key": None}, source="documents", trace_id=ctx.trace_id)
    return DocumentDone()


@documents_module.command("documents.remove")
def remove_document(command: RemoveDocument, ctx: Context) -> DocumentDone:
    if not command.key.startswith("u:"):
        raise CommandError(
            "document.not_removable", "Mail attachments stay with their message.", 422
        )
    identifier = int(command.key[2:])
    rows = ctx.bus.db.fetch_all("SELECT stored_name FROM documents WHERE id = ?", (identifier,))
    if not rows:
        raise CommandError("document.not_found", "That document no longer exists.", 404)
    with ctx.bus.unit_of_work() as work:
        work.tx.execute("DELETE FROM documents WHERE id = ?", (identifier,))
        work.tx.execute("DELETE FROM document_search WHERE rowid = ?", (identifier,))
        work.tx.execute("DELETE FROM document_meta WHERE key = ?", (command.key,))
        work.emit(
            "documents.changed", {"key": command.key}, source="documents", trace_id=ctx.trace_id
        )
    (_file_folder(ctx) / rows[0]["stored_name"]).unlink(missing_ok=True)
    engine = semantic.engine()
    if engine is not None:
        engine.forget("document", command.key)
    return DocumentDone()


@documents_module.command("documents.readAgain")
def read_again(command: ReadDocumentAgain, ctx: Context) -> DocumentDone:
    """For a file that failed. A new version of the reader may do better."""
    _find(ctx, command.key)
    if command.key.startswith("u:"):
        with ctx.bus.unit_of_work() as work:
            work.tx.execute(
                "UPDATE documents SET status = 'pending', status_reason = NULL WHERE id = ?",
                (int(command.key[2:]),),
            )
            work.emit(
                "documents.changed", {"key": command.key}, source="documents", trace_id=ctx.trace_id
            )
        _reader_wake.set()
    elif command.key.startswith("h:"):
        with ctx.bus.db.transaction() as tx:
            tx.execute(
                "UPDATE home_files SET status = 'pending', status_reason = NULL WHERE id = ?",
                (int(command.key[2:]),),
            )
        _reader_wake.set()
    else:
        _, message, index = command.key.split(":")
        with ctx.bus.db.transaction() as tx:
            tx.execute(
                "UPDATE message_parts SET text = NULL, extraction = NULL, extraction_reason = NULL"
                " WHERE message = ? AND part_index = ?",
                (int(message), int(index)),
            )
        part_text(ctx, int(message), int(index))
        with ctx.bus.unit_of_work() as work:
            work.emit(
                "document.indexed",
                {"message": int(message)},
                source="documents",
                trace_id=ctx.trace_id,
            )
    engine = semantic.engine()
    if engine is not None:
        engine.forget("document", command.key)
    return DocumentDone()


MEANING_CANDIDATES = 100
# How much of a file's line a search shows, in characters.
LINE_BEFORE = 32
LINE_LENGTH = 200
_reader_wake = threading.Event()
_reader_stop = threading.Event()
_reader_thread: threading.Thread | None = None


def _save_upload_text(
    tx: sqlite3.Connection, identifier: int, name: str, found: Extraction
) -> None:
    saved = tx.execute(
        "UPDATE documents SET text = ?, status = ?, status_reason = ?, reader_version = ? WHERE id = ?",
        (found.text, found.status, found.reason, EXTRACTOR_VERSION, identifier),
    )
    if not saved.rowcount:
        return  # Removed while it was being read.
    tx.execute("DELETE FROM document_search WHERE rowid = ?", (identifier,))
    tx.execute(
        "INSERT INTO document_search (rowid, name, text) VALUES (?, ?, ?)",
        (identifier, name, found.text),
    )


def _save_home_file(tx: sqlite3.Connection, identifier: int, found: Extraction) -> None:
    tx.execute(
        "UPDATE home_files SET text = ?, status = ?, status_reason = ?, reader_version = ? WHERE id = ?",
        (found.text, found.status, found.reason, EXTRACTOR_VERSION, identifier),
    )


def _read_pending(ctx: Context) -> bool:
    """Reads one waiting upload. False when there aren't any."""
    rows = ctx.bus.db.fetch_all(
        "SELECT id, name, stored_name, added FROM documents WHERE status = 'pending'"
        " ORDER BY id LIMIT 1"
    )
    if not rows:
        return False
    row = rows[0]
    try:
        data = (_file_folder(ctx) / row["stored_name"]).read_bytes()
        found = extract_safely(row["name"], data)
    except OSError:
        found = Extraction("", "failed", "This file is missing from your Home folder.")
    key = f"u:{row['id']}"
    came = _came(ctx, key, _folder_of(ctx, key), datetime.fromisoformat(row["added"]))
    with ctx.bus.unit_of_work() as work:
        _save_upload_text(work.tx, row["id"], row["name"], found)
        work.emit(
            "documents.changed", {"key": key, **came}, source="documents", trace_id=ctx.trace_id
        )
        work.emit("document.indexed", {"key": key}, source="documents", trace_id=ctx.trace_id)
    log.info("document_read", status=found.status)
    return True


def _program_folder(folder: Path) -> bool:
    """A browser profile, a cache or installed packages: a program's own, whatever is in it."""
    return folder.name.lower() in PROGRAM_FOLDERS or any(
        (folder / mark).is_file() for mark in PROFILE_MARKS
    )


def _made_files(root: Path) -> Iterator[Path]:
    """The files in Home's artifacts that are documents. The rest stays on disk, unlisted."""
    for where, folders, files in os.walk(root):
        here = Path(where)
        folders[:] = [
            name
            for name in folders
            if not name.startswith(".") and not _program_folder(here / name)
        ]
        for name in files:
            path = here / name
            if name.startswith((".", "~$")) or path.suffix.lower() not in OPENED_TYPES:
                continue
            if path.is_file() and not path.is_symlink():
                yield path


def _scan_home_files(ctx: Context) -> None:
    """Keeps up with artifacts, however they got there: an agent, or the person's own editor."""
    root = ctx.config.home / INDEXED_FOLDER
    seen: dict[str, Path] = {}
    for path in _made_files(root):
        relative = path.relative_to(ctx.config.home).as_posix()
        # Linux allows names that aren't valid text, and the database can't hold those.
        if not _has_bad_text(relative):
            seen[relative] = path
    db = ctx.bus.db
    known = {
        row["path"]: row for row in db.fetch_all("SELECT id, path, size, modified FROM home_files")
    }
    changed = False
    with db.transaction() as tx:
        for relative, path in seen.items():
            info = path.stat()
            row = known.get(relative)
            if row and row["size"] == info.st_size and row["modified"] == info.st_mtime:
                continue
            changed = True
            tx.execute(
                "INSERT INTO home_files (path, name, size, modified, added, status) VALUES (?, ?, ?, ?, ?, 'pending')"
                " ON CONFLICT (path) DO UPDATE SET size = excluded.size, modified = excluded.modified, status = 'pending'",
                (relative, path.name, info.st_size, info.st_mtime, datetime.now(UTC).isoformat()),
            )
    engine = semantic.engine()
    for relative, row in known.items():
        stale = relative not in seen or row["modified"] != seen[relative].stat().st_mtime
        if stale and engine is not None:
            engine.forget("document", f"h:{row['id']}")
    gone = [row["id"] for relative, row in known.items() if relative not in seen]
    if gone:
        changed = True
        with db.transaction() as tx:
            for identifier in gone:
                tx.execute("DELETE FROM home_files WHERE id = ?", (identifier,))
    if changed:
        with ctx.bus.unit_of_work() as work:
            work.emit("documents.changed", {}, source="documents", trace_id=ctx.trace_id)


def _has_bad_text(name: str) -> bool:
    try:
        name.encode("utf-8")
    except UnicodeEncodeError:
        return True
    return False


def _read_home_file(ctx: Context) -> bool:
    rows = ctx.bus.db.fetch_all(
        "SELECT id, path, name, added, modified FROM home_files WHERE status = 'pending'"
        " ORDER BY id LIMIT 1"
    )
    if not rows:
        return False
    row = rows[0]
    try:
        found = extract_safely(row["name"], (ctx.config.home / row["path"]).read_bytes())
    except OSError:
        found = Extraction("", "failed", "This file is missing from your Home folder.")
    key = f"h:{row['id']}"
    # A copied file keeps its old date, and one changed again is news again.
    when = max(
        datetime.fromisoformat(row["added"]), datetime.fromtimestamp(row["modified"], tz=UTC)
    )
    came = _came(ctx, key, _folder_of(ctx, key), when)
    with ctx.bus.unit_of_work() as work:
        _save_home_file(work.tx, row["id"], found)
        work.emit(
            "documents.changed", {"key": key, **came}, source="documents", trace_id=ctx.trace_id
        )
        work.emit("document.indexed", {"key": key}, source="documents", trace_id=ctx.trace_id)
    return True


def _read_old_attachment(ctx: Context) -> bool:
    """History isn't read as it arrives, but search can't find what was never read."""
    rows = ctx.bus.db.fetch_all(
        "SELECT p.message FROM message_parts p JOIN messages m ON m.id = p.message"
        " WHERE p.kind = 'attachment' AND p.text IS NULL AND m.folder_role NOT IN ('junk', 'trash')"
        " ORDER BY p.message DESC LIMIT 1"
    )
    if not rows:
        return False
    extract_message(ctx, int(rows[0]["message"]))
    return True


def _read_older(ctx: Context) -> bool:
    """Reads again one file an older reader read. What's there stays findable until it's replaced."""
    engine = semantic.engine()
    if engine is None:
        return False
    rows = ctx.bus.db.fetch_all(
        "SELECT 'u:' || id AS key, name, text FROM documents"
        " WHERE status != 'pending' AND reader_version < ?"
        " UNION ALL SELECT 'h:' || id, name, text FROM home_files"
        " WHERE status != 'pending' AND reader_version < ?"
        " UNION ALL SELECT 'm:' || p.message || ':' || p.part_index, p.filename, p.text"
        " FROM message_parts p JOIN messages m ON m.id = p.message"
        " WHERE p.kind = 'attachment' AND p.text IS NOT NULL AND p.reader_version < ?"
        " AND m.folder_role NOT IN ('junk', 'trash') LIMIT 1",
        (EXTRACTOR_VERSION,) * 3,
    )
    if not rows:
        return False
    key, name, old = rows[0]["key"], rows[0]["name"], rows[0]["text"]
    try:
        file = document_file(ctx, key)
        found = extract_safely(name, file[1]) if file else None
    except Exception:
        # One file that can't be opened mustn't hold up the ones after it.
        log.exception("document_read_again_failed")
        found = None
    kind, _, rest = key.partition(":")
    identifier, _, part = rest.partition(":")
    if found is None or (old and not found.text):
        # The file has gone or can't be read now. The older reading is better than none.
        table, where = {
            "u": ("documents", "id = ?"),
            "h": ("home_files", "id = ?"),
            "m": ("message_parts", "message = ? AND part_index = ?"),
        }[kind]
        with ctx.bus.db.transaction() as tx:
            tx.execute(
                f"UPDATE {table} SET reader_version = ? WHERE {where}",  # noqa: S608
                (EXTRACTOR_VERSION, *(int(n) for n in rest.split(":"))),
            )
        return True
    if found.text != old:
        # Before the new text is saved, so stopping between the two can't lose it.
        engine.outdate("document", key)
    with ctx.bus.db.transaction() as tx:
        if kind == "m":
            _save_part(tx, int(identifier), int(part), found)
        elif kind == "u":
            _save_upload_text(tx, int(identifier), name, found)
        else:
            _save_home_file(tx, int(identifier), found)
    return True


def _reader_loop(ctx: Context) -> None:
    caught_up = True
    while not _reader_stop.is_set():
        try:
            if _home_changed.is_set():
                _home_changed.clear()
                _scan_home_files(ctx)
            if _read_pending(ctx) or _read_home_file(ctx):
                continue
            if _read_old_attachment(ctx):
                # Gently, since people are using the app while this catches up.
                _reader_stop.wait(BETWEEN_OLD_ATTACHMENTS)
                continue
            if _read_older(ctx):
                caught_up = False
                _reader_stop.wait(BETWEEN_OLD_ATTACHMENTS)
                continue
            if not caught_up:
                # Said once, not for each file: hundreds can be read again after an update.
                caught_up = True
                with ctx.bus.unit_of_work() as work:
                    work.emit("documents.changed", {}, source="documents", trace_id=ctx.trace_id)
        except Exception:
            log.exception("document_reader_failed")
        _reader_wake.wait(READER_IDLE_SECONDS)
        _reader_wake.clear()


def _start_reader(ctx: Context) -> None:
    global _reader_thread
    _reader_stop.clear()
    _reader_thread = threading.Thread(
        target=_reader_loop, args=(ctx,), daemon=True, name="document-reader"
    )
    _reader_thread.start()


def _stop_reader() -> None:
    _reader_stop.set()
    _reader_wake.set()
    if _reader_thread is not None:
        _reader_thread.join(timeout=10)


documents_module.on_start.append(_start_reader)
documents_module.on_stop.append(_stop_reader)


def save_upload(ctx: Context, name: str, data: bytes) -> DocumentRow:
    """Copies the file into Home under a generated name, so a filename can't choose where it lands.

    Its text is read afterwards, in the background, so a large file doesn't hold anything up."""
    clean = Path(name.replace("\\", "/")).name.strip() or "document"
    extension = clean.rsplit(".", 1)[-1].lower() if "." in clean else ""
    if not data:
        raise CommandError("document.empty", f"{clean} is empty, so it wasn't added.", 422)
    if extension in RISKY_EXTENSIONS:
        raise CommandError(
            "document.risky",
            f"{clean} wasn't added, because this kind of file can run programs.",
            422,
        )
    sha256 = hashlib.sha256(data).hexdigest()
    same = ctx.bus.db.fetch_all("SELECT id FROM documents WHERE sha256 = ? LIMIT 1", (sha256,))
    if same:
        return _find(ctx, f"u:{same[0]['id']}").model_copy(update={"duplicate": True})
    suffix = Path(clean).suffix[:16]
    stored = f"{uuid.uuid4().hex}{suffix}"
    folder = _file_folder(ctx)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / stored).write_bytes(data)
    content_type = mimetypes.guess_type(clean)[0] or "application/octet-stream"
    with ctx.bus.unit_of_work() as work:
        cursor = work.tx.execute(
            "INSERT INTO documents (name, stored_name, content_type, size, added, text, status, sha256)"
            " VALUES (?, ?, ?, ?, ?, '', 'pending', ?)",
            (clean, stored, content_type, len(data), datetime.now(UTC).isoformat(), sha256),
        )
        identifier = int(cursor.lastrowid or 0)
        work.tx.execute(
            "INSERT INTO document_search (rowid, name, text) VALUES (?, ?, '')", (identifier, clean)
        )
        work.emit(
            "documents.changed",
            {"key": f"u:{identifier}"},
            source="documents",
            trace_id=ctx.trace_id,
        )
    _reader_wake.set()
    log.info("document_added", size=len(data))
    return _find(ctx, f"u:{identifier}")


def document_file(ctx: Context, key: str) -> tuple[str, bytes] | None:
    if key.startswith("u:"):
        rows = ctx.bus.db.fetch_all(
            "SELECT name, stored_name FROM documents WHERE id = ?", (int(key[2:]),)
        )
        if not rows:
            return None
        path = _file_folder(ctx) / rows[0]["stored_name"]
        return (rows[0]["name"], path.read_bytes()) if path.exists() else None
    if key.startswith("h:"):
        rows = ctx.bus.db.fetch_all("SELECT path FROM home_files WHERE id = ?", (int(key[2:]),))
        return home_file(ctx, rows[0]["path"]) if rows else None
    parts = key.split(":")
    if len(parts) != 3:
        return None
    message, index = int(parts[1]), int(parts[2])
    rows = ctx.bus.db.fetch_all(
        "SELECT filename, kind FROM message_parts WHERE message = ? AND part_index = ?",
        (message, index),
    )
    if not rows or rows[0]["kind"] == "risky":
        return None
    data = _part_data(ctx, message, index)
    return (rows[0]["filename"], data) if data is not None else None


# What a file looks like

# Enough for a first page.
LOOK_TEXT = 3000


def _version(ctx: Context, key: str) -> str:
    """Only a file in Home can change under the same key."""
    if not key.startswith("h:"):
        return ""
    rows = ctx.bus.db.fetch_all(
        "SELECT modified, size FROM home_files WHERE id = ?", (int(key[2:]),)
    )
    return f"{rows[0]['modified']}-{rows[0]['size']}" if rows else ""


def _boxes(found: list[list[float]]) -> list[PageBox]:
    return [PageBox(x=x, y=y, width=width, height=height) for x, y, width, height in found]


@documents_module.query("documents.look")
def look_at_document(query: LookAtDocument, ctx: Context) -> DocumentLook:
    """Its first page, or the first with the words. Only text that's already been read is used, so
    resting on a line never starts reading an old attachment."""
    row = _find(ctx, query.key)
    kind = reader_kind(row.name, row.status)
    if row.risky:
        return DocumentLook(kind="other", pages=[])
    version = _version(ctx, query.key)
    size = "large" if query.large else "small"
    # Opened, a Word file reads better as text than as the small picture saved inside it.
    drawn = None
    if kind in {"pdf", "image"} or not query.large:
        drawn = pages.look(
            f"{query.key}@{version}",
            size,
            None,
            _phrases(query.query),
            lambda: document_file(ctx, query.key),
        )
    if drawn:
        return DocumentLook(
            kind=kind,
            pages=[PageSize(width=width, height=height) for width, height in drawn.sizes],
            page=drawn.first,
            version=version,
            marks=_boxes(drawn.marks.get(drawn.first, [])),
        )
    table, where = ("message_parts", "message = ? AND part_index = ?")
    if not query.key.startswith("m:"):
        table, where = ("documents" if query.key.startswith("u:") else "home_files", "id = ?")
    ids = [int(part) for part in query.key.split(":")[1:]]
    rows = ctx.bus.db.fetch_all(
        f"SELECT substr(text, 1, {LOOK_TEXT}) AS text FROM {table} WHERE {where}",  # noqa: S608
        tuple(ids),
    )
    return DocumentLook(kind=kind, pages=[], text=(rows[0]["text"] or "") if rows else "")


def page_picture(ctx: Context, key: str, page: int, *, large: bool) -> bytes | None:
    _find(ctx, key)
    found = pages.drawn(
        f"{key}@{_version(ctx, key)}",
        "large" if large else "small",
        page,
        lambda: document_file(ctx, key),
    )
    return found.picture if found else None


@documents_module.query("documents.pageText")
def page_text(query: GetPageText, ctx: Context) -> PageText:
    """An opened page's words where they stand, to select and copy, and the ones searched for."""
    file = f"{query.key}@{_version(ctx, query.key)}"
    phrases = _phrases(query.query)

    def read() -> tuple[str, bytes] | None:
        return document_file(ctx, query.key)

    drawn = pages.drawn(file, "large", query.page, read)
    found = pages.look(file, "large", query.page, phrases, read) if phrases and drawn else None
    return PageText(
        lines=[
            PageBox(x=x, y=y, width=width, height=height, text=line["text"])
            for line in (drawn.lines if drawn else [])
            for x, y, width, height in [line["box"]]
        ],
        marks=_boxes(found.marks.get(query.page, [])) if found else [],
    )


# Looking around Home


def _relative(ctx: Context, requested: str) -> Path:
    """Under Home, in a folder people may look at, with .. and links worked out first."""
    home = ctx.config.home.resolve()
    target = (home / requested).resolve()
    if not target.is_relative_to(home):
        raise CommandError("home.not_allowed", "That's outside your NexusAI Home.", 403)
    parts = target.relative_to(home).parts
    if parts and parts[0] not in READABLE_FOLDERS:
        raise CommandError("home.not_allowed", "NexusAI keeps that folder to itself.", 403)
    return target


def _entry(ctx: Context, path: Path, labels: dict[str, str]) -> HomeEntry:
    info = path.stat()
    relative = path.relative_to(ctx.config.home.resolve()).as_posix()
    return HomeEntry(
        name=path.name,
        label=labels.get(path.name, path.name),
        path=relative,
        is_folder=path.is_dir(),
        size=0 if path.is_dir() else info.st_size,
        modified=datetime.fromtimestamp(info.st_mtime, UTC).isoformat(),
    )


def _has_files(folder: Path) -> bool:
    """Every chat gets a scratch folder when it starts; most never put anything in it."""
    return any(names for _, _, names in os.walk(folder))


def _labels(ctx: Context, target: Path) -> dict[str, str]:
    """Scratch folders are named after sessions, and uploads get generated names."""
    relative = target.relative_to(ctx.config.home.resolve()).parts
    if relative == ("scratch",):
        rows = ctx.bus.db.fetch_all("SELECT id, title FROM agent_sessions")
        return {row["id"]: row["title"] for row in rows}
    if relative == ("documents",):
        rows = ctx.bus.db.fetch_all("SELECT stored_name, name FROM documents")
        return {row["stored_name"]: row["name"] for row in rows}
    return {}


@documents_module.query("homeFiles.list")
def list_home_folder(query: ListHomeFolder, ctx: Context) -> HomeFolder:
    target = _relative(ctx, query.path)
    home = ctx.config.home.resolve()
    if target == home:
        paths = [home / name for name in BROWSABLE_FOLDERS if (home / name).is_dir()]
    elif target.is_dir():
        paths = sorted(
            (
                path
                for path in target.iterdir()
                if not path.name.startswith(".")
                and not path.is_symlink()
                and not (path.is_dir() and _program_folder(path))
                and (target != home / "scratch" or path.is_file() or _has_files(path))
            ),
            key=lambda path: (not path.is_dir(), path.name.lower()),
        )[:LISTING_LIMIT]
    else:
        raise CommandError("home.not_found", "That folder no longer exists.", 404)
    labels = _labels(ctx, target) if target != home else {}
    entries = [_entry(ctx, path, labels) for path in paths]
    return HomeFolder(
        path=target.relative_to(home).as_posix() if target != home else "", entries=entries
    )


def _safe_page(found: tuple[str, bytes] | None) -> str | None:
    return sanitize(found[1].decode("utf-8", "replace"), []) if found else None


def reader_kind(name: str, status: str) -> ReaderKind:
    suffix = Path(name).suffix.lower()
    if suffix == ".pdf":
        return "pdf"
    if suffix in INLINE_TYPES:
        return "image"
    if suffix in MARKDOWN_TYPES:
        return "markdown"
    if suffix in TABLE_TYPES:
        return "table"
    if suffix in HTML_TYPES:
        return "html"
    if suffix in DOCUMENT_TYPES:
        return "document"
    return "code" if status in {"ready", "pending"} else "other"


def home_file(ctx: Context, requested: str) -> tuple[str, bytes] | None:
    target = _relative(ctx, requested)
    if not target.is_file():
        return None
    if target.stat().st_size > READ_LIMIT_BYTES:
        raise CommandError("home.too_large", "This file is too large to open here.", 413)
    return target.name, target.read_bytes()


@documents_module.query("documents.read")
def read_document(query: ReadDocument, ctx: Context) -> DocumentReader:
    """What the reader page shows. Files outside the library are read when they're opened."""
    if query.key:
        preview = cast(DocumentPreview, get_document(GetDocument(key=query.key), ctx))
        row = preview.document
        kind = reader_kind(row.name, row.status)
        return DocumentReader(
            name=row.name,
            kind=kind,
            text=preview.text,
            status=row.status,
            status_reason=row.status_reason,
            url=f"/api/documents/file?key={quote(row.key)}",
            key=row.key,
            html=_safe_page(document_file(ctx, row.key))
            if kind == "html" and not row.risky
            else None,
        )
    found = home_file(ctx, query.path or "")
    if found is None:
        raise CommandError("document.not_found", "That file no longer exists.", 404)
    name, data = found
    label = _labels(ctx, _relative(ctx, query.path or "").parent).get(name, name)
    extraction = extract_safely(label, data)
    return DocumentReader(
        name=label,
        kind=reader_kind(label, extraction.status),
        text=extraction.text,
        status=extraction.status,
        status_reason=extraction.reason,
        url=f"/api/home/file?path={quote(query.path or '')}",
        html=_safe_page(found) if reader_kind(label, extraction.status) == "html" else None,
    )


# Knows when artifacts change, so nothing has to keep checking.


class _ArtifactsChanged(FileSystemEventHandler):
    def on_any_event(self, event: Any) -> None:
        _home_changed.set()
        _reader_wake.set()


_observer: Any = None


def _start_watching(ctx: Context) -> None:
    global _observer
    folder = ctx.config.home / INDEXED_FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    _home_changed.set()
    _reader_wake.set()
    try:
        _observer = Observer()
        _observer.daemon = True
        _observer.schedule(_ArtifactsChanged(), str(folder), recursive=True)
        _observer.start()
    except OSError:
        # Some systems limit how many folders can be watched. A restart still catches up.
        log.warning("artifacts_not_watched")
        _observer = None


def _stop_watching() -> None:
    global _observer
    if _observer is not None:
        _observer.stop()
        _observer.join(timeout=5)
        _observer = None


documents_module.on_start.append(_start_watching)
documents_module.on_stop.append(_stop_watching)
