"""The one door to the web: search, news and reading a page, through several search engines.

Everything an agent asks of the web goes through here, so another provider is one change in one
file. What comes back is from outside, so the tools mark it untrusted, like mail.
"""

import os
import threading
import time
from dataclasses import dataclass
from typing import Any, Literal

import structlog
from ddgs import DDGS
from ddgs.exceptions import DDGSException, RatelimitException, TimeoutException

from nexusai.modules.agent import results

log = structlog.get_logger()

# Engines tried in turn until one has results. Chosen by test (2026-12-01, the person's rule: what
# always works is the default): DuckDuckGo found nothing in 16 tries and was dropped; no single
# engine passed every query, but this chain found results for 20 of 20 web searches. News engines
# differ, since some have no news search worth having.
TEXT_ENGINES = ("yahoo", "google", "yandex", "bing")
NEWS_ENGINES = ("google", "yandex", "brave", "bing", "yahoo")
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


# An engine that turns a search away often answers it a moment later, and several searches at once
# are what gets a client turned away. So searches go one at a time, and the whole chain is tried
# this many times before the agent hears it failed.
TRIES = 2
PAUSE_SECONDS = 1.0
_one_at_a_time = threading.Lock()


def _call(work: Any) -> Any:
    """For one request with no engine to choose (reading a page)."""
    return _chain(("",), lambda _engine: work())


def _chain(engines: tuple[str, ...], work: Any) -> Any:
    """The first engine's results that aren't empty. No results anywhere is an empty list."""
    last: Exception | None = None
    for attempt in range(1, TRIES + 1):
        for engine in engines:
            try:
                with _one_at_a_time:
                    found = work(engine)
            except (RatelimitException, TimeoutException) as error:
                log.info(
                    "web_retry",
                    engine=engine,
                    attempt=attempt,
                    error=f"{type(error).__name__}: {error}",
                )
                last = error
                continue
            except DDGSException as error:
                # "No results found" is how an engine says it has nothing, or that it turned us away.
                if "no results" not in str(error).lower():
                    log.warning(
                        "web_failed",
                        engine=engine,
                        attempt=attempt,
                        error=f"{type(error).__name__}: {error}",
                    )
                    last = error
                continue
            except Exception as error:
                # The real error, as decided 2026-11-28.
                log.warning(
                    "web_failed",
                    engine=engine,
                    attempt=attempt,
                    error=f"{type(error).__name__}: {error}",
                )
                last = error
                continue
            if found:
                return found
        # Engines that turn a client away say "No results" too, so nothing anywhere gets one more
        # round after a pause before it counts as nothing (seen 2026-12-01).
        if attempt < TRIES:
            time.sleep(PAUSE_SECONDS * attempt)
    if last is None:
        return []
    if isinstance(last, (RatelimitException, TimeoutException)):
        cause: results.Cause = "limit" if isinstance(last, RatelimitException) else "timed_out"
        raise WebUnavailable(cause, f"The search engines said: {last}") from last
    raise WebUnavailable("unavailable", f"{type(last).__name__}: {last}") from last


def search(query: str, page: int = 1) -> list[Found]:
    rows = _chain(
        TEXT_ENGINES,
        lambda engine: _client().text(
            query, backend=engine, max_results=PAGE_SIZE, page=max(page, 1)
        ),
    )
    return [
        Found(str(r.get("title", "")), str(r.get("href", "")), str(r.get("body", ""))) for r in rows
    ]


def news(query: str, page: int = 1, since: Since | None = None) -> list[Found]:
    options: dict[str, Any] = {"max_results": PAGE_SIZE, "page": max(page, 1)}
    if since:
        options["timelimit"] = _SINCE[since]
    rows = _chain(NEWS_ENGINES, lambda engine: _client().news(query, backend=engine, **options))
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
    page = _call(lambda: _client().extract(url, fmt="text_markdown")) or {}
    content = page.get("content", "")
    return content.decode("utf-8", "replace") if isinstance(content, bytes) else str(content)
