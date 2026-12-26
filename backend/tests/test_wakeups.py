"""Timed wake-ups in a chat (WAKEUPS_AND_TODOS_PLAN step 3). Scripted model only."""

import threading
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from nexusai.api.app import create_app
from nexusai.contracts.agent import Permissions, Schedule
from nexusai.kernel.config import Config
from nexusai.kernel.module import CommandError
from nexusai.modules.agent import clock, delete_chat, module, policy, rooms, routines, wakeups
from nexusai.modules.agent.providers import ModelNotConfigured, TextChunk, ToolCall
from test_agent_sessions import (  # noqa: F401 - fixtures
    Script,
    app_config,
    client,
    new_session,
    script,
    start_turn,
    status,
    stream_parts,
    wait,
)
from test_delete_chat import ask, do, mentions


def call(purpose: str = "Check whether Ravi replied", name: str = "wake_me", **given: Any) -> Any:
    if name == "wake_me":
        given = {"purpose": purpose, "minutes": 60, "person_asked": True, **given}
        given = {key: value for key, value in given.items() if value is not None}
    return [ToolCall("w1", name, given)]


def db() -> Any:
    return module.current().db


def listed(client: TestClient, session: str) -> list[dict[str, Any]]:  # noqa: F811
    return ask(client, "wakeups.list", session=session)["wakeups"]


def make(client: TestClient, script: Script, session: str, **given: Any) -> dict[str, Any]:  # noqa: F811
    """Set by Posty's tool, as the person asks for it."""
    script.replies += [call(**given), [TextChunk("I'll look then.")]]
    stream_parts(client, session, "Ravi owes me the zebra plan. Check on it later.")
    return listed(client, session)[-1]


def due_ago(wakeup: int, **since: float) -> None:
    """Moves its time into the past, as when the app was closed over it."""
    at = (datetime.now(UTC) - timedelta(**since)).replace(second=0, microsecond=0)
    with db().transaction() as tx:
        tx.execute(
            "UPDATE schedules SET date = ?, time = ?, next_run = ? WHERE id ="
            " (SELECT CAST(ref AS INTEGER) FROM routines WHERE id = ?)",
            (f"{at:%Y-%m-%d}", f"{at:%H:%M}", at.isoformat(), wakeup),
        )


def come_due() -> None:
    assert module._scheduler is not None
    module._scheduler.poke()


def state(client: TestClient, session: str) -> str:  # noqa: F811
    """The newest one's."""
    return str(max(listed(client, session), key=lambda row: row["id"])["status"])


def turns(session: str) -> list[Any]:
    return list(
        db().fetch_all("SELECT * FROM agent_turns WHERE session = ? ORDER BY id", (session,))
    )


def said(request: Any) -> str:
    return "\n".join(str(message) for message in request.messages)


def test_it_runs_once_in_the_same_chat_with_what_was_said_there(
    client: TestClient,  # noqa: F811
    script: Script,  # noqa: F811
) -> None:
    session = new_session(client)
    found = make(client, script, session)
    first = turns(session)[0]["id"]
    assert (found["status"], found["set_by"], found["set_in_turn"], found["late"]) == (
        "waiting", "person", first, False,
    )  # fmt: skip
    due_ago(found["id"], minutes=1)
    come_due()
    wait(lambda: state(client, session) == "done", "the wake-up to run")

    run = turns(session)
    assert [turn["origin"] for turn in run] == ["person", "wakeup"]
    assert run[1]["text"] == "Check whether Ravi replied"
    sent = script.requests[-1]
    assert "zebra plan" in said(sent) and "I'll look then." in said(sent)
    assert (
        f"This is a wake-up set in this chat on {clock.local(found['set_at'])}, by the person,"
        ' for: "Check whether Ravi replied". The person may not be here.\n\nRead back what was'
        " agreed. If it's still needed, do it now and say what you did. If it's already done or no"
        " longer needed, say so in one line and stop."
    ) in sent.instructions
    assert "It was due at" not in sent.instructions
    after = listed(client, session)[0]
    assert (after["turn"], after["late"]) == (run[1]["id"], False)
    # Finished, it leaves the list of what waits, and Routines' Show completed finds it.
    assert ask(client, "wakeups.list")["wakeups"] == []
    [over] = ask(client, "wakeups.list", finished=True)["wakeups"]
    assert (over["id"], over["status"]) == (found["id"], "done") and over["ran"]

    # The same news again starts nothing.
    ref = db().fetch_all("SELECT id FROM schedules WHERE kind = 'wakeup'")[0]["id"]
    assert wakeups.came_due(module.current().ctx, "again", ref)
    assert len(db().fetch_all("SELECT 1 FROM trigger_runs WHERE schedule = ?", (ref,))) == 1
    # Still the person's own chat, and not a routine's.
    assert delete_chat.is_own(db(), session)


