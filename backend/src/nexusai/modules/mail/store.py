"""The mail database: one record per message, grouped into threads. Threads are the unit of work."""

import difflib
import functools
import json
import re
import sqlite3
import unicodedata
import zlib
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta

import structlog

from nexusai.contracts.mail import (
    AttachmentView,
    GetSubjectTags,
    MailFolderRef,
    MessageView,
    SearchHit,
    SearchMail,
    SearchResults,
    SubjectTag,
    SubjectTags,
    ThreadList,
    ThreadRow,
    ThreadView,
)
from nexusai.contracts.settings import PRIORITY_SHOWS_DEFAULT
from nexusai.kernel import textmatch
from nexusai.kernel.config import MailConfig
from nexusai.kernel.database import Database, Migration
from nexusai.modules.mail import folders, quotes
from nexusai.modules.mail.attachments import classify
from nexusai.modules.mail.parse import (
    ParsedMessage,
    Part,
    normalize_subject,
    part_bytes,
    tags_of,
)
from nexusai.modules.mail.rules import Decision
from nexusai.modules.mail.safe_html import sanitize

log = structlog.get_logger()
# Pictures in one email read for showing it. More than this is a newsletter's sprite sheet.
INLINE_PARTS_READ = 60


def sync_settings(db: Database, account: str) -> sqlite3.Row | None:
    """How this account is set to download, and how its last check went."""
    rows = db.fetch_all("SELECT * FROM mail_sync_settings WHERE account = ?", (account,))
    return rows[0] if rows else None


