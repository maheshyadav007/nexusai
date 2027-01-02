# ruff: noqa: F811
"""Tasks Posty does for the person: set up in the chat, worked on until they're done, handed over
and back (HAND_IT_OVER_PLAN, part B). Scripted model and fake servers only."""

import threading
import time
from datetime import UTC, datetime
from email import message_from_bytes
from typing import Any

import pytest
from fastapi.testclient import TestClient

from fake_mail import FakeMail, make_mail
from nexusai.api.app import create_app
from nexusai.kernel.config import Config
from nexusai.modules.agent import gateway, module, task_runs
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
    before_session_lines,
    db,
    idle,
    know,
    message_id,
    say_all,
    send_ready,
    sent_to,
    set_up,
    start,
    task,
    waking,
)
from test_agent_sessions import new_session, start_turn
from test_agent_work import app_config, client, connect, fake, wait  # noqa: F401 - fixtures
from test_delete_chat import ask, do


@pytest.fixture
def script(monkeypatch: pytest.MonkeyPatch) -> Posty:
    posty = Posty()
    monkeypatch.setattr(gateway, "resolve_provider", lambda _: (posty, "script-model"))
    return posty


@pytest.fixture
def budget(client: TestClient, script: Posty, fake: FakeMail) -> dict[str, Any]:
    """The budget task, set up and not started. The chat's mode asks before sending."""
    connect(client, fake)
    know(client, fake, RAVI, ANA, KIM)
    script.plays[BUDGET["title"]] = script.collect
    return set_up(client, script, BUDGET)


def mode(client: TestClient, chosen: str) -> None:
    do(client, "permissions.save", yolo=chosen == "auto")


def states(client: TestClient, identifier: int) -> list[str]:
    return [step["state"] for step in task(client, identifier)["steps"]]


# Setting it up


def test_nothing_starts_before_start_and_start_twice_starts_once(
    client: TestClient, script: Posty, fake: FakeMail, budget: dict[str, Any]
) -> None:
    assert budget["proposed"] and budget["done_by"] == "me" and budget["sending"] == "ask"
    assert [p["address"] for p in budget["people"]] == [
        "ravi@example.com", "ana@example.com", "kim@example.com",
    ]  # fmt: skip
    assert budget["nudge_at"] and not budget["started"]
    assert not fake.sent and not db().fetch_all("SELECT 1 FROM routines WHERE use = 'wakeup'")
    assert ask(client, "tasks.setUp", session=budget["set_up_in"])["tasks"][0]["id"] == budget["id"]

    start(client, budget["id"])
    start(client, budget["id"])
    now = task(client, budget["id"])
    assert (now["done_by"], now["status"], now["stage"], now["ready"]) == (
        "posty", "in_progress", "waiting_you", 3,
    )  # fmt: skip
    # Kept ready, one each, and in a chat of its own.
    assert not fake.sent and now["chat"] != budget["set_up_in"]
    runs = db().fetch_all("SELECT 1 FROM routines WHERE task = ? AND outcome LIKE 'Start%'", (budget["id"],))  # fmt: skip
    assert len(runs) == 1


def test_the_budget_from_start_to_finish(
    client: TestClient, script: Posty, fake: FakeMail, budget: dict[str, Any]
) -> None:
    number = budget["id"]
    start(client, number)
    send_ready(client, number)
    assert sorted(sent_to(fake)) == ["ana@example.com", "kim@example.com", "ravi@example.com"]
    assert (
        task(client, number)["waiting"] == 3 and task(client, number)["stage"] == "waiting_others"
    )

    answer(fake, RAVI, "Lunch on Friday?", subject="Lunch")
    answered(client, number, 1)
    answer(fake, RAVI, "I'll send it tomorrow.")
    answered(client, number, 2)
    assert states(client, number) == ["pending"] * 3 and task(client, number)["waiting"] == 3
    answer(fake, ANA, "NUMBER Ana 118,000")
    answer(fake, RAVI, "NUMBER Ravi 240,500")
    answered(client, number, 4)
    assert states(client, number) == ["done", "done", "pending"]

    # Kim's reminder comes on time, and Ravi and Ana aren't reminded.
    remind_now(number)
    now = task(client, number)
    assert [(m["to_name"], m["reminder"]) for m in now["messages"] if m["state"] == "ready"] == [
        ("Kim Lee", True)
    ]
    send_ready(client, number)
    assert sent_to(fake).count("kim@example.com") == 2 and len(fake.sent) == 4
    answer(fake, KIM, "NUMBER Kim 87,250")
    wait(lambda: task(client, number)["status"] == "done", "the task to finish")
    wait(idle, "the last run to end")
    done = task(client, number)
    assert "445,750" in done["result"] and [s["result"] for s in done["steps"]] == [
        "240,500", "118,000", "87,250",
    ]  # fmt: skip
    assert len(fake.sent) == 4 and done["stage"] is None
    told = [n["title"] for n in ask(client, "notifications.list")["items"]]
    assert f"Done: {BUDGET['title']}" in told


def remind_now(number: int) -> None:
    """The reminder time is here, and everyone was written to two days ago."""
    from nexusai.modules.agent import module as agent

    def settled() -> bool:
        """The one waiting is for the task's own time, so nothing is about to replace it."""
        rows = db().fetch_all(
            "SELECT s.next_run, t.nudge_at FROM routines r JOIN tasks t ON t.id = r.task"
            " JOIN schedules s ON s.id = CAST(r.ref AS INTEGER) WHERE r.task = ?"
            " AND r.status = 'waiting' AND r.outcome LIKE 'Look at who%' ORDER BY r.id DESC LIMIT 1",
            (number,),
        )
        if not rows or not rows[0]["next_run"] or not rows[0]["nudge_at"]:
            return False
        due = datetime.fromisoformat(rows[0]["nudge_at"]).astimezone()
        return idle() and datetime.fromisoformat(rows[0]["next_run"]) == due

    wait(settled, "its reminder to be set")
    held = db().fetch_all(
        "SELECT MAX(id) AS id FROM routines WHERE task = ? AND outcome LIKE 'Look at who%'",
        (number,),
    )[0]["id"]
    with db().transaction() as tx:
        tx.execute(
            "UPDATE task_messages SET sent = '2020-01-01T09:00:00+00:00' WHERE sent IS NOT NULL"
        )
        tx.execute(
            "UPDATE task_answers SET at = '2020-01-01T10:00:00+00:00' WHERE task = ?", (number,)
        )
        # The task and its reminder move together, so a look at the task in between keeps it.
        past = datetime(2020, 1, 1, 10)
        tx.execute("UPDATE tasks SET nudge_at = ? WHERE id = ?", (f"{past:%Y-%m-%dT%H:%M}", number))
        tx.execute(
            "UPDATE schedules SET next_run = ?, date = '2020-01-01',"
            " time = '10:00' WHERE id IN (SELECT"
            " CAST(ref AS INTEGER) FROM routines WHERE task = ? AND outcome LIKE 'Look at who%'"
            " AND status = 'waiting')",
            (past.astimezone(UTC).isoformat(), number),
        )
    agent._scheduler.poke()  # type: ignore[union-attr]
    # Looked at, and set for the next time or for never.
    wait(
        lambda: (
            not db().fetch_all("SELECT 1 FROM routines WHERE task = ? AND id = ?", (number, held))
            or db().fetch_all(
                "SELECT 1 FROM trigger_runs t JOIN routines r ON r.ref = CAST(t.schedule AS TEXT)"
                " WHERE r.id = ? AND t.status = 'done'",
                (held,),
            )
        ),
        "the reminder run",
    )
    wait(idle, "it to rest")


