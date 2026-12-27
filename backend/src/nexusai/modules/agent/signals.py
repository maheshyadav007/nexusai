"""What the mailbox itself shows, counted by the app. No model and no one's say-so goes into it."""

import json
import re
from collections import Counter
from collections.abc import Collection
from datetime import UTC, datetime, timedelta
from typing import Any

from nexusai.contracts.agent import ContactRow
from nexusai.contracts.mail import MailMe
from nexusai.kernel.module import Context
from nexusai.modules.agent import feedback
from nexusai.modules.mail import accounts, mentions, source
from nexusai.modules.mail.store import hidden_from_ai

CONTACT_WINDOW_DAYS = 180
MOST_SENT_READ = 2000
MOST_CONTACTS = 15
# Past this a message is a broadcast. Its list says nothing and can be thousands of addresses long,
# so the model is told the count, and looks through the list only if it needs to.
MOST_NAMED_RECIPIENTS = 10
MOST_DOMAINS_LISTED = 8
MOST_RECIPIENTS_READ = 50
REVIEW_SENDERS = 40
REVIEW_MIN_EMAILS = 5
STYLE_SAMPLES = 2
STYLE_SAMPLE_CHARS = 400
BROAD_CATEGORIES = ("Promotions", "Updates", "Social", "Forums", "Automated")


# Said beside mail the person asked for that its folder keeps from the AI.
HIDDEN_NOTE = "hidden from AI; shown only because the person asked"


# The labels about_thread can add, each a named part of the Mail agent's `context:`.
ALL_LABELS = frozenset({"addressed-alone", "names-you", "starred", "marked-important"})


def asked_by_person(ctx: Context, session: str) -> bool:
    """The current run is something the person asked for: here, in the chat that gave it this work,
    or as a task that's going on. Mail sorting, routines and the night shift never are."""
    db = ctx.bus.db
    fields = "SELECT origin, cause, parent_turn, session FROM agent_turns"
    turns = db.fetch_all(f"{fields} WHERE session = ? ORDER BY id DESC LIMIT 1", (session,))
    for _ in range(50):  # work is never handed on this deep; stops a loop in bad data
        if not turns:
            return False
        turn = turns[0]
        if turn["origin"] == "person":
            return True
        if turn["origin"] == "wakeup":
            # A task of theirs works in its own chat, until it's done or stopped.
            return bool(
                db.fetch_all(
                    "SELECT 1 FROM tasks WHERE chat = ? AND done_by = 'posty'"
                    " AND started IS NOT NULL AND status NOT IN ('done', 'stopped')",
                    (turn["session"],),
                )
            )
        if turn["origin"] not in {"task", "task-report"}:
            return False
        if turn["parent_turn"] is None:
            # Given by the person themselves, so no run gave it.
            return bool(
                db.fetch_all(
                    "SELECT 1 FROM team_tasks WHERE 'task:' || id = ? AND assigner = 'person'",
                    (turn["cause"],),
                )
            )
        turns = db.fetch_all(f"{fields} WHERE id = ?", (turn["parent_turn"],))
    return False


def hidden_threads(ctx: Context, threads: list[int]) -> set[int]:
    """Which of these conversations a folder keeps from the AI."""
    if not threads:
        return set()
    marks = ",".join("?" * len(threads))
    rows = ctx.bus.db.fetch_all(
        f"SELECT id FROM threads WHERE id IN ({marks}) AND {hidden_from_ai()}",  # noqa: S608
        threads,
    )
    return {int(row["id"]) for row in rows}


def own_addresses(ctx: Context) -> set[str]:
    return source.own_addresses(ctx.config)


def who_they_are(me: MailMe | None) -> str:
    """What they told the app names them, so the model reads a name the way they meant it."""
    if not me or not (me.names or me.ids):
        return ""
    lines = ["Who the person is, as they told you:"]
    if me.names:
        lines.append(f"- Names that mean them or their teams: {', '.join(me.names)}")
    if me.ids:
        lines.append(f"- How tools and colleagues tag them: {', '.join(me.ids)}")
    if me.not_you:
        lines.append(
            f"- Other people, not them, though the names look alike: {', '.join(me.not_you)}"
        )
    return "\n".join(lines)


