"""What Night shift learns from what the person did, not only what they said: code finds the things
that belong together, and night_shift.py has the model word each group and saves it as a suggestion
(docs/NIGHT_SHIFT_PLAN.md steps 3 to 5).

Each collector gives its groups oldest first and how far it looked. A group is only given when
something in it is newer than the part's cursor, so nothing new means no model call."""

from collections import Counter, defaultdict
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from nexusai.contracts.agent import NightPart
from nexusai.kernel import textmatch
from nexusai.kernel.database import Database
from nexusai.kernel.module import Context
from nexusai.modules.agent import clock, drafts, feedback, guard, recall
from nexusai.modules.agent.night_shift import (
    LOOK_BACK,
    Group,
    close_in_meaning,
    in_hidden,
    looked_from,
    own_words,
    private,
    read_hidden_mail,
)
from nexusai.modules.mail.store import hidden_from_ai

Found = tuple[list[Group], int]
MOST_SHOWN = 8
MOST_ROWS = 2000
# Work asked for on this many different days is a habit.
HABIT_DAYS = 3
MOST_REQUESTS = 400
REQUEST_CHARS = 300
# Fewer words of their own than this is a thank-you or a go-ahead.
REQUEST_WORDS = 3
# How many of their last edited replies show the same change before it's how they like them.
SAME_EDITS = 5
LAST_EDITS = 20
MOST_REPLIES = 5
REPLY_CHARS = 600


def _cursor(db: Database, source: str) -> str:
    rows = db.fetch_all("SELECT last FROM night_cursors WHERE source = ?", (source,))
    return str(rows[0]["last"]) if rows else ""


def corrections(ctx: Context) -> Found:
    """The same re-mark of enough emails from one sender, with none after it that says otherwise.
    Mail kept from the AI, thrown away or gone is left out."""
    db = ctx.bus.db
    after = int(_cursor(db, "corrections") or 0)
    rows = db.fetch_all(
        f"SELECT c.*, t.subject FROM {feedback.CORRECTIONS} c JOIN threads t ON t.id = c.thread"  # noqa: S608
        f" WHERE c.time >= ? AND c.value IS NOT NULL AND NOT {hidden_from_ai('t.category')}"
        " AND t.in_trash = 0 AND t.in_junk = 0 ORDER BY c.seq DESC LIMIT ?",
        (looked_from(db), MOST_ROWS),
    )
    if not rows or rows[0]["seq"] <= after:
        return [], 0
    kinds: dict[tuple[Any, ...], dict[int, Any]] = defaultdict(dict)
    for row in reversed(rows):
        # An email counts once, by what they last made it.
        emails = kinds[row["account"], row["sender"], row["field"]]
        emails.pop(row["thread"], None)
        emails[row["thread"]] = row
    found = []
    for (account, sender, field), emails in kinds.items():
        marks = list(emails.values())
        value = marks[-1]["value"]
        run: list[Any] = []
        for mark in reversed(marks):
            if mark["value"] != value:
                break
            run.insert(0, mark)
        if len(run) < feedback.HABIT or run[-1]["seq"] <= after:
            continue
        others = [
            row
            for row in rows
            if (row["account"], row["sender"], row["field"]) == (account, sender, field)
            and row["value"] != value
        ]
        was = {feedback.say(field, mark["old"]) for mark in run if mark["old"]} - {
            feedback.say(field, value)
        }
        subjects = "\n".join(f"- {mark['subject'] or '(none)'}" for mark in run[-MOST_SHOWN:])
        found.append(
            Group(
                part="corrections",
                material=(
                    f"Sender: {sender}\n{len(run)} emails {feedback.say(field, value)}"
                    + (f" (before: {', '.join(sorted(was))})" if was else "")
                    + f"\nTheir subjects:\n{subjects}"
                ),
                evidence=[f"feedback:{mark['id']}" for mark in run],
                cursors={"corrections": run[-1]["seq"]},
                agent="mail",
                account=account,
                who=[sender],
                before=[f"feedback:{row['id']}" for row in others],
            )
        )
    return sorted(found, key=lambda g: int(str(g.cursors["corrections"]))), rows[0]["seq"]


