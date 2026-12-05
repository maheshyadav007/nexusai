"""Stands in for Claude Code: `auth status --json`, and `-p` with JSON output, answering or failing
the way the real one does (its signed-out answer was taken from Claude Code 2.1 on 2026-12-05)."""

import json
import os
import sys
from pathlib import Path

mode = os.environ.get("FAKE_CLAUDE_MODE", "answer")
if sys.argv[1:3] == ["auth", "status"]:
    signed_in = mode != "signed-out"
    print(json.dumps({"loggedIn": signed_in, "authMethod": "claude.ai" if signed_in else "none",
        "apiProvider": "firstParty", **({"subscriptionType": "team"} if signed_in else {})}))  # fmt: skip
    sys.exit(0)
if sys.argv[1:3] == ["auth", "login"]:
    # As Claude Code 2.1 prints it with no terminal (2026-12-05).
    print("Opening browser to sign in…")
    print("If the browser didn't open, visit:")
    print("https://claude.ai/oauth/authorize?code=true&login_method=sso", flush=True)
    if mode == "login-code":
        code = input("Paste code here if prompted > ")
        print("Login successful." if code == "GOOD-CODE" else "Invalid code")
        sys.exit(0 if code == "GOOD-CODE" else 1)
    print("Login successful.")
    sys.exit(0)
prompt = sys.stdin.read()
record = os.environ.get("FAKE_CLAUDE_RECORD")
if record:
    Path(record).write_text(json.dumps({"args": sys.argv[1:], "cwd": os.getcwd(), "prompt": prompt,
        "nested": "CLAUDECODE" in os.environ}))  # fmt: skip


def result(text: str, *, error: bool = False, status: int | None = None) -> None:
    usage = {"input_tokens": 100, "cache_read_input_tokens": 20, "output_tokens": 9}
    print(json.dumps({"type": "result", "subtype": "success", "is_error": error, "result": text,
        "api_error_status": status, "usage": usage}))  # fmt: skip
    sys.exit(1 if error else 0)


if mode == "signed-out":
    result("Failed to authenticate: OAuth session expired and could not be refreshed", error=True)
if mode == "limit":
    result("Claude AI usage limit reached|1767225600", error=True, status=429)
if mode == "garbled":
    print("not json")
    sys.exit(0)
result('{"tool": "list_tasks", "arguments": {}}' if mode == "tool" else "Hello from Claude.")
