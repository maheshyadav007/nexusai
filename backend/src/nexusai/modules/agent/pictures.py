"""Pictures on their way to a model that sees them: attached in a chat, in mail and documents, and
the pages of a scan. A chat saves only which document, or which of its pages (`u:3#p2`); the picture
is read when a call is sent. A browser screenshot is kept in memory, never on disk."""

import base64
from dataclasses import replace
from functools import lru_cache
from io import BytesIO
from pathlib import Path

import structlog
from PIL import Image, ImageOps

from nexusai.kernel.module import CommandError, Context
from nexusai.modules.agent.providers import Message, Picture
from nexusai.modules.documents.module import document_file
from nexusai.modules.mail import pdf_pages
from nexusai.modules.mail.extract import IMAGE_TYPES, numbered

log = structlog.get_logger()

# As many as tool results are kept (context.tool_results.keep_recent), about 1,120 tokens each.
ATTACHED_SENT = 3
# Pages of a PDF shown with one answer, and in one call to the model.
PAGES_AT_ONCE = 5
PAGES_SENT = 10
LONGEST_SIDE = 2048
# Encoded, under Claude's 5 MB for a picture, and three under Google's 20 MB for a request.
LARGEST = 3_600_000
# Together, before encoding: under Google's 20 MB for a request once they're encoded.
ALL_LARGEST = 14_000_000
SCREENS_KEPT = 20

CANT_SEE = "[This model can't see pictures, so picture {key} wasn't shown. Say so if it matters.]"
CANT_SEE_SCREEN = "[This model can't see pictures, so work from the page's text.]"
OLDER = "[Picture {key} isn't shown again. If it's needed, open it with read_document.]"
HEIC = "[Picture {key} is a HEIC photo, which can't be opened here, so you haven't seen it. Tell the person a JPG or PNG would work.]"
FIRST_ONLY = (
    "[Only the first page of {key} is shown. The others can't be opened here: tell the person.]"
)
UNREADABLE = "[Picture {key} couldn't be opened, so you haven't seen it. Tell the person.]"
UNREADABLE_SCREEN = "[The screenshot couldn't be opened. Work from the page's text.]"

# Each chat's newest screenshot, with the tool call it answered. Only the newest is ever sent.
_screens: dict[str, tuple[str, bytes]] = {}


def is_picture(name: str) -> bool:
    return Path(name).suffix.lower().lstrip(".") in IMAGE_TYPES


def page_ref(key: str, page: int) -> str:
    return f"{key}#p{page}"


def beside(
    ctx: Context, key: str, name: str, asked: list[int] | None = None
) -> tuple[str, list[str]]:
    """What is shown as pictures beside a document's text, and the words telling the model so: a
    picture itself, the pages it `asked` for, or the pages of a PDF that have no words."""
    if is_picture(name):
        return f"[{key} is a picture, shown with this.]", [key]
    if Path(name).suffix.lower() != ".pdf":
        return ("[Only a PDF's pages can be shown as pictures.]" if asked else ""), []
    found = _file(ctx, key)
    pages = pdf_pages.survey_safely(found[1]) if found else None
    if pages is None:
        return ("[Its pages couldn't be opened as pictures.]" if asked else ""), []
    wanted = [n for n in dict.fromkeys(asked or pages.pictured) if 1 <= n <= pages.count]
    if not wanted:
        return (f"[It has {pages.count} pages.]" if asked else ""), []
    shown, left = wanted[:PAGES_AT_ONCE], wanted[PAGES_AT_ONCE:]
    # Each page's own marker, to copy.
    marked = ", ".join(f"[doc:{page_ref(key, page)}]" for page in shown)
    said = (
        f"[{numbered(shown)} of {pages.count}, shown to you as pictures in this order: {marked}."
        " Cite what you see on one with that page's marker. What you read as text is on the"
        " [Page n] above it, so cite that page instead."
    )
    if left:
        said += (
            f" {numbered(left)} not seen yet: read_document with pages={left[:PAGES_AT_ONCE]}"
            " shows the next ones. If you stop before the end, tell the person which you left out."
        )
    return said + "]", [page_ref(key, page) for page in shown]


def keep_screen(ctx: Context, session: str, call_id: str, data: bytes, since: float) -> None:
    """Holds a screenshot for the next model calls, and removes the browser server's own copy: it
    can show a signed-in page. One the agent saved under a name of its own isn't touched."""
    _screens.pop(session, None)
    _screens[session] = (call_id, data)
    while len(_screens) > SCREENS_KEPT:
        _screens.pop(next(iter(_screens)))
    for path in (ctx.config.home / "scratch" / "browser").glob("*-*"):
        looked_at = path.stem.startswith(("page-", "element-"))
        if looked_at and path.suffix in {".png", ".jpeg"} and path.stat().st_mtime >= since:
            path.unlink(missing_ok=True)