def addresses(column: str) -> list[str]:
    parsed = json.loads(column or "[]")
    found = (item.get("address", "") if isinstance(item, dict) else str(item) for item in parsed)
    return [address.lower() for address in found if address]


def recipient_lines(to_column: str, cc_column: str, own: set[str]) -> list[str]:
    """Everyone by name when it's a few. When it's a broadcast, how many and where the person is."""
    to, cc = addresses(to_column), addresses(cc_column)
    total = len({*to, *cc})
    if total > MOST_NAMED_RECIPIENTS:
        where = "in To" if own & set(to) else "only in Cc" if own & set(cc) else "not named"
        return [
            f"To: broadcast to {total:,} people ({len(to):,} in To, {len(cc):,} in Cc)."
            f" The person is {where}."
        ]

    def named(people: list[str]) -> str:
        return ", ".join(f"{p} (the person)" if p in own else p for p in people)

    return [
        *([f"To: {named(to)}"] if to else []),
        *([f"Cc: {named(cc)}"] if cc else []),
    ]


def read_recipients(ctx: Context, thread: int, contains: str | None = None, offset: int = 0) -> str:
    """Who a message went to, for when that matters. A long list is summarized, then searched."""
    rows = ctx.bus.db.fetch_all(
        "SELECT to_json, cc_json FROM messages WHERE thread_id = ?"
        " ORDER BY json_array_length(to_json) + json_array_length(cc_json) DESC LIMIT 1",
        (thread,),
    )
    if not rows:
        return "That conversation no longer exists."
    to, cc = addresses(rows[0]["to_json"]), addresses(rows[0]["cc_json"])
    everyone = [(person, "To") for person in to] + [(person, "Cc") for person in cc]
    needle = (contains or "").strip().lower()
    found = [item for item in everyone if needle in item[0]]
    shown = found[offset : offset + MOST_RECIPIENTS_READ]
    lines = [
        f"{len(everyone):,} recipients."
        + (f" {len(found):,} match “{contains}”." if needle else "")
    ]
    if not needle:
        domains = Counter(person.rpartition("@")[2] for person, _ in everyone)
        lines.append(
            "Largest domains: "
            + ", ".join(f"{name} {n:,}" for name, n in domains.most_common(MOST_DOMAINS_LISTED))
        )
    lines += [f"- {person} ({field})" for person, field in shown]
    left = len(found) - offset - len(shown)
    if left > 0:
        lines.append(
            f"{left:,} more. Search with contains, or read on from offset {offset + len(shown)}."
        )
    return "\n".join(lines)


def _placeholders(items: set[str]) -> str:
    return ", ".join("?" * len(items)) or "''"


def _days_ago(moment: str) -> int:
    try:
        parsed = datetime.fromisoformat(moment)
    except ValueError:
        return 0
    return max((datetime.now(UTC) - parsed.astimezone(UTC)).days, 0)


def _when(moment: str) -> str:
    days = _days_ago(moment)
    return "today" if days == 0 else "1 day ago" if days == 1 else f"{days} days ago"


def _written_in(ctx: Context, own: set[str]) -> set[int]:
    if not own:
        return set()
    rows = ctx.bus.db.fetch_all(
        "SELECT DISTINCT thread_id FROM messages WHERE LOWER(from_addr) IN"  # noqa: S608
        f" ({_placeholders(own)})",
        tuple(own),
    )
    return {row["thread_id"] for row in rows}


