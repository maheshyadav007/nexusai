"""Pages as pictures, drawn when they're first looked at and kept in memory while the app runs.
Never on disk: an attachment's page would be mail outside the encrypted database."""

import base64
import json
import subprocess
import threading
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import structlog

from nexusai.modules.mail.extract import ISOLATED_PYTHON

log = structlog.get_logger()
# Twice what the screen shows, so text is sharp: beside a line, and opened.
WIDTHS = {"small": 400, "large": 1440}
# Scrolling asks for one page at a time; starting the drawing costs more than the next pages.
AT_ONCE = {"small": 1, "large": 3}
WORKER_SECONDS = 30.0
# A long scan. Past this the browser's own reader still opens it.
LARGEST_FILE = 200_000_000
KEPT_BYTES = 96_000_000


@dataclass(frozen=True)
class Drawn:
    picture: bytes
    lines: list[dict[str, Any]]


@dataclass(frozen=True)
class Look:
    """Which page has the words, and how large every page is."""

    first: int
    sizes: list[tuple[float, float]]
    marks: dict[int, list[list[float]]]


Read = Callable[[], tuple[str, bytes] | None]
_kept: OrderedDict[tuple[str, str, int], Drawn] = OrderedDict()
_looks: OrderedDict[tuple[str, str, str, int | None], Look | None] = OrderedDict()
_lock = threading.Lock()
# Two at a time: running down a list mustn't start a process for every line passed.
_drawing = threading.BoundedSemaphore(2)


def _keep(file: str, size: str, look: dict[str, Any]) -> None:
    with _lock:
        for page in look["pages"]:
            _kept[(file, size, page["page"])] = Drawn(
                base64.b64decode(page["picture"]), page["lines"]
            )
        total = sum(len(item.picture) for item in _kept.values())
        while total > KEPT_BYTES and len(_kept) > 1:
            total -= len(_kept.popitem(last=False)[1].picture)


def look(file: str, size: str, page: int | None, phrases: list[str], read: Read) -> Look | None:
    """Draws the pages from `page`, or from the one with the words. `file` names the file and its
    version, so a changed file is drawn afresh. None when there's nothing to draw."""
    asked = (file, size, "\n".join(phrases), page)
    with _lock:
        if asked in _looks:
            known = _looks[asked]
            if known is None or (file, size, known.first) in _kept:
                return known
    with _drawing:
        with _lock:
            known = _looks.get(asked)
            if known is not None and (file, size, known.first) in _kept:
                return known
        found = _draw(read(), size, page, phrases)
    answer = None
    if found:
        _keep(file, size, found)
        answer = Look(
            found["first"],
            [(width, height) for width, height in found["sizes"]],
            {item["page"]: item["marks"] for item in found["pages"]},
        )
    with _lock:
        _looks[asked] = answer
        while len(_looks) > 500:
            _looks.popitem(last=False)
    return answer


def _draw(
    file: tuple[str, bytes] | None, size: str, page: int | None, phrases: list[str]
) -> dict[str, Any] | None:
    if file is None or not file[1] or len(file[1]) > LARGEST_FILE:
        return None
    asked = {
        "name": file[0],
        "page": page,
        "count": AT_ONCE[size],
        "width": WIDTHS[size],
        "phrases": phrases,
    }
    command = [*ISOLATED_PYTHON, "-m", "nexusai.modules.documents.draw_worker"]
    try:
        done = subprocess.run(
            command,
            input=json.dumps(asked).encode() + b"\n" + file[1],
            capture_output=True,
            timeout=WORKER_SECONDS,
            check=True,
        )
        found: dict[str, Any] | None = json.loads(done.stdout)
        return found if found and found["pages"] else None
    except (subprocess.SubprocessError, ValueError, OSError) as error:
        # Locked and broken files end here. They still open as text, or say why they can't.
        log.info("page_not_drawn", kind=type(error).__name__)
        return None


def drawn(file: str, size: str, page: int, read: Read) -> Drawn | None:
    with _lock:
        if found := _kept.get((file, size, page)):
            _kept.move_to_end((file, size, page))
            return found
    look(file, size, page, [], read)
    with _lock:
        return _kept.get((file, size, page))
