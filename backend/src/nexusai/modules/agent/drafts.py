"""What the person changed in a reply Posty drafted, before sending it: the plainest sign of how
they like their mail written (docs/NIGHT_SHIFT_PLAN.md step 5).

Posty's wording is kept until the reply is sent, since the draft itself is overwritten as they
type. What was sent is then compared with it here, and Night shift reads the changes."""

import json
import re
from collections import Counter
from datetime import UTC, datetime, timedelta

from nexusai.kernel.database import Migration
from nexusai.kernel.module import Context
from nexusai.modules.agent import personalization
from nexusai.modules.mail.parse import own_text

# One for each conversation: Posty's newest wording of the reply.
MIGRATION = Migration(
    "agent_drafts_001",
    "CREATE TABLE agent_drafts (thread INTEGER PRIMARY KEY, body TEXT NOT NULL, time TEXT NOT NULL);",
)
EDITED = "edited"
KEPT_FOR = timedelta(days=60)
MOST_CHARS = 4000
# Less in common than this and they wrote their own reply instead.
IN_COMMON = 0.5
# A few everyday words in common ("thanks", "I will") don't make a short reply an edit of a long one.
FEWEST_SHARED = 8
# A few words more or less isn't a different length.
FEW_WORDS = 5

SIGNATURE = re.compile(r"^--\s*$", re.M)
GREETING = re.compile(
    r"^\s*(?:(?:hi|hello|hey|dear|good (?:morning|afternoon|evening))\b[^\n]{0,40}"
    r"|\w[\w.'’-]*(?: \w[\w.'’-]*)?,)\s*$",
    re.I,
)
CLOSING = re.compile(
    r"^\s*(?:(?:best|kind|warm|many)?\s*(?:regards|thanks|wishes)|best|thank you|cheers|sincerely"
    r"|yours \w+)\s*[,.!]?\s*$",
    re.I,
)


def _own(text: str) -> str:
    """The reply itself, without the quoted mail or their signature."""
    return SIGNATURE.split(own_text(text), maxsplit=1)[0].strip()


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", text.casefold())


def remember(ctx: Context, thread: int | None, body: str, draft: int | None = None) -> None:
    """Posty worded a reply, or changed the saved `draft` of one. Off, nothing is kept."""
    from nexusai.modules.agent import night_shift

    if thread is None and draft is not None:
        saved = ctx.bus.db.fetch_all(
            "SELECT json_extract(body, '$.thread_id') AS thread FROM mail_drafts WHERE id = ?",
            (draft,),
        )
        thread = saved[0]["thread"] if saved else None
    if thread is None or not body.strip() or not night_shift.part_on(ctx, "drafts"):
        return
    now = datetime.now(UTC)
    with ctx.bus.db.transaction() as tx:
        tx.execute("DELETE FROM agent_drafts WHERE time < ?", ((now - KEPT_FOR).isoformat(),))
        tx.execute(
            "INSERT OR REPLACE INTO agent_drafts (thread, body, time) VALUES (?, ?, ?)",
            (thread, body, now.isoformat()),
        )


def untouched(ctx: Context, thread: int | None) -> int | None:
    """Posty's draft of this reply, still worded as Posty left it."""
    if thread is None:
        return None
    db = ctx.bus.db
    kept = db.fetch_all("SELECT body FROM agent_drafts WHERE thread = ?", (thread,))
    if not kept:
        return None
    for row in db.fetch_all(
        "SELECT id, body FROM mail_drafts WHERE json_extract(body, '$.thread_id') = ?"
        " AND json_extract(body, '$.source') = 'agent' ORDER BY updated DESC",
        (thread,),
    ):
        if _own(json.loads(row["body"])["body"]) == _own(kept[0]["body"]):
            return int(row["id"])
    return None


def sent(ctx: Context, message: int, thread: int) -> None:
    """A reply went out: if it came from Posty's draft and they changed it, that's feedback. Sent
    as it was, nothing is recorded: silence teaches nothing (IL-14). Either way the draft is done
    with, so a later reply is never compared with it."""
    db = ctx.bus.db
    kept = db.fetch_all("SELECT body FROM agent_drafts WHERE thread = ?", (thread,))
    found = db.fetch_all("SELECT account, subject, own_text FROM messages WHERE id = ?", (message,))
    if not kept or not found:
        return
    old, new = _own(kept[0]["body"]), _own(found[0]["own_text"] or "")
    was, now = _words(old), _words(new)
    shared = sum((Counter(was) & Counter(now)).values())
    theirs = shared < IN_COMMON * min(len(was), len(now)) or shared < min(
        FEWEST_SHARED, IN_COMMON * len(was)
    )
    if now and was != now and not theirs:
        personalization.observe(
            ctx,
            EDITED,
            "draft",
            str(thread),
            account=found[0]["account"],
            old=old[:MOST_CHARS],
            new=new[:MOST_CHARS],
            # Told twice about the same mail, it's one row.
            event_id=f"draft-{message}",
            refs={"email": thread, "message": message, "subject": found[0]["subject"]},
        )
    with db.transaction() as tx:
        tx.execute("DELETE FROM agent_drafts WHERE thread = ?", (thread,))


def _shape(text: str) -> tuple[bool, bool, int]:
    """Whether it greets, whether it signs off, and how many words are between."""
    lines = [line for line in text.splitlines() if line.strip()]
    greets = bool(lines and GREETING.match(lines[0]))
    # Their name may be under it.
    closes = next((n for n in (1, 2, 3) if len(lines) > n - 1 and CLOSING.match(lines[-n])), 0)
    middle = lines[int(greets) : len(lines) - closes]
    return greets, bool(closes), len(_words("\n".join(middle)))


def changes(old: str, new: str) -> set[str]:
    """The kinds of change, in words the model is shown."""
    (greeted, closed, before), (greets, closes, after) = _shape(old), _shape(new)
    found = set()
    if before - after >= FEW_WORDS and after * 4 <= before * 3:
        found.add("made shorter")
    if after - before >= FEW_WORDS and before * 4 <= after * 3:
        found.add("made longer")
    if greeted != greets:
        found.add("greeting added" if greets else "greeting taken out")
    if closed != closes:
        found.add("sign-off added" if closes else "sign-off taken out")
    return found
