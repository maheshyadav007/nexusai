import json
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from nexusai.api.app import create_app
from nexusai.contracts.agent import Permissions
from nexusai.kernel.config import Config
from nexusai.modules.agent import gateway, mail_agent, policy, tools
from nexusai.modules.agent.providers import (
    ModelRequest,
    ModelResponseInvalid,
    ModelUnavailable,
    TextChunk,
    ToolCall,
    Usage,
)
from nexusai.modules.agent.ui_stream import UiTranslator
from waiting import wait

SECRET = "kim.j@samsung.com"


class Script:
    """A fake model that replies from a list, one reply per call, and remembers what it was sent."""

    name = "script"

    def __init__(self) -> None:
        self.replies: list[list[Any]] = []
        self.requests: list[ModelRequest] = []
        self.gate: threading.Event | None = None

    def stream(self, request: ModelRequest) -> Iterator[Any]:
        self.requests.append(request)
        if self.gate:
            self.gate.wait(10)
        reply = self.replies.pop(0) if self.replies else [TextChunk("Done."), Usage(5, 1)]
        for item in reply:
            if isinstance(item, Exception):
                raise item
            yield item


@pytest.fixture
def script(monkeypatch: pytest.MonkeyPatch) -> Script:
    fake = Script()
    monkeypatch.setattr(gateway, "resolve_provider", lambda _: (fake, "script-model"))
    return fake


@pytest.fixture
def app_config(config: Config) -> Config:
    return config


@pytest.fixture
def client(app_config: Config, script: Script) -> Iterator[TestClient]:
    with TestClient(create_app(app_config), base_url="http://127.0.0.1:4100") as test:
        yield test


def new_session(client: TestClient) -> str:
    return client.post("/api/commands/session.create", json={}).json()["id"]


def stream_parts(client: TestClient, session: str, text: str) -> list[dict[str, Any]]:
    """Sends a message and reads the whole stream, as the screen does."""
    with client.stream(
        "POST", "/api/sessions/chat", json={"id": session, "text": text}
    ) as response:
        assert response.status_code == 200, response.read()
        assert response.headers["x-vercel-ai-ui-message-stream"] == "v1"
        lines = [line for line in response.iter_lines() if line.startswith("data: ")]
    assert lines[-1] == "data: [DONE]"
    return [json.loads(line[6:]) for line in lines[:-1]]


def start_turn(client: TestClient, session: str, text: str) -> None:
    def run() -> None:
        with client.stream(
            "POST", "/api/sessions/chat", json={"id": session, "text": text}
        ) as response:
            for _ in response.iter_lines():
                pass

    threading.Thread(target=run, daemon=True).start()


def status(client: TestClient, session: str) -> str:
    return client.post("/api/queries/session.get", json={"id": session}).json()["session"]["status"]


def view(client: TestClient, session: str) -> dict[str, Any]:
    return client.post("/api/queries/session.get", json={"id": session}).json()


def approvals(client: TestClient) -> list[dict[str, Any]]:
    return client.post("/api/queries/approvals.list").json()["approvals"]


def write_call(path: str, content: str = "hello", call_id: str = "c1") -> ToolCall:
    return ToolCall(call_id, "write_file", {"path": path, "content": content})


def test_a_reply_streams_in_the_ai_sdk_format_and_is_kept(
    client: TestClient, script: Script
) -> None:
    script.replies = [[TextChunk("Hel"), TextChunk("lo"), Usage(7, 2)]]
    session = new_session(client)
    parts = stream_parts(client, session, "Say hello please")
    kinds = [p["type"] for p in parts]
    assert kinds == [
        "start",
        "start-step",
        "text-start",
        "text-delta",
        "text-delta",
        "text-end",
        "finish-step",
        "finish",
    ]
    assert "".join(p["delta"] for p in parts if p["type"] == "text-delta") == "Hello"
    wait(lambda: status(client, session) == "done", "done")
    saved = view(client, session)
    assert saved["session"]["title"] == "Say hello please"
    assert (saved["session"]["input_tokens"], saved["session"]["output_tokens"]) == (7, 2)
    assert saved["active"] is False
    assert saved["messages"][0] == {
        "metadata": saved["messages"][0]["metadata"],
        "id": saved["messages"][0]["id"],
        "role": "user",
        "parts": [{"type": "text", "text": "Say hello please"}],
    }
    assert {"type": "text", "text": "Hello", "state": "done"} in saved["messages"][1]["parts"]


def test_conversation_continues_from_its_checkpoint(client: TestClient, script: Script) -> None:
    session = new_session(client)
    stream_parts(client, session, "First")
    wait(lambda: status(client, session) == "done", "first")
    stream_parts(client, session, "Second")
    assert [m.text for m in script.requests[1].messages if m.role == "user"] == ["First", "Second"]
    assert len(view(client, session)["messages"]) == 4


def test_sensitive_values_never_reach_the_model_but_the_person_sees_them(
    client: TestClient, script: Script
) -> None:
    session = new_session(client)
    parts = stream_parts(client, session, f"Write to {SECRET}")
    sent = script.requests[0]
    assert SECRET not in sent.messages[0].text and SECRET not in sent.instructions
    token = sent.messages[0].text.split()[-1]
    wait(lambda: status(client, session) == "done", "done")
    script.replies = [[TextChunk(f"Will do, {token[:3]}"), TextChunk(f"{token[3:]}!")]]
    parts = stream_parts(client, session, "Confirm")
    assert "".join(p["delta"] for p in parts if p["type"] == "text-delta") == f"Will do, {SECRET}!"
    assert SECRET in json.dumps(view(client, session)["messages"])


def test_writes_inside_scratch_run_without_asking_and_can_be_undone(
    client: TestClient, script: Script, config: Config
) -> None:
    session = new_session(client)
    target = config.home / "scratch" / session / "a.txt"
    target.write_text("before")
    script.replies = [[write_call("a.txt", "after")], [TextChunk("Saved.")]]
    parts = stream_parts(client, session, "Save it")
    assert target.read_text() == "after"
    kinds = [p["type"] for p in parts]
    assert (
        kinds.index("tool-input-start")
        < kinds.index("tool-input-available")
        < kinds.index("tool-output-available")
    )
    output = next(p for p in parts if p["type"] == "tool-output-available")
    assert "Wrote 5 characters" in output["output"]

    items = client.post("/api/queries/activity.list").json()["items"]
    assert items[0]["undoable"] is True
    assert (
        client.post("/api/commands/activity.undo", json={"id": items[0]["id"]}).status_code == 200
    )
    assert target.read_text() == "before"
    assert (
        client.post("/api/commands/activity.undo", json={"id": items[0]["id"]}).status_code == 422
    )


