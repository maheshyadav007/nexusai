"""Finds the words a model quoted in the document itself. Words that aren't there, or are there more
than once, give no lines: a wrong mark is worse than none."""

import re

from nexusai.contracts.agent import SourcePlace
from nexusai.contracts.documents import GetDocument
from nexusai.kernel.module import CommandError, Context
from nexusai.modules.documents.module import get_document

# How a text's pages and slides start (mail/readers.py).
PAGE = re.compile(r"^\[(?:Page|Slide) (\d+)\]$", re.M)
SHORTEST = 4
# How much of the lines around the words is shown on each side.
AROUND = 140


def _squeezed(text: str) -> tuple[str, list[int]]:
    """In small letters with single spaces, and where each letter was."""
    letters: list[str] = []
    places: list[int] = []
    for at, letter in enumerate(text):
        # Quotes, dashes and table lines are often copied in another form.
        plain = {"’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "—": "-"}.get(letter, letter)
        if plain.isspace() or plain == "|":
            if letters and letters[-1] != " ":
                letters.append(" ")
                places.append(at)
            continue
        for small in plain.lower():
            letters.append(small)
            places.append(at)
    return "".join(letters), places


def find(text: str, words: str) -> tuple[int, int] | None:
    """Where the words are, if they're there exactly once."""
    wanted = _squeezed(words)[0].strip(" .…")
    if len(wanted) < SHORTEST:
        return None
    squeezed, places = _squeezed(text)
    # Whole words only: "4 days" isn't proven by "14 days".
    found = list(re.finditer(rf"(?<!\w){re.escape(wanted)}(?!\w)", squeezed))
    if len(found) != 1:
        return None
    return places[found[0].start()], places[found[0].end() - 1] + 1


def _sections(text: str) -> list[tuple[int, int, int]]:
    """Each page's number, start and end."""
    marks = list(PAGE.finditer(text))
    ends = [mark.start() for mark in marks[1:]] + [len(text)]
    return [(int(m.group(1)), m.end(), end) for m, end in zip(marks, ends, strict=True)]


def _shown(text: str) -> str:
    """Its own lines, with a table's bars as dots. The spaces beside the words are kept."""
    text = re.sub(r"[^\S\n]*\|[\s|]*(?:-{3}[\s|-]*)?", " · ", text)
    return re.sub(r" ?\n\s*", "\n", re.sub(r"[^\S\n]+", " ", text))


def place(text: str, page: str | None, words: str | None) -> SourcePlace:
    """The page asked for, or the one the words are really on, with the words where they stand."""
    if not words:
        return SourcePlace(page=page)
    sections = _sections(text)
    number = re.search(r"\d+", page or "")
    asked = [s for s in sections if number and s[0] == int(number.group())]
    for start, end in [(s[1], s[2]) for s in asked] + [(0, len(text))]:
        found = find(text[start:end], words)
        if found is None:
            continue
        first, last = start + found[0], start + found[1]
        around = next((s for s in sections if s[1] <= first < s[2]), (0, 0, len(text)))
        before = text[max(around[1], first - AROUND) : first]
        after = text[last : min(around[2], last + AROUND)]
        # Cut mid-sentence, it starts and ends at a whole word.
        if first - AROUND > around[1]:
            before = before.partition(" ")[2]
        if last + AROUND < around[2]:
            after = after.rpartition(" ")[0]
        return SourcePlace(
            page=f"p{around[0]}" if around[0] else page,
            before=_shown(before).lstrip("\n ·"),
            words=_shown(text[first:last]),
            after=_shown(after).rstrip("\n ·"),
        )
    return SourcePlace(page=page)


def places(ctx: Context, key: str, asked: list[tuple[str | None, str | None]]) -> list[SourcePlace]:
    try:
        text = get_document(GetDocument(key=key), ctx).text  # type: ignore[attr-defined]
    except CommandError:
        text = ""
    return [place(text, page, words) for page, words in asked]