MIGRATIONS = [
    Migration(
        "mail_001",
        """
CREATE TABLE mail_folders (
  account TEXT NOT NULL, name TEXT NOT NULL, role TEXT NOT NULL, uidvalidity INTEGER,
  last_uid INTEGER NOT NULL DEFAULT 0, backfill_below INTEGER, PRIMARY KEY (account, name));
CREATE TABLE threads (
  id INTEGER PRIMARY KEY AUTOINCREMENT, account TEXT NOT NULL, subject TEXT NOT NULL,
  subject_norm TEXT NOT NULL, root_index TEXT, last_date TEXT NOT NULL, snippet TEXT NOT NULL DEFAULT '',
  message_count INTEGER NOT NULL DEFAULT 0, unread_count INTEGER NOT NULL DEFAULT 0,
  flagged INTEGER NOT NULL DEFAULT 0, has_attachments INTEGER NOT NULL DEFAULT 0,
  participants TEXT NOT NULL DEFAULT '[]', category TEXT, category_source TEXT, why TEXT,
  status TEXT NOT NULL DEFAULT 'none', importance TEXT NOT NULL DEFAULT 'normal',
  in_inbox INTEGER NOT NULL DEFAULT 0, in_sent INTEGER NOT NULL DEFAULT 0,
  in_drafts INTEGER NOT NULL DEFAULT 0, in_trash INTEGER NOT NULL DEFAULT 0,
  in_archive INTEGER NOT NULL DEFAULT 0, in_other INTEGER NOT NULL DEFAULT 0);
CREATE INDEX threads_inbox ON threads (account, in_inbox, last_date DESC, id DESC);
CREATE INDEX threads_sent ON threads (account, in_sent, last_date DESC, id DESC);
CREATE INDEX threads_archive ON threads (account, in_archive, last_date DESC, id DESC);
CREATE INDEX threads_subject ON threads (account, subject_norm, last_date DESC);
CREATE INDEX threads_root ON threads (account, root_index);
CREATE TABLE messages (
  id INTEGER PRIMARY KEY AUTOINCREMENT, account TEXT NOT NULL, folder TEXT NOT NULL,
  folder_role TEXT NOT NULL, uid INTEGER NOT NULL, message_id TEXT NOT NULL,
  thread_id INTEGER NOT NULL, subject TEXT NOT NULL, from_name TEXT NOT NULL, from_addr TEXT NOT NULL,
  to_json TEXT NOT NULL, cc_json TEXT NOT NULL, date TEXT NOT NULL, snippet TEXT NOT NULL,
  own_text TEXT NOT NULL, clean_text TEXT NOT NULL, text TEXT NOT NULL, html TEXT,
  read INTEGER NOT NULL, flagged INTEGER NOT NULL, encrypted TEXT, signed INTEGER NOT NULL,
  rule TEXT, why TEXT, has_attachments INTEGER NOT NULL DEFAULT 0, UNIQUE (account, folder, uid));
CREATE INDEX messages_thread ON messages (thread_id, date);
CREATE INDEX messages_id ON messages (account, message_id);
CREATE TABLE message_raw (message INTEGER PRIMARY KEY, data BLOB NOT NULL);
CREATE TABLE message_refs (ref TEXT NOT NULL, message INTEGER NOT NULL);
CREATE INDEX message_refs_ref ON message_refs (ref);
CREATE TABLE message_parts (
  message INTEGER NOT NULL, part_index INTEGER NOT NULL, filename TEXT NOT NULL,
  content_type TEXT NOT NULL, size INTEGER NOT NULL, content_id TEXT, disposition TEXT,
  sha256 TEXT NOT NULL, kind TEXT NOT NULL, text TEXT, PRIMARY KEY (message, part_index));
CREATE INDEX message_parts_kind ON message_parts (kind);
CREATE TABLE image_hashes (sha256 TEXT PRIMARY KEY, seen INTEGER NOT NULL);
CREATE TABLE mail_outbox (
  id INTEGER PRIMARY KEY AUTOINCREMENT, account TEXT NOT NULL, op TEXT NOT NULL,
  payload TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0);
CREATE TABLE mail_drafts (id INTEGER PRIMARY KEY AUTOINCREMENT, body TEXT NOT NULL, updated TEXT NOT NULL);
CREATE VIRTUAL TABLE mail_search USING fts5(subject, sender, body, attachments, tokenize = 'unicode61');
""",
    ),
    Migration(
        "mail_messages_date_001",
        "CREATE INDEX messages_date ON messages (account, date DESC);",
    ),
    Migration(
        "mail_categories_001",
        """
CREATE TABLE mail_categories (
  name TEXT PRIMARY KEY, source TEXT NOT NULL, in_priority INTEGER NOT NULL DEFAULT 0,
  proposed INTEGER NOT NULL DEFAULT 0, why TEXT, sender TEXT, subject TEXT, created TEXT NOT NULL);
CREATE INDEX threads_date ON threads (account, last_date DESC, id DESC);
CREATE INDEX threads_category ON threads (account, category, last_date DESC, id DESC);
""",
    ),
    Migration(
        "mail_categories_order_001",
        """
ALTER TABLE mail_categories ADD COLUMN position INTEGER NOT NULL DEFAULT 0;
ALTER TABLE mail_categories ADD COLUMN updated TEXT;
""",
    ),
    Migration(
        "mail_sync_settings_001",
        """
CREATE TABLE mail_sync_settings (
  account TEXT PRIMARY KEY, pull_limit INTEGER, paused INTEGER NOT NULL DEFAULT 0, server_total INTEGER NOT NULL DEFAULT 0,
  last_check TEXT, last_found INTEGER NOT NULL DEFAULT 0, last_pulled INTEGER NOT NULL DEFAULT 0, last_found_at TEXT);
""",
    ),
    Migration(
        "mail_locations_001",
        """
CREATE TABLE message_locations (
  message INTEGER NOT NULL, account TEXT NOT NULL, folder TEXT NOT NULL, role TEXT NOT NULL, uid INTEGER NOT NULL,
  PRIMARY KEY (account, folder, uid));
CREATE INDEX message_locations_message ON message_locations (message);
INSERT INTO message_locations (message, account, folder, role, uid)
  SELECT id, account, folder, folder_role, uid FROM messages;
ALTER TABLE mail_folders ADD COLUMN server_count INTEGER NOT NULL DEFAULT 0;
ALTER TABLE mail_folders ADD COLUMN server_unseen INTEGER NOT NULL DEFAULT 0;
ALTER TABLE mail_folders ADD COLUMN uid_next INTEGER NOT NULL DEFAULT 0;
ALTER TABLE mail_folders ADD COLUMN history_more INTEGER NOT NULL DEFAULT 0;
ALTER TABLE mail_folders ADD COLUMN copies_below INTEGER;
ALTER TABLE threads ADD COLUMN in_junk INTEGER NOT NULL DEFAULT 0;
ALTER TABLE threads ADD COLUMN extra_categories TEXT NOT NULL DEFAULT '[]';
ALTER TABLE mail_sync_settings ADD COLUMN history_budget INTEGER;
ALTER TABLE mail_sync_settings ADD COLUMN never_delete INTEGER NOT NULL DEFAULT 1;
ALTER TABLE mail_sync_settings ADD COLUMN history_finished TEXT;
UPDATE mail_sync_settings SET history_budget = MAX(0, pull_limit - (SELECT COUNT(*) FROM messages m WHERE m.account = mail_sync_settings.account)) WHERE pull_limit IS NOT NULL;
UPDATE mail_sync_settings SET history_budget = 0, paused = 0 WHERE paused = 1;
ALTER TABLE mail_sync_settings DROP COLUMN pull_limit;
""",
    ),
    Migration(
        "mail_kinds_001",
        """
UPDATE threads SET category = 'Updates' WHERE category = 'Automated';
UPDATE threads SET category = 'Promotions' WHERE category = 'Newsletters';
UPDATE mail_categories SET name = 'Updates' WHERE name = 'Automated' AND NOT EXISTS (SELECT 1 FROM mail_categories WHERE name = 'Updates');
UPDATE mail_categories SET name = 'Promotions' WHERE name = 'Newsletters' AND NOT EXISTS (SELECT 1 FROM mail_categories WHERE name = 'Promotions');
""",
    ),
    Migration(
        "mail_category_priority_001",
        """
ALTER TABLE mail_categories ADD COLUMN priority_suggested INTEGER NOT NULL DEFAULT 0;
ALTER TABLE mail_categories ADD COLUMN priority_why TEXT;
""",
    ),
    Migration(
        "mail_category_votes_001",
        """
CREATE TABLE mail_category_votes (name TEXT NOT NULL, thread INTEGER NOT NULL, PRIMARY KEY (name, thread));
CREATE TABLE mail_starter_categories (added TEXT NOT NULL);
ALTER TABLE mail_categories ADD COLUMN needs_votes INTEGER NOT NULL DEFAULT 0;
""",
    ),
    Migration(
        "mail_images_001",
        """
CREATE TABLE mail_image_senders (address TEXT PRIMARY KEY, allow INTEGER NOT NULL);
UPDATE message_parts SET kind = 'signature' WHERE content_type LIKE 'image/%' AND kind IN ('inline', 'attachment') AND (
  size < 30000
  OR sha256 IN (SELECT sha256 FROM image_hashes WHERE seen >= 3)
  OR (size < 200000 AND (LOWER(filename) GLOB 'image[0-9]*.*' OR LOWER(filename) GLOB 'image.*' OR LOWER(filename) GLOB 'outlook-*' OR LOWER(filename) GLOB 'logo*' OR LOWER(filename) GLOB 'banner*' OR LOWER(filename) GLOB 'signature*' OR LOWER(filename) GLOB 'footer*')));
UPDATE message_parts SET kind = 'signature' WHERE kind = 'attachment' AND (content_type LIKE 'multipart/%' OR ((filename = '' OR filename = 'attachment') AND content_type IN ('text/x-amp-html', 'text/html', 'text/plain')));
UPDATE messages SET has_attachments = EXISTS (SELECT 1 FROM message_parts p WHERE p.message = messages.id AND p.kind IN ('attachment', 'calendar', 'risky'));
UPDATE threads SET has_attachments = EXISTS (SELECT 1 FROM messages m WHERE m.thread_id = threads.id AND m.has_attachments = 1);
""",
    ),
    Migration(
        "mail_pop3_001",
        "CREATE TABLE pop3_uids (account TEXT NOT NULL, name TEXT NOT NULL, uid INTEGER NOT NULL,"
        " PRIMARY KEY (account, name))",
    ),
    Migration(
        "mail_attention_001",
        """
ALTER TABLE threads ADD COLUMN next_action TEXT;
ALTER TABLE threads ADD COLUMN follow_up_on TEXT;
ALTER TABLE threads ADD COLUMN followup_notified TEXT;
CREATE INDEX threads_follow_up ON threads (status, follow_up_on);
CREATE INDEX messages_from ON messages (from_addr);
""",
    ),
    # Senders are looked up without regard to case, and a scan reads every email's whole body.
    Migration(
        "mail_search_vocab_001",
        "CREATE VIRTUAL TABLE mail_search_vocab USING fts5vocab(mail_search, row);",
    ),
    Migration(
        "mail_sender_lookup_001",
        """
DROP INDEX messages_from;
CREATE INDEX messages_from_lower ON messages (LOWER(from_addr));
""",
    ),
    Migration(
        "mail_decision_version_001",
        """
ALTER TABLE threads ADD COLUMN decision_version INTEGER NOT NULL DEFAULT 0;
ALTER TABLE threads ADD COLUMN importance_user_message INTEGER;
ALTER TABLE threads ADD COLUMN status_user_message INTEGER;
CREATE TRIGGER thread_decision_changed AFTER UPDATE OF status,importance,category,next_action,follow_up_on ON threads
BEGIN UPDATE threads SET decision_version = decision_version + 1 WHERE id = NEW.id; END;
CREATE TRIGGER thread_message_added AFTER INSERT ON messages
BEGIN UPDATE threads SET decision_version = decision_version + 1 WHERE id = NEW.thread_id; END;
CREATE TRIGGER thread_message_removed AFTER DELETE ON messages
BEGIN UPDATE threads SET decision_version = decision_version + 1 WHERE id = OLD.thread_id; END;
CREATE TRIGGER thread_message_edited AFTER UPDATE OF clean_text,subject,date,thread_id ON messages
WHEN NEW.clean_text IS NOT OLD.clean_text OR NEW.subject IS NOT OLD.subject OR NEW.date IS NOT OLD.date OR NEW.thread_id IS NOT OLD.thread_id
BEGIN UPDATE threads SET decision_version = decision_version + 1 WHERE id IN (OLD.thread_id, NEW.thread_id); END;
""",
    ),
    Migration(
        "mail_organization_001",
        """
ALTER TABLE mail_categories ADD COLUMN mode TEXT NOT NULL DEFAULT 'smart' CHECK (mode IN ('exact','smart'));
ALTER TABLE mail_categories ADD COLUMN description TEXT NOT NULL DEFAULT '';
UPDATE mail_categories SET mode = 'exact' WHERE sender IS NOT NULL OR subject IS NOT NULL OR source = 'rule';
UPDATE mail_categories SET description = name WHERE mode = 'smart';
UPDATE mail_categories SET in_priority = 0, mode = 'exact' WHERE name IN ('Updates','Promotions','Forums','Social');
ALTER TABLE threads ADD COLUMN latest_rule TEXT;
ALTER TABLE messages ADD COLUMN local_role TEXT;
CREATE TABLE mail_move_checks (id INTEGER PRIMARY KEY AUTOINCREMENT, account TEXT NOT NULL, thread INTEGER NOT NULL, target TEXT NOT NULL, preserved INTEGER NOT NULL, time TEXT NOT NULL);
DROP TRIGGER thread_decision_changed;
CREATE TRIGGER thread_decision_changed AFTER UPDATE OF status,importance,category,extra_categories,category_source,latest_rule,importance_user_message,status_user_message,next_action,follow_up_on ON threads
WHEN NEW.status IS NOT OLD.status OR NEW.importance IS NOT OLD.importance OR NEW.category IS NOT OLD.category OR NEW.extra_categories IS NOT OLD.extra_categories OR NEW.category_source IS NOT OLD.category_source OR NEW.latest_rule IS NOT OLD.latest_rule OR NEW.importance_user_message IS NOT OLD.importance_user_message OR NEW.status_user_message IS NOT OLD.status_user_message OR NEW.next_action IS NOT OLD.next_action OR NEW.follow_up_on IS NOT OLD.follow_up_on
BEGIN UPDATE threads SET decision_version=decision_version+1 WHERE id=NEW.id; END;
UPDATE threads SET latest_rule = (SELECT rule FROM messages WHERE thread_id = threads.id ORDER BY date DESC, id DESC LIMIT 1);
""",
    ),
    Migration(
        "mail_outbox_failures_001",
        "ALTER TABLE mail_outbox ADD COLUMN failed_at TEXT;"
        "ALTER TABLE mail_outbox ADD COLUMN error TEXT;",
    ),
    Migration(
        "mail_draft_uploads_001",
        """
CREATE TABLE mail_draft_uploads (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, content_type TEXT NOT NULL, size INTEGER NOT NULL,
  data BLOB NOT NULL, created TEXT NOT NULL);
""",
    ),
    # A reply on hidden mail that named the person: the words that did. On the conversation, it
    # lets the AI in while the mail stays in its folder.
    Migration(
        "mail_named_you_001",
        "ALTER TABLE threads ADD COLUMN named TEXT;ALTER TABLE messages ADD COLUMN named TEXT;",
    ),
    # Counting each folder's mail for the sidebar read every location (2026-11-29).
    Migration(
        "mail_locations_by_folder_001",
        "CREATE INDEX IF NOT EXISTS message_locations_folder"
        " ON message_locations (account, folder, message);",
    ),
    # The Mail agent puts mail in Priority itself, apart from importance (IL-24, 2026-12-12).
    Migration(
        "mail_ai_priority_001",
        "ALTER TABLE threads ADD COLUMN ai_priority INTEGER NOT NULL DEFAULT 0;"
        "ALTER TABLE threads ADD COLUMN priority_reason TEXT;",
    ),
    # Each default folder is added once by name, so one added to the config later reaches older Homes.
    Migration(
        "mail_starter_names_001", "ALTER TABLE mail_starter_categories ADD COLUMN name TEXT;"
    ),
    # Search finds the quoted mail that's nowhere else, such as what a forward brings. It has a
    # column of its own, which another agent searches only where it may read the conversation
    # whole. Mail already here is filled in by `index_quotes`.
    Migration(
        "mail_search_quotes_001",
        """
DROP TABLE mail_search_vocab;
CREATE VIRTUAL TABLE mail_search_new USING fts5(subject, sender, body, attachments, quoted, tokenize = 'unicode61');
INSERT INTO mail_search_new (rowid, subject, sender, body, attachments, quoted) SELECT rowid, subject, sender, body, attachments, '' FROM mail_search;
DROP TABLE mail_search;
ALTER TABLE mail_search_new RENAME TO mail_search;
CREATE VIRTUAL TABLE mail_search_vocab USING fts5vocab(mail_search, row);
ALTER TABLE messages ADD COLUMN quotes_indexed INTEGER NOT NULL DEFAULT 0;
CREATE INDEX messages_quotes_waiting ON messages (id) WHERE quotes_indexed = 0;
""",
    ),
]
ATTACHMENTS_FROM_PARTS = (
    "UPDATE messages SET has_attachments = EXISTS (SELECT 1 FROM message_parts p WHERE p.message = ?"
    " AND p.kind IN ('attachment', 'calendar', 'risky')) WHERE id = ?"
)
THREAD_COLUMNS = {"inbox": "in_inbox", "sent": "in_sent", "drafts": "in_drafts", "trash": "in_trash", "archive": "in_archive", "other": "in_other", "junk": "in_junk"}  # fmt: skip
# Which of an email's folders speaks for it, when something needs just one.
ROLE_RANK = {
    role: index
    for index, role in enumerate(
        ("inbox", "sent", "drafts", "other", "archive", "all", "junk", "trash")
    )
}
# Mail only in these stays in its own folder: no agent, search or Documents sees it.
SET_APART = ("junk", "trash")
# A folder's side comes from its home; every folder in Kept from the AI has ai_reads = 0.
KEPT_FOLDERS = (
    "(SELECT name FROM mail_categories WHERE ai_reads = 0 UNION SELECT 'Automated'"
    " UNION SELECT 'Calendar')"
)