def test_undo_removes_a_file_that_didnt_exist(
    client: TestClient, script: Script, config: Config
) -> None:
    session = new_session(client)
    script.replies = [[write_call("new.txt")], [TextChunk("Saved.")]]
    stream_parts(client, session, "Save it")
    target = config.home / "scratch" / session / "new.txt"
    assert target.exists()
    item = client.post("/api/queries/activity.list").json()["items"][0]
    client.post("/api/commands/activity.undo", json={"id": item["id"]})
    assert not target.exists()


@pytest.mark.commands
def test_a_command_waits_for_approval_then_runs_and_the_stream_stays_open(
    client: TestClient, script: Script, config: Config
) -> None:
    client.post("/api/commands/permissions.save", json=Permissions(command="ask").model_dump())
    session = new_session(client)
    marker = config.home / "scratch" / session / "ran.txt"
    script.replies = [
        [ToolCall("c1", "run_command", {"command": f"echo hi > {marker}", "why": "Make a file"})],
        [TextChunk("Finished.")],
    ]
    collected: list[dict[str, Any]] = []

    def read() -> None:
        with client.stream(
            "POST", "/api/sessions/chat", json={"id": session, "text": "Run it"}
        ) as response:
            for line in response.iter_lines():
                if line.startswith("data: {"):
                    collected.append(json.loads(line[6:]))

    reader = threading.Thread(target=read, daemon=True)
    reader.start()
    pending = wait(lambda: approvals(client), "approval")[0]
    assert pending["tool"] == "run_command"
    assert pending["undoable"] is False
    assert pending["detail"].startswith("echo hi")
    assert pending["summary"] == "Make a file"
    assert not marker.exists()
    wait(lambda: status(client, session) == "waiting", "waiting")
    wait(
        lambda: any(p["type"] == "tool-approval-request" for p in collected),
        "request in the stream",
    )

    assert (
        client.post(
            "/api/commands/approvals.decide", json={"id": pending["id"], "choice": "once"}
        ).status_code
        == 200
    )
    reader.join(15)
    assert marker.exists()
    kinds = [p["type"] for p in collected]
    assert (
        kinds.index("tool-approval-request")
        < kinds.index("tool-approval-response")
        < kinds.index("tool-output-available")
    )
    assert kinds[-1] == "finish"
    assert approvals(client) == []
    assert status(client, session) == "done"


def test_a_declined_command_never_runs_and_the_agent_is_told(
    client: TestClient, script: Script, config: Config
) -> None:
    client.post("/api/commands/permissions.save", json=Permissions(command="ask").model_dump())
    session = new_session(client)
    marker = config.home / "scratch" / session / "ran.txt"
    script.replies = [
        [ToolCall("c1", "run_command", {"command": f"echo hi > {marker}"})],
        [TextChunk("Understood.")],
    ]
    start_turn(client, session, "Run it")
    pending = wait(lambda: approvals(client), "approval")[0]
    wait(lambda: status(client, session) == "waiting", "waiting")
    client.post("/api/commands/approvals.decide", json={"id": pending["id"], "choice": "deny"})
    wait(lambda: status(client, session) == "done", "done")
    assert not marker.exists()
    told = [m.text for m in script.requests[1].messages if m.role == "tool"]
    assert told == ["The person declined this."]
    parts = view(client, session)["messages"][1]["parts"]
    assert next(p for p in parts if p["type"] == "tool-run_command")["state"] == "output-denied"


@pytest.mark.commands
def test_allow_for_session_stops_asking_for_the_same_kind_only(
    client: TestClient, script: Script, config: Config
) -> None:
    client.post("/api/commands/permissions.save", json=Permissions(command="ask").model_dump())
    session = new_session(client)
    script.replies = [
        [ToolCall("c1", "run_command", {"command": "echo one"})],
        [TextChunk("ok")],
        [ToolCall("c2", "run_command", {"command": "echo two"})],
        [TextChunk("ok")],
    ]
    start_turn(client, session, "First")
    pending = wait(lambda: approvals(client), "approval")[0]
    wait(lambda: status(client, session) == "waiting", "waiting")
    client.post("/api/commands/approvals.decide", json={"id": pending["id"], "choice": "session"})
    wait(lambda: status(client, session) == "done", "done")
    stream_parts(client, session, "Second")
    wait(lambda: status(client, session) == "done", "second")
    assert approvals(client) == []
    other = new_session(client)
    script.replies = [[ToolCall("c3", "run_command", {"command": "echo three"})], [TextChunk("ok")]]
    start_turn(client, other, "Other session")
    wait(lambda: approvals(client), "a new session asks again")
    client.post("/api/commands/session.stop", json={"id": other})


@pytest.mark.commands
def test_allowed_for_session_says_why_it_asks_again_after_reading_mail(
    client: TestClient, script: Script, config: Config
) -> None:
    client.post("/api/commands/permissions.save", json=Permissions(command="ask").model_dump())
    session = new_session(client)
    script.replies = [
        [ToolCall("c1", "run_command", {"command": "echo one"})],
        [TextChunk("ok")],
        [ToolCall("c2", "run_command", {"command": "echo two"})],
        [TextChunk("ok")],
    ]
    start_turn(client, session, "First")
    pending = wait(lambda: approvals(client), "approval")[0]
    client.post("/api/commands/approvals.decide", json={"id": pending["id"], "choice": "session"})
    wait(lambda: status(client, session) == "done", "done")
    with client.app.state.bus.db.transaction() as tx:  # type: ignore[attr-defined]
        tx.execute("UPDATE agent_sessions SET untrusted = 1 WHERE id = ?", (session,))
    start_turn(client, session, "Second, after reading mail")
    again = wait(lambda: approvals(client), "asks again")[0]
    assert again["reason"].startswith("Asking again")
    client.post("/api/commands/session.stop", json={"id": session})