@pytest.mark.parametrize(("late", "becomes"), [({"hours": 3}, "done"), ({"hours": 25}, "missed")])
def test_one_missed_while_the_app_was_closed(
    app_config: Config,  # noqa: F811
    script: Script,  # noqa: F811
    late: dict[str, float],
    becomes: str,
) -> None:
    with TestClient(create_app(app_config), base_url="http://127.0.0.1:4100") as client:  # noqa: F811
        session = new_session(client)
        found = make(client, script, session)
        due_ago(found["id"], **late)
    asked = len(script.requests)
    with TestClient(create_app(app_config), base_url="http://127.0.0.1:4100") as client:
        wait(lambda: state(client, session) == becomes, becomes)
        if becomes == "missed":
            assert len(script.requests) == asked
            do(client, "wakeups.runNow", id=found["id"])
            wait(lambda: state(client, session) == "done", "Run now")
        row = listed(client, session)[0]
        assert row["late"] and len(turns(session)) == 2
        due = f"It was due at {clock.local(row['due'])}"
        # Run now is just late; the person can see why.
        ending = f"{due}." if becomes == "missed" else f"{due}; the app was closed."
        assert ending in script.requests[-1].instructions


def test_one_set_for_later_survives_a_restart(app_config: Config, script: Script) -> None:  # noqa: F811
    with TestClient(create_app(app_config), base_url="http://127.0.0.1:4100") as client:  # noqa: F811
        session = new_session(client)
        before = make(client, script, session)
    with TestClient(create_app(app_config), base_url="http://127.0.0.1:4100") as client:
        assert listed(client, session) == [before]
        due_ago(before["id"], minutes=1)
        come_due()
        wait(lambda: state(client, session) == "done", "it to run after the restart")


def test_coming_due_while_the_app_stops_is_kept(app_config: Config, script: Script) -> None:  # noqa: F811
    with TestClient(create_app(app_config), base_url="http://127.0.0.1:4100") as client:  # noqa: F811
        session = new_session(client)
        due_ago(make(client, script, session)["id"], minutes=1)
        ctx, ref = module.current().ctx, db().fetch_all("SELECT MAX(id) AS id FROM schedules")[0]
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(module, "_triggers", None)
            assert wakeups.came_due(ctx, "stopping", ref["id"])
    with TestClient(create_app(app_config), base_url="http://127.0.0.1:4100") as client:
        wait(lambda: state(client, session) == "done", "the kept one to run")


def test_it_waits_for_a_busy_chat_and_goes_before_what_was_typed(
    client: TestClient,  # noqa: F811
    script: Script,  # noqa: F811
) -> None:
    session = new_session(client)
    found = make(client, script, session)
    script.gate = threading.Event()
    start_turn(client, session, "Something long")
    wait(lambda: status(client, session) == "running", "the chat to be busy")
    due_ago(found["id"], minutes=1)
    come_due()
    wait(lambda: state(client, session) == "queued", "it to wait")
    do(client, "session.queue.add", session=session, text="And this")
    script.gate.set()
    wait(lambda: len(turns(session)) == 4 and status(client, session) == "done", "all of it")
    assert [turn["origin"] for turn in turns(session)] == ["person", "person", "wakeup", "person"]