def test_ticking_off_the_last_step_doesnt_pass_off_old_words_as_the_result(
    client: TestClient, script: Posty, fake: FakeMail, budget: dict[str, Any]
) -> None:
    number = budget["id"]
    start(client, number)
    send_ready(client, number)
    for step in task(client, number)["steps"]:
        do(client, "tasks.step", task=number, id=step["id"], result="100")
    wait(lambda: task(client, number)["status"] == "done", "it to finish")
    assert not task(client, number)["result"]


def test_what_posty_says_as_the_person_writes_the_last_answer_is_the_result(
    client: TestClient, script: Posty, fake: FakeMail, budget: dict[str, Any]
) -> None:
    number = budget["id"]
    start(client, number)
    send_ready(client, number)
    wait(idle, "it to rest")
    now = task(client, number)
    steps = [{"text": s["text"], "state": "done", "note": "100"} for s in now["steps"]]
    script.plays[BUDGET["title"]] = lambda run: (
        [TextChunk("The total is 300.")]
        if "update_plan" in run.called
        else [script.call("update_plan", steps=steps)]
    )
    start_turn(client, now["chat"], "They all told me 100")
    wait(lambda: task(client, number)["status"] == "done", "it to finish")
    assert task(client, number)["result"] == "The total is 300."


def test_two_people_with_one_name_are_asked_about_and_the_answer_settles_it(
    client: TestClient, script: Posty, fake: FakeMail
) -> None:
    connect(client, fake)
    know(client, fake, RAVI, "Ravi Shah <ravi.shah@example.com>")
    session = new_session(client)
    given = {
        "title": "Get the plan from Ravi", "done_when": "The plan is here",
        "people": [{"name": "Ravi", "address": "ravi@example.com"}],
        "steps": [{"text": "Ravi's plan", "person": "Ravi"}],
    }  # fmt: skip
    said = say_all(
        client, script, session, "Get the plan from Ravi",
        [script.call("propose_task", **given)], [TextChunk("Which Ravi?")],
    )  # fmt: skip
    assert "Which Ravi? " in said and "ask_user" in said
    assert not db().fetch_all("SELECT 1 FROM tasks")
    said = say_all(
        client, script, session, "Ravi Shah (ravi.shah@example.com)",
        [script.call("propose_task", **{**given, "people": [{"name": "Ravi"}]})], [TextChunk("Ok.")],
    )  # fmt: skip
    found = ask(client, "tasks.setUp", session=session)["tasks"]
    assert [p["address"] for p in found[0]["people"]] == ["ravi.shah@example.com"], said[-800:]


def test_a_person_found_in_memory_isnt_asked_about_and_an_unknown_one_is(
    client: TestClient, script: Posty, fake: FakeMail
) -> None:
    connect(client, fake)
    do(client, "memory.save", text="Meera Iyer's address is meera@example.com")
    given = {
        "title": "Ask Meera for the photos", "done_when": "The photos are here",
        "people": [{"name": "Meera", "address": "meera@example.com"}],
        "steps": [{"text": "Meera's photos", "person": "Meera"}],
    }  # fmt: skip
    found = set_up(client, script, given)
    assert [p["address"] for p in found["people"]] == ["meera@example.com"]
    said = say_all(
        client, script, new_session(client), "Ask Tom for the photos",
        [script.call("propose_task", **{**given, "title": "Photos from Tom", "people": [
            {"name": "Tom", "address": "tom@example.com"}], "steps": [{"text": "Tom's photos", "person": "Tom"}]})],
        [TextChunk("Is it right?")],
    )  # fmt: skip
    assert "right for Tom? Nothing here confirms it" in said


def test_someone_only_waited_for_needs_no_address(
    client: TestClient, script: Posty, fake: FakeMail
) -> None:
    """Posty asked for the address of an office that only had to write (GPT-6 Luna, 2026-12-27)."""
    connect(client, fake)
    given = {
        "title": "Tell what the inspection found", "done_when": "The findings are told",
        "people": [{"name": "Lab office"}],
        "steps": [
            {"text": "The inspection mail", "person": "Lab office", "waits_for": {"on": "mail", "words": "inspection"}},
            {"text": "Tell what it says"},
        ],
    }  # fmt: skip
    found = set_up(client, script, given)
    assert not found["people"]
    assert found["steps"][0]["waits_text"] == "Mail from Lab office with inspection"
    # Written to as well, their address is needed.
    said = say_all(
        client, script, new_session(client), "Ask the lab office for the inspection",
        [script.call("propose_task", **{**given, "title": "Ask the lab", "messages": [{"person": "Lab office", "text": "When is it?"}]})],
        [TextChunk("What is it?")],
    )  # fmt: skip
    assert "What is Lab office's mail address?" in said


def test_the_person_themself_needs_no_address(
    client: TestClient, script: Posty, fake: FakeMail
) -> None:
    """Posty named the person among those it writes to, and kept asking them for their own address
    (GPT-6 Luna, 2026-12-27). Their team is someone to write to."""
    connect(client, fake)
    know(client, fake, RAVI)
    me = {
        "names": ["Dana Cole", "Dana", "Harbor team"],
        "ids": [],
        "addresses": ["dana@example.com"],
        "not_you": [],
    }
    do(client, "me.save", **me)
    given = {
        "title": "Ravi's date", "done_when": "Dana knows the date",
        "people": [{"name": "Ravi"}, {"name": "Dana Cole", "address": "dana.cole"}],
        "steps": [{"text": "Ravi's date", "person": "Ravi"}, {"text": "Tell Dana the date", "person": "Dana Cole"}],
        "messages": [{"person": "Ravi", "text": "Which day?"}],
    }  # fmt: skip
    found = set_up(client, script, given)
    assert [p["address"] for p in found["people"]] == ["ravi@example.com"] and len(
        found["steps"]
    ) == 2
    # Called "you", with their own address or a step that waits for their yes, it's still them.
    mine = {**given, "title": "Ravi's second date", "people": [{"name": "Ravi"}, {"name": "you", "address": "dana@example.com"}],
            "steps": [{"text": "Ravi's date", "person": "Ravi"}, {"text": "Look at it", "person": "you", "waits_for": {"on": "you"}}]}  # fmt: skip
    found = set_up(client, script, mine)
    assert [p["address"] for p in found["people"]] == ["ravi@example.com"]
    assert found["steps"][1]["waits_text"] == "Your OK"
    team = {**given, "title": "The team's date", "people": [{"name": "Harbor team"}], "messages": [],
            "steps": [{"text": "Their date", "person": "Harbor team"}]}  # fmt: skip
    said = say_all(
        client, script, new_session(client), "Get the date from the Harbor team",
        [script.call("propose_task", **team)], [TextChunk("What is it?")],
    )  # fmt: skip
    assert "What is Harbor team's mail address?" in said


def test_a_task_needs_steps_and_when_its_done(client: TestClient, script: Posty) -> None:
    said = say_all(
        client, script, new_session(client), "Total the receipts",
        [script.call("propose_task", title="Total the receipts")], [TextChunk("Hm.")],
    )  # fmt: skip
    assert "give at least one step" in said and not db().fetch_all("SELECT 1 FROM tasks")


