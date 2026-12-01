"""A small MCP server run as its own program over stdio, standing in for a built-in integration.

It counts calls in memory, so a test can tell the same program answered each time (it's held
open), and it can be told to exit, so a test can see it started again.
"""

import os
import sys

from mcp.server.mcpserver import MCPServer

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
def quit_now() -> str:
    """Exit, as a server that crashed would."""
    os._exit(3)


if __name__ == "__main__":
    sys.exit(server.run("stdio"))
