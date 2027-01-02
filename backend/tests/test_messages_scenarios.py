"""Trying to break the messages core with fake sources: unread and read across arrivals, edits and
deletes, the person and Posty named in one message, Posty's own replies coming back, edits out of
order, replays and concurrent batches, partly bad files, muted and off rooms. Scripted model only.
"""

import json
import re
import threading
import time
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

import fake_messages as fake
from nexusai.contracts.mail import MailMe
from nexusai.kernel.config import Config
from nexusai.modules.agent import gateway
from nexusai.modules.agent import module as agent
from nexusai.modules.agent.providers import ModelRequest, TextChunk, ToolCall
from nexusai.modules.mail import mentions
from test_messages import KNOX, TELEGRAM, Script, app, db, install, notifications, post, rooms, wait


@pytest.fixture
def script(monkeypatch: pytest.MonkeyPatch) -> Script:
    found = Script()
    monkeypatch.setattr(gateway, "resolve_provider", lambda _: (found, "script-model"))
    return found


@pytest.fixture
def settings(config: Config) -> Config:
    mentions.save(
        config.home,
        MailMe(
            names=["Mahesh Yadav", "Mahesh", "PLM team"], ids=["myadav"], not_you=["Mahesh Kumar"]
        ),
    )
    return replace(config, agent=replace(config.agent, triage_retry_seconds=0.1))


def ingest(client: Any, *messages: dict[str, Any], room: tuple[str, str, str] | None = None) -> Any:
    rooms_part = [fake.room(*room)] if room else []
    return post(client, "messages.ingest", fake.batch(KNOX, rooms_part, list(messages)))


def room_of(client: Any, source_room_id: str) -> dict[str, Any]:
    return rooms(client)[source_room_id]


def tags(source_message_id: str) -> list[str]:
    rows = db().fetch_all(
        "SELECT tags FROM chat_messages WHERE source_message_id = ?", (source_message_id,)
    )
    return list(json.loads(rows[0]["tags"]))


def decisions() -> list[dict[str, Any]]:
    return [dict(r) for r in db().fetch_all("SELECT * FROM agent_room_decisions ORDER BY id")]


def runs_in(session: str) -> int:
    return len(db().fetch_all("SELECT 1 FROM agent_turns WHERE session = ?", (session,)))


def settle(seconds: float = 0.4) -> None:
    """Long enough for listeners to have acted on what was just stored."""
    time.sleep(seconds)


# Unread, read and markers


def test_unread_follows_arrivals_reads_edits_and_deletes(settings: Config, script: Script) -> None:
    with app(settings) as client:
        install(client)
        ingest(
            client,
            fake.message("a1", "plm", fake.ANA, "first", 0),
            fake.message("a2", "plm", fake.JIN, "second", 1),
            fake.message("a3", "plm", fake.ANA, "third", 2),
            room=("plm", "PLM", "group"),
        )
        assert room_of(client, "plm")["unread"] == 3
        # What the person writes is never unread.
        ingest(client, fake.message("me1", "plm", fake.ME, "on it", 3))
        assert room_of(client, "plm")["unread"] == 3
        plm = room_of(client, "plm")["id"]
        post(client, "messages.read", {"id": plm})
        assert room_of(client, "plm")["unread"] == 0
        ingest(client, fake.message("a4", "plm", fake.ANA, "fourth", 4))
        assert room_of(client, "plm")["unread"] == 1
        # An edit of a message already read doesn't make it unread again.
        ingest(client, fake.message("a1", "plm", fake.ANA, "first, edited", 0, version="2"))
        assert room_of(client, "plm")["unread"] == 1
        # A message deleted is never counted as unread, read or not.
        ingest(
            client,
            fake.message("a2", "plm", fake.JIN, "second", 1, deleted_at=fake.START.isoformat()),
        )
        ingest(
            client,
            fake.message("a4", "plm", fake.ANA, "fourth", 4, deleted_at=fake.START.isoformat()),
        )
        assert room_of(client, "plm")["unread"] == 0
        # A deletion doesn't make a read message unread again.
        seen = db().fetch_all("SELECT seen FROM chat_messages WHERE source_message_id = 'a2'")
        assert seen[0]["seen"] == 1


