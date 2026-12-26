# ruff: noqa: F811
"""A task that starts at a time, by one wake-up, and waits for the person's yes. Scripted model."""

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from fake_mail import FakeMail
from nexusai.api.app import create_app
from nexusai.kernel.config import Config
from nexusai.modules.agent import gateway, module, task_hold, task_setup
from nexusai.modules.agent.providers import TextChunk
from task_worlds import RAVI, Posty, Run, db, idle, know, say_all, sent_to, set_up, task
from test_agent_sessions import new_session
from test_agent_work import app_config, client, connect, fake, wait  # noqa: F401 - fixtures
from test_delete_chat import ask, do


@pytest.fixture
def script(monkeypatch: pytest.MonkeyPatch) -> Posty:
    posty = Posty()
    monkeypatch.setattr(gateway, "resolve_provider", lambda _: (posty, "script-model"))
    return posty


def later(hours: int = 3) -> str:
    return f"{datetime.now() + timedelta(hours=hours):%Y-%m-%dT%H:%M}"


def spend(**given: Any) -> dict[str, Any]:
    return {
        "title": "December spend", "done_when": "They said the total is right",
        "steps": [{"text": "Add up the receipts"}, {"text": "Confirm the total with you"}], **given,
    }  # fmt: skip


def adds_up(script: Posty) -> Any:
    def play(run: Run) -> list[Any]:
        if "update_plan" not in run.called:
            # It ticks everything, also the yes it hasn't got.
            return [script.call("update_plan", steps=[{"text": t, "state": "done"} for t, _ in run.steps])]  # fmt: skip
        if "call save_checkpoint" in run.answers[-1]:
            return [script.call("save_checkpoint", summary="Total 42")]
        return [TextChunk("The total is 42. Is that right?")]

    return play


def wakeups(number: int) -> list[Any]:
    return list(
        db().fetch_all(
            "SELECT r.*, s.next_run FROM routines r JOIN schedules s ON CAST(s.id AS TEXT) = r.ref"
            " WHERE r.task = ? ORDER BY r.id",
            (number,),
        )
    )


def its_time(number: int) -> None:
    """The start has come."""
    past = datetime.now(UTC) - timedelta(minutes=1)
    with db().transaction() as tx:
        tx.execute(
            "UPDATE tasks SET start_at = ? WHERE id = ?",
            (f"{past.astimezone():%Y-%m-%dT%H:%M}", number),
        )
        past = past.replace(second=0, microsecond=0)
        tx.execute(
            "UPDATE schedules SET next_run = ?, date = ?, time = ? WHERE id ="
            " (SELECT CAST(ref AS INTEGER) FROM routines WHERE task = ?)",
            (past.isoformat(), f"{past:%Y-%m-%d}", f"{past:%H:%M}", number),
        )
    module._scheduler.poke()  # type: ignore[union-attr]


def test_the_time_they_gave_starts_it_and_it_ends_with_their_yes(
    client: TestClient, script: Posty
) -> None:
    script.plays["December spend"] = adds_up(script)
    at = later()
    session = new_session(client)
    found = set_up(client, script, spend(start_at=at), f"at {at[-5:]} add up my december spend and confirm it with me", session)  # fmt: skip
    number = found["id"]
    # Nothing to press: it's set for that time, and Posty is told the time that's really set.
    assert found["started"] and found["start_at"] == at and found["stage"] == "planned"
    [held] = wakeups(number)
    assert datetime.fromisoformat(held["next_run"]) == datetime.fromisoformat(at).astimezone()
    said = [m.text for m in script.chats[-1].messages if m.role == "tool"][-1]
    assert "begins by itself" in said and at[-5:] in said and not script.runs
    [mark] = [m for m in ask(client, "routines.day")["marks"] if m["task"] == number] or [None]
    assert mark is None or (mark["name"], mark["state"]) == ("December spend", "upcoming")
    # Changed from the list of wake-ups, it would only be set again.
    do(client, "wakeups.cancel", code=409, id=held["id"])

    its_time(number)
    wait(lambda: task(client, number)["needs"] and idle(), "it to ask")
    now = task(client, number)
    assert now["needs"] == "Confirm the total with you" and now["stage"] == "waiting_you"
    assert now["result"] == "The total is 42. Is that right?" and not now["start_at"]
    assert [s["state"] for s in now["steps"]] == ["done", "in_progress"]
    # One run, not one that worked and two that found nothing to do.
    assert len(wakeups(number)) == 1
    # One row for it in what's done and in the day.
    listed = ask(client, "wakeups.list", finished=True)["wakeups"]
    assert [w["task_title"] for w in listed if w["task"] == number] == ["December spend"]

    do(client, "tasks.step", task=number, id=now["steps"][1]["id"], done=True)
    wait(lambda: task(client, number)["status"] == "done", "it to finish")
    assert task(client, number)["result"] == "The total is 42. Is that right?"


