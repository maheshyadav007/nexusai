# ruff: noqa: F811
"""What sending does in each mode, for mail and in rooms, in a chat and in a task
(HAND_IT_OVER_PLAN, B4)."""

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from fake_mail import FakeMail
from nexusai.modules.agent.providers import TextChunk
from nexusai.modules.planner import outgoing
from task_worlds import (
    ANA,
    KIM,
    RAVI,
    Posty,
    Run,
    db,
    idle,
    know,
    say_all,
    sent_to,
    set_up,
    start,
    task,
)
from test_agent_sessions import approvals, new_session
from test_agent_work import app_config, client, connect, fake, wait  # noqa: F401 - fixtures
from test_delete_chat import ask, do
from test_messages import TELEGRAM
from test_posty_tasks import script  # noqa: F401 - fixture
from test_wakeup_waits import room, switch  # noqa: F401 - fixtures

MODES = [("ask", False), ("auto", True)]


def permissions(client: TestClient, mode: str) -> None:
    do(client, "permissions.save", yolo=mode == "auto")


@pytest.mark.parametrize(("mode", "at_once"), MODES)
def test_one_mail_in_a_chat(
    client: TestClient, script: Posty, fake: FakeMail, mode: str, at_once: bool
) -> None:
    connect(client, fake)
    know(client, fake, RAVI)
    permissions(client, mode)
    session = new_session(client)
    mail = script.call("send_mail", to=["ravi@example.com"], subject="Hi", body="Lunch?")
    said = say_all(client, script, session, "Mail Ravi about lunch", [mail], [TextChunk("Ok.")])
    assert ("sends now" in said) is at_once and ("keeps the message ready" in said) is not at_once
    assert len(fake.sent) == at_once and not approvals(client)
    kept = ask(client, "tasks.prepared", session=session)["messages"]
    assert [(m["message"]["to_name"], m["message"]["state"]) for m in kept] == [
        ("Ravi Kumar", "sent" if at_once else "ready")
    ]
    assert not ask(client, "tasks.list")["tasks"]
    if at_once:
        return
    # Waiting for the person, everywhere it's listed, and never in the way of the chat.
    assert len(ask(client, "tasks.prepared")["messages"]) == 1
    # Known by its call, so the chat shows it where it was written.
    assert kept[0]["call"]
    number = kept[0]["message"]["id"]
    do(client, "tasks.message", id=number, text="Lunch at one?")
    do(client, "tasks.send", ids=[number])
    do(client, "tasks.send", ids=[number])
    assert len(fake.sent) == 1 and b"Lunch at one?" in fake.sent[0]["raw"]
    do(client, "tasks.message", code=409, id=number, text="Too late")
    # Posty knows how it went.
    said = say_all(client, script, session, "Did it go?", [TextChunk("Yes.")])
    assert "To Ravi Kumar" in said and "was sent" in said


@pytest.mark.parametrize("mode", ["ask", "auto"])  # Approvals has no say in a Messenger send
@pytest.mark.parametrize(("level", "at_once"), [("ask", False), ("auto", True)])
def test_one_message_in_a_room(
    client: TestClient, script: Posty, room: int, mode: str, level: str, at_once: bool
) -> None:
    rules = {"messaged": "off", "tagged": "ask", "posty": level}
    do(client, "messages.room.set", id=room, posty=rules)
    permissions(client, mode)
    session = new_session(client)
    reply = script.call("messages_reply", room=room, text="The plan is in Documents")
    say_all(client, script, session, "Tell plm-core", [reply], [TextChunk("Ok.")])
    out = ask(client, "messages.outbox", source=TELEGRAM)["items"]
    assert len(out) == at_once and not approvals(client)
    if not at_once:
        kept = ask(client, "tasks.prepared", session=session)["messages"][0]["message"]
        assert kept["room"] == room and kept["to_name"] == "plm-core"
        do(client, "tasks.dontSend", id=kept["id"])
        assert not ask(client, "tasks.prepared")["messages"]
        assert not ask(client, "messages.outbox", source=TELEGRAM)["items"]
        said = say_all(client, script, session, "And?", [TextChunk("Ok.")])
        assert "the person chose not to" in said