def contacts(
    ctx: Context, limit: int = MOST_CONTACTS, account: str | None = None
) -> list[ContactRow]:
    """Who they actually write to. Anyone can email someone, so being written to says more."""
    own = own_addresses(ctx)
    if not own:
        return []
    since = (datetime.now(UTC) - timedelta(days=CONTACT_WINDOW_DAYS)).isoformat()
    rows = ctx.bus.db.fetch_all(
        "SELECT to_json, cc_json, date FROM messages WHERE LOWER(from_addr) IN"  # noqa: S608
        f" ({_placeholders(own)}) AND date > ? AND account=? GROUP BY message_id ORDER BY date DESC LIMIT ?",
        (*own, since, account or accounts.current_account(ctx.config), MOST_SENT_READ),
    )
    counted: dict[str, ContactRow] = {}
    for row in rows:
        people = [*addresses(row["to_json"]), *addresses(row["cc_json"])]
        # Writing to everyone doesn't say anyone in particular matters to them.
        if len(people) > MOST_NAMED_RECIPIENTS:
            continue
        for address in people:
            if address in own:
                continue
            found = counted.setdefault(
                address, ContactRow(address=address, written=0, last=row["date"])
            )
            found.written += 1
    return sorted(counted.values(), key=lambda item: (-item.written, item.address))[:limit]


def mailbox_layer(ctx: Context, account: str | None = None) -> str:
    people = contacts(ctx, account=account)
    if not people:
        return ""
    lines = "\n".join(
        f"- {item.address}: wrote to them {item.written} times, last {_when(item.last)}"
        for item in people
    )
    return (
        f"Who they write to most, counted from their sent mail over the past six months:\n{lines}"
    )


def _position(row: Any, own: set[str]) -> str:
    if own & set(addresses(row["to_json"])):
        return "in To"
    if own & set(addresses(row["cc_json"])):
        return "only in Cc"
    return "not named, so it reached them through a list or Bcc"


def first_name(ctx: Context, own: set[str]) -> str | None:
    """What they sign their own mail as, so a message that names them can be told apart."""
    if not own:
        return None
    rows = ctx.bus.db.fetch_all(
        f"SELECT from_name FROM messages WHERE LOWER(from_addr) IN ({_placeholders(own)})"  # noqa: S608
        " AND from_name != '' GROUP BY from_name ORDER BY COUNT(*) DESC LIMIT 1",
        tuple(own),
    )
    words = re.findall(r"[^\W\d_]{2,}", str(rows[0]["from_name"])) if rows else []
    return words[0] if words else None


def _addressed(
    row: Any, own: set[str], name: str | None, me: MailMe | None, parts: Collection[str]
) -> list[str]:
    """Mail for them personally, rather than for a list they're on. Each label is a switch."""
    to, cc = addresses(row["to_json"]), addresses(row["cc_json"])
    others = len({*to, *cc} - own)
    lines = []
    if "names-you" not in parts:
        name, me = None, None
    if "addressed-alone" in parts and own & set(to) and others == 0:
        lines.append("- The latest incoming message is addressed to the person alone")
    # Their own list of names when they gave one: not the quoted mail, not someone named alike.
    if me and (me.names or me.ids):
        quote = mentions.named_in(row["clean_text"] or "", row["from_addr"], me)
        if quote:
            lines.append(f"- The latest incoming message names the person or their team: “{quote}”")
    elif name and re.search(rf"(?<![\w]){re.escape(name)}(?![\w])", row["clean_text"] or "", re.I):
        lines.append(f"- The latest incoming message names the person (“{name}”) in its text")
    return lines