def hidden_from_ai(column: str = "category") -> str:
    """A conversation the AI never sees: its folder is in Kept from the AI, and no person replying
    there named the person. The one test, for the agent, learning and matters alike. Never NULL,
    so NOT works on mail with none."""
    table = column.rpartition(".")[0]
    named = f"{table}.named" if table else "named"
    return f"(COALESCE({column}, '') IN {KEPT_FOLDERS} AND {named} IS NULL)"


def _shows(option: str) -> str:
    """Whether Priority is set to bring this in; the setting's default until it's changed."""
    default = json.dumps(list(PRIORITY_SHOWS_DEFAULT))
    return (
        f"'{option}' IN (SELECT value FROM json_each(COALESCE("
        f"(SELECT value FROM settings WHERE key = 'priority_shows'), '{default}')))"
    )


def _closed_matter(thread: str) -> str:
    """In a matter with nothing left open: nothing waiting on anyone, nothing important still
    to read, no task kept. The same test the matter's own state uses."""
    return (
        f"EXISTS (SELECT 1 FROM matter_threads mt WHERE mt.thread = {thread}.id AND NOT EXISTS"
        " (SELECT 1 FROM matter_threads o JOIN threads x ON x.id = o.thread WHERE o.matter = mt.matter"
        " AND (x.status IN ('waiting_on_you', 'waiting_on_others')"
        " OR (x.importance = 'high' AND x.status IN ('none', 'fyi'))))"
        " AND NOT EXISTS (SELECT 1 FROM tasks k WHERE k.status NOT IN ('done', 'stopped') AND k.proposed = 0"
        " AND (k.matter = mt.matter OR k.thread IN"
        " (SELECT thread FROM matter_threads WHERE matter = mt.matter))))"
    )


def priority_filter(thread: str) -> str:
    """What Priority shows, as the person chose: open matters' mail waiting on them or on
    others, what's important, folders set to show here, mail in no folder. Mail kept from the
    AI comes only by its folder, never by what the AI judged before it was kept."""
    t = thread
    in_folder = (
        f"({t}.category IN (SELECT name FROM mail_categories WHERE in_priority = 1 AND proposed = 0)"
        f" OR EXISTS (SELECT 1 FROM json_each({t}.extra_categories) e WHERE e.value IN"
        " (SELECT name FROM mail_categories WHERE in_priority = 1 AND proposed = 0)))"
    )
    judged = (
        f"(({_shows('waiting_on_you')} AND ({t}.status = 'waiting_on_you'"
        " OR {t}.id IN (SELECT thread FROM tasks WHERE status NOT IN ('done', 'stopped') AND proposed = 0 AND thread IS NOT NULL)))"
        f" OR ({_shows('waiting_on_others')} AND {t}.status = 'waiting_on_others')"
        f" OR ({_shows('important')} AND {t}.importance = 'high'))"
    ).replace("{t}", t)
    return (
        f"({t}.in_inbox = 1 AND NOT {_closed_matter(t)} AND ("
        f"({_shows('folders')} AND {in_folder})"
        f" OR (NOT COALESCE({t}.category, '') IN {KEPT_FOLDERS} AND ({judged} OR {t}.ai_priority = 1"
        f" OR ({_shows('unfiled')} AND {t}.category IS NULL AND {t}.extra_categories = '[]')))))"
    )


FOLDER_FILTERS = {
    **{name: f"{column} = 1" for name, column in THREAD_COLUMNS.items()},
    # What came in, wherever it's been filed since.
    "all": "(in_inbox = 1 OR in_archive = 1)",
    "starred": "(flagged = 1 AND (in_inbox = 1 OR in_archive = 1 OR in_sent = 1 OR in_drafts = 1 OR in_other = 1))",
    # What the AI judged important; a folder that keeps mail from the AI keeps its judgement too.
    "important": (
        f"(in_inbox = 1 AND NOT COALESCE(category, '') IN {KEPT_FOLDERS}"
        " AND (importance = 'high' OR status = 'waiting_on_you'))"
    ),
    # The two homes: what the AI reads, and what's kept from it, each without what's archived.
    "reads": f"(in_inbox = 1 AND (category IS NULL OR category NOT IN {KEPT_FOLDERS}))",
    "kept": f"(in_inbox = 1 AND category IN {KEPT_FOLDERS})",
    "priority": priority_filter("threads"),
}
SUBJECT_WINDOW_DAYS = 30
MOST_PARTICIPANTS_LISTED = 20
# How many of the newest matches get ranked, and how many of those can become results.
SEARCH_RANKED = 5000
SEARCH_CANDIDATES = 2000
# How many conversations get weighed against each other before the first page is cut.
SEARCH_POOL = 200
# A match in the subject says far more than one in a long newsletter's body.
COLUMN_WEIGHTS = "10.0, 5.0, 1.0, 3.0, 0.5"
SHORT_WORD = 3
# Words nobody means to search for, unless they're all that was typed.
STOP_WORDS = frozenset(
    [
        "a",
        "about",
        "all",
        "am",
        "an",
        "and",
        "any",
        "are",
        "as",
        "asked",
        "at",
        "be",
        "been",
        "but",
        "by",
        "can",
        "did",
        "do",
        "does",
        "for",
        "from",
        "get",
        "got",
        "had",
        "has",
        "have",
        "he",
        "her",
        "him",
        "his",
        "how",
        "i",
        "if",
        "in",
        "into",
        "is",
        "it",
        "its",
        "me",
        "my",
        "no",
        "not",
        "of",
        "on",
        "or",
        "our",
        "she",
        "should",
        "so",
        "some",
        "than",
        "that",
        "the",
        "their",
        "them",
        "there",
        "these",
        "they",
        "this",
        "to",
        "us",
        "was",
        "we",
        "were",
        "what",
        "when",
        "where",
        "which",
        "who",
        "why",
        "will",
        "with",
        "would",
        "you",
        "your",
    ]
)
# How many tags a folder's Tags list offers at most.
SUBJECT_TAGS_SHOWN = 200
OPERATOR = re.compile(
    r"(?<!\S)(from|to|subject|has|is|in|before|after|category|tag):(\"[^\"]*\"|\S+)",
    re.IGNORECASE,
)
PHRASE = re.compile(r"\"([^\"]+)\"")
SERVER_ROLES = frozenset({"inbox", "sent", "drafts", "archive", "trash", "junk"})
# The same word mistyped is rarely this different from the real one.
TYPO_LIKENESS = 0.8
# Mail most people don't go looking for, and what they've taken part in, which they do.
LESS_LIKELY_CATEGORIES = frozenset({"Promotions", "Social", "Forums", "Automated"})
OWN_WEIGHT = 1.5
HIGH_WEIGHT = 1.3
LOW_WEIGHT = 0.6
MEANING_WEIGHT = 0.6
SOME_WORDS_WEIGHT = 0.4
# The usual constant for reciprocal rank fusion: it keeps one list's top result from dominating.
FUSION_K = 60
EXCERPT_WORDS = 24
REPLY_PREFIX = re.compile(
    r"^\s*(re|fw|fwd|aw|sv|antw|tr|rv|ref|답장|회신|전달)\s*(\[\d+\])?\s*[:：]", re.I
)


@dataclass(frozen=True)
class Stored:
    message: int
    thread: int
    rule: str | None
    skip_agent: bool
    notify: bool
    is_new_thread: bool
    # Who sent it, so a notification about it can be muted (NT-6).
    sender: str = ""
    # Filed by its headers alone, and what it says could matter to the person.


def _participants(parsed: ParsedMessage) -> set[str]:
    return {address for address in [parsed.from_addr, *parsed.to, *parsed.cc] if address}


def _merge(tx: sqlite3.Connection, keep: int, others: set[int]) -> None:
    for other in others - {keep}:
        tx.execute("UPDATE messages SET thread_id = ? WHERE thread_id = ?", (keep, other))
        tx.execute("DELETE FROM threads WHERE id = ?", (other,))


