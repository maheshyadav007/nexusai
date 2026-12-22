"""The lines another agent needs to start `nexusai-mcp` with its key, in the usual shape."""

import json
import os
import sys
from pathlib import Path

from nexusai.kernel.home import app_data_dir

KEY_NAME = "NEXUSAI_MCP_KEY"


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
    # So its program finds this NexusAI and not another. Never the port: the desktop app takes a
    # new one at each start, and the program reads it from this folder.
    found_by = (
        {"NEXUSAI_APP_DATA": str(app_data_dir().absolute())}
        if "NEXUSAI_APP_DATA" in os.environ
        else {}
    )
    server = {**started, "env": {KEY_NAME: key, **found_by}}
    return json.dumps({"mcpServers": {"nexusai": server}}, indent=2, ensure_ascii=False)
