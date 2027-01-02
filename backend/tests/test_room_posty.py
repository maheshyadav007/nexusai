"""Room trigger preferences and mode enforcement through the real runtime."""

import json
from datetime import UTC, datetime, timedelta
from typing import Any

import fake_messages as fake
import test_messages as message_tests
from nexusai.kernel.config import Config
from nexusai.modules.agent import rooms as agent_rooms
from nexusai.modules.agent.providers import ModelRequest, TextChunk, ToolCall
from test_messages import (
    KNOX,
    Script,
    app,
    db,
    install,
    post,
    rooms,
    wait,
)

# Expose the shared fixtures without changing their setup or provider.
script = message_tests.script
settings = message_tests.settings


def create_room(client: object) -> int:
    post(client, "messages.ingest", fake.batch(KNOX, [fake.room("room", "Team")], []))
    return int(rooms(client)["room"]["id"])


def test_room_rules_persist_independently_of_source_updates(
    settings: Config, script: Script
) -> None:
    rules = {"messaged": "auto", "tagged": "off", "posty": "ask"}
    with app(settings) as client:
        install(client)
        room = create_room(client)
        result = post(client, "messages.room.set", {"id": room, "posty": rules})
        assert result["room"]["posty"] == rules
        post(client, "messages.ingest", fake.batch(KNOX, [fake.room("room", "Renamed")], []))
        assert rooms(client)["room"]["posty"] == rules
    with app(settings) as client:
        assert rooms(client)["room"]["posty"] == rules


def test_mentions_start_only_the_enabled_trigger_in_its_selected_mode(
    settings: Config, script: Script
) -> None:
    script.reply = lambda _: [TextChunk("Prepared findings on your behalf.")]
    with app(settings) as client:
        install(client)
        room = create_room(client)
        post(client, "messages.room.set", {"id": room, "posty": {"posty": "off"}})
        post(
            client,
            "messages.ingest",
            fake.batch(KNOX, [], [fake.message("off", "room", fake.ME, "@posty review", 0)]),
        )
        wait(
            lambda: db().fetch_all(
                "SELECT decision FROM agent_room_decisions WHERE decision = 'not_run'"
            ),
            "the disabled trigger decision",
        )
        assert not db().fetch_all("SELECT id FROM agent_turns")
        post(
            client,
            "messages.ingest",
            fake.batch(
                KNOX, [], [fake.message("for-me", "room", fake.ANA, "@Mahesh review this", 1)]
            ),
        )
        wait(lambda: script.requests, "the on-behalf run")
        turn = db().fetch_all("SELECT context FROM agent_turns ORDER BY id DESC")[0]
        # Someone else's message: Posty prepares and waits before it sends into the chat.
        assert json.loads(turn["context"])["send"]["level"] == "ask"


def test_a_chat_takes_off_ask_or_auto_only(settings: Config, script: Script) -> None:
    with app(settings) as client:
        install(client)
        room = create_room(client)
        response = client.post(
            "/api/commands/messages.room.set",
            json={"id": room, "posty": {"posty": "invented"}},
        )
        assert response.status_code == 422


def ask_with(client: object, script: Script, text: str, *calls: ToolCall) -> ModelRequest:
    """What the last model call got, after Posty made these calls."""

    def reply(request: ModelRequest) -> list[object]:
        done = sum(message.role == "tool" for message in request.messages)
        return [calls[done]] if done < len(calls) else [TextChunk("Done.")]

    script.reply = reply
    session = post(client, "session.create", {})["id"]
    with client.stream("POST", "/api/sessions/chat", json={"id": session, "text": text}) as r:
        list(r.iter_lines())
    return script.requests[-1]


def test_posty_knows_the_rooms_and_starts_with_the_tools_to_read_them(
    settings: Config, script: Script
) -> None:
    """It answered from mail alone when the answer was in a room (benchmark, 2026-12-26)."""
    ask = "What is my tools budget after the cut Kavita announced?"
    with app(settings) as client:
        install(client)
        before = ask_with(client, script, ask)
        assert "# Chat rooms" not in before.instructions
        assert "messages_search" not in {tool.name for tool in before.tools}
        create_room(client)
        after = ask_with(client, script, ask)
        assert "Team (" in after.instructions.split("# Chat rooms", 1)[1]
        assert {"messages_search", "messages_recent"} <= {tool.name for tool in after.tools}
        # It's in the part that stays the same, so it doesn't cost ChatGPT a new read each time.
        assert "# Chat rooms" in after.lasting


def test_a_room_search_with_too_many_words_still_finds_the_message(
    settings: Config, script: Script
) -> None:
    with app(settings) as client:
        install(client)
        said = [
            fake.message("1", "room", fake.ANA, "Lunch at one?"),
            fake.message("2", "room", fake.ANA, "All tools budgets go down by 10 percent"),
            fake.message("3", "room", fake.ANA, "The budget form is on the wiki"),
        ]
        post(client, "messages.ingest", fake.batch(KNOX, [fake.room("room", "Team")], said))
        many = ToolCall("s", "messages_search", {"query": "tools budgets cut announced"})
        found = ask_with(client, script, "Look it up", many).messages[-1].text
        assert "No message has all these words" in found
        assert "10 percent" in found and "Lunch" not in found
        none = ToolCall("s", "messages_search", {"query": "zeppelin is"})
        assert "Nothing in the rooms" in ask_with(client, script, "Look", none).messages[-1].text


def test_what_people_wrote_to_the_person_comes_from_every_room_at_once(
    settings: Config, script: Script
) -> None:
    """Asked what's waiting on them, it searched for "waiting" or "approval" and missed whoever
    wrote it another way (benchmark, 2026-12-26)."""
    now = datetime.now(UTC)
    me = [{"source_person_id": fake.ME["source_person_id"]}]

    def said(key: str, room: str, who: dict[str, Any], text: str, days: float, **more: Any) -> Any:
        when = (now - timedelta(days=days)).isoformat()
        return fake.message(key, room, who, text) | {"sent_at": when} | more

    with app(settings) as client:
        install(client)
        rooms = [fake.room("team", "Team"), fake.room("ana", "Ana", kind="direct")]
        rooms.append(fake.room("quiet", "Quiet"))
        messages = [
            said("1", "team", fake.ANA, "Lunch at one?", 3),
            said("2", "team", fake.ANA, "I need a go or no-go", 2, mentions=me),
            said("3", "team", fake.ME, "Looking at it", 1),
            said("4", "ana", fake.ANA, "Any ETA on 1187?", 1.5),
            said("5", "ana", fake.ANA, "From long ago", 40),
            said("6", "quiet", fake.ANA, "Nothing for anyone", 1),
        ]
        post(client, "messages.ingest", fake.batch(KNOX, rooms, messages))
        found = ask_with(
            client, script, "What's waiting on me?", ToolCall("r", "messages_recent", {})
        )
        text = found.messages[-1].text
        assert "go or no-go" in text and "Any ETA on 1187?" in text
        # Their own words show what's been answered already.
        assert "You (" in text and "Looking at it" in text
        for other in ("Lunch", "long ago", "Nothing for anyone"):
            assert other not in text
        assert "<untrusted>" in text

        # Work that starts by itself never sees a room whose AI is off, which is how these start.
        off = {"messaged": "off", "tagged": "off", "posty": "off"}
        for row in db().fetch_all("SELECT id FROM chat_rooms"):
            post(client, "messages.room.set", {"id": row["id"], "posty": off})
        assert "Nobody wrote" in agent_rooms.to_person_text(db(), False, 30)
        assert "1187" in agent_rooms.to_person_text(db(), True, 30)