def test_cancel_stops_it_before_and_after_it_came_due(
    client: TestClient,  # noqa: F811
    script: Script,  # noqa: F811
) -> None:
    session = new_session(client)
    found = make(client, script, session)
    # By Posty, in the same chat.
    script.replies = [
        call(name="list_wakeups"),
        call(name="cancel_wakeup", wakeup_id=found["id"]),
        [TextChunk("Cancelled.")],
    ]
    stream_parts(client, session, "Never mind")
    assert f"- {found['id']}: " in said(script.requests[-1])
    assert state(client, session) == "cancelled"
    # By the person, while it waits for the chat.
    second = make(client, script, session)
    script.gate = threading.Event()
    start_turn(client, session, "Something long")
    wait(lambda: status(client, session) == "running", "the chat to be busy")
    due_ago(second["id"], minutes=1)
    come_due()
    wait(lambda: state(client, session) == "queued", "it to wait")
    do(client, "wakeups.cancel", id=second["id"])
    script.gate.set()
    wait(lambda: status(client, session) == "done", "the chat to finish")
    module.wake_triggers()
    assert {row["status"] for row in listed(client, session)} == {"cancelled"}
    assert "wakeup" not in {turn["origin"] for turn in turns(session)}
    do(client, "wakeups.runNow", code=409, id=second["id"])
    # One that's over can't be cancelled from another chat either.
    other = new_session(client)
    script.replies = [call(name="cancel_wakeup", wakeup_id=found["id"]), [TextChunk("No.")]]
    stream_parts(client, other, "Cancel it")
    assert f"there's no wake-up {found['id']} here" in said(script.requests[-1])


def test_undo_puts_a_cancelled_one_back_at_its_time_and_it_runs_once(
    client: TestClient,  # noqa: F811
    script: Script,  # noqa: F811
) -> None:
    session = new_session(client)
    found = make(client, script, session)
    do(client, "wakeups.cancel", id=found["id"])
    for _ in range(2):  # a second press changes nothing
        do(client, "wakeups.undo", id=found["id"])
    assert listed(client, session) == [found]
    clocked = "SELECT enabled, next_run FROM schedules WHERE kind = 'wakeup'"
    assert tuple(db().fetch_all(clocked)[0]) == (1, found["due"])

    # Run now, cancelled while the chat was busy, then put back: that press no longer counts.
    script.gate = threading.Event()
    start_turn(client, session, "Something long")
    wait(lambda: status(client, session) == "running", "the chat to be busy")
    do(client, "wakeups.runNow", id=found["id"])
    do(client, "wakeups.undo", code=409, id=found["id"])
    do(client, "wakeups.cancel", id=found["id"])
    do(client, "wakeups.undo", id=found["id"])
    assert state(client, session) == "waiting"
    script.gate.set()
    wait(lambda: status(client, session) == "done", "the chat to finish")
    assert state(client, session) == "waiting"

    due_ago(found["id"], minutes=1)
    come_due()
    wait(lambda: state(client, session) == "done", "the wake-up to run")
    assert [turn["origin"] for turn in turns(session)].count("wakeup") == 1
    do(client, "wakeups.undo", code=409, id=found["id"])
    do(client, "wakeups.undo", code=404, id=999)
    # The chat says which message is the wake-up's, so its marker takes that place.
    messages = ask(client, "session.get", id=session)["messages"]
    marked = [m["metadata"]["wakeup"] for m in messages if "wakeup" in m["metadata"]]
    assert marked == [found["id"]]


