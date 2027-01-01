"""Nothing wakes Posty by mistake (WAKEUPS_AND_TODOS_PLAN step 1): what Posty sent never starts it
when it comes back, whatever shape the echo has (TODO 75), and history starts and notifies nothing
(TODO 73). Scripted model and a fake homeserver only."""

import json
import threading
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

import fake_messages as fake
import test_matrix as matrix_tests
import test_messages as message_tests
from nexusai.api.app import create_app
from nexusai.kernel.config import Config
from nexusai.modules.agent import module as agent
from nexusai.modules.agent.providers import ModelRequest, TextChunk
from nexusai.modules.messages import matrix, store
from test_matrix import reader_for, wait_for
from test_messages import KNOX, TELEGRAM, Script, app, db, install, notifications, post, rooms, wait
from test_messages_scenarios import settle

script = message_tests.script
settings = message_tests.settings
matrix_fixture = matrix_tests.matrix_fixture

OWNER, GHOST, POSTY = "@mahesh.yadav:nexus.local", "@ana.kim:nexus.local", "@posty:nexus.local"
ASK = "@posty who is in this room?"


def turns() -> list[Any]:
    return list(db().fetch_all("SELECT * FROM agent_turns ORDER BY id"))


def idle() -> bool:
    return not db().fetch_all("SELECT 1 FROM agent_turns WHERE closed = 0")


def decided() -> dict[str, tuple[str, str]]:
    """What was decided for each message, by the messenger's own id for it."""
    return {
        row["id"]: (row["decision"], row["reason"])
        for row in db().fetch_all(
            "SELECT m.source_message_id AS id, d.decision, d.reason FROM agent_room_decisions d"
            " JOIN chat_messages m ON m.id = d.message"
        )
    }


def ago(**since: float) -> str:
    return (datetime.now(UTC) - timedelta(**since)).isoformat()


def said(identifier: str, room: str, who: dict[str, Any], text: str, at: str) -> dict[str, Any]:
    return {**fake.message(identifier, room, who, text), "sent_at": at}


# Its own replies


