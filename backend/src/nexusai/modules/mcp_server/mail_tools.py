"""The mail tools another agent gets: reading only. What each may read is `mail/scope.py`'s
decision, never made here; masking, the limits and the log are the door's (`module.py`)."""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from nexusai.contracts.mail import SearchMail
from nexusai.kernel.module import Context
from nexusai.modules.agent import clock, paging, summaries
from nexusai.modules.documents import module as documents
from nexusai.modules.mail import scope, store
from nexusai.modules.mail.scope import Reach

# SearchMail takes at most 500, which this many pages stay inside.
MOST_SEARCH_PAGES = 24
DATE = r"^\d{4}-\d{2}-\d{2}$"
PEOPLE_SHOWN = 20
STANDS = {"waiting_on_you": "waiting on the person", "waiting_on_others": "waiting on others"}


class Refused(Exception):
    """What the agent asked can't be done as asked. The message says what to do instead."""


@dataclass
class Answer:
    """Pieces are masked one by one, so one that can't be shared doesn't take the rest with it."""

    pieces: list[str]
    results: int
    note: str = ""
    opened: list[int] = field(default_factory=list)
    separator: str = "\n"
    # For a long text read in parts: where to start, and what the next call must repeat.
    offset: int | None = None
    again: str = ""
    tool: str = "read_thread"


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ListFolders(Args):
    pass


class ListMail(Args):
    folder: str | None = Field(
        default=None, description="A folder from list_folders. Empty lists all the mail."
    )
    page: int = Field(default=1, ge=1, le=100_000, description="Which page, 20 at a time.")


class SearchMailArgs(Args):
    query: str = Field(
        default="",
        max_length=500,
        description='Words to find. "Quotes" find an exact phrase. from:, to:, subject: and'
        " is:unread also work. OR doesn't: search again for the other word.",
    )
    newest_first: bool = Field(
        default=False,
        description="true for the latest email about something: only emails with every word,"
        " newest first. false for the best match first.",
    )
    sender: str | None = Field(
        default=None, max_length=320, description="Part of who it's from: name or address."
    )
    after: str | None = Field(
        default=None, pattern=DATE, description="On or after this date, as YYYY-MM-DD."
    )
    before: str | None = Field(
        default=None, pattern=DATE, description="Before this date, as YYYY-MM-DD."
    )
    folder: str | None = Field(
        default=None, description="A folder from list_folders. Empty searches all the mail."
    )
    page: int = Field(
        default=1, ge=1, le=MOST_SEARCH_PAGES, description="Which page, 20 at a time."
    )


class ReadThread(Args):
    thread_id: int = Field(description="The conversation's number, from a list or search.")
    offset: int = Field(
        default=0, ge=0, description="Where to start, in characters. The answer gives the next."
    )


class ReadAttachment(Args):
    file: str = Field(
        pattern=r"^\d{1,12}:\d{1,12}$",
        description="The file's number, as read_thread gives it: 12:3 for [file 12:3].",
    )
    offset: int = Field(
        default=0, ge=0, description="Where to start, in characters. The answer gives the next."
    )


@dataclass(frozen=True)
class Tool:
    description: str
    arguments: type[BaseModel]
    run: Callable[[Context, Reach, Any], Answer]


def one_line(text: str) -> str:
    return " ".join(text.split())


def _folder(within: Reach, name: str | None) -> scope.Part | None:
    if not name:
        return None
    found = scope.inside(within, name)
    if found is None:
        # Not repeated back: a masked value in it has been put back by now.
        raise Refused("There's no folder with that name. See list_folders.")
    return found


def _standing(card: scope.Card) -> list[str]:
    return [
        *(["important"] if card.importance == "high" else []),
        *([STANDS[card.status]] if card.status in STANDS else []),
    ]


def _summaries(ctx: Context, within: Reach, cards: list[scope.Card]) -> dict[int, str]:
    """What NexusAI made of each conversation it was judged on whole. One with emails left out
    has none, since the summary may tell of them."""
    found = summaries.newest(ctx, [card.id for card in cards if card.status is not None])
    if not within.attachments:
        for thread, text in found.items():
            for name in scope.thread_file_names(ctx.bus.db, thread):
                text = text.replace(name, "an attachment")
            found[thread] = text
    return found


def _lines(
    ctx: Context, within: Reach, threads: list[int], excerpts: dict[int, str] | None = None
) -> list[str]:
    cards = scope.cards(ctx.bus.db, within, threads)
    said = _summaries(ctx, within, cards)
    lines = []
    for card in cards:
        emails = "1 email" if card.emails == 1 else f"{card.emails} emails"
        parts = [
            f"[{card.id}] {clock.local(card.date)}",
            card.subject or "(no subject)",
            f"from {card.sender}",
            f"{emails}, {card.unread} unread" if card.unread else emails,
            *card.folders,
            *_standing(card),
            *(["has attachments"] if card.has_attachments else []),
            *([f"summary: {said[card.id]}"] if card.id in said else []),
            (excerpts or {}).get(card.id) or card.snippet,
        ]
        lines.append(" | ".join(one_line(part) for part in parts if part))
    return lines


def list_folders(ctx: Context, within: Reach, _: ListFolders) -> Answer:
    shared, total = scope.shared_folders(ctx.bus.db, within)
    places = scope.shared_places(ctx.bus.db, within)
    return Answer(
        pieces=[
            f"All the mail you can read: {total} conversations",
            *(
                f"{folder.name}{f' (in {folder.parent})' if folder.parent else ''}: {folder.count}"
                for folder in shared
            ),
            *(f"{name}: {count}" for name, count in places),
        ],
        results=len(shared) + len(places),
    )


