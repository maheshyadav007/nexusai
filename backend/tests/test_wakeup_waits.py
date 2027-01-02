# ruff: noqa: F811
"""One-time waits for a mail or a room message (TODO 78): the same wake-ups, set off by what comes
instead of a time. Each fires once, in its own chat, and never ends by itself. Scripted model and
fake servers only."""

import threading
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

import fake_messages
from fake_mail import FakeMail, make_mail
from nexusai.api.app import create_app
from nexusai.kernel.config import Config
from nexusai.modules.agent import module
from nexusai.modules.agent.providers import TextChunk, ToolCall
from test_agent_sessions import new_session, start_turn, status, stream_parts
from test_agent_work import (  # noqa: F401 - fixtures
    Script,
    app_config,
    client,
    connect,
    fake,
    script,
    thread_named,
    wait,
)
from test_delete_chat import ask, do
from test_messages import TELEGRAM, install

ANA, JIN, ME = fake_messages.ANA, fake_messages.JIN, fake_messages.ME
SAY = [TextChunk("Done.")]


def db() -> Any:
    return module.current().db


def listed(client: TestClient, session: str) -> list[dict[str, Any]]:
    return ask(client, "wakeups.list", session=session)["wakeups"]


def state(client: TestClient, session: str) -> str:
    return str(max(listed(client, session), key=lambda row: row["id"])["status"])


def idle() -> bool:
    return not db().fetch_all(
        "SELECT 1 FROM agent_turns WHERE closed = 0 UNION ALL SELECT 1 FROM wait_checks WHERE done = 0"
    )


def woken(session: str) -> list[Any]:
    return list(
        db().fetch_all(
            "SELECT * FROM agent_turns WHERE session = ? AND origin = 'wakeup' ORDER BY id",
            (session,),
        )
    )


def told(request: Any) -> str:
    return "\n".join([request.instructions, *(str(message) for message in request.messages)])


def set_wait(client: TestClient, script: Script, session: str, **given: Any) -> str:
    """By Posty's tool, as the person asks for it. Returns what the tool answered."""
    script.default = SAY
    call = ToolCall(
        "w", "wake_me", {"purpose": "Compare it with mine", "person_asked": True, **given}
    )
    script.replies = [[call], [TextChunk("I'll carry on then.")]]
    stream_parts(client, session, "Carry on when it comes")
    wait(idle, "the wait to be set")
    return told(script.requests[-1])


def mail(sender: str, subject: str = "Hello", body: str = "Here it is.") -> bytes:
    return make_mail(subject=subject, sender=sender, body=body)


# Mail


