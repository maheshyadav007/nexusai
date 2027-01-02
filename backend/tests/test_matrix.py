"""Matrix wire-format events, persisted source DB, exact identities, cursors and live deltas."""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx
import pytest
from fastapi.testclient import TestClient

import matrix_demo
from nexusai.api.app import create_app
from nexusai.kernel.config import Config
from nexusai.modules.agent import module as agent
from nexusai.modules.messages import matrix, store
from test_messages import post, wait
from test_messages import script as script  # the fake model, as a fixture


class MatrixTransport(httpx.BaseTransport):
    """HTTP transport into the standalone Matrix service, never into NexusAI's ingest API."""

    def __init__(self, server: TestClient):
        self.server = server
        self.paths: list[str] = []

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        self.paths.append(str(request.url.path))
        response = self.server.request(
            request.method, str(request.url), headers=request.headers, content=request.content
        )
        return httpx.Response(
            response.status_code,
            headers=response.headers,
            content=response.content,
            request=request,
        )


@pytest.fixture
def matrix_fixture(tmp_path: Path) -> Iterator[Any]:
    root = tmp_path / "matrix-source"
    database = matrix_demo.MatrixDB(root / "matrix.db")
    scenarios = matrix_demo.seed(database, root, "mahesh.yadav", 8462)
    handoff = matrix.Handoff.read(root / "handoff.json")
    with TestClient(matrix_demo.create_matrix_app(database)) as server:
        transport = MatrixTransport(server)
        yield database, scenarios, handoff, transport
    database.db.close()


def reader_for(config: Config, fixture: Any) -> matrix.MatrixReader:
    return matrix.MatrixReader(agent.current().ctx, fixture[2], fixture[3])


def test_matrix_service_uses_database_and_bearer_identity(matrix_fixture: Any) -> None:
    database, scenarios, handoff, transport = matrix_fixture
    assert len(scenarios["rooms"]) == 22
    assert scenarios["messages"] == 1099
    assert transport.server.get("/_matrix/client/v3/account/whoami").status_code == 401
    token = Path(handoff.person_access_token_file).read_text()
    response = transport.server.get(
        "/_matrix/client/v3/account/whoami", headers={"authorization": f"Bearer {token}"}
    )
    assert response.json()["user_id"] == "@mahesh.yadav:nexus.local"
    assert database.rows("SELECT COUNT(*) FROM events")[0][0] > 1099
    # Token text is absent from the persistent token table.
    assert token not in database.rows("SELECT hash FROM tokens")[0][0]


def test_initial_sync_backfills_all_rooms_and_uses_exact_ids(
    config: Config, matrix_fixture: Any
) -> None:
    with TestClient(create_app(config), base_url="http://127.0.0.1:4100") as app_client:
        reader = reader_for(config, matrix_fixture)
        try:
            reader.sync_once()
            refused = app_client.post(
                "/api/commands/messages.ingest", json={"source": reader.source, "messages": []}
            )
            assert refused.status_code == 409
            db = agent.current().db
            assert db.fetch_all("SELECT COUNT(*) FROM chat_rooms")[0][0] == 22
            assert db.fetch_all("SELECT COUNT(*) FROM chat_messages")[0][0] == 1099
            assert any(path.endswith("/messages") for path in matrix_fixture[3].paths)
            rows = db.fetch_all(
                "SELECT m.* FROM chat_messages m JOIN chat_rooms r ON r.id=m.room WHERE r.source_room_id = ? ORDER BY m.id",
                (matrix_fixture[1]["rooms"]["identity/checks"],),
            )
            assert len(rows) == 3
            assert all(not row["from_me"] for row in rows)
            assert "mentions_me" not in json.loads(rows[0]["tags"])
            assert "mentions_me" not in json.loads(rows[1]["tags"])
            assert rows[1]["sender_name"] == "Mahesh Yadav"
            assert rows[1]["sender_id"] == "@mahesh.kumar:nexus.local"
            assert json.loads(rows[2]["tags"]) == ["mentions_me"]
            mine = db.fetch_all("SELECT sender_id FROM chat_messages WHERE from_me=1")
            assert len(mine) > 100
            assert {row[0] for row in mine} == {"@mahesh.yadav:nexus.local"}
            # Replaying an initial sync does not create any duplicated messages.
            with db.transaction() as tx:
                tx.execute("UPDATE matrix_sync SET next_batch=NULL")
            reader.sync_once()
            assert db.fetch_all("SELECT COUNT(*) FROM chat_messages")[0][0] == 1099
        finally:
            reader.http.close()


