"""What a turn actually read, so an answer can only cite that, and titles never come from a model."""

import json
import re
from typing import Any

from nexusai.contracts.agent import SourceRef
from nexusai.kernel.database import Database, Migration
from nexusai.kernel.module import Context
from nexusai.modules.agent import proof
from nexusai.modules.agent import sources as source_names
from nexusai.modules.agent.sources import DOCUMENT, MAIL, MATTER, REMINDER, TASK

MIGRATION = Migration(
    "agent_citations_001",
    """
CREATE TABLE agent_turn_sources (
  turn INTEGER NOT NULL, kind TEXT NOT NULL, ref TEXT NOT NULL, opened INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (turn, kind, ref));
""",
)
# A message in a thread is cited as a page of the thread: [mail:123#m456].
MESSAGE = re.compile(r"^m(\d+)$")
CITED = (MAIL, DOCUMENT, MATTER, TASK, REMINDER)
_KINDS = "|".join(CITED)
# A note is shown to the model with its address, but it's no source: where it was read is.
NOTE = "memory"
_MARKED = (*CITED, NOTE)
_STARTS = "|".join(sorted({kind[:size] for kind in _MARKED for size in range(1, len(kind) + 1)}))
# The words that prove it, copied by the model: [doc:u:3#p2 "within 30 days"]. Only shown once found
# in the document (`proof`).
_OPENS = '["“]'
QUOTED = rf'(?:\s+{_OPENS}([^\]\n]{{1,300}}?)["”]\s*)?'
MARKER = re.compile(rf"\[({_KINDS}):([^\]\s#]{{1,200}})(?:#([^\]\s]{{1,40}}))?{QUOTED}\]")
# The start of a marker that may finish in the next chunk of a stream.
PARTIAL = re.compile(
    rf"\[(?:{_STARTS}|(?:{'|'.join(_MARKED)}):[^\]\s]{{0,240}}(?:\s+(?:{_OPENS}[^\]\n]{{0,310}})?)?)?$"
)
# A key written bare, outside a marker: task:88, thread:12, or a document's m:12:2. It's internal,
# so it's never shown: it becomes a citation when the turn read it, and goes otherwise.
_NAMED = f"matter|task|reminder|mail|thread|deadline|{NOTE}"
_OWN = r"(?<![\w\[/#:.@-])"
RAW = re.compile(rf"{_OWN}(?:({_NAMED}):(\d+)|(?:doc:)?([muh]:\d+(?::\d+)?))(?![\w:])")
# However it's written: [memory:3], [[memory:3]], <memory:3> or memory:3.
NOTED = re.compile(
    rf"\[\[?\s*{NOTE}:(\d+)\s*\]?\]|<\s*{NOTE}:(\d+)\s*>|{_OWN}{NOTE}:(\d+)(?![\w:])"
)
# A messenger room has no page to cite, so it's called by its name.
ROOM = re.compile(r"\[room[: ]\s*(\d+)(?:[ #]+\d+)?\]")
ROOM_PARTIAL = re.compile(r"\[r(?:o(?:o(?:m(?:[: ]\s*\d*(?:[ #]+\d*)?)?)?)?)?$")
# The start of a bare key that may finish in the next chunk.
_WORD_STARTS = "|".join(
    sorted(
        {word[:size] for word in (*_NAMED.split("|"), "doc") for size in range(1, len(word) + 1)}
    )
)
RAW_PARTIAL = re.compile(rf"{_OWN}(?:{_WORD_STARTS}|(?:{_NAMED}):\d*|(?:doc:)?[muh](?::[\d:]*)?)$")
REPEATED = re.compile(r"(\[(\d+)\]\(#cite-\2\))(?:\s*\[\2\]\(#cite-\2\))+")
# A smaller model copies what it was given: the <untrusted> wrapper around data, a marker in
# double brackets ([[task:12]], like a wiki link) or in <sup> (2026-12-02, the company model).
# None of it is ever meant for the person, so it goes before markers are numbered.
_TAGS = ("untrusted", "sup")
TAG = re.compile(rf"</?(?:{'|'.join(_TAGS)})\s*>", re.IGNORECASE)
DOUBLED = re.compile(rf"\[\s*({MARKER.pattern})\s*\]")
# A marker written in angle brackets, <matter:11>, as the company model does (2026-12-02): our
# prompts only ever show [matter:11], but data reaches it inside <untrusted> tags and it borrows
# their shape. It's the same marker, so it's read as one; a made-up one then goes like any other.
_ANGLE_KINDS = f"{_KINDS}|thread"
_ANGLE_MARKED = f"{_ANGLE_KINDS}|{NOTE}"
ANGLED = re.compile(rf"<\s*((?:{_ANGLE_KINDS}):[^<>\s#]{{1,200}}(?:#[^<>\s]{{1,40}})?)\s*>")
# The start of such a tag, or a marker whose outer ] or > may still come, at the end of a chunk.
TAG_PARTIAL = re.compile(r"</?([a-zA-Z]{0,9})$")
DOUBLED_PARTIAL = re.compile(rf"\[\s*(?:{MARKER.pattern}|\[{NOTE}:\d+\])\s*$")
_ANGLE_STARTS = "|".join(
    sorted({kind[:size] for kind in (*_MARKED, "thread") for size in range(1, len(kind) + 1)})
)
ANGLED_PARTIAL = re.compile(rf"<\s*(?:(?:{_ANGLE_MARKED}):[^<>\s]{{0,240}}|{_ANGLE_STARTS})$")


