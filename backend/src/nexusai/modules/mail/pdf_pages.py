"""Which pages of a PDF have no words to read, and those pages as pictures, for a model that sees.
The `_safely` ones run in a process of their own, so a hostile or broken file costs only itself."""

import base64
import hashlib
import io
import json
import subprocess
import sys
import threading
from collections import OrderedDict
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import structlog

log = structlog.get_logger()
WORKER_SECONDS = 60.0
# As large as an attached picture is sent.
LONGEST_SIDE = 2048
# A scanning app's stamp or a page number isn't the page's words.
FEW_WORDS = 60
# Finding them opens every page, so a very long file stops here.
MOST_PAGES = 2000
KEPT_BYTES = 48_000_000


@dataclass(frozen=True)
class Pages:
    count: int
    # The numbers of the pages that are pictures: scans, photos and drawn words.
    pictured: tuple[int, ...]


def survey(data: bytes) -> Pages:
    import pypdfium2 as pdfium
    from pypdfium2 import raw

    document = pdfium.PdfDocument(data)
    pictured = []
    for index in range(min(len(document), MOST_PAGES)):
        page = document[index]
        words = len("".join(page.get_textpage().get_text_bounded().split()))
        if words >= FEW_WORDS:
            continue
        drawn = {item.type for item in page.get_objects()}
        # With no words at all, anything drawn may be words as shapes. A blank page has nothing.
        if raw.FPDF_PAGEOBJ_IMAGE in drawn or (not words and drawn):
            pictured.append(index + 1)
    return Pages(len(document), tuple(pictured))


def draw(data: bytes, pages: Sequence[int]) -> dict[int, bytes]:
    import pypdfium2 as pdfium

    document = pdfium.PdfDocument(data)
    document.init_forms()
    drawn = {}
    for number in pages:
        if not 1 <= number <= len(document):
            continue
        page = document[number - 1]
        out = io.BytesIO()
        picture = page.render(scale=LONGEST_SIDE / max(page.get_size())).to_pil()
        picture.convert("RGB").save(out, "JPEG", quality=85)
        drawn[number] = out.getvalue()
    return drawn


def main() -> None:
    from nexusai.modules.mail.extract_worker import answer_only, limit_memory

    limit_memory()
    out = answer_only()
    pages = json.loads(sys.stdin.buffer.readline())
    data = sys.stdin.buffer.read()
    if pages is None:
        found = survey(data)
        answer: Any = [found.count, found.pictured]
    else:
        answer = {n: base64.b64encode(jpeg).decode() for n, jpeg in draw(data, pages).items()}
    out.write(json.dumps(answer))


# What was found and drawn before, by the file's own fingerprint: a run sends the same pages with
# every call. In memory only, like every picture.
_surveyed: OrderedDict[str, Pages | None] = OrderedDict()
_drawn: OrderedDict[tuple[str, int], str] = OrderedDict()
_lock = threading.Lock()


def _worker(data: bytes, pages: Sequence[int] | None) -> Any:
    from nexusai.modules.mail.extract import ISOLATED_PYTHON

    try:
        done = subprocess.run(
            [*ISOLATED_PYTHON, "-m", "nexusai.modules.mail.pdf_pages"],
            input=json.dumps(pages).encode() + b"\n" + data,
            capture_output=True,
            timeout=WORKER_SECONDS,
            check=True,
        )
        return json.loads(done.stdout)
    except (subprocess.SubprocessError, ValueError, OSError) as error:
        log.info("pdf_pages_failed", kind=type(error).__name__)
        return None


def survey_safely(data: bytes) -> Pages | None:
    """None when the file can't be opened."""
    file = hashlib.sha256(data).hexdigest()
    with _lock:
        if file in _surveyed:
            return _surveyed[file]
    found = _worker(data, None)
    answer = Pages(found[0], tuple(found[1])) if found else None
    with _lock:
        _surveyed[file] = answer
        while len(_surveyed) > 200:
            _surveyed.popitem(last=False)
    return answer


def draw_safely(data: bytes, pages: Sequence[int]) -> dict[int, str]:
    """Each page as a base64 JPEG. A page that can't be drawn is left out."""
    file = hashlib.sha256(data).hexdigest()
    with _lock:
        found = {n: _drawn[(file, n)] for n in pages if (file, n) in _drawn}
    missing = [n for n in pages if n not in found]
    if missing:
        made = _worker(data, missing) or {}
        with _lock:
            for number, picture in made.items():
                found[int(number)] = _drawn[(file, int(number))] = picture
            total = sum(len(picture) for picture in _drawn.values())
            while total > KEPT_BYTES:
                total -= len(_drawn.popitem(last=False)[1])
    return found


if __name__ == "__main__":
    main()
