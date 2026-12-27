# ruff: noqa: F811
"""Who may read mail hidden from the AI: only work the person asked for, and only until it ends."""

from typing import Any

import pytest

from nexusai.kernel.config import Config
from nexusai.modules.agent import module as agent
from nexusai.modules.agent import signals
from nexusai.modules.agent.providers import TextChunk, ToolCall
from task_worlds import Posty, Run, db, idle, set_up, task
from test_agent_chats import Company, give, quiet, script, started  # noqa: F401 - fixtures
from test_agent_work import app_config, wait  # noqa: F401 - fixtures
from test_delete_chat import do
from test_team import chat, mail, post

READ = ToolCall("r", "read_thread", {"thread_ids": [7]})
SECRET = "The offer is 42"


def kept_mail(category: str = "Automated") -> None:
    """One conversation in a folder hidden from the AI."""
    now = "2026-12-20T10:00:00+00:00"
    with db().transaction() as tx:
        tx.execute(
            "INSERT INTO threads (id, account, subject, subject_norm, last_date, category)"
            " VALUES (7, 'me', 'Offer', 'offer', ?, ?)",
            (now, category),
        )
        tx.execute(
            "INSERT INTO messages (account, folder, folder_role, uid, message_id, thread_id,"
            " subject, from_name, from_addr, to_json, cc_json, date, snippet, own_text, clean_text,"
            " text, read, flagged, signed) VALUES ('me', 'INBOX', 'inbox', 1, '<1@x>', 7, 'Offer',"
            " 'Ana', 'ana@example.com', '[]', '[]', ?, '', ?, ?, ?, 1, 0, 0)",
            (now, SECRET, SECRET, SECRET),
        )


def asked(session: str) -> bool:
    return signals.asked_by_person(agent.current().ctx, session)


def helper() -> str:
    return str(db().fetch_all("SELECT owner_session FROM team_tasks")[0]["owner_session"])


def heard(company: Company) -> str:
    return "\n".join(m.text for s, r in company.requests if s == mail() for m in r.messages)


def begun_by(origin: str) -> None:
    with db().transaction() as tx:
        tx.execute("UPDATE agent_turns SET origin = ? WHERE origin = 'person'", (origin,))


def test_an_agent_given_what_the_person_asked_for_reads_it_only_for_that(
    app_config: Config, script: Company
) -> None:
    with started(app_config) as client:
        kept_mail()
        session = post(client, "session.create")["id"]
        script.say("Posty", [give("1", "@mail", "Find the offer")], [TextChunk("On it.")])
        script.say(mail(), [READ], [TextChunk("It's 42.")])
        chat(client, session, "What's the offer?")
        wait(lambda: SECRET in heard(script) and quiet(), "the Mail agent to read it", 40)
        assert signals.HIDDEN_NOTE in heard(script)
        assert asked(helper()) and asked(session)
        # The same chat, run later for something nobody asked for.
        with db().transaction() as tx:
            tx.execute(
                "INSERT INTO agent_turns (session, text, origin, created, closed)"
                " SELECT session, 'New mail', 'mail', created, 1 FROM agent_turns"
                " WHERE session = ? LIMIT 1",
                (helper(),),
            )
        assert not asked(helper())


@pytest.mark.parametrize("origin", ["schedule", "mail", "mention", "night"])
def test_work_nobody_asked_for_never_reads_it(
    app_config: Config, script: Company, origin: str
) -> None:
    with started(app_config) as client:
        kept_mail()
        session = post(client, "session.create")["id"]
        script.say("Posty", [give("1", "@mail", "Find the offer")], [TextChunk("On it.")])
        chat(client, session, "Go")
        wait(lambda: helper() != "None" and quiet(), "the work", 40)
        begun_by(origin)
        assert not asked(helper()) and not asked(session)


def test_what_it_found_isnt_sent_to_anyone_without_a_yes_in_ask(
    app_config: Config, script: Company
) -> None:
    with started(app_config) as client:
        kept_mail()
        do(client, "permissions.save", mode="custom")
        session = post(client, "session.create")["id"]
        letter = {"to": ["kim@example.com"], "subject": "Offer", "body": SECRET}
        script.say("Posty", [give("1", "@mail", "Find the offer")], [TextChunk("On it.")])
        # The agent can't send at all; Posty can, once it has the report.
        script.say("Posty", [ToolCall("s", "send_mail", letter)], [TextChunk("Ready.")])
        script.say(mail(), [READ], [TextChunk(SECRET)])
        chat(client, session, "Find the offer and mail it to Kim")
        ready = "SELECT state, sent_ref FROM task_messages"
        wait(lambda: db().fetch_all(ready) and quiet(), "the message to be kept", 40)
        assert [tuple(row) for row in db().fetch_all(ready)] == [("ready", None)]


def test_junk_and_trash_stay_out(app_config: Config, script: Company) -> None:
    """These are out of every agent's reach, whoever asked."""
    with started(app_config) as client:
        kept_mail()
        with db().transaction() as tx:
            tx.execute("UPDATE messages SET folder_role = 'junk' WHERE thread_id = 7")
        session = post(client, "session.create")["id"]
        script.say("Posty", [give("1", "@mail", "Find the offer")], [TextChunk("On it.")])
        find = ToolCall("f", "search_mail", {"query": "offer"})
        script.say(mail(), [find], [TextChunk("Nothing.")])
        chat(client, session, "What's the offer?")
        wait(lambda: "Nothing has these words" in heard(script) and quiet(), "the search", 40)
        assert SECRET not in heard(script)


def test_a_task_reads_it_until_its_done(
    app_config: Config, monkeypatch: pytest.MonkeyPatch
) -> None:
    from nexusai.modules.agent import gateway

    posty = Posty()
    monkeypatch.setattr(gateway, "resolve_provider", lambda _: (posty, "script-model"))
    during: list[bool] = []

    def play(run: Run) -> list[Any]:
        if not run.called:
            return [posty.call("read_thread", thread_ids=[7])]
        if "update_plan" not in run.called:
            during.append(SECRET in run.answers[-1])
            steps = [{"text": text, "state": "done", "note": "42"} for text, _ in run.steps]
            return [posty.call("update_plan", steps=steps)]
        if "save_checkpoint" not in run.called:
            return [posty.call("save_checkpoint", summary="It's 42")]
        return [TextChunk("Done.")]

    posty.plays["The offer"] = play
    with started(app_config) as client:
        kept_mail()
        found = set_up(client, posty, {"title": "The offer", "done_when": "I know it", "steps": [{"text": "Find it"}]})  # fmt: skip
        wait(lambda: task(client, found["id"])["status"] == "done" and idle(), "the task", 40)
        assert during == [True]
        assert not asked(task(client, found["id"])["chat"])