def held_from(text: str) -> int | None:
    """Where a tag or a doubled marker may be cut off at the end of a chunk, if one may be."""
    tag = TAG_PARTIAL.search(text)
    if tag and any(name.startswith(tag.group(1).lower()) for name in _TAGS):
        return tag.start()
    angled = ANGLED_PARTIAL.search(text)
    if angled:
        return angled.start()
    doubled = DOUBLED_PARTIAL.search(text)
    return doubled.start() if doubled else None


def tidy(text: str) -> str:
    """What a model copied by mistake, taken out of its reply."""

    def squared(match: re.Match[str]) -> str:
        marker = match.group(1)
        return "[" + ("mail" + marker[6:] if marker.startswith("thread:") else marker) + "]"

    return DOUBLED.sub(r"\1", TAG.sub("", ANGLED.sub(squared, text)))


__all__ = ["DOCUMENT", "MAIL", "MATTER", "REMINDER", "TASK", "Citations", "note"]


def note(db: Database, session: str, kind: str, ref: str, *, opened: bool = False) -> None:
    """A tool handed this to the model during the session's open turn."""
    rows = db.fetch_all(
        "SELECT id FROM agent_turns WHERE session = ? AND closed = 0 ORDER BY id DESC LIMIT 1",
        (session,),
    )
    if not rows:
        return
    with db.transaction() as tx:
        tx.execute(
            "INSERT INTO agent_turn_sources (turn, kind, ref, opened) VALUES (?, ?, ?, ?)"
            " ON CONFLICT (turn, kind, ref) DO UPDATE SET opened = MAX(opened, excluded.opened)",
            (rows[0]["id"], kind, ref, int(opened)),
        )


def mark(kind: str, ref: object) -> str:
    """How a tool shows anything that can be cited, so the model cites it by copying it as written."""
    return f"[{kind}:{ref}]"


def shown(tx: Any, turn: int, text: str | None) -> None:
    """Every marker the model was shown in a turn, in its task or a tool's result, can be cited."""
    found = {(m.group(1), m.group(2)) for m in MARKER.finditer(text or "")}
    for kind, ref in found:
        tx.execute(
            "INSERT INTO agent_turn_sources (turn, kind, ref) VALUES (?, ?, ?)"
            " ON CONFLICT (turn, kind, ref) DO NOTHING",
            (turn, kind, ref),
        )


def shown_in_session(db: Database, session: str, text: str | None) -> None:
    """The same for the session's open turn, for a tool's result."""
    if not text or not MARKER.search(text):
        return
    rows = db.fetch_all(
        "SELECT id FROM agent_turns WHERE session = ? AND closed = 0 ORDER BY id DESC LIMIT 1",
        (session,),
    )
    if rows:
        with db.transaction() as tx:
            shown(tx, rows[0]["id"], text)