def test_sending_turned_off_stays_off(client: TestClient, script: Posty, fake: FakeMail) -> None:
    connect(client, fake)
    do(client, "permissions.save", send="off")
    mail = script.call("send_mail", to=["ravi@example.com"], subject="Hi", body="Lunch?")
    say_all(client, script, new_session(client), "Mail Ravi", [mail], [TextChunk("Off.")])
    assert not fake.sent and not ask(client, "tasks.prepared")["messages"]


def writer(script: Posty, *addresses: str) -> Any:
    def play(run: Run) -> list[Any]:
        if run.called or "not written" not in run.brief:
            return [TextChunk("Waiting.")]
        return [
            script.call("send_mail", to=[address], subject="Hi", body="Your number?")
            for address in addresses
        ]

    return play


ONE: dict[str, Any] = {
    "title": "Ravi's number", "done_when": "It's here", "people": [{"name": "Ravi"}],
    "steps": [{"text": "Get his number", "person": "Ravi"}],
}  # fmt: skip


@pytest.mark.parametrize(
    ("mode", "sending"),
    [("ask", "ask"), ("auto", "auto")],
)
def test_a_task_starts_from_the_chats_mode_and_keeps_its_own(
    client: TestClient, script: Posty, fake: FakeMail, mode: str, sending: str
) -> None:
    connect(client, fake)
    know(client, fake, RAVI)
    permissions(client, mode)
    script.plays[ONE["title"]] = writer(script, "ravi@example.com")
    found = set_up(client, script, ONE)
    assert found["sending"] == sending
    # A switch of the chats' mode doesn't change a task that has its own.
    permissions(client, "plan" if mode == "auto" else "auto")
    start(client, found["id"])
    assert len(fake.sent) == (sending == "auto")
    run = script.runs[0]
    context = db().fetch_all("SELECT context FROM agent_turns WHERE origin = 'wakeup'")[0]
    preset = json.loads(context["context"])["permission_preset"]
    assert preset["read_only"] is (sending == "prepare"), run.brief
    # Changed on the task itself, it holds.
    do(client, "tasks.plan", id=found["id"], sending="auto")
    wait(idle, "it to look")
    assert task(client, found["id"])["sending"] == "auto"


def test_by_itself_someone_new_comes_back_to_the_person(
    client: TestClient, script: Posty, fake: FakeMail
) -> None:
    connect(client, fake)
    know(client, fake, RAVI, KIM)
    permissions(client, "auto")
    script.plays[ONE["title"]] = writer(script, "ravi@example.com", "kim@example.com")
    found = set_up(client, script, ONE)
    start(client, found["id"])
    assert sent_to(fake) == ["ravi@example.com"]
    now = task(client, found["id"])
    held = [m for m in now["messages"] if m["state"] == "ready"]
    assert [(m["to_name"], m["note"]) for m in held] == [
        ("Kim Lee", "Not one of the task's people.")
    ]
    assert now["stage"] == "waiting_you"
    listed = ask(client, "tasks.prepared")["messages"]
    assert [(m["title"], m["message"]["id"]) for m in listed] == [(ONE["title"], held[0]["id"])]


@pytest.mark.parametrize("together", [False, True])
def test_each_is_asked_in_a_mail_of_their_own_unless_the_person_wants_one_for_all(
    client: TestClient, script: Posty, fake: FakeMail, together: bool
) -> None:
    connect(client, fake)
    know(client, fake, RAVI, ANA)
    everyone = ["ravi@example.com", "ana@example.com"]

    def play(run: Run) -> list[Any]:
        refused = "one by one" in str(run.answers)
        if run.called and not (refused and run.called == ["send_mail"]):
            return [TextChunk("Waiting.")]
        to = [[address] for address in everyone] if refused else [everyone]
        return [script.call("send_mail", to=one, subject="Hi", body="Your number?") for one in to]

    script.plays["Get two numbers"] = play
    found = set_up(client, script, {
        "title": "Get two numbers", "done_when": "Both are here", "together": together,
        "people": [{"name": "Ravi"}, {"name": "Ana"}],
        "steps": [{"text": "Ravi's", "person": "Ravi"}, {"text": "Ana's", "person": "Ana"}],
    })  # fmt: skip
    start(client, found["id"])
    names = sorted(m["to_name"] for m in task(client, found["id"])["messages"])
    assert names == (["Ravi Kumar and Ana Silva"] if together else ["Ana Silva", "Ravi Kumar"])


