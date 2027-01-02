# ruff: noqa: F811
"""Answers find their task (HAND_IT_OVER_PLAN, B3): by mail, in a room and as a file, with a wait
that ends only when its step is done, and reminders that know when to stop."""

from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from fake_mail import FakeMail
from nexusai.api.app import create_app
from nexusai.kernel.config import Config
from nexusai.modules.agent import task_runs
from nexusai.modules.agent.providers import TextChunk
from task_worlds import (
    ANA,
    BUDGET,
    KIM,
    RAVI,
    Posty,
    Run,
    answer,
    answered,
    db,
    idle,
    know,
    message_id,
    send_ready,
    sent_to,
    set_up,
    start,
    task,
)
from test_agent_sessions import new_session, start_turn
from test_agent_work import app_config, client, connect, fake, wait  # noqa: F401 - fixtures
from test_delete_chat import ask, do
from test_messages import TELEGRAM, db
from test_posty_tasks import budget, remind_now, script, states  # noqa: F401 - fixtures
from test_wakeup_waits import ANA as ANA_THERE
from test_wakeup_waits import JIN, room, say, switch  # noqa: F401 - fixtures


def going_out(client: TestClient, number: int) -> None:
    start(client, number)
    send_ready(client, number)


def test_a_reply_from_another_address_counts_for_whom_it_was_sent_to(
    client: TestClient, script: Posty, fake: FakeMail, budget: dict[str, Any]
) -> None:
    number = budget["id"]
    going_out(client, number)
    asked = message_id(fake, "ravi@example.com")
    answer(fake, "Ravi <ravi.home@other.example>", "NUMBER Ravi 240,500", in_reply_to=asked, references=asked)  # fmt: skip
    answered(client, number, 1)
    assert states(client, number) == ["done", "pending", "pending"]
    # Someone who isn't in it, about something else, wakes nobody.
    runs = len(script.runs)
    answer(fake, "Tom <tom@example.com>", "Hello", subject="Something else")
    wait(lambda: len(ask(client, "threads.list")["threads"]) >= 5 and idle(), "Tom's mail")
    assert len(script.runs) == runs


def test_two_answers_at_once_are_both_taken_in(
    client: TestClient, script: Posty, fake: FakeMail, budget: dict[str, Any]
) -> None:
    number = budget["id"]
    going_out(client, number)
    answer(fake, RAVI, "NUMBER Ravi 1")
    answer(fake, ANA, "NUMBER Ana 2")
    answered(client, number, 2)
    assert states(client, number) == ["done", "done", "pending"]


def test_one_mail_can_matter_to_two_tasks(
    client: TestClient, script: Posty, fake: FakeMail
) -> None:
    connect(client, fake)
    know(client, fake, RAVI)
    made = []
    for title in ("The budget number", "The travel number"):
        script.plays[title] = script.collect
        found = set_up(client, script, {
            "title": title, "done_when": "It's here", "people": [{"name": "Ravi"}],
            "steps": [{"text": "Ravi's number", "person": "Ravi"}],
        })  # fmt: skip
        going_out(client, found["id"])
        made.append(found["id"])
    answer(fake, RAVI, "NUMBER Ravi 7")
    for number in made:
        wait(lambda n=number: task(client, n)["status"] == "done", "both to finish")


def test_send_after_they_answered_sends_nothing_and_posty_looks_again(
    client: TestClient, script: Posty, fake: FakeMail, budget: dict[str, Any]
) -> None:
    number = budget["id"]
    start(client, number)
    script.plays[BUDGET["title"]] = lambda _: [TextChunk("Hm.")]
    kim = next(m for m in task(client, number)["messages"] if m["to_name"] == "Kim Lee")
    answer(fake, KIM, "Here is something.")
    answered(client, number, 1)
    runs = len(script.runs)
    do(client, "tasks.send", ids=[kim["id"]])
    wait(lambda: len(script.runs) > runs and idle(), "Posty to look again")
    held = next(m for m in task(client, number)["messages"] if m["id"] == kim["id"])
    assert not fake.sent and (held["state"], held["note"]) == (
        "held",
        "Kim Lee answered meanwhile.",
    )
    # Seen, the person can still send it, and twice is once.
    do(client, "tasks.send", ids=[kim["id"], kim["id"]])
    do(client, "tasks.send", ids=[kim["id"]])
    assert sent_to(fake) == ["kim@example.com"]


