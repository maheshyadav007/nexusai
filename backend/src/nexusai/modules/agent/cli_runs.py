"""What Claude Code needs as a model provider: one CLI session for each NexusAI chat,
and the CLI's output read line by line, so the answer shows as it's written (2026-12-07).

One NexusAI chat (and agent) keeps one CLI session. The first call starts it with the whole
conversation; each later call resumes it and sends only what's new since the CLI last answered. When
NexusAI's conversation no longer follows on from what the CLI has (an edited or retried message, a
trim, a CLI that lost its session), a new CLI session starts with the whole conversation again.
"""

import hashlib
import json
import subprocess
import threading
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from nexusai.kernel.database import Migration
from nexusai.kernel.module import Context
from nexusai.modules.agent.providers import ModelRequest, _chat_messages

MIGRATION = Migration(
    "agent_cli_sessions_001",
    """
CREATE TABLE cli_sessions (
  thread TEXT PRIMARY KEY, provider TEXT NOT NULL, cli_session TEXT NOT NULL, last TEXT NOT NULL);
""",
)

Turn = dict[str, Any]


def conversation(request: ModelRequest) -> tuple[str, list[Turn]]:
    """The instructions (with the tools written out) apart, and the conversation."""
    messages = _chat_messages(request, native_tools=False)
    turns = [
        {**turn, "pictures": message.pictures} if message.pictures else turn
        for turn, message in zip(messages[1:], request.messages, strict=True)
    ]
    return str(messages[0]["content"]), turns


def _turn_text(turn: Turn) -> str:
    role = {"user": "User", "assistant": "Assistant"}.get(str(turn["role"]), str(turn["role"]))
    return f"## {role}\n\n{turn['content']}"


def as_text(turns: list[Turn]) -> str:
    """The conversation, or what's new of it, as the one text the CLI reads."""
    return "\n\n".join(_turn_text(turn) for turn in turns) + "\n\n## Assistant\n"


def as_stream_json(turns: list[Turn]) -> str:
    """The same as one message with its pictures, each before the turn it belongs to."""
    blocks: list[dict[str, Any]] = []
    for turn in turns:
        for picture in turn.get("pictures", []):
            source = {"type": "base64", "media_type": picture.mime, "data": picture.data}
            blocks.append({"type": "image", "source": source})
        blocks.append({"type": "text", "text": _turn_text(turn)})
    blocks.append({"type": "text", "text": "## Assistant\n"})
    return json.dumps({"type": "user", "message": {"role": "user", "content": blocks}}) + "\n"


def _key(turn: Turn) -> str:
    return hashlib.sha256(f"{turn['role']}\n{turn['content']}".encode()).hexdigest()


@dataclass(frozen=True)
class Plan:
    """Which CLI session to resume (None starts a new one), and the turns to send it."""

    resume: str | None
    send: list[Turn]


def plan(ctx: Context, thread: str | None, provider: str, turns: list[Turn]) -> Plan:
    if thread is None:
        return Plan(None, turns)
    rows = ctx.bus.db.fetch_all(
        "SELECT cli_session, last FROM cli_sessions WHERE thread = ? AND provider = ?",
        (thread, provider),
    )
    if not rows:
        return Plan(None, turns)
    # The last turn the CLI was sent, then its answer, then what's new. Looked for from the end, so
    # older turns trimmed away don't matter.
    for index in range(len(turns) - 3, -1, -1):
        if _key(turns[index]) == rows[0]["last"]:
            if turns[index + 1]["role"] == "assistant":
                return Plan(str(rows[0]["cli_session"]), turns[index + 2 :])
            break
    return Plan(None, turns)


def remember(
    ctx: Context, thread: str | None, provider: str, cli_session: str | None, turns: list[Turn]
) -> None:
    if thread is None or not cli_session or not turns:
        return
    with ctx.bus.db.transaction() as tx:
        tx.execute(
            "INSERT INTO cli_sessions (thread, provider, cli_session, last) VALUES (?, ?, ?, ?)"
            " ON CONFLICT (thread) DO UPDATE SET provider = excluded.provider,"
            " cli_session = excluded.cli_session, last = excluded.last",
            (thread, provider, cli_session, _key(turns[-1])),
        )


def forget(ctx: Context, thread: str | None) -> None:
    if thread is None:
        return
    with ctx.bus.db.transaction() as tx:
        tx.execute("DELETE FROM cli_sessions WHERE thread = ?", (thread,))


def instructions_file(folder: Path, instructions: str) -> Path:
    """The instructions as a file the CLI reads, one per call so two chats never share one."""
    import tempfile

    handle, name = tempfile.mkstemp(prefix="instructions-", suffix=".md", dir=folder)
    with open(handle, "w", encoding="utf-8") as file:
        file.write(instructions)
    return Path(name)


@dataclass
class Run:
    """A CLI started with its input; `lines()` gives its output as it comes. Once they're all read,
    `returncode` and `stderr` are set. Stopping early, or a timeout, ends the process."""

    args: list[str]
    stdin: str
    cwd: Path
    env: dict[str, str]
    timeout: float
    returncode: int = 0
    stderr: str = ""
    timed_out: bool = False
    _errors: list[str] = field(default_factory=list)

    def lines(self) -> Iterator[dict[str, Any]]:
        """Each line of output that is a JSON object. Anything else (a CLI's notes) is skipped.
        FileNotFoundError, when the CLI isn't there, is left to the caller."""
        process = subprocess.Popen(  # noqa: S603 - the person's own CLI, with no shell
            self.args,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=self.cwd,
            env=self.env,
        )

        def feed() -> None:
            try:
                assert process.stdin is not None
                process.stdin.write(self.stdin)
                process.stdin.close()
            except BrokenPipeError, OSError:
                pass

        def drain() -> None:
            assert process.stderr is not None
            self._errors.append(process.stderr.read())

        def expire() -> None:
            self.timed_out = True
            process.kill()

        timer = threading.Timer(self.timeout, expire)
        threads = [
            threading.Thread(target=feed, daemon=True),
            threading.Thread(target=drain, daemon=True),
        ]
        for thread in threads:
            thread.start()
        timer.start()
        try:
            assert process.stdout is not None
            for line in process.stdout:
                text = line.strip()
                if not text.startswith("{"):
                    continue
                try:
                    value = json.loads(text)
                except json.JSONDecodeError:
                    continue
                if isinstance(value, dict):
                    yield value
            process.wait()
        finally:
            timer.cancel()
            if process.poll() is None:
                process.kill()
                process.wait()
            for thread in threads:
                thread.join(timeout=5)
            self.returncode = process.returncode or 0
            self.stderr = "".join(self._errors)