def _open_resend(
    tx: sqlite3.Connection, account: str, parsed: ParsedMessage, norm: str
) -> int | None:
    """The same sender sending the same subject again, like "Reminder: X" after "X", while the
    first is still open. It's the same thing, so it joins instead of becoming a second
    conversation with a second task. A closed one doesn't take it: next month's timesheet is new."""
    if not norm or not parsed.from_addr:
        return None
    since = (datetime.fromisoformat(parsed.date) - timedelta(days=SUBJECT_WINDOW_DAYS)).isoformat()
    for row in tx.execute(
        "SELECT t.id, t.subject_norm FROM threads t WHERE t.account = ? AND t.in_trash = 0"
        " AND t.status IN ('waiting_on_you', 'waiting_on_others') AND t.last_date >= ?"
        " AND EXISTS (SELECT 1 FROM messages m WHERE m.thread_id = t.id AND LOWER(m.from_addr) = ?)"
        " ORDER BY t.last_date DESC LIMIT 20",
        (account, since, parsed.from_addr.lower()),
    ):
        if row[1] == norm or textmatch.same(row[1], norm):
            return int(row[0])
    return None


def _assign_thread(tx: sqlite3.Connection, account: str, parsed: ParsedMessage) -> tuple[int, bool]:
    """References, then Outlook's Thread-Index, then subject and people, then a resend of
    something still open."""
    ids = list(
        {
            parsed.message_id,
            *parsed.references,
            *([parsed.in_reply_to] if parsed.in_reply_to else []),
        }
    )
    marks = ",".join("?" * len(ids))
    found = {
        row[0]
        for row in tx.execute(
            f"SELECT DISTINCT thread_id FROM messages WHERE account = ? AND message_id IN ({marks})",  # noqa: S608
            (account, *ids),
        )
    }
    # Children that arrived first: backfill and PST import can bring mail in any order.
    found |= {
        row[0]
        for row in tx.execute(
            "SELECT DISTINCT m.thread_id FROM message_refs r JOIN messages m ON m.id = r.message"
            " WHERE r.ref = ? AND m.account = ?",
            (parsed.message_id, account),
        )
    }
    if found:
        keep = min(found)
        _merge(tx, keep, found)
        return keep, False
    if parsed.thread_index_root:
        row = tx.execute(
            "SELECT id FROM threads WHERE account = ? AND root_index = ?",
            (account, parsed.thread_index_root),
        ).fetchone()
        if row:
            return row[0], False
    norm = normalize_subject(parsed.subject)
    if norm and REPLY_PREFIX.match(parsed.subject):
        since = (
            datetime.fromisoformat(parsed.date) - timedelta(days=SUBJECT_WINDOW_DAYS)
        ).isoformat()
        people = _participants(parsed)
        for row in tx.execute(
            "SELECT id, participants FROM threads WHERE account = ? AND subject_norm = ?"
            " AND last_date >= ? ORDER BY last_date DESC LIMIT 5",
            (account, norm, since),
        ):
            if people & set(json.loads(row[1])):
                return row[0], False
    resent = _open_resend(tx, account, parsed, norm)
    if resent:
        return resent, False
    cursor = tx.execute(
        "INSERT INTO threads (account, subject, subject_norm, root_index, last_date)"
        " VALUES (?, ?, ?, ?, ?)",
        (account, parsed.subject, norm, parsed.thread_index_root, parsed.date),
    )
    return int(cursor.lastrowid or 0), True


def refresh_thread(tx: sqlite3.Connection, thread: int) -> None:
    """Recounts a thread from its messages. The same mail in two folders counts once."""
    rows = tx.execute(
        "SELECT message_id, folder_role, read, flagged, date, snippet, subject, from_addr, to_json,"
        " cc_json, has_attachments, rule FROM messages WHERE thread_id = ? ORDER BY date, id",
        (thread,),
    ).fetchall()
    if not rows:
        tx.execute("DELETE FROM threads WHERE id = ?", (thread,))
        return
    seen: dict[str, bool] = {}
    roles = set()
    for place in tx.execute(
        "SELECT l.role,m.local_role FROM message_locations l JOIN messages m ON m.id=l.message WHERE m.thread_id=?",
        (thread,),
    ):
        if place["local_role"] and place["role"] in {"inbox", "archive", "trash", "all"}:
            roles.add(place["local_role"])
        else:
            roles.add(place["role"])
    # On Gmail, what's filed nowhere but All Mail is what the person archived.
    if "all" in roles and not roles & {"inbox", "sent", "drafts"}:
        roles.add("archive")
    people: list[str] = []
    for row in rows:
        seen[row["message_id"]] = seen.get(row["message_id"], True) and bool(row["read"])
        for address in [row["from_addr"], *json.loads(row["to_json"]), *json.loads(row["cc_json"])]:
            if address and address not in people:
                people.append(address)
    latest = rows[-1]
    columns = {column: int(role in roles) for role, column in THREAD_COLUMNS.items()}
    assignments = ", ".join(f"{column} = ?" for column in columns)
    tx.execute(
        f"UPDATE threads SET last_date = ?, snippet = ?, message_count = ?, unread_count = ?,"  # noqa: S608
        f" flagged = ?, has_attachments = ?, participants = ?, latest_rule = ?, {assignments} WHERE id = ?",
        (
            latest["date"],
            latest["snippet"],
            len(seen),
            sum(1 for read in seen.values() if not read),
            int(any(row["flagged"] for row in rows)),
            int(any(row["has_attachments"] for row in rows)),
            json.dumps(people),
            latest["rule"],
            *columns.values(),
            thread,
        ),
    )


def store_message(
    tx: sqlite3.Connection,
    *,
    account: str,
    folder: str,
    role: str,
    uid: int,
    raw: bytes,
    read: bool,
    flagged: bool,
    parsed: ParsedMessage,
    decision: Decision,
    config: MailConfig,
) -> Stored | None:
    """None if this email is already stored, in which case it just gains this folder."""
    match = decision.match
    if tx.execute(
        "SELECT 1 FROM message_locations WHERE account = ? AND folder = ? AND uid = ?",
        (account, folder, uid),
    ).fetchone():
        return None
    held = find_message(tx, account, parsed.message_id)
    if held is not None:
        add_location(tx, held, account, folder, role, uid)
        return None
    thread, is_new = _assign_thread(tx, account, parsed)
    kinds: list[tuple[Part, str]] = []
    for part in parsed.parts:
        seen = 0
        if part.content_type.startswith("image/"):
            tx.execute(
                "INSERT INTO image_hashes (sha256, seen) VALUES (?, 1)"
                " ON CONFLICT (sha256) DO UPDATE SET seen = seen + 1",
                (part.sha256,),
            )
            seen = tx.execute(
                "SELECT seen FROM image_hashes WHERE sha256 = ?", (part.sha256,)
            ).fetchone()[0]
        kinds.append((part, classify(part, seen, config, parsed.html)))
        # Seen often enough to be a logo, so copies filed before this one were too.
        if seen == config.signature_repeat_count:
            _mark_repeats_as_logos(tx, part.sha256)
    has_attachments = any(kind in {"attachment", "calendar", "risky"} for _, kind in kinds)
    is_read = read or bool(match and match.actions.mark_read)
    cursor = tx.execute(
        "INSERT INTO messages (account, folder, folder_role, uid, message_id, thread_id, subject,"
        " from_name, from_addr, to_json, cc_json, date, snippet, own_text, clean_text, text, html,"
        " read, flagged, encrypted, signed, rule, why, has_attachments, named)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            account, folder, role, uid, parsed.message_id, thread, parsed.subject, parsed.from_name,
            parsed.from_addr, json.dumps(parsed.to), json.dumps(parsed.cc), parsed.date, parsed.snippet,
            parsed.own, parsed.clean, parsed.text, parsed.html, int(is_read), int(flagged),
            parsed.encrypted, int(parsed.signed), match.name if match else None,
            match.why if match else None, int(has_attachments), named_by(parsed, decision.named),
        ),
    )  # fmt: skip
    message = int(cursor.lastrowid or 0)
    tx.execute(
        "INSERT INTO message_locations (message, account, folder, role, uid) VALUES (?, ?, ?, ?, ?)",
        (message, account, folder, role, uid),
    )
    tx.execute(
        "INSERT INTO message_raw (message, data) VALUES (?, ?)", (message, zlib.compress(raw))
    )
    for ref in {*parsed.references, *([parsed.in_reply_to] if parsed.in_reply_to else [])}:
        tx.execute("INSERT INTO message_refs (ref, message) VALUES (?, ?)", (ref, message))
    for part, kind in kinds:
        tx.execute(
            "INSERT INTO message_parts (message, part_index, filename, content_type, size, content_id,"
            " disposition, sha256, kind) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (message, part.index, part.filename, part.content_type, part.size, part.content_id, part.disposition, part.sha256, kind),
        )  # fmt: skip
    # The message's own new text, so a search finds the email that said it, not every quote of it.
    tx.execute(
        "INSERT INTO mail_search (rowid, subject, sender, body, attachments) VALUES (?, ?, ?, ?, ?)",
        (message, parsed.subject, f"{parsed.from_name} {parsed.from_addr}", parsed.own, ""),
    )
    _index_quotes(tx, message, thread, parsed.text)
    if (
        match
        and match.actions.category
        and not tx.execute(
            "SELECT 1 FROM messages WHERE thread_id = ? AND (date > ? OR (date = ? AND id > ?))",
            (thread, parsed.date, parsed.date, message),
        ).fetchone()
    ):
        tx.execute(
            "UPDATE threads SET category = ?, category_source = 'rule', why = ?"
            " WHERE id = ? AND COALESCE(category_source, '') != 'user'",
            (match.actions.category, match.why, thread),
        )
        if match.extra_categories:
            row = tx.execute(
                "SELECT extra_categories, category, category_source FROM threads WHERE id = ?",
                (thread,),
            ).fetchone()
            if row and row["category_source"] != "user":
                extras = list(
                    dict.fromkeys([*json.loads(row["extra_categories"]), *match.extra_categories])
                )
                tx.execute(
                    "UPDATE threads SET extra_categories = ? WHERE id = ?",
                    (json.dumps([n for n in extras if n != row["category"]]), thread),
                )
    if decision.named:
        tx.execute(
            "UPDATE threads SET named = ? WHERE id = ?", (named_by(parsed, decision.named), thread)
        )
    refresh_thread(tx, thread)
    return Stored(
        message=message,
        thread=thread,
        rule=match.name if match else None,
        skip_agent=not decision.reaches_ai,
        notify=bool(match and match.actions.notify),
        is_new_thread=is_new,
        sender=parsed.from_addr or "",
    )


