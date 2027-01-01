# ruff: noqa: F811
"""What a run must not end without is held by the app: the work the person wants set up, and what they
told. A model that only answers still ends with it. Scripted model, no word of the message matters."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from fake_mail import FakeMail
from nexusai.modules.agent import channel, citations, finish, gateway, night_shift, providers
from nexusai.modules.agent.providers import ModelRequest, TextChunk
from nexusai.modules.models.chatgpt import ChatGptError
from task_worlds import RAVI, Posty, db, idle, know
from test_agent_sessions import new_session, start_turn
from test_agent_work import app_config, client, connect, fake, wait  # noqa: F401 - fixtures
from test_delete_chat import ask, do

TASK = {
    "title": "Ravi's number", "done_when": "His number is here",
    "people": [{"name": "Ravi"}], "steps": [{"text": "Ravi's number", "person": "Ravi"}],
}  # fmt: skip


def said(verdict: str) -> str:
    """The three lines for a kind and whether something was told. Anything else goes as it is."""
    kind, _, news = verdict.partition(" ")
    if kind not in finish.KINDS or news not in ("NEWS", "NONE"):
        return verdict
    asks = "NONE" if kind == "CHAT" else "what they want done"
    return f"ASKS: {asks}\nKIND: {kind}\nTELLS: {'Something else is so now.' if news == 'NEWS' else 'NONE'}"


class Forgets(Posty):
    """Says what the check asks for, and never sets a task up unless it has no other tool."""

    def __init__(self) -> None:
        super().__init__()
        self.verdict = "TASK NONE"
        self.checked: list[str] = []
        self.forced: list[ModelRequest] = []
        self.words = "I couldn't find his number."
        # What it calls a tool with, when that's the only one it has.
        self.gives: dict[str, dict[str, Any]] = {}

    def stream(self, request: ModelRequest) -> Any:
        if "Reply with three lines" in request.instructions:
            self.checked.append(request.messages[-1].text)
            yield TextChunk(said(self.verdict))
        elif 1 <= len(request.tools) <= 2:
            self.forced.append(request)
            names = [tool.name for tool in request.tools]
            name = next((name for name in names if name in self.gives), names[0])
            yield self.call(name, **self.gives.get(name, TASK))
        elif self.replies:
            yield from self.replies.pop(0)
        else:
            self.chats.append(request)
            yield TextChunk("Here it is." if self.forced else self.words)


@pytest.fixture
def script(monkeypatch: pytest.MonkeyPatch) -> Forgets:
    posty = Forgets()
    monkeypatch.setattr(gateway, "resolve_provider", lambda _: (posty, "script-model"))
    monkeypatch.setattr(finish, "CHECKS", True)
    return posty


def say(client: TestClient, session: str, text: str) -> None:
    start_turn(client, session, text)
    wait(lambda: db().fetch_all("SELECT 1 FROM agent_turns WHERE session = ? AND closed = 1 AND text = ?", (session, text)) and idle(), "the answer")  # fmt: skip


def tasks(client: TestClient) -> list[dict[str, Any]]:
    return list(ask(client, "tasks.list")["tasks"])


def test_a_model_that_only_answers_still_sets_the_task_up(
    client: TestClient, script: Forgets, fake: FakeMail
) -> None:
    connect(client, fake)
    know(client, fake, RAVI)
    say(client, new_session(client), "get the number from ravi")
    [made] = tasks(client)
    assert made["proposed"] and made["people"][0]["address"] == "ravi@example.com"
    # It may only set the task up, or make a reminder when that's all they asked for.
    assert len(script.forced) == 1
    assert {tool.name for tool in script.forced[0].tools} == {"propose_task", "create_reminders"}
    assert not fake.sent


def test_a_yes_is_read_with_what_posty_offered(client: TestClient, script: Forgets) -> None:
    script.verdict, script.words = "NOW NONE", "Shall I ask Ravi for it and keep at it?"
    session = new_session(client)
    say(client, session, "do we have ravis number")
    assert not tasks(client) and not script.forced
    say(client, session, "yes")
    asked = script.checked[-1]
    assert "Shall I ask Ravi" in asked and asked.endswith("Now, the person: yes")


@pytest.mark.parametrize(
    "verdict", ["NOW NONE", "MINE NONE", "TASK", "", "It could be a TASK", "KIND: work"]
)
def test_anything_else_is_only_answered(client: TestClient, script: Forgets, verdict: str) -> None:
    script.verdict = verdict
    say(client, new_session(client), "what's the total?")
    assert not tasks(client) and not script.forced and len(script.chats) == 1


def test_writing_to_people_one_by_one_is_held_back_for_the_task(
    client: TestClient, script: Forgets, fake: FakeMail
) -> None:
    connect(client, fake)
    know(client, fake, RAVI)
    mail = {"to": ["ravi@example.com"], "subject": "Your number", "body": "Please send it."}
    script.replies = [[script.call("send_mail", **mail)]]
    session = new_session(client)
    say(client, session, "get the number from ravi")
    assert len(tasks(client)) == 1 and not fake.sent
    assert not ask(client, "tasks.prepared", session=session)["messages"]


def test_a_question_before_looking_waits_for_the_card(
    client: TestClient, script: Forgets, fake: FakeMail
) -> None:
    connect(client, fake)
    know(client, fake, RAVI)
    script.replies = [[script.call("ask_user", question="What is Ravi's address?")]]
    say(client, new_session(client), "get the number from ravi")
    assert len(tasks(client)) == 1
    assert not db().fetch_all("SELECT 1 FROM channel_messages WHERE kind = 'ask'")


def test_the_card_follows_the_answer_to_a_question(
    client: TestClient, script: Forgets, fake: FakeMail
) -> None:
    connect(client, fake)
    know(client, fake, RAVI)
    asking = [script.call("ask_user", question="By when?") for _ in range(2)]
    script.replies = [[asking[0]], [asking[1]]]
    session = new_session(client)
    start_turn(client, session, "get the number from ravi")
    wait(lambda: channel.open_ask(db(), session), "the question")
    assert not tasks(client)
    do(client, "session.answer", id=session, answer="No date")
    wait(lambda: tasks(client) and idle(), "the card")
    assert len(tasks(client)) == 1 and len(script.checked) == 1


def test_do_it_for_me_sets_up_that_to_do_without_asking_the_model(
    client: TestClient, script: Forgets, fake: FakeMail
) -> None:
    connect(client, fake)
    know(client, fake, RAVI)
    do(client, "tasks.save", title="Get Ravi's number")
    number = tasks(client)[0]["id"]
    ref = f"task:{number}"
    session = do(client, "session.create", context=[ref], hand_over=ref)["id"]
    say(client, session, "Please do this task for me.")
    [task] = tasks(client)
    assert task["id"] == number and len(task["steps"]) == 1 and not script.checked


def test_a_check_that_fails_leaves_the_reply_alone(
    client: TestClient, script: Forgets, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_: Any) -> bool:
        raise providers.ModelUnavailable("down")

    monkeypatch.setattr(finish, "_ask", broken)
    say(client, new_session(client), "get the number from ravi")
    assert not tasks(client) and len(script.chats) == 1


def test_a_server_that_refuses_a_chosen_tool_is_asked_without(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    bodies: list[dict[str, Any]] = []

    def events(_: Any, body: dict[str, Any]) -> Any:
        bodies.append(body)
        if "tool_choice" in body:
            raise ChatGptError("Unsupported parameter: tool_choice")
        yield {"type": "response.output_text.delta", "delta": "Hi"}

    monkeypatch.setattr(providers.models, "chatgpt_events", events)
    request = ModelRequest("m", "Hi", [], must="propose_task")
    chunks = list(providers.ChatGptProvider(None).stream(request))  # type: ignore[arg-type]
    assert [c.text for c in chunks] == ["Hi"] and len(bodies) == 2  # type: ignore[union-attr]
    assert bodies[0]["tool_choice"] == {"type": "function", "name": "propose_task"}


def test_what_other_agents_already_did_isnt_set_up_as_a_task_too(
    client: TestClient, script: Forgets
) -> None:
    """Both searches were back and told, and then the app asked for a task that did them again
    (GPT-6 Luna, 2026-12-27)."""
    script.replies = [
        [script.call("team_assign", to="@mail", objective="Which mails have a deadline")]
    ]
    say(client, new_session(client), "ask the mail agent which mails have a deadline")
    assert db().fetch_all("SELECT 1 FROM team_tasks")
    assert not tasks(client) and not script.forced


def test_work_given_to_itself_is_set_up_as_a_task(
    client: TestClient, script: Forgets, fake: FakeMail
) -> None:
    """Posty gave the job to itself, and the person never saw a task (GPT-6 Luna, 2026-12-27)."""
    connect(client, fake)
    know(client, fake, RAVI)
    given = script.call(
        "team_assign", to="@posty", objective="Get Ravi's number", expected_output="It",
        done_criteria="It's here", long_running=True,
    )  # fmt: skip
    script.replies = [[given]]
    say(client, new_session(client), "get the number from ravi")
    assert len(tasks(client)) == 1 and not db().fetch_all("SELECT 1 FROM team_tasks")


def turn(client: TestClient, session: str) -> list[dict[str, Any]]:
    """What the chat shows of the last answer."""
    messages = client.post("/api/queries/session.get", json={"id": session}).json()["messages"]
    return [part for part in messages[-1]["parts"] if part["type"].startswith(("text", "tool"))]


def memories(client: TestClient) -> list[str]:
    return [r["text"] for r in client.post("/api/queries/memory.list", json={}).json()["rows"]]


ROUTINE = {"to": "@routines", "objective": "Each morning, the trains that are late"}
WAKE = {"title": "Luck", "purpose": "Say good luck", "minutes": 60, "person_asked": True}


def test_what_repeats_is_given_to_the_routines_agent(client: TestClient, script: Forgets) -> None:
    script.verdict, script.gives = "ROUTINE NONE", {"team_assign": ROUTINE}
    say(client, new_session(client), "jeden Morgen die verspäteten Züge")
    [given] = db().fetch_all("SELECT owner FROM team_tasks")
    assert given["owner"] == "routines" and not tasks(client)


def test_a_routine_isnt_set_up_as_a_task_or_done_once(
    client: TestClient, script: Forgets, fake: FakeMail
) -> None:
    connect(client, fake)
    script.verdict, script.gives = "ROUTINE NONE", {"team_assign": ROUTINE}
    script.replies = [[script.call("propose_task", **TASK)]]
    say(client, new_session(client), "हर सुबह देर से चलने वाली ट्रेनें बताओ")
    assert not tasks(client)
    assert len(db().fetch_all("SELECT 1 FROM team_tasks")) == 1


def test_a_repeating_reminder_read_as_a_routine_is_still_a_reminder(
    client: TestClient, script: Forgets
) -> None:
    script.verdict = "ROUTINE NONE"
    pill = {"title": "Tomar la pastilla", "when": "2031-01-05T21:00", "repeat": "daily"}
    script.gives = {"create_reminders": {"reminders": [pill]}}
    say(client, new_session(client), "recuérdame cada noche tomar la pastilla")
    assert [request.must for request in script.forced] == ["required"]
    assert not db().fetch_all("SELECT 1 FROM team_tasks") and not tasks(client)
    assert len(db().fetch_all("SELECT 1 FROM reminders")) == 1


@pytest.mark.parametrize(
    ("answer", "kind", "news"),
    [
        ("ASKS: ask Olga who can\nKIND: TASK\nTELLS: NONE", "TASK", False),
        ("**ASKS:** call me\n**KIND:** LATER.\n**TELLS:** Olga leads the lab.", "LATER", True),
        # What's asked for, said again, is no news.
        ("ASKS: ask Olga for the seats\nKIND: TASK\nTELLS: Ask Olga for the seats.", "TASK", False),
        # Only told, so nothing is set up whatever it's called.
        ("ASKS: NONE\nKIND: ROUTINE\nTELLS: They want amounts in euros.", "CHAT", True),
        ("ASKS: NONE\nKIND: CHAT\nTELLS: none.", "CHAT", False),
        # Not sure what they ask, but sure of the kind.
        ("KIND: TASK", "TASK", False),
        ("TASK NEWS", "NOW", False),
    ],
)  # fmt: skip
def test_what_they_ask_and_what_they_told_are_read_apart(
    answer: str, kind: str, news: bool
) -> None:
    assert finish.read(answer) == finish.Wants(kind, news)


def test_one_short_thing_for_later_is_a_wake_up(client: TestClient, script: Forgets) -> None:
    script.verdict, script.gives = "LATER NONE", {"wake_me": WAKE}
    session = new_session(client)
    say(client, session, "in an hour wish me luck")
    assert [w["purpose"] for w in ask(client, "wakeups.list", session=session)["wakeups"]] == [
        "Say good luck"
    ]
    assert not tasks(client)


@pytest.mark.parametrize(
    ("said", "note"),
    [
        ("our printer moved to floor 3", "The printer is on floor 3"),
        ("Das Lager leitet jetzt Frau Weber", "Frau Weber leitet das Lager"),
        ("अब मेरी मैनेजर मीरा हैं", "मीरा उनकी मैनेजर हैं"),
    ],
)
def test_what_they_told_is_saved_though_the_model_only_answers(
    client: TestClient, script: Forgets, said: str, note: str
) -> None:
    script.verdict, script.words = "CHAT NEWS", "Good to know."
    script.gives = {"write_memory": {"text": note, "kind": "fact", "evidence": [said]}}
    session = new_session(client)
    say(client, session, said)
    assert memories(client) == [note]
    # The answer stands as it was written, with the note under it, and nothing is said twice.
    assert [part["type"] for part in turn(client, session)] == ["text", "tool-write_memory"]
    assert len(script.forced) == 1 and len(script.chats) == 1


def test_nothing_is_saved_when_it_wont_matter_another_day(
    client: TestClient, script: Forgets
) -> None:
    script.verdict = "CHAT NEWS"
    script.gives = {"write_memory": {"text": "", "kind": "fact"}}
    session = new_session(client)
    say(client, session, "I'm on the train")
    assert memories(client) == [] and len(script.forced) == 1
    assert ask(client, "session.get", id=session)["session"]["status"] == "done"


def test_it_only_goes_back_once(client: TestClient, script: Forgets) -> None:
    """A model that answers in words again is left with that."""
    script.verdict = "CHAT NEWS"
    script.replies = [[TextChunk("Noted.")]]
    script.gives = {"write_memory": {"text": "x" * 5000, "kind": "fact"}}
    say(client, new_session(client), "short drafts please")
    assert len(script.forced) == 1 and memories(client) == []


def test_what_was_saved_already_isnt_asked_for(client: TestClient, script: Forgets) -> None:
    script.verdict, said = "NOW NEWS", "our printer moved to floor 3"
    script.replies = [
        [
            script.call(
                "write_memory", text="The printer is on floor 3", kind="fact", evidence=[said]
            )
        ]
    ]
    say(client, new_session(client), said)
    assert len(memories(client)) == 1 and not script.forced


def test_a_task_and_what_they_told_are_both_kept(
    client: TestClient, script: Forgets, fake: FakeMail
) -> None:
    connect(client, fake)
    know(client, fake, RAVI)
    script.verdict, said = "TASK NEWS", "ravi leads the lab now, get his number"
    note = {"text": "Ravi leads the lab", "kind": "fact", "evidence": ["ravi leads the lab now"]}
    script.gives = {"write_memory": note}
    say(client, new_session(client), said)
    assert len(tasks(client)) == 1 and memories(client) == ["Ravi leads the lab"]


def test_a_reminder_read_as_a_task_is_still_a_reminder(client: TestClient, script: Forgets) -> None:
    remind = {"reminders": [{"title": "Call Ravi", "when": "2030-01-04T09:00"}]}
    script.replies = [[script.call("create_reminders", **remind)], [TextChunk("I'll remind you.")]]
    say(client, new_session(client), "remind me at 9 on friday to call ravi")
    assert [r["title"] for r in ask(client, "reminders.list")["reminders"]] == ["Call Ravi"]
    assert not tasks(client) and not script.forced


def test_the_apps_own_notes_are_never_kept_as_theirs() -> None:
    copied = "When the user tells me something new that will matter another day, keep it in memory."
    assert finish.echoes(copied)
    assert not finish.echoes("Their printer is on floor 3 now.")
    assert not finish.echoes("They want mail from Ravi kept in the Work folder every week.")


def test_a_room_marker_with_a_message_number_is_named_too() -> None:
    assert citations.ROOM.sub("Team", "[room 1 #1] and [room:1#2]") == "Team and Team"


@pytest.mark.parametrize(
    "text, is_key",
    [
        ("project-falcon-phase-2-rollout", False),
        ("the_q3_review_of_phase_2_plans", False),
        ("sk-proj-a8Kd93mLqP0zXv7Bn2Rt", True),
        ("550e8400-e29b-41d4-a716-446655440000", True),
        ("AKIAIOSFODNN7EXAMPLE1", True),
    ],
)
def test_a_hyphenated_name_isnt_taken_for_a_key(text: str, is_key: bool) -> None:
    assert bool(night_shift.KEY_LIKE.search(text)) == is_key
