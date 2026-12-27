# ruff: noqa: F811
"""What a chat shows of the sessions its agent started (session_lines.py), whatever happens to
them. Scripted models."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from nexusai.api.app import create_app
from nexusai.kernel.config import Config
from nexusai.modules.agent import citations, gateway, team
from nexusai.modules.agent import module as agent
from nexusai.modules.agent.providers import ModelRequest, ModelUnavailable, TextChunk, ToolCall
from task_worlds import Posty, Run, before_session_lines, db, idle, say_all, set_up, task
from test_agent_chats import GIVEN, RESULTS, Company, give, hire, quiet, settled, started
from test_agent_sessions import new_session, start_turn
from test_agent_work import app_config, client, wait  # noqa: F401 - fixtures
from test_delete_chat import ask, do
from test_team import TeamScript, chat, lead, mail, post, task_row


@pytest.fixture
def company(monkeypatch: pytest.MonkeyPatch) -> Company:
    fake = Company()
    monkeypatch.setattr(gateway, "resolve_provider", lambda _: (fake, "script-model"))
    return fake


@pytest.fixture
def script(monkeypatch: pytest.MonkeyPatch) -> Posty:
    posty = Posty()
    monkeypatch.setattr(gateway, "resolve_provider", lambda _: (posty, "script-model"))
    return posty


def shown(client: TestClient, session: str) -> list[dict[str, Any]]:
    return list(ask(client, "session.lines", id=session)["lines"])


def kinds(client: TestClient, session: str) -> list[str]:
    return [line["kind"] for line in shown(client, session)]


def turns(session: str) -> list[int]:
    found = db().fetch_all(
        "SELECT id FROM agent_turns WHERE session = ? AND chosen = 1 ORDER BY id", (session,)
    )
    return [row["id"] for row in found]


ASSIGN = ToolCall("a", "team_assign", {"to": "@mail", "objective": "File the PLM mail"})


def says(call: str, kind: str, text: str) -> ToolCall:
    return ToolCall(call, "team_message", {"task": 1, "kind": kind, "text": text})


def closes(call: str, action: str, outcome: str) -> ToolCall:
    return ToolCall(call, "team_close", {"task": 1, "action": action, "outcome": outcome})


# Work given to other agents


def test_each_reply_stands_before_the_words_about_it(config: Config, company: Company) -> None:
    with started(config) as client:
        hire()
        session = post(client, "session.create")["id"]
        company.say(lead(), GIVEN[1:], [TextChunk("Both are on it.")])
        chat(client, session, "The letter and the contract")
        wait(lambda: settled(2), "both", 40)
        lines = shown(client, session)
        first, *woken = turns(session)
        starts = [line for line in lines if line["kind"] == "started"]
        # What it was asked goes with it, whatever its short title is.
        asked = [row["objective"] for row in db().fetch_all("SELECT objective FROM team_tasks")]
        assert sorted(line["text"] for line in starts) == sorted(asked)
        assert sorted((s["turn"], s["place"]) for s in starts) == [(first, "2"), (first, "3")]
        assert all(s["session"] and s["state"] == "verified" for s in starts)
        back = [line for line in lines if line["kind"] == "finished"]
        # One each, at the start of the run it began, whichever came first.
        assert sorted(b["turn"] for b in back) == woken and {b["place"] for b in back} == {"start"}
        assert {b["text"] for b in back} == {RESULTS["Drafter"], RESULTS["Reviewer"]}


def test_replies_inside_one_answer_share_its_place(config: Config, company: Company) -> None:
    with started(config, 20) as client:
        hire()
        session = post(client, "session.create")["id"]
        company.say(lead(), GIVEN[1:], [TextChunk("Both are fine.")])
        chat(client, session, "The letter and the contract")
        wait(quiet, "both", 40)
        back = [line for line in shown(client, session) if line["kind"] == "finished"]
        assert [(b["turn"], b["place"]) for b in back] == [(turns(session)[0], "3")] * 2
        # A helper's own helpers show in its chat, not here.
        company.say(
            lead(), [give("9", "@buying-vendor-lead", "Pick a vendor")], [TextChunk("Acme.")]
        )
        chat(client, session, "And the vendor")
        wait(quiet, "the vendor", 40)
        top = next(line for line in shown(client, session) if line["title"] == "Pick a vendor")
        assert [line["title"] for line in shown(client, session)].count("Compare prices") == 0
        inside = shown(client, top["session"])
        assert [line["kind"] for line in inside] == ["started", "started", "finished", "finished"]


def test_everything_the_giver_says_shows_in_its_chat(config: Config, company: Company) -> None:
    """However it's sent: carrying on with a note, or closing it for the last time."""
    with started(config) as client:
        session = post(client, "session.create")["id"]
        company.say(
            lead(),
            [ASSIGN], [TextChunk("On it.")],
            [closes("c", "reject", "Two are missing")],
            [ToolCall("n", "continue_work", {"task": 1, "note": "Look in Archive too"})], [TextChunk("Sent back.")],
            [closes("d", "reject", "Still missing")], [TextChunk("Not done.")],
        )  # fmt: skip
        company.say(
            mail(),
            [closes("r", "report", "Filed one.")],
            [closes("s", "report", "Filed one again.")],
        )  # fmt: skip
        chat(client, session, "Go")
        wait(lambda: task_row(1)["state"] == "rejected" and quiet(), "it to end", 40)
        lines = shown(client, session)
        assert [line["text"] for line in lines if line["kind"] == "told"] == [
            "Two are missing", "Look in Archive too", "Still missing",
        ]  # fmt: skip
        assert lines[-1]["kind"] == "told" and lines[-1]["turn"] == turns(session)[-1]