def test_a_sent_reply_never_starts_posty_whatever_its_echo_looks_like(
    config: Config, matrix_fixture: Any, monkeypatch: pytest.MonkeyPatch, script: Script
) -> None:
    database, scenarios, _, _ = matrix_fixture
    matrix_room = scenarios["rooms"]["identity/checks"]

    def say(sender: str, body: str, mentions: list[str], event_id: str | None = None) -> str:
        return str(
            database.add(
                matrix_room,
                sender,
                "m.room.message",
                {"msgtype": "m.text", "body": body, "m.mentions": {"user_ids": mentions}},
                event_id=event_id,
            )
        )

    with TestClient(create_app(config), base_url="http://127.0.0.1:4100") as client:
        reader = reader_for(config, matrix_fixture)
        monkeypatch.setitem(matrix._readers, reader.source, reader)
        # The server takes each send, and hands nothing back by itself: each shape is made here.
        answers: dict[str, str] = {}
        monkeypatch.setattr(reader, "send", lambda out: answers.get(out.text))
        try:
            reader.sync_once()
            ctx = agent.current().ctx
            room = matrix_tests.room_row_of(db(), matrix_room).id
            store.set_room(ctx, room, None, None, None, store.RoomPostyRules(tagged="ask"))
            say(OWNER, ASK, [])
            reader.sync_once()
            wait_for(lambda: len(turns()) == 1 and idle())

            def people(n: int, via: bool = True) -> str:
                """A participant list, with the person's own id in it."""
                listed = f"In this room ({n}):\n- Mahesh Yadav ({OWNER})\n- Ana Kim ({GHOST})"
                return f"Via Mahesh's Posty · On it.\n{listed}" if via else f"Posty here. {listed}"

            quote = f"{ASK}\n\n"
            shapes: list[tuple[str, str, str, list[str]]] = [
                # (text sent, the echo's sender, what stands above it, its mentions)
                (people(1), OWNER, "", []),
                (people(2), GHOST, "", [OWNER]),
                (people(3), OWNER, quote, []),
                (people(4), GHOST, quote, [OWNER]),
                (people(5), GHOST, f"> Mahesh Yadav: {ASK}\n", [OWNER]),
                (people(6), OWNER, "", [POSTY]),
                (people(7, via=False), OWNER, "", []),
                (people(8, via=False), OWNER, quote, [OWNER, POSTY]),
            ]
            for text, sender, above, mentions in shapes:
                sent = store.queue_send(ctx, room, text, None)
                first = say(sender, above + text, mentions)
                reader.sync_once()
                # The bridge hands it over again, as another event.
                say(sender, above + text, mentions)
                # And once more the other way round, now that it's confirmed.
                say(GHOST, quote + text, [OWNER])
                reader.sync_once()
                row = db().fetch_all("SELECT * FROM chat_outbox WHERE id = ?", (sent.id,))[0]
                became = db().fetch_all(
                    "SELECT source_message_id FROM chat_messages WHERE id = ?", (row["message"],)
                )
                assert (row["status"], became[0][0]) == ("sent", first), text

            # By the id the server gave the send, though the text came back changed.
            answers["Short."] = "$given"
            sent = store.queue_send(ctx, room, "Short.", None)
            wait_for(lambda: db().fetch_all("SELECT 1 FROM chat_outbox WHERE sent_id = '$given'"))
            say(OWNER, "@posty (rewritten by the bridge)", [], event_id="$given")
            reader.sync_once()
            statuses = {item.id: item.status for item in store.outbox(db(), reader.source)}
            assert set(statuses.values()) == {"sent"}

            settle()
            assert len(turns()) == 1, [turn["text"] for turn in turns()]
            tags = db().fetch_all(
                "SELECT tags FROM chat_messages WHERE room = ? AND sent_at >= ? AND text != ?",
                (room, sent.created[:10], ASK),
            )
            assert tags
            page = client.post("/api/queries/notifications.list", json={}).json()["items"]
            assert not [item for item in page if "mentioned you" in item["title"]]

            # What people really write still counts: quoting the reply, or in the same words.
            say(OWNER, f"@posty now by team, not like this:\n{people(3)}", [])
            reader.sync_once()
            wait_for(lambda: len(turns()) == 2 and idle())
            say(OWNER, ASK, [])
            reader.sync_once()
            wait_for(lambda: len(turns()) == 3 and idle())
            say(GHOST, f"Is this list right?\n{people(4)}", [OWNER])
            reader.sync_once()
            wait_for(lambda: len(turns()) == 4 and idle())
        finally:
            reader.http.close()


@pytest.mark.parametrize("words", ["Thanks", "Thanks Mahesh", "@Mahesh done"])
def test_someone_elses_same_short_words_stay_theirs(
    settings: Config, script: Script, words: str
) -> None:
    """Before and after the real echo, alone or under a quote: they're Ana's, and only the real
    echo settles the send."""
    with app(settings) as client:
        install(client)
        ask = said("ask", "g", fake.ME, "all good now?", ago(minutes=5))
        post(client, "messages.ingest", fake.batch(TELEGRAM, [fake.room("g", "Team")], [ask]))
        room = rooms(client)["g"]["id"]
        sent = store.queue_send(agent.current().ctx, room, words, None)

        def row(identifier: str) -> Any:
            return db().fetch_all(
                "SELECT * FROM chat_messages WHERE source_message_id = ?", (identifier,)
            )[0]

        def outbox() -> Any:
            return db().fetch_all("SELECT * FROM chat_outbox WHERE id = ?", (sent.id,))[0]

        def theirs(*identifiers: str) -> None:
            for identifier in identifiers:
                assert not row(identifier)["from_me"]
                named = "mentions_me" in json.loads(row(identifier)["tags"])
                assert named is ("Mahesh" in words), identifier

        def ana(identifier: str, text: str) -> None:
            hears(client, said(identifier, "g", fake.ANA, text, ago(seconds=0)))

        ana("before", words)
        ana("quoted", f"all good now?\n{words}")
        ana("within", f"sure\n{words}\nsee you")
        theirs("before", "quoted", "within")
        assert (outbox()["status"], outbox()["message"]) == ("waiting", None)
        hears(client, said("echo", "g", fake.ME, words, ago(seconds=0)))
        assert (outbox()["status"], outbox()["message"]) == ("sent", row("echo")["id"])
        assert json.loads(row("echo")["tags"]) == ["from_me"]
        ana("after", words)
        theirs("after")
        assert outbox()["message"] == row("echo")["id"]


