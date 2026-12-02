"""Times as agents read them: local, to the minute, in the same form as a run's "Now" line.

Mail and tasks are stored in UTC. Shown that way beside a local "Now", a small model reads
15:53+00:00 next to 21:23 IST and gets "by Friday" wrong near midnight (prompt audit, TODO 49).
"""

from datetime import datetime


def local(moment: str | None) -> str:
    """A stored time as "Wednesday 02 December 2026 21:23", or as stored when it can't be read."""
    if not moment:
        return "none"
    try:
        found = datetime.fromisoformat(moment)
    except ValueError:
        return moment
    return found.astimezone().strftime("%A %d %B %Y %H:%M")
