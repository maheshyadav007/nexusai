"""The shared permission catalog governs ordinary chats as well as room requests."""

import json

import pytest

import test_messages as message_tests
from nexusai.contracts.agent import Permissions
from nexusai.kernel.config import Config
from nexusai.modules.agent import module as agent
from nexusai.modules.agent import policy
from nexusai.modules.agent.context import TurnRequest
from nexusai.modules.agent.providers import ModelRequest, TextChunk, ToolCall
from test_messages import Script, app, db, wait

script = message_tests.script
settings = message_tests.settings


def test_catalog_and_unknown_presets(settings: Config, script: Script) -> None:
    with app(settings) as client:
        catalog = client.post("/api/queries/permissions.modes", json={}).json()
        assert {mode["id"] for mode in catalog["modes"]} == {"auto", "plan", "confirm", "custom"}
        assert (
            client.post("/api/commands/permissions.save", json={"mode": "missing"}).status_code
            == 422
        )
        assert policy.active_mode_id(Permissions(yolo=True)) == "auto"
        assert policy.active_mode_id(Permissions(yolo=False)) == "custom"


@pytest.mark.parametrize("mode", ["plan", "auto", "confirm"])
def test_global_mode_enforces_real_tools(settings: Config, script: Script, mode: str) -> None:
    path = settings.home / "artifacts" / "global-mode.txt"

    def reply(request: ModelRequest) -> list[object]:
        if request.messages[-1].role == "tool":
            return [TextChunk("Finished")]
        return [ToolCall("write-once", "write_file", {"path": str(path), "content": "actual tool"})]

    script.reply = reply
    with app(settings) as client:
        policy.save_permissions(
            db(), Permissions(mode=mode, yolo=True, tools={"write_file": "allow"})
        )
        runtime = agent.current()
        session = runtime.create("Mode check", [], "session").id
        runtime.dispatch(TurnRequest(session, "Write the file"))
        if mode == "confirm":
            pending = wait(
                lambda: client.post("/api/queries/approvals.list", json={}).json()["approvals"],
                "confirmation",
            )[0]
            assert not path.exists()
            client.post(
                "/api/commands/approvals.decide", json={"id": pending["id"], "choice": "once"}
            ).raise_for_status()
        wait(lambda: runtime.active_turn(session) is None, "the run to finish")
        assert path.exists() is (mode != "plan")
        context = json.loads(
            db().fetch_all("SELECT context FROM agent_turns WHERE session=?", (session,))[0][
                "context"
            ]
        )
        assert context["permission_mode"] == mode
        assert context["permission_preset"]["id"] == mode


def test_presets_respect_disabled_tools() -> None:
    saved = Permissions(write="off", tools={"write_file": "off"})
    for mode in policy.PERMISSION_MODES:
        effective = policy.permissions_for_mode(saved, mode)
        assert effective.write == "off"
        assert effective.tools["write_file"] == "off"


def test_confirm_actions_keeps_routine_runs_pre_approved(settings: Config, script: Script) -> None:
    """Routine runs are pre-approved (2026-11-30); the Confirm preset doesn't stop them."""
    path = settings.home / "artifacts" / "routine.txt"

    def reply(request: ModelRequest) -> list[object]:
        if request.messages[-1].role == "tool":
            return [TextChunk("Finished")]
        return [ToolCall("w", "write_file", {"path": str(path), "content": "from a routine"})]

    script.reply = reply
    with app(settings) as client:
        policy.save_permissions(db(), Permissions(mode="confirm", tools={"write_file": "allow"}))
        runtime = agent.current()
        session = runtime.create("Routine", [], "session").id
        with db().transaction() as tx:
            tx.execute(
                "INSERT INTO trigger_runs (trigger, event, time, status, session, routine)"
                " VALUES ('schedule', 'r1', '2026-12-16', 'running', ?, 1)",
                (session,),
            )
        runtime.dispatch(TurnRequest(session, "Write the file"))
        wait(lambda: runtime.active_turn(session) is None, "the run to finish")
        assert client.post("/api/queries/approvals.list", json={}).json()["approvals"] == []
        assert path.exists()
