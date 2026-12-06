"""The made-up message worlds load through the real ingest and tag what they plant."""

import json
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient

import message_worlds as worlds
from nexusai.api.app import create_app
from nexusai.kernel.config import Config
from nexusai.modules.agent import module as agent


def post(client: TestClient, name: str, body: dict[str, Any], query: bool = False) -> Any:
    response = client.post(f"/api/{'queries' if query else 'commands'}/{name}", json=body)
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.parametrize("name", sorted(worlds.WORLDS))
def test_each_world_loads_and_tags_what_it_plants(config: Config, name: str) -> None:
    world = worlds.WORLDS[name]
    settings = replace(config, agent=replace(config.agent, triage_retry_seconds=0.1))
    with TestClient(create_app(settings), base_url="http://127.0.0.1:4100") as client:
        post(
            client,
            "me.save",
            {k: world.me.get(k, []) for k in ("names", "addresses", "ids", "not_you")},
        )
        source = {
            **world.source,
            "identity": {
                "person_id": "mahesh.yadav",
                "display_name": "Mahesh Yadav",
                "handles": ["mahesh.yadav"],
            },
        }
        post(client, "messages.sources.save", {"source": source})
        rooms, messages, later = worlds.build(world, datetime.now(UTC))
        assert len(rooms) >= 9 and len(messages) >= 300
        post(client, "messages.ingest", worlds.batch(world, rooms, messages, True))
        post(client, "messages.ingest", worlds.batch(world, [], later, False))
        db = agent.current().db
        rows = {r["source_message_id"]: r for r in db.fetch_all("SELECT * FROM chat_messages")}
        assert len(rows) == len(messages)
        for room in world.rooms:
            for n, line in enumerate(room.lines):
                row = rows[f"{room.id}-{n}"]
                tags = json.loads(row["tags"])
                if line.who == "me":
                    assert tags == ["from_me"], (room.id, n, tags)
                if line.names == ["me"] and not line.deleted:
                    assert "mentions_me" in tags, (room.id, n, line.text, tags)
                if line.everyone:
                    assert "mentions_all" in tags
                if line.edit:
                    assert row["text"] == line.edit
                if line.deleted:
                    assert row["deleted_at"]
        # Lookalikes aren't the person.
        for row in rows.values():
            if "Mahesh Kumar" in row["text"] and "Mahesh Yadav" not in row["text"]:
                assert "mentions_me" not in json.loads(row["tags"]), row["text"]
        # Forgetting the source takes all of it away.
        post(client, "messages.sources.forget", {"source": world.source["id"]})
        assert not db.fetch_all("SELECT 1 FROM chat_messages")
        assert not db.fetch_all("SELECT 1 FROM chat_rooms")