def quoted_mail(db: Database, thread: int) -> dict[int, str]:
    """By email, the quoted mail that's nowhere else in the conversation, without its footers."""
    rows = db.fetch_all(
        "SELECT id, text FROM messages WHERE thread_id = ? AND encrypted IS NULL ORDER BY date, id",
        (thread,),
    )
    return quotes.kept(((row["id"], row["text"]) for row in rows), footers=False)


def _index_quotes(tx: sqlite3.Connection, message: int, thread: int, text: str) -> None:
    """Lets a search find what this email quotes and no email stored before it has.
    shortcut: not done again when an email leaves; redo the conversation if one is ever missed."""
    if quotes.kept([(message, text)]):
        others = tx.execute(
            "SELECT m.own_text, s.quoted FROM messages m JOIN mail_search s ON s.rowid = m.id"
            " WHERE m.thread_id = ? AND m.id != ?",
            (thread, message),
        ).fetchall()
        found = quotes.kept([(message, text)], [part or "" for row in others for part in row])
        if found:
            tx.execute(
                "UPDATE mail_search SET quoted = ? WHERE rowid = ?", (found[message], message)
            )
    tx.execute("UPDATE messages SET quotes_indexed = 1 WHERE id = ?", (message,))


def index_quotes(db: Database, most: int) -> bool:
    """The same for mail stored before search looked in quotes, some at a time. False when done."""
    with db.transaction() as tx:
        rows = tx.execute(
            "SELECT id, thread_id, text FROM messages WHERE quotes_indexed = 0 ORDER BY id LIMIT ?",
            (most,),
        ).fetchall()
        for row in rows:
            _index_quotes(tx, row["id"], row["thread_id"], row["text"] or "")
    return bool(rows)


def _mark_repeats_as_logos(tx: sqlite3.Connection, sha256: str) -> None:
    rows = tx.execute(
        "SELECT DISTINCT message FROM message_parts WHERE sha256 = ? AND kind IN ('inline', 'attachment')",
        (sha256,),
    ).fetchall()
    tx.execute(
        "UPDATE message_parts SET kind = 'signature' WHERE sha256 = ? AND kind IN ('inline', 'attachment')",
        (sha256,),
    )
    for row in rows:
        tx.execute(ATTACHMENTS_FROM_PARTS, (row["message"], row["message"]))
        thread = tx.execute(
            "SELECT thread_id FROM messages WHERE id = ?", (row["message"],)
        ).fetchone()
        if thread:
            refresh_thread(tx, thread[0])


def find_message(tx: sqlite3.Connection, account: str, message_id: str) -> int | None:
    row = tx.execute(
        "SELECT id FROM messages WHERE account = ? AND message_id = ? ORDER BY id LIMIT 1",
        (account, message_id),
    ).fetchone()
    return int(row[0]) if row else None


def _settle_primary(tx: sqlite3.Connection, message: int) -> None:
    """Keeps the columns on messages pointing at the folder that best speaks for this email."""
    rows = tx.execute(
        "SELECT folder, role, uid FROM message_locations WHERE message = ?", (message,)
    ).fetchall()
    if not rows:
        return
    local = tx.execute("SELECT local_role FROM messages WHERE id=?", (message,)).fetchone()
    preferred = [
        row
        for row in rows
        if local and local["local_role"] and row["folder"] == f"local:{local['local_role']}"
    ]
    best = (
        preferred[0]
        if preferred
        else min(rows, key=lambda row: ROLE_RANK.get(row["role"], ROLE_RANK["other"]))
    )
    tx.execute(
        "UPDATE messages SET folder = ?, folder_role = ?, uid = ? WHERE id = ?",
        (best["folder"], best["role"], best["uid"], message),
    )


def add_location(
    tx: sqlite3.Connection, message: int, account: str, folder: str, role: str, uid: int
) -> None:
    tx.execute(
        "INSERT OR IGNORE INTO message_locations (message, account, folder, role, uid)"
        " VALUES (?, ?, ?, ?, ?)",
        (message, account, folder, role, uid),
    )
    _settle_primary(tx, message)
    row = tx.execute("SELECT thread_id FROM messages WHERE id = ?", (message,)).fetchone()
    if row:
        refresh_thread(tx, row[0])


def remove_location(tx: sqlite3.Connection, account: str, folder: str, uid: int) -> None:
    """Gone from one folder. The email itself goes only when this was its last."""
    row = tx.execute(
        "SELECT message FROM message_locations WHERE account = ? AND folder = ? AND uid = ?",
        (account, folder, uid),
    ).fetchone()
    if row is None:
        return
    message = row[0]
    tx.execute(
        "DELETE FROM message_locations WHERE account = ? AND folder = ? AND uid = ?",
        (account, folder, uid),
    )
    if tx.execute("SELECT 1 FROM message_locations WHERE message = ?", (message,)).fetchone():
        _settle_primary(tx, message)
        thread = tx.execute("SELECT thread_id FROM messages WHERE id = ?", (message,)).fetchone()
        if thread:
            refresh_thread(tx, thread[0])
        return
    remove_message(tx, message)


def locations_of(db_or_tx: Database | sqlite3.Connection, message: int) -> list[sqlite3.Row]:
    sql = "SELECT folder, role, uid FROM message_locations WHERE message = ?"
    if isinstance(db_or_tx, Database):
        return db_or_tx.fetch_all(sql, (message,))
    return db_or_tx.execute(sql, (message,)).fetchall()


def remove_message(tx: sqlite3.Connection, message: int) -> None:
    row = tx.execute("SELECT thread_id FROM messages WHERE id = ?", (message,)).fetchone()
    if row is None:
        return
    for statement in (
        "DELETE FROM message_locations WHERE message = ?",
        "DELETE FROM messages WHERE id = ?",
        "DELETE FROM message_raw WHERE message = ?",
        "DELETE FROM message_refs WHERE message = ?",
        "DELETE FROM message_parts WHERE message = ?",
        "DELETE FROM mail_search WHERE rowid = ?",
    ):
        tx.execute(statement, (message,))
    refresh_thread(tx, row[0])


def named_by(parsed: ParsedMessage, words: str | None) -> str | None:
    """Who named the person and the words they used: "Rahul Menon: @Mahesh please check"."""
    if not words:
        return None
    return f"{parsed.from_name or parsed.from_addr}: {words}"


# Who a row is from, by name where the mail gives one: the last message's sender.
SENDER_NAME = (
    "(SELECT COALESCE(NULLIF(m.from_name, ''), m.from_addr) FROM messages m"
    " WHERE m.thread_id = threads.id ORDER BY m.date DESC LIMIT 1) AS sender_name"
)
ONE_THREAD = f"SELECT *, {SENDER_NAME} FROM threads WHERE id = ?"  # noqa: S608


def row_of(row: sqlite3.Row) -> ThreadRow:
    return ThreadRow(
        id=row["id"],
        subject=row["subject"],
        # A list only names a few, and a broadcast can have thousands.
        participants=json.loads(row["participants"])[:MOST_PARTICIPANTS_LISTED],
        last_date=row["last_date"],
        snippet=row["snippet"],
        message_count=row["message_count"],
        unread_count=row["unread_count"],
        flagged=bool(row["flagged"]),
        has_attachments=bool(row["has_attachments"]),
        category=row["category"],
        category_source=row["category_source"],
        extra_categories=json.loads(row["extra_categories"]),
        why=row["why"],
        status=row["status"],
        importance=row["importance"],
        named=row["named"] if "named" in row.keys() else None,  # noqa: SIM118
        sender_name=row["sender_name"] if "sender_name" in row.keys() else None,  # noqa: SIM118
        reply_owed=row["status"] == "waiting_on_you"
        and "next_action" in row.keys()  # noqa: SIM118
        and row["next_action"] == "reply",
    )