def about_thread(ctx: Context, thread: int, parts: Collection[str] = ALL_LABELS) -> str:
    """The facts the model can't see in the text: who it's addressed to, and how they've behaved."""
    db = ctx.bus.db
    own = own_addresses(ctx)
    rows = db.fetch_all(
        "SELECT from_addr, to_json, cc_json, date, clean_text FROM messages WHERE thread_id = ?"
        " GROUP BY message_id ORDER BY date",
        (thread,),
    )
    if not rows:
        return ""
    latest = rows[-1]
    theirs = [row for row in rows if row["from_addr"].lower() not in own]
    wrote_last = latest["from_addr"].lower() in own
    lines = [
        f"- Last to write: {'the person' if wrote_last else 'someone else'}, {_when(latest['date'])}",
        f"- This conversation has {len(rows)} messages, and the person wrote {len(rows) - len(theirs)}.",
    ]
    if theirs:
        last_in = theirs[-1]
        lines.insert(0, f"- The person is {_position(last_in, own)} on the latest incoming message")
        me = mentions.load(ctx.config.home)
        lines[1:1] = _addressed(last_in, own, None if me else first_name(ctx, own), me, parts)
        account = db.fetch_all("SELECT account FROM threads WHERE id=?", (thread,))[0]["account"]
        lines.append(_sender_line(ctx, last_in["from_addr"].lower(), own, account))
        corrected = feedback.for_sender(db, last_in["from_addr"].lower(), account)
        if corrected:
            lines.append(f"- The person's corrections for this sender: {corrected}")
    flagged = db.fetch_all("SELECT flagged FROM threads WHERE id = ?", (thread,))
    if "starred" in parts and flagged and flagged[0]["flagged"]:
        lines.append("- The person starred this conversation")
    folders = db.fetch_all(
        "SELECT DISTINCT l.folder FROM message_locations l JOIN messages m ON m.id = l.message"
        " WHERE m.thread_id = ?",
        (thread,),
    )
    if "marked-important" in parts and any(
        "important" in str(row["folder"]).lower() for row in folders
    ):
        lines.append("- Their mail service marks this as important")
    return (
        "Mailbox observations, scoped to this conversation. Read flags are not proof of attention:\n"
        + "\n".join(lines)
    )


def _sender_line(ctx: Context, sender: str, own: set[str], account: str | None = None) -> str:
    db = ctx.bus.db
    account = account or accounts.current_account(ctx.config)
    seen = db.fetch_all(
        "SELECT COUNT(*) n, COALESCE(SUM(read),0) marked_read FROM messages WHERE LOWER(from_addr)=? AND account=?",
        (sender, account),
    )[0]
    # "+o.account" keeps SQLite on the per-thread index; on the account index this took 35 s.
    replied = db.fetch_all(
        "SELECT COUNT(DISTINCT m.thread_id) n FROM messages m WHERE LOWER(m.from_addr)=? AND m.account=?"
        " AND EXISTS(SELECT 1 FROM messages o WHERE o.thread_id=m.thread_id AND +o.account=m.account AND o.date>m.date"
        f" AND LOWER(o.from_addr) IN ({_placeholders(own)}))",
        (sender, account, *own),
    )[0]["n"]
    conversations = db.fetch_all(
        "SELECT COUNT(DISTINCT thread_id) n FROM messages WHERE LOWER(from_addr)=? AND account=?",
        (sender, account),
    )[0]["n"]
    if seen["n"] <= 1:
        return f"- {sender} is new in this account: this is the first email from them"
    return f"- {sender}: {seen['n']} emails in this account, {seen['marked_read']} marked read (read state is not evidence of attention), and replied after their mail in {replied} of {conversations} conversations"


def writing_samples(ctx: Context, sender: str, account: str | None = None) -> list[str]:
    """How they write, to this person if they ever have, so a draft sounds like them."""
    own = own_addresses(ctx)
    if not own:
        return []
    db = ctx.bus.db
    mine = (
        "SELECT own_text, to_json FROM messages WHERE encrypted = 0 AND LOWER(from_addr) IN"  # noqa: S608
        f" ({_placeholders(own)}) AND account=? AND LENGTH(own_text) > 20 GROUP BY message_id ORDER BY date DESC LIMIT 200"
    )
    rows = db.fetch_all(mine, (*own, account or accounts.current_account(ctx.config)))
    to_them = [row for row in rows if sender.lower() in addresses(row["to_json"])]
    chosen = (to_them or rows)[:STYLE_SAMPLES]
    return [row["own_text"].strip()[:STYLE_SAMPLE_CHARS] for row in chosen]


# Too few to say anything about a whole category.
MOST_FEW_THREADS = 3


