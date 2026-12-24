"""Draws a file's pages as pictures, with where each line of text is. Run by draw_worker."""

import base64
import io
import zipfile
from ctypes import byref, c_int
from pathlib import Path
from typing import Any

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c
from PIL import Image, ImageOps

PICTURES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".tif", ".tiff"}
OFFICE = {".pptx", ".pptm", ".docx", ".docm", ".xlsx", ".xlsm"}
# Office can save a small picture of the first page or slide inside the file.
SAVED_PICTURES = ("docProps/thumbnail.jpeg", "docProps/thumbnail.jpg", "docProps/thumbnail.png")
MOST_PAGES = 2000
# Finding the page a word is on stops here, so a book doesn't hold up its picture.
SEARCHED_PAGES = 200
MOST_MARKS = 100
# A page's own units, finer than any screen, so boxes don't lose their place to rounding.
FINE = 20_000
TALLEST = 4  # times the width; a long receipt is cut there rather than drawn as a thread


def _encoded(picture: Image.Image) -> str:
    out = io.BytesIO()
    picture.convert("RGB").save(out, "JPEG", quality=85)
    return base64.b64encode(out.getvalue()).decode()


def _box(page: Any, rect: tuple[float, float, float, float]) -> list[float]:
    """Left, top, width and height as parts of the page as it's seen, turned or cropped."""
    left, bottom, right, top = rect
    xs, ys = [], []
    for x, y in ((left, top), (right, bottom)):
        across, down = c_int(), c_int()
        pdfium_c.FPDF_PageToDevice(page, 0, 0, FINE, FINE, 0, x, y, byref(across), byref(down))
        xs.append(across.value / FINE)
        ys.append(down.value / FINE)
    return [round(value, 5) for value in (min(xs), min(ys), abs(xs[0] - xs[1]), abs(ys[0] - ys[1]))]


def _marks(page: Any, text: Any, phrases: list[str]) -> list[list[float]]:
    """Where the words are. The whole phrase if it's there, otherwise each word."""
    marks: list[list[float]] = []
    for phrase in phrases:
        search = text.search(phrase)
        while (found := search.get_next()) and len(marks) < MOST_MARKS:
            for index in range(text.count_rects(*found)):
                marks.append(_box(page, text.get_rect(index)))
        search.close()
        if marks and " " in phrase:
            break
    return marks


def _has(document: Any, index: int, phrase: str) -> bool:
    text = document[index].get_textpage()
    return text.search(phrase).get_next() is not None


def _page_with(document: Any, phrases: list[str]) -> int:
    for phrase in phrases:
        for index in range(min(len(document), SEARCHED_PAGES)):
            if _has(document, index, phrase):
                return index
    return 0


def _pdf(
    data: bytes, page: int | None, count: int, width: int, phrases: list[str]
) -> dict[str, Any]:
    document = pdfium.PdfDocument(data)
    document.init_forms()
    total = min(len(document), MOST_PAGES)
    first = _page_with(document, phrases) if page is None else page
    drawn = []
    for index in range(first, min(first + count, total)):
        sheet = document[index]
        text = sheet.get_textpage()
        scale = width / sheet.get_width()
        lines = []
        for rect in range(text.count_rects()):
            box = text.get_rect(rect)
            said = text.get_text_bounded(*box).strip()
            if said:
                lines.append({"box": _box(sheet, box), "text": said})
        drawn.append(
            {
                "page": index,
                "picture": _encoded(sheet.render(scale=scale).to_pil()),
                "lines": lines,
                "marks": _marks(sheet, text, phrases),
            }
        )
    return {
        "first": first,
        "sizes": [list(document.get_page_size(index)) for index in range(total)],
        "pages": drawn,
    }


def _picture(data: bytes, width: int) -> dict[str, Any]:
    with Image.open(io.BytesIO(data)) as opened:
        # A large photo is read small to start with, which is most of the time it takes.
        opened.draft("RGB", (width, width * TALLEST))
        turned = ImageOps.exif_transpose(opened)
        turned.thumbnail((width, width * TALLEST))
        clear = turned.convert("RGBA")
    flat = Image.new("RGB", clear.size, "white")
    flat.paste(clear, mask=clear)
    page = {"page": 0, "picture": _encoded(flat), "lines": [], "marks": []}
    return {"first": 0, "sizes": [list(flat.size)], "pages": [page]}


def draw(
    name: str, data: bytes, page: int | None, count: int, width: int, phrases: list[str]
) -> dict[str, Any] | None:
    """The pages from `page`, or from the first with the words. None if it has no picture."""
    suffix = Path(name).suffix.lower()
    if suffix == ".pdf":
        return _pdf(data, page, count, width, phrases)
    if suffix in PICTURES:
        return _picture(data, width)
    if suffix in OFFICE:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            saved = next((item for item in SAVED_PICTURES if item in archive.namelist()), None)
            if saved and archive.getinfo(saved).file_size < 10_000_000:
                return _picture(archive.read(saved), width)
    return None
