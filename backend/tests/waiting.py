"""How long tests wait for something that takes as long as the computer needs."""

import time
from collections.abc import Callable
from typing import Any

# Generous, because a computer that scans each program as it starts can take 20 seconds over one.
# It costs nothing when all is well: a wait ends as soon as what it's for has happened.
SECONDS = 60.0


def wait(check: Callable[[], Any], what: str = "condition", seconds: float = SECONDS) -> Any:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        result = check()
        if result:
            return result
        time.sleep(0.02)
    raise AssertionError(f"timed out waiting for {what}")
