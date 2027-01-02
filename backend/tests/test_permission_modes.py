"""Ask and Auto govern every run, and an older choice is kept."""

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


@pytest.mark.parametrize(
    ("saved", "auto", "levels"),
    [
        ({"mode": "auto", "yolo": True}, True, {}),
        # From before there were modes: on, unless they had switched it off.
        ({}, True, {}),
        ({"yolo": False}, False, {}),
        ({"mode": None, "yolo": True}, True, {}),
        ({"mode": "custom", "yolo": True, "send": "allow"}, False, {"send": "allow"}),
        (
            {"mode": "confirm", "yolo": False, "tools": {"write_file": "allow"}},
            False,
            {"write": "ask", "command": "ask", "data": "ask", "send": "ask"},
        ),
        ({"mode": "plan", "send": "off"}, False, {"write": "ask", "data": "ask", "send": "off"}),
    ],
)
def test_a_choice_saved_under_the_old_modes_is_kept(
    saved: dict[str, object], auto: bool, levels: dict[str, str]
) -> None:
    found = Permissions.model_validate(policy.upgraded(dict(saved)))
    assert found.yolo is auto
    assert {name: getattr(found, name) for name in levels} == levels
    if saved.get("mode") == "confirm":
        assert found.tools["write_file"] == "ask"


@pytest.mark.parametrize("used_before", [True, False])
def test_someone_already_using_the_app_stays_on_auto(
    settings: Config, script: Script, used_before: bool
) -> None:
    with app(settings):
        assert policy.load_permissions(db()).yolo is False  # a new Home asks
        with db().transaction() as tx:
            if used_before:
                tx.execute("DELETE FROM onboarding")
                tx.execute("INSERT INTO onboarding (id, step, completed) VALUES (1, NULL, 1)")
            tx.execute("DELETE FROM migrations WHERE id = 'agent_policy_002'")
    with app(settings):
        assert policy.load_permissions(db()).yolo is used_before


@pytest.mark.parametrize("auto", [True, False])
def test_ask_and_auto_enforce_real_tools(settings: Config, script: Script, auto: bool) -> None:
    path = settings.home / "artifacts" / "ask-or-auto.txt"

    def reply(request: ModelRequest) -> list[object]:
        if request.messages[-1].role == "tool":
            return [TextChunk("Finished")]
        return [ToolCall("write-once", "write_file", {"path": str(path), "content": "actual tool"})]

    script.reply = reply
    with app(settings) as client:
        policy.save_permissions(db(), Permissions(yolo=auto, tools={"write_file": "ask"}))
        runtime = agent.current()
        session = runtime.create("Mode check", [], "session").id
        runtime.dispatch(TurnRequest(session, "Write the file"))
        if not auto:
            pending = wait(
                lambda: client.post("/api/queries/approvals.list", json={}).json()["approvals"],
                "confirmation",
            )
            assert len(pending) == 1 and not path.exists()
            client.post(
                "/api/commands/approvals.decide", json={"id": pending[0]["id"], "choice": "once"}
            ).raise_for_status()
        wait(lambda: runtime.active_turn(session) is None, "the run to finish")
        assert path.exists()


def test_a_run_saved_before_the_update_still_loads(settings: Config, script: Script) -> None:
    old = {"id": "confirm", "name": "Confirm actions", "description": "Ask first.",
           "instructions": "Ask.", "confirm_actions": True}  # fmt: skip
    with app(settings):
        assert policy.mode_for_context(db(), {"permission_preset": old}).confirm_actions
        assert policy.mode_for_context(db(), {"room_mode": "custom"}).id == "ask"


def test_presets_respect_disabled_tools() -> None:
    saved = Permissions(write="off", tools={"write_file": "off"})
    for mode in policy.PERMISSION_MODES:
        effective = policy.permissions_for_mode(saved, mode)
        assert effective.write == "off"
        assert effective.tools["write_file"] == "off"


def test_confirm_actions_keeps_routine_runs_pre_approved(settings: Config, script: Script) -> None:
    """Routine runs are pre-approved (2026-11-30); Ask doesn't stop them."""
    path = settings.home / "artifacts" / "routine.txt"

    def reply(request: ModelRequest) -> list[object]:
        if request.messages[-1].role == "tool":
            return [TextChunk("Finished")]
        return [ToolCall("w", "write_file", {"path": str(path), "content": "from a routine"})]

    script.reply = reply
    with app(settings) as client:
        policy.save_permissions(db(), Permissions(tools={"write_file": "ask"}))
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