def test_someone_quoting_a_long_reply_in_words_of_their_own_is_heard(
    settings: Config, script: Script
) -> None:
    text = "The test plan is in Documents, version 4, changed last Tuesday by Jin."
    with app(settings) as client:
        install(client)
        post(client, "messages.ingest", fake.batch(TELEGRAM, [fake.room("g", "Team")], []))
        room = rooms(client)["g"]["id"]
        store.queue_send(agent.current().ctx, room, text, None)
        quoting = f"{text}\n@Mahesh is that the latest?"
        hears(client, said("q", "g", fake.ANA, quoting, ago(seconds=0)))
        tags = db().fetch_all("SELECT tags FROM chat_messages WHERE source_message_id = 'q'")
        assert "mentions_me" in json.loads(tags[0]["tags"])
        assert store.outbox(db(), TELEGRAM)[0].status == "waiting"


def test_an_echo_before_the_sends_answer_starts_nothing(
    config: Config, matrix_fixture: Any, monkeypatch: pytest.MonkeyPatch, script: Script
) -> None:
    database, scenarios, _, _ = matrix_fixture
    matrix_room = scenarios["rooms"]["identity/checks"]
    with TestClient(create_app(config), base_url="http://127.0.0.1:4100"):
        reader = reader_for(config, matrix_fixture)
        monkeypatch.setitem(matrix._readers, reader.source, reader)
        answered = threading.Event()

        def slow(out: Any) -> str:
            assert answered.wait(10)
            return "$server"

        monkeypatch.setattr(reader, "send", slow)
        try:
            reader.sync_once()
            ctx = agent.current().ctx
            room = matrix_tests.room_row_of(db(), matrix_room).id
            sent = store.queue_send(ctx, room, "Posty: all done.", None)
            content = {"msgtype": "m.text", "body": "Posty: all done."}
            database.add(matrix_room, OWNER, "m.room.message", content)
            reader.sync_once()
            assert store.outbox(db(), reader.source)[0].status == "sent"
            answered.set()
            # The server's own copy, now that its id is known.
            wait_for(
                lambda: db().fetch_all(
                    "SELECT 1 FROM chat_outbox WHERE id = ? AND sent_id = '$server'", (sent.id,)
                )
            )
            database.add(matrix_room, OWNER, "m.room.message", content, event_id="$server")
            reader.sync_once()
            settle()
            assert store.outbox(db(), reader.source)[0].status == "sent"
            assert not turns()
        finally:
            answered.set()
            reader.http.close()


def test_a_bot_room_never_answers_its_own_reply_and_still_answers_the_person(
    settings: Config, script: Script
) -> None:
    """There everything the person writes asks Posty, so any echo it doesn't know loops."""
    with app(settings) as client:
        install(client)
        post(client, "messages.ingest", fake.batch(TELEGRAM, [fake.room("dm", "Posty", "bot")], []))
        room = rooms(client)["dm"]["id"]
        listed = "- Mahesh Yadav (u-me)\n- Ana Kim (u-ana)"
        hears(client, said("ask", "dm", fake.ME, "who's here?", ago(minutes=2)))
        wait(lambda: len(turns()) == 1 and idle(), "the ask")
        for n, (text, above) in enumerate(((listed, ""), ("Yes.", ""), (listed, "who's here?\n"))):
            store.queue_send(agent.current().ctx, room, text, None)
            for copy in range(2):
                hears(client, said(f"e{n}{copy}", "dm", fake.ME, above + text, ago(seconds=0)))
        items = post(client, "messages.outbox", {"source": TELEGRAM})["items"]
        assert [item["status"] for item in items] == ["sent"] * 3
        settle()
        assert len(turns()) == 1
        hears(client, said("new", "dm", fake.ME, "Yes. And tomorrow?", ago(seconds=0)))
        wait(lambda: len(turns()) == 2, "the person's next ask")


def hears(client: Any, *messages: dict[str, Any]) -> None:
    post(client, "messages.ingest", fake.batch(TELEGRAM, [], list(messages)))


def test_the_persons_own_id_is_not_an_agent(tmp_path: Any) -> None:
    path = tmp_path / "handoff.json"
    path.write_text(
        json.dumps(
            {
                "homeserver_url": "http://127.0.0.1:1",
                "person_user_id": OWNER,
                "person_access_token_file": "t",
                "agent_user_ids": [OWNER, POSTY],
            }
        )
    )
    assert matrix.Handoff.read(path).agent_user_ids == [POSTY]