def test_messages_written_before_start_go_out_with_it(
    client: TestClient, script: Posty, fake: FakeMail
) -> None:
    connect(client, fake)
    know(client, fake, RAVI, ANA, KIM)
    script.plays[BUDGET["title"]] = script.collect
    first = [{"person": n, "text": f"Hi {n}, your number?"} for n in ("Ravi", "Ana", "Kim")]
    found = set_up(client, script, {**BUDGET, "messages": first})
    assert found["ready"] == 3 and not fake.sent
    # Not listed with the messages that wait alone: they go with Start.
    assert not ask(client, "tasks.prepared")["messages"]
    start(client, found["id"])
    assert len(fake.sent) == 3 and task(client, found["id"])["waiting"] == 3


def test_after_start_nobody_is_asked_twice_or_for_more_than_the_task_needs(
    client: TestClient, script: Posty, fake: FakeMail
) -> None:
    connect(client, fake)
    know(client, fake, RAVI, ANA, KIM)
    mode(client, "auto")
    first = [{"person": name, "subject": "Budget", "text": "Your number, please?"} for name in ("Ravi", "Ana", "Kim")]  # fmt: skip
    told: list[str] = []

    def curious(run: Run) -> list[Any]:
        if run.called == ["update_plan"]:
            extra = {"to": ["ana@example.com"], "subject": "Budget", "body": "Is that in euros?"}
            return [script.call("send_mail", **extra)]
        if run.called[-1:] == ["send_mail"]:
            told.append(run.answers[-1])
            return [TextChunk("Waiting.")]
        return script.collect(run)

    script.plays[BUDGET["title"]] = curious
    found = set_up(client, script, {**BUDGET, "messages": first})
    start(client, found["id"])
    # Everyone was asked with Start, so there's nothing to run for until someone answers.
    assert len(fake.sent) == 3 and not script.runs
    now = task(client, found["id"])
    assert now["stage"] == "waiting_others" and now["nudge_at"]
    answer(fake, ANA, "NUMBER Ana 118,000")
    wait(lambda: states(client, found["id"])[1] == "done" and idle(), "Ana's number")
    assert len(told) == 1 and "Ana Silva already gave their answer" in told[0]
    assert len(fake.sent) == 3 and task(client, found["id"])["waiting"] == 2


def test_it_never_finishes_while_a_question_of_its_own_is_unanswered(
    client: TestClient, script: Posty, fake: FakeMail
) -> None:
    connect(client, fake)
    know(client, fake, RAVI, ANA)
    mode(client, "auto")
    title = "Costs from Ravi and Ana"
    names = ["Ravi's cost", "Ana's cost", "One table"]
    told: list[str] = []

    def plan(*done: str) -> Any:
        steps = [{"text": t, "state": "done" if t in done else "pending"} for t in names]
        return script.call("update_plan", steps=steps)

    def ask_ana() -> Any:
        return script.call(
            "send_mail", to=["ana@example.com"], subject="Cost", body="Is that in euros?"
        )

    def hasty(run: Run) -> list[Any]:
        told.extend(run.answers[-1:])
        here = len(run.called)
        if "EUROS" in run.asked:
            turn: list[Any] = [plan(*names), script.call("save_checkpoint", summary="| 30 |")]
        elif "NUMBER Ana" not in run.asked:
            turn = [plan(names[0])] if "NUMBER Ravi" in run.asked else []
        else:
            # Everything is in. It asks one more thing, and says it's done in the same run.
            turn = [
                plan(*names[:2]), ask_ana(), plan(*names),
                script.call("save_checkpoint", summary="| 30, maybe |"),
            ]  # fmt: skip
        return [turn[here]] if here < len(turn) else [TextChunk("That's all for now.")]

    script.plays[title] = hasty
    first = [
        {"person": n, "subject": "Cost", "text": "Your cost, please?"} for n in ("Ravi", "Ana")
    ]
    found = set_up(
        client, script,
        {
            "title": title, "done_when": "One table has both", "messages": first,
            "people": [{"name": "Ravi"}, {"name": "Ana"}],
            "steps": [{"text": names[0], "person": "Ravi"}, {"text": names[1], "person": "Ana"}, {"text": names[2]}],
        },
    )  # fmt: skip
    number = found["id"]
    start(client, number)
    answer(fake, RAVI, "NUMBER Ravi 10")
    wait(lambda: states(client, number)[0] == "done" and idle(), "Ravi's cost")
    answer(fake, ANA, "NUMBER Ana 20")
    wait(lambda: len(fake.sent) == 3 and idle(), "its question to go out")

    assert any("Ana Silva hasn't answered" in said for said in told)
    now = task(client, number)
    assert now["status"] != "done" and now["waiting"] == 1 and now["stage"] == "waiting_others"
    assert states(client, number)[1] != "done" and sent_to(fake).count("ana@example.com") == 2

    answer(fake, ANA, "EUROS, yes")
    wait(lambda: task(client, number)["status"] == "done" and idle(), "it to finish")
    assert "30" in task(client, number)["result"] and len(fake.sent) == 3


def test_a_todo_becomes_the_goal_and_keeps_its_name_and_reminder(
    client: TestClient, script: Posty, fake: FakeMail
) -> None:
    connect(client, fake)
    know(client, fake, RAVI, ANA, KIM)
    made = do(client, "todos.save", title="budget!!", notes="For the board")
    found = set_up(client, script, {**BUDGET, "todo": f"task:{made['id']}", "notes": "Use euros"})
    assert (found["id"], found["title"], found["proposed"]) == (made["id"], "budget!!", False)
    assert found["notes"] == "For the board\n\nUse euros" and len(found["steps"]) == 3
    ring = do(client, "todos.save", title="Call the bank", due="2031-05-01", time="09:00")
    given = {"title": "Call the bank", "done_when": "Done", "steps": [{"text": "Find the number"}]}
    other = set_up(client, script, {**given, "todo": f"reminder:{ring['id']}"})
    assert db().fetch_all("SELECT task FROM reminders")[0]["task"] == other["id"]


def test_a_yes_in_the_chat_starts_it_but_not_before_they_saw_it(
    client: TestClient, script: Posty, fake: FakeMail
) -> None:
    connect(client, fake)
    know(client, fake, RAVI, ANA, KIM)
    script.plays[BUDGET["title"]] = script.collect
    found = set_up(client, script, {**BUDGET, "start": True})
    assert found["done_by"] == "me"
    again = script.call("propose_task", title=BUDGET["title"], start=True, todo=f"task:{found['id']}")  # fmt: skip
    say_all(client, script, found["set_up_in"], "Yes, start", [again], [TextChunk("Started.")])
    wait(lambda: task(client, found["id"])["ready"] == 3, "it to start")
    wait(idle, "its first run")


# Kinds of task


def test_one_without_people_runs_straight_through(client: TestClient, script: Posty) -> None:
    def receipts(run: Run) -> list[Any]:
        if "update_plan" not in run.called:
            steps = [{"text": t, "state": "done", "note": "42"} for t, _ in run.steps]
            return [script.call("update_plan", steps=steps)]
        return [script.call("save_checkpoint", summary="Total 42")]

    script.plays["Total the receipts"] = receipts
    found = set_up(client, script, {
        "title": "Total the receipts", "done_when": "There is a total",
        "steps": [{"text": "Sort them"}, {"text": "Add them up"}],
    })  # fmt: skip
    assert found["nudge_at"] is None and not found["people"]
    do(client, "tasks.start", id=found["id"])
    wait(lambda: task(client, found["id"])["status"] == "done", "it to finish")
    assert task(client, found["id"])["result"] == "Total 42"