def test_incremental_send_edit_reactions_redaction_and_restart(
    config: Config, matrix_fixture: Any
) -> None:
    database, scenarios, _, _ = matrix_fixture
    with TestClient(create_app(config), base_url="http://127.0.0.1:4100"):
        reader = reader_for(config, matrix_fixture)
        room = scenarios["rooms"]["identity/checks"]
        path = f"/_matrix/client/v3/rooms/{quote(room, safe='')}/send/m.room.message/one"
        try:
            reader.sync_once()
            first = reader.http.put(
                path,
                json={"msgtype": "m.text", "body": "A new DB-backed request", "m.mentions": {}},
            ).json()["event_id"]
            assert (
                reader.http.put(
                    path, json={"msgtype": "m.text", "body": "Duplicate transaction"}
                ).json()["event_id"]
                == first
            )
            reader.sync_once()
            db = agent.current().db
            row = db.fetch_all("SELECT * FROM chat_messages WHERE source_message_id=?", (first,))[0]
            assert row["from_me"] == 1 and row["text"] == "A new DB-backed request"
            sender = "@mahesh.yadav:nexus.local"
            edit = database.add(
                room,
                sender,
                "m.room.message",
                {
                    "msgtype": "m.text",
                    "body": "* revised",
                    "m.new_content": {
                        "msgtype": "m.text",
                        "body": "Revised in Matrix",
                        "m.mentions": {},
                    },
                    "m.relates_to": {"rel_type": "m.replace", "event_id": first},
                },
            )
            reaction = database.add(
                room,
                "@ana.kim:nexus.local",
                "m.reaction",
                {"m.relates_to": {"rel_type": "m.annotation", "event_id": first, "key": "👍"}},
            )
            reader.sync_once()
            row = db.fetch_all("SELECT * FROM chat_messages WHERE source_message_id=?", (first,))[0]
            assert row["text"] == "Revised in Matrix"
            assert (
                json.loads(row["reactions"])[0]["by"]["source_person_id"] == "@ana.kim:nexus.local"
            )
            # Another user cannot replace the owner's message, even if a malformed bridge emits it.
            database.add(
                room,
                "@mahesh.kumar:nexus.local",
                "m.room.message",
                {
                    "m.new_content": {"body": "Forged"},
                    "m.relates_to": {"rel_type": "m.replace", "event_id": first},
                },
            )
            database.add(room, sender, "m.room.redaction", {"redacts": reaction})
            database.add(room, sender, "m.room.redaction", {"redacts": edit})
            reader.sync_once()
            row = db.fetch_all("SELECT * FROM chat_messages WHERE source_message_id=?", (first,))[0]
            assert row["text"] == "A new DB-backed request"
            assert json.loads(row["reactions"]) == []
            reader.mark_read(room, first)
            reader.sync_once()
            assert (
                db.fetch_all("SELECT seen FROM chat_messages WHERE source_message_id=?", (first,))[
                    0
                ][0]
                == 1
            )
            cursor = db.fetch_all("SELECT next_batch FROM matrix_sync")[0][0]
            reader.http.close()
            reader = reader_for(config, matrix_fixture)
            assert reader.sync_once() == cursor
            database.add(room, sender, "m.room.redaction", {"redacts": first})
            reader.sync_once()
            assert db.fetch_all(
                "SELECT deleted_at FROM chat_messages WHERE source_message_id=?", (first,)
            )[0][0]
            assert db.fetch_all("SELECT COUNT(*) FROM chat_messages")[0][0] == 1100
        finally:
            reader.http.close()


def test_failed_import_does_not_advance_sync_cursor(
    config: Config, matrix_fixture: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    with TestClient(create_app(config), base_url="http://127.0.0.1:4100"):
        reader = reader_for(config, matrix_fixture)
        try:
            original = store.ingest

            def failed(*args: Any, **kwargs: Any) -> Any:
                raise RuntimeError("Interrupted before cursor commit")

            monkeypatch.setattr(store, "ingest", failed)
            with pytest.raises(RuntimeError):
                reader.sync_once()
            assert agent.current().db.fetch_all("SELECT next_batch FROM matrix_sync")[0][0] is None
            monkeypatch.setattr(store, "ingest", original)
            reader.sync_once()
            assert agent.current().db.fetch_all("SELECT COUNT(*) FROM chat_messages")[0][0] == 1099
        finally:
            reader.http.close()


def test_token_identity_mismatch_and_nonlocal_handoffs_are_rejected(
    config: Config, matrix_fixture: Any, tmp_path: Path
) -> None:
    with TestClient(create_app(config), base_url="http://127.0.0.1:4100"):
        _, _, handoff, transport = matrix_fixture
        impostor = handoff.model_copy(update={"person_user_id": "@mahesh.kumar:nexus.local"})
        reader = matrix.MatrixReader(agent.current().ctx, impostor, transport)
        try:
            with pytest.raises(ValueError, match="does not belong"):
                reader.sync_once()
            assert not agent.current().db.fetch_all("SELECT 1 FROM chat_sources")
        finally:
            reader.http.close()
    for url in (
        "https://example.com",
        "http://127.0.0.1@evil.example",
        "http://127.0.0.1:8462/path",
    ):
        path = tmp_path / "bad-handoff.json"
        path.write_text(handoff.model_copy(update={"homeserver_url": url}).model_dump_json())
        with pytest.raises(ValueError, match="loopback"):
            matrix.Handoff.read(path)


def test_members_and_verified_mention_counts(config: Config, matrix_fixture: Any) -> None:
    database, scenarios, _, _ = matrix_fixture
    with TestClient(create_app(config), base_url="http://127.0.0.1:4100") as client:
        reader = reader_for(config, matrix_fixture)
        try:
            reader.sync_once()
            db = agent.current().db
            for room in db.fetch_all("SELECT id FROM chat_rooms"):
                store.mark_read(agent.current().ctx, room["id"])
            matrix_room = scenarios["rooms"]["identity/checks"]
            owner = "@mahesh.yadav:nexus.local"
            posty = "@posty:nexus.local"
            other = "@mahesh.kumar:nexus.local"
            both = database.add(
                matrix_room,
                other,
                "m.room.message",
                {
                    "msgtype": "m.text",
                    "body": f"{owner} {posty} please check",
                    "m.mentions": {"user_ids": [owner, posty, owner]},
                },
            )
            database.add(
                matrix_room,
                other,
                "m.room.message",
                {
                    "msgtype": "m.text",
                    "body": f"{posty} review this",
                    "m.mentions": {"user_ids": [posty]},
                },
            )
            database.add(
                matrix_room,
                other,
                "m.room.message",
                {
                    "msgtype": "m.text",
                    "body": "@mahesh.yadav @posty Mahesh Yadav",
                    "m.mentions": {},
                },
            )
            database.add(
                matrix_room,
                owner,
                "m.room.message",
                {
                    "msgtype": "m.text",
                    "body": "My own message",
                    "m.mentions": {"user_ids": [owner]},
                },
            )
            reader.sync_once()
            response = client.post("/api/queries/messages.summary", json={})
            assert response.status_code == 200
            assert response.json() == {"mentions": 2, "mentions_me": 1, "mentions_posty": 2}
            room_id = db.fetch_all(
                "SELECT id FROM chat_rooms WHERE source_room_id = ?", (matrix_room,)
            )[0][0]
            view = client.post("/api/queries/messages.room", json={"id": room_id}).json()
            members = {member["source_person_id"]: member for member in view["members"]}
            assert owner in members and other in members
            assert members[other]["display_name"] == "Mahesh Yadav"
            message = next(
                message for message in view["messages"] if message["source_message_id"] == both
            )
            assert {ref["source_person_id"] for ref in message["mentions"]} == {owner, posty}
            assert len(message["mentions"]) == 2
            assert view["room"]["mentions_posty"] == 2
            database.add(matrix_room, other, "m.room.redaction", {"redacts": both})
            reader.sync_once()
            assert client.post("/api/queries/messages.summary", json={}).json() == {
                "mentions": 1,
                "mentions_me": 0,
                "mentions_posty": 1,
            }
            client.post("/api/commands/messages.read", json={"id": room_id})
            assert client.post("/api/queries/messages.summary", json={}).json() == {
                "mentions": 0,
                "mentions_me": 0,
                "mentions_posty": 0,
            }
        finally:
            reader.http.close()


def wait_for(check: Any, seconds: float = 5) -> None:
    import time

    deadline = time.monotonic() + seconds
    while not check():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.05)