def test_a_yes_with_steps_left_goes_on(client: TestClient, script: Posty) -> None:
    script.plays["December spend"] = adds_up(script)
    given = spend(steps=[{"text": "Add up"}, {"text": "Look at it", "waits_for": {"on": "you"}}, {"text": "File it"}])  # fmt: skip
    found = set_up(client, script, given)
    do(client, "tasks.start", id=found["id"])
    wait(lambda: task(client, found["id"])["needs"] and idle(), "it to ask")
    steps = task(client, found["id"])["steps"]
    assert [s["state"] for s in steps] == ["done", "in_progress", "done"]
    with db().transaction() as tx:
        tx.execute("UPDATE task_steps SET state = 'pending' WHERE id = ?", (steps[2]["id"],))
    do(client, "tasks.step", task=found["id"], id=steps[1]["id"], done=True)
    wait(lambda: task(client, found["id"])["status"] == "done", "it to go on and finish")
    assert task(client, found["id"])["result"] == "Total 42"
    assert wakeups(found["id"])[-1]["outcome"] == "The person gave their OK"


def test_moved_started_now_or_taken_over(client: TestClient, script: Posty) -> None:
    script.plays["December spend"] = adds_up(script)
    number = set_up(client, script, spend(start_at=later()), "tonight, my december spend")["id"]
    moved = later(5)
    do(client, "tasks.plan", id=number, start_at=moved)
    wait(idle, "it to move")
    [held] = wakeups(number)
    assert datetime.fromisoformat(held["next_run"]) == datetime.fromisoformat(moved).astimezone()
    do(client, "tasks.hand", id=number, to="me")
    wait(lambda: not wakeups(number), "its start to go")
    do(client, "tasks.hand", id=number, to="posty")
    wait(lambda: wakeups(number) and idle(), "its start to be back")
    assert not script.runs
    do(client, "tasks.plan", id=number, start_at=None)
    wait(lambda: task(client, number)["needs"] and idle(), "it to start now")
    # The time it had is gone with it.
    [only] = wakeups(number)
    assert not only["next_run"] and only["outcome"] == "Start on the task"


def test_what_goes_to_others_waits_for_start_and_then_for_its_time(
    client: TestClient, script: Posty, fake: FakeMail
) -> None:
    connect(client, fake)
    know(client, fake, RAVI)
    found = set_up(client, script, {
        "title": "Ravi's number", "done_when": "It's here", "start_at": later(),
        "people": [{"name": "Ravi"}], "steps": [{"text": "Ravi's number", "person": "Ravi"}],
        "messages": [{"person": "Ravi", "text": "Your number please?"}],
    }, "tonight ask Ravi for the number")  # fmt: skip
    number = found["id"]
    assert not found["started"] and found["proposed"] and not wakeups(number)
    do(client, "tasks.start", id=number)
    wait(lambda: wakeups(number) and idle(), "its start to be set")
    assert not fake.sent and not ask(client, "tasks.prepared")["messages"]
    with db().transaction() as tx:
        tx.execute("UPDATE routines SET status = 'cancelled' WHERE task = ? AND outcome LIKE 'Look at who%'", (number,))  # fmt: skip
        start = tx.execute("SELECT ref FROM routines WHERE task = ? AND outcome LIKE 'Start%'", (number,)).fetchone()  # fmt: skip
        past = datetime.now(UTC).replace(second=0, microsecond=0) - timedelta(minutes=1)
        tx.execute("UPDATE schedules SET next_run = ?, date = ?, time = ? WHERE id = ?", (past.isoformat(), f"{past:%Y-%m-%d}", f"{past:%H:%M}", int(start["ref"])))  # fmt: skip
        tx.execute("UPDATE tasks SET start_at = ? WHERE id = ?", (f"{past.astimezone():%Y-%m-%dT%H:%M}", number))  # fmt: skip
    module._scheduler.poke()  # type: ignore[union-attr]
    wait(lambda: fake.sent and idle(), "it to go out")
    # It asked everyone there is, so no run was spent on it.
    assert sent_to(fake) == ["ravi@example.com"] and not script.runs
    assert task(client, number)["stage"] == "waiting_others"