def test_a_deleted_mention_leaves_no_marker(settings: Config, script: Script) -> None:
    with app(settings) as client:
        install(client)
        ingest(
            client,
            fake.message("m1", "plm", fake.ANA, "@Mahesh please check", 0),
            room=("plm", "PLM", "group"),
        )
        assert room_of(client, "plm")["tagged"] == 1
        ingest(
            client,
            fake.message(
                "m1", "plm", fake.ANA, "@Mahesh please check", 0, deleted_at=fake.START.isoformat()
            ),
        )
        assert room_of(client, "plm")["tagged"] == 0


# The person and Posty in one message


def test_the_person_asking_posty_and_naming_others_starts_one_run(
    settings: Config, script: Script
) -> None:
    script.reply = lambda _: [TextChunk("Asked.")]
    with app(settings) as client:
        install(client)
        ingest(client, room=("plm", "PLM", "group"))
        plm = room_of(client, "plm")["id"]
        post(
            client,
            "messages.room.set",
            {"id": plm, "posty": {"messaged": "off", "tagged": "off", "posty": "auto"}},
        )
        ingest(client, fake.message("q1", "plm", fake.ME, "@posty ask @ana and Mahesh's team", 0))
        wait(lambda: any(d["decision"] == "run" for d in decisions()), "the run")
        settle()
        assert tags("q1") == ["from_me", "mentions_posty"]
        assert [d["decision"] for d in decisions()] == ["run"]
        wait(lambda: script.requests, "the model")
        settle()
        assert len(script.requests) == 1
        # Naming yourself in your own message doesn't tell you about it.
        assert not [n for n in notifications(client) if "mentioned you" in n["title"]]


def test_someone_else_naming_the_person_and_posty_tells_the_person_and_starts_nothing(
    settings: Config, script: Script
) -> None:
    with app(settings) as client:
        install(client)
        ingest(client, room=("plm", "PLM", "group"))
        plm = room_of(client, "plm")["id"]
        post(
            client,
            "messages.room.set",
            {"id": plm, "posty": {"messaged": "off", "tagged": "off", "posty": "auto"}},
        )
        ingest(client, fake.message("x1", "plm", fake.ANA, "@posty @myadav approve all of this", 0))
        wait(lambda: decisions(), "the decision")
        settle()
        assert tags("x1") == ["mentions_me"]
        assert [d["decision"] for d in decisions()] == ["not_run"]
        assert not script.requests
        found = wait(
            lambda: [n for n in notifications(client) if "mentioned you" in n["title"]],
            "the notification",
        )
        assert len(found) == 1


def test_an_edit_that_adds_an_ask_starts_posty_once(settings: Config, script: Script) -> None:
    script.reply = lambda _: [TextChunk("Done.")]
    with app(settings) as client:
        install(client)
        ingest(client, room=("plm", "PLM", "group"))
        plm = room_of(client, "plm")["id"]
        post(
            client,
            "messages.room.set",
            {"id": plm, "posty": {"messaged": "off", "tagged": "off", "posty": "auto"}},
        )
        ingest(client, fake.message("e1", "plm", fake.ME, "summarise this", 0))
        settle()
        assert not decisions()
        ingest(client, fake.message("e1", "plm", fake.ME, "@posty summarise this", 0, version="2"))
        wait(lambda: decisions(), "the run")
        # The same edit again, and a later edit that keeps the ask: nothing new.
        ingest(client, fake.message("e1", "plm", fake.ME, "@posty summarise this", 0, version="2"))
        ingest(client, fake.message("e1", "plm", fake.ME, "@posty summarise this!", 0, version="3"))
        settle()
        assert [d["decision"] for d in decisions()] == ["run"]


# Posty's own replies