def test_one_that_waits_for_a_mail_then_goes_on(
    client: TestClient, script: Posty, fake: FakeMail
) -> None:
    connect(client, fake)

    def visa(run: Run) -> list[Any]:
        if "VISA-77" in run.asked and "update_plan" not in run.called:
            steps = [{"text": t, "state": "done"} for t, _ in run.steps]
            return [script.call("update_plan", steps=steps)]
        if "update_plan" in run.called:
            return [script.call("save_checkpoint", summary="The form is filled")]
        return [TextChunk("Nothing yet.")]

    script.plays["Fill the visa form"] = visa
    found = set_up(client, script, {
        "title": "Fill the visa form", "done_when": "The form is filled",
        "steps": [
            {"text": "The visa mail", "waits_for": {"on": "mail", "subject": "visa"}},
            {"text": "Fill the form"},
        ],
    })  # fmt: skip
    assert found["steps"][0]["waits_text"] == "Mail about visa"
    start(client, found["id"])
    assert task(client, found["id"])["stage"] == "waiting_others"
    fake.state.deliver(
        make_mail(subject="Your visa", sender="Office <o@example.com>", body="VISA-77")
    )
    wait(lambda: task(client, found["id"])["status"] == "done", "it to finish")


@pytest.mark.parametrize(
    "awaited",
    [
        {"sender": "Lab office", "words": "inspection findings", "subject": "final report"},
        {"words": "lift inspection, inspection", "subject": "lift inspection results"},
    ],
)
def test_a_step_waits_on_when_the_mail_wasnt_the_one(
    client: TestClient, script: Posty, fake: FakeMail, awaited: dict[str, str]
) -> None:
    """The mail was worded another way, so the task never woke (GPT-6 Luna, 2026-12-27)."""
    connect(client, fake)
    title, woken = "Tell what the inspection found", []

    def play(run: Run) -> list[Any]:
        if "update_plan" in run.called:
            return [script.call("save_checkpoint", summary="4 findings")]
        woken.append(run.asked)
        if "LIFT-4" in run.asked:
            steps = [{"text": t, "state": "done"} for t, _ in run.steps]
            return [script.call("update_plan", steps=steps)]
        return [TextChunk("Not yet.")]

    script.plays[title] = play
    found = set_up(client, script, {
        "title": title, "done_when": "The findings are told",
        "steps": [{"text": "The mail", "waits_for": {"on": "mail", **awaited}}, {"text": "Tell it"}],
    })  # fmt: skip
    start(client, found["id"])
    begun = len(woken)
    lab = "Lab office <lab@example.com>"
    fake.state.deliver(make_mail(subject="Lunch", sender="Mia <mia@example.com>", body="Noon?"))
    fake.state.deliver(make_mail(subject="Inspection date", sender=lab, body="It is on Monday"))
    wait(lambda: len(woken) == begun + 1 and idle(), "a look at the first")
    assert "It is on Monday" in woken[-1] and task(client, found["id"])["status"] == "in_progress"
    fake.state.deliver(make_mail(subject="Inspection: result", sender=lab, body="LIFT-4"))
    wait(lambda: task(client, found["id"])["status"] == "done", "it to finish")
    # Each mail once, and the lunch never.
    assert len(woken) == begun + 2 and not any("Noon?" in asked for asked in woken)


def test_three_at_once_and_each_answer_reaches_its_own(
    client: TestClient, script: Posty, fake: FakeMail
) -> None:
    connect(client, fake)
    know(client, fake, RAVI, ANA, KIM)
    mode(client, "auto")
    made = []
    for name in ("Ravi", "Ana", "Kim"):
        title = f"Get the {name} number"
        script.plays[title] = script.collect
        made.append(set_up(client, script, {
            "title": title, "done_when": "It's here", "people": [{"name": name}],
            "steps": [{"text": f"{name}'s number", "person": name}],
        }))  # fmt: skip
    for found in made:
        do(client, "tasks.start", id=found["id"])
    wait(lambda: len(fake.sent) == 3 and idle(), "all three to be asked")
    assert len({task(client, f["id"])["chat"] for f in made}) == 3
    answer(fake, ANA, "NUMBER Ana 7")
    wait(lambda: task(client, made[1]["id"])["status"] == "done", "Ana's to finish")
    wait(idle, "nothing more")
    assert [task(client, f["id"])["status"] for f in made] == ["in_progress", "done", "in_progress"]
    assert not db().fetch_all("SELECT 1 FROM task_answers WHERE task != ?", (made[1]["id"],))


# Who does it


def test_handing_over_and_back_keeps_everything_and_sends_nothing_twice(
    client: TestClient, script: Posty, fake: FakeMail, budget: dict[str, Any]
) -> None:
    number = budget["id"]
    start(client, number)
    send_ready(client, number)
    do(client, "tasks.hand", id=number, to="me")
    wait(lambda: not waking(number), "its wake-ups to stop")
    runs = len(script.runs)
    # What comes meanwhile is noted, and Posty isn't woken.
    answer(fake, RAVI, "NUMBER Ravi 240,500")
    answered(client, number, 1)
    assert len(script.runs) == runs and task(client, number)["stage"] is None
    ana = task(client, number)["steps"][1]["id"]
    do(client, "tasks.step", task=number, id=ana, result="118,000")
    before = task(client, number)

    do(client, "tasks.hand", id=number, to="posty")
    wait(lambda: states(client, number) == ["done", "done", "pending"], "Ravi's to be taken in")
    wait(idle, "it to rest")
    now = task(client, number)
    assert now["steps"][1]["result"] == "118,000" and now["chat"] == before["chat"]
    assert [m["id"] for m in now["messages"]] == [m["id"] for m in before["messages"]]
    assert len(fake.sent) == 3 and now["nudge_at"] == before["nudge_at"]
    do(client, "tasks.hand", id=number, to="me")
    do(client, "tasks.hand", id=number, to="posty")
    wait(idle, "it to rest again")
    assert len(fake.sent) == 3 and task(client, number)["waiting"] == 1


def test_taking_it_over_in_the_middle_stops_the_run_and_ticking_the_task_too(
    client: TestClient, script: Posty, fake: FakeMail, budget: dict[str, Any]
) -> None:
    number = budget["id"]
    script.gate = threading.Event()
    do(client, "tasks.start", id=number)
    wait(lambda: script.runs, "the run to begin")
    do(client, "tasks.hand", id=number, to="me")
    script.gate.set()
    wait(idle, "it to stop")
    # The step it was writing is finished; the next model call never comes.
    assert len(script.runs) == 1 and task(client, number)["done_by"] == "me"
    script.gate = None
    do(client, "tasks.hand", id=number, to="posty")
    wait(idle, "it to go on")
    do(client, "todos.done", kind="task", id=number)
    wait(idle, "it to end")
    wait(lambda: not waking(number), "its wake-ups to go")
    do(client, "todos.done", kind="task", id=number, done=False)
    wait(lambda: waking(number), "them to come back")


def test_removing_it_stops_it_and_undo_brings_all_of_it_back(
    client: TestClient, script: Posty, fake: FakeMail, budget: dict[str, Any]
) -> None:
    number = budget["id"]
    start(client, number)
    before = task(client, number)
    do(client, "tasks.remove", id=number)
    wait(idle, "it to stop")
    wait(lambda: not waking(number), "its wake-ups to go")
    do(client, "tasks.restore", id=number)
    wait(idle, "it to be back")
    after = task(client, number)
    assert {k: v for k, v in after.items() if k != "updated"} == {
        k: v for k, v in before.items() if k != "updated"
    }
    do(client, "tasks.restore", code=404, id=number)