def test_a_question_its_answer_a_redo_and_a_failure(config: Config, company: Company) -> None:
    with started(config) as client:
        session = post(client, "session.create")["id"]
        company.say(
            lead(),
            [ASSIGN], [TextChunk("On it.")],
            [says("b", "answer", "Yes, all of it")], [TextChunk("Told it.")],
            [closes("c", "reject", "Two are missing")], [TextChunk("Sent back.")],
        )  # fmt: skip
        company.say(
            mail(),
            [says("q", "ask", "Include Cc'd mail?")],
            [closes("r", "report", "Filed one.")],
            [TextChunk("I can't find them.")],
        )  # fmt: skip
        chat(client, session, "Go")
        wait(lambda: task_row(1)["state"] == "blocked" and quiet(), "it to end", 40)
        lines = shown(client, session)
        assert [line["kind"] for line in lines] == [
            "started", "asked", "told", "finished", "told", "failed",
        ]  # fmt: skip
        assert [line["text"] for line in lines[1:5]] == [
            "Include Cc'd mail?", "Yes, all of it", "Filed one.", "Two are missing",
        ]  # fmt: skip
        assert lines[1]["answered"] and "without reporting" in lines[5]["text"]
        assert lines[2]["place"] == "b" and lines[0]["state"] == "blocked"
        # Retried, the same line is at work again, and what comes back next is one more.
        company.say(mail(), [closes("r2", "report", "Filed three.")])
        post(client, "team.retry", {"id": 1})
        wait(lambda: task_row(1)["state"] == "verified" and quiet(), "the retry", 40)
        assert kinds(client, session)[5:] == ["failed", "finished"]


def test_news_waits_for_a_chat_that_is_busy_and_is_shown_once(
    config: Config, company: Company, monkeypatch: pytest.MonkeyPatch
) -> None:
    stream, down = company.stream, list[int]()

    def dropped(request: ModelRequest) -> Any:
        # The model goes away just as the giver would be told.
        if "reported task" in request.messages[-1].text and not down:
            down.append(1)
            raise ModelUnavailable("The model server is down.")
        yield from stream(request)

    monkeypatch.setattr(company, "stream", dropped)
    with started(config) as client:
        hire()
        session = post(client, "session.create")["id"]
        company.say(lead(), [GIVEN[1]], [TextChunk("On it.")])
        chat(client, session, "The letter")
        wait(lambda: down and settled(1), "it to be told in the end", 40)
        lines = shown(client, session)
        assert [line["kind"] for line in lines] == ["started", "finished"]
        assert lines[1]["turn"] == turns(session)[-1]


