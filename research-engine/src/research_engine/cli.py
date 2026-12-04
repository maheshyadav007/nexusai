"""research-engine serve | schemas | trace | mcp"""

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
    t = sub.add_parser("trace", help="print every step of a book, a task, a node or a session")
    t.add_argument("book")
    t.add_argument("--db", required=True, help="SQLite file with the books")
    t.add_argument("--task")
    t.add_argument("--node")
    t.add_argument("--session")
    t.add_argument("--run")
    t.add_argument("--json", action="store_true", help="one JSON object a line")
    m = sub.add_parser(
        "mcp", help="the research MCP server in pull mode: sessions take tasks themselves"
    )
    m.add_argument("--db", required=True, help="SQLite file with the books (shared)")
    m.add_argument("--port", type=int, help="serve HTTP on 127.0.0.1 (default: stdio)")
    m.add_argument("--tools", choices=["none", "arxiv"], default="none")
    m.add_argument("--name", default="mcp", help="this process's engine name")
    m.add_argument("--prefix", default="research_", help="tool name prefix")
    m.add_argument(
        "--push",
        action="store_true",
        help="no research_next_task (an orchestrator hands tasks out)",
    )
    args = p.parse_args(argv)

    if args.cmd == "mcp":
        import os

        from research_engine.kit import ResearchMcp

        tools = None
        if args.tools == "arxiv":
            from research_engine.tools import ArxivTools

            tools = ArxivTools()
        eng = Engine(
            SqliteStore(args.db),
            EngineConfig(consolidate=True, max_halts=3),
            tools=tools,
            name=args.name,
        )
        eng.reply_via = "mcp"
        if not os.environ.get("RESEARCH_KIT_SECRET"):
            print(
                "set RESEARCH_KIT_SECRET so several server processes accept each other's tokens",
                file=__import__("sys").stderr,
            )
        mcp = ResearchMcp(eng, pull=not args.push, prefix=args.prefix)
        if args.port:
            mcp.serve_http(args.port)
            print(f"research MCP: http://127.0.0.1:{args.port}/mcp")
            try:
                while True:
                    time.sleep(3600)
            except KeyboardInterrupt:
                return
        mcp.serve_stdio()
        return

    if args.cmd == "trace":
        from research_engine.trace import render, trace

        lines = trace(
            SqliteStore(args.db).read(args.book),
            task_id=args.task,
            node_id=args.node,
            session=args.session,
            run_id=args.run,
        )
        print(render(lines, as_json=args.json))
        return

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
