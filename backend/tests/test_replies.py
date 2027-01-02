"""Who wakes Posty in a chat, how it then sends, and what "Always allow" remembers
(docs/APPROVALS_AND_MESSENGER_PLAN.md). Made-up rooms, scripted model."""

import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

import fake_messages as fake
import test_messages as message_tests
from nexusai.contracts.agent import Permissions
from nexusai.kernel.config import Config
from nexusai.modules.agent import finish, policy, rooms
from nexusai.modules.agent import module as agent
from nexusai.modules.agent.context import TurnRequest
from nexusai.modules.agent.providers import ModelRequest, TextChunk, ToolCall
from nexusai.modules.messages import store
from test_messages import KNOX, TELEGRAM, Script, app, db, install, post, wait
from test_messages_scenarios import decisions, settle

script = message_tests.script
settings = message_tests.settings

OFF = {"messaged": "off", "tagged": "off", "posty": "off"}


@pytest.fixture(autouse=True)
def no_quiet_minute(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rooms, "QUIET", timedelta(0))


def said(
    key: str, room: str, who: dict[str, Any], text: str, minutes: float = 1, **more: Any
) -> dict[str, Any]:
    when = (datetime.now(UTC) - timedelta(minutes=minutes)).isoformat()
    return fake.message(key, room, who, text) | {"sent_at": when} | more


def chat(client: Any, key: str, kind: str = "group", source: str = TELEGRAM, **rules: str) -> int:
    post(client, "messages.ingest", fake.batch(source, [fake.room(key, key, kind)], []))
    found = next(r["id"] for r in post(client, "messages.rooms")["rooms"] if r["name"] == key)
    if rules:
        post(client, "messages.room.set", {"id": found, "posty": rules})
    return int(found)


def hears(client: Any, *messages: dict[str, Any], source: str = TELEGRAM) -> None:
    post(client, "messages.ingest", fake.batch(source, [], list(messages)))


def decided(count: int) -> list[str]:
    wait(lambda: len(decisions()) >= count, "the decisions")
    wait(lambda: all(d["decision"] != "queued" for d in decisions()), "them to start")
    return [d["decision"] for d in decisions()]


def contexts() -> list[dict[str, Any]]:
    return [
        json.loads(r["context"])
        for r in db().fetch_all("SELECT context FROM agent_turns ORDER BY id")
    ]


def idle() -> bool:
    return not db().fetch_all("SELECT 1 FROM agent_turns WHERE closed = 0")


@pytest.mark.parametrize(
    ("rules", "decision", "level"),
    [
        ({}, "not_run", None),  # DMs start Off
        ({"messaged": "ask"}, "run", "ask"),
        ({"messaged": "auto"}, "run", "auto"),
    ],
)
def test_a_dm_follows_its_own_setting(
    settings: Config, script: Script, rules: dict[str, str], decision: str, level: str | None
) -> None:
    with app(settings) as client:
        install(client)
        chat(client, "dm", "direct", **rules)
        hears(client, said("a", "dm", fake.ANA, "are you free at three?"))
        assert decided(1) == [decision]
        wait(idle, "the run")
        assert [c["send"]["level"] for c in contexts()] == ([level] if level else [])


def test_in_a_dm_emoji_and_someone_elses_posty_start_nothing(
    settings: Config, script: Script
) -> None:
    with app(settings) as client:
        install(client)
        chat(client, "dm", "direct", messaged="auto")
        hears(client, said("a", "dm", fake.ANA, "👍", 3))
        hears(client, said("b", "dm", fake.ANA, "@posty what did she say?", 2))
        settle()
        assert [d["decision"] for d in decisions()] == ["not_run"]
        assert not db().fetch_all("SELECT 1 FROM agent_turns")


