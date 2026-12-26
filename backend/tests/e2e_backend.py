"""The app's backend for the browser checks, with two long waits cut short. The checks look at what
shows once the wait is over; how long the app itself waits is tested in test_matrix.py and
test_night_shift.py."""

from datetime import timedelta

from nexusai.api.main import run
from nexusai.modules.agent import night_shift
from nexusai.modules.messages import matrix

# Night shift keeps away for two minutes after the person writes in a chat.
night_shift.QUIET_SECONDS = 10
# A message Matrix took but never sent back counts as failed after five.
matrix.CONFIRM_WITHIN = timedelta(seconds=45)

if __name__ == "__main__":
    run()