def test_trying_an_answer_again_keeps_what_it_answers(config: Config, company: Company) -> None:
    with started(config) as client:
        hire()
        session = post(client, "session.create")["id"]
        company.say(lead(), [GIVEN[1]], [TextChunk("On it.")])
        chat(client, session, "The letter")
        wait(lambda: settled(1), "the letter", 40)
        with client.stream(
            "POST", "/api/sessions/chat", json={"id": session, "text": "again", "retry": True}
        ) as r:
            assert r.status_code == 200, r.read()
            list(r.iter_lines())
        back = shown(client, session)[-1]
        assert (back["kind"], back["turn"], back["place"]) == (
            "finished",
            turns(session)[-1],
            "start",
        )


def test_a_deleted_chat_takes_its_lines(config: Config, company: Company) -> None:
    with started(config) as client:
        hire()
        session = post(client, "session.create")["id"]
        company.say(lead(), [GIVEN[1]], [TextChunk("On it.")], [TextChunk("Here.")])
        chat(client, session, "The letter")
        wait(lambda: quiet() and len(shown(client, session)) == 2, "the letter", 40)
        do(client, "session.delete", id=session)
        assert not db().fetch_all("SELECT 1 FROM session_lines WHERE chat = ?", (session,))


# Posty's own tasks


SPEND: dict[str, Any] = {
    "title": "December spend",
    "done_when": "The total is right",
    "steps": [{"text": "Add it up"}, {"text": "Confirm it", "waits_for": {"on": "you"}}, {"text": "File it"}],
}  # fmt: skip


def plays(script: Posty) -> Any:
    def play(run: Run) -> list[Any]:
        if "update_plan" not in run.called:
            okayed = any(text == "Confirm it" and done for text, done in run.steps)
            ticked = {"Add it up", "Confirm it"} | ({"File it"} if okayed else set())
            return [script.call("update_plan", steps=[
                {"text": t, "state": "done" if t in ticked else "pending"} for t, _ in run.steps
            ])]  # fmt: skip
        if "call save_checkpoint" in run.answers[-1]:
            return [script.call("save_checkpoint", summary="Filed 42")]
        return [TextChunk("The total is 42. Is that right?")]

    return play


def begun(client: TestClient, script: Posty) -> tuple[str, int]:
    script.plays["December spend"] = plays(script)
    session = new_session(client)
    number = set_up(client, script, SPEND, session=session)["id"]
    wait(lambda: task(client, number)["needs"] and idle(), "it to ask")
    return session, number


def test_a_task_asks_and_ends_in_the_chat_it_came_from(client: TestClient, script: Posty) -> None:
    session, number = begun(client, script)
    first, asked = shown(client, session)
    assert (first["kind"], asked["kind"]) == ("started", "asked") and not asked["answered"]
    assert asked["text"] == "The total is 42. Is that right?" and asked["session"]
    # The person writes here meanwhile, and answers later, twice.
    say_all(client, script, session, "By the way, hello", [TextChunk("Hello.")])
    assert shown(client, session)[1]["turn"] == turns(session)[0]
    step = task(client, number)["steps"][1]["id"]
    do(client, "tasks.step", task=number, id=step, done=True)
    client.post("/api/commands/tasks.step", json={"task": number, "id": step, "done": True})
    wait(lambda: task(client, number)["status"] == "done" and idle(), "it to finish")
    lines = shown(client, session)
    # What it asked is still there after it was answered.
    assert [(line["kind"], line["text"]) for line in lines] == [
        ("started", ""), ("asked", "The total is 42. Is that right?"), ("finished", "Filed 42"),
    ]  # fmt: skip
    assert lines[1]["answered"] and lines[2]["turn"] == turns(session)[-1]
    # In its own chat there's nothing to come back.
    assert shown(client, lines[0]["session"]) == []


