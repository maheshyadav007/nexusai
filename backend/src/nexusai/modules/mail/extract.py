"""Pulls readable text out of documents. A bad file gives no text, never an error for the caller."""

import io
import json
import subprocess
import sys
import zipfile
from collections.abc import Sequence
from dataclasses import dataclass

import structlog

from nexusai.modules.mail.readers import OLE_BASED, READERS, ZIP_BASED

log = structlog.get_logger()
MAX_INPUT_BYTES = 50_000_000
# Raised when what's read from a file changes, so document vectors show as out of date.
EXTRACTOR_VERSION = 3
MAX_TEXT_CHARS = 1_000_000
ZIP_RATIO_LIMIT = 200
TEXT_TYPES = {
    "txt",
    "md",
    "log",
    "json",
    "xml",
    "eml",
    "yaml",
    "yml",
    "ini",
    "cfg",
    "toml",
    "py",
    "sql",
}
HTML_TYPES = {"html", "htm"}
IMAGE_TYPES = {"png", "jpg", "jpeg", "gif", "webp", "bmp", "tif", "tiff", "heic"}
# Enough of a file to tell text from something that isn't.
SNIFF_BYTES = 8192
# Password-protected Office files aren't zips at all, they're this older container.
OLE_HEADER = bytes.fromhex("d0cf11e0a1b11ae1")
WORKER_SECONDS = 120.0


def _safe_zip(data: bytes) -> bool:
    """Office files are zips. A zip that would grow enormously isn't opened."""
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        expanded = sum(item.file_size for item in archive.infolist())
    return expanded <= max(len(data), 1) * ZIP_RATIO_LIMIT


@dataclass(frozen=True)
class Extraction:
    """The text, and if there isn't any, why, in words for the person."""

    text: str
    status: str
    reason: str | None = None
    truncated: bool = False


def _decode(data: bytes) -> str:
    """Mail and files here are often not UTF-8. Korean Windows files are usually CP949."""
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", "replace")
    if data.startswith(b"\xef\xbb\xbf"):
        return data.decode("utf-8-sig", "replace")
    for encoding in ("utf-8", "cp949"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1")


def _html(data: bytes) -> str:
    import html
    import re

    text = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", _decode(data))
    text = re.sub(r"(?i)<(br|/p|/div|/tr|/li|/h[1-6])\s*/?>", "\n", text)
    return html.unescape(re.sub(r"<[^>]+>", " ", text))


def looks_like_text(data: bytes) -> bool:
    start = data[:SNIFF_BYTES]
    if start.startswith((b"\xff\xfe", b"\xfe\xff", b"\xef\xbb\xbf")):
        return True
    return b"\0" not in start


def _zip_listing(data: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return "\n".join(item.filename for item in archive.infolist() if not item.is_dir())


def _pdf_is_locked(data: bytes) -> bool:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    # Many are only marked encrypted, with an empty password that opens them.
    return bool(reader.is_encrypted and reader.decrypt("") == 0)


def _unread_pages(data: bytes, text: str) -> str | None:
    """Says which pages are pictures. Without it, a signed last page is missing and nobody knows."""
    from nexusai.modules.mail.pdf_pages import survey

    try:
        pages = survey(data).pictured
    except Exception as error:
        log.info("pdf_survey_failed", error=type(error).__name__)
        return None
    if not pages:
        return None
    if not text.strip():
        return "This is a scan. The AI can look at its pages, but search can't find words in them."
    one = len(pages) == 1
    return (
        f"{numbered(pages)} {'is a picture' if one else 'are pictures'}. The AI can look at"
        f" {'it' if one else 'them'}, but search can't find words in {'it' if one else 'them'}."
    )


def numbered(pages: Sequence[int]) -> str:
    """Page 4, or Pages 2, 5–9 and so on."""
    runs: list[list[int]] = []
    for page in sorted(pages):
        if runs and page == runs[-1][1] + 1:
            runs[-1][1] = page
        else:
            runs.append([page, page])
    shown = ", ".join(str(a) if a == b else f"{a}–{b}" for a, b in runs)
    return f"Page {shown}" if len(pages) == 1 else f"Pages {shown}"


def extract_detail(filename: str, data: bytes) -> Extraction:
    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if not data:
        return Extraction("", "empty", "This file is empty.")
    if len(data) > MAX_INPUT_BYTES:
        return Extraction("", "too_large", "This file is too large to read, but it's kept here.")
    if extension in IMAGE_TYPES:
        return Extraction(
            "",
            "image",
            "This is a picture. The AI can look at it, but search can't find words in it.",
        )
    reason: str | None = None
    try:
        if extension in ZIP_BASED and data.startswith(OLE_HEADER):
            return Extraction(
                "", "encrypted", "This file has a password, so its text can't be read."
            )
        if extension in ZIP_BASED and not _safe_zip(data):
            return Extraction(
                "", "failed", "This file would expand far too much, so it wasn't opened."
            )
        if extension == "pdf" and _pdf_is_locked(data):
            return Extraction(
                "", "encrypted", "This PDF has a password, so its text can't be read."
            )
        if extension in TEXT_TYPES:
            text = _decode(data)
        elif extension in HTML_TYPES:
            text = _html(data)
        elif extension == "zip":
            if not _safe_zip(data):
                return Extraction(
                    "", "failed", "This archive would expand far too much, so it wasn't opened."
                )
            text = _zip_listing(data)
        elif extension in READERS:
            text = READERS[extension](data)
            if extension == "pdf":
                reason = _unread_pages(data, text)
        elif looks_like_text(data):
            # Source code and config come in more kinds than any list, so the content decides.
            text = _decode(data)
        else:
            return Extraction(
                "", "unsupported", "This kind of file is kept, but its text can't be read."
            )
    except Exception as error:
        log.info("text_extraction_failed", extension=extension, error=type(error).__name__)
        if extension in OLE_BASED:
            return Extraction(
                "",
                "failed",
                f"This old .{extension} file couldn't be read. A newer format would fix that.",
            )
        return Extraction("", "failed", "This file looks damaged, so its text couldn't be read.")
    if not text.strip():
        if extension == "pdf":
            return Extraction("", "no_text", reason or "This PDF has no text.")
        return Extraction("", "no_text", "No text was found in this file.")
    if len(text) > MAX_TEXT_CHARS:
        return Extraction(
            text[:MAX_TEXT_CHARS],
            "ready",
            "Only the start of this file was read, because it's very long.",
            True,
        )
    return Extraction(text, "ready", reason)


def extract_text(filename: str, data: bytes) -> str:
    return extract_detail(filename, data).text


# Workers run on this Python as shipped: -I ignores the computer's PYTHONHOME, PYTHONPATH and
# user packages, which would otherwise load another version's files.
ISOLATED_PYTHON = (sys.executable, "-I", "-X", "utf8")


def extract_safely(filename: str, data: bytes, seconds: float = WORKER_SECONDS) -> Extraction:
    """In a separate process with a time limit, so one bad file costs only itself."""
    command = [*ISOLATED_PYTHON, "-m", "nexusai.modules.mail.extract_worker"]
    # A newline in a name would split the header. The name is only used for its ending.
    header = filename.replace("\n", " ").encode("utf-8") + b"\n"
    try:
        done = subprocess.run(
            command, input=header + data, capture_output=True, timeout=seconds, check=True
        )
        return Extraction(**json.loads(done.stdout))
    except subprocess.TimeoutExpired:
        return Extraction("", "failed", "This file took too long to read, so it was skipped.")
    except subprocess.CalledProcessError, ValueError, OSError:
        return Extraction("", "failed", "This file couldn't be read.")