def test_never_a_third_reminder_and_the_person_is_told(
    client: TestClient, script: Posty, fake: FakeMail, budget: dict[str, Any]
) -> None:
    number = budget["id"]
    going_out(client, number)
    answer(fake, ANA, "NUMBER Ana 1")
    answered(client, number, 1)
    for _ in range(2):
        remind_now(number)
        ready = [m for m in task(client, number)["messages"] if m["state"] == "ready"]
        assert sorted(m["to_name"] for m in ready) == ["Kim Lee", "Ravi Kumar"]
        send_ready(client, number)
    runs = len(script.runs)
    remind_now(number)
    now = task(client, number)
    assert len(script.runs) == runs and now["ready"] == 0 and now["nudge_at"] is None
    assert now["needs"] == "Ravi Kumar and Kim Lee haven't answered."
    assert sent_to(fake).count("ana@example.com") == 1
    assert sent_to(fake).count("kim@example.com") == 3
    # A late answer still counts.
    answer(fake, KIM, "NUMBER Kim 3")
    wait(lambda: states(client, number)[2] == "done" and idle(), "Kim's number")


def test_no_second_message_the_same_day_however_posty_was_woken(
    client: TestClient, script: Posty, fake: FakeMail, budget: dict[str, Any]
) -> None:
    number = budget["id"]
    going_out(client, number)

    def pushy(run: Run) -> list[Any]:
        if run.called:
            return [TextChunk("Fine.")]
        return [script.write("Kim", "kim@example.com", "Hurry up!")]

    script.plays[BUDGET["title"]] = pushy
    answer(fake, RAVI, "Hello")
    answered(client, number, 1)
    assert "less than a working day ago" in script.runs[-1].answers[-1]
    assert task(client, number)["ready"] == 0 and len(fake.sent) == 3


def test_reminder_days_skip_the_weekend() -> None:
    friday = datetime(2026, 12, 25).date()
    assert task_runs.next_working(friday).isoformat() == "2026-12-28"
    assert task_runs.next_working(friday - timedelta(days=1)) == friday


def test_a_reminder_missed_while_the_app_was_closed_comes_once(
    app_config: Config, script: Posty, fake: FakeMail
) -> None:
    script.plays[BUDGET["title"]] = script.collect
    with TestClient(create_app(app_config), base_url="http://127.0.0.1:4100") as client:
        connect(client, fake)
        know(client, fake, RAVI, ANA, KIM)
        number = set_up(client, script, BUDGET)["id"]
        going_out(client, number)
        with db().transaction() as tx:
            tx.execute("UPDATE task_messages SET sent = '2020-01-01T09:00:00+00:00'")
            tx.execute("UPDATE tasks SET nudge_at = '2020-01-03T10:00' WHERE id = ?", (number,))
    with TestClient(create_app(app_config), base_url="http://127.0.0.1:4100") as client:
        wait(lambda: task(client, number)["ready"] == 3 and idle(), "the reminders")
        assert task(client, number)["nudge_at"] > "2026"
        assert sum(run.asked.count("due a reminder now") for run in script.runs) == 1 or (
            len({m["to_name"] for m in task(client, number)["messages"] if m["state"] == "ready"})
            == 3
        )


# Rooms


