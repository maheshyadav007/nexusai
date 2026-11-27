"""Finding files by name or by what's inside them, under one folder, for the search_files tool.

It walks the folder itself rather than running a command, so it works the same on every computer
and never leaves the folder it was allowed. It stops after a while and says so, rather than tying
up a run on a whole disk.
"""

import os
import time
from dataclasses import dataclass
from pathlib import Path

MOST_SECONDS = 10.0
MOST_FILES = 20_000
# Larger files are rarely notes or text, and reading them would take the time from the rest.
MOST_TEXT_BYTES = 2 * 1024 * 1024
LINE_CHARS = 160
# Folders that hold tools and caches, not the person's files.
SKIPPED = {".git", "node_modules", ".venv", "__pycache__", ".cache", "$recycle.bin"}


@dataclass(frozen=True)
class Hit:
    path: Path
    line: int = 0
    text: str = ""

    def __str__(self) -> str:
        return f"{self.path}:{self.line}: {self.text}" if self.line else str(self.path)


def _text_in(path: Path, words: str) -> Hit | None:
    try:
        if path.stat().st_size > MOST_TEXT_BYTES:
            return None
        with path.open("rb") as file:
            data = file.read()
    except OSError:
        return None
    # A NUL byte means it isn't text, whatever its name says.
    if b"\0" in data[:8192]:
        return None
    for number, line in enumerate(data.decode("utf-8", "replace").splitlines(), start=1):
        if words in line.lower():
            return Hit(path, number, line.strip()[:LINE_CHARS])
    return None


def search(
    folder: Path, query: str, by: str, skip: frozenset[Path] = frozenset()
) -> tuple[list[Hit], bool]:
    """What matches, in path order, and whether it looked everywhere under the folder. Folders in
    `skip` are never entered, such as NexusAI's own system folder."""
    words = query.strip().lower()
    started = time.monotonic()
    hits: list[Hit] = []
    seen = 0
    for root, names, files in os.walk(folder, followlinks=False):
        names[:] = sorted(
            name
            for name in names
            if name.lower() not in SKIPPED and (Path(root) / name).resolve() not in skip
        )
        for name in sorted(files):
            seen += 1
            if seen > MOST_FILES or time.monotonic() - started > MOST_SECONDS:
                return hits, False
            path = Path(root) / name
            if by == "name":
                if words in name.lower():
                    hits.append(Hit(path))
            elif hit := _text_in(path, words):
                hits.append(hit)
    return hits, True
