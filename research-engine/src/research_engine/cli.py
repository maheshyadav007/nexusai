"""research-engine serve | schemas"""

import argparse
import time

from research_engine.config import EngineConfig
from research_engine.engine import Engine
from research_engine.schemas import write_all
from research_engine.server import serve
from research_engine.store import MemoryStore, SqliteStore


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="research-engine")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("serve", help="serve the viewer and the read API on 127.0.0.1")
    s.add_argument("--db", help="SQLite file with the books (default: in memory)")
    s.add_argument("--port", type=int, default=4200)
    s.add_argument("--demo", action="store_true", help="fill the store with demo books first")
    s.add_argument(
        "--messy", type=int, default=0, help="with --demo: add N books from an unreliable model"
    )
    sub.add_parser("schemas", help="write schemas/*.json")
    args = p.parse_args(argv)

    if args.cmd == "schemas":
        for path in write_all():
            print(path)
        return

    store = SqliteStore(args.db) if args.db else MemoryStore()
    if args.demo:
        from research_engine.demo import build

        engine = build(store, messy_books=args.messy)
    else:
        engine = Engine(store, EngineConfig())
    httpd = serve(engine, args.port)
    print(f"research-engine viewer: http://127.0.0.1:{args.port}/")
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        httpd.shutdown()


if __name__ == "__main__":
    main()