def test_a_task_that_breaks_says_why_and_goes_on(client: TestClient, script: Posty) -> None:
    broken = [ModelUnavailable("The model said no.")]
    play = plays(script)
    script.plays["December spend"] = lambda run: [broken.pop()] if broken else play(run)
    session = new_session(client)
    number = set_up(client, script, SPEND, session=session)["id"]
    wait(lambda: task(client, number)["needs"] and idle(), "it to break or ask")
    if kinds(client, session)[-1] == "failed":
        assert not shown(client, session)[-1]["answered"]
        do(client, "tasks.hand", id=number, to="posty")
    wait(lambda: kinds(client, session)[-1] == "asked" and idle(), "it to go on")
    assert all(line["answered"] for line in shown(client, session) if line["kind"] == "failed")
    # Removed, its lines stay, and undo gives them their task again.
    do(client, "tasks.remove", id=number)
    assert kinds(client, session)[0] == "started"


def test_an_older_home_shows_the_same_after_the_update(app_config: Config, script: Posty) -> None:
    """Chats from before the record: the same lines, filled in from what was kept."""
    with TestClient(create_app(app_config), base_url="http://127.0.0.1:4100") as client:
        session, number = begun(client, script)
        waits = new_session(client)
        script.plays["Second"] = plays(script)
        second = set_up(client, script, {**SPEND, "title": "Second"}, session=waits)["id"]
        wait(lambda: task(client, second)["needs"] and idle(), "it to ask")
        do(client, "tasks.step", task=number, id=task(client, number)["steps"][1]["id"], done=True)
        wait(lambda: task(client, number)["status"] == "done" and idle(), "it to finish")
        before, before_second = shown(client, session), shown(client, waits)
        before_session_lines()
    with TestClient(create_app(app_config), base_url="http://127.0.0.1:4100") as client:
        after = shown(client, session)
        keep = ("kind", "title", "session", "turn", "answered")
        assert [[line[k] for k in keep] for line in after] == [
            [line[k] for k in keep] for line in before
        ]
        assert after[-1]["text"] == "Filed 42"
        assert [line["text"] for line in shown(client, waits)] == [
            line["text"] for line in before_second
        ]


def test_an_older_agents_work_is_filled_in(config: Config, company: Company) -> None:
    with started(config) as client:
        hire()
        woken = post(client, "session.create")["id"]
        company.say(lead(), [GIVEN[1]], [TextChunk("On it.")])
        chat(client, woken, "The letter")
        wait(lambda: settled(1), "the letter", 40)
        before = shown(client, woken)
        before_session_lines()
    with started(config) as client:
        assert [{**line, "id": 0, "time": ""} for line in shown(client, woken)] == [
            {**line, "id": 0, "time": ""} for line in before
        ]


def test_files_a_session_made_hang_under_it(client: TestClient, script: Posty) -> None:
    session = new_session(client)
    say_all(
        client, script, session, "Write a page",
        [script.call("write_file", path="page.md", content="# Page")], [TextChunk("Done.")],
    )  # fmt: skip
    [made] = ask(client, "sessions.files")["files"]
    assert (made["session"], made["name"]) == (session, "page.md")
    # Writing in it again makes no second one, and one that's gone isn't listed.
    say_all(
        client, script, session, "Change it",
        [script.call("write_file", path="page.md", content="# New")], [TextChunk("Done.")],
    )  # fmt: skip
    assert len(ask(client, "sessions.files")["files"]) == 1
    (agent.current().ctx.config.home / made["path"]).unlink()
    assert ask(client, "sessions.files")["files"] == []


