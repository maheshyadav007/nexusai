"""Process-local ablations. User-authored baseline instructions remain authoritative.

Run each world in its own worker: these patches are intentionally never installed in the user's
running app. Raw feedback replay is suppressed along with notes in source-only mode.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from unittest.mock import patch

from .schema import Arm


@contextmanager
def memory_control(arm: Arm, state: dict[str, Any]) -> Iterator[None]:
    from nexusai.modules.agent import feedback, found_answer, memory_rows, tools

    original_list = memory_rows.listing
    original_write = memory_rows.write
    original_withheld = tools.withheld_for

    def listing(*args: Any, **kwargs: Any) -> list[Any]:
        rows = original_list(*args, **kwargs)
        if arm == "source_only":
            return [r for r in rows if r.id in state.get("baseline_ids", set())]
        return rows

    def write(*args: Any, **kwargs: Any) -> Any:
        if arm == "source_only" or (arm == "frozen" and state.get("frozen")):
            from nexusai.kernel.module import CommandError

            raise CommandError(
                "eval.learning_disabled", "This evaluation branch has learning disabled.", 403
            )
        return original_write(*args, **kwargs)

    def withheld(*args: Any, **kwargs: Any) -> set[str]:
        hidden = set(original_withheld(*args, **kwargs))
        if arm == "source_only":
            hidden |= {"write_memory", "read_memory"}
        elif arm == "frozen" and state.get("frozen"):
            hidden |= {"write_memory"}
        return hidden

    with (
        patch.object(memory_rows, "listing", listing),
        patch.object(memory_rows, "write", write),
        patch.object(tools, "withheld_for", withheld),
    ):
        if arm == "source_only":
            with (
                patch.object(feedback, "layer", lambda *_a, **_k: ""),
                patch.object(feedback, "for_sender", lambda *_a, **_k: ""),
                patch.object(found_answer, "parts", lambda *_a, **_k: []),
            ):
                yield
        else:
            yield


@contextmanager
def virtual_clock(initial: Any) -> Iterator[dict[str, Any]]:
    """Patch application wall-clock imports only. Monotonic time and network deadlines stay real."""
    import sys
    from contextlib import ExitStack
    from datetime import UTC, datetime

    clock = {"now": initial}

    class ControlledDateTime(datetime):
        @classmethod
        def now(cls, tz: Any = None) -> Any:
            point = clock["now"]
            return (
                point.astimezone(tz) if tz is not None else point.astimezone().replace(tzinfo=None)
            )

        @classmethod
        def utcnow(cls) -> Any:
            return clock["now"].astimezone(UTC).replace(tzinfo=None)

    with ExitStack() as stack:
        for name, module in list(sys.modules.items()):
            if name.startswith("nexusai.") and getattr(module, "datetime", None) is datetime:
                stack.enter_context(patch.object(module, "datetime", ControlledDateTime))
        yield clock