# History


def test_a_first_import_starts_nothing_and_a_morning_sync_only_last_evenings(
    settings: Config, script: Script
) -> None:
    script.reply = lambda _: [TextChunk("Prepared.")]
    with app(settings) as client:
        post(
            client,
            "messages.sources.save",
            {"source": fake.source(KNOX, "inbox", fake.KNOX_LIKE)},
        )
        live = lambda *messages: post(  # noqa: E731
            client, "messages.ingest", fake.batch(KNOX, [], list(messages))
        )
        # The source is new: 1,000 messages, some of today with mentions and asks in them.
        history = [
            said(f"h{n}", "plm", fake.ANA, "@Mahesh please check", ago(minutes=n + 1))
            if n % 20 == 0
            else said(f"h{n}", "plm", fake.ME, "@posty summarize", ago(minutes=n + 1))
            if n % 20 == 1
            else said(f"h{n}", "plm", fake.JIN, "noted", ago(minutes=n + 1))
            for n in range(1000)
        ]
        post(client, "messages.ingest", fake.batch(KNOX, [fake.room("plm", "PLM")], history[:500]))
        plm = rooms(client)["plm"]["id"]
        post(client, "messages.room.set", {"id": plm, "posty": {"tagged": "ask"}})
        # Sent while the import was still going, in a batch the plugin marks as part of it.
        marked = fake.batch(
            KNOX,
            [],
            [*history[500:], said("during", "plm", fake.ANA, "@Mahesh now", ago(seconds=-1))],
        )
        post(client, "messages.ingest", {**marked, "first_import": True})
        wait(lambda: len(decided()) == 101, "every tag recorded")
        assert set(decided().values()) == {("not_run", "From history: shown, nothing runs.")}
        assert not turns() and not notifications(client)
        assert rooms(client)["plm"]["mentions_me"] == 51  # still marked for the person

        # Set up a while ago now. Overnight: last evening's mentions, and one from before that.
        message_tests.long_connected()
        live(
            said("old", "plm", fake.ANA, "@Mahesh from two days ago", ago(days=2)),
            said("eve1", "plm", fake.ANA, "@Mahesh the test plan?", ago(hours=11)),
            said("eve2", "plm", fake.JIN, "@Mahesh and the budget?", ago(hours=10)),
            said("eve3", "plm", fake.JIN, "good night", ago(hours=9)),
        )
        wait(lambda: len(turns()) == 1 and idle(), "the morning's run")
        settle()
        assert len(turns()) == 1
        assert "test plan" in turns()[0]["text"] and "budget" in turns()[0]["text"]
        assert "two days ago" not in turns()[0]["text"]
        assert decided()["old"] == ("not_run", "Sent too long ago: shown, nothing runs.")
        told = wait(lambda: notifications(client), "the notification")
        assert len(told) == 1 and "two days ago" not in told[0]["detail"]

        # Five days away: only the last day's start.
        live(
            *(
                said(f"away{day}", "plm", fake.ANA, f"@Mahesh day {day}", ago(days=day, hours=-1))
                for day in (5, 4, 3, 2, 1)
            )
        )
        wait(lambda: len(turns()) == 2 and idle(), "the last day's run")
        assert turns()[1]["text"] == "@Mahesh day 1"
        # The same messages again start nothing.
        live(said("eve1", "plm", fake.ANA, "@Mahesh the test plan?", ago(hours=11)))
        settle()
        assert len(turns()) == 2
        # A new ask after the import runs.
        live(said("new", "plm", fake.ME, "@posty what's left?", ago(seconds=1)))
        wait(lambda: len(turns()) == 3 and idle(), "the person's ask")
    with app(settings) as client:
        settle()
        assert len(turns()) == 3


