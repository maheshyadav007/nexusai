# ruff: noqa: F811
"""Setting a task up is held by the app: a model that answers instead still ends with the card."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from fake_mail import FakeMail
from nexusai.modules.agent import channel, gateway, providers, task_hold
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


class Forgets(Posty):
    """Says what the check asks for, and never sets a task up unless it has no other tool."""

    def __init__(self) -> None:
        super().__init__()
        self.verdict = "TASK"
        self.checked: list[str] = []
        self.forced: list[ModelRequest] = []
        self.words = "I couldn't find his number."

    def stream(self, request: ModelRequest) -> Any:
        if "Reply with one word" in request.instructions:
            self.checked.append(request.messages[-1].text)
            yield TextChunk(self.verdict)
        elif [tool.name for tool in request.tools] == ["propose_task"]:
            self.forced.append(request)
            yield self.call("propose_task", **TASK)
        elif self.replies:
            yield from self.replies.pop(0)
        else:
            self.chats.append(request)
            yield TextChunk("Here it is." if self.forced else self.words)


@pytest.fixture
def script(monkeypatch: pytest.MonkeyPatch) -> Forgets:
    posty = Forgets()
    monkeypatch.setattr(gateway, "resolve_provider", lambda _: (posty, "script-model"))
    monkeypatch.setattr(task_hold, "CHECKS", True)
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
    assert len(script.forced) == 1 and script.forced[0].must == "propose_task"
    assert not fake.sent


def test_a_yes_is_read_with_what_posty_offered(client: TestClient, script: Forgets) -> None:
    script.verdict, script.words = "NOW", "Shall I ask Ravi for it and keep at it?"
    session = new_session(client)
    say(client, session, "do we have ravis number")
    assert not tasks(client) and not script.forced
    say(client, session, "yes")
    asked = script.checked[-1]
    assert "Shall I ask Ravi" in asked and asked.endswith("Now, the person: yes")


@pytest.mark.parametrize("verdict", ["NOW", "MINE", "CHAT", "", "It could be a TASK"])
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

    monkeypatch.setattr(task_hold, "_ask", broken)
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