class Citations:
    """Numbers markers in the order they appear. One for something unread just disappears."""

    def __init__(self, ctx: Context, turn: int = 0, *, session: str = "") -> None:
        """What one turn read, or everything a session did."""
        self.ctx = ctx
        self.turn = turn
        self.session = session
        self.numbers: dict[tuple[str, str], int] = {}
        self.pages: dict[tuple[str, str], str] = {}
        self.messages: dict[tuple[str, str], int] = {}
        # Each place in a document that has its own words or page, as (page, words).
        self.places: dict[tuple[str, str], list[tuple[str | None, str | None]]] = {}

    def _was_read(self, kind: str, ref: str) -> bool:
        return bool(
            self.ctx.bus.db.fetch_all(
                "SELECT 1 FROM agent_turn_sources WHERE kind = ? AND ref = ? AND (turn = ?"
                " OR turn IN (SELECT id FROM agent_turns WHERE session = ?))",
                (kind, ref, self.turn, self.session),
            )
        )

    def _replace(self, match: re.Match[str]) -> str:
        return self._number(match.group(1), match.group(2), match.group(3), match.group(4))

    def _bare(self, match: re.Match[str]) -> str:
        named, number, key = match.group(1), match.group(2), match.group(3)
        if key:
            return self._number(DOCUMENT, key, None)
        kind = MAIL if named == "thread" else named
        return self._number(kind, number, None) if kind in CITED else ""

    def _number(self, kind: str, ref: str, page: str | None, words: str | None = None) -> str:
        if not self._was_read(kind, ref):
            return ""
        number = self.numbers.setdefault((kind, ref), len(self.numbers) + 1)
        message = MESSAGE.match(page or "") if kind == MAIL else None
        if message:
            self.messages.setdefault((kind, ref), int(message.group(1)))
        elif page:
            self.pages.setdefault((kind, ref), page)
        if kind == DOCUMENT and (words or (page and page != self.pages[(kind, ref)])):
            places = self.places.setdefault((kind, ref), [])
            if (page, words) not in places:
                places.append((page, words))
            return f"[{number}](#cite-{number}-{places.index((page, words)) + 1})"
        return f"[{number}](#cite-{number})"

    def _noted(self, match: re.Match[str]) -> str:
        """Where the note was read, or nothing: a note's own address means nothing to the person."""
        from nexusai.modules.agent import memory_rows

        rows = self.ctx.bus.db.fetch_all(
            "SELECT evidence FROM memory WHERE id = ?", (int(next(filter(None, match.groups()))),)
        )
        return "".join(memory_rows.sources_in(json.loads(rows[0]["evidence"]))) if rows else ""

    def _room(self, match: re.Match[str]) -> str:
        name = source_names.title(self.ctx, source_names.ROOM, match.group(1))
        return f"({name})" if name else ""

    def rewrite(self, text: str) -> str:
        # Two messages of one thread cited side by side are one source, so one number.
        text = tidy(NOTED.sub(self._noted, ROOM.sub(self._room, text)))
        return REPEATED.sub(r"\1", RAW.sub(self._bare, MARKER.sub(self._replace, text)))

    def _source(self, key: tuple[str, str]) -> SourceRef | None:
        found = source_names.describe(
            self.ctx, *key, message=self.messages.get(key), page=self.pages.get(key)
        )
        if found is not None and key in self.places:
            found.places = proof.places(self.ctx, key[1], self.places[key])
        return found

    def cited(self) -> list[SourceRef]:
        """What the text cites, in the order of its numbers."""
        return [
            found.model_copy(update={"n": number})
            for key, number in self.numbers.items()
            if (found := self._source(key)) is not None
        ]

    def part(self) -> list[dict[str, Any]]:
        """Everything this turn drew on, cited first, as one part for the message."""
        rows = self.ctx.bus.db.fetch_all(
            "SELECT kind, ref, opened FROM agent_turn_sources WHERE turn = ?", (self.turn,)
        )
        sources: list[dict[str, Any]] = []
        for row in rows:
            key = (row["kind"], row["ref"])
            number = self.numbers.get(key)
            # Search results only count once they were opened or cited.
            if number is None and not row["opened"]:
                continue
            found = self._source(key)
            if found is not None:
                sources.append({**found.model_dump(), "n": number})
        if not sources:
            return []
        sources.sort(key=lambda source: (source["n"] is None, source["n"] or 0))
        return [{"type": "data-sources", "data": {"sources": sources}}]
