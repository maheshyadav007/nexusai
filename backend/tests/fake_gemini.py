"""Stands in for Gemini CLI: `--acp` speaks the Agent Client Protocol the way 0.72 does (JSON-RPC
lines; thinking, answer and usage as session updates and the prompt's reply), and reaches NexusAI's
tools as an MCP client over HTTP, like the real CLI. `-p` is the one-shot request a sign-in makes,
and `models list` the CLI's model list. The same ways to fail as the real one."""

import json
import os
import sys
import threading
import urllib.request
import uuid
from pathlib import Path
from typing import Any

MODELS = [
    {"id": "auto", "displayName": "Auto"},
    {"id": "gemini-3-flash-preview", "displayName": "gemini-3-flash-preview"},
    {"id": "gemini-2.5-pro", "displayName": "gemini-2.5-pro"},
]
args = sys.argv[1:]
mode = os.environ.get("FAKE_GEMINI_MODE", "answer")
record = os.environ.get("FAKE_GEMINI_RECORD")

if "--version" in args:
    print("0.9.0")
    sys.exit(0)
if args[:2] == ["models", "list"]:
    print(json.dumps(MODELS))
    sys.exit(0)
if "-p" in args:
    if record:
        Path(record).write_text(json.dumps({"args": args, "trust": os.environ.get("GEMINI_CLI_TRUST_WORKSPACE")}))  # fmt: skip
    print(json.dumps({"response": "Hello from Gemini."}))
    sys.exit(0)

lock = threading.Lock()
sessions: dict[str, dict[str, Any]] = {}


def send(message: dict[str, Any]) -> None:
    with lock:
        print(json.dumps({"jsonrpc": "2.0", **message}), flush=True)


def update(session: str, kind: str, text: str) -> None:
    content = {"type": "text", "text": text}
    send({"method": "session/update",
          "params": {"sessionId": session, "update": {"sessionUpdate": kind, "content": content}}})  # fmt: skip


def mcp(server: dict[str, Any], method: str, params: dict[str, Any]) -> Any:
    headers = {h["name"]: h["value"] for h in server["headers"]}
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    request = urllib.request.Request(  # noqa: S310 - NexusAI's own server on 127.0.0.1
        server["url"], body, {**headers, "Content-Type": "application/json"}
    )
    with urllib.request.urlopen(request) as response:  # noqa: S310
        return json.loads(response.read())["result"]


def prompt(number: int, params: dict[str, Any]) -> None:
    session = sessions[params["sessionId"]]
    text = params["prompt"][0]["text"]
    if record:
        Path(record).write_text(json.dumps({
            "args": args, "cwd": session["cwd"], "prompt": text, "model": session.get("model"),
            "project": os.environ.get("GOOGLE_CLOUD_PROJECT"),
            "trust": os.environ.get("GEMINI_CLI_TRUST_WORKSPACE"),
            "system": Path(os.environ["GEMINI_SYSTEM_MD"]).read_text(),
            "settings": json.loads((Path(session["cwd"]) / ".gemini" / "settings.json").read_text()),
            "tools": [t["name"] for t in mcp(session["server"], "tools/list", {})["tools"]],
        }))  # fmt: skip
    if mode == "quota":
        send({"id": number, "error": {"code": 429, "message": "RESOURCE_EXHAUSTED: quota exceeded"}})  # fmt: skip
        return
    if mode == "crash":
        print("FatalError: the CLI fell over", file=sys.stderr, flush=True)
        os._exit(1)
    update(params["sessionId"], "agent_thought_chunk", "[Retry 1/10] busy, waiting")
    update(params["sessionId"], "agent_thought_chunk", "Thinking it over.")
    answer = "Hello from Gemini."
    if mode == "tool":
        done = mcp(session["server"], "tools/call", {"name": "list_tasks", "arguments": {}})
        answer = f"You have: {done['content'][0]['text']}"
    for piece in (answer[:6], answer[6:]):
        update(params["sessionId"], "agent_message_chunk", piece)
    usage = {"inputTokens": 120, "outputTokens": 8, "thoughtTokens": 30}
    send({"id": number, "result": {"stopReason": "end_turn", "usage": usage}})


for line in sys.stdin:
    message = json.loads(line)
    method, number, params = message.get("method"), message.get("id"), message.get("params") or {}
    if method == "initialize":
        send({"id": number, "result": {"protocolVersion": 1, "agentCapabilities": {}}})
    elif method == "session/new":
        if mode == "signed-out":
            send({"id": number, "error": {"code": -32000, "message": "Authentication required: please log in"}})  # fmt: skip
            continue
        session = str(uuid.uuid4())
        sessions[session] = {"cwd": params["cwd"], "server": params["mcpServers"][0]}
        send({"id": number, "result": {"sessionId": session}})
    elif method == "session/set_model":
        sessions[params["sessionId"]]["model"] = params["modelId"]
        send({"id": number, "result": {}})
    elif method == "session/prompt":
        threading.Thread(target=prompt, args=(number, params), daemon=True).start()
    elif number is not None:
        send({"id": number, "result": {}})