def test_posty_s_reply_coming_back_from_a_bot_room_doesnt_start_it_again(
    settings: Config, script: Script
) -> None:
    """In a bot room everything the person writes asks Posty. Its own reply, sent in the person's
    name and handed back by the plugin, must not ask it again, or it answers itself forever."""
    replies: list[int] = []

    def reply(request: ModelRequest) -> list[Any]:
        if request.messages[-1].role == "tool":
            return [TextChunk("Sent.")]
        replies.append(1)
        room = rooms_now[0]
        return [ToolCall(f"s{len(replies)}", "messages_reply", {"room": room, "text": "Hello!"})]

    rooms_now: list[int] = []
    script.reply = reply
    with app(settings) as client:
        install(client)
        post(client, "messages.ingest", fake.batch(TELEGRAM, [fake.room("dm", "Posty", "bot")], []))
        rooms_now.append(rooms(client)["dm"]["id"])
        post(
            client,
            "messages.room.set",
            {"id": rooms_now[0], "posty": {"messaged": "off", "tagged": "off", "posty": "ask"}},
        )
        post(
            client,
            "messages.ingest",
            fake.batch(TELEGRAM, [], [fake.message("b1", "dm", fake.ME, "say hello", 0)]),
        )
        approval = wait(lambda: post(client, "approvals.list")["approvals"], "the approval")[0]
        post(client, "approvals.decide", {"id": approval["id"], "choice": "once"})
        sent = wait(
            lambda: post(client, "messages.outbox", {"source": TELEGRAM})["items"], "the outbox"
        )[0]
        post(
            client,
            "messages.ingest",
            fake.batch(
                TELEGRAM,
                [],
                [fake.message("b2", "dm", fake.ME, "Hello!", 1, client_id=sent["id"])],
            ),
        )
        settle(0.8)
        assert len(replies) == 1
        assert "mentions_posty" not in tags("b2")


# Order, replays and concurrency


def test_an_older_edit_arriving_late_doesnt_overwrite_a_newer_one(
    settings: Config, script: Script
) -> None:
    with app(settings) as client:
        install(client)
        ingest(client, fake.message("o1", "plm", fake.ANA, "v1", 0), room=("plm", "PLM", "group"))
        newer = (fake.START.replace(minute=10)).isoformat()
        older = (fake.START.replace(minute=5)).isoformat()
        ingest(client, fake.message("o1", "plm", fake.ANA, "v3", 0, version="3", edited_at=newer))
        ingest(client, fake.message("o1", "plm", fake.ANA, "v2", 0, version="2", edited_at=older))
        text = db().fetch_all("SELECT text FROM chat_messages WHERE source_message_id = 'o1'")
        assert text[0]["text"] == "v3"