def test_steps_the_person_does_arent_done_again_and_changes_are_taken_in(
    client: TestClient, script: Posty, fake: FakeMail, budget: dict[str, Any]
) -> None:
    number = budget["id"]
    start(client, number)
    steps = task(client, number)["steps"]
    do(client, "tasks.step", task=number, id=steps[0]["id"], done=True, result="240,500")
    wait(lambda: "[x] Ravi's number" in script.runs[-1].brief and idle(), "it to look")
    now = task(client, number)
    # Ravi's message isn't needed any more.
    ready = {m["to_name"] for m in now["messages"] if m["state"] == "ready"}
    assert ready == {"Ana Silva", "Kim Lee"}
    do(client, "tasks.step", task=number, id=steps[2]["id"], remove=True)
    do(client, "tasks.step", task=number, text="Check the total")
    wait(idle, "it to look again")
    assert [s["text"] for s in task(client, number)["steps"]] == [
        "Ravi's number", "Ana's number", "Check the total",
    ]  # fmt: skip
    assert task(client, number)["ready"] == 1
    assert [p["name"] for p in task(client, number)["people"]] == ["Ravi Kumar", "Ana Silva"]


def test_a_question_that_was_answered_before_it_went_out_doesnt_hold_the_task(
    client: TestClient, script: Posty, fake: FakeMail
) -> None:
    """All three numbers were in, but a message nobody needed any more still waited for Send, so
    the task never ended (benchmark, 2026-12-26)."""
    connect(client, fake)
    know(client, fake, RAVI, ANA)

    def again(run: Run) -> list[Any]:
        if "NUMBER" not in run.asked and not run.called:
            body = "Can you share your number?"
            return [script.call("send_mail", to=["ana@example.com"], subject="Re: Lunch", body=body)]  # fmt: skip
        return script.collect(run)

    title = "Numbers from Ravi and Ana"
    script.plays[title] = again
    first = [{"person": n, "subject": "Number", "text": "Your number, please?"} for n in ("Ravi", "Ana")]  # fmt: skip
    found = set_up(client, script, {
        "title": title, "done_when": "One table has both", "messages": first,
        "people": [{"name": "Ravi"}, {"name": "Ana"}],
        "steps": [{"text": "Ravi's number", "person": "Ravi"}, {"text": "Ana's number", "person": "Ana"}],
    })  # fmt: skip
    number = found["id"]
    start(client, number)
    answer(fake, ANA, "Lunch at one?")
    wait(lambda: task(client, number)["ready"] == 1 and idle(), "its question to be ready")
    answer(fake, RAVI, "NUMBER Ravi 10")
    wait(lambda: states(client, number)[0] == "done" and idle(), "Ravi's number")
    # Ravi's answer says nothing about Ana's question, so that one still waits.
    assert task(client, number)["ready"] == 1
    answer(fake, ANA, "NUMBER Ana 20")
    wait(lambda: task(client, number)["status"] == "done" and idle(), "it to finish")
    assert task(client, number)["ready"] == 0 and len(fake.sent) == 2


def test_swapping_someone_changes_the_task_not_only_the_plan(
    client: TestClient, script: Posty, fake: FakeMail, budget: dict[str, Any]
) -> None:
    """Posty wrote the new name over the old one's step in its plan. The task went on waiting for
    the one who was let off (benchmark, 2026-12-26)."""
    number = budget["id"]
    start(client, number)
    send_ready(client, number)
    assert task(client, number)["waiting"] == 3
    know(client, fake, "Neha Rao <neha@example.com>")
    told: list[str] = []

    def swap(run: Run) -> list[Any]:
        if "instead" not in run.asked:
            return script.collect(run)
        assert "propose_task" in {tool.name for tool in run.request.tools}
        if not run.called:
            texts = [text.replace("Kim", "Neha") for text, _ in run.steps]
            return [script.call("update_plan", steps=[{"text": t, "state": "pending"} for t in texts])]  # fmt: skip
        if run.called == ["update_plan"]:
            told.append(run.answers[-1])
            return [script.call(
                "propose_task", title=BUDGET["title"], todo=f"task:{number}", remove=["Kim Lee"],
                # Named again with a room beside the address, Ravi is still who the task has.
                people=[{"name": "Ravi Kumar", "address": "ravi@example.com", "room": 7}, {"name": "Neha"}],
                steps=[{"text": "Neha's number", "person": "Neha"}],
            )]  # fmt: skip
        return [TextChunk("Neha is asked instead.")]

    script.plays[BUDGET["title"]] = swap
    start_turn(client, task(client, number)["chat"], "Skip Kim. Ask Neha instead.")
    wait(lambda: bool(told) and idle(), "the change")
    assert "Not saved" in told[0] and 'remove ["Kim Lee"]' in told[0]
    now = task(client, number)
    # Kim was written to, so stays in the record, but owes nothing and is never reminded.
    assert {p["name"] for p in now["people"]} == {"Ravi Kumar", "Ana Silva", "Kim Lee", "Neha Rao"}
    assert now["waiting"] == 2
    from nexusai.modules.agent import module, task_runs
    from nexusai.modules.planner import work

    ctx = module.current().ctx
    quiet = task_runs.quiet(ctx.bus.db, work.get(ctx, number))
    assert [person.name for person in quiet] == ["Ravi Kumar", "Ana Silva"]
    assert "taken out of the task" in task_runs.brief(ctx, work.get(ctx, number))
    assert [step["text"] for step in now["steps"]][-1] == "Neha's number"
    assert not any("Kim" in step["text"] for step in now["steps"])


def test_a_change_sent_with_start_is_saved_and_nobody_let_off_is_written_to(
    client: TestClient, script: Posty, fake: FakeMail, budget: dict[str, Any]
) -> None:
    """The change was dropped, and Posty said it was in (benchmark, 2026-12-26)."""
    number = budget["id"]
    know(client, fake, "Neha Rao <neha@example.com>")
    chat = budget["set_up_in"]

    def swap(**given: Any) -> Any:
        return script.call(
            "propose_task", title=BUDGET["title"], todo=f"task:{number}", start=True, **given
        )

    first = [{"person": n, "subject": "Budget", "text": f"{n}, your number?"} for n in ("Ravi", "Neha")]  # fmt: skip
    said = say_all(
        client, script, chat, "Take Neha instead of Ana and Kim, and start",
        [swap(
            people=[{"name": "Ravi"}, {"name": "Neha"}], messages=first,
            steps=[{"text": f"{n}'s number", "person": n} for n in ("Ravi", "Neha")],
        )],
        [TextChunk("Changed.")],
    )  # fmt: skip
    # What Neha gets is new to the person, so it's still theirs to start.
    assert "It hasn't started" in said and "Steps now: Ravi's number; Neha's number." in said
    now = task(client, number)
    assert [p["name"] for p in now["people"]] == ["Ravi Kumar", "Neha Rao"]
    assert not now["started"] and not sent_to(fake)
    said = say_all(client, script, chat, "Yes, start", [swap(notes="In euros")], [TextChunk("Started.")])  # fmt: skip
    assert "Started." in said and "In euros" in task(client, number)["notes"]
    wait(lambda: len(sent_to(fake)) == 2 and idle(), "both to be written to")
    assert sorted(sent_to(fake)) == ["neha@example.com", "ravi@example.com"]
    # The same while it's going on. Ravi has his message, so isn't sent it again.
    said = say_all(
        client, script, chat, "Ask Ana, not Neha",
        [swap(
            people=[{"name": "Ravi"}, {"name": "Ana"}], remove=["Neha Rao"],
            messages=[first[0], {"person": "Ana", "subject": "Budget", "text": "Your number?"}],
            steps=[{"text": f"{n}'s number", "person": n} for n in ("Ravi", "Ana")],
        )],
        [TextChunk("Ana is in.")],
    )  # fmt: skip
    assert "Steps now: Ravi's number; Ana's number." in said and "1 messages ready" in said
    assert "neha@example.com" not in said.rpartition("People: ")[2]
    wait(idle, "it to come to rest")
    assert [s["text"] for s in task(client, number)["steps"]] == ["Ravi's number", "Ana's number"]