def test_a_matrix_sources_first_sync_is_its_first_import(
    config: Config, matrix_fixture: Any, monkeypatch: pytest.MonkeyPatch, script: Script
) -> None:
    database, scenarios, _, _ = matrix_fixture
    matrix_room = scenarios["rooms"]["identity/checks"]

    def ask(text: str) -> None:
        database.add(matrix_room, OWNER, "m.room.message", {"msgtype": "m.text", "body": text})

    with TestClient(create_app(config), base_url="http://127.0.0.1:4100") as client:
        reader = reader_for(config, matrix_fixture)
        try:
            # Newer than the connection, and still part of the first import: a sync that failed
            # halfway is not the end of it.
            reader.verify()
            ask("@posty from the import")
            import_room = reader.import_room

            def fails(room: str, *rest: Any, **named: Any) -> None:
                import_room(room, *rest, **named)
                if room == matrix_room:
                    raise RuntimeError("cut off")

            monkeypatch.setattr(reader, "import_room", fails)
            with pytest.raises(RuntimeError):
                reader.sync_once()
            monkeypatch.setattr(reader, "import_room", import_room)
            ask("@posty from the import too")
            reader.sync_once()
            settle()
            assert not turns()
            assert {reason for _, reason in decided().values()} == {
                "From history: shown, nothing runs."
            }
            assert not client.post("/api/queries/notifications.list", json={}).json()["items"]
            ask("@posty now")
            reader.sync_once()
            wait_for(lambda: len(turns()) == 1 and idle())
        finally:
            reader.http.close()


def test_what_waited_when_the_app_closed_runs_once_afterwards_within_the_day(
    settings: Config, script: Script
) -> None:
    gate = threading.Event()

    def reply(request: ModelRequest) -> list[Any]:
        gate.wait(15)
        return [TextChunk("ok")]

    with app(settings) as client:
        install(client)
        post(client, "messages.ingest", fake.batch(KNOX, [fake.room("plm", "PLM")], []))
        plm = rooms(client)["plm"]["id"]
        post(client, "messages.room.set", {"id": plm, "posty": {"tagged": "ask"}})
        live = lambda *messages: post(  # noqa: E731
            client, "messages.ingest", fake.batch(KNOX, [], list(messages))
        )
        script.reply = reply
        live(said("first", "plm", fake.ME, "@posty first", ago(minutes=3)))
        wait(lambda: script.requests, "the first run")
        live(said("a", "plm", fake.ANA, "@Mahesh one", ago(minutes=2)))
        live(said("b", "plm", fake.JIN, "@Mahesh two", ago(minutes=1)))
        live(said("c", "plm", fake.JIN, "@Mahesh three", ago(minutes=1)))
        wait(lambda: len(decided()) == 4, "they wait")
        assert [decision for decision, _ in decided().values()].count("queued") == 3
        # The app closed with them waiting, and one grew too old in the meantime. The run before
        # them had ended, so nothing in that chat would start them.
        with db().transaction() as tx:
            tx.execute("UPDATE agent_turns SET closed = 1")
            tx.execute("UPDATE agent_sessions SET status = 'done'")
            tx.execute(
                "UPDATE agent_room_decisions SET waiting = json_set(waiting, '$.sent_at', ?)"
                " WHERE message = (SELECT id FROM chat_messages WHERE source_message_id = 'c')",
                (ago(days=2),),
            )
        agent.current().closing = True
        gate.set()
    with app(settings) as client:
        wait(lambda: len(turns()) == 2 and idle(), "the waiting mentions, together")
        assert turns()[1]["text"] == "@Mahesh one\n\n@Mahesh two"
        assert decided()["c"][0] == "not_run"
    with app(settings) as client:
        settle()
        assert len(turns()) == 2


def test_an_ask_that_found_no_model_waits_for_it(
    settings: Config, script: Script, monkeypatch: pytest.MonkeyPatch
) -> None:
    from nexusai.modules.agent import gateway, providers

    def missing(_: Any) -> Any:
        raise providers.ModelNotConfigured("Sign in first.")

    with app(settings) as client:
        install(client)
        post(client, "messages.ingest", fake.batch(KNOX, [fake.room("plm", "PLM")], []))
        ready = gateway.resolve_provider
        monkeypatch.setattr(gateway, "resolve_provider", missing)
        ask = said("q", "plm", fake.ME, "@posty hello", ago(seconds=1))
        post(client, "messages.ingest", fake.batch(KNOX, [], [ask]))
        wait(lambda: decided().get("q") == ("queued", "Waiting for the model."), "it waits")
        monkeypatch.setattr(gateway, "resolve_provider", ready)
        wait(lambda: decided()["q"][0] == "run" and idle(), "it runs once the model is back")
        assert len(turns()) == 1
