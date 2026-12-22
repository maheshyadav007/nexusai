"""For the browser checks: moves a wake-up's time into the past, as if the app had been closed over
it. The check then pokes the clock. Usage: age_wakeup.py HOME ID MINUTES, with the scratch Home's
NEXUSAI_SECRETS_TEST_FILE set."""

import os
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from nexusai.kernel import vault
from nexusai.kernel.database import connect_raw
from nexusai.kernel.secrets import FileStore


def main(home: Path, wakeup: int, minutes: int) -> None:
    # Only ever a test's own secrets: this never looks in the Keychain.
    key = vault.open_key(home, FileStore(Path(os.environ["NEXUSAI_SECRETS_TEST_FILE"])))
    at = (datetime.now(UTC) - timedelta(minutes=minutes)).replace(second=0, microsecond=0)
    with connect_raw(home / "system" / "nexusai.db", key, timeout=10) as connection:
        connection.execute(
            "UPDATE schedules SET date = ?, time = ?, next_run = CASE WHEN enabled THEN ? END"
            " WHERE id = (SELECT CAST(ref AS INTEGER) FROM routines WHERE id = ?)",
            (f"{at:%Y-%m-%d}", f"{at:%H:%M}", at.isoformat(), wakeup),
        )


if __name__ == "__main__":
    main(Path(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]))
