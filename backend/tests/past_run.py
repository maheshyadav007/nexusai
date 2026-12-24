"""For the browser checks: gives a routine a run that ended some minutes ago, so a day has a past.
Usage: past_run.py HOME ROUTINE MINUTES RESULT SUMMARY, with the scratch Home's
NEXUSAI_SECRETS_TEST_FILE set."""

import os
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from nexusai.kernel import vault
from nexusai.kernel.database import connect_raw
from nexusai.kernel.secrets import FileStore


def main(home: Path, routine: int, minutes: int, result: str, summary: str) -> None:
    # Only ever a test's own secrets: this never looks in the Keychain.
    key = vault.open_key(home, FileStore(Path(os.environ["NEXUSAI_SECRETS_TEST_FILE"])))
    at = (datetime.now(UTC) - timedelta(minutes=minutes)).replace(second=0, microsecond=0)
    status = "failed" if result == "failed" else "done"
    with connect_raw(home / "system" / "nexusai.db", key, timeout=10) as connection:
        kind, ref = connection.execute(
            "SELECT kind, ref FROM routines WHERE id = ?", (routine,)
        ).fetchone()
        connection.execute(
            "INSERT INTO trigger_runs (trigger, event, time, started, status, schedule, routine,"
            " result, summary) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                ref if kind == "mail" else "schedule",
                f"past-{routine}-{minutes}",
                at.isoformat(),
                at.isoformat(),
                status,
                int(ref) if kind == "time" else None,
                routine,
                result,
                summary,
            ),
        )


if __name__ == "__main__":
    main(Path(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), sys.argv[4], sys.argv[5])
