"""Exponential backoff for tools that call a service over the network.

A rate limit (HTTP 429), a busy server (500, 502, 503, 504), a timeout or a dropped connection
is tried again after a wait that doubles each time (3 s, 6 s, 12 s, ... up to `cap`), with a
little jitter so several workers don't retry in step. A `Retry-After` the server sends wins
when it is longer. Anything else fails at once: retrying a bad request changes nothing.
"""

import random
import time
import urllib.error
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class Backoff:
    tries: int = 5
    """Calls in all, the first included."""
    base: float = 3.0
    factor: float = 2.0
    cap: float = 60.0
    """The longest single wait."""
    jitter: float = 0.2
    """Each wait is stretched by up to this share, at random."""


DEFAULT = Backoff()


class GaveUp(Exception):
    """Every try failed. The message says how often and over how long, and the last error."""


RETRY_STATUS = frozenset({429, 500, 502, 503, 504})


def retry_hint(error: BaseException) -> float | None:
    """How long the error asks to wait (0 when it doesn't say), or None if retrying won't help."""
    if isinstance(error, urllib.error.HTTPError):
        if error.code not in RETRY_STATUS:
            return None
        after = error.headers.get("Retry-After") if error.headers else None
        try:
            return max(0.0, float(after)) if after else 0.0
        except ValueError:
            return 0.0  # an HTTP date: fall back to our own wait
    if isinstance(error, TimeoutError | ConnectionError | urllib.error.URLError):
        return 0.0
    return None


def call_with_backoff[T](
    call: Callable[[], T],
    policy: Backoff = DEFAULT,
    *,
    hint: Callable[[BaseException], float | None] = retry_hint,
    sleep: Callable[[float], None] = time.sleep,
    rand: Callable[[], float] = random.random,
) -> T:
    """`call()`, tried again on a retryable error. Raises GaveUp after `policy.tries` calls,
    or the error itself when it isn't retryable."""
    waited = 0.0
    for attempt in range(policy.tries):
        try:
            return call()
        except Exception as e:
            asked = hint(e)
            if asked is None:
                raise
            if attempt == policy.tries - 1:
                raise GaveUp(
                    f"tried {policy.tries} times over {waited:.0f} s; last: {type(e).__name__}: {e}"
                ) from e
            wait = min(policy.cap, policy.base * policy.factor**attempt)
            wait = max(asked, wait * (1 + policy.jitter * rand()))
            sleep(wait)
            waited += wait
    raise AssertionError("unreachable")  # pragma: no cover
