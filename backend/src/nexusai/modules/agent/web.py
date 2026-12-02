"""The one door to the web: search, news and reading a page, through several search engines.

Everything an agent asks of the web goes through here, so another provider is one change in one
file. What comes back is from outside, so the tools mark it untrusted, like mail.
"""

import os
import threading
from dataclasses import dataclass
from typing import Any, Literal

import structlog
from ddgs import DDGS
from ddgs.exceptions import DDGSException, RatelimitException, TimeoutException

from nexusai.modules.agent import results

log = structlog.get_logger()

# Engines tried in turn until one has results; the one that last worked goes first. Chosen by test (2026-12-01, the person's rule: what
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


# Searches go one at a time: several at once are what gets a client turned away. Reading a page
# isn't a search and doesn't wait for one (review 2026-12-02: it queued behind them).
_one_at_a_time = threading.Lock()
# Engines that said they have nothing before the search counts as nothing found. Empty is an
# answer, not a failure, so not every engine is asked, though one engine alone often misses what
# another finds (2026-12-01 tests). Review 2026-12-02: a query with no results made eight requests
# and a pause.
ENOUGH_EMPTY = 3
# The engine that last found something, per kind of search, asked first next time: most searches
# are one request (review 2026-12-02: "search takes forever now").
_worked: dict[str, str] = {}


def _ordered(kind: str, engines: tuple[str, ...]) -> tuple[str, ...]:
    first = _worked.get(kind)
    if first not in engines:
        return engines
    return (first, *(engine for engine in engines if engine != first))


def _call(work: Any) -> Any:
    """One request with no engine to choose (reading a page): its error is the error."""
    try:
        return work()
    except (RatelimitException, TimeoutException) as error:
        cause: results.Cause = "limit" if isinstance(error, RatelimitException) else "timed_out"
        raise WebUnavailable(cause, f"The page said: {error}") from error
    except Exception as error:
        log.warning("web_failed", error=f"{type(error).__name__}: {error}")
        raise WebUnavailable("unavailable", f"{type(error).__name__}: {error}") from error


def _chain(kind: str, engines: tuple[str, ...], work: Any) -> Any:
    """One pass over the engines, the one that last worked first, until one has results.

    Nothing found is an answer: once ENOUGH_EMPTY engines say so, it's an empty list. An engine's
    error hands over to the next; only if every engine failed is it the agent's error, and then
    the real one (decided 2026-11-28)."""
    last: Exception | None = None
    empty = 0
    for engine in _ordered(kind, engines):
        try:
            with _one_at_a_time:
                found = work(engine)
        except DDGSException as error:
            # "No results found" is how an engine says it has nothing.
            if "no results" in str(error).lower() and not isinstance(
                error, (RatelimitException, TimeoutException)
            ):
                found = []
            else:
                log.info(
                    "web_engine_failed", engine=engine, error=f"{type(error).__name__}: {error}"
                )
                last = error
                if _worked.get(kind) == engine:
                    del _worked[kind]
                continue
        except Exception as error:
            log.warning(
                "web_engine_failed", engine=engine, error=f"{type(error).__name__}: {error}"
            )
            last = error
            if _worked.get(kind) == engine:
                del _worked[kind]
            continue
        if found:
            _worked[kind] = engine
            return found
        empty += 1
        if empty >= ENOUGH_EMPTY:
            return []
    if empty or last is None:
        return []
    if isinstance(last, (RatelimitException, TimeoutException)):
        cause: results.Cause = "limit" if isinstance(last, RatelimitException) else "timed_out"
        raise WebUnavailable(cause, f"The search engines said: {last}") from last
    raise WebUnavailable("unavailable", f"{type(last).__name__}: {last}") from last


def search(query: str, page: int = 1) -> list[Found]:
    client = _client()
    rows = _chain(
        "text",
        TEXT_ENGINES,
        lambda engine: client.text(query, backend=engine, max_results=PAGE_SIZE, page=max(page, 1)),
    )
    return [
        Found(str(r.get("title", "")), str(r.get("href", "")), str(r.get("body", ""))) for r in rows
    ]


def news(query: str, page: int = 1, since: Since | None = None) -> list[Found]:
    options: dict[str, Any] = {"max_results": PAGE_SIZE, "page": max(page, 1)}
    if since:
        options["timelimit"] = _SINCE[since]
    client = _client()
    rows = _chain(
        "news", NEWS_ENGINES, lambda engine: client.news(query, backend=engine, **options)
    )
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
