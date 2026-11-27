"""One way for every reading tool to hand over a long answer in parts.

A small model that gets only the first part of something, with no way to ask for the rest, calls the
same tool again and gets the same part (seen nine times in one run). So every list takes a `page`
and every long text an `offset`, and the end of the answer says where it is and the exact next call.
"""

from collections.abc import Sequence
from typing import Any

from pydantic import Field

# Rows in one page of a list or a search.
LIST_SIZE = 20
# Characters in one part of a long text. Under the 20,000 every tool's answer is cut at, so the
# note saying how to read on is never what gets cut.
TEXT_SIZE = 18_000


def window[Item](items: Sequence[Item], page: int) -> tuple[list[Item], bool]:
    """This page of `items`, and whether there's another after it."""
    start = (max(page, 1) - 1) * LIST_SIZE
    return list(items[start : start + LIST_SIZE]), len(items) > start + LIST_SIZE


def wanted(page: int) -> int:
    """How many rows to fetch to fill this page and know whether there's another."""
    return max(page, 1) * LIST_SIZE + 1


def page_note(tool: str, page: int, shown: int, more: bool, total: int | None = None) -> str:
    """Where this page is, and how to get the next. Empty when one page holds it all."""
    page = max(page, 1)
    if not more and page == 1:
        return ""
    first = (page - 1) * LIST_SIZE + 1
    last = first + shown - 1
    of = f" of {total}" if total is not None else ""
    if not shown:
        return f"[Page {page} is past the end{of}. page=1 starts again.]"
    if more:
        return f"[Showing {first}–{last}{of}. {tool} with page={page + 1} for more.]"
    return f"[Showing {first}–{last}{of}, the last of them.]"


def part(text: str, offset: int, tool: str, how: str = "") -> str:
    """This part of a long text, with where it is and how to read the next part.

    `how` names the other arguments the next call needs, such as `path="notes.txt"`."""
    offset = max(offset, 0)
    if offset >= len(text) and text:
        return f"[Offset {offset} is past the end: it has {len(text):,} characters. offset=0 starts again.]"
    end = min(offset + TEXT_SIZE, len(text))
    chunk = text[offset:end]
    if offset == 0 and end == len(text):
        return chunk
    args = f"{how}, offset={end}" if how else f"offset={end}"
    if end < len(text):
        note = f"[Characters {offset:,}–{end:,} of {len(text):,}. {tool} with {args} for the next part.]"
    else:
        note = f"[Characters {offset:,}–{end:,} of {len(text):,}, the end.]"
    return f"{chunk}\n\n{note}"


def page_field() -> Any:
    return Field(
        default=1,
        ge=1,
        description="Which page, 20 at a time. The answer says when there's another.",
    )


def offset_field() -> Any:
    return Field(
        default=0,
        ge=0,
        description="Where to start, in characters. The answer gives the next offset.",
    )


def joined(lines: Sequence[str], note: str, separator: str = "\n") -> str:
    """The rows, then the note on where they are, if any."""
    body = separator.join(lines)
    return f"{body}\n{note}" if note and body else body or note
