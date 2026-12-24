"""Reads one file's text in its own process, so a hostile or broken file can't hang the app."""

import json
import sys
from dataclasses import asdict
from typing import TextIO

from nexusai.modules.mail.extract import extract_detail

MEMORY_LIMIT_BYTES = 2 * 1024**3


def limit_memory() -> None:
    try:
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (MEMORY_LIMIT_BYTES, MEMORY_LIMIT_BYTES))
    except ImportError, ValueError, OSError:
        # Not every system allows this, and the time limit still applies.
        pass


def answer_only() -> TextIO:
    """Where the answer goes. Log lines printed among it made a damaged file's reason unreadable."""
    out, sys.stdout = sys.stdout, sys.stderr
    return out


def main() -> None:
    limit_memory()
    out = answer_only()
    filename = sys.stdin.buffer.readline().decode("utf-8").strip()
    data = sys.stdin.buffer.read()
    out.write(json.dumps(asdict(extract_detail(filename, data))))


if __name__ == "__main__":
    main()
