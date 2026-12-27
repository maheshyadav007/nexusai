# ruff: noqa: F811
"""Whether what came is what was waited for: facts settle what they can, and one short question to
the model the rest, the same for wake-ups and tasks. Scripted model and fake servers only."""

import re
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from fake_mail import FakeMail, make_mail
from fake_messages import ANA, JIN
from nexusai.api.app import create_app
from nexusai.contracts.agent import WaitFor
from nexusai.kernel.config import Config
from nexusai.modules.agent import gateway, module, wait_checks
from nexusai.modules.agent.providers import ModelRequest, ModelUnavailable, TextChunk
from nexusai.modules.agent.wait_checks import Item, Waiting
from task_worlds import Posty, Run, db, idle, set_up, start, task
from test_agent_sessions import new_session
from test_agent_work import (  # noqa: F401 - fixtures
    Script,
    app_config,
    client,
    connect,
    fake,
    settle,
    thread_named,
    wait,
)
from test_delete_chat import do
from test_wakeup_waits import listed, room, say, set_wait, state, switch, woken  # noqa: F401

ASK = wait_checks.judge


class Judge(Posty):
    """Answers the question by `says`, which gets each thing that came and the waits, in words."""

    def __init__(self) -> None:
        super().__init__()
        self.asked: list[str] = []
        self.says: Callable[[str, list[str]], str] = lambda came, waiting: "none"
        self.away = False

    def stream(self, request: ModelRequest) -> Iterator[Any]:
        if "Waiting for:" not in request.messages[-1].text:
            yield from super().stream(request)
            return
        text = request.messages[-1].text
        if self.away:
            raise ModelUnavailable("Away.")
        self.asked.append(text)
        waiting, _, came = text.partition("\n\nCame:")
        lines = re.findall(r"^\d+\. (.*)$", waiting, re.M)
        things = re.split(r"^([A-J])\. ", came, flags=re.M)[1:]
        yield TextChunk(
            "\n".join(
                f"{letter}: {self.says(said, lines)}"
                for letter, said in zip(things[::2], things[1::2], strict=True)
            )
        )


@pytest.fixture
def script(monkeypatch: pytest.MonkeyPatch) -> Judge:
    judge = Judge()
    monkeypatch.setattr(gateway, "resolve_provider", lambda _: (judge, "script-model"))
    monkeypatch.setattr(wait_checks, "judge", ASK)
    return judge


def mail(sender: str, subject: str, body: str) -> bytes:
    return make_mail(subject=subject, sender=sender, body=body)


def quiet() -> None:
    settle()
    wait(idle, "everything to be looked at")


LIFT = "the result of the lift inspection"


@pytest.mark.parametrize(
    ("sender", "subject", "body"),
    [
        # Another sender than the one named, and none of the words.
        ("Dana Roy <dana@checks.example>", "Safety assessment", "Two of the findings are yours."),
        ("TÜV <info@tuev.example>", "Prüfbericht Aufzug", "Drei Mängel, bitte bis Mai beheben."),
        ("जाँच <lift@example.in>", "लिफ्ट की जाँच", "रिपोर्ट तैयार है।"),
    ],
)
def test_a_task_wakes_for_what_it_waits_for_however_its_worded(
    client: TestClient, script: Judge, fake: FakeMail, sender: str, subject: str, body: str
) -> None:
    connect(client, fake)
    title = "Tell what the inspection found"

    def play(run: Run) -> list[Any]:
        if "update_plan" in run.called:
            return [script.call("save_checkpoint", summary="Told")]
        if body in run.asked:
            steps = [{"text": text, "state": "done"} for text, _ in run.steps]
            return [script.call("update_plan", steps=steps)]
        return [TextChunk("Not yet.")]

    script.plays[title] = play
    script.says = lambda came, waiting: "1" if subject in came else "none"
    awaited = {"on": "mail", "sender": "Building office", "words": LIFT}
    found = set_up(client, script, {
        "title": title, "done_when": "It's told",
        "steps": [{"text": "The mail", "waits_for": awaited}, {"text": "Tell it"}],
    })  # fmt: skip
    start(client, found["id"])
    begun = len(script.runs)
    # Shares a word with the wait, and costs a question, not a run.
    fake.state.deliver(mail("Mia <mia@example.com>", "Lunch", "Take the lift to the new place."))
    thread_named(client, "Lunch")
    quiet()
    assert len(script.runs) == begun and len(script.asked) == 1
    assert LIFT in script.asked[0] and "Building office" in script.asked[0]
    fake.state.deliver(mail(sender, subject, body))
    wait(lambda: task(client, found["id"])["status"] == "done", "it to finish")
    assert len(script.asked) == 2