# A folder holds its own mail and everything in the folders under it. Older conversations can
# still be in more than one folder; new ones are filed in exactly one.
IN_CATEGORY = folders.in_tree()
IN_LOCATION = (
    "id IN (SELECT m.thread_id FROM message_locations l JOIN messages m ON m.id = l.message"
    " WHERE l.account = ? AND l.folder = ?)"
)


def list_threads(
    db: Database,
    account: str,
    folder: str,
    category: str | None,
    before: str | None,
    limit: int,
    location: str | None = None,
    offset: int = 0,
) -> ThreadList:
    # A folder on the server is asked for by name, and the rest go by what kind of folder it is.
    where = ["account = ?", IN_LOCATION if location else FOLDER_FILTERS[folder]]
    params: list[object] = [account, account, location] if location else [account]
    if category:
        where.append(IN_CATEGORY)
        params += [category, category]
    total = db.fetch_all(
        f"SELECT COUNT(*) AS n FROM threads WHERE {' AND '.join(where)}",  # noqa: S608
        params,
    )[0]["n"]
    if before:
        date, _, identifier = before.rpartition("|")
        where.append("(last_date, id) < (?, ?)")
        params += [date, int(identifier)]
    rows = db.fetch_all(
        f"SELECT *, {SENDER_NAME} FROM threads WHERE {' AND '.join(where)}"  # noqa: S608
        " ORDER BY last_date DESC, id DESC LIMIT ? OFFSET ?",
        (*params, limit + 1, offset),
    )
    page = rows[:limit]
    categories = db.fetch_all(
        f"SELECT DISTINCT category FROM threads WHERE account = ? AND {FOLDER_FILTERS[folder]}"  # noqa: S608
        " AND category IS NOT NULL ORDER BY category",
        (account,),
    )
    return ThreadList(
        threads=[row_of(row) for row in page],
        next_before=f"{page[-1]['last_date']}|{page[-1]['id']}" if len(rows) > limit else None,
        categories=[row["category"] for row in categories],
        total=total,
    )


def unread_counts(db: Database, account: str) -> dict[str, int]:
    """Unread conversations for each folder, in one pass over the unread ones (it was one pass
    per folder: 13 on every sidebar refresh)."""
    names = list(FOLDER_FILTERS)
    columns = ", ".join(
        f"COALESCE(SUM(CASE WHEN {FOLDER_FILTERS[name]} THEN 1 ELSE 0 END), 0) AS c{index}"
        for index, name in enumerate(names)
    )
    row = db.fetch_all(
        f"SELECT {columns} FROM threads WHERE account = ? AND unread_count > 0",  # noqa: S608
        (account,),
    )[0]
    return {name: int(row[f"c{index}"]) for index, name in enumerate(names)}


def raw_of(db: Database, message: int) -> bytes | None:
    rows = db.fetch_all("SELECT data FROM message_raw WHERE message = ?", (message,))
    return zlib.decompress(rows[0]["data"]) if rows else None


def _safe_html(db: Database, row: sqlite3.Row) -> str | None:
    if not row["html"]:
        return None
    # Pictures can be linked by Content-ID or by file name, and can come without an image type.
    parts = db.fetch_all(
        "SELECT * FROM message_parts WHERE message = ? AND (content_id IS NOT NULL"
        " OR content_type LIKE 'image/%' OR content_type = 'application/octet-stream')"
        " ORDER BY part_index LIMIT ?",
        (row["id"], INLINE_PARTS_READ),
    )
    inline: list[tuple[Part, bytes]] = []
    raw = raw_of(db, row["id"]) if parts else None
    for part in parts:
        if raw is None or part["kind"] == "risky":
            continue
        found = part_bytes(raw, part["part_index"])
        if found:
            inline.append(
                (
                    Part(part["part_index"], part["filename"], part["content_type"], part["size"], part["content_id"], part["disposition"], part["sha256"]),
                    found[0],
                )
            )  # fmt: skip
    missing: list[str] = []
    shown = sanitize(row["html"], inline, missing)
    if missing:
        # Why, never what: the reasons say nothing about the mail itself.
        log.info(
            "mail_images_missing",
            message=row["id"],
            stored=raw is not None,
            parts=len(parts),
            reasons=dict(Counter(missing)),
        )
    return shown


def show_images(db: Database, sender: str, default: str) -> bool:
    """The person's choice for this sender, or else their general setting."""
    rows = db.fetch_all("SELECT allow FROM mail_image_senders WHERE address = ?", (sender.lower(),))
    return bool(rows[0]["allow"]) if rows else default != "block"


def thread_view(db: Database, thread: int, remote_images: str = "load") -> ThreadView | None:
    rows = db.fetch_all(ONE_THREAD, (thread,))
    if not rows:
        return None
    messages = db.fetch_all(
        "SELECT * FROM messages WHERE thread_id = ? ORDER BY date, id", (thread,)
    )
    # The same mail can sit in two folders. Show one, preferring the inbox copy.
    best: dict[str, sqlite3.Row] = {}
    for message in messages:
        current = best.get(message["message_id"])
        if current is None or (
            message["folder_role"] == "inbox" and current["folder_role"] != "inbox"
        ):
            best[message["message_id"]] = message
    ordered = sorted(best.values(), key=lambda m: (m["date"], m["id"]))
    views: list[MessageView] = []
    previous: set[str] | None = None
    for message in ordered:
        to, cc = json.loads(message["to_json"]), json.loads(message["cc_json"])
        people = {message["from_addr"], *to, *cc}
        parts = db.fetch_all("SELECT * FROM message_parts WHERE message = ?", (message["id"],))
        views.append(
            MessageView(
                show_images=show_images(db, message["from_addr"], remote_images),
                folders=[
                    MailFolderRef(name=row["folder"], role=row["role"])
                    for row in locations_of(db, message["id"])
                    if not message["local_role"] or row["role"] not in {"inbox", "archive", "trash", "all"} or row["folder"] == f"local:{message['local_role']}"
                ],
                id=message["id"],
                subject=message["subject"],
                from_name=message["from_name"],
                from_addr=message["from_addr"],
                to=to,
                cc=cc,
                date=message["date"],
                own_text=message["own_text"],
                text=message["text"],
                html=_safe_html(db, message),
                read=bool(message["read"]),
                flagged=bool(message["flagged"]),
                folder=message["folder_role"] if message["folder_role"] in THREAD_COLUMNS else "other",
                encrypted=message["encrypted"],
                signed=bool(message["signed"]),
                why=message["why"],
                added=sorted(people - previous) if previous is not None else [],
                dropped=sorted(previous - people) if previous is not None else [],
                attachments=[
                    AttachmentView(index=p["part_index"], filename=p["filename"], content_type=p["content_type"], size=p["size"], kind=p["kind"])
                    for p in parts
                ],
                hidden_attachments=sum(1 for p in parts if p["kind"] == "signature"),
            )
        )  # fmt: skip
        previous = people
    return ThreadView(thread=row_of(rows[0]), messages=views)


def _search_words(text: str) -> list[str]:
    return [_folded(word) for word in re.findall(r"\w+", text, flags=re.UNICODE)]


def _whole_date(value: str) -> str | None:
    """2025, 2025-03 or 2025-03-14. Anything else isn't a date, so it isn't a filter."""
    found = re.fullmatch(r"(\d{4})(?:-(\d{2}))?(?:-(\d{2}))?", value)
    if not found:
        return None
    return f"{found[1]}-{found[2] or '01'}-{found[3] or '01'}"


def with_operators(query: SearchMail) -> SearchMail:
    """from:priya has:attachment after:2025 and the rest, so typing them works everywhere."""
    changes: dict[str, object] = {}
    tags: list[str] = []

    def apply(found: re.Match[str]) -> str:
        name, value = found[1].lower(), found[2].strip('"')
        lowered = value.lower()
        if name == "from":
            changes["sender"] = value
        elif name == "to":
            changes["recipient"] = value
        elif name == "subject":
            changes["subject"] = value
        elif name == "category":
            changes["category"] = value
        elif name == "tag" and value:
            # Several tag: words mean any of them, as ticking several tags does.
            tags.append(value)
        elif name == "has" and lowered in {"attachment", "attachments"}:
            changes["has_attachment"] = True
        elif name == "is" and lowered in {"unread", "read"}:
            changes["unread"] = lowered == "unread"
        elif name == "is" and lowered in {"starred", "unstarred"}:
            changes["starred"] = lowered == "starred"
        elif name == "in" and lowered in SERVER_ROLES:
            changes["folder"] = lowered
        elif name in {"before", "after"} and _whole_date(value):
            changes["date_to" if name == "before" else "date_from"] = _whole_date(value)
        else:
            return found[0]
        return " "

    text = " ".join(OPERATOR.sub(apply, query.query).split())
    if tags:
        changes["tags"] = [*(query.tags or []), *tags]
    return query.model_copy(update={**changes, "query": text})


@functools.lru_cache(maxsize=32)
def _tag_set(wanted: str) -> frozenset[str]:
    # The same list comes once per row: read it once.
    return frozenset(json.loads(wanted))


def _has_tag(subject: str | None, wanted: str) -> bool:
    """Whether a subject carries any of the tags (a JSON list, folded), read as tags_of reads them."""
    folded = _tag_set(wanted)
    return any(tag.casefold() in folded for tag in tags_of(subject or ""))


def _with_tags(db: Database) -> None:
    db.add_function("subject_has_tag", 2, _has_tag)