def test_undo_after_its_time_has_passed_is_refused_and_runs_nothing(
    client: TestClient,  # noqa: F811
    script: Script,  # noqa: F811
) -> None:
    session = new_session(client)
    found = make(client, script, session)
    do(client, "wakeups.cancel", id=found["id"])
    due_ago(found["id"], minutes=1)
    with db().transaction() as tx:  # as Cancel left it: the clock is off
        tx.execute("UPDATE schedules SET next_run = NULL WHERE kind = 'wakeup'")
    refused = client.post("/api/commands/wakeups.undo", json={"id": found["id"]})
    assert refused.status_code == 409 and "has passed" in refused.json()["message"]
    come_due()
    module.wake_triggers()
    assert state(client, session) == "cancelled" and len(turns(session)) == 1


def test_undo_keeps_to_ten_waiting(client: TestClient, script: Script) -> None:  # noqa: F811
    session = new_session(client)
    stream_parts(client, session, "Hello")
    ctx = module.current().ctx
    later = datetime.now(UTC).replace(second=0, microsecond=0) + timedelta(days=1)
    found = [wakeups.add(ctx, session, f"Part {n}", later, True) for n in range(10)]
    wakeups.cancel(ctx, found[0].id)
    wakeups.add(ctx, session, "Another", later, True)
    with pytest.raises(CommandError, match="already has 10 wake-ups waiting"):
        wakeups.undo(ctx, found[0].id)
    assert wakeups.get(db(), found[0].id).status == "cancelled"


def test_with_no_model_it_waits_for_one(client: TestClient, script: Script) -> None:  # noqa: F811
    session = new_session(client)
    found = make(client, script, session)
    script.replies = [[ModelNotConfigured("Connect a model")], [TextChunk("Back.")]]
    do(client, "wakeups.runNow", id=found["id"])
    triggers = module._triggers
    assert triggers is not None
    # It reads as queued before it's tried, and again just before the hold is noted.
    wait(lambda: triggers.waiting_for_model, "it to be held")
    assert state(client, session) == "queued"
    assert len(turns(session)) == 1
    triggers.model_changed()
    wait(lambda: state(client, session) == "done", "it to run once the model is back")
    assert [turn["origin"] for turn in turns(session)] == ["person", "wakeup"]


def test_run_now_before_its_time_runs_it_once(client: TestClient, script: Script) -> None:  # noqa: F811
    session = new_session(client)
    found = make(client, script, session)
    do(client, "wakeups.runNow", id=found["id"])
    wait(lambda: state(client, session) == "done", "Run now")
    assert not listed(client, session)[0]["late"]
    timer = db().fetch_all("SELECT enabled, next_run FROM schedules WHERE kind = 'wakeup'")[0]
    assert (timer["enabled"], timer["next_run"]) == (0, None)
    do(client, "wakeups.runNow", code=409, id=found["id"])
    do(client, "wakeups.cancel", code=409, id=found["id"])


@pytest.mark.parametrize(
    ("given", "says"),
    [
        ({"when": "2020-01-01T09:00", "minutes": None}, "has already passed"),
        ({"when": "tomorrow", "minutes": None}, "isn't a time it can wake at"),
        ({"when": "2031-01-01T09:00"}, "only one of them"),
        ({"minutes": None}, "only one of them"),
        ({"minutes": 10**12}, "isn't a time it can wake at"),
        ({"purpose": "Remind me to call Arun"}, "Use create_reminders instead"),
    ],
)
def test_what_it_cant_use_is_refused_in_words(
    client: TestClient,  # noqa: F811
    script: Script,  # noqa: F811
    given: dict[str, Any],
    says: str,
) -> None:
    session = new_session(client)
    script.replies = [call(**given), [TextChunk("Hm.")]]
    stream_parts(client, session, "Later")
    assert says in said(script.requests[-1])
    assert listed(client, session) == []