def test_what_comes_back_says_where_the_work_given_with_it_is(
    config: Config, company: Company
) -> None:
    """So one answer about several can link each and say which are done."""
    with started(config) as client:
        hire()
        session = post(client, "session.create")["id"]
        company.say(lead(), GIVEN, [TextChunk("They're on it.")])
        chat(client, session, "Get the vendor chosen")
        wait(lambda: settled(5), "everything to finish", 40)
        told = "\n".join(company.told(lead()))
        for title in ("Pick a vendor", "Draft the letter", "Review the contract"):
            own = db().fetch_all(
                "SELECT owner_session FROM team_tasks WHERE objective = ?", (title,)
            )
            assert f"[{title}](/agent/sessions/{own[0]['owner_session']})" in told
        assert "Done: [" in told
        # One piece on its own has no list.
        alone = post(client, "session.create")["id"]
        before = len(company.told(lead()))
        company.say(lead(), GIVEN[1:2], [TextChunk("On it.")])
        chat(client, alone, "Write it")
        wait(lambda: task_row(6)["state"] in {"reported", "verified"} or None, "the letter", 40)
        assert "Given together" not in "\n".join(company.told(lead())[before:])


def test_stopped_work_lets_go_of_the_chat_that_waits_for_it(
    config: Config, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Posty waited for minutes for work the person had stopped (2026-12-27)."""
    company = TeamScript()
    monkeypatch.setattr(gateway, "resolve_provider", lambda _: (company, "script-model"))
    with started(config, 60) as client:
        session = post(client, "session.create")["id"]
        company.say(lead(), [ASSIGN], [TextChunk("It was stopped.")])
        company.say(
            mail(),
            [ToolCall("l", "list_mail_folders", {})],
            [ToolCall("l2", "list_mail_folders", {})],
            [TextChunk("ok")],
        )
        waiting, go_on = company.hold(mail(), 2)
        start_turn(client, session, "File it")
        assert waiting.wait(15)
        post(client, "team.cancel", {"id": 1})
        # Before the helper's own step has ended.
        wait(
            lambda: any("was stopped before it" in t for t in company.told(lead())) or None,
            "the wait to end",
            10,
        )
        go_on.set()
        assert kinds(client, session)[0] == "started"


def test_a_question_with_choices_comes_back_with_them(client: TestClient, script: Posty) -> None:
    """GPT-6 Luna left the question itself empty and filled in only the list: the task went on
    saying it was working, and nothing came back (2026-12-27)."""
    which = {
        "question": "Which Dots do you mean? " + "There are two. " * 30 + "Say which.",
        "options": ["The app", "The game"],
    }

    def play(run: Run) -> list[Any]:
        if "ask_user" not in run.called:
            return [script.call("ask_user", question="", questions=[which])]
        return [script.call("save_checkpoint", summary=run.answers[-1])]

    script.plays["December spend"] = play
    session = new_session(client)
    script.replies = [[script.call("propose_task", **SPEND)], [TextChunk("On it.")]]
    start_turn(client, session, "Add up December")
    asked = wait(
        lambda: next((x for x in shown(client, session) if x["kind"] == "asked"), None), "it to ask"
    )
    number = asked["ref"]
    assert task(client, number)["needs"]
    assert (asked["kind"], asked["text"]) == ("asked", which["question"])
    assert asked["question"] and asked["waiting"] and not asked["answered"]
    message = ask(client, "channel.list")["messages"][0]
    assert message["id"] == asked["question"]
    assert message["questions"][0]["options"] == which["options"]
    do(client, "session.answer", id=asked["session"], answer="The app")
    wait(lambda: not task(client, number)["needs"] or None, "it to go on")
    answered = next(line for line in shown(client, session) if line["question"])
    assert (answered["answered"], answered["answer"]) == (True, "The app")


def test_a_result_links_what_it_cites_and_calls_a_room_by_its_name(
    client: TestClient, script: Posty
) -> None:
    """A task's result said "[mail:979]" and "[room 10]" to the person (2026-12-27)."""
    with db().transaction() as tx:
        room = tx.execute(
            "INSERT INTO chat_rooms (source, source_room_id, name, kind, created)"
            " VALUES ('x', 'x', 'Release', 'group', '2026-01-01')"
        ).lastrowid
        note = tx.execute(
            "INSERT INTO reminders (title, due_at, repeat, source)"
            " VALUES ('Send it', '2026-12-28T09:00', 'none', 'person')"
        ).lastrowid

    def play(run: Run) -> list[Any]:
        chat = db().fetch_all("SELECT chat FROM tasks WHERE title = 'December spend'")[0]["chat"]
        citations.note(db(), chat, "reminder", str(note))
        said = f"Sent [reminder:{note}], asked [room {room}], unread [mail:999]."
        if "update_plan" not in run.called:
            steps = [{"text": text, "state": "done"} for text, _ in run.steps]
            return [script.call("update_plan", steps=steps)]
        return [script.call("save_checkpoint", summary=said)]

    script.plays["December spend"] = play
    session = new_session(client)
    set_up(client, script, {**SPEND, "steps": SPEND["steps"][:1]}, session=session)
    wait(lambda: kinds(client, session)[-1] == "finished" and idle(), "it to finish")
    line = shown(client, session)[-1]
    assert line["text"].startswith("Sent [1](#cite-1), asked (Release), unread")
    assert "mail:" not in line["text"]
    assert [(one["n"], one["title"]) for one in line["sources"]] == [(1, "Send it")]


def test_an_agent_is_no_one_to_write_to(client: TestClient, script: Posty) -> None:
    """Posty asked the person for the Mail agent's email address (2026-12-27)."""
    script.plays["December spend"] = plays(script)
    given = {
        **SPEND,
        "people": [{"name": "Mail agent"}, {"name": "@posty"}],
        "steps": [{**SPEND["steps"][0], "person": "Mail agent"}, *SPEND["steps"][1:]],
    }
    made = set_up(client, script, given, session=new_session(client))
    assert made["people"] == [] and made["started"]


def test_work_is_called_by_its_title(config: Config, company: Company) -> None:
    with started(config) as client:
        session = post(client, "session.create")["id"]
        named = ToolCall("a", "team_assign", {**ASSIGN.arguments, "title": "Bills to file"})
        company.say(lead(), [named], [TextChunk("On it.")])
        company.say(mail(), [closes("r", "report", "Filed one.")])
        chat(client, session, "Go")
        wait(quiet, "it to end", 40)
        first = shown(client, session)[0]
        assert first["title"] == "Bills to file"
        chats = ask(client, "sessions.list")["sessions"]
        assert "Task 1: Bills to file" in [one["title"] for one in chats]


def test_a_task_taken_up_in_another_chat_comes_back_to_both(
    client: TestClient, script: Posty
) -> None:
    """Asked for again in a new chat, Posty went on with the first chat's task, and the new one
    showed no way to it and never heard how it ended (2026-12-27)."""
    first, number = begun(client, script)
    second = new_session(client)
    change = {"title": SPEND["title"], "todo": f"task:{number}", "steps": [{"text": "Add a chart"}]}
    for _ in range(2):
        say_all(
            client, script, second, "And a chart",
            [script.call("propose_task", **change)], [TextChunk("Added.")],
        )  # fmt: skip
    assert kinds(client, second).count("started") == 1 and kinds(client, first)[0] == "started"
    assert task(client, number)["set_up_in"] == second
    for step in task(client, number)["steps"]:
        if step["state"] != "done":
            client.post(
                "/api/commands/tasks.step", json={"task": number, "id": step["id"], "done": True}
            )
    wait(lambda: task(client, number)["status"] == "done" and idle(), "it to finish")
    for chat_of in (first, second):
        assert kinds(client, chat_of)[-1] == "finished"
        assert kinds(client, chat_of).count("finished") == 1


def test_work_says_it_waits_for_the_model(
    config: Config, company: Company, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The day's model limit was reached, and the work went on saying it was searching (2026-12-27)."""
    stream, away = company.stream, [True]

    def down(request: ModelRequest) -> Any:
        if away and f"Your name is {mail()} (@" in request.instructions:
            raise ModelUnavailable("Today's model limit is used up.")
        yield from stream(request)

    monkeypatch.setattr(company, "stream", down)
    with started(config) as client:
        session = post(client, "session.create")["id"]
        company.say(lead(), [ASSIGN], [TextChunk("On it.")])
        chat(client, session, "Go")
        why = wait(lambda: shown(client, session)[0]["held"], "it to wait", 40)
        assert why == "Today's model limit is used up."
        assert [line["kind"] for line in shown(client, session)] == ["started"]
        away.clear()
        company.say(mail(), [closes("r", "report", "Filed one.")])
        agent._triggers.model_changed()
        wait(lambda: kinds(client, session)[-1] == "finished", "it to go on", 40)
        assert not shown(client, session)[0]["held"]


def test_another_chats_work_isnt_taken_for_this_ones(config: Config, company: Company) -> None:
    """Posty saw the deadline search another chat had asked for, and left it out here (2026-12-27)."""
    with started(config) as client:
        first, second = (post(client, "session.create")["id"] for _ in range(2))
        company.say(lead(), [ASSIGN], [TextChunk("On it.")])
        company.say(mail(), [ToolCall("q", "team_message", {"task": 1, "kind": "ask", "text": "Which?"})])  # fmt: skip
        chat(client, first, "Go")
        wait(lambda: kinds(client, first)[-1] == "asked" or None, "the question", 40)
        there = team.inbox(db(), "session", second)
        assert "Waiting on you" not in there and "Other chats' work" in there
        assert team.live_block(db(), "session", second) == ""
        assert "Waiting on you" in team.live_block(db(), "session", first)


@pytest.mark.parametrize("then", ["adds a step", "says thanks", "takes it back"])
def test_a_task_waits_for_what_the_person_wrote_meanwhile(
    client: TestClient, script: Posty, then: str
) -> None:
    """A step asked for while it worked became a second task: the first had just ended (2026-12-27)."""
    usual, wrote = plays(script), list[str]()

    def play(run: Run) -> list[Any]:
        if "call save_checkpoint" in str(run.answers[-1:]) and not wrote:
            own = task(client, number)["chat"]
            wrote.append(do(client, "session.queue.add", session=own, text="And a chart")["items"][0]["id"])  # fmt: skip
        elif wrote and "And a chart" in run.asked:
            if then != "adds a step":
                return [TextChunk("All right.")]
            if "update_plan" not in run.called:
                steps = [
                    {"text": t, "state": "done"} for t in (*(t for t, _ in run.steps), "Chart")
                ]
                return [script.call("update_plan", steps=steps)]
            if "save_checkpoint" not in run.called:
                return [script.call("save_checkpoint", summary="Filed 42, with a chart")]
            return [TextChunk("Done.")]
        return usual(run)

    session, number = begun(client, script)
    script.plays["December spend"] = play
    if then == "takes it back":
        own = task(client, number)["chat"]
        real = agent._runtime._send_queued
        agent._runtime._send_queued = lambda s: None if s == own else real(s)  # type: ignore[union-attr,method-assign]
    step = task(client, number)["steps"][1]["id"]
    do(client, "tasks.step", task=number, id=step, done=True)
    if then == "takes it back":
        wait(lambda: wrote and idle() and task(client, number)["result"], "it to wait")
        assert task(client, number)["status"] == "in_progress"
        do(client, "session.queue.remove", id=wrote[0])
    wait(lambda: task(client, number)["status"] == "done" and idle(), "it to finish")
    assert kinds(client, session) == ["started", "asked", "finished"]
    added = then == "adds a step"
    assert shown(client, session)[-1]["text"] == ("Filed 42, with a chart" if added else "Filed 42")
    assert [s["text"] for s in task(client, number)["steps"]][3:] == (["Chart"] if added else [])
