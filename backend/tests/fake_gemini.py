"""Stands in for Gemini CLI in headless mode: stream-json lines as the CLI writes them (its source,
packages/core/src/output/types.ts, read 2026-12-07), sessions resumed by id, and the same ways to
fail."""

import json
import os
import sys
import uuid
from pathlib import Path

if "--version" in sys.argv:
    print("0.9.0")
    sys.exit(0)
args = sys.argv[1:]
prompt = sys.stdin.read()
resume = args[args.index("--resume") + 1] if "--resume" in args else None
system_file = os.environ.get("GEMINI_SYSTEM_MD")
record = os.environ.get("FAKE_GEMINI_RECORD")
if record:
    Path(record).write_text(json.dumps({"args": args, "cwd": os.getcwd(), "prompt": prompt,
        "project": os.environ.get("GOOGLE_CLOUD_PROJECT"),
        "system": Path(system_file).read_text() if system_file else None}))  # fmt: skip
mode = os.environ.get("FAKE_GEMINI_MODE", "answer")
if mode == "signed-out":
    print("Error: please log in. Run gemini to sign in with Google.", file=sys.stderr)
    sys.exit(1)
if mode == "quota":
    print("429 RESOURCE_EXHAUSTED: quota exceeded", file=sys.stderr)
    sys.exit(1)
if mode == "garbled":
    print("Loaded cached credentials.\nnot json")
    sys.exit(0)
if mode == "resume-gone" and resume:
    print(f"Error resuming session: no session found for {resume}", file=sys.stderr)
    sys.exit(1)


def emit(kind: str, **fields: object) -> None:
    print(json.dumps({"type": kind, "timestamp": "2026-12-07T00:00:00Z", **fields}), flush=True)


emit("init", session_id=resume or str(uuid.uuid4()), model="gemini-2.5-pro")
emit("message", role="user", content=prompt)
answer = '{"tool": "list_tasks", "arguments": {}}' if mode == "tool" else "Hello from Gemini."
for piece in (answer[:6], answer[6:]):
    emit("message", role="assistant", content=piece, delta=True)
stats = {"total_tokens": 128, "input_tokens": 120, "output_tokens": 8, "cached": 0, "input": 120,
    "duration_ms": 5, "tool_calls": 0, "models": {}}  # fmt: skip
emit("result", status="success", stats=stats)
