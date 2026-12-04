"""Drive NexusAI's research from a terminal, until it has a screen of its own.

    python3 scripts/research.py start sparse "Cheaper sparse attention" "Find ways ..." --profile ml-research
    python3 scripts/research.py run sparse
    python3 scripts/research.py list
    python3 scripts/research.py story sparse
    python3 scripts/research.py signal R1-2412001 "LP-WUS sub-grouping update"
    python3 scripts/research.py settings                 # show
    python3 scripts/research.py settings --parallel 3    # change one thing
    python3 scripts/research.py settings --cycle-tasks 30   # how long a cycle explores
    python3 scripts/research.py pause sparse | resume sparse | wrapup sparse

Talks to the running backend (127.0.0.1:4100) with this computer's install token. Watch the
books live in the viewer the backend serves: http://127.0.0.1:4300/
"""

import argparse
import json
import os
import platform
import sys
import urllib.error
import urllib.request
from pathlib import Path

BASE = os.environ.get("NEXUSAI_URL", "http://127.0.0.1:4100")


def _app_data() -> Path:
    if override := os.environ.get("NEXUSAI_APP_DATA"):
        return Path(override)
    if platform.system() == "Darwin":
        return Path.home() / "Library" / "Application Support" / "NexusAI"
    if platform.system() == "Windows":
        return Path(os.environ["APPDATA"]) / "NexusAI"
    return Path.home() / ".local" / "share" / "NexusAI"


def call(kind: str, name: str, body: dict[str, object] | None = None) -> dict[str, object]:
    token = (_app_data() / "install-token").read_text(encoding="utf-8").strip()
    req = urllib.request.Request(
        f"{BASE}/api/{kind}/{name}",
        data=json.dumps(body or {}).encode(),
        headers={"content-type": "application/json", "x-nexusai-token": token},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return dict(json.loads(r.read()))
    except urllib.error.HTTPError as e:
        sys.exit(f"{e.code}: {e.read().decode()}")


def show_books(out: dict[str, object]) -> None:
    for b in out["books"]:  # type: ignore[attr-defined]
        running = f" · running {', '.join(b['running'])}" if b["running"] else ""
        note = f"\n    {b['note']}" if b.get("note") else ""
        print(f"{b['id']}: {b['title']} · {b['nodes']} nodes · {b['ideas']} ideas{running}{note}")
    if out.get("viewer"):
        print(f"\nViewer: {out['viewer']}")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("start")
    s.add_argument("root_id")
    s.add_argument("title")
    s.add_argument("goal")
    s.add_argument("--profile", default="3gpp-patents")
    s.add_argument("--watch", nargs="*", default=[])
    sub.add_parser("run").add_argument("root_id")
    for name in ("pause", "resume", "wrapup"):
        sub.add_parser(name).add_argument("root_id")
    sub.add_parser("list")
    sub.add_parser("story").add_argument("root_id")
    g = sub.add_parser("signal")
    g.add_argument("doc_id")
    g.add_argument("title")
    t = sub.add_parser("settings")
    t.add_argument("--parallel", type=int)
    t.add_argument("--parallel-tools", type=int)
    t.add_argument("--daily-tokens", type=int)
    t.add_argument("--model")
    t.add_argument("--cycle-tasks", type=int, help="tasks per cycle before it consolidates")
    t.add_argument("--cycle-hours", type=float)
    t.add_argument("--cycle-tokens", type=int)
    a = p.parse_args()

    if a.cmd == "start":
        body = {
            "root_id": a.root_id,
            "title": a.title,
            "goal": a.goal,
            "profile": a.profile,
            "watch_terms": a.watch,
        }
        show_books(call("commands", "research.start", body))
    elif a.cmd == "run":
        show_books(call("commands", "research.run", {"root_id": a.root_id}))
    elif a.cmd in ("pause", "resume", "wrapup"):
        name = {"pause": "research.pause", "resume": "research.resume", "wrapup": "research.wrapUp"}
        show_books(call("commands", name[a.cmd], {"root_id": a.root_id}))
    elif a.cmd == "list":
        show_books(call("queries", "research.list"))
    elif a.cmd == "story":
        print(json.dumps(call("queries", "research.story", {"root_id": a.root_id}), indent=2))
    elif a.cmd == "signal":
        show_books(call("commands", "research.signal", {"doc_id": a.doc_id, "title": a.title}))
    elif a.cmd == "settings":
        current = call("queries", "research.settings")
        changes = {
            "max_parallel": a.parallel,
            "max_parallel_tools": a.parallel_tools,
            "daily_tokens": a.daily_tokens,
            "model": a.model,
            "cycle_tasks": a.cycle_tasks,
            "cycle_hours": a.cycle_hours,
            "cycle_tokens": a.cycle_tokens,
        }
        changes = {k: v for k, v in changes.items() if v is not None}
        if changes:
            current = call("commands", "research.settings.save", {**current, **changes})
        print(json.dumps(current, indent=2))


if __name__ == "__main__":
    main()