def test_facts_settle_it_with_no_question(
    client: TestClient, script: Judge, fake: FakeMail
) -> None:
    connect(client, fake)
    fake.state.deliver(mail("Ravi <ravi@example.com>", "Before", "Hello"))
    thread_named(client, "Before")
    session = new_session(client)
    set_wait(client, script, session, mail_from="ravi")
    fake.state.deliver(mail("Priya <priya@example.com>", "From Ravi's team", "Hello"))
    thread_named(client, "From Ravi's team")
    quiet()
    assert state(client, session) == "waiting"
    fake.state.deliver(mail("Ravi <ravi@example.com>", "Here", "Hello"))
    wait(lambda: state(client, session) == "done", "the wait to run")
    assert not script.asked


def test_a_room_message_is_asked_about_the_same_way(
    client: TestClient, script: Judge, room: int
) -> None:
    switch(client, room, "when_i_ask")
    session = new_session(client)
    set_wait(client, script, session, room=room, message_words="someone takes the night duty")
    script.says = lambda came, waiting: "1" if "übernehme" in came else "none"
    say(client, "m1", JIN, "The night train was late")
    quiet()
    assert state(client, session) == "waiting"
    say(client, "m2", ANA, "Ich übernehme das heute")
    wait(lambda: state(client, session) == "done", "the wait to run")
    assert len(woken(session)) == 1 and len(script.asked) == 2


def test_nothing_is_missed_while_the_model_is_away_or_the_app_is_closed(
    app_config: Config, script: Judge, fake: FakeMail
) -> None:
    script.says = lambda came, waiting: "1"
    with TestClient(create_app(app_config), base_url="http://127.0.0.1:4100") as client:
        connect(client, fake)
        session = new_session(client)
        set_wait(client, script, session, mail_words=LIFT)
        script.away = True
        fake.state.deliver(mail("Dana <dana@example.com>", "Report", "It passed"))
        thread_named(client, "Report")
        settle()
        wait(lambda: module.current().ctx and _open(), "it to be kept")
        assert state(client, session) == "waiting"
    script.away = False
    with TestClient(create_app(app_config), base_url="http://127.0.0.1:4100") as client:
        wait(lambda: state(client, session) == "done", "it to be asked about after a restart")
    assert len(script.asked) == 1


def _open() -> list[Any]:
    return list(db().fetch_all("SELECT * FROM wait_checks WHERE done = 0"))


def test_a_model_that_comes_back_is_asked_by_itself(
    client: TestClient, script: Judge, fake: FakeMail
) -> None:
    connect(client, fake)
    session = new_session(client)
    set_wait(client, script, session, mail_words=LIFT)
    script.says, script.away = lambda came, waiting: "1", True
    fake.state.deliver(mail("Dana <dana@example.com>", "Report", "It passed"))
    thread_named(client, "Report")
    settle()
    wait(_open, "it to be kept")
    script.away = False
    wait(lambda: state(client, session) == "done", "it to be asked about again")


def test_an_answer_that_cant_be_read_counts_as_a_yes_in_the_end(
    client: TestClient, script: Judge, fake: FakeMail
) -> None:
    connect(client, fake)
    session = new_session(client)
    set_wait(client, script, session, mail_words=LIFT)
    script.says = lambda came, waiting: "well, who knows"
    fake.state.deliver(mail("Dana <dana@example.com>", "Report", "It passed"))
    wait(lambda: state(client, session) == "done", "a look all the same")
    assert len(script.asked) == wait_checks.MOST_TRIES


def test_a_mail_is_asked_about_once_for_all_that_wait(
    client: TestClient, script: Judge, fake: FakeMail
) -> None:
    connect(client, fake)
    first, second = new_session(client), new_session(client)
    set_wait(client, script, first, mail_words=LIFT)
    set_wait(client, script, second, mail_words="the lease for the new office")
    script.says = lambda came, waiting: str(
        1 + next(place for place, one in enumerate(waiting) if "lease" in one)
    )
    fake.state.deliver(mail("Omar <omar@example.com>", "Contract", "The rent is 900."))
    wait(lambda: state(client, second) == "done", "the right one to run")
    quiet()
    assert state(client, first) == "waiting" and len(script.asked) == 1
    event = db().fetch_all("SELECT id FROM messages WHERE subject = 'Contract'")[0]["id"]
    assert db().fetch_all("SELECT done FROM wait_checks WHERE ref = ?", (str(event),))[0]["done"]


