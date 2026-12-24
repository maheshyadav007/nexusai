"""What an email thread is called, from the database, for anything that points to one."""

import json

from nexusai.contracts.agent import SourceRef
from nexusai.kernel.config import Config
from nexusai.kernel.database import Database
from nexusai.modules.mail import accounts, mentions


def own_addresses(config: Config) -> set[str]:
    _, profiles = accounts.read_accounts(config)
    found: set[str] = set()
    for profile in profiles.values():
        found |= {(profile.address or "").lower(), profile.auth.user.lower()}
    # And the others they said are theirs when they set up: an alias, an old work address.
    me = mentions.load(config.home)
    found |= {address.lower() for address in (me.addresses if me else [])}
    return {address for address in found if "@" in address}


def asker(
    db: Database, thread: int | None, message: int | None, made: str, own: set[str]
) -> str | None:
    """Who sent the email a to-do came from. Without that email, who had written last when it was
    made, so a later reply from someone else doesn't change it. Never the person themself: by
    address too, since company mail (POP3) has no Sent folder, so their own copies sit in Inbox."""
    if not thread:
        return None
    rows = db.fetch_all(
        "SELECT COALESCE(NULLIF(from_name, ''), from_addr) AS sender,"
        " folder_role IN ('sent', 'drafts') OR LOWER(from_addr) IN (SELECT value FROM json_each(?))"
        " AS mine FROM messages WHERE thread_id = ?"
        " ORDER BY id = ? DESC, mine, datetime(date) <= datetime(?) DESC, date DESC LIMIT 1",
        (json.dumps(sorted(own)), thread, message, made),
    )
    return str(rows[0]["sender"]) if rows and not rows[0]["mine"] else None


def thread_source(
    db: Database, thread: int | str | None, message: int | None = None
) -> SourceRef | None:
    """None when there's no thread or it's gone, so nothing points to mail that isn't there."""
    if not thread:
        return None
    rows = db.fetch_all(
        "SELECT t.subject, t.last_date, (SELECT COALESCE(NULLIF(m.from_name, ''), m.from_addr)"
        " FROM messages m WHERE m.thread_id = t.id ORDER BY m.date DESC LIMIT 1) AS sender"
        " FROM threads t WHERE t.id = ?",
        (thread,),
    )
    if not rows:
        return None
    return SourceRef(
        kind="mail",
        ref=str(thread),
        message=message,
        title=rows[0]["subject"] or "No subject",
        detail=rows[0]["sender"] or "",
        date=rows[0]["last_date"],
    )