def subject_tags(db: Database, account: str, query: GetSubjectTags) -> SubjectTags:
    """The [tags] in one folder's subjects, most conversations first, each once whatever its case."""
    conditions, params = _filters(
        account, SearchMail(folder=query.folder, location=query.location, category=query.category)
    )
    rows = db.fetch_all(
        "SELECT DISTINCT m.thread_id AS thread, m.subject AS subject FROM messages m"  # noqa: S608
        f" JOIN threads t ON t.id = m.thread_id WHERE {' AND '.join(conditions)}"
        " AND m.subject LIKE '%[%'",
        params,
    )
    threads: dict[str, set[int]] = {}
    shown: dict[str, Counter[str]] = {}
    for row in rows:
        for tag in tags_of(row["subject"]):
            key = tag.casefold()
            threads.setdefault(key, set()).add(row["thread"])
            shown.setdefault(key, Counter())[tag] += 1
    ranked = sorted(threads, key=lambda key: (-len(threads[key]), key))
    return SubjectTags(
        tags=[
            SubjectTag(tag=shown[key].most_common(1)[0][0], count=len(threads[key]))
            for key in ranked[:SUBJECT_TAGS_SHOWN]
        ]
    )


def plain_words(text: str) -> list[str]:
    """What a search is really about: "who asked me for a coding test" is about two things."""
    words = _search_words(PHRASE.sub(" ", text))
    kept = [word for word in words if word not in STOP_WORDS]
    return kept if kept or PHRASE.search(text) else words


def _terms(text: str, words: list[str]) -> list[str]:
    # A short word as a prefix matches nearly everything, so only longer ones stay open-ended.
    terms = [f'"{word}"*' if len(word) >= SHORT_WORD else f'"{word}"' for word in words]
    return [*(f'"{" ".join(_search_words(p))}"' for p in PHRASE.findall(text)), *terms]


def _corrected_word(db: Database, word: str) -> str | None:
    """The word it was probably meant to be, from words this mailbox really contains."""
    if len(word) < SHORT_WORD + 1 or word.isdigit():
        return None
    start = word[:2]
    rows = db.fetch_all(
        "SELECT term, doc FROM mail_search_vocab WHERE term >= ? AND term < ? AND doc > 1",
        (start, f"{start}\U0010ffff"),
    )
    terms = {row["term"]: row["doc"] for row in rows if abs(len(row["term"]) - len(word)) <= 2}
    if word in terms:
        return None
    close = difflib.get_close_matches(word, terms, n=3, cutoff=TYPO_LIKENESS)
    return max(close, key=lambda term: terms[term]) if close else None


def emails_with(db: Database, words: list[str], most: int) -> dict[str, int]:
    """How many emails have each word, leaving out words in none and in more than `most`. Read
    from the index's own counts, so it's quick in any mailbox."""
    marks = ",".join("?" * len(words))
    rows = db.fetch_all(
        f"SELECT term, doc FROM mail_search_vocab WHERE term IN ({marks}) AND doc <= ?",  # noqa: S608
        (*words, most),
    )
    found = {row["term"]: int(row["doc"]) for row in rows}
    return {word: found[word] for word in words if word in found}


def _weights(db: Database, threads: list[int]) -> dict[int, float]:
    """People look for what they took part in and what mattered, more than for promotions."""
    if not threads:
        return {}
    marks = ",".join("?" * len(threads))
    own = {
        row["thread_id"]
        for row in db.fetch_all(
            f"SELECT DISTINCT thread_id FROM messages WHERE folder_role = 'sent' AND thread_id IN ({marks})",  # noqa: S608
            threads,
        )
    }
    weights: dict[int, float] = {}
    for row in db.fetch_all(
        f"SELECT id, importance, category FROM threads WHERE id IN ({marks})",  # noqa: S608
        threads,
    ):
        weight = OWN_WEIGHT if row["id"] in own else 1.0
        if row["importance"] == "high":
            weight *= HIGH_WEIGHT
        if row["importance"] == "low" or row["category"] in LESS_LIKELY_CATEGORIES:
            weight *= LOW_WEIGHT
        weights[row["id"]] = weight
    return weights


def _fts_query(terms: list[str], query: SearchMail, *, any_word: bool = False) -> str:
    """Each word quoted, so punctuation in a search can't break it."""
    groups = [f"({' OR '.join(terms)})"] if any_word and terms else terms
    fields = [
        *(f'sender : "{word}"*' for word in _search_words(query.sender or "")),
        *(f'subject : "{word}"*' for word in _search_words(query.subject or "")),
    ]
    return " AND ".join([*groups, *fields])


def _ranked_matches(
    db: Database,
    match: str,
    conditions: list[str],
    params: list[object],
    *,
    by_relevance: bool,
    newest: bool = False,
) -> list[sqlite3.Row]:
    """Ranks only the newest matches. Ranking every match of a common word takes many seconds.

    A word in most of the mailbox has more matches than anyone reads, and its newest ones are
    the likeliest to matter. Narrowing the search reaches further back.
    """
    # Forcing this join order lets the index walk newest-first and stop early.
    source = (
        "mail_search CROSS JOIN messages m ON m.id = mail_search.rowid"
        " CROSS JOIN threads t ON t.id = m.thread_id"
    )
    where = ["mail_search MATCH ?", *conditions]
    values = [match, *params]
    if newest:
        # Sorted here, not after a limit: old mail can be downloaded after new.
        return db.fetch_all(
            f"SELECT m.id AS message, m.thread_id AS thread FROM {source}"  # noqa: S608
            f" WHERE {' AND '.join(where)} ORDER BY m.date DESC LIMIT ?",
            (*values, SEARCH_CANDIDATES),
        )
    if not by_relevance:
        # Only a person to look for, so there are no words to rank: newest first. Old mail can be
        # downloaded after new, so the order they came in isn't their date order.
        found = db.fetch_all(
            f"SELECT m.id AS message, m.thread_id AS thread, m.date AS date FROM {source}"  # noqa: S608
            f" WHERE {' AND '.join(where)} ORDER BY mail_search.rowid DESC LIMIT ?",
            (*values, SEARCH_CANDIDATES),
        )
        return sorted(found, key=lambda row: row["date"], reverse=True)
    floor = db.fetch_all(
        f"SELECT mail_search.rowid AS id FROM {source} WHERE {' AND '.join(where)}"  # noqa: S608
        " ORDER BY mail_search.rowid DESC LIMIT 1 OFFSET ?",
        (*values, SEARCH_RANKED - 1),
    )
    if floor:
        where.append("mail_search.rowid >= ?")
        values.append(floor[0]["id"])
    return db.fetch_all(
        f"SELECT m.id AS message, m.thread_id AS thread FROM {source}"  # noqa: S608
        f" WHERE {' AND '.join(where)} ORDER BY bm25(mail_search, {COLUMN_WEIGHTS}) LIMIT ?",
        (*values, SEARCH_CANDIDATES),
    )


def _folded(text: str) -> str:
    """The same folding the search index uses, so a match here is a match there."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()


def _first_match(text: str, words: list[str]) -> re.Match[str] | None:
    return next(
        (m for m in re.finditer(r"\w+", text) if _folded(m.group()).startswith(tuple(words))),
        None,
    )


def _excerpt(text: str, words: list[str]) -> str:
    """Some words around the first match."""
    found = _first_match(text, words)
    centre = found.start() if found else 0
    tokens = list(re.finditer(r"\S+", text))
    position = next((i for i, token in enumerate(tokens) if token.end() > centre), 0)
    first = max(0, position - EXCERPT_WORDS // 2)
    shown = tokens[first : first + EXCERPT_WORDS]
    body = " ".join(token.group() for token in shown)
    return f"{'…' if first else ''}{body}{'…' if first + EXCERPT_WORDS < len(tokens) else ''}"


@dataclass(frozen=True)
class Within:
    """The only mail a search may find, as a condition on messages m and threads t. Its answers
    must say nothing about other mail, so typing mistakes aren't corrected (the words come from the
    whole mailbox), and what's inside attachments is searched only when they may be seen. Quoted
    mail is searched only in a conversation that's `whole`: elsewhere it can be the mail left out."""

    sql: str
    params: tuple[object, ...]
    attachments: bool
    whole: str
    whole_params: tuple[object, ...]


def _excerpts(
    db: Database, words: list[str], messages: list[int], within: Within | None = None
) -> dict[int, tuple[str, bool]]:
    """Written here because FTS5's snippet() re-runs a prefix search for each row, taking seconds."""
    if not messages:
        return {}
    marks = ",".join("?" * len(messages))
    rows = db.fetch_all(
        "SELECT rowid AS id, body, attachments, quoted FROM mail_search"  # noqa: S608
        f" WHERE rowid IN ({marks})",
        messages,
    )
    files = {
        row["id"]: (row["attachments"] or "") if within is None or within.attachments else ""
        for row in rows
    }
    quoted = {row["id"]: row["quoted"] or "" for row in rows}
    if within is not None:
        whole = {
            row["id"]
            for row in db.fetch_all(
                "SELECT m.id FROM messages m JOIN threads t ON t.id = m.thread_id"  # noqa: S608
                f" WHERE m.id IN ({marks}) AND {within.whole}",
                (*messages, *within.whole_params),
            )
        }
        quoted = {message: text for message, text in quoted.items() if message in whole}

    def shown(row: sqlite3.Row) -> str:
        own, beside = row["body"] or "", quoted.get(row["id"], "")
        if beside and _first_match(own, words) is None and _first_match(beside, words):
            return beside
        return own or files[row["id"]]

    return {
        row["id"]: (
            _excerpt(shown(row), words),
            _first_match(files[row["id"]], words) is not None,
        )
        for row in rows
    }