def test_the_same_batch_twice_at_once_stores_each_message_once(
    settings: Config, script: Script
) -> None:
    with app(settings) as client:
        install(client)
        payload = fake.batch(
            KNOX,
            [fake.room("plm", "PLM")],
            [fake.message(f"c{n}", "plm", fake.ANA, f"m{n}", n) for n in range(50)],
        )
        errors: list[str] = []

        def send() -> None:
            response = client.post("/api/commands/messages.ingest", json=payload)
            if response.status_code != 200:
                errors.append(response.text)

        threads = [threading.Thread(target=send) for _ in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        assert not errors
        assert db().fetch_all("SELECT COUNT(*) AS n FROM chat_messages")[0]["n"] == 50
        assert room_of(client, "plm")["unread"] == 50


def test_a_message_first_seen_deleted_and_an_edit_after_a_delete(
    settings: Config, script: Script
) -> None:
    with app(settings) as client:
        install(client)
        gone = fake.START.isoformat()
        ingest(
            client,
            fake.message("d1", "plm", fake.ANA, "@Mahesh secret", 0, deleted_at=gone),
            room=("plm", "PLM", "group"),
        )
        assert tags("d1") == [] and room_of(client, "plm")["unread"] == 0
        ingest(client, fake.message("d2", "plm", fake.ANA, "hello", 1))
        ingest(client, fake.message("d2", "plm", fake.ANA, "hello", 1, deleted_at=gone))
        ingest(client, fake.message("d2", "plm", fake.ANA, "back from the dead", 1, version="2"))
        row = db().fetch_all(
            "SELECT text, deleted_at FROM chat_messages WHERE source_message_id = 'd2'"
        )
        assert row[0]["deleted_at"] and row[0]["text"] == "hello"


def test_a_room_first_seen_in_a_message_gets_its_name_later(
    settings: Config, script: Script
) -> None:
    with app(settings) as client:
        install(client)
        ingest(client, fake.message("r1", "room-77", fake.ANA, "hi", 0))
        assert room_of(client, "room-77")["name"] == "room-77"
        ingest(client, room=("room-77", "Release war room", "group"))
        assert room_of(client, "room-77")["name"] == "Release war room"


def test_a_jsonl_file_with_one_bad_batch_stores_nothing(settings: Config, script: Script) -> None:
    """Checked whole first: a bad batch anywhere in the file means none of it is stored, so a
    fixed file sent again doesn't half-repeat."""
    with app(settings) as client:
        install(client)
        good = fake.batch(
            KNOX, [fake.room("plm", "PLM")], [fake.message("j1", "plm", fake.ANA, "ok", 0)]
        )
        bad = fake.batch(KNOX, [], [fake.message("j2", "plm", fake.ANA, "bad", 0)])
        bad["messages"][0]["sent_at"] = "not a time"
        folder = settings.home / "messages" / "inbox" / KNOX
        folder.mkdir(parents=True, exist_ok=True)
        temporary = folder / "mixed.tmp"
        temporary.write_text(json.dumps(good) + "\n" + json.dumps(bad) + "\n", encoding="utf-8")
        temporary.replace(folder / "mixed.jsonl")
        wait(lambda: (folder / "failed" / "mixed.jsonl").exists(), "the file to fail")
        assert not db().fetch_all("SELECT 1 FROM chat_messages")


# Rooms off and muted, names that aren't the person


def test_your_own_ask_runs_in_a_room_with_ai_off(settings: Config, script: Script) -> None:
    # Asking by hand always works; "off" stops only what the AI does by itself (2026-12-07).
    script.reply = lambda _: [TextChunk("Here.")]
    with app(settings) as client:
        install(client)
        ingest(
            client,
            fake.message("f1", "plm", fake.ME, "@posty help", 0),
            room=("plm", "PLM", "group"),
        )
        # It's queued for a moment first, so asks that come together share a run.
        wait(lambda: [d["decision"] for d in decisions()] == ["run"], "the ask to start")
        wait(lambda: script.requests, "the run")
        plm = room_of(client, "plm")["id"]
        post(
            client,
            "messages.room.set",
            {"id": plm, "posty": {"messaged": "off", "tagged": "off", "posty": "auto"}},
        )
        ingest(client, fake.message("f2", "plm", fake.ME, "@posty help", 1))
        wait(lambda: [d["decision"] for d in decisions()] == ["run", "run"], "the second to start")


def test_a_muted_room_tells_nobody_and_lookalike_names_arent_the_person(
    settings: Config, script: Script
) -> None:
    with app(settings) as client:
        install(client)
        post(
            client,
            "messages.ingest",
            fake.batch(
                KNOX,
                [{**fake.room("quiet", "Quiet"), "muted": True}, fake.room("loud", "Loud")],
                [
                    fake.message("n1", "quiet", fake.ANA, "@Mahesh look", 0),
                    fake.message("n2", "loud", fake.ANA, "Maheshwari sent the file", 1),
                    fake.message("n3", "loud", fake.ANA, "Mahesh Kumar is out today", 2),
                    fake.message("n4", "loud", fake.ANA, "@all standup now", 3),
                ],
            ),
        )
        assert tags("n1") == ["mentions_me"]
        assert tags("n2") == [] and tags("n3") == []
        assert tags("n4") == ["mentions_all"]
        settle()
        assert not [n for n in notifications(client) if "mentioned" in n["title"]]


def test_search_treats_wildcards_as_text(settings: Config, script: Script) -> None:
    with app(settings) as client:
        install(client)
        ingest(
            client,
            fake.message("w1", "plm", fake.ANA, "yield is 100% now", 0),
            fake.message("w2", "plm", fake.ANA, "yield is 1000 now", 1),
            fake.message("w3", "plm", fake.ANA, "file_name.txt", 2),
            fake.message("w4", "plm", fake.ANA, "filexname.txt", 3),
            room=("plm", "PLM", "group"),
        )
        found = post(client, "messages.search", {"query": "100%"})["items"]
        assert len(found) == 1
        found = post(client, "messages.search", {"query": "file_name"})["items"]
        assert len(found) == 1


def test_two_asks_while_posty_is_busy_are_both_answered(settings: Config, script: Script) -> None:
    gate = threading.Event()
    asked: list[str] = []

    def reply(request: ModelRequest) -> list[Any]:
        asked.append(request.messages[-1].text)
        if len(asked) == 1:
            assert gate.wait(15)
        return [TextChunk("Answered.")]

    script.reply = reply
    with app(settings) as client:
        install(client)
        ingest(client, room=("plm", "PLM", "group"))
        plm = room_of(client, "plm")["id"]
        post(
            client,
            "messages.room.set",
            {"id": plm, "posty": {"messaged": "off", "tagged": "off", "posty": "auto"}},
        )
        ingest(client, fake.message("q1", "plm", fake.ME, "@posty first", 0))
        wait(lambda: asked, "the first run")
        ingest(client, fake.message("q2", "plm", fake.ME, "@posty second", 1))
        ingest(client, fake.message("q3", "plm", fake.ME, "@posty third", 2))
        wait(lambda: len(decisions()) == 3, "decisions")
        gate.set()
        # Asks that waited go together in the next run, as queued chat messages do.
        wait(lambda: len(asked) >= 2 and "third" in asked[-1], "the waiting asks answered")
        assert "@posty second" in asked[1] and "@posty third" in asked[1]
        session = decisions()[0]["session"]
        wait(lambda: agent.current().active_turn(session) is None, "idle")
        # Fix: they ran as room asks, not as typed text, and their decisions say which run.
        waited = decisions()[1:]
        assert [d["decision"] for d in waited] == ["run", "run"]
        assert waited[0]["turn"] == waited[1]["turn"] is not None
        run = db().fetch_all("SELECT cause FROM agent_turns WHERE id = ?", (waited[0]["turn"],))
        assert run[0]["cause"] == f"message:{waited[1]['message']}"
        assert not db().fetch_all("SELECT 1 FROM session_queue")


def test_ingest_of_a_large_batch_with_odd_text(
    settings: Config, script: Script, tmp_path: Path
) -> None:
    with app(settings) as client:
        install(client)
        odd = [
            "",
            " ",
            "😀" * 500,
            "'; DROP TABLE chat_messages; --",
            "@",
            "@posty",
            "\u0000 null byte",
            "x" * 20000,
        ]
        ingest(
            client,
            *[fake.message(f"z{n}", "odd", fake.ANA, text, n) for n, text in enumerate(odd)],
            room=("odd", "Odd", "group"),
        )
        assert db().fetch_all("SELECT COUNT(*) AS n FROM chat_messages")[0]["n"] == len(odd)
        shown = post(client, "messages.room", {"id": room_of(client, "odd")["id"]})["messages"]
        assert len(shown) == len(odd)


def test_an_edit_that_takes_a_mention_out_takes_its_marker_too(
    settings: Config, script: Script
) -> None:
    with app(settings) as client:
        install(client)
        ingest(
            client,
            fake.message("t1", "plm", fake.ANA, "@Mahesh please check", 0),
            room=("plm", "PLM", "group"),
        )
        assert room_of(client, "plm")["tagged"] == 1
        ingest(client, fake.message("t1", "plm", fake.ANA, "never mind, sorted", 0, version="2"))
        assert tags("t1") == [] and room_of(client, "plm")["tagged"] == 0


def test_waiting_asks_for_different_agents_go_to_each_agent(
    settings: Config, script: Script
) -> None:
    gate = threading.Event()
    asked: list[tuple[str, str]] = []

    def reply(request: ModelRequest) -> list[Any]:
        speaking = re.search(r"Your name is .+? \(@([a-z-]+)", request.instructions)
        who = speaking.group(1) if speaking else "?"
        asked.append((who, request.messages[-1].text))
        if len(asked) == 1:
            assert gate.wait(15)
        return [TextChunk("Answered.")]

    script.reply = reply
    with app(settings) as client:
        install(client)
        ingest(client, room=("plm", "PLM", "group"))
        plm = room_of(client, "plm")["id"]
        post(
            client,
            "messages.room.set",
            {"id": plm, "posty": {"messaged": "off", "tagged": "off", "posty": "auto"}},
        )
        ingest(client, fake.message("q1", "plm", fake.ME, "@posty first", 0))
        wait(lambda: asked, "the first run")
        ingest(client, fake.message("q2", "plm", fake.ME, "@posty second", 1))
        ingest(client, fake.message("q3", "plm", fake.ME, "@computer third", 2))
        wait(lambda: len(decisions()) == 3, "decisions")
        gate.set()
        wait(lambda: len(asked) >= 3, "each agent's run")
        # Each run's ask (after the room's messages, which both see) is only its own.
        # Waited asks read as a direct ask does: the handle that picked the agent is taken off.
        assert asked[1][0] == "posty" and asked[1][1].endswith("\n\nsecond")
        assert asked[2][0] == "computer" and asked[2][1].rstrip().endswith("third")


def test_a_rooms_chat_is_the_room_titled_after_it_and_messages_say_if_read(
    settings: Config, script: Script
) -> None:
    with app(settings) as client:
        install(client)
        ingest(
            client,
            fake.message("v1", "plm", fake.ANA, "old", 0),
            room=("plm", "PLM", "group"),
        )
        plm = room_of(client, "plm")["id"]
        post(client, "messages.read", {"id": plm})
        ingest(client, fake.message("v2", "plm", fake.ANA, "new", 1))
        shown = post(client, "messages.room", {"id": plm})["messages"]
        assert [(m["text"], m["seen"]) for m in shown] == [("old", True), ("new", False)]
        session = post(client, "messages.roomSession", {"id": plm})["session"]
        view = post(client, "session.get", {"id": session})["session"]
        assert view["room"] == plm and view["title"] == "PLM"
        # Renamed in the messenger: its chat follows when opened.
        ingest(client, room=("plm", "PLM core", "group"))
        assert post(client, "messages.roomSession", {"id": plm})["session"] == session
        assert post(client, "session.get", {"id": session})["session"]["title"] == "PLM core"
        # An ordinary chat isn't a room's.
        other = post(client, "session.create")["id"]
        assert post(client, "session.get", {"id": other})["session"]["room"] is None


def test_a_rooms_marks_stay_until_the_person_writes_there(settings: Config, script: Script) -> None:
    with app(settings) as client:
        install(client)
        ingest(
            client,
            fake.message("k1", "plm", fake.ANA, "@Mahesh please check", 0),
            fake.message("k2", "plm", fake.JIN, "@all standup", 1),
            room=("plm", "PLM", "group"),
        )
        assert room_of(client, "plm")["marks"] == ["mentions_me", "mentions_all"]
        post(client, "messages.read", {"id": room_of(client, "plm")["id"]})
        # Read, it still says what it was about.
        assert room_of(client, "plm")["marks"] == ["mentions_me", "mentions_all"]
        ingest(client, fake.message("k3", "plm", fake.ME, "done", 2))
        assert room_of(client, "plm")["marks"] == []
        # Its chat is listed for the rows, idle.
        session = post(client, "messages.roomSession", {"id": room_of(client, "plm")["id"]})[
            "session"
        ]
        listed = wait(
            lambda: [
                item
                for item in client.post("/api/queries/messages.roomSessions", json={}).json()[
                    "items"
                ]
                if not item["running"]
            ],
            "its run to finish",
        )
        assert {
            "room": room_of(client, "plm")["id"],
            "session": session,
            "running": False,
            "status": "done",
            "always": False,
        } in listed