def list_mail(ctx: Context, within: Reach, asked: ListMail) -> Answer:
    folder = _folder(within, asked.folder)
    size = paging.LIST_SIZE
    threads, total = scope.listing(ctx.bus.db, within, folder, (asked.page - 1) * size, size)
    lines = _lines(ctx, within, threads)
    if not lines:
        return Answer(["No more mail here." if asked.page > 1 else "No mail here."], 0)
    more = asked.page * size < total
    note = paging.page_note("list_mail", asked.page, len(lines), more, total)
    return Answer(lines, len(lines), note)


def search_mail(ctx: Context, within: Reach, asked: SearchMailArgs) -> Answer:
    query = store.with_operators(
        SearchMail(
            query=asked.query,
            sender=asked.sender,
            date_from=asked.after,
            date_to=asked.before,
            limit=paging.wanted(asked.page),
        )
    )
    folder = _folder(within, asked.folder or query.category)
    found = scope.search(ctx.bus.db, within, query, folder, newest=asked.newest_first)
    hits, more = paging.window(found, asked.page)
    lines = _lines(ctx, within, [thread for thread, _ in hits], dict(hits))
    if not lines:
        return Answer(["Nothing found. Try fewer or other words."], 0)
    return Answer(lines, len(lines), paging.page_note("search_mail", asked.page, len(lines), more))


def read_thread(ctx: Context, within: Reach, asked: ReadThread) -> Answer:
    cards = scope.cards(ctx.bus.db, within, [asked.thread_id])
    emails = scope.emails(ctx.bus.db, within, asked.thread_id)
    if not cards or not emails:
        raise Refused(f"There's no conversation {asked.thread_id}.")
    card = cards[0]
    said = _summaries(ctx, within, cards)
    about = [*card.folders, *_standing(card)]
    head = [
        f"Conversation {card.id}: {one_line(card.subject)}",
        *([" | ".join(about)] if about else []),
        *([f"NexusAI's summary: {one_line(said[card.id])}"] if card.id in said else []),
        "Newest first.",
    ]
    pieces = ["\n".join(head)]
    for email in emails:
        lines = [f"From: {email.sender}", f"Date: {clock.local(email.date)}"]
        for label, people in (("To", email.to), ("Cc", email.cc)):
            if people:
                rest = len(people) - PEOPLE_SHOWN
                shown = ", ".join(people[:PEOPLE_SHOWN]) + (f" and {rest} more" if rest > 0 else "")
                lines.append(f"{label}: {shown}")
        if email.files:
            named = (f"{file.name} [file {file.message}:{file.part}]" for file in email.files)
            lines.append(f"Attached: {', '.join(named)}")
        pieces.append("\n".join([*lines, "", email.text]))
    return Answer(
        pieces,
        len(emails),
        opened=[card.id],
        separator="\n\n---\n\n",
        offset=asked.offset,
        again=f"thread_id={card.id}",
    )


def read_attachment(ctx: Context, within: Reach, asked: ReadAttachment) -> Answer:
    message, part = map(int, asked.file.split(":"))
    found = scope.file(ctx.bus.db, within, message, part)
    if found is None:
        raise Refused(f"There's no file {asked.file}. read_thread gives a conversation's files.")
    file, thread = found
    if file.risky:
        raise Refused("NexusAI doesn't open this kind of file, since it can run something.")
    text, reason = documents.part_read(ctx, message, part)
    # Written for the person, whose own AI can also look at pictures. Here there are only words.
    reason = (reason or "").split(" The AI can")[0]
    if not text:
        why = reason or "No text was found in this file."
        return Answer([f"File: {one_line(file.name)}", f"[Nothing to read: {why}]"], 0)
    note = f"[Not all of it is here: {reason}]" if reason else ""
    return Answer(
        ["\n".join([f"File: {one_line(file.name)}", *([note] if note else [])]), text],
        1,
        opened=[thread],
        separator="\n\n",
        offset=asked.offset,
        again=f'file="{asked.file}"',
        tool="read_attachment",
    )


TOOLS = {
    "list_folders": Tool(
        "List the person's mail folders you can read, with how many conversations each has. Use it"
        " to get a folder's exact name for list_mail or search_mail.",
        ListFolders,
        list_folders,
    ),
    "list_mail": Tool(
        "List the person's email conversations, newest first, in one folder or in all the mail: for"
        " what's new. To find something, use search_mail. Each line starts with the number"
        " read_thread takes, and may say it's important, who it's waiting on, and a summary.",
        ListMail,
        list_mail,
    ),
    "search_mail": Tool(
        "Find the person's email conversations by words, sender, dates or folder. Best match first,"
        " or newest first for the latest about something. Each line starts with the number"
        " read_thread takes.",
        SearchMailArgs,
        search_mail,
    ),
    "read_thread": Tool(
        "Read the full emails of one conversation, newest first, with who sent them and to whom."
        " Use it before you answer from a conversation. A long one comes in parts.",
        ReadThread,
        read_thread,
    ),
}
# Offered beside those only with the attachments switch on.
FILE_TOOLS = {
    "read_attachment": Tool(
        "Read the text of a file attached to an email, such as a PDF, Word or Excel file. Its"
        " number comes from read_thread. A long one comes in parts. Scans and pictures have no"
        " text to give.",
        ReadAttachment,
        read_attachment,
    ),
}