def test_the_words_of_hidden_mail_stay_out_of_the_question(
    client: TestClient, script: Judge, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(wait_checks.signals, "hidden_threads", lambda ctx, threads: {7})
    one = Waiting(WaitFor(on="mail", words=LIFT), "", "Tell it")
    items = [
        Item("mail", "1", "", thread=7, sender="Bank", title="Statement", text="SECRET"),
        Item("mail", "2", "", thread=8, sender="Dana", title="Report", text="OPEN"),
    ]
    ASK(module.current().ctx, [one], items)
    assert "Statement" in script.asked[0] and "OPEN" in script.asked[0]
    assert "SECRET" not in script.asked[0]


@pytest.mark.parametrize(
    ("wait_for", "item", "fit"),
    [
        ({"on": "file", "folder": "Leases"}, {"on": "file", "folders": ["Leases/2026"]}, True),
        ({"on": "file", "folder": "Leases"}, {"on": "file", "folders": ["Other"]}, False),
        ({"on": "file", "words": "the lease"}, {"on": "file", "title": "miete.pdf"}, None),
        ({"on": "mail", "sender": "ravi@a.example"}, {"address": "ravi@a.example"}, True),
        ({"on": "mail", "sender": "ravi@a.example"}, {"address": "x@a.example"}, False),
        ({"on": "mail", "sender": "a.example"}, {"address": "x@a.example"}, True),
        # "HR" isn't in "Chris", and nobody here is called HR, so it's asked about.
        ({"on": "mail", "sender": "HR"}, {"sender": "Chris", "address": "chris@a.example"}, None),
        ({"on": "mail", "sender": "Ravi"}, {"sender": "Ravi Kumar", "address": "rk@a.example"}, True),
        ({"on": "mail", "sender": "Ravi", "words": "it"}, {"sender": "Ravi Kumar"}, None),
        ({"on": "mail", "urgent": True}, {"sender": "Ravi"}, False),
        ({"on": "mail", "words": "it"}, {"on": "message"}, False),
    ],
)  # fmt: skip
def test_what_facts_can_tell(
    client: TestClient, wait_for: dict[str, Any], item: dict[str, Any], fit: bool | None
) -> None:
    given = {"on": "mail", "ref": "1", "at": "", **item}
    assert wait_checks.fits(module.current().ctx, WaitFor(**wait_for), Item(**given)) is fit


def test_a_step_that_waits_is_ticked_only_by_what_it_waits_for(
    client: TestClient, script: Judge, fake: FakeMail
) -> None:
    """Posty looked, found nothing, and ticked it with that as its note (2026-12-27)."""
    connect(client, fake)
    title, answers = "Tell what the inspection found", []

    def play(run: Run) -> list[Any]:
        if "update_plan" not in run.called:
            steps = [
                {"text": text, "state": "done", "note": "None found yet"} for text, _ in run.steps
            ]
            return [script.call("update_plan", steps=steps)]
        answers.append(run.answers[-1])
        if "call save_checkpoint" in run.answers[-1]:
            return [script.call("save_checkpoint", summary="Told")]
        return [TextChunk("Nothing yet.")]

    script.plays[title] = play
    script.says = lambda came, waiting: "1"
    found = set_up(client, script, {
        "title": title, "done_when": "It's told",
        "steps": [{"text": "The mail", "waits_for": {"on": "mail", "words": LIFT}}],
    })  # fmt: skip
    start(client, found["id"])
    assert "isn't done: it waits for Mail with" in answers[0]
    assert task(client, found["id"])["steps"][0]["state"] != "done"
    fake.state.deliver(mail("Dana <dana@example.com>", "Report", "It passed"))
    wait(lambda: task(client, found["id"])["status"] == "done", "it to finish")


@pytest.mark.parametrize("right", [True, False])
def test_what_was_here_already_ticks_it_only_when_its_the_one(
    client: TestClient, script: Judge, fake: FakeMail, right: bool
) -> None:
    connect(client, fake)
    fake.state.deliver(mail("Dana <dana@example.com>", "Report", "It passed"))
    thread = thread_named(client, "Report")["id"]
    title = "Tell what the inspection found"

    def play(run: Run) -> list[Any]:
        if "update_plan" in run.called:
            if "call save_checkpoint" in run.answers[-1]:
                return [script.call("save_checkpoint", summary="Told")]
            return [TextChunk("Nothing yet.")]
        steps = [{"text": t, "state": "done", "source": f"[mail:{thread}]"} for t, _ in run.steps]
        return [script.call("update_plan", steps=steps)]

    script.plays[title] = play
    script.says = lambda came, waiting: "1" if right else "none"
    found = set_up(client, script, {
        "title": title, "done_when": "It's told",
        "steps": [{"text": "The mail", "waits_for": {"on": "mail", "words": LIFT}}],
    })  # fmt: skip
    do(client, "tasks.start", id=found["id"])
    wait(lambda: script.runs and idle(), "its run")
    assert (task(client, found["id"])["status"] == "done") is right, [
        r.answers for r in script.runs
    ]
