"""Stands in for Gemini CLI in headless mode: the same JSON answer, and the same ways to fail."""

import json
import os
import sys
from pathlib import Path

if "--version" in sys.argv:
    print("0.9.0")
    sys.exit(0)
prompt = sys.stdin.read()
record = os.environ.get("FAKE_GEMINI_RECORD")
if record:
    Path(record).write_text(json.dumps({"args": sys.argv[1:], "cwd": os.getcwd(), "prompt": prompt,
        "project": os.environ.get("GOOGLE_CLOUD_PROJECT")}))  # fmt: skip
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
answer = '{"tool": "list_tasks", "arguments": {}}' if mode == "tool" else "Hello from Gemini."
stats = {"models": {"gemini-2.5-pro": {"tokens": {"prompt": 120, "candidates": 8}}}}
print(json.dumps({"response": answer, "stats": stats}))