def test_a_step_cant_wait_for_someones_answer_and_the_persons_yes(
    client: TestClient, script: Posty, fake: FakeMail, budget: dict[str, Any]
) -> None:
    steps = [{"text": "Ravi's number", "person": "Ravi", "waits_for": {"on": "you"}}]
    call = script.call("propose_task", title=BUDGET["title"], todo=f"task:{budget['id']}", steps=steps)  # fmt: skip
    said = say_all(client, script, budget["set_up_in"], "Only Ravi", [call], [TextChunk("Ok.")])
    assert "can't also wait for the person's yes" in said
    assert len(task(client, budget["id"])["steps"]) == 3


def test_adding_someone_while_it_runs_keeps_the_rest(
    client: TestClient, script: Posty, fake: FakeMail, budget: dict[str, Any]
) -> None:
    number = budget["id"]
    start(client, number)
    know(client, fake, "Neha Rao <neha@example.com>")
    say_all(
        client, script, budget["set_up_in"], "Add Neha too, and make it Friday the 6th",
        [script.call("propose_task", title=BUDGET["title"], todo=f"task:{number}", due="2031-06-06",
                     people=[{"name": "Neha"}], steps=[{"text": "Neha's number", "person": "Neha"}])],
        [TextChunk("Neha is in.")],
    )  # fmt: skip
    wait(lambda: task(client, number)["ready"] == 4 and idle(), "Neha to be written to")
    now = task(client, number)
    assert [p["name"] for p in now["people"]] == ["Ravi Kumar", "Ana Silva", "Kim Lee", "Neha Rao"]
    assert len(now["steps"]) == 4 and now["due"] == "2031-06-06"


def test_one_that_stops_with_a_step_open_asks_for_the_person_once(
    client: TestClient, script: Posty
) -> None:
    script.plays["Sort the desk"] = lambda _: [TextChunk("Hm.")]
    found = set_up(client, script, {
        "title": "Sort the desk", "done_when": "It's sorted", "steps": [{"text": "Sort it"}],
    })  # fmt: skip
    wait(lambda: task(client, found["id"])["needs"] and idle(), "it to give up")
    runs = len(script.runs)
    assert runs == 3 and task(client, found["id"])["stage"] == "waiting_you"
    told = [n["title"] for n in ask(client, "notifications.list")["items"]]
    assert told.count("Sort the desk: needs you") == 1
    # Told to go on, it does.
    do(client, "tasks.hand", id=found["id"], to="posty")
    wait(lambda: len(script.runs) > runs, "it to go on")


def test_one_that_broke_before_its_report_isnt_called_done(
    client: TestClient, script: Posty
) -> None:
    """A real run ticked "Write the report", then failed before writing it, and was called done
    with nothing to show (2026-12-26). What its steps found was cut at 300 characters, so the next
    run couldn't write it from them either (2026-12-27)."""
    found = "Dots listens on the device. " * 50 + "[Source](https://example.com/dots)"

    def breaks(run: Run) -> list[Any]:
        if "update_plan" not in run.called:
            return [script.call("update_plan", steps=[{"text": t, "state": "done", "note": found} for t, _ in run.steps])]  # fmt: skip
        return [ValueError("broken")]

    script.plays["Four topics"] = breaks
    number = set_up(client, script, {
        "title": "Four topics", "done_when": "One report", "steps": [{"text": "Write the report"}],
    })["id"]  # fmt: skip
    wait(lambda: task(client, number)["needs"] and idle(), "it to fail")
    now = task(client, number)
    assert (now["status"], now["stage"]) == ("in_progress", "waiting_you") and not now["result"]
    assert now["steps"][0]["result"] == found
    # Told to go on, it writes it, and that's what it's done with.
    asked: list[str] = []

    def writes(run: Run) -> list[Any]:
        asked.append(run.brief)
        return [TextChunk("The report: all four.")]

    script.plays["Four topics"] = writes
    do(client, "tasks.hand", id=number, to="posty")
    wait(lambda: task(client, number)["status"] == "done" and idle(), "the report")
    assert task(client, number)["result"] == "The report: all four."
    assert found in asked[0]
    # Today's list says the same as the task: a run that failed on the way needs nobody now.
    everywhere = ask(client, "wakeups.list")["wakeups"]
    assert not [one for one in everywhere if one["task"] == number]
    [mark] = [m for m in ask(client, "routines.day")["marks"] if m["task"] == number]
    assert mark["state"] == "done"


def test_a_step_that_asks_someone_names_them(
    client: TestClient, script: Posty, fake: FakeMail
) -> None:
    connect(client, fake)
    know(client, fake, RAVI, ANA)
    session = new_session(client)

    def tried(**given: Any) -> str:
        call = script.call("propose_task", title="Numbers", done_when="All are here", **given)
        say_all(client, script, session, "Get the numbers from Ravi and Ana", [call], [TextChunk("Hm.")])  # fmt: skip
        return next(m.text for m in reversed(script.chats[-1].messages) if m.role == "tool")

    his = {"text": "Seine Zahl", "needs": "answer", "person": "Ravi"}
    assert "isn't in people" in tried(steps=[his])
    assert "to someone" in tried(steps=[{"text": "His number", "needs": "answer"}])
    people = [{"name": "Ravi"}, {"name": "Ana"}]
    both = tried(steps=[{**his, "person": "Ravi, Ana"}], people=people)
    assert "a step of their own" in both
    # Named and in no step, nothing would be asked of her.
    assert "no step writes to Ana" in tried(steps=[his], people=people)
    assert "Say what in waits_for" in tried(steps=[{"text": "The mail", "needs": "arrival"}])
    assert not db().fetch_all("SELECT 1 FROM tasks")
    # Agents aren't people to write to. Someone who's only told something is, and owes no answer.
    steps = [{"text": "The thread", "needs": "answer", "person": "Mail agent"}, his,
             {"text": "Send Ana the total", "needs": "tell", "person": "Ana"}]  # fmt: skip
    assert "Saved" in tried(steps=steps, people=people)
    [made] = ask(client, "tasks.list")["tasks"]
    assert [step["person"] is not None for step in made["steps"]] == [False, True, False]
    assert len(made["people"]) == 2


@pytest.mark.parametrize("text", ["Schau, ob die Liste stimmt", "Dana का जवाब", "The total"])
def test_a_step_for_the_persons_yes_waits_for_it_whatever_its_called(
    client: TestClient, script: Posty, text: str
) -> None:
    found = set_up(client, script, {
        "title": "The list", "done_when": "They said yes",
        "steps": [{"text": "Make it"}, {"text": text, "needs": "ok"}],
    })  # fmt: skip
    assert [step["waits_text"] for step in found["steps"]] == ["", "Your OK"]


