"""The document tools another agent gets: Posty's own, by the same names and inputs, and reading
only. The person's documents are all there; a file from an email only if `mail/scope.py` lets its
email be read."""

from pydantic import Field

from nexusai.kernel.module import CommandError, Context
from nexusai.modules.agent import citations, kinds, paging, pictures, tools
from nexusai.modules.documents import module as documents
from nexusai.modules.mail import scope
from nexusai.modules.mail.scope import Reach
from nexusai.modules.mcp_server.mail_tools import Answer, Args, Refused, Tool, one_line


class ListDocuments(Args):
    query: str = Field(
        default="",
        max_length=500,
        description="Words to look for in names and text. Empty lists recent ones.",
    )
    page: int = Field(default=1, ge=1, le=100_000, description="Which page, 20 at a time.")


class ReadDocument(Args):
    key: str = Field(
        max_length=100, description="The document's marker, as shown, such as [doc:m:123:2]."
    )
    offset: int = paging.offset_field()
    pages: list[int] | None = Field(
        default=None,
        max_length=pictures.PAGES_AT_ONCE,
        description="Page numbers of a PDF to see as pictures, at most 5: for a chart, a stamp, "
        "handwriting or the layout. Pages with no words are shown without asking.",
    )


def list_documents(ctx: Context, within: Reach, asked: ListDocuments) -> Answer:
    found = documents.shared(ctx, asked.query, scope.messages(within))
    shown, more = paging.window(found, asked.page)
    if not shown:
        return Answer(["No more documents." if asked.page > 1 else "No documents found."], 0)
    lines = [
        " | ".join(
            one_line(part)
            for part in (
                f"{citations.mark(citations.DOCUMENT, row.key)} {row.name}",
                row.date[:10],
                f"attached by {row.sender}" if row.sender else row.folder,
            )
            if part
        )
        for row in shown
    ]
    note = paging.page_note("list_documents", asked.page, len(lines), more, len(found))
    return Answer(lines, len(lines), note)


def read_document(ctx: Context, within: Reach, asked: ReadDocument) -> Answer:
    key = kinds.key_of(asked.key)
    opened = []
    if not key.startswith(("u:", "h:")):
        found = scope.file(ctx.bus.db, within, key) if within.opens_mail else None
        if found is None:
            raise Refused(f"There's no document {key}. See list_documents.")
        opened = [found[1]]
    try:
        said, text, refs = tools.document_read(ctx, key, asked.offset, asked.pages)
    except (CommandError, ValueError) as error:
        raise Refused(f"There's no document {key}. See list_documents.") from error
    drawn = pictures.open_all(ctx, refs)
    said += [note.format(key=ref) for ref, (_, note) in drawn.items() if note]
    return Answer(
        [text] if text else [],
        1 if text or drawn else 0,
        opened=opened,
        offset=asked.offset if text else None,
        again=f'key="{key}"',
        tool="read_document",
        before="\n".join(said),
        pictures=[picture for picture, _ in drawn.values() if picture],
    )


TOOLS = {
    "list_documents": Tool(
        "Find or list the person's documents, newest first: their own files, and those attached to"
        " email you may read. With words, the best match first. Each line starts with the marker"
        " read_document takes.",
        ListDocuments,
        list_documents,
    ),
    "read_document": Tool(
        "Read a document or an email's attachment, such as a PDF, Word or Excel file, by the marker"
        " list_documents or read_thread gives. A long one comes in parts. Pictures and scanned"
        " pages are shown to you.",
        ReadDocument,
        read_document,
    ),
}
