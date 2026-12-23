"""Pictures on their way to a model that sees them. A chat saves only which document was attached;
the picture is read when a call is sent. A browser screenshot is kept in memory, never on disk."""

import base64
from dataclasses import replace
from functools import lru_cache
from io import BytesIO
from pathlib import Path

import structlog
from PIL import Image, ImageOps

from nexusai.kernel.module import Context
from nexusai.modules.agent.providers import Message, Picture
from nexusai.modules.documents.module import FILE_TYPES, document_file

log = structlog.get_logger()

# As many as tool results are kept (context.tool_results.keep_recent), about 1,120 tokens each.
ATTACHED_SENT = 3
LONGEST_SIDE = 2048
# Three of these, encoded, stay under Google's 20 MB for one request.
LARGEST = 4_000_000
SCREENS_KEPT = 20

CANT_SEE = "[This model can't see pictures, so picture {key} wasn't shown. Say so if it matters.]"
CANT_SEE_SCREEN = "[This model can't see pictures, so work from the page's text.]"
NOT_SENT_SCREEN = "[Not shown: a masking rule is set to Block, and a picture can't be checked.]"
OLDER = "[Picture {key} isn't shown again. If it's needed, ask the person to attach it again.]"
UNREADABLE = "[Picture {key} couldn't be opened, so you haven't seen it. Tell the person.]"
UNREADABLE_SCREEN = "[The screenshot couldn't be opened. Work from the page's text.]"

# Each chat's newest screenshot, with the tool call it answered. Only the newest is ever sent.
_screens: dict[str, tuple[str, bytes]] = {}


def is_picture(name: str) -> bool:
    return Path(name).suffix.lower().lstrip(".") in FILE_TYPES["image"]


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


def _attached(ctx: Context, key: str) -> Picture | None:
    try:
        found = document_file(ctx, key)
    except OSError:
        return None
    return _opened(found[1]) if found else None


def added(
    ctx: Context, session: str | None, messages: list[Message], *, sees: bool, screens: bool
) -> list[Message]:
    """The messages with their pictures, newest first until there are enough. What isn't shown is
    said in words, so the model doesn't guess at it."""
    call, screen = _screens.get(session or "", ("", b""))
    left = ATTACHED_SENT
    out: list[Message] = []
    for message in reversed(messages):
        found: list[Picture] = []
        notes: list[str] = []
        for key in reversed(message.picture_keys):
            if not sees:
                notes.append(CANT_SEE.format(key=key))
            elif not left:
                notes.append(OLDER.format(key=key))
            elif picture := _attached(ctx, key):
                left -= 1
                found.append(picture)
            else:
                notes.append(UNREADABLE.format(key=key))
        if call and message.tool_call_id == call:
            if not sees:
                notes.append(CANT_SEE_SCREEN)
            elif not screens:
                notes.append(NOT_SENT_SCREEN)
            elif picture := _opened(screen):
                found.append(picture)
            else:
                notes.append(UNREADABLE_SCREEN)
        if found or notes:
            text = "\n".join([*notes[::-1], message.text])
            message = replace(message, text=text, pictures=found[::-1])  # noqa: PLW2901
        out.append(message)
    return out[::-1]