def test_a_chat_can_have_ten_waiting(client: TestClient, script: Script) -> None:  # noqa: F811
    session, other = new_session(client), new_session(client)
    stream_parts(client, session, "Hello")
    ctx = module.current().ctx
    later = datetime.now(UTC).replace(second=0, microsecond=0) + timedelta(days=1)
    found = [wakeups.add(ctx, session, f"Part {n}", later, True) for n in range(10)]
    script.replies = [call(), [TextChunk("Too many.")]]
    stream_parts(client, session, "One more")
    assert "already has 10 wake-ups waiting" in said(script.requests[-1])
    assert len(listed(client, session)) == 10
    assert make(client, script, other)["status"] == "waiting"
    wakeups.cancel(ctx, found[0].id)
    assert make(client, script, session)["status"] in {"waiting", "cancelled"}
    assert len(listed(client, session)) == 11


def test_ten_in_a_row_without_the_person_is_the_most(client: TestClient, script: Script) -> None:  # noqa: F811
    session = new_session(client)
    make(client, script, session)
    for n in range(1, 11):
        # Each one sets the next, which it says the person asked for: code knows better.
        script.replies = [call(f"Look again {n}"), [TextChunk("Later, then.")]]
        do(client, "wakeups.runNow", id=listed(client, session)[-1]["id"])
        wait(lambda n=n: len(listed(client, session)) == n + 1, f"number {n}")
        wait(lambda: status(client, session) == "done", "its run to end")
    assert {row["set_by"] for row in listed(client, session)[1:]} == {"posty"}
    script.replies = [call("Look again 11"), [TextChunk("I'll stop here.")]]
    do(client, "wakeups.runNow", id=listed(client, session)[-1]["id"])
    wait(lambda: "without the person writing" in said(script.requests[-1]), "the refusal")
    wait(lambda: status(client, session) == "done", "its run to end")
    assert len(listed(client, session)) == 11
    # Once they write, it can go on.
    make(client, script, session)
    assert len(listed(client, session)) == 12


@pytest.mark.parametrize(
    ("then", "now", "runs_in"),
    [
        ("confirm", "auto", "confirm"),
        ("auto", "confirm", "confirm"),
        ("auto", "plan", "plan"),
        ("custom", "auto", "custom"),
    ],
)
def test_it_never_runs_above_the_mode_it_was_set_in(
    client: TestClient,  # noqa: F811
    script: Script,  # noqa: F811
    then: str,
    now: str,
    runs_in: str,
) -> None:
    session = new_session(client)
    stream_parts(client, session, "Hello")
    policy_then = policy.permission_mode(then).model_dump_json()
    with db().transaction() as tx:
        tx.execute(
            "UPDATE agent_turns SET context = json_object('permission_preset', json(?))",
            (policy_then,),
        )
    ctx = module.current().ctx
    later = datetime.now(UTC).replace(second=0, microsecond=0) + timedelta(days=1)
    found = wakeups.add(ctx, session, "Tidy my tasks", later, True)
    policy.save_permissions(db(), Permissions(mode=now))
    do(client, "wakeups.runNow", id=found.id)
    wait(lambda: state(client, session) == "done", "it to run")
    assert f"PERMISSION MODE: {policy.permission_mode(runs_in).name}." in (
        script.requests[-1].instructions
    )


def test_plan_mode_cant_set_one(client: TestClient, script: Script) -> None:  # noqa: F811
    policy.save_permissions(db(), Permissions(mode="plan"))
    session = new_session(client)
    script.replies = [call(), [TextChunk("I can't here.")]]
    stream_parts(client, session, "Check later")
    assert listed(client, session) == []