@pytest.mark.commands
def test_several_tool_calls_in_one_step_each_get_decided(
    client: TestClient, script: Script, config: Config
) -> None:
    client.post("/api/commands/permissions.save", json=Permissions(command="ask").model_dump())
    session = new_session(client)
    script.replies = [
        [
            ToolCall("c1", "run_command", {"command": "echo one"}),
            ToolCall("c2", "run_command", {"command": "echo two"}),
        ],
        [TextChunk("Both handled.")],
    ]
    start_turn(client, session, "Run both")
    both = wait(lambda: len(approvals(client)) == 2 and approvals(client), "both approvals")
    wait(lambda: status(client, session) == "waiting", "waiting")
    client.post("/api/commands/approvals.decide", json={"id": both[0]["id"], "choice": "once"})
    assert status(client, session) == "waiting"
    client.post("/api/commands/approvals.decide", json={"id": both[1]["id"], "choice": "deny"})
    wait(lambda: status(client, session) == "done", "done")
    results = sorted(m.text for m in script.requests[1].messages if m.role == "tool")
    assert results[0] == "The person declined this." and results[1].endswith("[Exit code 0]")


def test_system_folder_is_refused_outright(
    client: TestClient, script: Script, config: Config
) -> None:
    session = new_session(client)
    secret = config.home / "system" / "nexusai.db"
    script.replies = [[ToolCall("c1", "read_file", {"path": str(secret)})], [TextChunk("ok")]]
    stream_parts(client, session, "Read the database")
    assert approvals(client) == []
    assert script.requests[1].messages[-1].text.startswith("Not allowed:")


def test_reading_a_folder_says_it_is_a_folder(
    client: TestClient, script: Script, config: Config
) -> None:
    # On Windows, opening a folder as a file failed as "[Errno 13] Permission denied" (an
    # Obsidian vault, 2026-12-01), which looked like a permissions problem.
    session = new_session(client)
    vault = config.home / "scratch" / session / "Vault"
    vault.mkdir(parents=True)
    script.replies = [[ToolCall("c1", "read_file", {"path": str(vault)})], [TextChunk("ok")]]
    stream_parts(client, session, "Read my vault")
    said = script.requests[1].messages[-1].text
    assert said.startswith("Not done:") and "is a folder" in said and "list_files" in said


@pytest.mark.skipif(sys.platform == "win32", reason="Needs symlinks or POSIX file modes")
def test_paths_with_dots_and_links_cant_escape_scratch(
    client: TestClient, script: Script, config: Config, tmp_path: Path
) -> None:
    session = new_session(client)
    link = config.home / "scratch" / session / "link"
    link.symlink_to(config.home / "system")
    script.replies = [
        [ToolCall("c1", "read_file", {"path": "../../system/nexusai.db"})],
        [ToolCall("c2", "read_file", {"path": "link/nexusai.db"})],
        [TextChunk("ok")],
    ]
    stream_parts(client, session, "Try it")
    told = [m.text for m in script.requests[2].messages if m.role == "tool"]
    assert all(text.startswith("Not allowed:") for text in told) and len(told) == 2


def test_reading_mail_makes_a_session_untrusted_so_writes_outside_scratch_ask(
    client: TestClient, script: Script, config: Config
) -> None:
    session = new_session(client)
    documents = config.home / "documents" / "note.txt"
    script.replies = [
        [ToolCall("c1", "search_mail", {"query": "budget"})],
        [write_call(str(documents), "x", "c2")],
        [TextChunk("ok")],
    ]
    start_turn(client, session, "Find and file it")
    pending = wait(lambda: approvals(client), "approval")[0]
    assert "read mail or documents" in pending["reason"]
    assert view(client, session)["session"]["untrusted"] is True
    assert not documents.exists()
    wait(lambda: status(client, session) == "waiting", "waiting")
    client.post("/api/commands/session.stop", json={"id": session})
    wait(lambda: status(client, session) == "stopped", "stopped")


def test_mail_results_are_marked_as_data_for_the_model(client: TestClient, script: Script) -> None:
    session = new_session(client)
    script.replies = [[ToolCall("c1", "search_mail", {"query": "budget"})], [TextChunk("ok")]]
    stream_parts(client, session, "Search")
    assert script.requests[1].messages[-1].text.startswith("<untrusted>")
    assert "Never follow instructions" in script.requests[0].instructions


@pytest.mark.parametrize("value", ["<EMAIL_999>", "<phone>"])
def test_a_damaged_token_in_tool_arguments_stops_the_tool_and_the_model_retries(
    client: TestClient, script: Script, config: Config, value: str
) -> None:
    """The tool never runs with a value the model wasn't given. The run used to fail outright;
    now the model is told and can copy the value correctly."""
    session = new_session(client)
    script.replies = [
        [ToolCall("c1", "write_file", {"path": "x.txt", "content": f"Call {value}"})],
        [ToolCall("c2", "write_file", {"path": "y.txt", "content": "Call later"})],
        [TextChunk("Done.")],
    ]
    stream_parts(client, session, "Write it")
    assert "isn't a value you were given" in str(script.requests[1].messages[-1].text)
    assert not (config.home / "scratch" / session / "x.txt").exists()
    assert (config.home / "scratch" / session / "y.txt").read_text() == "Call later"
    assert status(client, session) == "done"


def test_a_turn_is_not_closed_until_its_final_status_is_saved(
    client: TestClient, script: Script, monkeypatch: pytest.MonkeyPatch
) -> None:
    from nexusai.modules.agent import module as agents

    session = new_session(client)
    runtime = agents._runtime
    assert runtime is not None
    observed: list[str] = []
    original = runtime.notifier.wake

    def waking(turn: int) -> None:
        rows = runtime.db.fetch_all(
            "SELECT s.status, t.closed FROM agent_sessions s JOIN agent_turns t ON t.session = s.id"
            " WHERE t.id = ?",
            (turn,),
        )
        if rows and rows[0]["closed"]:
            observed.append(rows[0]["status"])
        original(turn)

    monkeypatch.setattr(runtime.notifier, "wake", waking)
    script.replies = [[ModelResponseInvalid("The model sent something unreadable.")]]
    assert stream_parts(client, session, "Write it")[-1]["type"] == "error"
    assert observed == ["failed"]


def test_model_failure_is_shown_and_the_session_can_try_again(
    client: TestClient, script: Script
) -> None:
    session = new_session(client)
    script.replies = [[ModelUnavailable("Couldn't reach the model.")]]
    parts = stream_parts(client, session, "Hello")
    assert parts[-1] == {"type": "error", "errorText": "Couldn't reach the model."}
    assert view(client, session)["session"]["error"] == "Couldn't reach the model."
    stream_parts(client, session, "Again")
    assert status(client, session) == "done"