def test_a_name_in_any_script_is_found_among_the_people(
    client: TestClient, script: Posty, fake: FakeMail
) -> None:
    connect(client, fake)
    know(client, fake, "Meera <meera@example.com>")
    script.replies = []
    call = script.call(
        "propose_task", title="तारीख", done_when="तारीख मिली", people=[{"name": "मीरा", "address": "meera@example.com"}],
        steps=[{"text": "मीरा की तारीख", "needs": "answer", "person": "मीरा"}],
    )  # fmt: skip
    say_all(
        client,
        script,
        new_session(client),
        "मीरा (meera@example.com) से तारीख पूछो",
        [call],
        [TextChunk("ठीक है")],
    )
    [made] = ask(client, "tasks.list")["tasks"]
    assert made["steps"][0]["person"] is not None


def test_two_of_one_name_dont_matter_when_nobody_writes_to_them(
    client: TestClient, script: Posty, fake: FakeMail
) -> None:
    """It asked which of two, though it only waited for their mail."""
    connect(client, fake)
    know(client, fake, "Kim Lee <kim.lee@example.com>", "Kim Park <kim.park@example.com>")
    found = set_up(client, script, {
        "title": "Kim's scan", "done_when": "It's read", "people": [{"name": "Kim"}],
        "steps": [{"text": "The scan", "person": "Kim", "needs": "arrival", "waits_for": {"on": "mail", "words": "the scan"}}],
    })  # fmt: skip
    assert found["steps"][0]["waits_text"] == "Mail from Kim with the scan"
    assert not found["people"] and found["started"]


def test_a_model_error_keeps_the_answer_for_the_next_run(
    client: TestClient, script: Posty, fake: FakeMail, budget: dict[str, Any]
) -> None:
    number = budget["id"]
    start(client, number)
    send_ready(client, number)
    script.plays[BUDGET["title"]] = lambda _: [ValueError("broken")]
    answer(fake, RAVI, "NUMBER Ravi 240,500")
    wait(lambda: task(client, number)["needs"] and idle(), "it to fail")
    # It waits for the person then, rather than failing again and again.
    time.sleep(0.5)
    assert sum("NUMBER Ravi" in run.asked for run in script.runs) == 1
    script.plays[BUDGET["title"]] = script.collect
    do(client, "tasks.hand", id=number, to="posty")
    wait(lambda: states(client, number)[0] == "done", "Ravi's number")
    wait(idle, "it to rest")


# Restarts and updates


def test_it_goes_on_after_a_restart(app_config: Config, script: Posty, fake: FakeMail) -> None:
    script.plays[BUDGET["title"]] = script.collect
    with TestClient(create_app(app_config), base_url="http://127.0.0.1:4100") as client:
        connect(client, fake)
        know(client, fake, RAVI, ANA, KIM)
        number = set_up(client, script, BUDGET)["id"]
        start(client, number)
    with TestClient(create_app(app_config), base_url="http://127.0.0.1:4100") as client:
        wait(lambda: ask(client, "mail.status")["state"] == "live", "mail to connect")
        # What was ready still is, and going on doesn't write it again.
        assert task(client, number)["ready"] == 3 and not fake.sent
        send_ready(client, number)
        assert len(fake.sent) == 3
    answer(fake, RAVI, "NUMBER Ravi 240,500")
    with TestClient(create_app(app_config), base_url="http://127.0.0.1:4100") as client:
        answered(client, number, 1)
        assert states(client, number) == ["done", "pending", "pending"] and len(fake.sent) == 3


def test_a_deleted_chat_leaves_the_task_and_it_goes_on_in_a_new_one(
    client: TestClient, script: Posty, fake: FakeMail, budget: dict[str, Any]
) -> None:
    number = budget["id"]
    start(client, number)
    old = task(client, number)["chat"]
    send_ready(client, number)
    do(client, "session.delete", id=old)
    answer(fake, RAVI, "NUMBER Ravi 240,500")
    answered(client, number, 1)
    now = task(client, number)
    assert now["chat"] not in {None, old} and now["steps"][0]["state"] == "done"


def test_every_task_from_before_reads_the_same_after_the_update(
    app_config: Config, script: Posty
) -> None:
    """A Home from before tasks held steps: the same lists, line by line, all the person's own."""
    lists = ("tasks.list", "reminders.list", "todos.pins", "wakeups.list")

    def read(client: TestClient) -> dict[str, Any]:
        return {name: ask(client, name) for name in lists}

    with TestClient(create_app(app_config), base_url="http://127.0.0.1:4100") as client:
        for title, given in {
            "Plain": {},
            "Dated": {"due": "2031-01-02", "notes": "With notes"},
            "Suggested": {"proposed": True},
            "Rings": {"due": "2031-01-02", "time": "09:30", "repeat": "week", "early_minutes": 15},
            "Finished": {},
            "Going on": {},
        }.items():
            made = do(client, "todos.save", title=title, **given)
            if title == "Finished":
                do(client, "todos.done", kind="task", id=made["id"])
            if title == "Going on":
                do(client, "tasks.save", id=made["id"], title=title, status="in_progress")
        do(client, "todos.pin", person="Ravi Kumar")
        before = read(client)
        before_session_lines()
        with db().transaction() as tx:
            # Back to how the database was.
            for migration in ("task_parts_001", "task_start_001", "agent_task_wakeups_001"):
                assert tx.execute("DELETE FROM migrations WHERE id = ?", (migration,)).rowcount == 1
            for table in (
                "task_people", "task_steps", "task_files", "task_messages", "task_answers",
                "removed_tasks",
            ):  # fmt: skip
                tx.execute(f"DROP TABLE {table}")
            for index in ("tasks_chat", "tasks_set_up_in", "routines_task"):
                tx.execute(f"DROP INDEX {index}")
            for column in (
                "done_by", "done_when", "sending", "chat", "set_up_in", "started", "nudge_at",
                "result", "needs", "start_at",
            ):  # fmt: skip
                tx.execute(f"ALTER TABLE tasks DROP COLUMN {column}")
            tx.execute("ALTER TABLE routines DROP COLUMN task")
    with TestClient(create_app(app_config), base_url="http://127.0.0.1:4100") as client:
        assert read(client) == before
        found = ask(client, "tasks.list")["tasks"]
        assert {t["done_by"] for t in found} == {"me"} and not any(t["steps"] for t in found)
        # And one of them can be handed over from here.
        plain = next(t for t in found if t["title"] == "Plain")
        do(client, "tasks.hand", code=409, id=plain["id"], to="posty")


REFUND = "Refund from Ravi"
REFUND_STEPS = ["Ask Ravi for the refund status", "Chase Ravi for an escalation", "Check the refund came"]  # fmt: skip