def test_an_archived_chat_carries_on_in_a_new_one(client: TestClient, script: Script) -> None:  # noqa: F811
    session = new_session(client)
    found = make(client, script, session)
    do(client, "session.archive", id=session)
    do(client, "wakeups.runNow", id=found["id"])
    moved = wait(
        lambda: (
            db().fetch_all("SELECT session FROM routines WHERE id = ?", (found["id"],))[0][0]
            != session
            and db().fetch_all("SELECT session FROM routines WHERE id = ?", (found["id"],))[0][0]
        ),
        "a new chat",
    )
    wait(lambda: state(client, moved) == "done", "it to run there")
    assert turns(moved)[0]["text"] == (
        "Check whether Ravi replied\n\nThe chat this was set in was archived, so it carries on here."
    )
    title = ask(client, "session.get", id=moved)["session"]["title"]
    assert title == "Check whether Ravi replied"
    # Deleting the old chat leaves the new one's wake-up, with nothing pointing back.
    do(client, "session.delete", id=session)
    assert mentions(session) == set()
    assert listed(client, moved)[0]["set_in_turn"] is None


def test_a_deleted_chats_wakeups_go_with_it(client: TestClient, script: Script) -> None:  # noqa: F811
    session, other = new_session(client), new_session(client)
    make(client, script, session)
    kept = make(client, script, other)
    assert ask(client, "sessions.list")["sessions"][0]["own"]
    do(client, "session.delete", id=session)
    assert mentions(session) == set()
    assert [row["id"] for row in listed(client, other)] == [kept["id"]]
    assert len(db().fetch_all("SELECT 1 FROM schedules WHERE kind = 'wakeup'")) == 1


def test_no_wakeup_shows_where_routines_do(client: TestClient, script: Script) -> None:  # noqa: F811
    session = new_session(client)
    found = make(client, script, session)
    ctx = module.current().ctx
    ref = db().fetch_all("SELECT id, title FROM schedules WHERE kind = 'wakeup'")[0]
    routines.adopt(ctx)
    assert routines.listing(ctx).routines == routines.attention(ctx).routines == []
    assert routines.get(db(), found["id"]) is None
    assert routines.of_ref(db(), "time", ref["id"]) is None
    assert ask(client, "schedules.list")["schedules"] == []
    assert ref["title"] not in str(ask(client, "cockpit.view")["upcoming"])
    assert ref["title"] not in str(ask(client, "agents.list"))
    # Nor can it be changed as one.
    plain = {"title": "Mine", "kind": "prompt"}
    do(client, "schedules.save", code=409, id=ref["id"], **plain)
    do(client, "schedules.save", code=409, title="Mine", kind="wakeup")
    do(client, "schedules.remove", code=409, id=ref["id"])
    do(client, "schedules.runNow", code=409, id=ref["id"])
    # A routine may have its name, and is still one.
    module.save_schedule(Schedule(title=ref["title"], prompt="Weekly"), ctx)
    assert [row.name for row in routines.listing(ctx).routines] == [ref["title"]]
    assert listed(client, session)[0]["status"] == "waiting"


def test_who_may_set_one(client: TestClient, script: Script) -> None:  # noqa: F811
    session = new_session(client)
    stream_parts(client, session, "Hello")
    assert wakeups.allowed(db(), session)
    first = turns(session)[0]["id"]
    later = datetime.now(UTC).replace(second=0, microsecond=0) + timedelta(days=1)
    found = wakeups.add(module.current().ctx, session, "Look", later, True)
    do(client, "wakeups.runNow", id=found.id)
    wait(lambda: state(client, session) == "done", "it to run")
    # What it does goes back to who started the run it was set in.
    assert rooms.by_hand(db(), session)
    with db().transaction() as tx:
        tx.execute("UPDATE agent_turns SET origin = 'mention' WHERE id = ?", (first,))
    assert not wakeups.allowed(db(), session)
    stream_parts(client, session, "It's me")
    assert wakeups.allowed(db(), session)
    # A subagent's or a routine's chat can't.
    with db().transaction() as tx:
        tx.execute("UPDATE agent_sessions SET parent_session = 'x' WHERE id = ?", (session,))
    assert not wakeups.allowed(db(), session)
    with pytest.raises(CommandError):
        wakeups.get(db(), 999)