def test_only_preparing_changes_nothing_else(
    client: TestClient, script: Posty, fake: FakeMail
) -> None:
    connect(client, fake)
    know(client, fake, RAVI)

    def play(run: Run) -> list[Any]:
        if run.called:
            return [TextChunk("Ok.")]
        return [
            script.call("create_tasks", tasks=[{"title": "Something"}]),
            script.call("send_mail", to=["ravi@example.com"], subject="Hi", body="Number?"),
        ]

    script.plays[ONE["title"]] = play
    found = set_up(client, script, ONE)
    # A task set up in the old Plan mode keeps only preparing.
    with db().transaction() as tx:
        tx.execute("UPDATE tasks SET sending = 'prepare' WHERE id = ?", (found["id"],))
    start(client, found["id"])
    assert task(client, found["id"])["ready"] == 1 and not fake.sent
    assert len(ask(client, "tasks.list")["tasks"]) == 1


def test_a_failed_send_says_why_and_can_go_again(
    client: TestClient, script: Posty, fake: FakeMail
) -> None:
    connect(client, fake)
    know(client, fake, ANA)
    session = new_session(client)
    mail = script.call("send_mail", to=["ana@example.com"], subject="Hi", body="Number?")
    say_all(client, script, session, "Mail Ana", [mail], [TextChunk("Ready.")])
    number = ask(client, "tasks.prepared")["messages"][0]["message"]["id"]
    server = fake.servers[1]
    server.login = ("someone", "else")  # type: ignore[attr-defined]
    do(client, "tasks.send", ids=[number])
    failed = ask(client, "tasks.prepared")["messages"][0]["message"]
    assert failed["state"] == "failed" and failed["note"] and not fake.sent
    del server.login  # type: ignore[attr-defined]
    do(client, "tasks.send", ids=[number])
    assert len(fake.sent) == 1 and not ask(client, "tasks.prepared")["messages"]


def test_closed_in_the_middle_of_sending_it_isnt_sent_again_by_itself(
    client: TestClient, script: Posty, fake: FakeMail
) -> None:
    from nexusai.modules.agent import module

    connect(client, fake)
    mail = script.call("send_mail", to=["ana@example.com"], subject="Hi", body="Number?")
    say_all(client, script, new_session(client), "Mail Ana", [mail], [TextChunk("Ready.")])
    number = ask(client, "tasks.prepared")["messages"][0]["message"]["id"]
    ctx = module.current().ctx
    assert outgoing.claim(ctx, number) == "ready" and outgoing.claim(ctx, number) is None
    outgoing.interrupted(ctx)
    now = ask(client, "tasks.prepared")["messages"][0]["message"]
    assert now["state"] == "failed" and "Look in Sent first" in now["note"]


def test_a_message_the_person_dropped_isnt_written_again(
    client: TestClient, script: Posty, fake: FakeMail
) -> None:
    connect(client, fake)
    know(client, fake, RAVI)
    script.plays[ONE["title"]] = writer(script, "ravi@example.com")
    found = set_up(client, script, ONE)
    start(client, found["id"])
    kept = task(client, found["id"])["messages"][0]["id"]
    runs = len(script.runs)
    do(client, "tasks.dontSend", id=kept)
    wait(lambda: len(script.runs) > runs and idle(), "Posty to look")
    assert "chose not to send" in script.runs[-1].brief