def sender_table(ctx: Context, account: str | None = None) -> str:
    """The inbox by sender, for recommending where whole groups of mail should go."""
    db = ctx.bus.db
    account = account or accounts.current_account(ctx.config)
    own = own_addresses(ctx)
    engaged = _written_in(ctx, own)
    broad = ", ".join(f"'{name}'" for name in BROAD_CATEGORIES)
    rows = db.fetch_all(
        "SELECT LOWER(m.from_addr) AS sender, MAX(m.from_name) AS name, COUNT(*) AS n, COALESCE(SUM(m.read), 0) AS opened,"  # noqa: S608
        " MAX(m.date) AS latest, GROUP_CONCAT(DISTINCT m.thread_id) AS threads"
        " FROM messages m JOIN threads t ON t.id = m.thread_id"
        " WHERE m.account = ? AND m.folder_role = 'inbox' AND COALESCE(t.category_source, '') != 'user'"
        f" AND (t.category IS NULL OR t.category IN ({broad}))"
        " GROUP BY sender HAVING n >= ? ORDER BY n DESC LIMIT ?",
        (account, REVIEW_MIN_EMAILS, REVIEW_SENDERS),
    )
    lines = []
    for row in rows:
        if row["sender"] in own:
            continue
        threads = {int(item) for item in str(row["threads"]).split(",")}
        subjects = db.fetch_all(
            "SELECT DISTINCT subject FROM messages WHERE LOWER(from_addr) = ? AND account=? ORDER BY date DESC LIMIT 2",
            (row["sender"], account),
        )
        shown = " | ".join(str(item["subject"])[:60] for item in subjects)
        lines.append(
            f"- {row['name'] or 'Unnamed'} <{row['sender']}>: {row['n']} emails, marked read {row['opened']},"
            f" replied in {len(threads & engaged)}, latest {_when(row['latest'])}. Subjects: {shown}"
        )
    return "\n".join(lines)


def category_table(ctx: Context) -> str:
    """Each category by how much of its mail needed the person, for what's worth putting first."""
    broad = ", ".join(f"'{name}'" for name in BROAD_CATEGORIES)
    rows = ctx.bus.db.fetch_all(
        "SELECT t.category AS name, COUNT(*) AS n,"  # noqa: S608
        " SUM(t.importance = 'high' OR t.status = 'waiting_on_you') AS needed,"
        " SUM(t.unread_count = 0) AS opened"
        " FROM threads t JOIN mail_categories c ON c.name = t.category"
        f" WHERE t.account = ? AND c.in_priority = 0 AND c.proposed = 0 AND c.priority_suggested = 0"
        f" AND t.category NOT IN ({broad}) GROUP BY t.category HAVING n >= ? ORDER BY needed DESC",
        (accounts.current_account(ctx.config), MOST_FEW_THREADS),
    )
    return "\n".join(
        f"- {row['name']}: {row['n']} conversations, {row['needed']} needed them,"
        f" {row['opened']} marked read"
        for row in rows
    )


def recipient_notes(ctx: Context, recipients: list[str], thread: int | None) -> list[str]:
    """For an approval: who each recipient is to the person, so a new or outside address stands
    out instead of hiding among people they write to every day."""
    own = own_addresses(ctx)
    domains = {address.split("@", 1)[1] for address in own}
    notes = []
    for raw in recipients:
        address = raw.strip().lower()
        domain = address.split("@", 1)[1] if "@" in address else ""
        pattern = f'%"{address}"%'
        on_thread = bool(
            thread
            and ctx.bus.db.fetch_all(
                "SELECT 1 FROM messages WHERE thread_id = ? AND (LOWER(from_addr) = ?"
                " OR LOWER(to_json) LIKE ? OR LOWER(cc_json) LIKE ?) LIMIT 1",
                (thread, address, pattern, pattern),
            )
        )
        written = bool(
            own
            and ctx.bus.db.fetch_all(
                f"SELECT 1 FROM messages WHERE LOWER(from_addr) IN ({_placeholders(own)})"  # noqa: S608
                " AND (LOWER(to_json) LIKE ? OR LOWER(cc_json) LIKE ?) LIMIT 1",
                (*own, pattern, pattern),
            )
        )
        if address in own:
            where = "you"
        elif on_thread:
            where = "on this conversation"
        elif written:
            where = "you've written to them before"
        else:
            where = "NEW: you've never written to them"
        outside = domains and domain not in domains and not on_thread and not written
        notes.append(
            f"{address}: {where}" + (f", outside {', '.join(sorted(domains))}" if outside else "")
        )
    return notes