@pytest.mark.parametrize(("chosen", "text"), [("confirm", "tonight, my spend"), ("auto", "my spend please")])  # fmt: skip
def test_a_time_nobody_gave_or_a_careful_mode_still_waits_for_start(
    client: TestClient, script: Posty, chosen: str, text: str
) -> None:
    do(client, "permissions.save", mode=chosen)
    found = set_up(client, script, spend(start_at=later()), text)
    assert not found["started"] and not wakeups(found["id"])


def test_a_time_that_passed_is_refused(client: TestClient, script: Posty) -> None:
    session = new_session(client)
    said = say_all(client, script, session, "at 9 do my spend", [script.call("propose_task", **spend(start_at="2020-01-01T09:00"))], [TextChunk("Hm.")])  # fmt: skip
    assert "has already passed" in said and not ask(client, "tasks.list")["tasks"]


def test_a_start_missed_while_the_app_was_closed_happens_when_it_opens(
    app_config: Config, script: Posty
) -> None:
    script.plays["December spend"] = adds_up(script)
    with TestClient(create_app(app_config), base_url="http://127.0.0.1:4100") as client:
        number = set_up(client, script, spend(start_at=later()), "tonight, my spend")["id"]
        with db().transaction() as tx:
            tx.execute("UPDATE tasks SET start_at = '2020-01-01T09:00' WHERE id = ?", (number,))
            tx.execute(
                "UPDATE schedules SET next_run = ?, date = '2020-01-01' WHERE id ="
                " (SELECT CAST(ref AS INTEGER) FROM routines WHERE task = ?)",
                (datetime(2020, 1, 1, 9).astimezone(UTC).isoformat(), number),
            )
    with TestClient(create_app(app_config), base_url="http://127.0.0.1:4100") as client:
        wait(lambda: task(client, number)["needs"] and idle(), "it to catch up")
        assert len(wakeups(number)) == 1


def test_posty_may_just_set_a_wake_up_for_something_short(
    client: TestClient, script: Posty, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(task_hold, "CHECKS", True)
    monkeypatch.setattr(task_hold, "ask", lambda *_: task_hold.always())
    session = new_session(client)
    say_all(client, script, session, "at 11 say hi", [script.call("wake_me", purpose="Say hi", when=later(), person_asked=True)], [TextChunk("At 11.")])  # fmt: skip
    assert [w["purpose"] for w in ask(client, "wakeups.list", session=session)["wakeups"]] == ["Say hi"]  # fmt: skip
    assert not ask(client, "tasks.list")["tasks"]


@pytest.mark.parametrize(
    ("text", "theirs"),
    [
        ("Confirm the total with you", True),
        ("Get your approval", True),
        ("Wait for the person's OK", True),
        ("Ask you which one to book", True),
        ("Find your booking confirmation", False),
        ("Check the server is ok", False),
        ("Confirm the totals add up", False),
    ],
)
def test_a_step_for_the_persons_yes_is_known_by_its_words(text: str, theirs: bool) -> None:
    assert task_setup._needs_their_yes(task_setup._Step(text=text)) is theirs