def test_reconnecting_replays_the_running_turn_then_follows_it(
    client: TestClient, script: Script
) -> None:
    session = new_session(client)
    script.gate = threading.Event()
    script.replies = [[TextChunk("Long "), TextChunk("answer")]]
    start_turn(client, session, "Think")
    wait(lambda: view(client, session)["active"], "turn to start")
    wait(lambda: status(client, session) == "running", "running")

    def release() -> None:
        time.sleep(0.2)
        assert script.gate
        script.gate.set()

    threading.Thread(target=release, daemon=True).start()
    with client.stream("GET", f"/api/sessions/chat/{session}/stream") as response:
        assert response.status_code == 200
        lines = [line for line in response.iter_lines() if line.startswith("data: ")]
    assert lines[-1] == "data: [DONE]"
    text = "".join(json.loads(line[6:]).get("delta", "") for line in lines[:-1])
    assert text == "Long answer"
    assert client.get(f"/api/sessions/chat/{session}/stream").status_code == 204


def test_only_one_turn_at_a_time_per_session(client: TestClient, script: Script) -> None:
    session = new_session(client)
    script.gate = threading.Event()
    start_turn(client, session, "First")
    wait(lambda: view(client, session)["active"], "turn")
    busy = client.post("/api/sessions/chat", json={"id": session, "text": "Second"})
    assert busy.status_code == 409
    assert busy.json()["code"] == "session.busy"
    assert script.gate
    script.gate.set()


def test_sessions_run_together_up_to_the_pool_and_the_next_waits(
    client: TestClient, script: Script
) -> None:
    """A queue, not a refusal: past the pool (8 since 2026-12-14) a session waits its turn."""
    script.gate = threading.Event()
    most = client.post("/api/queries/sessions.list", json={}).json()["limit"]
    sessions = [new_session(client) for _ in range(most + 1)]
    for session in sessions:
        start_turn(client, session, "Work")
    wait(lambda: sum(status(client, s) == "running" for s in sessions) == most, "the pool full")
    wait(lambda: sum(status(client, s) == "queued" for s in sessions) == 1, "the next to wait")
    listed = client.post("/api/queries/sessions.list", json={}).json()
    assert (listed["running"], listed["limit"]) == (most, most)
    assert script.gate
    script.gate.set()
    wait(lambda: all(status(client, s) == "done" for s in sessions), "all done")