@lru_cache(maxsize=8)
def prepared(data: bytes) -> Picture:
    """Turned the right way up, shrunk and saved afresh, which drops hidden data such as where a
    photo was taken."""
    with Image.open(BytesIO(data)) as opened:
        kind = "JPEG" if opened.format == "JPEG" else "PNG"
        turned = ImageOps.exif_transpose(opened)
        turned.thumbnail((LONGEST_SIDE, LONGEST_SIDE))
        clear = turned.convert("RGBA")
    flat = Image.new("RGB", clear.size, "white")
    flat.paste(clear, mask=clear)

    def saved(form: str) -> Picture:
        out = BytesIO()
        flat.save(out, form)
        return Picture(f"image/{form.lower()}", base64.b64encode(out.getvalue()).decode())

    first = saved(kind)
    return first if first.size <= LARGEST else saved("JPEG")


def _opened(data: bytes | None) -> Picture | None:
    try:
        return prepared(data) if data else None
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as error:
        log.info("picture_unreadable", kind=type(error).__name__)
        return None


def _file(ctx: Context, key: str) -> tuple[str, bytes] | None:
    try:
        return document_file(ctx, key)
    except OSError, CommandError:
        return None


def _open_all(ctx: Context, refs: list[str]) -> dict[str, tuple[Picture | None, str]]:
    """Each picture, with what to say about it if anything. A file's pages are drawn together."""
    opened: dict[str, tuple[Picture | None, str]] = {}
    pages: dict[str, list[int]] = {}
    for ref in refs:
        key, _, page = ref.partition("#p")
        if page:
            pages.setdefault(key, []).append(int(page))
            continue
        found = _file(ctx, key)
        picture = _opened(found[1]) if found else None
        if picture is None:
            heic = found is not None and Path(found[0]).suffix.lower() == ".heic"
            opened[ref] = (None, HEIC if heic else UNREADABLE)
        else:
            opened[ref] = (picture, FIRST_ONLY if found and _has_more(*found) else "")
    for key, numbers in pages.items():
        found = _file(ctx, key)
        drawn = pdf_pages.draw_safely(found[1], numbers) if found else {}
        for number in numbers:
            data = drawn.get(number)
            opened[page_ref(key, number)] = (
                (Picture("image/jpeg", data), "") if data else (None, UNREADABLE)
            )
    return opened


def _has_more(name: str, data: bytes) -> bool:
    """A fax often comes as one TIFF of several pages."""
    if Path(name).suffix.lower() not in {".tif", ".tiff"}:
        return False
    with Image.open(BytesIO(data)) as picture:
        return getattr(picture, "n_frames", 1) > 1


def _chosen(messages: list[Message]) -> set[tuple[int, str]]:
    """Which are sent, by message: the newest, up to the limits for pictures and for pages."""
    pictures_left, pages_left = ATTACHED_SENT, PAGES_SENT
    chosen: set[tuple[int, str]] = set()
    seen: set[str] = set()
    for at in range(len(messages) - 1, -1, -1):
        for ref in reversed(messages[at].picture_keys):
            page = "#p" in ref
            # The same one asked for twice is sent once, where it was asked for last.
            if ref in seen or not (pages_left if page else pictures_left):
                continue
            seen.add(ref)
            chosen.add((at, ref))
            pages_left -= page
            pictures_left -= not page
    return chosen


def added(
    ctx: Context, session: str | None, messages: list[Message], *, sees: bool
) -> list[Message]:
    """The messages with their pictures, newest first until there are enough. What isn't shown is
    said in words, so the model doesn't guess at it."""
    call, screen = _screens.get(session or "", ("", b""))
    chosen = _chosen(messages) if sees else set()
    opened = _open_all(ctx, list(dict.fromkeys(ref for _, ref in sorted(chosen))))
    room = ALL_LARGEST
    out: list[Message] = []
    for at in range(len(messages) - 1, -1, -1):
        message = messages[at]
        found: list[Picture] = []
        # One line for all that go the same way: ten pages aren't ten notes.
        said: dict[str, list[str]] = {}
        for ref in reversed(message.picture_keys):
            if not sees:
                said.setdefault(CANT_SEE, []).append(ref)
                continue
            if (at, ref) not in chosen:
                said.setdefault(OLDER, []).append(ref)
                continue
            picture, note = opened[ref]
            if picture and picture.size > room:
                picture, note = None, OLDER
            if picture:
                room -= picture.size
                found.append(picture)
            if note:
                said.setdefault(note, []).append(ref)
        notes = [note.format(key=", ".join(refs[::-1])) for note, refs in said.items()]
        if call and message.tool_call_id == call:
            if not sees:
                notes.append(CANT_SEE_SCREEN)
            elif picture := _opened(screen):
                found.append(picture)
            else:
                notes.append(UNREADABLE_SCREEN)
        if found or notes:
            text = "\n".join([*notes, message.text])
            message = replace(message, text=text, pictures=found[::-1])
        out.append(message)
    return out[::-1]