def test_encrypted_room_is_skipped_and_the_rest_still_sync(
    config: Config, matrix_fixture: Any
) -> None:
    database, scenarios, _, _ = matrix_fixture
    room = scenarios["rooms"]["identity/checks"]
    database.add(
        room,
        "@mahesh.yadav:nexus.local",
        "m.room.encryption",
        {"algorithm": "m.megolm.v1.aes-sha2"},
        state_key="",
    )
    with TestClient(create_app(config), base_url="http://127.0.0.1:4100"):
        reader = reader_for(config, matrix_fixture)
        try:
            assert reader.sync_once()
            db = agent.current().db
            assert db.fetch_all("SELECT next_batch FROM matrix_sync")[0][0]
            assert not db.fetch_all("SELECT 1 FROM chat_rooms WHERE source_room_id=?", (room,))
            assert db.fetch_all("SELECT COUNT(*) FROM chat_rooms")[0][0] == 21
        finally:
            reader.http.close()


def test_send_goes_to_matrix_once_and_its_echo_marks_it_sent(
    config: Config, matrix_fixture: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, scenarios, _, transport = matrix_fixture
    with TestClient(create_app(config), base_url="http://127.0.0.1:4100"):
        reader = reader_for(config, matrix_fixture)
        monkeypatch.setitem(matrix._readers, reader.source, reader)
        try:
            reader.sync_once()
            ctx = agent.current().ctx
            db = ctx.bus.db
            room = db.fetch_all(
                "SELECT id FROM chat_rooms WHERE source_room_id=?",
                (scenarios["rooms"]["identity/checks"],),
            )[0]["id"]
            before = db.fetch_all("SELECT COUNT(*) FROM chat_messages")[0][0]
            outgoing = store.queue_send(
                ctx, room, store.posty_tagged("Build passed.", "Posty"), None
            )
            wait_for(
                lambda: any("/send/m.room.message/" + outgoing.id in p for p in transport.paths)
            )
            # The server answered (not just got the request): its echo is in the next sync.
            wait_for(
                lambda: db.fetch_all(
                    "SELECT 1 FROM chat_outbox WHERE id=? AND waiting_since IS NOT NULL",
                    (outgoing.id,),
                )
            )
            reader.sync_once()
            row = db.fetch_all("SELECT * FROM chat_messages WHERE client_id=?", (outgoing.id,))[0]
            assert row["from_me"] == 1
            assert row["text"].startswith("Via Posty · ") and row["text"].endswith(
                "\nBuild passed."
            )
            assert json.loads(row["tags"]) == ["from_me"]  # its own echo never asks Posty
            assert store.outbox(db, reader.source)[0].status == "sent"
            # A retry is the same Matrix transaction: still one message.
            reader.send(outgoing)
            reader.sync_once()
            assert db.fetch_all("SELECT COUNT(*) FROM chat_messages")[0][0] == before + 1
        finally:
            reader.http.close()


def test_send_without_a_connection_is_marked_failed(
    config: Config, matrix_fixture: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, scenarios, _, _ = matrix_fixture
    with TestClient(create_app(config), base_url="http://127.0.0.1:4100"):
        reader = reader_for(config, matrix_fixture)
        try:
            reader.sync_once()
            ctx = agent.current().ctx
            room = ctx.bus.db.fetch_all(
                "SELECT id FROM chat_rooms WHERE source_room_id=?",
                (scenarios["rooms"]["identity/checks"],),
            )[0]["id"]
            monkeypatch.setattr(matrix, "_readers", {})
            outgoing = store.queue_send(ctx, room, "Hello", None)
            event = matrix.AppEvent.model_construct(payload=outgoing.model_dump())
            with pytest.raises(RuntimeError):
                matrix.deliver(ctx, event)
            assert store.outbox(ctx.bus.db, reader.source)[0].status == "failed"
        finally:
            reader.http.close()


def test_switches_survive_restart_and_opening_a_room_survives_matrix_down(
    config: Config, matrix_fixture: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from nexusai.contracts.messages import MarkRoomRead
    from nexusai.modules.messages import module as messages

    with TestClient(create_app(config), base_url="http://127.0.0.1:4100"):
        reader = reader_for(config, matrix_fixture)
        try:
            reader.sync_once()
            ctx = agent.current().ctx
            saved = store.source_of(ctx.bus.db, reader.source)
            assert saved is not None and saved.reply_where == "nexusai"
            assert saved.settings.get("posty_tag", True) is True and "send" in saved.capabilities
            store.save_source(
                ctx,
                saved.model_copy(
                    update={
                        "reply_where": "source",
                        "settings": {**saved.settings, "posty_tag": False},
                    }
                ),
            )
            reader.http.close()
            reader = reader_for(config, matrix_fixture)
            reader.sync_once()
            kept = store.source_of(ctx.bus.db, reader.source)
            assert kept is not None and kept.reply_where == "source"
            assert kept.settings["posty_tag"] is False

            def down(*_: Any) -> None:
                raise httpx.ConnectError("homeserver down")

            monkeypatch.setattr(matrix, "mark_read", down)
            room = ctx.bus.db.fetch_all("SELECT id FROM chat_rooms LIMIT 1")[0]["id"]
            messages.mark_read(MarkRoomRead(id=room), ctx)
            assert (
                ctx.bus.db.fetch_all(
                    "SELECT COUNT(*) FROM chat_messages WHERE room=? AND seen=0", (room,)
                )[0][0]
                == 0
            )
        finally:
            reader.http.close()


@pytest.mark.parametrize("mode", ["auto", "ask", "off"])
def test_a_mention_in_a_matrix_room_sends_as_the_mode_allows(
    config: Config,
    matrix_fixture: Any,
    monkeypatch: pytest.MonkeyPatch,
    script: Any,  # noqa: F811
    mode: str,
) -> None:
    """The whole path: @posty in the room → a run → messages_reply → (approval on Ask) → Matrix
    → its echo marks it sent. Off starts nothing."""
    import re

    from nexusai.modules.agent.providers import ModelRequest, TextChunk, ToolCall

    database, scenarios, _, transport = matrix_fixture
    matrix_room = scenarios["rooms"]["identity/checks"]

    def reply(request: ModelRequest) -> list[object]:
        if request.messages[-1].role == "tool":
            return [TextChunk("Done.")]
        room = int(re.search(r"Message room (\d+)", request.messages[-1].text).group(1))  # type: ignore[union-attr]
        return [ToolCall("r", "messages_reply", {"room": room, "text": "BOM due Friday."})]

    script.reply = reply
    with TestClient(create_app(config), base_url="http://127.0.0.1:4100") as client:
        reader = reader_for(config, matrix_fixture)
        monkeypatch.setitem(matrix._readers, reader.source, reader)
        try:
            reader.sync_once()
            db = agent.current().db
            page = client.post(
                "/api/commands/messages.messenger.set",
                json={
                    "source": reader.source,
                    "defaults": {"posty": mode},
                },
            ).json()["messenger"]
            assert page["defaults"]["posty"] == mode
            database.add(
                matrix_room,
                "@mahesh.yadav:nexus.local",
                "m.room.message",
                {
                    "msgtype": "m.text",
                    "body": "@posty tell them the BOM date",
                    "m.mentions": {"user_ids": ["@posty:nexus.local"]},
                },
            )
            reader.sync_once()
            room = db.fetch_all("SELECT id FROM chat_rooms WHERE source_room_id=?", (matrix_room,))[
                0
            ]["id"]
            if mode == "off":
                wait_for(
                    lambda: bool(
                        db.fetch_all(
                            "SELECT 1 FROM agent_room_decisions WHERE decision = 'not_run'"
                        )
                    )
                )
                assert not db.fetch_all("SELECT 1 FROM agent_turns")
                assert not store.outbox(db, reader.source)
                return
            session = wait_for_value(
                lambda: db.fetch_all(
                    "SELECT session FROM agent_room_sessions WHERE room=?", (room,)
                )
            )[0]["session"]
            runtime = agent.current()
            if mode == "ask":
                approval = wait_for_value(
                    lambda: client.post("/api/queries/approvals.list", json={}).json()["approvals"]
                )[0]
                assert approval["detail"].startswith("Via Mahesh's Posty · ")
                assert not store.outbox(db, reader.source)  # nothing goes before the yes
                client.post(
                    "/api/commands/approvals.decide", json={"id": approval["id"], "choice": "once"}
                ).raise_for_status()
            wait_for(
                lambda: (
                    runtime.active_turn(session) is None
                    and bool(
                        db.fetch_all(
                            "SELECT 1 FROM agent_turns WHERE session=? AND closed=1", (session,)
                        )
                    )
                )
            )
            sent = store.outbox(db, reader.source)
            wait_for(
                lambda: any("/send/m.room.message/" + sent[0].id in p for p in transport.paths)
            )
            reader.sync_once()
            assert store.outbox(db, reader.source)[0].status == "sent"
            echo = db.fetch_all("SELECT text FROM chat_messages WHERE client_id=?", (sent[0].id,))
            assert echo[0]["text"].endswith("\nBOM due Friday.")
            if mode == "auto":
                assert client.post("/api/queries/approvals.list", json={}).json()["approvals"] == []
        finally:
            reader.http.close()


def test_room_defaults_live_in_one_place_and_rooms_keep_only_their_own_choice(
    config: Config, matrix_fixture: Any
) -> None:
    with TestClient(create_app(config), base_url="http://127.0.0.1:4100") as client:
        reader = reader_for(config, matrix_fixture)
        try:
            reader.sync_once()
            db = agent.current().db
            rows = db.fetch_all(
                "SELECT id FROM chat_rooms WHERE source=? ORDER BY id", (reader.source,)
            )
            first, second = rows[0]["id"], rows[1]["id"]
            assert (
                db.fetch_all("SELECT COUNT(*) FROM chat_rooms WHERE posty_rules IS NOT NULL")[0][0]
                == 0
            )
            own = {"messaged": "auto", "tagged": "off", "posty": "ask"}
            room = client.post(
                "/api/commands/messages.room.set", json={"id": first, "posty": own}
            ).json()["room"]
            assert room["posty"] == own and room["posty_custom"]
            changed = {"messaged": "ask", "tagged": "auto", "posty": "ask"}
            page = client.post(
                "/api/commands/messages.messenger.set",
                json={"source": reader.source, "defaults": changed},
            ).json()["messenger"]
            assert [r["id"] for r in page["custom_rooms"]] == [first]

            def view(r: int) -> Any:
                return client.post("/api/queries/messages.room", json={"id": r}).json()["room"]

            assert view(second)["posty"] == changed and not view(second)["posty_custom"]
            assert view(first)["posty"] == own
            # Choosing what the defaults say is no choice of its own; so is Reset.
            client.post("/api/commands/messages.room.set", json={"id": second, "posty": changed})
            assert not view(second)["posty_custom"]
            client.post(
                "/api/commands/messages.room.set",
                json={"id": first, "reset": ["posty"]},
            )
            assert view(first)["posty"] == changed and not view(first)["posty_custom"]
            # A restart keeps the person's choices on the source.
            reader.http.close()
            reader = reader_for(config, matrix_fixture)
            reader.sync_once()
            page = client.post("/api/queries/messages.messenger", json={}).json()["messenger"]
            assert page["defaults"] == changed and page["custom_rooms"] == []
            bad = client.post(
                "/api/commands/messages.messenger.set",
                json={"source": reader.source, "defaults": {**changed, "posty": "nope"}},
            )
            assert bad.status_code == 422
        finally:
            reader.http.close()


def test_retry_sends_a_failed_message_again_as_the_same_message(
    config: Config, matrix_fixture: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, scenarios, _, transport = matrix_fixture
    with TestClient(create_app(config), base_url="http://127.0.0.1:4100") as client:
        reader = reader_for(config, matrix_fixture)
        try:
            reader.sync_once()
            ctx = agent.current().ctx
            room = ctx.bus.db.fetch_all(
                "SELECT id FROM chat_rooms WHERE source_room_id=?",
                (scenarios["rooms"]["identity/checks"],),
            )[0]["id"]
            monkeypatch.setattr(matrix, "_readers", {})
            outgoing = store.queue_send(ctx, room, "Hello again", None)
            with pytest.raises(RuntimeError):
                matrix.deliver(ctx, matrix.AppEvent.model_construct(payload=outgoing.model_dump()))
            page = client.post("/api/queries/messages.messenger", json={}).json()["messenger"]
            assert [f["id"] for f in page["failed"]] == [outgoing.id]
            monkeypatch.setitem(matrix._readers, reader.source, reader)
            page = client.post(
                "/api/commands/messages.outbox.retry", json={"id": outgoing.id}
            ).json()
            assert page["messenger"]["failed"] == []
            wait_for(
                lambda: any("/send/m.room.message/" + outgoing.id in p for p in transport.paths)
            )
            reader.sync_once()
            assert store.outbox(ctx.bus.db, reader.source)[0].status == "sent"
            again = client.post("/api/commands/messages.outbox.retry", json={"id": outgoing.id})
            assert again.status_code == 404
        finally:
            reader.http.close()


def wait_for_value(get: Any, seconds: float = 10) -> Any:
    found: list[Any] = []
    wait_for(lambda: found.append(get()) or found[-1], seconds)
    return found[-1]


def room_row_of(db: Any, matrix_room: str) -> Any:
    found = db.fetch_all("SELECT * FROM chat_rooms WHERE source_room_id=?", (matrix_room,))[0]
    return store.room_row(db, found, {s.id: s for s in store.sources(db)})


def test_room_kind_read_only_rooms_and_profiles_come_from_matrix_state(
    config: Config, matrix_fixture: Any
) -> None:
    database, scenarios, handoff, _ = matrix_fixture
    rooms = scenarios["rooms"]
    owner = handoff.person_user_id
    # A DM without a name, known only by having two members: called by the other person.
    database.db.execute("INSERT INTO rooms VALUES ('!pair:nexus.local')")
    for user, name in ((owner, "Mahesh Yadav"), ("@ana:nexus.local", "Ana Silva")):
        content: dict[str, Any] = {"membership": "join", "displayname": name}
        if user != owner:
            content[matrix.PROFILE] = {
                "email": "ana@company.example",
                "department": "Sync platform",
                "dept_code": "SP-42",
                "role": "Lead",
                "company": "Company",
                "location": "Bangalore",
                "employee_id": "E1234",
                "nickname": "Ana",
                "user_type": "human",
                "unknown": "dropped",
            }
            content["m.tz"] = "Asia/Kolkata"
        database.add("!pair:nexus.local", owner, "m.room.member", content, state_key=user)
    # The bridge saying it outright wins over everything else.
    database.add(
        rooms["developer/sync-dev"],
        owner,
        "com.nexusai.room_kind",
        {"kind": "channel"},
        state_key="",
    )
    with TestClient(create_app(config), base_url="http://127.0.0.1:4100"):
        reader = reader_for(config, matrix_fixture)
        try:
            reader.sync_once()
            ctx = agent.current().ctx
            db = ctx.bus.db
            dm = room_row_of(db, rooms["developer/dm-arjun"])
            assert (dm.kind, dm.can_send) == ("direct", True)
            assert room_row_of(db, rooms["developer/release-42"]).kind == "channel"
            assert room_row_of(db, rooms["developer/sync-dev"]).kind == "channel"
            assert room_row_of(db, rooms["developer/incident"]).kind == "group"
            pair = room_row_of(db, "!pair:nexus.local")
            assert (pair.kind, pair.name) == ("direct", "Ana Silva")
            # Bots post in CI notifications, the person can't: read only, a channel.
            ci = room_row_of(db, rooms["developer/ci"])
            assert (ci.kind, ci.can_send) == ("channel", False)
            with pytest.raises(matrix.CommandError) as refused:
                store.queue_send(ctx, ci.id, "Hello", None)
            assert refused.value.code == "messages.read_only"
            assert "read only" in __import__(
                "nexusai.modules.agent.rooms", fromlist=["context_text"]
            ).context_text(db, ci.id)
            ana = db.fetch_all(
                "SELECT * FROM chat_people WHERE source=? AND source_person_id='@ana:nexus.local'",
                (reader.source,),
            )[0]
            assert (ana["email"], ana["department"], ana["title"], ana["is_bot"]) == (
                "ana@company.example",
                "Sync platform",
                "Lead",
                0,
            )
            assert json.loads(ana["meta"]) == {
                "dept_code": "SP-42",
                "company": "Company",
                "location": "Bangalore",
                "employee_id": "E1234",
                "nickname": "Ana",
                "timezone": "Asia/Kolkata",
            }
        finally:
            reader.http.close()


def test_a_send_with_no_echo_fails_after_five_minutes_and_retry_waits_again(
    config: Config, matrix_fixture: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, scenarios, _, _ = matrix_fixture
    with TestClient(create_app(config), base_url="http://127.0.0.1:4100"):
        reader = reader_for(config, matrix_fixture)
        monkeypatch.setitem(matrix._readers, reader.source, reader)
        try:
            reader.sync_once()
            ctx = agent.current().ctx
            db = ctx.bus.db
            room = room_row_of(db, scenarios["rooms"]["identity/checks"]).id
            # The server takes it, but no sync brings the echo back.
            old = store.queue_send(ctx, room, "Old", None)
            fresh = store.queue_send(ctx, room, "Fresh", None)
            wait_for(
                lambda: (
                    db.fetch_all(
                        "SELECT COUNT(*) FROM chat_outbox WHERE waiting_since IS NOT NULL"
                    )[0][0]
                    == 2
                )
            )
            with db.transaction() as tx:
                tx.execute(
                    "UPDATE chat_outbox SET waiting_since = '2000-01-01T00:00:00+00:00' WHERE id=?",
                    (old.id,),
                )
            # The browser checks shorten this wait (e2e_backend.py), so the real one is held here.
            assert matrix.CONFIRM_WITHIN.total_seconds() == 300
            matrix.expire_sends(ctx, reader.source)
            status = {item.id: item.status for item in store.outbox(db, reader.source)}
            assert status == {old.id: "failed", fresh.id: "waiting"}
            # Retry: waiting again, with a new five minutes from when the server takes it.
            store.retry_send(ctx, old.id)
            matrix.expire_sends(ctx, reader.source)
            assert {item.id: item.status for item in store.outbox(db, reader.source)}[
                old.id
            ] == "waiting"
        finally:
            reader.http.close()


def test_posty_answers_only_its_own_person_and_says_whose_it_is(
    config: Config, matrix_fixture: Any
) -> None:
    from nexusai.contracts.messages import IngestMessage, PersonRef
    from nexusai.modules.agent import rooms
    from nexusai.modules.messages import tags

    _, scenarios, handoff, _ = matrix_fixture
    with TestClient(create_app(config), base_url="http://127.0.0.1:4100") as client:
        reader = reader_for(config, matrix_fixture)
        try:
            reader.sync_once()
            db = agent.current().db
            source = store.source_of(db, reader.source)
            assert source is not None
            person = tags.who(source, None)

            def tagged(sender: str, text: str) -> list[str]:
                return list(
                    tags.tags_for(
                        IngestMessage(
                            source_message_id="$x",
                            source_room_id="!r",
                            sender=PersonRef(source_person_id=sender),
                            sent_at="2026-12-17T10:00:00+00:00",
                            text=text,
                        ),
                        "group",
                        person,
                        set(),
                    )
                )

            me, ana = handoff.person_user_id, "@ana:nexus.local"
            assert "mentions_posty" in tagged(me, "Posty, add my todo")
            assert "mentions_posty" in tagged(me, "@posty what's due?")
            assert "mentions_posty" not in tagged(me, "postyard sale")
            assert "mentions_posty" not in tagged(ana, "Posty, add my todo")  # her own Posty's
            # The person's own words, set in Settings › Messenger.
            client.post(
                "/api/commands/messages.messenger.set",
                json={"source": reader.source, "posty_words": ["hey nexus"]},
            ).raise_for_status()
            source = store.source_of(db, reader.source)
            assert source is not None
            person = tags.who(source, None)
            assert "mentions_posty" in tagged(me, "Hey Nexus: summarize")
            assert "mentions_posty" not in tagged(me, "Posty, add my todo")
            room = room_row_of(db, scenarios["rooms"]["identity/checks"]).id
            told = rooms.context_text(db, room)
            assert f"You work only for Mahesh Yadav ({me})" in told
        finally:
            reader.http.close()


def test_handoff_folder_connects_reconnects_and_disconnects_live(
    config: Config, matrix_fixture: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, _, handoff, transport = matrix_fixture
    monkeypatch.setattr(matrix, "_transport", transport)
    monkeypatch.setattr(matrix, "_readers", {})
    monkeypatch.setattr(matrix, "_files", {})
    with TestClient(create_app(config), base_url="http://127.0.0.1:4100"):
        ctx = agent.current().ctx
        folder = matrix.handoff_folder(ctx)
        written = handoff.model_dump() | {"source_id": "company"}
        path = folder / "company.json"
        try:
            path.write_text(json.dumps(written))
            matrix.changed(ctx, path)
            reader = matrix.reader_of("company")
            assert reader is not None
            wait_for(lambda: store.source_of(ctx.bus.db, "company") is not None)
            # A new agent id: picked up without a restart.
            written["agent_user_ids"] = ["@posty:nexus.local", "@research:nexus.local"]
            path.write_text(json.dumps(written))
            matrix.changed(ctx, path)
            assert matrix.reader_of("company") is not reader
            wait_for(
                lambda: (
                    "@research:nexus.local"
                    in (store.source_of(ctx.bus.db, "company") or reader.config)
                    .model_dump()
                    .get("settings", {})
                    .get("agent_user_ids", [])
                )
            )
            # The same file written again changes nothing.
            again = matrix.reader_of("company")
            matrix.changed(ctx, path)
            assert matrix.reader_of("company") is again
            # A broken file disconnects that bridge, and the app carries on.
            path.write_text("{not json")
            matrix.changed(ctx, path)
            assert matrix.reader_of("company") is None
            path.write_text(json.dumps(written))
            matrix.changed(ctx, path)
            assert matrix.reader_of("company") is not None
            path.unlink()
            matrix.changed(ctx, path)
            assert matrix.reader_of("company") is None
            assert (
                ctx.bus.db.fetch_all("SELECT COUNT(*) FROM chat_rooms WHERE source='company'")[0][0]
                > 0
            )  # history stays
        finally:
            for one in list(matrix._files):
                matrix.disconnect(one)


def test_in_a_dm_an_at_name_from_the_mention_list_is_a_mention(
    config: Config, matrix_fixture: Any
) -> None:
    from nexusai.contracts.mail import MailMe
    from nexusai.contracts.messages import IngestMessage, PersonRef
    from nexusai.modules.messages import tags

    with TestClient(create_app(config), base_url="http://127.0.0.1:4100"):
        reader = reader_for(config, matrix_fixture)
        try:
            reader.sync_once()
            db = agent.current().db
            source = store.source_of(db, reader.source)
            assert source is not None
            assert source.identity.display_name == "Mahesh Yadav"  # learnt from the rooms
            me = MailMe(
                names=["Mahesh Yadav", "Mahesh", "PLM team"],
                ids=["myadav01"],
                not_you=["Mahesh Kumar"],
            )
            person = tags.who(source, me)

            def mentions_me(text: str, kind: str = "direct") -> bool:
                message = IngestMessage(
                    source_message_id="$x",
                    source_room_id="!r",
                    sender=PersonRef(source_person_id="@arjun.mehta:nexus.local"),
                    sent_at="2026-12-17T10:00:00+00:00",
                    text=text,
                )
                return "mentions_me" in tags.tags_for(message, kind, person, set())  # type: ignore[arg-type]

            assert mentions_me("@mahesh can you check the build?")
            assert mentions_me("ping @myadav01")  # an id from the mention list
            assert mentions_me("@mahesh.yadav please look")  # the Matrix name
            assert not mentions_me("thanks Mahesh")  # a plain name, in passing
            assert not mentions_me("@Mahesh Kumar said so")  # Not you
            assert not mentions_me("@PLM team update")  # a team, not the person
            assert not mentions_me("@mahesh can you check?", "group")  # groups: the id only
        finally:
            reader.http.close()


def test_the_person_replies_edits_forwards_and_deletes(config: Config, matrix_fixture: Any) -> None:
    database, scenarios, _, _ = matrix_fixture
    with TestClient(create_app(config), base_url="http://127.0.0.1:4100") as client:
        reader = reader_for(config, matrix_fixture)
        matrix._readers[reader.source] = reader
        room = scenarios["rooms"]["identity/checks"]
        other = database.add(room, "@other:nexus.local", "m.room.message", {"body": "Which day?"})

        def row(event: str) -> Any:
            return agent.current().db.fetch_all(
                "SELECT * FROM chat_messages WHERE source_message_id=?", (event,)
            )[0]

        def mine() -> Any:
            return agent.current().db.fetch_all(
                "SELECT * FROM chat_messages WHERE from_me=1 ORDER BY id DESC LIMIT 1"
            )[0]

        try:
            reader.sync_once()
            asked = row(other)
            post(
                client,
                "messages.send",
                {"room": asked["room"], "text": "Friday", "reply_to": asked["id"]},
            )
            wait(lambda: any("/send/m.room.message/" in p for p in matrix_fixture[3].paths), "sent")
            reader.sync_once()
            sent = mine()
            assert sent["reply_to"] == other
            assert (
                "@other:nexus.local" in json.loads(sent["raw"])["content"]["m.mentions"]["user_ids"]
            )
            post(client, "messages.edit", {"message": sent["id"], "text": "Monday"})
            reader.sync_once()
            assert row(sent["source_message_id"])["text"] == "Monday"
            post(client, "messages.forward", {"message": asked["id"], "room": asked["room"]})
            wait(
                lambda: sum("/send/m.room.message/" in p for p in matrix_fixture[3].paths) == 3,
                "forwarded",
            )
            reader.sync_once()
            assert mine()["text"].startswith("Forwarded from ") and mine()["forwarded"]
            post(client, "messages.delete", {"message": sent["id"]})
            reader.sync_once()
            assert row(sent["source_message_id"])["deleted_at"]
        finally:
            matrix._readers.clear()
            reader.http.close()


def test_a_deleted_message_handed_back_emptied_or_by_the_sends_own_id_is_deleted(
    config: Config, matrix_fixture: Any
) -> None:
    """TODO 99: both ways a deletion reached Loom without being applied, live and for what's
    already stored."""
    database, scenarios, _, transport = matrix_fixture
    room = scenarios["rooms"]["identity/checks"]
    me = "@mahesh.yadav:nexus.local"

    def row(event: str) -> Any:
        return agent.current().db.fetch_all(
            "SELECT * FROM chat_messages WHERE source_message_id=?", (event,)
        )[0]

    def redact(event: str) -> None:
        database.add(room, me, "m.room.redaction", {"redacts": event})

    def empty(event: str) -> None:
        """As a homeserver hands back a redacted event, with no redaction event beside it."""
        found = database.rows("SELECT event FROM events WHERE event_id=?", (event,))[0][0]
        pruned = json.loads(found)
        because = {"type": "m.room.redaction", "origin_server_ts": pruned["origin_server_ts"]}
        pruned |= {"content": {}, "unsigned": {"redacted_because": because}}
        database.db.execute(
            "UPDATE events SET seq = (SELECT MAX(seq) + 1 FROM events), event = ?"
            " WHERE event_id = ?",
            (json.dumps(pruned), event),
        )
        database.db.commit()

    with TestClient(create_app(config), base_url="http://127.0.0.1:4100"):
        reader = reader_for(config, matrix_fixture)
        matrix._readers[reader.source] = reader
        try:
            reader.sync_once()
            typed = database.add(room, me, "m.room.message", {"body": "Typed elsewhere"})
            reader.sync_once()
            empty(typed)
            reader.sync_once()
            assert row(typed)["deleted_at"]

            rid = row(typed)["room"]

            def send(text: str, by_person: bool) -> tuple[str, str]:
                """A send whose copy comes back under another id than the server answered with."""
                db = agent.current().db
                out = store.queue_send(agent.current().ctx, rid, text, None, by_person=by_person)
                wait(
                    lambda: db.fetch_all("SELECT sent_id FROM chat_outbox WHERE id=?", (out.id,))[
                        0
                    ][0],
                    "sent",
                )
                answered = db.fetch_all("SELECT sent_id FROM chat_outbox WHERE id=?", (out.id,))
                other = f"$copy-{out.id}"
                database.db.execute(
                    "UPDATE events SET event_id = ?, event = json_set(event, '$.event_id', ?)"
                    " WHERE event_id = ?",
                    (other, other, answered[0][0]),
                )
                database.db.execute(
                    "UPDATE transactions SET event_id = ? WHERE event_id = ?",
                    (other, answered[0][0]),
                )
                database.db.commit()
                return answered[0][0], other

            # Deleted after its copy arrived: by the person's send and by Posty's.
            for by_person in (True, False):
                answered, copy = send(f"Sent from Loom {by_person}", by_person)
                reader.sync_once()
                assert not row(copy)["deleted_at"]
                redact(answered)
                reader.sync_once()
                assert row(copy)["deleted_at"]
            # Deleted before the copy was ever read.
            answered, copy = send("Gone before it was read", False)
            redact(answered)
            reader.sync_once()
            assert row(copy)["deleted_at"]

            # What an older Loom stored and left showing is put right when it updates.
            db = agent.current().db
            with db.transaction() as tx:
                tx.execute("UPDATE chat_messages SET deleted_at = NULL")
            for statement in matrix.DELETIONS_MIGRATION.sql.split(";"):
                if statement.strip():
                    with db.transaction() as tx:
                        tx.execute(statement)
            assert row(typed)["deleted_at"] and row(copy)["deleted_at"]
            assert (
                db.fetch_all("SELECT COUNT(*) FROM chat_messages WHERE deleted_at IS NOT NULL")[0][
                    0
                ]
                == 4
            )
        finally:
            matrix._readers.clear()
            reader.http.close()