def test_the_same_in_a_room(client: TestClient, script: Posty, room: int) -> None:
    switch(client, room, "when_i_ask")
    say(client, "m0a", JIN, "Morning")
    names = {p["display_name"] for p in ask(client, "messages.room", id=room)["members"]}
    assert len(names) >= 2
    title = "Get the plan approved"
    script.plays[title] = script.collect
    found = set_up(client, script, {
        "title": title, "done_when": "Ana says yes", "people": [{"name": "Ana", "room": room}],
        "steps": [{"text": "Ana's yes", "person": "Ana"}],
    })  # fmt: skip
    number = found["id"]
    assert found["people"][0]["room"] == room
    start(client, number)
    ready = task(client, number)["messages"]
    assert [m["kind"] for m in ready] == ["room"] and ready[0]["text"].startswith("Via ")
    assert not ask(client, "messages.outbox", source=TELEGRAM)["items"]
    send_ready(client, number)
    assert len(ask(client, "messages.outbox", source=TELEGRAM)["items"]) == 1

    say(client, "m1", JIN, "What about lunch?")
    wait(idle, "nothing to start")
    assert task(client, number)["waiting"] == 1
    say(client, "m2", ANA_THERE, "Tomorrow, promise")
    answered(client, number, 1)
    assert states(client, number) == ["pending"] and task(client, number)["waiting"] == 1
    say(client, "m3", ANA_THERE, "NUMBER Ana 1 approved")
    wait(lambda: task(client, number)["status"] == "done", "it to finish")


def test_one_by_mail_and_one_in_a_room(
    client: TestClient, script: Posty, fake: FakeMail, room: int
) -> None:
    connect(client, fake)
    know(client, fake, RAVI)
    switch(client, room, "when_i_ask")
    title = "Contract ready to sign"
    script.plays[title] = script.collect
    found = set_up(client, script, {
        "title": title, "done_when": "Both said yes",
        "people": [{"name": "Ana", "room": room}, {"name": "Ravi"}],
        "steps": [{"text": "Ana's yes", "person": "Ana"}, {"text": "Ravi's yes", "person": "Ravi"}],
    })  # fmt: skip
    going_out(client, found["id"])
    assert sent_to(fake) == ["ravi@example.com"]
    say(client, "m1", ANA_THERE, "NUMBER Ana 1")
    answered(client, found["id"], 1)
    answer(fake, RAVI, "NUMBER Ravi 1")
    wait(lambda: task(client, found["id"])["status"] == "done", "both to be in")


def test_a_room_posty_is_off_in_is_asked_about(
    client: TestClient, script: Posty, room: int
) -> None:
    switch(client, room, "off")
    with pytest.raises(AssertionError, match="I'm off there now"):
        set_up(client, script, {
            "title": "Ask Ana", "done_when": "A yes", "people": [{"name": "Ana", "room": room}],
            "steps": [{"text": "Ana's yes", "person": "Ana"}],
        })  # fmt: skip


def test_someone_in_a_room_nothing_can_be_sent_to_is_reached_by_mail(
    client: TestClient, script: Posty, fake: FakeMail, room: int
) -> None:
    """Knowing the rooms, Posty names one for whoever it finds there."""
    connect(client, fake)
    know(client, fake, ANA)
    with db().transaction() as tx:
        tx.execute(
            "UPDATE chat_rooms SET meta = json_set(meta, '$.matrix_can_send', json('false'))"
        )
    found = set_up(client, script, {
        "title": "Ask Ana", "done_when": "A yes", "people": [{"name": "Ana", "room": room}],
        "steps": [{"text": "Ana's yes", "person": "Ana"}],
    })  # fmt: skip
    [ana] = found["people"]
    assert ana["address"] == "ana@example.com" and ana["room"] is None


# Files


