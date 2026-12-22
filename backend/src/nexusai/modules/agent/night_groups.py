"""What Night shift learns from what the person did, not only what they said: code finds the things
that belong together, and night_shift.py has the model word each group and saves it as a suggestion
(docs/NIGHT_SHIFT_PLAN.md steps 3 to 5).

Each collector gives its groups oldest first and how far it looked. A group is only given when
something in it is newer than the part's cursor, so nothing new means no model call."""

from collections import defaultdict
from collections.abc import Callable
from typing import Any

from nexusai.contracts.agent import NightPart
from nexusai.kernel.database import Database
from nexusai.kernel.module import Context
from nexusai.modules.agent import feedback
from nexusai.modules.agent.night_shift import Group, looked_from
from nexusai.modules.mail.store import hidden_from_ai

Found = tuple[list[Group], int]
MOST_SHOWN = 8
MOST_ROWS = 2000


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


COLLECT: dict[NightPart, Callable[[Context], Found]] = {"corrections": corrections}
