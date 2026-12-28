"""The lines another agent needs to connect with its key, in the usual shape: to start
`nexusai-mcp` itself (stdio), or to reach the running app (Streamable HTTP)."""

import json
import os
import sys
from pathlib import Path

from nexusai.kernel.home import app_data_dir
from nexusai.modules.mcp_server.protocol import NAME

KEY_NAME = "NEXUSAI_MCP_KEY"
HTTP_PATH = "/mcp"


def _lines(server: dict[str, object]) -> str:
    return json.dumps({"mcpServers": {NAME: server}}, indent=2, ensure_ascii=False)


def setup(key: str) -> str:
    # shortcut: in the installed Windows app this path has the app's version in it, so an update
    # breaks it. Give it a launcher that stays before installed builds rely on it.
    script = Path(sys.executable).with_name(
        "nexusai-mcp.exe" if sys.platform == "win32" else "nexusai-mcp"
    )
    started: dict[str, object] = (
        {"command": str(script)}
        if script.exists()
        else {"command": sys.executable, "args": ["-m", "nexusai.api.mcp_program"]}
    )
    # So its program finds this NexusAI and not another. Never the port: the program reads it from
    # this folder.
    found_by = (
        {"NEXUSAI_APP_DATA": str(app_data_dir().absolute())}
        if "NEXUSAI_APP_DATA" in os.environ
        else {}
    )
    return _lines({**started, "env": {KEY_NAME: key, **found_by}})


def http_setup(key: str, port: int, host: str = "127.0.0.1") -> str:
    return _lines(
        {
            "type": "http",
            "url": f"http://{host}:{port}{HTTP_PATH}",
            "headers": {"Authorization": f"Bearer {key}"},
        }
    )