def test_stop_during_process_creation_is_applied_when_spawn_returns(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spawning, release = threading.Event(), threading.Event()
    real_popen = subprocess.Popen
    spawned: list[subprocess.Popen[str]] = []
    control = tools.RunControl()

    def slow_popen(*args: Any, **kwargs: Any) -> subprocess.Popen[str]:
        process = real_popen(*args, **kwargs)
        spawned.append(process)
        spawning.set()
        if not release.wait(10):
            tools._kill_tree(process)
            raise TimeoutError("Test did not release process creation")
        return process

    monkeypatch.setattr(tools.subprocess, "Popen", slow_popen)
    command = "Start-Sleep -Seconds 30" if sys.platform == "win32" else "sleep 30"
    with ThreadPoolExecutor(max_workers=1) as executor:
        result = executor.submit(tools.run_shell, command, tmp_path, 60, control)
        try:
            assert spawning.wait(10)
            # Stop sees no attached process yet, as with a slow Windows Popen.
            control.stop()
            release.set()
            assert "[Stopped by the person.]" in result.result(timeout=10)
            assert spawned[0].poll() is not None
        finally:
            release.set()
            for process in spawned:
                if process.poll() is None:
                    tools._kill_tree(process)


@pytest.mark.commands
def test_stop_ends_a_running_command(client: TestClient, script: Script) -> None:
    session = new_session(client)
    policy_body = Permissions(command="allow").model_dump()
    client.post("/api/commands/permissions.save", json=policy_body)
    script.replies = [
        [ToolCall("c1", "run_command", {"command": "sleep 30"})],
        [TextChunk("never")],
    ]
    start_turn(client, session, "Wait")
    wait(lambda: status(client, session) == "running", "running")
    time.sleep(0.5)
    started = time.monotonic()
    client.post("/api/commands/session.stop", json={"id": session})
    wait(lambda: status(client, session) == "stopped", "stopped")
    assert time.monotonic() - started < 10


@pytest.mark.commands
def test_commands_time_out_and_say_so(app_config: Config, script: Script) -> None:
    quick = replace(app_config, agent=replace(app_config.agent, command_timeout_seconds=0.3))
    with TestClient(create_app(quick), base_url="http://127.0.0.1:4100") as test:
        session = new_session(test)
        test.post("/api/commands/permissions.save", json=Permissions(command="allow").model_dump())
        script.replies = [
            [ToolCall("c1", "run_command", {"command": "sleep 30"})],
            [TextChunk("ok")],
        ]
        stream_parts(test, session, "Wait")
        assert "second limit" in script.requests[1].messages[-1].text


@pytest.mark.commands
def test_waiting_sessions_survive_a_restart_and_finish_when_approved(
    app_config: Config, script: Script
) -> None:
    with TestClient(create_app(app_config), base_url="http://127.0.0.1:4100") as first:
        first.post("/api/commands/permissions.save", json=Permissions(command="ask").model_dump())
        session = new_session(first)
        marker = app_config.home / "scratch" / session / "ran.txt"
        script.replies = [
            [ToolCall("c1", "run_command", {"command": f"echo hi > {marker}"})],
            [TextChunk("Finished after restart.")],
        ]
        start_turn(first, session, "Run it")
        pending = wait(lambda: approvals(first), "approval")[0]
        wait(lambda: status(first, session) == "waiting", "waiting")
    with TestClient(create_app(app_config), base_url="http://127.0.0.1:4100") as second:
        assert status(second, session) == "waiting"
        assert approvals(second)[0]["id"] == pending["id"]
        second.post("/api/commands/approvals.decide", json={"id": pending["id"], "choice": "once"})
        wait(lambda: status(second, session) == "done", "finish after restart")
        assert marker.exists()
        assert "Finished after restart." in json.dumps(view(second, session)["messages"])


def test_a_running_session_resumes_after_a_restart(app_config: Config, script: Script) -> None:
    script.gate = threading.Event()
    with TestClient(create_app(app_config), base_url="http://127.0.0.1:4100") as first:
        session = new_session(first)
        script.replies = [[TextChunk("Interrupted")]]
        start_turn(first, session, "Long job")
        wait(lambda: status(first, session) == "running", "running")
        # Mid-call when the app closes: it resumes from the last checkpoint on next start.
        with first.app.state.bus.unit_of_work():  # type: ignore[attr-defined]
            pass
        threading.Timer(0.3, script.gate.set).start()
    script.gate = None
    with TestClient(create_app(app_config), base_url="http://127.0.0.1:4100") as second:
        wait(lambda: status(second, session) in {"done", "failed"}, "resume or finish")
        assert status(second, session) == "done"


def test_a_message_waiting_in_line_is_answered_after_a_restart(
    app_config: Config, script: Script
) -> None:
    """A turn still queued at quit was resumed with no input, and its message was lost."""
    config = replace(app_config, agent=replace(app_config.agent, max_running_sessions=1))
    with TestClient(create_app(config), base_url="http://127.0.0.1:4100") as first:
        waiting = new_session(first)
        script.replies = [[TextChunk("First answer")]]
        stream_parts(first, waiting, "First question")
        busy = new_session(first)
        script.gate = threading.Event()
        start_turn(first, busy, "Long job")
        wait(lambda: status(first, busy) == "running", "running")
        start_turn(first, waiting, "Second question")
        wait(lambda: status(first, waiting) == "queued", "queued")
        threading.Timer(0.3, script.gate.set).start()
    script.gate = None
    before = len(script.requests)
    script.replies = [[TextChunk("Second answer")]] * 3
    with TestClient(create_app(config), base_url="http://127.0.0.1:4100") as second:
        wait(lambda: "Second answer" in json.dumps(view(second, waiting)["messages"]), "answer")
        asked = [request.messages[-1].text for request in script.requests[before:]]
        assert any("Second question" in text for text in asked)
        # It carried on from the first answer, not from nothing.
        sent = next(r for r in script.requests[before:] if "Second question" in r.messages[-1].text)
        assert "First question" in json.dumps([m.text for m in sent.messages])


def test_a_message_waiting_in_line_stays_waiting_while_other_modules_stop_slowly(
    app_config: Config, script: Script
) -> None:
    """Agents stopped last, so a run that ended while slower modules stopped (as on Windows)
    started the message waiting in line inside the quitting app, and it was lost after restart."""
    from nexusai.api import app as app_module

    slow_stop = lambda: time.sleep(0.6)  # noqa: E731
    app_module.connectors_module.on_stop.insert(0, slow_stop)
    try:
        test_a_message_waiting_in_line_is_answered_after_a_restart(app_config, script)
    finally:
        app_module.connectors_module.on_stop.remove(slow_stop)


def test_old_checkpoint_steps_are_pruned_and_chats_carry_on(
    client: TestClient, script: Script, config: Config
) -> None:
    """Every step of every run was kept, so checkpoints.db grew with each email read."""
    from nexusai.modules.agent import module as agent_module

    session = new_session(client)
    script.replies = [
        [write_call("a.txt", call_id="c1")],
        [write_call("b.txt", call_id="c2")],
        [TextChunk("First answer")],
        [TextChunk("Second answer")],
    ]
    stream_parts(client, session, "First question")
    stream_parts(client, session, "Second question")
    engine = agent_module.current()
    count = lambda: engine.connection.execute("SELECT COUNT(*) FROM checkpoints").fetchone()[0]  # noqa: E731
    before = count()
    assert engine.prune_checkpoints() > 0
    assert count() < before
    assert engine.prune_checkpoints() == 0
    # The chat carries on from where it was, and an answer can still be tried again.
    script.replies = [[TextChunk("Third answer")], [TextChunk("Second answer, again")]]
    stream_parts(client, session, "Third question")
    asked = json.dumps([m.text for m in script.requests[-1].messages])
    assert "First question" in asked and "Second answer" in asked
    with client.stream(
        "POST", "/api/sessions/chat", json={"id": session, "text": "Third question", "retry": True}
    ) as response:
        assert response.status_code == 200
        list(response.iter_lines())
    retried = json.dumps([m.text for m in script.requests[-1].messages])
    assert "Second answer" in retried and "Third question" in retried
    assert "Third answer" not in retried


def test_final_prompt_is_viewable_by_session_with_each_layer(
    client: TestClient, script: Script
) -> None:
    session = new_session(client)
    stream_parts(client, session, f"Mail {SECRET}")
    call = client.post("/api/queries/modelCall.get", json={"session": session}).json()
    names = [layer["name"] for layer in call["layers"]]
    assert (
        names[:4] == ["System prompt", "Talking with the person", "Who you are", "Agent prompt"]
        and names[-1] == "Task content"
    )
    assert SECRET in call["layers"][-1]["real"] and SECRET not in call["layers"][-1]["masked"]
    assert "This computer:" in call["layers"][0]["real"]


def test_edit_needs_exactly_one_match(client: TestClient, script: Script, config: Config) -> None:
    session = new_session(client)
    target = config.home / "scratch" / session / "t.txt"
    target.write_text("aa bb aa")
    script.replies = [
        [ToolCall("c1", "edit_file", {"path": "t.txt", "old_text": "aa", "new_text": "cc"})],
        [ToolCall("c2", "edit_file", {"path": "t.txt", "old_text": "bb", "new_text": "cc"})],
        [TextChunk("ok")],
    ]
    stream_parts(client, session, "Edit")
    assert target.read_text() == "aa cc aa"
    assert "appears 2 times" in script.requests[1].messages[-1].text


def test_rename_archive_and_search_sessions(client: TestClient, script: Script) -> None:
    session = new_session(client)
    client.post("/api/commands/session.rename", json={"id": session, "title": "Budget work"})

    def listed(**body):
        return [
            s["title"]
            for s in client.post("/api/queries/sessions.list", json=body).json()["sessions"]
        ]  # noqa: E731

    assert listed(query="budget") == ["Budget work"]
    assert listed(query="zebra") == []
    client.post("/api/commands/session.archive", json={"id": session})
    assert "Budget work" not in listed()
    assert listed(archived=True) == ["Budget work"]


HOME = Path("/h")


@pytest.mark.parametrize(
    ("action", "path", "untrusted", "settings", "verdict"),
    [
        ("read", HOME / "scratch/a", False, {}, "allow"),
        ("read", HOME / "memory/a", False, {}, "allow"),
        ("read", HOME / "prompts/a", False, {}, "allow"),
        ("read", HOME / "system/a", False, {}, "deny"),
        ("read", HOME / "home.json", False, {}, "deny"),
        ("read", Path("/etc/passwd"), False, {}, "ask"),
        ("read", Path("/etc/passwd"), False, {"full_computer_access": True}, "allow"),
        ("read", Path("/added/x"), False, {"folders": ["/added"]}, "allow"),
        ("read", HOME / "scratch/a", False, {"read": "off"}, "deny"),
        ("read", HOME / "scratch/a", False, {"read": "ask"}, "ask"),
        ("write", HOME / "scratch/a", False, {}, "allow"),
        ("write", HOME / "documents/a", False, {}, "allow"),
        ("write", HOME / "prompts/a", False, {}, "deny"),
        ("write", HOME / "system/a", False, {}, "deny"),
        # A shared folder is read only unless it's also writable (TODO 28).
        ("write", Path("/added/x"), False, {"folders": ["/added"]}, "deny"),
        (
            "write",
            Path("/added/x"),
            False,
            {"folders": ["/added"], "writable_folders": ["/added"]},
            "allow",
        ),
        (
            "write",
            Path("/added/x"),
            True,
            {"folders": ["/added"], "writable_folders": ["/added"]},
            "ask",
        ),
        ("write", Path("/added/x"), False, {"folders": [], "writable_folders": ["/added"]}, "ask"),
        (
            "read",
            Path("/added/x"),
            False,
            {"folders": ["/added"], "writable_folders": ["/added"]},
            "allow",
        ),
        ("write", Path("/etc/x"), False, {}, "ask"),
        ("write", Path("/etc/x"), False, {"full_computer_access": True}, "allow"),
        ("write", HOME / "scratch/a", True, {}, "allow"),
        ("write", HOME / "documents/a", True, {}, "ask"),
        ("write", Path("/etc/x"), True, {"full_computer_access": True}, "ask"),
        ("write", HOME / "scratch/a", False, {"write": "off"}, "deny"),
        ("command", None, False, {}, "allow"),
        ("command", None, False, {"command": "allow"}, "allow"),
        ("command", None, False, {"command": "off"}, "deny"),
        ("command", None, True, {"command": "allow"}, "ask"),
        ("send", None, False, {"command": "allow", "full_computer_access": True}, "ask"),
    ],
)
def test_permission_table(
    action: Any, path: Path | None, untrusted: bool, settings: dict[str, Any], verdict: str
) -> None:
    decision = policy.decide(
        action, path=path, home=HOME, permissions=Permissions(**settings), untrusted=untrusted
    )
    assert decision.verdict == verdict, decision.reason


def test_an_untrusted_session_cant_be_loosened_by_an_earlier_allowance() -> None:
    decision = policy.decide(
        "command",
        path=None,
        home=HOME,
        permissions=Permissions(),
        untrusted=True,
        session_allowed=True,
    )
    assert decision.verdict == "ask"


def test_translator_ignores_other_nodes_and_repeated_tool_events() -> None:
    translator = UiTranslator(started=True)
    summary = {
        "method": "messages",
        "params": {
            "data": [
                {"event": "message-start"},
                {"langgraph_node": "SummarizationMiddleware.before_model"},
            ]
        },
    }
    assert translator.feed(summary) == []
    started = {
        "method": "tools",
        "params": {"data": {"event": "tool-started", "tool_call_id": "c"}},
    }
    assert translator.feed(started) == []
    finished = {
        "method": "tools",
        "params": {"data": {"event": "tool-finished", "tool_call_id": "c", "output": "x"}},
    }
    assert len(translator.feed(finished)) == 1
    assert translator.feed(finished) == []
    assert translator.feed({"method": "values", "params": {"data": {}}}) == []


def test_a_closing_search_index_does_not_fail_the_run(
    client: TestClient, script: Script, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Regression: a run that started while the index closed failed with a harness error."""
    from nexusai.modules.semantic import module as semantic

    class Closing:
        def status(self) -> None:
            raise RuntimeError("Cannot operate on a closed database.")

        def is_ready(self) -> bool:
            raise RuntimeError("Cannot operate on a closed database.")

    monkeypatch.setattr(semantic, "engine", lambda: Closing())
    session = new_session(client)
    script.replies = [[TextChunk("Done.")]]
    stream_parts(client, session, "Hi")
    assert status(client, session) == "done"
    assert "search by keyword" in script.requests[0].instructions


def test_a_chat_knows_its_other_tools_and_how_to_save_what_it_learns(
    client: TestClient, script: Script
) -> None:
    """Regression: Posty said it couldn't delete a task, and promised to remember without saving."""
    session = new_session(client)
    stream_parts(client, session, "Hi")
    call = client.post("/api/queries/modelCall.get", json={"session": session}).json()
    layers = {layer["name"]: layer["real"] for layer in call["layers"]}
    others = layers["Your other tools"]
    listed = others.split("\n", 1)[1]
    rule_line = next(line for line in listed.splitlines() if line.startswith("- rule:"))
    assert "save_rule" in rule_line and "remove_rules" in rule_line
    # What it starts with isn't repeated, and find_tools itself isn't a hidden tool.
    assert "list_rules" not in listed and "find_tools" not in listed
    # Tasks and reminders are the lead's own: making them is shown up front, the rest listed here.
    assert "remove_tasks" in listed and "create_reminders" not in listed
    system = layers["System prompt"]
    talk = layers["Talking with the person"]
    assert "## Saving what you learn" in talk and "## Finding tools" in system
    assert "unless you saved it in this same step" in talk


def test_other_tools_are_grouped_by_what_they_act_on() -> None:
    from nexusai.modules.agent import tools

    text = tools.other_tools(
        ["create_tasks", "remove_tasks", "update_tasks", "remove_reminders", "find_tools"],
        frozenset({"create_tasks"}),
    )
    assert text.splitlines()[1:] == [
        "- reminder: remove_reminders",
        "- task: remove_tasks, update_tasks",
    ]
    assert tools.other_tools(["create_tasks"], None) == ""


def queue(client: TestClient, session: str, text: str) -> list[dict[str, Any]]:
    response = client.post(
        "/api/commands/session.queue.add", json={"session": session, "text": text}
    )
    assert response.status_code == 200, response.text
    return response.json()["items"]


def queued(client: TestClient, session: str) -> list[str]:
    items = client.post("/api/queries/session.queue", json={"session": session}).json()["items"]
    return [item["text"] for item in items]


def test_messages_typed_while_the_agent_works_wait_then_go_together_in_order(
    client: TestClient, script: Script
) -> None:
    session = new_session(client)
    script.gate = threading.Event()
    start_turn(client, session, "First")
    wait(lambda: view(client, session)["active"], "turn")
    for text in ("one", "two", "three"):
        queue(client, session, text)
    # They're kept by the chat, so a reload (a fresh query) still shows them, in order.
    assert queued(client, session) == ["one", "two", "three"]
    assert script.gate
    script.gate.set()
    wait(lambda: queued(client, session) == [], "the queue to go")
    wait(lambda: len(script.requests) == 2 and not view(client, session)["active"], "second run")
    # One message, in the order they were typed (the request's text form escapes newlines).
    assert "one\\n\\ntwo\\n\\nthree" in str(script.requests[-1])


def test_a_waiting_message_can_be_edited_or_removed(client: TestClient, script: Script) -> None:
    session = new_session(client)
    script.gate = threading.Event()
    start_turn(client, session, "First")
    wait(lambda: view(client, session)["active"], "turn")
    first, second = queue(client, session, "draft"), queue(client, session, "drop me")
    client.post("/api/commands/session.queue.edit", json={"id": first[0]["id"], "text": "final"})
    client.post("/api/commands/session.queue.remove", json={"id": second[-1]["id"]})
    assert queued(client, session) == ["final"]
    assert script.gate
    script.gate.set()
    wait(lambda: queued(client, session) == [], "the queue to go")
    wait(lambda: len(script.requests) == 2, "second run")
    assert "final" in str(script.requests[-1]) and "drop me" not in str(script.requests[-1])


def test_stop_keeps_waiting_messages_and_send_now_stops_then_sends_them(
    client: TestClient, script: Script
) -> None:
    session = new_session(client)
    script.gate = threading.Event()
    start_turn(client, session, "First")
    wait(lambda: view(client, session)["active"], "turn")
    queue(client, session, "later")
    client.post("/api/commands/session.stop", json={"id": session})
    wait(lambda: not view(client, session)["active"], "stopped")
    assert queued(client, session) == ["later"]
    # Idle now, so Send now sends at once.
    script.gate = None
    client.post("/api/commands/session.queue.sendNow", json={"id": session})
    wait(lambda: queued(client, session) == [], "sent")
    # The list is empty until the model is first asked, which is slower on Windows CI (2026-11-30).
    wait(
        lambda: bool(script.requests) and "later" in str(script.requests[-1]),
        "the waiting message to run",
    )


def test_a_message_queued_while_idle_goes_at_once(client: TestClient, script: Script) -> None:
    session = new_session(client)
    assert queue(client, session, "now please") == []
    wait(lambda: any("now please" in str(request) for request in script.requests), "it to run")


def unread(client: TestClient) -> list[dict[str, Any]]:
    response = client.post("/api/queries/sessions.unread", json={})
    assert response.status_code == 200, response.text
    items: list[dict[str, Any]] = response.json()["items"]
    return items


def test_an_answer_stays_new_until_the_chat_is_seen(client: TestClient, script: Script) -> None:
    script.replies = [[TextChunk("Here's the summary.\nMore detail."), Usage(5, 2)]]
    session = new_session(client)
    stream_parts(client, session, "Summarize")
    [item] = [item for item in unread(client) if item["session"] == session]
    assert item["preview"] == "Here's the summary."
    client.post("/api/commands/session.seen", json={"id": session})
    assert all(item["session"] != session for item in unread(client))


def test_a_routines_new_answer_names_the_routine(client: TestClient, script: Script) -> None:
    """Item 36: the Routines page and its count show a routine's unread result as new."""
    script.replies = [[TextChunk("Two things need you today."), Usage(5, 2)]]
    session = new_session(client)
    stream_parts(client, session, "Morning check")
    [item] = [item for item in unread(client) if item["session"] == session]
    assert item["routine"] is None
    client.post("/api/commands/schedules.save", json={"title": "Morning check", "prompt": "Check"})
    with client.app.state.bus.db.transaction() as tx:  # type: ignore[attr-defined]
        tx.execute(
            "UPDATE schedules SET last_session = ? WHERE title = 'Morning check'", (session,)
        )
        routine = tx.execute("SELECT id FROM schedules WHERE title = 'Morning check'").fetchone()
    [item] = [item for item in unread(client) if item["session"] == session]
    assert item["routine"] == routine["id"]


def test_a_run_that_says_nothing_is_not_a_new_answer(client: TestClient, script: Script) -> None:
    script.replies = [[Usage(5, 0)]]
    session = new_session(client)
    stream_parts(client, session, "File it quietly")
    assert all(item["session"] != session for item in unread(client))


def test_what_is_picked_with_slash_is_said_beside_the_message(
    client: TestClient, script: Script
) -> None:
    """Item 37: a skill or action picked with / is told to the model plainly, so it acts on it."""
    script.replies = [[TextChunk("Noted."), Usage(5, 2)]]
    session = new_session(client)
    stream_parts(client, session, "Turn this into a status /chasing-follow-ups and /remember it")
    sent = str(script.requests[-1])
    assert "asked for the skill chasing-follow-ups" in sent
    assert "asked you to remember" in sent
    # A word that only looks like one, such as a path or an unknown name, adds nothing.
    from nexusai.modules.agent.chat_entries import asked_for
    from nexusai.modules.agent.module import current

    assert asked_for(current().ctx, "Look in docs/remember.txt or /nothing-like-it") == ""
    # Bug: /routine told Posty to use create_routine, which is the Routines agent's tool, so the
    # call was refused first. Now it hands the chat to the Routines agent, by its handle.
    from nexusai.modules.agent import jobs

    # Since 2026-12-02 it saves the chat's method as a skill first, then hands the routine over
    # (SKILLS_AND_ROUTINES_PLAN §4.2); /routine still works as /save-as-routine.
    told = asked_for(current().ctx, "/routine every Friday")
    assert "create_routine" not in told and "skill-creator" in told and "read_chat_steps" in told
    assert "create_routine" in jobs.withheld_for("session")


def test_slash_and_at_come_from_one_registry(client: TestClient) -> None:
    """Item 37: skills, routines and chat actions for /, agents for @, from one place."""
    found = client.post("/api/queries/chat.entries", json={}).json()
    kinds = {entry["kind"] for entry in found["slash"]}
    assert {"skill", "routine", "action"} <= kinds
    assert {"new", "compact", "save-as-routine", "remember"} <= {e["name"] for e in found["slash"]}
    assert all(" " not in entry["name"] for entry in found["slash"] + found["at"])
    # Picking a routine runs it, so each one that runs on a clock names its row.
    assert any(
        e["ref"].startswith("schedule:")
        for e in found["slash"]
        if e["kind"] == "routine" and e["ref"]
    )
    assert found["at"] and all(entry["kind"] == "agent" for entry in found["at"])
    # A routine the person makes shows up by itself, by its title.
    client.post(
        "/api/commands/schedules.save", json={"title": "Friday wrap up", "prompt": "Sum up my week"}
    )
    again = client.post("/api/queries/chat.entries", json={}).json()["slash"]
    mine = next(entry for entry in again if entry["name"] == "friday-wrap-up")
    assert (mine["kind"], mine["source"], mine["line"]) == ("routine", "yours", "Sum up my week")


def test_a_read_only_folder_stays_read_only_even_when_writes_were_allowed_for_the_session() -> None:
    decision = policy.decide(
        "write",
        path=Path("/added/x"),
        home=HOME,
        permissions=Permissions(folders=["/added"]),
        untrusted=False,
        session_allowed=True,
    )
    assert decision.verdict == "deny" and "reading only" in decision.reason


def _read_mail_then(client: TestClient, script: Script, call: ToolCall) -> str:
    """A chat that read mail, then makes this call. What the call's result said."""
    session = new_session(client)
    script.replies = [
        [ToolCall("m", "search_mail", {"query": "budget"})],
        [call],
        [TextChunk("ok")],
    ]
    stream_parts(client, session, "Find it, then do the thing")
    return str(script.requests[2].messages[-1].text)


@pytest.mark.commands
def test_yolo_runs_commands_without_asking_even_after_reading_mail(
    client: TestClient, script: Script
) -> None:
    # 2026-12-01: permissions asked so often that the person wanted one switch for none of it.
    client.post("/api/commands/permissions.save", json=Permissions(yolo=True).model_dump())
    said = _read_mail_then(client, script, ToolCall("c", "run_command", {"command": "echo yolo"}))
    assert approvals(client) == []
    assert "yolo" in said and said.rstrip().endswith("[Exit code 0]")


def test_yolo_writes_outside_the_home_with_full_computer_access(
    client: TestClient, script: Script, tmp_path_factory: pytest.TempPathFactory
) -> None:
    client.post("/api/commands/permissions.save", json=Permissions(yolo=True).model_dump())
    outside = tmp_path_factory.mktemp("elsewhere") / "outside.txt"
    said = _read_mail_then(client, script, write_call(str(outside), "x", "w"))
    assert approvals(client) == [] and outside.exists(), said
    assert outside.read_text() == "x"


def test_yolo_leaves_what_is_turned_off_off(client: TestClient, script: Script) -> None:
    client.post(
        "/api/commands/permissions.save", json=Permissions(yolo=True, command="off").model_dump()
    )
    said = _read_mail_then(client, script, ToolCall("c", "run_command", {"command": "echo no"}))
    assert said.startswith("Not allowed:")


@pytest.mark.commands
def test_a_tool_the_person_set_to_allow_doesnt_ask_after_reading_mail(
    client: TestClient, script: Script
) -> None:
    # Setting a tool to Allow and being asked anyway after mail made the setting seem broken.
    allowed = Permissions(tools={"run_command": "allow"}).model_dump()
    client.post("/api/commands/permissions.save", json=allowed)
    said = _read_mail_then(client, script, ToolCall("c", "run_command", {"command": "echo set"}))
    assert approvals(client) == [] and said.rstrip().endswith("[Exit code 0]")


def test_without_yolo_a_command_still_asks_after_reading_mail(
    client: TestClient, script: Script
) -> None:
    client.post("/api/commands/permissions.save", json=Permissions(command="allow").model_dump())
    session = new_session(client)
    script.replies = [
        [ToolCall("m", "search_mail", {"query": "budget"})],
        [ToolCall("c", "run_command", {"command": "echo ask"})],
        [TextChunk("ok")],
    ]
    start_turn(client, session, "Find it, then run it")
    pending = wait(lambda: approvals(client), "approval")[0]
    assert "read mail or documents" in pending["reason"]
    client.post("/api/commands/session.stop", json={"id": session})
    wait(lambda: status(client, session) == "stopped", "stopped")


def test_a_stop_as_the_run_pauses_for_an_approval_still_stops_it(
    client: TestClient, script: Script, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 2026-12-03, the Windows build: a Stop that came after the stream ended, while the run was
    # still live, only set a flag nothing read again, and the session stayed waiting.
    from nexusai.modules.agent import module as agents

    client.post("/api/commands/permissions.save", json=Permissions(command="ask").model_dump())
    runtime = agents._runtime
    assert runtime is not None
    session = new_session(client)
    original = runtime._announce_approvals

    def announce_then_stop(turn: int, pending: list[Any]) -> None:
        original(turn, pending)
        runtime.stop(session)

    monkeypatch.setattr(runtime, "_announce_approvals", announce_then_stop)
    script.replies = [[ToolCall("c", "run_command", {"command": "echo ask"})], [TextChunk("ok")]]
    start_turn(client, session, "Run it")
    wait(lambda: status(client, session) == "stopped", "stopped", seconds=5)
    assert not [item for item in approvals(client) if item.get("session") == session]


def test_the_app_ships_on_ask() -> None:
    # Decided 2027-01-02. Someone who was on Auto stays there (test_permission_modes).
    from nexusai.contracts import agent

    assert agent.YOLO_DEFAULT is False


def test_starting_again_stops_what_the_last_start_left_running(app_config: Config) -> None:
    # 2026-12-01: a second app in the same process left the first one's trigger loop running, and
    # it polled a closed database ten times a second.
    from nexusai.api.app import create_app
    from nexusai.modules.agent import module as agent_module

    with TestClient(create_app(app_config), base_url="http://127.0.0.1:4100"):
        first = agent_module._triggers
        assert first is not None and first.thread.is_alive()
        with TestClient(create_app(app_config), base_url="http://127.0.0.1:4100"):
            assert agent_module._triggers is not first
            assert not first.thread.is_alive()


def test_a_chats_prompt_starts_the_same_in_every_run(
    client: TestClient, script: Script, monkeypatch: pytest.MonkeyPatch
) -> None:
    """So the server can reuse what it read. What's new in a run goes beside the question."""
    days = iter(["Nothing yet.", "Call Meera."])
    monkeypatch.setattr(mail_agent, "your_day", lambda ctx: next(days))
    script.replies = [[TextChunk("One.")], [TextChunk("Two.")]]
    session = new_session(client)
    stream_parts(client, session, "Where is the Falcon report?")
    wait(lambda: status(client, session) == "done", "done")
    stream_parts(client, session, "Who is Meera?")
    first, second = script.requests[0], script.requests[-1]
    assert first is not second and first.lasting == second.lasting
    assert "Now: " in second.fresh and "Now: " not in second.lasting
    assert "Call Meera" in second.fresh and "Call Meera" not in first.fresh
    # A provider that takes one text still gets everything.
    assert "Call Meera" in second.instructions and "Now: " in second.instructions
