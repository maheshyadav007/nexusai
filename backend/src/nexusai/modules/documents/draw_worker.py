"""Draws one file in its own process, so a hostile or broken file can't take the app with it."""

import json
import sys

from nexusai.modules.documents.draw import draw
from nexusai.modules.mail.extract_worker import limit_memory


def main() -> None:
    limit_memory()
    asked = json.loads(sys.stdin.buffer.readline())
    found = draw(data=sys.stdin.buffer.read(), **asked)
    sys.stdout.write(json.dumps(found))


if __name__ == "__main__":
    main()
