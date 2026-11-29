"""The one door to the web: search, news and reading a page, through DuckDuckGo.

Everything an agent asks of the web goes through here, so another provider is one change in one
file. What comes back is from outside, so the tools mark it untrusted, like mail.
"""

import os
import time
from dataclasses import dataclass
from typing import Any, Literal

import structlog
from ddgs import DDGS
from ddgs.exceptions import RatelimitException, TimeoutException

from nexusai.modules.agent import results

# DuckDuckGo, as asked (2026-11-27). The library would otherwise mix in other engines.
log = structlog.get_logger()

BACKEND = "duckduckgo"
TIMEOUT_SECONDS = 10
# Results in one page of a search.
PAGE_SIZE = 10
Since = Literal["day", "week", "month"]
_SINCE = {"day": "d", "week": "w", "month": "m"}
# Pages a session's own searches showed, by session. Only these, or a link in the person's own
# message, can be opened: a link in an email could carry private data out in its address.
shown: dict[str, set[str]] = {}


@dataclass(frozen=True)
class Found:
    title: str
    url: str
    snippet: str
    date: str = ""
    source: str = ""


class WebUnavailable(Exception):
    """The web couldn't be reached or refused, with the cause the agent is told."""

    def __init__(self, cause: results.Cause, said: str) -> None:
        super().__init__(said)
        self.cause = cause
        self.said = said


def _client() -> DDGS:
    # A company network's proxy, when there is one.
    proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
    return DDGS(proxy=proxy, timeout=TIMEOUT_SECONDS)


# DuckDuckGo often turns away the first call or two from a new client, or is slow to answer: a
# search that failed and then worked when asked again by hand (2026-11-29). So it's tried this many
# times, with a short pause, before the agent hears it failed.
TRIES = 3
PAUSE_SECONDS = 1.0


def _call(work: Any) -> Any:
    for attempt in range(1, TRIES + 1):
        try:
            return work()
        except (RatelimitException, TimeoutException) as error:
            log.info("web_retry", attempt=attempt, error=f"{type(error).__name__}: {error}")
            if attempt == TRIES:
                cause: results.Cause = (
                    "limit" if isinstance(error, RatelimitException) else "timed_out"
                )
                raise WebUnavailable(cause, f"DuckDuckGo said: {error}") from error
        except Exception as error:
            # The real error, as decided 2026-11-28; a dropped connection is worth one more try.
            log.warning("web_failed", attempt=attempt, error=f"{type(error).__name__}: {error}")
            if attempt == TRIES:
                raise WebUnavailable("unavailable", f"{type(error).__name__}: {error}") from error
        time.sleep(PAUSE_SECONDS * attempt)
    raise AssertionError("unreachable")


def search(query: str, page: int = 1) -> list[Found]:
    rows = _call(
        lambda: _client().text(query, backend=BACKEND, max_results=PAGE_SIZE, page=max(page, 1))
    )
    return [
        Found(str(r.get("title", "")), str(r.get("href", "")), str(r.get("body", ""))) for r in rows
    ]


def news(query: str, page: int = 1, since: Since | None = None) -> list[Found]:
    options: dict[str, Any] = {"backend": BACKEND, "max_results": PAGE_SIZE, "page": max(page, 1)}
    if since:
        options["timelimit"] = _SINCE[since]
    rows = _call(lambda: _client().news(query, **options))
    return [
        Found(
            str(r.get("title", "")),
            str(r.get("url", "")),
            str(r.get("body", "")),
            str(r.get("date", ""))[:10],
            str(r.get("source", "")),
        )
        for r in rows
    ]


def read(url: str) -> str:
    """A page's text, as Markdown."""
    page = _call(lambda: _client().extract(url, fmt="text_markdown"))
    content = page.get("content", "")
    return content.decode("utf-8", "replace") if isinstance(content, bytes) else str(content)