@pytest.mark.parametrize("asks", ["allow", "question"])
def test_what_a_task_waits_for_isnt_held_up_by_an_unanswered_ask(
    client: TestClient, script: Posty, fake: FakeMail, asks: str
) -> None:
    """Its first run stopped at an Allow, so the mail it waited for woke nothing (benchmark,
    2026-12-26)."""
    connect(client, fake)
    title = "Read the pen test"

    def wait_or_read(run: Run) -> list[Any]:
        if "PENTEST" not in run.asked:
            if asks == "question":
                return [script.call("ask_user", question="Which office?")]
            return [script.call("run_command", command="echo hi")]
        if "update_plan" not in run.called:
            return [script.call("update_plan", steps=[{"text": t, "state": "done"} for t, _ in run.steps])]  # fmt: skip
        if run.answers and "call save_checkpoint" in run.answers[-1]:
            return [script.call("save_checkpoint", summary="3 findings")]
        return [TextChunk("3 findings.")]

    script.plays[title] = wait_or_read
    given = {
        "title": title, "done_when": "The findings are counted",
        "steps": [{"text": "The result", "waits_for": {"on": "mail", "words": "pentest"}}],
    }  # fmt: skip
    # With nobody to write to it starts by itself.
    script.replies = [[script.call("propose_task", **given)], [TextChunk("Started.")]]
    start_turn(client, new_session(client), "Read the pen test when it comes")
    wait(lambda: db().fetch_all("SELECT 1 FROM tasks WHERE needs != ''"), "it to ask")
    found = db().fetch_all("SELECT id FROM tasks")[0]
    answer(fake, "Security <sec@example.com>", "PENTEST: 3 findings", subject="Pentest result")
    wait(lambda: task(client, found["id"])["status"] == "done", "the mail to be read")
    wait(idle, "nothing more")
    assert task(client, found["id"])["needs"] == ""
    assert not db().fetch_all("SELECT 1 FROM channel_messages WHERE kind = 'ask' AND status = 'open'")  # fmt: skip
    assert not db().fetch_all("SELECT 1 FROM tool_approvals WHERE status = 'pending'")
    assert not db().fetch_all("SELECT 1 FROM notifications WHERE detail = 'You stopped it.'")


def test_a_new_file_wakes_only_the_task_that_waits_for_it(
    client: TestClient, script: Posty, app_config: Config
) -> None:
    folder = Path(app_config.home) / "artifacts" / "Receipts"
    folder.mkdir(parents=True)
    (folder / "old.txt").write_text("old", "utf-8")

    def file(run: Run) -> list[Any]:
        if "A file came" in run.asked and "update_plan" not in run.called:
            return [script.call("update_plan", steps=[{"text": t, "state": "done"} for t, _ in run.steps])]  # fmt: skip
        if run.answers and "call save_checkpoint" in run.answers[-1]:
            return [script.call("save_checkpoint", summary="Added")]
        return [TextChunk("Not yet.")]

    made = {}
    for title, where in (("Add the receipt", "Receipts"), ("Read the lease", "Leases")):
        script.plays[title] = file
        found = set_up(client, script, {
            "title": title, "done_when": "It's added",
            "steps": [{"text": "The file", "waits_for": {"on": "file", "folder": where}}],
        })  # fmt: skip
        start(client, found["id"])
        made[title] = found["id"]
    (folder / "taxi.txt").write_text("Taxi 12", "utf-8")
    wait(lambda: task(client, made["Add the receipt"])["status"] == "done", "the file to be seen")
    wait(idle, "nothing more")
    assert task(client, made["Read the lease"])["status"] == "in_progress"
    # Seen as it was made and again once written, it is still one file.
    noted = {r["ref"].partition("@")[0] for r in db().fetch_all("SELECT ref FROM task_answers")}
    assert len(noted) == 1


def test_a_reply_that_settles_nothing_is_told_not_left_in_silence(
    client: TestClient, script: Posty, fake: FakeMail
) -> None:
    connect(client, fake)
    know(client, fake, RAVI)
    script.plays["Count"] = script.collect
    made = set_up(client, script, {
        "title": "Count", "done_when": "The count is here", "people": [{"name": "Ravi"}],
        "steps": [{"text": "Ravi's count", "person": "Ravi"}],
        "messages": [{"person": "Ravi", "subject": "Count", "text": "How many are you?"}],
    })  # fmt: skip
    start(client, made["id"])
    asked = message_id(fake, "ravi@example.com")
    answer(fake, RAVI, "There are 27 modules.", in_reply_to=asked, references=asked)
    answered(client, made["id"], 1)
    wait(lambda: task(client, made["id"])["needs"] and idle(), "the person to be told")
    assert task(client, made["id"])["needs"] == 'They answered, but "Ravi\'s count" is still open.'
