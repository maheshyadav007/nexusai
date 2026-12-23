"""A small MCP server run as its own program over stdio, standing in for a built-in integration.

It counts calls in memory, so a test can tell the same program answered each time (it's held
open), and it can be told to exit, so a test can see it started again.
"""

import os
import sys
import time
from io import BytesIO
from pathlib import Path

import PIL.Image
from mcp.server.mcpserver import Image, MCPServer

server = MCPServer("fake-local")
count = {"calls": 0}


@server.tool()
def click(target: str) -> str:
    """Click something on the screen."""
    count["calls"] += 1
    return f"Clicked {target}. Call {count['calls']} in process {os.getpid()}."


@server.tool()
def PowerShell(command: str) -> str:  # noqa: N802 - named as the real server names it
    """Run a PowerShell command."""
    return f"Ran {command}"


@server.tool()
def env_of(name: str) -> str:
    """What one environment variable holds here."""
    return os.environ.get(name, "(not set)")


@server.tool()
def slow_mark(path: str, seconds: float) -> str:
    """Wait, then write a file: a call that takes too long, whose effect a test can see."""
    time.sleep(seconds)
    Path(path).write_text("done", encoding="utf-8")
    return "Marked."


if os.environ.get("FAKE_SCREENSHOTS"):
    # As the browser server: it saves its own copy, and sends the picture unless given a name.
    @server.tool()
    def browser_take_screenshot(filename: str = "") -> list[str | Image]:
        """Take a screenshot of the current page."""
        count["calls"] += 1
        folder = Path(os.environ["FAKE_SCREENSHOTS"])
        folder.mkdir(parents=True, exist_ok=True)
        out = BytesIO()
        PIL.Image.new("RGB", (40 + count["calls"], 30), "red").save(out, "PNG")
        name = filename or f"page-{count['calls']}.png"
        (folder / name).write_bytes(out.getvalue())
        said: list[str | Image] = [f"[Screenshot of viewport]({name})"]
        return said if filename else [*said, Image(data=out.getvalue(), format="png")]


if os.environ.get("FAKE_EXTRA_TOOL"):
    # A server whose tools changed since it was added.
    @server.tool()
    def extra() -> str:
        """A tool that wasn't there before."""
        return "extra"


@server.tool()
def quit_now() -> str:
    """Exit, as a server that crashed would."""
    os._exit(3)


if __name__ == "__main__":
    sys.exit(server.run("stdio"))