# The morning brief


def test_only_the_latest_of_several_missed_briefs_is_written(
    client: TestClient,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Regression 2026-12-22: briefs that couldn't start queued up over several mornings, and each
    was written once they could."""
    triggers = module._triggers
    assert triggers is not None
    settled = threading.Event()
    started: list[int] = []
    monkeypatch.setattr(triggers, "_mail_settled", settled.is_set)
    monkeypatch.setattr(triggers, "_start_schedule", lambda run, schedule: started.append(run))
    brief = db().fetch_all("SELECT id FROM schedules WHERE kind = 'mail-brief'")[0]["id"]
    ids = []
    for day in range(5):
        triggers.fire_schedule(f"morning-{day}", brief)
        ids.append(db().fetch_all("SELECT MAX(id) AS id FROM trigger_runs")[0]["id"])
    # Today's is due, and the clock hasn't said so yet: the last one waits for it.
    with db().transaction() as tx:
        tx.execute(
            "UPDATE schedules SET next_run = ? WHERE id = ?",
            ((datetime.now(UTC) - timedelta(minutes=1)).isoformat(), brief),
        )
    settled.set()
    with triggers.lock:
        triggers._start_schedules()
    assert started == []
    with db().transaction() as tx:
        tx.execute(
            "UPDATE schedules SET next_run = ? WHERE id = ?",
            ((datetime.now(UTC) + timedelta(days=1)).isoformat(), brief),
        )
    with triggers.lock:
        triggers._start_schedules()
    assert set(started) == {ids[-1]}
    left = db().fetch_all("SELECT id FROM trigger_runs WHERE status = 'pending'")
    assert [row["id"] for row in left] == [ids[-1]]
    # One the person asked for is written whatever else waits.
    triggers.fire_schedule("asked", brief, manual=True)
    triggers.fire_schedule("later", brief)
    with triggers.lock:
        triggers._start_schedules()
    asked = db().fetch_all("SELECT id FROM trigger_runs WHERE event = 'asked'")[0]["id"]
    assert asked in started


@pytest.mark.parametrize(
    ("purpose", "title"),
    [
        ("At 11:00 PM today, create a report about Dana; explain the app.", "Create a report about Dana"),
        ("Check whether Ravi sent the test plan; if not, draft a nudge.", "Check whether Ravi sent the test plan"),
        ("Compare the 3 quotes, then tell me", "Compare the 3 quotes"),
        ("Look for v2.5 in the build mail", "Look for v2.5 in the build mail"),
        ("Go through " + "every supplier " * 9, "Go through every supplier every supplier every supplier…"),
    ],
)  # fmt: skip
def test_a_title_is_short_even_from_a_long_instruction(purpose: str, title: str) -> None:
    assert wakeups.short(purpose) == title


def test_a_wake_up_has_a_title_apart_from_its_instruction(
    client: TestClient,  # noqa: F811
    script: Script,  # noqa: F811
) -> None:
    long = "At 9, look through what came from Ravi; compare it with the plan. " + "Be brief. " * 9
    session = new_session(client)
    made = make(client, script, session, purpose=long, title="Ravi's plan")
    assert (made["title"], made["purpose"]) == ("Ravi's plan", long.strip())
    # From before titles, only the start of the instruction was kept.
    with db().transaction() as tx:
        tx.execute(
            "UPDATE schedules SET title = ? WHERE title = 'Ravi''s plan'",
            (long[: wakeups.TITLE_LENGTH],),
        )
    assert listed(client, session)[0]["title"] == "Look through what came from Ravi"
    do(client, "wakeups.save", id=made["id"], title="The plan")
    assert listed(client, session)[0]["title"] == "The plan"
    do(client, "wakeups.save", id=made["id"], purpose="Ask Ana about it. Say what she said.")
    assert listed(client, session)[0]["title"] == "Ask Ana about it"