def _filters(
    account: str, query: SearchMail, within: Within | None = None
) -> tuple[list[str], list[object]]:
    conditions = ["m.account = ?"]
    params: list[object] = [account]
    if query.date_from:
        conditions.append("m.date >= ?")
        params.append(query.date_from)
    if query.date_to:
        conditions.append("m.date <= ?")
        params.append(query.date_to)
    if query.category:
        conditions.append(folders.in_tree("t."))
        params += [query.category, query.category]
    if query.has_attachment is not None:
        conditions.append("m.has_attachments = ?")
        params.append(int(query.has_attachment))
    if query.folder:
        if query.folder == "priority":
            conditions.append(priority_filter("t"))
        elif query.folder in {"important", "starred", "all", "reads", "kept"}:
            conditions.append(FOLDER_FILTERS[query.folder])
        else:
            conditions.append(f"t.{THREAD_COLUMNS[query.folder]} = 1")
    elif within is None:
        conditions.append(f"m.folder_role NOT IN {SET_APART}")
    if query.location:
        conditions.append(
            "EXISTS (SELECT 1 FROM message_locations l WHERE l.message = m.id AND l.folder = ?)"
        )
        params.append(query.location)
    if query.recipient:
        conditions.append("(m.to_json LIKE ? OR m.cc_json LIKE ?)")
        params += [f"%{query.recipient}%", f"%{query.recipient}%"]
    if query.unread is not None:
        conditions.append("m.read = ?")
        params.append(int(not query.unread))
    if query.starred is not None:
        conditions.append("t.flagged = ?")
        params.append(int(query.starred))
    if query.tags:
        # The LIKE first, so only subjects with a [ reach the Python check.
        conditions.append("m.subject LIKE '%[%' AND subject_has_tag(m.subject, ?)")
        params.append(json.dumps(sorted({tag.casefold() for tag in query.tags})))
    return conditions, params


def search(
    db: Database,
    account: str,
    query: SearchMail,
    within: Within | None = None,
    *,
    newest: bool = False,
) -> SearchResults:
    """Best match first, or (`newest`) only what has every word, the newest matching email first."""
    query = with_operators(query)
    _with_tags(db)
    conditions, params = _filters(account, query, within)
    files = within is None or within.attachments
    if within is not None:
        conditions.append(within.sql)
        params += within.params

    def matching(terms: list[str], *, any_word: bool = False) -> str:
        made = _fts_query(terms, query, any_word=any_word)
        return made if files or not made else f"{{subject sender body quoted}} : ({made})"

    def ranked_matches(
        match: str, *, by_relevance: bool, newest: bool = False
    ) -> list[sqlite3.Row]:
        if within is None:
            return _ranked_matches(
                db, match, conditions, params, by_relevance=by_relevance, newest=newest
            )
        own = f"{{subject sender body{' attachments' if files else ''}}} : ({match})"
        return _ranked_matches(
            db,
            match,
            [
                *conditions,
                f"(({within.whole}) OR m.id IN"  # noqa: S608
                " (SELECT rowid FROM mail_search WHERE mail_search MATCH ?))",
            ],
            [*params, *within.whole_params, own],
            by_relevance=by_relevance,
            newest=newest,
        )

    words = plain_words(query.query)
    terms = _terms(query.query, words)
    match = matching(terms)
    corrected: str | None = None
    whole: set[int] = set()
    if match:
        rows = ranked_matches(match, by_relevance=bool(terms), newest=newest)
        if not rows and words and within is None:
            fixes = {word: _corrected_word(db, word) for word in words}
            if any(fixes.values()):
                words = [fixes[word] or word for word in words]
                corrected = " ".join(words)
                terms = _terms(query.query, words)
                match = matching(terms)
                rows = ranked_matches(match, by_relevance=True)
        # Fewer than a page with every word: what has some of them still beats nothing.
        whole = {row["thread"] for row in rows}
        if len(whole) < query.limit and len(terms) > 1 and not newest:
            rows = [
                *rows,
                *ranked_matches(matching(terms, any_word=True), by_relevance=True),
            ]
    else:
        rows = db.fetch_all(
            "SELECT m.id AS message, m.thread_id AS thread FROM messages m"  # noqa: S608
            f" JOIN threads t ON t.id = m.thread_id WHERE {' AND '.join(conditions)}"
            " ORDER BY m.date DESC LIMIT ?",
            (*params, SEARCH_CANDIDATES),
        )
    # A conversation shows once, at its best match.
    pool: dict[int, int] = {}
    for row in rows:
        pool.setdefault(row["thread"], row["message"])
        if len(pool) >= max(query.limit, SEARCH_POOL):
            break
    if terms and not newest:
        weights = _weights(db, list(pool))
        order = {thread: rank for rank, thread in enumerate(pool)}
        # Who it's from can reorder matches, but having every word always comes first.
        complete = set(pool) if len(terms) < 2 else whole
        ranked = sorted(
            pool, key=lambda t: (t not in complete, -weights.get(t, 1.0) / (FUSION_K + order[t]))
        )
    else:
        ranked = list(pool)
    chosen = {thread: pool[thread] for thread in ranked[: query.limit]}
    excerpts = _excerpts(db, words, list(chosen.values()), within) if words else {}
    snippets = (
        {}
        # Within a limit there's none: it can show quoted mail that's outside it.
        if words or not chosen or within is not None
        else {
            row["id"]: row["snippet"]
            for row in db.fetch_all(
                f"SELECT id, snippet FROM messages WHERE id IN ({','.join('?' * len(chosen))})",  # noqa: S608
                list(chosen.values()),
            )
        }
    )
    hits: list[SearchHit] = []
    for thread_id, message in chosen.items():
        thread = db.fetch_all(ONE_THREAD, (thread_id,))[0]
        found = excerpts.get(message)
        hits.append(
            SearchHit(
                thread=row_of(thread),
                message_id=message,
                excerpt=found[0] if found else snippets.get(message, ""),
                matched_attachment=bool(found and found[1]),
            )
        )
    return SearchResults(
        hits=hits, corrected=corrected, with_every_word=sum(hit.thread.id in whole for hit in hits)
    )


def merge_meaning(
    db: Database,
    account: str,
    query: SearchMail,
    words: SearchResults,
    meaning: list[tuple[int, str]],
) -> SearchResults:
    """Ranks by both lists together, so a good match in either comes up, and in both comes first."""
    if not meaning:
        return words
    query = with_operators(query)
    _with_tags(db)
    conditions, params = _filters(account, query)
    if query.sender:
        conditions.append("(m.from_addr LIKE ? OR m.from_name LIKE ?)")
        params += [f"%{query.sender}%", f"%{query.sender}%"]
    if query.subject:
        conditions.append("m.subject LIKE ?")
        params.append(f"%{query.subject}%")
    excerpts = dict(meaning)
    marks = ",".join("?" * len(excerpts))
    rows = db.fetch_all(
        f"SELECT m.id AS message, m.thread_id AS thread FROM messages m JOIN threads t ON t.id = m.thread_id"  # noqa: S608
        f" WHERE m.id IN ({marks}) AND {' AND '.join(conditions)}",
        (*excerpts, *params),
    )
    allowed = {row["message"]: row["thread"] for row in rows}
    scores: dict[int, float] = {}
    hits: dict[int, SearchHit] = {}
    for rank, hit in enumerate(words.hits):
        scores[hit.thread.id] = (1 if rank < words.with_every_word else SOME_WORDS_WEIGHT) / (
            FUSION_K + rank
        )
        hits[hit.thread.id] = hit
    seen: set[int] = set()
    rank = 0
    for message, excerpt in meaning:
        thread_id = allowed.get(message)
        if thread_id is None or thread_id in seen:
            continue
        seen.add(thread_id)
        scores[thread_id] = scores.get(thread_id, 0.0) + MEANING_WEIGHT / (FUSION_K + rank)
        rank += 1
        if thread_id in hits:
            hits[thread_id] = hits[thread_id].model_copy(update={"matched_by": "both"})
        else:
            thread = db.fetch_all(ONE_THREAD, (thread_id,))[0]
            hits[thread_id] = SearchHit(
                thread=row_of(thread),
                message_id=message,
                excerpt=excerpt,
                matched_attachment=False,
                matched_by="meaning",
            )
    weights = _weights(db, list(hits))
    ranked = sorted(hits, key=lambda t: scores[t] * weights.get(t, 1.0), reverse=True)
    return SearchResults(
        hits=[hits[thread_id] for thread_id in ranked[: query.limit]], corrected=words.corrected
    )


def attachment(db: Database, message: int, index: int) -> tuple[str, bytes, bool] | None:
    """The file's name, its bytes, and whether it's too risky to hand over."""
    rows = db.fetch_all(
        "SELECT filename, kind FROM message_parts WHERE message = ? AND part_index = ?",
        (message, index),
    )
    raw = raw_of(db, message) if rows else None
    found = part_bytes(raw, index) if raw else None
    if not rows or found is None:
        return None
    return rows[0]["filename"], found[0], rows[0]["kind"] == "risky"
