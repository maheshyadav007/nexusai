"""The earlier mail quoted inside an email.

A reply repeats mail the conversation already has, so `own_text` leaves quotes out. A forward, or a
reply that brings someone in midway, quotes mail that's nowhere else. `kept` tells the two apart:
a quoted part stays unless the conversation has it already, as an email or in an earlier quote.
When it isn't sure it keeps the part, since reading something twice is better than missing it.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass, field

from nexusai.modules.mail.parse import QUOTE_STARTS, without_footer

LABEL = "[Earlier mail quoted in this email:]"
# The lines a mail program puts above what it quotes. One in a language that isn't here counts as
# the quoted email's words, so that part is kept.
HEADER = re.compile(
    r"^(From|Sender|Sent|Date|To|Cc|Bcc|Subject|Title|Reply-To|Importance|Attachments?"
    r"|보낸\s?사람|보낸\s?날짜|날짜|받는\s?사람|받은\s?사람|참조|제목|첨부(\s?파일)?"
    r"|Von|Gesendet|Datum|An|Betreff|De|Envoyé|À|Objet)\s*:",
    re.I,
)
# What's attached is said by the email itself, and only to those who may know.
FILES = re.compile(r"^(Attachments?|첨부(\s?파일)?)\s*:", re.I)
# "On Mon, 3 Jan 2026, Priya <priya@example.com>" with "wrote:" on the next line.
WRAPPED = re.compile(r"^([> ]*On\b[^\n]{5,120})\n[> ]*([^\n]{0,80}wrote:[ \t]*)$", re.I | re.M)
# Links and pictures are written differently by each mail program.
NOT_WORDS = re.compile(r"<[^<>]*>|\[cid:[^\]\n]{0,300}\]|https?://\S+")
# Fewer words than this are in any long email by chance, so they must be all of it.
ENOUGH_WORDS = 6


@dataclass
class _Piece:
    depth: int
    lines: list[str] = field(default_factory=list)
    body: list[str] = field(default_factory=list)


def _split(text: str) -> tuple[str, list[_Piece]]:
    """The email's own words, and each earlier email quoted in it."""
    own: list[str] = []
    pieces: list[_Piece] = []
    current: _Piece | None = None
    below = False
    for line in WRAPPED.sub(r"\1 \2", text).splitlines():
        marks = re.match(r"[>\s]*", line)
        depth = marks[0].count(">") if marks else 0
        bare = line.lstrip("> \t").rstrip() if depth else line.rstrip()
        stripped = bare.strip()
        starts = any(pattern.match(stripped) for pattern in QUOTE_STARTS)
        below = below or (starts and not depth)
        if not below and not depth:
            own.append(line)
            if stripped:
                current = None
            continue
        if current is None or (current.body and stripped and (starts or depth != current.depth)):
            current = _Piece(depth)
            pieces.append(current)
        if not current.body:
            current.depth = depth
        if not FILES.match(stripped):
            current.lines.append(bare)
        if stripped and not starts and not HEADER.match(stripped):
            current.body.append(stripped)
    return "\n".join(own), pieces


def _words(text: str) -> str:
    return " ".join(re.findall(r"\w+", NOT_WORDS.sub(" ", text).casefold()))


def _known(words: str, seen: Iterable[str]) -> bool:
    if words.count(" ") + 1 < ENOUGH_WORDS:
        return words in seen
    return any(f" {words} " in f" {text} " for text in seen)


def kept(
    messages: Iterable[tuple[int, str]], have: Iterable[str] = (), *, footers: bool = True
) -> dict[int, str]:
    """For each email of a conversation, given oldest first by id and whole text, the quoted mail
    that's nowhere else in it. `have` is more text the conversation has."""
    split = {identifier: _split(text or "") for identifier, text in messages}
    seen = {_words(text) for text in (*have, *(own for own, _ in split.values()))}
    found: dict[int, str] = {}
    for identifier, (_, pieces) in split.items():
        left: list[str] = []
        for piece in pieces:
            # With only header lines there's no body to look for, so they're looked for themselves.
            words = _words("\n".join(piece.body or piece.lines))
            if not words or _known(words, seen):
                continue
            seen.add(words)
            text = "\n".join(piece.lines)
            left.append((text if footers else without_footer(text)).strip())
        if left:
            found[identifier] = re.sub(r"\n{3,}", "\n\n", "\n\n".join(left))
    return found


def joined(own: str, quoted: str | None) -> str:
    """An email as an agent reads it."""
    return "\n\n".join(part for part in (own, f"{LABEL}\n{quoted}" if quoted else "") if part)
