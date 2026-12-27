"""Stands in for Claude Code: `auth status --json`, and `-p` with stream-json output, answering or failing
the way the real one does (its signed-out answer was taken from Claude Code 2.1 on 2026-12-05)."""

import json
import os
import sys
import uuid
from pathlib import Path

mode = os.environ.get("FAKE_CLAUDE_MODE", "answer")
if sys.argv[1:3] == ["auth", "status"]:
    signed_in = mode != "signed-out"
    print(json.dumps({"loggedIn": signed_in, "authMethod": "claude.ai" if signed_in else "none",
        "apiProvider": "firstParty", **({"subscriptionType": "team"} if signed_in else {})}))  # fmt: skip
    sys.exit(0)
if sys.argv[1:3] == ["auth", "logout"]:
    if record := os.environ.get("FAKE_CLAUDE_RECORD"):
        Path(record).write_text(json.dumps({"args": sys.argv[1:]}), "utf-8")
    print("Successfully logged out from your Anthropic account.")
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
args = sys.argv[1:]
prompt = sys.stdin.read()
resume = args[args.index("--resume") + 1] if "--resume" in args else None
chosen = args[args.index("--session-id") + 1] if "--session-id" in args else None
system_file = (
    args[args.index("--system-prompt-file") + 1] if "--system-prompt-file" in args else None
)
record = os.environ.get("FAKE_CLAUDE_RECORD")
if record:
    Path(record).write_text(json.dumps({"args": args, "cwd": os.getcwd(), "prompt": prompt,
        "nested": "CLAUDECODE" in os.environ,
        "system": Path(system_file).read_text() if system_file else None}))  # fmt: skip
session = resume or chosen or str(uuid.uuid4())


def emit(value: dict[str, object]) -> None:
    print(json.dumps({**value, "session_id": session}), flush=True)


def result(text: str, *, error: bool = False, status: int | None = None) -> None:
    usage = {"input_tokens": 100, "cache_read_input_tokens": 20, "output_tokens": 9}
    emit({"type": "result", "subtype": "success", "is_error": error, "result": text,
        "api_error_status": status, "usage": usage})  # fmt: skip
    sys.exit(1 if error else 0)


if mode.startswith("drops") and not (went := Path(os.environ["FAKE_CLAUDE_WENT"])).exists():
    # The connection goes, once: before the answer, or in the middle of it.
    went.touch()
    if mode == "drops-midway":
        delta = {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "Hel"}}
        emit({"type": "stream_event", "event": delta})
    result("API Error: Connection error.", error=True)
if mode == "refused":
    result("API Error: 400", error=True, status=400)
if mode == "signed-out":
    result("Failed to authenticate: OAuth session expired and could not be refreshed", error=True)
if mode == "limit":
    result("Claude AI usage limit reached|1767225600", error=True, status=429)
if mode == "garbled":
    print("not json")
    sys.exit(0)
if mode == "resume-gone" and resume:
    print(f"No conversation found with session ID: {resume}", file=sys.stderr)
    sys.exit(1)
emit({"type": "system", "subtype": "init"})
answer = '{"tool": "list_tasks", "arguments": {}}' if mode == "tool" else "Hello from Claude."
# As Claude Code writes it with --include-partial-messages: the text in pieces as it comes.
for piece in (answer[:6], answer[6:]):
    delta = {
        "type": "content_block_delta",
        "index": 0,
        "delta": {"type": "text_delta", "text": piece},
    }
    emit({"type": "stream_event", "event": delta})
result(answer)