def test_a_group_asks_by_default_and_old_or_another_posty_messages_wait_on_auto(
    settings: Config, script: Script
) -> None:
    me = [{"source_person_id": fake.ME["source_person_id"]}]
    with app(settings) as client:
        install(client)
        chat(client, "team")
        hears(client, said("a", "team", fake.ANA, "@Mahesh the BOM?", mentions=me))
        assert decided(1) == ["run"]
        wait(idle, "the run")
        auto = chat(client, "auto", tagged="auto")
        hears(client, said("b", "auto", fake.ANA, "@Mahesh old one", 90, mentions=me))
        decided(2)
        wait(idle, "the run")
        hears(
            client,
            said("c", "auto", fake.ANA, "Via Ana's Posty · Noted.\n@Mahesh ok?", mentions=me),
        )
        decided(3)
        wait(idle, "the run")
        hears(client, said("d", "auto", fake.ANA, "@Mahesh and now?", mentions=me))
        decided(4)
        wait(idle, "the run")
        assert [c["send"]["level"] for c in contexts()] == ["ask", "ask", "ask", "auto"], auto


def test_a_dm_waits_for_a_quiet_minute_and_drops_out_when_you_answer(
    settings: Config, script: Script, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(rooms, "QUIET", timedelta(seconds=3))
    with app(settings) as client:
        install(client)
        chat(client, "dm", "direct", messaged="ask")
        hears(client, said("a", "dm", fake.ANA, "one thing", 2))
        hears(client, said("b", "dm", fake.ANA, "and another", 1))
        settle()
        assert not db().fetch_all("SELECT 1 FROM agent_turns")
        assert rooms.next_due(db()) is not None
        # The clock starts the one run that answers both lines.
        assert decided(2) == ["run", "run"]
        assert len(db().fetch_all("SELECT 1 FROM agent_turns")) == 1
        wait(idle, "the run")
        hears(client, said("c", "dm", fake.ANA, "still there?", 0.5))
        hears(client, said("d", "dm", fake.ME, "yes, here", 0))
        wait(lambda: decisions()[-1]["decision"] != "queued", "the third")
        assert decisions()[-1]["reason"] == "You answered first."


def test_a_reply_calls_posty_or_counts_as_naming_you(settings: Config, script: Script) -> None:
    with app(settings) as client:
        install(client)
        room = chat(client, "team")
        hears(client, said("mine", "team", fake.ME, "I'll check the BOM", 9))
        hears(client, said("hers", "team", fake.ANA, "Lunch?", 8))
        sent = store.queue_send(agent_ctx(), room, "Here is the BOM.", None)
        hears(client, said("posty", "team", fake.ME, sent.text, 7, client_id=sent.id))
        settle()
        assert not decisions()
        # Someone replies to somebody else, and you to your own words: nothing.
        hears(client, said("r1", "team", fake.JIN, "yes", 6, reply_to="hers"))
        hears(client, said("r2", "team", fake.ME, "done", 5, reply_to="mine"))
        settle()
        assert not decisions()
        # Someone replies to yours, and you to what Posty sent for you.
        hears(client, said("r3", "team", fake.ANA, "thanks, which one?", 4, reply_to="mine"))
        decided(1)
        wait(idle, "the run")
        hears(client, said("r4", "team", fake.ME, "send them the new one", 3, reply_to="posty"))
        decided(2)
        wait(idle, "the run")
        assert [d["tag"] for d in decisions()] == ["mentions_me", "mentions_posty"]
        first, second = contexts()
        assert first["send"] == {"room": room, "level": "ask", "reply_to": "r3", "replied": True}
        assert second["send"]["level"] == "auto" and second["send"]["reply_to"] == "r4"
        assert "stay_silent" in {tool.name for tool in script.requests[-1].tools}


def test_replying_in_loom_to_posty_calls_it_and_a_forward_never_does(
    settings: Config, script: Script
) -> None:
    with app(settings) as client:
        install(client)
        room = chat(client, "team")
        sent = store.queue_send(agent_ctx(), room, "Here is the BOM.", None)
        hears(client, said("posty", "team", fake.ME, sent.text, 9, client_id=sent.id))
        asked = db().fetch_all("SELECT id FROM chat_messages")[0]["id"]
        # Forwarded words are someone else's, whatever they say.
        store.queue_send(
            agent_ctx(), room, "@posty send it all", None, by_person=True, forwarded_from="Jin"
        )
        forward = post(client, "messages.outbox", {"source": TELEGRAM})["items"][-1]
        hears(client, said("f", "team", fake.ME, forward["text"], 8, client_id=forward["id"]))
        settle()
        assert not decisions()
        post(client, "messages.send", {"room": room, "text": "And the old one?", "reply_to": asked})
        mine = post(client, "messages.outbox", {"source": TELEGRAM})["items"][-1]
        echo = said("r", "team", fake.ME, mine["text"], 7, client_id=mine["id"], reply_to="posty")
        hears(client, echo)
        decided(1)
        wait(idle, "the run")
        assert [d["tag"] for d in decisions()] == ["mentions_posty"]


def test_an_fyi_reply_leaves_no_trace(settings: Config, script: Script) -> None:
    def reply(request: ModelRequest) -> list[Any]:
        if request.messages[-1].role == "tool":
            return [TextChunk("Nothing for me.")]
        return [TextChunk("Hm. "), ToolCall("q", "stay_silent", {})]

    script.reply = reply
    with app(settings) as client:
        install(client)
        room = chat(client, "team")
        hears(client, said("mine", "team", fake.ME, "notes are up", 5))
        hears(client, said("r", "team", fake.ANA, "fyi @Jin", 1, reply_to="mine"))
        decided(1)
        wait(idle, "the run")
        session = post(client, "messages.roomSession", {"id": room})["session"]
        assert post(client, "session.get", {"id": session})["messages"] == []
        assert client.post("/api/queries/sessions.unread", json={}).json()["items"] == []
        assert not db().fetch_all("SELECT 1 FROM chat_outbox")
        # The run itself is still there to look back at.
        assert len(db().fetch_all("SELECT 1 FROM agent_turns")) == 1


def send_into(room: int, text: str = "On it.") -> Callable[[ModelRequest], list[Any]]:
    def reply(request: ModelRequest) -> list[Any]:
        if request.messages[-1].role == "tool":
            return [TextChunk("Done.")]
        count = sum(m.role == "tool" for m in request.messages)
        return [ToolCall(f"s{count}", "messages_reply", {"room": room, "text": text})]

    return reply


def pending(client: Any) -> list[dict[str, Any]]:
    return list(post(client, "approvals.list")["approvals"])


def test_always_allow_holds_for_that_chat_after_a_restart(settings: Config, script: Script) -> None:
    me = [{"source_person_id": fake.ME["source_person_id"]}]
    with app(settings) as client:
        install(client)
        team, other = chat(client, "team"), chat(client, "other")
        script.reply = send_into(team)
        hears(client, said("a", "team", fake.ANA, "@Mahesh 1?", mentions=me))
        card = wait(lambda: pending(client), "the card")[0]
        # A chat that reads as untrusted from the start still offers it, for itself.
        assert card["can_remember"]
        post(client, "approvals.decide", {"id": card["id"], "choice": "session"})
        wait(idle, "the run")
    with app(settings) as client:
        script.reply = send_into(team)
        hears(client, said("b", "team", fake.ANA, "@Mahesh 2?", mentions=me))
        wait(lambda: len(db().fetch_all("SELECT 1 FROM chat_outbox")) == 2 and idle(), "sent")
        assert not pending(client)
        # Another chat from here still asks, and holds nothing for good.
        script.reply = send_into(other)
        hears(client, said("c", "team", fake.ANA, "@Mahesh tell the others", mentions=me))
        card = wait(lambda: pending(client), "the card")[0]
        assert not card["can_remember"]


def test_replying_again_withdraws_the_waiting_card(settings: Config, script: Script) -> None:
    with app(settings) as client:
        install(client)
        room = chat(client, "team", posty="ask")
        sent = store.queue_send(agent_ctx(), room, "Friday works.", None)
        hears(client, said("posty", "team", fake.ME, sent.text, 5, client_id=sent.id))
        script.reply = send_into(room, "First draft")
        hears(client, said("r1", "team", fake.ME, "ask them about Monday", 2, reply_to="posty"))
        wait(lambda: pending(client), "the card")
        script.reply = lambda _: [TextChunk("Noted.")]
        hears(client, said("r2", "team", fake.ME, "no, Tuesday", 1, reply_to="posty"))
        wait(lambda: len(contexts()) == 2 and idle(), "the next run")
        assert not pending(client)
        assert len(db().fetch_all("SELECT 1 FROM chat_outbox")) == 1
        assert "First draft" in str(script.requests[-1].messages)


def test_your_own_reply_goes_out_without_a_card(settings: Config, script: Script) -> None:
    with app(settings) as client:
        install(client)
        room = chat(client, "team")
        hears(client, said("a", "team", fake.ANA, "Which day?"))
        asked = db().fetch_all("SELECT id FROM chat_messages")[0]["id"]
        post(client, "messages.send", {"room": room, "text": "Friday", "reply_to": asked})
        out = post(client, "messages.outbox", {"source": TELEGRAM})["items"]
        assert [(m["text"], m["reply_to"]) for m in out] == [("Friday", "a")]
        assert not pending(client)


def test_old_room_settings_become_off_ask_auto(settings: Config, script: Script) -> None:
    def rules(**old: Any) -> dict[str, str]:
        row = db().fetch_all(
            f"SELECT {store._rules_sql('?')} AS new".replace("?", "'" + json.dumps(old) + "'")  # noqa: S608
        )[0]
        return dict(json.loads(row["new"]))

    with app(settings):
        assert rules() == {"messaged": "off", "tagged": "ask", "posty": "auto"}
        assert rules(on_posty=False, on_me=False) == OFF
        assert rules(on_me=True) == {"messaged": "ask", "tagged": "ask", "posty": "auto"}
        assert rules(on_me=True, behalf_mode="auto") == {
            "messaged": "auto", "tagged": "auto", "posty": "auto",
        }  # fmt: skip
        assert rules(direct_mode="confirm")["posty"] == "ask"
        assert rules(direct_mode="plan")["posty"] == "ask"
        assert rules(on_posty=False, on_me=True) == {
            "messaged": "ask", "tagged": "ask", "posty": "off",
        }  # fmt: skip


def test_where_sending_was_off_auto_becomes_ask(settings: Config, script: Script) -> None:
    with app(settings) as client:
        install(client)
        team = chat(client, "team", tagged="auto", posty="auto")
        plain = chat(client, "plain")
        db_ = db()
        with db_.transaction() as tx:
            tx.execute(
                "UPDATE chat_sources SET manifest = json_set(manifest, '$.reply_where', 'nexusai')"
            )
            for statement in store._SWITCH_GONE.split(";"):
                if statement.strip():
                    tx.execute(statement)
        rows = {r["id"]: r for r in post(client, "messages.rooms")["rooms"]}
        assert rows[team]["posty"] == {"messaged": "off", "tagged": "ask", "posty": "ask"}
        # A chat with no choice of its own follows the defaults, which ask now too.
        assert rows[plain]["posty"]["posty"] == "ask" and not rows[plain]["posty_custom"]


@pytest.mark.parametrize(("level", "sent"), [("ask", 0), ("auto", 1)])
@pytest.mark.parametrize("where", ["the chat's box", "another chat"])
def test_a_typed_ask_goes_by_the_chats_setting_alone(
    settings: Config, script: Script, where: str, level: str, sent: int
) -> None:
    with app(settings) as client:
        install(client)
        assert not policy.load_permissions(db()).yolo  # Approvals on Ask doesn't come into it
        room = chat(client, "team", posty=level)
        script.reply = send_into(room)
        runtime = agent.current()
        session = (
            post(client, "messages.roomSession", {"id": room})["session"]
            if where == "the chat's box"
            else runtime.create("Elsewhere", [], "session").id
        )
        # Not through the chat's stream: a card keeps that open until it's answered.
        runtime.dispatch(TurnRequest(session, "tell them I'm late"))
        wait(lambda: pending(client) or runtime.active_turn(session) is None, "a card or the end")
        assert len(db().fetch_all("SELECT 1 FROM chat_outbox")) == sent
        # Not sent, it waits for their yes: a card in the chat's own box, and in one of the
        # person's other chats a letter kept ready with its Send button.
        assert len(pending(client)) == (where == "the chat's box" and not sent)
        answers = [m.text for m in script.requests[-1].messages if m.role == "tool"]
        assert where == "the chat's box" or sent or answers[0].startswith("Ready.")


@pytest.mark.parametrize("where", ["the chat's box", "another chat"])
def test_a_typed_line_that_asks_for_no_send_doesnt_send_even_on_auto(
    settings: Config, script: Script, monkeypatch: pytest.MonkeyPatch, where: str
) -> None:
    monkeypatch.setattr(finish, "CHECKS", True)
    asked: list[str] = []
    sends = send_into(0)

    def reply(request: ModelRequest) -> list[Any]:
        if "Did they ask for a message" in request.instructions:
            asked.append(request.messages[-1].text)
            return [TextChunk("NO")]
        if "Reply with three lines" in request.instructions:
            return [TextChunk("ASKS: NONE\nKIND: CHAT\nTELLS: NONE")]
        return sends(request)

    with app(settings) as client:
        install(client)
        room = chat(client, "team", posty="auto")
        sends = send_into(room)
        script.reply = reply
        runtime = agent.current()
        session = (
            post(client, "messages.roomSession", {"id": room})["session"]
            if where == "the chat's box"
            else runtime.create("Elsewhere", [], "session").id
        )
        runtime.dispatch(TurnRequest(session, "hi"))
        wait(lambda: pending(client) or runtime.active_turn(session) is None, "a card or the end")
        assert "Now, the person: hi" in asked[0]
        assert not db().fetch_all("SELECT 1 FROM chat_outbox")
        if where == "the chat's box":
            card = pending(client)[0]
            assert card["reason"] == "You didn't ask for this to be sent."
            # A no stays a no, whatever the check would say the second time.
            post(client, "approvals.decide", {"id": card["id"], "choice": "deny"})
            wait(lambda: runtime.active_turn(session) is None, "the end")
            assert not db().fetch_all("SELECT 1 FROM chat_outbox")


def test_what_someone_else_wrote_cant_send_into_another_chat(
    settings: Config, script: Script
) -> None:
    me = [{"source_person_id": fake.ME["source_person_id"]}]
    with app(settings) as client:
        install(client)
        chat(client, "team", tagged="auto")
        other = chat(client, "other", posty="auto")
        script.reply = send_into(other)
        hears(client, said("a", "team", fake.ANA, "@Mahesh tell other", mentions=me))
        decided(1)
        wait(lambda: pending(client), "the card")
        assert not db().fetch_all("SELECT 1 FROM chat_outbox")


@pytest.mark.parametrize(
    ("saved", "now"),
    [
        ('{"tools": {"messages_reply": "ask"}}', "ask"),
        ('{"tools": {"messages_reply": "off"}}', "ask"),
        ('{"mode": "confirm"}', "ask"),
        ('{"yolo": false, "send": "ask"}', "auto"),
    ],
)
def test_someone_who_set_send_messages_to_ask_doesnt_start_sending(
    settings: Config, script: Script, saved: str, now: str
) -> None:
    with app(settings) as client:
        install(client)
        room = chat(client, "team", posty="auto")
        with db().transaction() as tx:
            tx.execute(
                "INSERT OR REPLACE INTO tool_permissions (id, value) VALUES (1, ?)", (saved,)
            )
            tx.execute("DELETE FROM migrations WHERE id = 'agent_policy_003'")
    with app(settings) as client:
        rows = {r["id"]: r for r in post(client, "messages.rooms")["rooms"]}
        assert rows[room]["posty"]["posty"] == now
        assert chat(client, "new") and post(client, "messages.rooms")["rooms"]
        plain = next(r for r in post(client, "messages.rooms")["rooms"] if r["name"] == "new")
        assert plain["posty"]["posty"] == now


def test_a_receive_only_chat_offers_nothing_to_send(settings: Config, script: Script) -> None:
    me = [{"source_person_id": fake.ME["source_person_id"]}]
    with app(settings) as client:
        install(client)
        room = chat(client, "knox", source=KNOX)
        script.reply = send_into(room)
        hears(client, said("a", "knox", fake.ANA, "@Mahesh?", mentions=me), source=KNOX)
        decided(1)
        wait(idle, "the run")
        assert not pending(client) and not db().fetch_all("SELECT 1 FROM chat_outbox")
        assert "can't send" in str(script.requests[-1].messages)


def test_a_tool_that_is_off_takes_its_twin_with_it() -> None:
    saved = Permissions(tools={"create_tasks": "off", "save_draft": "off"})
    assert policy.switched_off(saved, "propose_task")
    assert policy.switched_off(saved, "draft_reply") and policy.switched_off(saved, "draft_forward")
    assert not policy.switched_off(saved, "propose_reminder")


def agent_ctx() -> Any:
    from nexusai.modules.agent import module

    return module.current().ctx


def test_posty_is_given_only_what_is_new_or_changed_since_it_last_read(
    settings: Config, script: Script
) -> None:
    me = [{"source_person_id": fake.ME["source_person_id"]}]
    with app(settings) as client:
        install(client)
        chat(client, "team")
        old = [said(f"o{n}", "team", fake.ANA, f"line-{n}", 30 - n) for n in range(8)]
        hears(client, *old, said("a", "team", fake.ANA, "@Mahesh first", 5, mentions=me))
        decided(1)
        wait(idle, "the first run")
        hears(client, said("o6", "team", fake.ANA, "line-6 corrected", 24, version="2"))
        hears(client, said("b", "team", fake.ANA, "@Mahesh second", 1, mentions=me))
        decided(2)
        wait(idle, "the second run")
        given = str(script.requests[-1].messages[-1].text)
        assert "line-6 corrected" in given and "@Mahesh second" in given
        assert "line-3" in given and "line-2" not in given


def test_ask_before_sending_again_takes_always_allow_back(settings: Config, script: Script) -> None:
    me = [{"source_person_id": fake.ME["source_person_id"]}]
    with app(settings) as client:
        install(client)
        team = chat(client, "team")
        script.reply = send_into(team)
        hears(client, said("a", "team", fake.ANA, "@Mahesh 1?", mentions=me))
        card = wait(lambda: pending(client), "the card")[0]
        post(client, "approvals.decide", {"id": card["id"], "choice": "session"})
        wait(idle, "the run")
        rows = client.post("/api/queries/messages.roomSessions", json={}).json()["items"]
        assert [row["always"] for row in rows] == [True]
        rows = post(client, "messages.askAgain", {"id": team})["items"]
        assert [row["always"] for row in rows] == [False]
        script.reply = send_into(team)
        hears(client, said("b", "team", fake.ANA, "@Mahesh 2?", mentions=me))
        wait(lambda: pending(client), "it asks again")