def habits(ctx: Context) -> Found:
    """What they asked for on several days in the last 30, however it was worded: compared by words
    and, when search by meaning is on, by meaning, on this computer."""
    db = ctx.bus.db
    after = int(_cursor(db, "habits") or 0)
    rows = db.fetch_all(
        "SELECT t.id, t.session, t.text, t.created FROM agent_turns t"
        " JOIN agent_sessions s ON s.id = t.session WHERE t.origin = 'person' AND t.closed = 1"
        " AND t.chosen = 1 AND t.created >= ? ORDER BY t.id DESC LIMIT ?",
        ((datetime.now(UTC) - LOOK_BACK).isoformat(), MOST_REQUESTS),
    )
    if not rows or rows[0]["id"] <= after:
        return [], 0
    rules = guard.load_rules(ctx.config.home)
    kept_out: dict[str, bool] = {}
    asked: list[tuple[Any, str]] = []
    for row in rows:
        words = " ".join(own_words(row["text"])[0].split())[:REQUEST_CHARS]
        if len(set(recall.words(words))) < REQUEST_WORDS or private(words, rules):
            continue
        if row["session"] not in kept_out:
            kept_out[row["session"]] = read_hidden_mail(db, row["session"])
        if not kept_out[row["session"]] and not in_hidden(db, words):
            asked.append((row, words))
    texts = [words for _, words in asked]
    close = close_in_meaning(texts)
    alike = {
        i: {
            j
            for j in range(len(texts))
            if i == j or close(i, j) or textmatch.same(texts[i], texts[j])
        }
        for i in range(len(texts))
    }
    found = []
    left = set(alike)

    def days(places: set[int]) -> int:
        return len({_day(asked[i][0]["created"]) for i in places})

    while left:
        # Everything is compared with one request, never through another, so a chain of small
        # steps can't join two different things.
        best = max(sorted(left), key=lambda i: days(alike[i] & left))
        together = alike[best] & left
        if days(together) < HABIT_DAYS:
            break
        left -= together
        ours = [asked[i] for i in sorted(together, reverse=True)]
        newest = ours[-1][0]["id"]
        if newest <= after:
            continue
        found.append(
            Group(
                part="habits",
                material="\n".join(
                    f"- {clock.local(row['created'])}: {words}" for row, words in ours[-MOST_SHOWN:]
                ),
                evidence=[f"chat:{row['session']}#{row['id']} {words}" for row, words in ours],
                cursors={"habits": newest},
                topic="habit",
                kind="fact",
            )
        )
    return sorted(found, key=lambda g: int(str(g.cursors["habits"]))), rows[0]["id"]


def edits(ctx: Context) -> Found:
    """The same change to enough of the replies Posty drafted, and to most of those they changed
    lately. One suggestion for all of it, reworded when another kind of change joins."""
    db = ctx.bus.db
    after = int(_cursor(db, "drafts") or 0)
    rows = db.fetch_all(
        "SELECT f.rowid AS seq, f.id, json_extract(f.old_value, '$') AS old,"  # noqa: S608
        " json_extract(f.new_value, '$') AS new"
        " FROM feedback f JOIN threads t ON t.id = CAST(f.artifact_id AS INTEGER)"
        " WHERE f.actor = 'person' AND f.artifact = 'draft' AND f.action = ? AND f.time >= ?"
        f" AND NOT {hidden_from_ai('t.category')} ORDER BY f.rowid DESC LIMIT ?",
        (drafts.EDITED, looked_from(db), LAST_EDITS),
    )
    if not rows or rows[0]["seq"] <= after:
        return [], 0
    changed = [(row, drafts.changes(row["old"], row["new"])) for row in reversed(rows)]
    counts = Counter(kind for _, kinds in changed for kind in kinds)
    often = {k for k, n in counts.items() if n >= SAME_EDITS and 2 * n > len(changed)}
    ours = [row for row, kinds in changed if kinds & often]
    if not ours or ours[-1]["seq"] <= after:
        return [], rows[0]["seq"]
    known = set(filter(None, _cursor(db, "drafts:kinds").split(", ")))
    evidence = [f"feedback:{row['id']}" for row in ours]
    said = "\n".join(f"- {kind}: {counts[kind]} of {len(changed)}" for kind in sorted(often))
    shown = "\n\n".join(
        f"Drafted:\n{row['old'][:REPLY_CHARS]}\nSent:\n{row['new'][:REPLY_CHARS]}"
        for row in ours[-MOST_REPLIES:]
    )
    group = Group(
        part="drafts",
        material=f"What they changed, in how many of the replies:\n{said}\n\n{shown}",
        evidence=evidence,
        cursors={"drafts": ours[-1]["seq"], "drafts:kinds": ", ".join(sorted(known | often))},
        reworded=bool(known and often - known),
    )
    return [group], rows[0]["seq"]


def _day(moment: str) -> str:
    return datetime.fromisoformat(moment).astimezone().date().isoformat()


COLLECT: dict[NightPart, Callable[[Context], Found]] = {
    "corrections": corrections,
    "habits": habits,
    "drafts": edits,
}