@pytest.fixture
def refund(client: TestClient, script: Posty, fake: FakeMail) -> dict[str, Any]:
    """Ravi is asked, answers, and is asked for the next thing before the first step is ticked."""
    connect(client, fake)
    know(client, fake, RAVI)
    mode(client, "auto")

    def chase(run: Run) -> list[Any]:
        plan = [
            {"text": text, "state": state}
            for text, state in zip(REFUND_STEPS, ("done", "in_progress", "pending"), strict=True)
        ]
        if "REPLY" in run.asked:
            turn: list[Any] = [
                script.call("send_mail", to=["ravi@example.com"], subject="Escalation details", body="Who can I escalate to?"),
                script.call("update_plan", steps=plan),
            ]  # fmt: skip
        else:
            turn = [script.call("send_mail", to=["ravi@example.com"], subject="Refund status", body="Where is it?")]  # fmt: skip
        return [turn[len(run.called)]] if len(run.called) < len(turn) else [TextChunk("Waiting.")]

    script.plays[REFUND] = chase
    steps = [
        {"text": REFUND_STEPS[0], "person": "Ravi"},
        {"text": REFUND_STEPS[1], "person": "Ravi"},
        {"text": REFUND_STEPS[2]},
    ]
    found = set_up(
        client, script,
        {"title": REFUND, "done_when": "The refund came", "people": [{"name": "Ravi"}], "steps": steps},
    )  # fmt: skip
    start(client, found["id"])
    wait(lambda: len(fake.sent) == 1 and idle(), "the first mail")
    return task(client, found["id"])


def test_a_reply_ticks_its_step_and_the_next_question_goes_in_the_same_conversation(
    client: TestClient, script: Posty, fake: FakeMail, refund: dict[str, Any]
) -> None:
    number = refund["id"]
    first = message_id(fake, "ravi@example.com")
    answer(fake, RAVI, "REPLY it takes 45 days", subject="Re: Refund status", in_reply_to=first)
    wait(lambda: len(fake.sent) == 2 and idle(), "the second mail")

    # A reply in the same conversation, though Posty gave no conversation and a new subject.
    sent = message_from_bytes(fake.sent[1]["raw"])
    assert sent["In-Reply-To"] and first in f"{sent['References']} {sent['In-Reply-To']}"
    assert sent["Subject"] == "Re: Refund status"

    # What Ravi gave is done, and the new question waits in the next step.
    now = task(client, number)
    assert [s["state"] for s in now["steps"]] == ["done", "in_progress", "pending"]
    assert [m["step"] for m in now["messages"]] == [s["id"] for s in now["steps"][:2]]
    assert now["waiting"] == 1 and now["stage"] == "waiting_others"

    # Its chat says what set each run off.
    said = [
        row["text"]
        for row in db().fetch_all(
            "SELECT text FROM agent_turns WHERE session = ? ORDER BY id", (now["chat"],)
        )
    ]
    assert said == ["Start on the task", "Ravi Kumar replied"]


def test_opening_a_matter_again_brings_back_the_task_that_closed_it(
    client: TestClient, script: Posty, fake: FakeMail, refund: dict[str, Any]
) -> None:
    number, parent = refund["id"], refund["set_up_in"]
    with db().transaction() as tx:
        matter = tx.execute(
            "INSERT INTO matters (account, title, created, updated) SELECT account, 'Refund', '2026', '2026'"
            " FROM threads LIMIT 1"
        ).lastrowid
        tx.execute("UPDATE tasks SET matter = ? WHERE id = ?", (matter, number))

    def lines() -> list[str]:
        return [line["kind"] for line in ask(client, "session.lines", id=parent)["lines"]]

    do(client, "tasks.save", id=number, title=REFUND, notes="", status="done", proposed=False)
    wait(idle, "it to close")
    assert task(client, number)["status"] == "done" and lines() == ["started", "finished"]

    do(client, "matters.reopen", id=matter)
    wait(idle, "it to open again")
    assert task(client, number)["status"] != "done" and lines() == ["started"]
    # The mail it sent belongs with it, not in a matter of its own.
    from nexusai.modules.agent import matters
    from nexusai.modules.agent import module as agent

    [found] = wait(
        lambda: db().fetch_all(
            "SELECT x.thread_id FROM task_messages m JOIN messages x ON x.message_id = m.sent_ref WHERE m.task = ?",
            (number,),
        ),
        "the sent copy",
    )
    thread = found["thread_id"]
    wait(idle, "the sent copy to be looked at")
    with db().transaction() as tx:
        tx.execute("UPDATE threads SET status = 'waiting_on_others' WHERE id = ?", (thread,))
        # The task was given its matter by hand above, after the mail had gone: when the sent copy
        # was looked at before that, it has a matter of its own by now.
        tx.execute("DELETE FROM matter_threads WHERE thread = ?", (thread,))

    assert matters.link(agent.current().ctx, thread) == matter


def test_someone_a_task_is_only_about_gets_no_message(
    client: TestClient, script: Posty, fake: FakeMail
) -> None:
    connect(client, fake)
    session = new_session(client)
    call = script.call(
        "propose_task", title="Review", done_when="Reviewed",
        steps=[{"text": "Review it with Priya"}], people=[{"name": "Priya"}],
    )  # fmt: skip
    say_all(client, script, session, "Create a task, review with Priya", [call], [TextChunk("Ok.")])  # fmt: skip
    [made] = ask(client, "tasks.list")["tasks"]
    assert not made["people"] and not made["messages"]


def test_work_handed_over_is_waited_for_not_carried_on(
    client: TestClient, script: Posty, fake: FakeMail
) -> None:
    connect(client, fake)
    session = new_session(client)
    script.plays["Page"] = lambda run: [TextChunk("Noted.")]
    made = set_up(client, script, {
        "title": "Page", "done_when": "It's designed", "steps": [{"text": "Design the page"}],
    }, session=session)  # fmt: skip
    ctx = module.current().ctx
    wait(idle, "the card")
    with db().transaction() as tx:
        tx.execute(
            "UPDATE tasks SET chat = ?, started = '2030', needs = '' WHERE id = ?",
            (session, made["id"]),
        )
        tx.execute(
            "INSERT INTO team_tasks (objective, expected_output, done_criteria, assigner,"
            " assigner_session, owner, state, budget_tokens, created, updated)"
            " VALUES ('Design', 'x', 'x', 'session', ?, 'mail', 'working', 0, '2030', '2030')",
            (session,),
        )
    before = len(db().fetch_all("SELECT 1 FROM routines WHERE task = ?", (made["id"],)))
    task_runs.sync(ctx, module.current())
    now = task(client, made["id"])
    assert now["handed"] == "Mail agent" and now["stage"] == "waiting_others", now["needs"]
    assert len(db().fetch_all("SELECT 1 FROM routines WHERE task = ?", (made["id"],))) == before
    with db().transaction() as tx:
        tx.execute("UPDATE team_tasks SET state = 'failed'")
    task_runs.sync(ctx, module.current())
    wait(lambda: not task(client, made["id"])["handed"] and idle(), "it to go on")


def test_a_follow_up_to_a_finished_task_carries_on_in_it(
    client: TestClient, script: Posty, fake: FakeMail
) -> None:
    connect(client, fake)
    session = new_session(client)
    made = set_up(client, script, {
        "title": "Page", "done_when": "It's designed", "steps": [{"text": "Design the page"}],
    }, session=session)  # fmt: skip
    with db().transaction() as tx:
        tx.execute("UPDATE tasks SET status = 'done', started = '2030' WHERE id = ?", (made["id"],))
    script.plays["Page"] = lambda run: [TextChunk("On it.")]
    call = script.call(
        "propose_task", title="Page", todo=f"task:{made['id']}", done_when="Dark too",
        steps=[{"text": "Add a dark version"}],
    )  # fmt: skip
    say_all(client, script, session, "Now a dark version too", [call], [TextChunk("Added.")])
    now = task(client, made["id"])
    assert now["status"] != "done" and len(ask(client, "tasks.list")["tasks"]) == 1
    assert [s["text"] for s in now["steps"]][-1] == "Add a dark version"
