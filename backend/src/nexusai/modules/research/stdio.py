"""The research MCP server as NexusAI's built-in "Research" integration: a stdio server the
connectors module starts, like Browser or GitHub. Research agent sessions reach the book
through it, so NexusAI uses the kit exactly as any MCP harness would.

It shares the book (Home/research/books.db) and the token secret (Home/research/kit.secret)
with the backend, whose orchestrator hands the tasks out. Its tools carry no prefix: NexusAI
names a connector's tools `mcp_research_<tool>` itself, which is what the prompts say.

    python -m nexusai.modules.research.stdio --home <Home>
"""

import argparse
import logging
import secrets
import sys
from pathlib import Path

from research_engine import SqliteStore
from research_engine.config import EngineConfig
from research_engine.engine import Engine
from research_engine.kit import ResearchMcp
from research_engine.ports import Tools
from research_engine.tools import ArxivTools, Combined

SECRET_FILE = "kit.secret"


def secret(folder: Path) -> bytes:
    """The token secret every research server process of this Home shares."""
    path = folder / SECRET_FILE
    if not path.exists():
        path.write_text(secrets.token_hex(32), encoding="utf-8")
    return path.read_text(encoding="utf-8").strip().encode()


def server(home: Path, tools: list[str]) -> ResearchMcp:
    from nexusai.modules.research.module import WebTools

    folder = home / "research"
    folder.mkdir(parents=True, exist_ok=True)
    parts: list[Tools] = []
    if "arxiv" in tools:
        parts.append(ArxivTools())
    if "web" in tools:
        parts.append(WebTools())
    engine = Engine(
        SqliteStore(folder / "books.db"),
        EngineConfig(consolidate=True, max_halts=3),
        tools=Combined(*parts),
        name="nexusai-mcp",
    )
    engine.reply_via = "mcp"
    return ResearchMcp(engine, secret=secret(folder), prefix="")


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="nexusai-research-mcp")
    p.add_argument("--home", required=True)
    p.add_argument("--tools", default="arxiv,web")
    args = p.parse_args(argv)
    logging.basicConfig(stream=sys.stderr, level=logging.INFO)  # stdout is the protocol
    server(Path(args.home), args.tools.split(",")).serve_stdio()


if __name__ == "__main__":
    main()
