# ruff: noqa: F811
"""Small repeats through the day: two to start with, counted per day, never late, and gone for
good once removed."""

from datetime import datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient

from nexusai.modules.agent import module as agent
from nexusai.modules.planner import habits
from test_agent_work import (
    app_config,  # noqa: F401
    client,  # noqa: F401
    fake,  # noqa: F401
    script,  # noqa: F401
)


def listed(client: TestClient) -> list[dict[str, Any]]:
    return list(client.post("/api/queries/habits.list", json={}).json()["habits"])


def run(client: TestClient, command: str, /, **body: Any) -> dict[str, Any]:
    answer = client.post(f"/api/commands/habits.{command}", json=body)
    assert answer.status_code == 200, answer.text
    return dict(answer.json())


def test_two_to_start_with_that_dont_remind_until_asked(client: TestClient) -> None:
    water, stretch = listed(client)
    assert (water["name"], water["icon"], water["done"], water["of"]) == (
        "Drink water",
        "water",
        0,
        9,
    )
    assert (stretch["name"], stretch["of"], stretch["remind"]) == ("Stretch", 4, False)
    assert not water["remind"] and habits.next_due(agent.current().ctx) is None


def test_a_step_fills_it_stops_at_the_last_and_can_be_taken_back(client: TestClient) -> None:
    stretch = listed(client)[1]["id"]
    for _ in range(6):
        run(client, "step", id=stretch)
    assert listed(client)[1]["done"] == 4
    run(client, "step", id=stretch, by=-1)
    assert listed(client)[1]["done"] == 3


def test_the_count_starts_again_with_the_day(client: TestClient) -> None:
    water = listed(client)[0]["id"]
    run(client, "step", id=water)
    with agent.current().ctx.bus.db.transaction() as tx:
        tx.execute("UPDATE habits SET day = '2020-01-01', done = 7 WHERE id = ?", (water,))
    assert listed(client)[0]["done"] == 0
    run(client, "step", id=water)
    assert listed(client)[0]["done"] == 1


def test_one_removed_stays_away_and_undo_brings_it_back_with_its_count(client: TestClient) -> None:
    water = listed(client)[0]["id"]
    run(client, "step", id=water)
    run(client, "remove", id=water)
    # The two to start with are made once, by the migration, so nothing puts them back.
    agent.current().ctx.bus.db.migrate(habits.habits_module.migrations)
    assert [h["name"] for h in listed(client)] == ["Stretch"]
    run(client, "remove", id=water, removed=False)
    assert [(h["name"], h["done"]) for h in listed(client)] == [("Drink water", 1), ("Stretch", 0)]


def test_adding_and_editing_one(client: TestClient) -> None:
    made = run(
        client, "save", name="  Rest   eyes ", icon="eyes", every_minutes=30,
        window_start="10:00", window_end="12:00", weekdays=True,
    )["id"]  # fmt: skip
    new = listed(client)[-1]
    assert (new["name"], new["of"], new["weekdays"], new["remind"]) == ("Rest eyes", 5, True, True)
    run(client, "save", id=made, name="Rest eyes", icon="eyes", every_minutes=60,
        window_start="10:00", window_end="12:00")  # fmt: skip
    assert listed(client)[-1]["of"] == 3
    for wrong in (
        {"window_start": "18:00"},
        {"name": "   "},
        {"icon": "nope"},
        {"every_minutes": 1},
    ):
        body = {"name": "Tea", **wrong}
        assert client.post("/api/commands/habits.save", json=body).status_code == 422
    assert client.post("/api/commands/habits.step", json={"id": 999}).status_code == 404
    assert (
        client.post("/api/commands/habits.save", json={"id": 999, "name": "x"}).status_code == 404
    )


@pytest.mark.parametrize(
    ("now", "weekdays", "expected"),
    [
        ("2026-12-25T09:30", 0, "2026-12-25T10:00"),  # A Friday.
        ("2026-12-25T10:00", 0, "2026-12-25T12:00"),
        ("2026-12-25T16:01", 0, "2026-12-26T10:00"),
        ("2026-12-25T16:01", 1, "2026-12-28T10:00"),
    ],
)
def test_when_it_reminds_next(now: str, weekdays: int, expected: str) -> None:
    row = {
        "remind": 1, "removed": 0, "weekdays": weekdays, "every_minutes": 120,
        "window_start": "10:00", "window_end": "17:00",
    }  # fmt: skip
    assert habits.next_time(row, datetime.fromisoformat(now)) == expected
    assert habits.next_time({**row, "remind": 0}, datetime.fromisoformat(now)) is None


def test_it_reminds_once_at_its_time_and_not_of_one_missed_or_finished(client: TestClient) -> None:
    # Far ahead, or the app's own clock would find the time passed and remind first.
    ctx = agent.current().ctx
    made = run(client, "save", name="Walk", icon="walk", every_minutes=60)["id"]

    def due(at: str, now: str) -> int:
        with ctx.bus.db.transaction() as tx:
            tx.execute("UPDATE habits SET next_at = ? WHERE id = ?", (at, made))
        return habits.fire_due(ctx, datetime.fromisoformat(now))

    assert due("2099-12-25T10:00", "2099-12-25T10:00") == 1
    assert habits.fire_due(ctx, datetime.fromisoformat("2099-12-25T10:00")) == 0
    assert habits.next_due(ctx) == "2099-12-25T11:00"
    # The computer slept through it.
    assert due("2099-12-25T10:00", "2099-12-25T15:30") == 0
    assert habits.next_due(ctx) == "2099-12-25T16:00"
    with ctx.bus.db.transaction() as tx:
        tx.execute("UPDATE habits SET day = '2099-12-25', done = 9 WHERE id = ?", (made,))
    assert due("2099-12-25T10:00", "2099-12-25T10:00") == 0
    # Removed, it's quiet.
    run(client, "remove", id=made)
    assert habits.next_due(ctx) is None