def test_a_mail_wait_runs_once_in_its_chat_with_the_mail_as_data(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    connect(client, fake)
    session = new_session(client)
    set_wait(client, script, session, mail_from="ravi", mail_subject="budget")
    found = listed(client, session)[0]
    assert (found["due"], found["status"], found["waits_text"]) == (
        None, "waiting", "Mail from ravi about budget",
    )  # fmt: skip
    # Mail that doesn't match starts nothing.
    fake.state.deliver(mail("Priya <priya@example.com>", "Budget"))
    fake.state.deliver(mail("Ravi <ravi@example.com>", "Lunch"))
    thread_named(client, "Lunch")
    wait(idle, "the mail to be read")
    assert state(client, session) == "waiting" and not woken(session)

    fake.state.deliver(mail("Ravi <ravi@example.com>", "Budget 2027", "The total is 42 zebras."))
    wait(lambda: state(client, session) == "done", "the wait to run")
    sent = next(r for r in script.requests if "It waited for this, and it came" in r.instructions)
    assert "42 zebras" in told(sent) and "Compare it with mine" in told(sent)
    assert db().fetch_all("SELECT untrusted FROM agent_sessions WHERE id = ?", (session,))[0][0]
    # Never again.
    fake.state.deliver(mail("Ravi <ravi@example.com>", "Budget again"))
    thread_named(client, "Budget again")
    wait(idle, "the second mail to be read")
    assert len(woken(session)) == 1 and state(client, session) == "done"


def test_a_cancelled_wait_never_fires_and_undo_waits_again(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    connect(client, fake)
    session = new_session(client)
    set_wait(client, script, session, mail_from="ravi")
    wakeup = listed(client, session)[0]["id"]
    do(client, "wakeups.cancel", id=wakeup)
    fake.state.deliver(mail("Ravi <ravi@example.com>", "While cancelled"))
    thread_named(client, "While cancelled")
    wait(idle, "the mail to be read")
    assert state(client, session) == "cancelled" and not woken(session)
    do(client, "wakeups.undo", id=wakeup)
    # What came meanwhile stays past.
    assert state(client, session) == "waiting" and not woken(session)
    fake.state.deliver(mail("Ravi <ravi@example.com>", "After undo"))
    wait(lambda: state(client, session) == "done", "the wait to run")


def test_a_mail_wait_set_before_a_restart_still_works_and_never_runs_out(
    app_config: Config, script: Script, fake: FakeMail
) -> None:
    with TestClient(create_app(app_config), base_url="http://127.0.0.1:4100") as client:
        connect(client, fake)
        session = new_session(client)
        set_wait(client, script, session, mail_from="ravi")
        with db().transaction() as tx:  # set a month ago
            tx.execute("UPDATE routines SET created = ?, updated = ?", (_ago(30), _ago(30)))
    with TestClient(create_app(app_config), base_url="http://127.0.0.1:4100") as client:
        module._scheduler.poke()  # type: ignore[union-attr]
        assert state(client, session) == "waiting"
        wait(lambda: ask(client, "mail.status")["state"] == "live", "mail to connect")
        fake.state.deliver(mail("Ravi <ravi@example.com>", "At last"))
        wait(lambda: state(client, session) == "done", "the wait to run after a restart")
        assert not listed(client, session)[0]["late"]


def _ago(days: int) -> str:
    return (datetime.now(UTC) - timedelta(days=days)).isoformat()


def test_a_wait_can_run_now_or_become_a_time_and_back(client: TestClient, script: Script) -> None:
    session = new_session(client)
    set_wait(client, script, session, mail_from="ravi")
    wakeup = listed(client, session)[0]["id"]
    do(client, "wakeups.save", id=wakeup, when="2031-05-01T09:00", purpose="Ask Ravi")
    timed = listed(client, session)[0]
    assert timed["due"] and timed["waits_for"] is None and timed["purpose"] == "Ask Ravi"
    do(client, "wakeups.save", id=wakeup, waits_for={"on": "mail", "sender": "Priya"})
    again = listed(client, session)[0]
    assert (again["due"], again["waits_text"]) == (None, "Mail from Priya")
    clocked = db().fetch_all("SELECT enabled, next_run FROM schedules WHERE kind = 'wakeup'")[0]
    assert tuple(clocked) == (0, None)
    do(client, "wakeups.save", code=422, id=wakeup, waits_for={"on": "mail"})
    do(client, "wakeups.runNow", id=wakeup)
    wait(lambda: state(client, session) == "done", "Run now")
    assert any("It hasn't come; the person ran it now." in r.instructions for r in script.requests)
    do(client, "wakeups.save", code=409, id=wakeup, purpose="Too late")


# A time and something to wait for: whichever is first


def clocked() -> tuple[Any, ...]:
    row = db().fetch_all("SELECT enabled, next_run FROM schedules WHERE kind = 'wakeup'")[0]
    return tuple(row)


def time_passes(client: TestClient, hours: float) -> None:
    """Its time is now that long ago, as if the clock had moved past it."""
    at = (datetime.now(UTC) - timedelta(hours=hours)).replace(second=0, microsecond=0)
    with db().transaction() as tx:
        tx.execute(
            "UPDATE schedules SET date = ?, time = ?, next_run = CASE WHEN enabled THEN ? END"
            " WHERE kind = 'wakeup'",
            (f"{at:%Y-%m-%d}", f"{at:%H:%M}", at.isoformat()),
        )
    module._scheduler.poke()  # type: ignore[union-attr]


def test_with_both_what_comes_first_settles_the_time(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    connect(client, fake)
    session = new_session(client)
    said = set_wait(client, script, session, mail_from="ravi", minutes=600)
    assert "whichever is first: Mail from ravi" in said
    found = listed(client, session)[0]
    assert found["due"] and found["waits_text"] == "Mail from ravi"
    assert clocked() == (1, found["due"])

    fake.state.deliver(mail("Ravi <ravi@example.com>", "Early", "The total is 42 zebras."))
    wait(lambda: state(client, session) == "done", "the wait to run")
    assert clocked() == (0, None)
    ran = listed(client, session)[0]
    assert ran["came"] and not ran["late"]
    assert any("It waited for this, and it came" in r.instructions for r in script.requests)
    # Its time passing later starts nothing.
    time_passes(client, 1)
    wait(idle, "the clock to be looked at")
    assert len(woken(session)) == 1


def test_with_both_the_time_coming_first_settles_the_wait(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    connect(client, fake)
    session = new_session(client)
    set_wait(client, script, session, mail_from="ravi", minutes=600)
    time_passes(client, 0.02)
    wait(lambda: state(client, session) == "done", "its time")
    assert not listed(client, session)[0]["came"]
    assert any("The time came first." in r.instructions for r in script.requests)
    fake.state.deliver(mail("Ravi <ravi@example.com>", "Too late"))
    thread_named(client, "Too late")
    wait(idle, "the mail to be read")
    assert len(woken(session)) == 1


@pytest.mark.parametrize(("hours", "ends"), [(2, "done"), (48, "missed")])
def test_with_both_a_time_that_passed_while_closed_fires_once(
    app_config: Config, script: Script, fake: FakeMail, hours: int, ends: str
) -> None:
    with TestClient(create_app(app_config), base_url="http://127.0.0.1:4100") as client:
        connect(client, fake)
        session = new_session(client)
        set_wait(client, script, session, mail_from="ravi", minutes=600)
        at = (datetime.now(UTC) - timedelta(hours=hours)).replace(second=0, microsecond=0)
        with db().transaction() as tx:
            tx.execute(
                "UPDATE schedules SET date = ?, time = ?, next_run = ? WHERE kind = 'wakeup'",
                (f"{at:%Y-%m-%d}", f"{at:%H:%M}", at.isoformat()),
            )
    with TestClient(create_app(app_config), base_url="http://127.0.0.1:4100") as client:
        module._scheduler.poke()  # type: ignore[union-attr]
        wait(lambda: state(client, session) == ends, f"it to be {ends}")
        wait(lambda: ask(client, "mail.status")["state"] == "live", "mail to connect")
        fake.state.deliver(mail("Ravi <ravi@example.com>", "After all"))
        thread_named(client, "After all")
        wait(idle, "the mail to be read")
        assert state(client, session) == ends
        assert len(woken(session)) == (ends == "done")


def test_with_both_what_came_is_never_missed(
    app_config: Config, script: Script, fake: FakeMail
) -> None:
    with TestClient(create_app(app_config), base_url="http://127.0.0.1:4100") as client:
        connect(client, fake)
        session = new_session(client)
        set_wait(client, script, session, mail_from="ravi", minutes=600)
        # It comes while the chat is busy, and the app closes before it can run.
        script.gate = threading.Event()
        start_turn(client, session, "Something long")
        wait(lambda: status(client, session) == "running", "the chat to be busy")
        fake.state.deliver(mail("Ravi <ravi@example.com>", "While busy"))
        wait(lambda: state(client, session) == "queued", "it to wait")
        at = (datetime.now(UTC) - timedelta(days=3)).replace(second=0, microsecond=0)
        with db().transaction() as tx:
            tx.execute(
                "UPDATE schedules SET date = ?, time = ? WHERE kind = 'wakeup'",
                (f"{at:%Y-%m-%d}", f"{at:%H:%M}"),
            )
        script.gate.set()
    with TestClient(create_app(app_config), base_url="http://127.0.0.1:4100") as client:
        module._scheduler.poke()  # type: ignore[union-attr]
        wait(lambda: state(client, session) == "done", "it to run")
        assert listed(client, session)[0]["came"] and len(woken(session)) == 1


def test_with_both_run_now_cancel_and_undo(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    connect(client, fake)
    session = new_session(client)
    set_wait(client, script, session, mail_from="ravi", when="2031-05-01T09:00")
    wakeup = listed(client, session)[0]["id"]
    do(client, "wakeups.cancel", id=wakeup)
    assert clocked() == (0, None)
    do(client, "wakeups.undo", id=wakeup)
    assert clocked() == (1, listed(client, session)[0]["due"])
    # New words leave both.
    do(client, "wakeups.save", id=wakeup, purpose="Ask Ravi")
    kept = listed(client, session)[0]
    assert kept["due"] and kept["waits_text"] == "Mail from ravi"
    do(client, "wakeups.runNow", id=wakeup)
    wait(lambda: state(client, session) == "done", "Run now")
    assert any("the person ran it now." in r.instructions for r in script.requests)
    assert clocked() == (0, None)
    fake.state.deliver(mail("Ravi <ravi@example.com>", "Afterwards"))
    thread_named(client, "Afterwards")
    wait(idle, "the mail to be read")
    assert len(woken(session)) == 1


def test_posty_moves_one_side_of_both_and_the_other_stays(
    client: TestClient, script: Script
) -> None:
    session = new_session(client)
    set_wait(client, script, session, mail_from="ravi", when="2031-05-01T09:00")
    wakeup = listed(client, session)[0]["id"]
    for given in ({"when": "2031-06-01T09:00"}, {"mail_from": "priya"}):
        call = ToolCall("c", "change_wakeup", {"wakeup_id": wakeup, **given})
        script.replies = [[call], [TextChunk("Moved.")]]
        stream_parts(client, session, "Move it")
        wait(idle, "the change")
    found = listed(client, session)[0]
    assert found["waits_text"] == "Mail from priya" and found["due"].startswith("2031-06")
    assert clocked() == (1, found["due"])


# Messages


@pytest.fixture
def room(client: TestClient) -> int:
    install(client)
    say(client, "m0", ANA, "Who has the plan?")
    found = ask(client, "messages.rooms")["rooms"][0]["id"]
    return int(found)


def say(
    client: TestClient,
    identifier: str,
    who: dict[str, Any],
    text: str,
    kind: str = "group",
    **extra: Any,
) -> None:
    extra = {"sent_at": datetime.now(UTC).isoformat(), **extra}
    one = {**fake_messages.message(identifier, "r1", who, text), **extra}
    do(
        client,
        "messages.ingest",
        **fake_messages.batch(TELEGRAM, [fake_messages.room("r1", "plm-core", kind)], [one]),
    )


def switch(client: TestClient, room: int, level: str) -> None:
    with db().transaction() as tx:
        tx.execute(
            "UPDATE chat_rooms SET posty_rules = ? WHERE id = ?",
            (
                '{"tagged":"off","posty":"off"}' if level == "off" else None,
                room,
            ),
        )


def test_a_message_wait_runs_once_on_what_it_waits_for(
    client: TestClient, script: Script, room: int
) -> None:
    switch(client, room, "when_i_ask")
    session = new_session(client)
    set_wait(client, script, session, room=room, message_from="Ana", message_words="approved")
    assert (
        listed(client, session)[0]["waits_text"] == "A message from Ana in plm-core with approved"
    )
    say(client, "m1", JIN, "approved")
    say(client, "m2", ANA, "Not yet")
    say(client, "m3", ME, "approved")  # the person's own
    say(client, "m4", ANA, "approved", sent_at=_ago(5))  # caught up on, days old
    wait(idle, "nothing to start")
    assert state(client, session) == "waiting" and not woken(session)
    say(client, "m5", ANA, "The plan is approved, zebra version")
    wait(lambda: state(client, session) == "done", "the wait to run")
    assert "zebra version" in told(script.requests[-1])
    say(client, "m6", ANA, "approved again")
    wait(idle, "nothing more to start")
    assert len(woken(session)) == 1


def test_a_wait_for_an_answer_to_one_message(client: TestClient, script: Script, room: int) -> None:
    switch(client, room, "when_i_ask")
    session = new_session(client)
    set_wait(client, script, session, room=room, answer_to=1)
    assert listed(client, session)[0]["waits_text"] == "An answer in plm-core"
    say(client, "m1", JIN, "Something else")
    wait(idle, "nothing to start")
    assert state(client, session) == "waiting"
    say(client, "m2", JIN, "I have it", reply_to="m0")
    wait(lambda: state(client, session) == "done", "the answer to be noticed")


def test_a_room_with_posty_off_is_refused_and_switching_it_off_holds_a_wait(
    client: TestClient, script: Script, room: int
) -> None:
    switch(client, room, "off")
    session = new_session(client)
    answer = set_wait(client, script, session, room=room)
    assert "Posty is off in plm-core" in answer and not listed(client, session)
    switch(client, room, "when_i_ask")
    set_wait(client, script, session, room=room)
    switch(client, room, "off")
    say(client, "m1", ANA, "Anyone?")
    wait(idle, "nothing to start")
    assert state(client, session) == "waiting"
    switch(client, room, "when_i_ask")
    say(client, "m2", ANA, "Still there?")
    wait(lambda: state(client, session) == "done", "the wait to run")


def test_a_wait_holds_for_a_busy_chat_then_goes_next(
    client: TestClient, script: Script, room: int
) -> None:
    switch(client, room, "when_i_ask")
    session = new_session(client)
    set_wait(client, script, session, room=room)
    script.gate = threading.Event()
    start_turn(client, session, "Something long")
    wait(lambda: status(client, session) == "running", "the chat to be busy")
    say(client, "m1", ANA, "Here you go")
    wait(lambda: state(client, session) == "queued", "it to wait")
    say(client, "m2", ANA, "And another")
    script.gate.set()
    wait(lambda: state(client, session) == "done", "it to run")
    assert len(woken(session)) == 1


@pytest.mark.parametrize(
    ("given", "says"),
    [
        ({"mail_from": "ravi", "when": "2001-01-01T09:00"}, "has already passed"),
        ({"mail_from": "ravi", "room": 1}, "not both"),
        ({"message_from": "Ana"}, "Say which room"),
        ({"room": 99}, "no longer exists"),
    ],
)
def test_what_it_cant_wait_for_is_refused_in_words(
    client: TestClient, script: Script, given: dict[str, Any], says: str
) -> None:
    session = new_session(client)
    assert says in set_wait(client, script, session, **given)
    assert not listed(client, session)


def test_a_wait_in_a_direct_message_does_not_hang_on_how_the_name_is_written(
    client: TestClient, script: Script, room: int
) -> None:
    say(client, "m1", ANA, "Hello", kind="direct")
    session = new_session(client)
    set_wait(client, script, session, room=room, message_from="R.Kumar (PLM)")
    say(client, "m2", ANA, "On it", kind="direct")
    wait(lambda: state(client, session) == "done", "the wait to run")
