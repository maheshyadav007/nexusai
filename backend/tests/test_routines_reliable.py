# ruff: noqa: F811
"""Routines and wake-ups in the hard cases (TODO 77): edits, pauses, skips, several at once, times
that passed, an updated app, and the same for a person and for Posty. Scripted model only."""

import json
import threading
import time
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi.testclient import TestClient

from nexusai.api.app import MODULES, create_app
from nexusai.contracts.agent import Permissions, WaitFor
from nexusai.kernel.config import Config
from nexusai.kernel.database import Database
from nexusai.kernel.event_bus import MIGRATIONS
from nexusai.modules.agent import module as agent
from nexusai.modules.agent import policy, routines, scheduler, wakeups
from nexusai.modules.agent.providers import ModelUnavailable, TextChunk, ToolCall
from test_agent_sessions import new_session, start_turn, status, stream_parts
from test_agent_work import (  # noqa: F401 - fixtures
    Script,
    app_config,
    client,
    fake,
    script,
    wait,
)
from test_delete_chat import ask, do
from test_routines import make_routine, report, run_now
from test_schedule_tools import call

DONE = report("done", "All good")


def db() -> Any:
    return agent.current().db


def row_of(client: TestClient, routine: int) -> dict[str, Any]:
    return dict(ask(client, "routines.get", id=routine)["routine"])


def schedule_of(client: TestClient, routine: int) -> dict[str, Any]:
    ref = routines.get(db(), routine).ref  # type: ignore[union-attr]
    found = next(r for r in ask(client, "schedules.list")["schedules"] if str(r["id"]) == ref)
    gone = {"next_run", "last_run", "last_session", "created", "updated", "routine"}
    return {key: value for key, value in found.items() if key not in gone}


def runs(routine: int) -> list[Any]:
    ref = routines.get(db(), routine).ref  # type: ignore[union-attr]
    return list(db().fetch_all("SELECT * FROM trigger_runs WHERE schedule = ? ORDER BY id", (ref,)))


def due(routine: int, minutes_ago: int = 1) -> str:
    """Its next run is in the past, as when the app was closed or asleep over it."""
    at = (datetime.now(UTC) - timedelta(minutes=minutes_ago)).isoformat()
    ref = routines.get(db(), routine).ref  # type: ignore[union-attr]
    with db().transaction() as tx:
        tx.execute("UPDATE schedules SET next_run = ? WHERE id = ?", (at, ref))
    return at


def poke() -> None:
    assert agent._scheduler is not None
    agent._scheduler.poke()


# Editing


def test_what_the_person_writes_is_what_the_next_run_is_told(
    client: TestClient, script: Script
) -> None:
    """2026-12-24: a routine edited on its page showed the new instructions and ran the old ones."""
    routine = make_routine(client)
    schedule = {**schedule_of(client, routine), "prompt": "Count the zebras"}
    do(client, "routines.save", id=routine, schedule=schedule, success_check="A number is given")
    assert row_of(client, routine)["outcome"] == "Count the zebras"
    versions = ask(client, "routines.get", id=routine)["versions"]
    assert versions[0]["summary"] == "Changed what it does"
    script.replies = [DONE, [TextChunk("Done.")]]
    run_now(client, routine)
    asked = "\n".join(str(m) for m in script.requests[0].messages)
    assert "Count the zebras" in asked and "A number is given" in asked
    assert "A status draft to Ravi" not in asked

    do(client, "triggers.save", title="Invoices", event="mail.received", prompt="File it")
    mail = routines.listing(agent.current().ctx).routines[-1]
    trigger = ask(client, "triggers.list")["triggers"][-1]
    trigger = {k: v for k, v in trigger.items() if k not in {"kind", "session"}}
    do(client, "triggers.save", **{**trigger, "prompt": "Read it"})
    assert row_of(client, mail.id)["outcome"] == "Read it"


def test_changing_words_keeps_the_run_that_is_due_and_a_skip(
    client: TestClient, script: Script
) -> None:
    routine = make_routine(client)
    do(client, "routines.skipNext", id=routine)
    skipped = row_of(client, routine)
    do(client, "schedules.save", **{**schedule_of(client, routine), "title": "Renamed"})
    renamed = row_of(client, routine)
    assert (renamed["name"], renamed["next_run"], renamed["skipped"]) == (
        "Renamed", skipped["next_run"], True,
    )  # fmt: skip
    do(client, "schedules.save", **{**schedule_of(client, routine), "time": "17:00"})
    assert not row_of(client, routine)["skipped"]


def test_a_change_while_it_runs_is_for_the_next_run(client: TestClient, script: Script) -> None:
    routine = make_routine(client)
    script.gate = threading.Event()
    script.replies = [DONE, [TextChunk("Done.")]]
    do(client, "routines.runNow", id=routine)
    wait(lambda: runs(routine) and runs(routine)[-1]["status"] == "running", "it to run")
    do(client, "schedules.save", **{**schedule_of(client, routine), "prompt": "The new way"})
    script.gate.set()
    wait(lambda: runs(routine)[-1]["status"] == "done", "it to finish")
    assert "The new way" not in str(script.requests[0].messages)
    script.replies = [DONE, [TextChunk("Done.")]]
    do(client, "routines.runNow", id=routine)
    wait(lambda: [r["status"] for r in runs(routine)] == ["done", "done"], "the next run")
    assert "The new way" in str(script.requests[-1].messages)


# Pausing


def test_pause_stops_the_run_and_drops_what_waits(client: TestClient, script: Script) -> None:
    routine = make_routine(client)
    script.gate = threading.Event()
    do(client, "routines.runNow", id=routine)
    wait(lambda: runs(routine) and runs(routine)[-1]["status"] == "running", "it to run")
    due(routine)
    poke()
    wait(lambda: len(runs(routine)) == 2, "the next one to be in line")
    do(client, "routines.setEnabled", id=routine, enabled=False)
    script.gate.set()
    wait(lambda: runs(routine)[0]["status"] not in {"running", "pending"}, "it to stop")
    assert runs(routine)[1]["status"] == "skipped"
    do(client, "routines.setEnabled", id=routine, enabled=True)
    agent.wake_triggers()
    row = row_of(client, routine)
    assert row["enabled"] and datetime.fromisoformat(row["next_run"]) > datetime.now(UTC)
    assert [run["status"] for run in runs(routine)][1:] == ["skipped"]


# Several at once


def test_what_piled_up_is_one_run_and_two_never_overlap(client: TestClient, script: Script) -> None:
    routine = make_routine(client)
    script.gate = threading.Event()
    script.default = DONE
    do(client, "routines.runNow", id=routine)
    wait(lambda: runs(routine) and runs(routine)[-1]["status"] == "running", "it to run")
    for count in (2, 3, 4):
        due(routine)
        poke()
        wait(lambda count=count: len(runs(routine)) == count, "another to be in line")
    agent.wake_triggers()
    assert [r["status"] for r in runs(routine)].count("running") == 1
    refused = client.post("/api/commands/routines.runNow", json={"id": routine})
    assert refused.status_code == 409 and "already running" in refused.json()["message"]
    script.gate.set()
    wait(lambda: runs(routine)[-1]["status"] not in {"pending", "running"}, "the last to finish")
    found = runs(routine)
    assert [r["status"] == "skipped" for r in found] == [False, True, True, False]
    assert found[1]["error"] == "A newer run took its place."


def test_different_routines_due_together_all_run(client: TestClient, script: Script) -> None:
    script.default = DONE
    made = [make_routine(client, name=f"Routine {n}") for n in range(4)]
    for routine in made:
        due(routine)
    poke()
    wait(lambda: all(runs(r) and runs(r)[-1]["result"] for r in made), "all of them", 30)
    assert all(len(runs(r)) == 1 for r in made)


def test_waiting_for_the_model_leaves_one_chat_and_asks_less_often(
    client: TestClient, script: Script
) -> None:
    """2026-12-26: with ChatGPT's limit used up for two hours, a routine left 120 empty chats."""
    triggers = agent._triggers
    assert triggers is not None
    script.default = [ModelUnavailable("The plan's limit is used up")]
    timed = make_routine(client)
    do(client, "triggers.save", title="Refund", event="mail.received", prompt="Look for it")
    mail = ask(client, "triggers.list")["triggers"][-1]["id"]
    due(timed)
    poke()
    with db().transaction() as tx:
        tx.execute(
            "INSERT INTO trigger_runs (trigger, event, time, status) VALUES (?, 'e', ?, 'pending')",
            (mail, datetime.now(UTC).isoformat()),
        )
    agent.wake_triggers()

    def chats() -> list[Any]:
        return list(
            db().fetch_all(
                "SELECT id FROM agent_sessions WHERE agent = ? OR agent = ?",
                (f"trigger-{mail}", f"schedule-{routines.get(db(), timed).ref}"),  # type: ignore[union-attr]
            )
        )

    wait(lambda: triggers.holds >= 4 and len(script.requests) >= 6, "several tries", 30)
    for _ in range(20):
        triggers.tick()  # Looking while it waits opens nothing.
    assert len(chats()) == 2
    # 0.1s doubling to 1.5s, so the wait has grown well past the first.
    wait(lambda: triggers.retry_at - time.monotonic() > 0.5, "a longer wait", 10)

    script.default = DONE
    triggers.model_changed()
    wait(lambda: runs(timed)[-1]["result"], "the routine to run once the model is back", 20)
    wait(
        lambda: db().fetch_all(
            "SELECT 1 FROM trigger_runs WHERE trigger = ? AND result IS NOT NULL", (mail,)
        ),
        "the mail routine too",
        20,
    )
    assert len(chats()) == 2


# Closed, asleep, restarted, updated


def test_one_missed_while_closed_runs_once_when_the_app_opens(
    app_config: Config, script: Script
) -> None:
    script.default = DONE
    with TestClient(create_app(app_config), base_url="http://127.0.0.1:4100") as client:
        routine = make_routine(client)
        due(routine, minutes_ago=60 * 24 * 21)  # three Fridays ago
    with TestClient(create_app(app_config), base_url="http://127.0.0.1:4100") as client:
        wait(lambda: runs(routine) and runs(routine)[-1]["result"], "it to run on opening", 20)
        assert len(runs(routine)) == 1
        assert datetime.fromisoformat(row_of(client, routine)["next_run"]) > datetime.now(UTC)


def test_the_clock_looks_again_within_a_minute_of_waking() -> None:
    """A sleeping computer stops the timer too, so it's never set for longer than this."""
    assert scheduler.LONGEST_SLEEP_SECONDS <= 60


def test_an_updated_app_keeps_every_routine_and_wakeup(config: Config) -> None:
    every = [*MIGRATIONS, *(one for module in MODULES for one in module.migrations)]
    new = {routines.OUTCOME_MIGRATION.id, wakeups.WAITS_MIGRATION.id}
    config.home.mkdir(parents=True, exist_ok=True)
    old = Database(config.home / "before.db")
    try:
        old.migrate([one for one in every if one.id not in new])
        with old.transaction() as tx:
            for title, prompt, kind, use, outcome, at in (
                ("Edited", "New words", "prompt", "routine", "Old words", "08:00"),
                ("Untouched", "Same", "prompt", "routine", "Same", "09:00"),
                ("Later", "", "wakeup", "wakeup", "Check on Ravi", "10:30"),
            ):
                ref = tx.execute(
                    "INSERT INTO schedules (title, prompt, kind, every, time, date, enabled,"
                    " next_run, created, updated)"
                    " VALUES (?, ?, ?, 'once', ?, '2031-01-01', 1, 'x', 'c', 'u')",
                    (title, prompt, kind, at),
                ).lastrowid
                tx.execute(
                    "INSERT INTO routines (kind, ref, use, outcome, status, session, created,"
                    " updated) VALUES ('time', ?, ?, ?, ?, 's', '2026-01-01T00:00:00+00:00', 'u')",
                    (str(ref), use, outcome, "waiting" if use == "wakeup" else "kept"),
                )
        old.migrate(every)
        told = [r["outcome"] for r in old.fetch_all("SELECT outcome FROM routines ORDER BY id")]
        assert told == ["New words", "Same", "Check on Ravi"]
        kept = wakeups.listing(old, "s").wakeups[0]
        assert (kept.due, kept.status, kept.waits_for) == (
            "2031-01-01T10:30:00+00:00", "waiting", None,
        )  # fmt: skip
        assert (
            old.fetch_all(
                "SELECT COUNT(*) AS n FROM schedules WHERE enabled = 1 AND date = '2031-01-01'"
            )[0]["n"]
            == 3
        )
    finally:
        old.close()


# Times that have passed


def test_a_time_that_passed_is_refused_and_never_runs_at_once(
    client: TestClient, script: Script
) -> None:
    past = {
        "title": "Once",
        "prompt": "Do it",
        "every": "once",
        "date": "2020-01-01",
        "time": "09:00",
    }
    refused = client.post("/api/commands/schedules.save", json=past)
    assert refused.status_code == 422 and "has passed" in refused.json()["message"]
    do(client, "schedules.save", **{**past, "date": "2031-01-01"})
    routine = routines.listing(agent.current().ctx).routines[-1].id
    do(client, "routines.setEnabled", id=routine, enabled=False)
    with db().transaction() as tx:
        tx.execute("UPDATE schedules SET date = '2020-01-01' WHERE title = 'Once'")
    do(client, "routines.setEnabled", code=422, id=routine, enabled=True)
    poke()
    assert not runs(routine) and not row_of(client, routine)["enabled"]


# Skipping


def test_skip_next_leaves_out_one_and_can_be_taken_back(client: TestClient, script: Script) -> None:
    routine = make_routine(client)
    first = row_of(client, routine)["next_run"]
    for _ in range(2):  # a second press skips no more
        do(client, "routines.skipNext", id=routine)
    skipped = row_of(client, routine)
    days = datetime.fromisoformat(skipped["next_run"]) - datetime.fromisoformat(first)
    assert skipped["skipped"] and timedelta(days=6) < days < timedelta(days=8)
    do(client, "routines.skipNext", id=routine, skip=False)
    back = row_of(client, routine)
    assert (back["next_run"], back["skipped"]) == (first, False)
    do(client, "routines.setEnabled", id=routine, enabled=False)
    do(client, "routines.skipNext", code=409, id=routine)


def test_posty_skips_pauses_and_reads_a_routine_as_the_person_does(
    client: TestClient, script: Script
) -> None:
    routine = make_routine(client)
    first = row_of(client, routine)["next_run"]
    policy.save_permissions(db(), Permissions(yolo=True))
    said = call(client, script, "update_routine", {"routine_id": routine, "skip_next": True})
    assert "Skipped one" in said and row_of(client, routine)["next_run"] != first
    said = call(client, script, "list_routines", {"routine_id": routine})
    assert "A status draft to Ravi" in said and "one skipped" in said
    call(client, script, "update_routine", {"routine_id": routine, "enabled": False})
    assert not row_of(client, routine)["enabled"]


# Wake-ups


def add(client: TestClient, session: str, minutes: int = 60, purpose: str = "Look again") -> int:
    at = wakeups.due_at(None, minutes)
    return wakeups.add(agent.current().ctx, session, purpose, at, True).id


def one(client: TestClient, wakeup: int) -> dict[str, Any]:
    return wakeups.get(db(), wakeup).model_dump()


def test_a_wakeup_moves_while_it_waits_is_held_or_was_missed(
    client: TestClient, script: Script
) -> None:
    script.default = [TextChunk("Done.")]
    session = new_session(client)
    wakeup = add(client, session)
    do(client, "wakeups.save", id=wakeup, when="2031-05-01T09:00")
    assert one(client, wakeup)["due"].startswith("2031-0")
    do(client, "wakeups.save", code=422, id=wakeup, when="2020-05-01T09:00")

    # Held by a busy chat, then moved: it doesn't run when the chat is free.
    script.gate = threading.Event()
    start_turn(client, session, "Something long")
    wait(lambda: status(client, session) == "running", "the chat to be busy")
    do(client, "wakeups.runNow", id=wakeup)
    assert one(client, wakeup)["status"] == "queued"
    do(client, "wakeups.save", id=wakeup, when="2031-06-01T09:00")
    script.gate.set()
    wait(lambda: status(client, session) == "done", "the chat to finish")
    assert one(client, wakeup)["status"] == "waiting" and one(client, wakeup)["turn"] is None

    with db().transaction() as tx:
        tx.execute("UPDATE routines SET status = 'missed' WHERE id = ?", (wakeup,))
    do(client, "wakeups.save", id=wakeup, when="2031-07-01T09:00")
    assert one(client, wakeup)["status"] == "waiting"
    do(client, "wakeups.runNow", id=wakeup)
    wait(lambda: one(client, wakeup)["status"] == "done", "it to run")
    do(client, "wakeups.save", code=409, id=wakeup, when="2031-07-01T09:00")


def test_every_chats_wakeups_are_in_one_list_and_a_failed_one_leaves_once_seen(
    client: TestClient, script: Script
) -> None:
    first, second = new_session(client), new_session(client)
    early, late = add(client, first, 30, "Early"), add(client, second, 90, "Late")
    found = ask(client, "wakeups.list")["wakeups"]
    assert [w["id"] for w in found] == [early, late] and all(w["chat"] for w in found)
    script.replies = [[RuntimeError("The model fell over")]]
    do(client, "wakeups.runNow", id=early)
    wait(lambda: one(client, early)["status"] == "failed", "it to fail")
    assert [w["status"] for w in ask(client, "wakeups.list")["wakeups"]][:1] == ["failed"]
    do(client, "wakeups.seen", id=early)
    assert [w["id"] for w in ask(client, "wakeups.list")["wakeups"]] == [late]


def test_posty_moves_a_wakeup_from_another_chat_but_a_room_cant_reach_out(
    client: TestClient, script: Script
) -> None:
    session, other = new_session(client), new_session(client)
    wakeup = add(client, other)
    policy.save_permissions(db(), Permissions(yolo=True))

    def posty(name: str, **given: Any) -> str:
        script.replies = [[ToolCall("c", name, given)], [TextChunk("Ok.")]]
        stream_parts(client, session, "Go on")
        return str(script.requests[-1].messages[-1])

    assert "Look again" in posty("list_wakeups", all_chats=True)
    posty("change_wakeup", wakeup_id=wakeup, when="2031-05-01T09:00", purpose="Ask Ravi")
    moved = one(client, wakeup)
    assert moved["due"].startswith("2031-0") and moved["purpose"] == "Ask Ravi"
    posty("cancel_wakeup", wakeup_id=wakeup)
    assert one(client, wakeup)["status"] == "cancelled"

    wakeup = add(client, other)
    with db().transaction() as tx:
        tx.execute("INSERT INTO agent_room_sessions (room, session) VALUES (1, ?)", (session,))
    from nexusai.modules.agent import delete_chat

    assert not delete_chat.is_own(db(), session)


# The day


def test_today_shows_what_ran_what_failed_and_what_is_to_come(
    client: TestClient, script: Script
) -> None:
    assert ask(client, "routines.day")["marks"] == []
    routine = make_routine(client, name="Friday status")
    script.replies = [DONE, [TextChunk("Done.")]]
    run_now(client, routine)
    marks = ask(client, "routines.day")["marks"]
    ran = [m for m in marks if m["run"]]
    assert [(m["name"], m["state"], m["summary"]) for m in ran] == [
        ("Friday status", "done", "All good")
    ]
    do(client, "schedules.save", title="Hourly", prompt="Look", every="hour", time="00:59")
    marks = ask(client, "routines.day")["marks"]
    hourly = [m for m in marks if m["name"] == "Hourly"]
    here = datetime.now()
    assert len(hourly) in {24 - here.hour, 23 - here.hour}
    assert all(m["state"] == "upcoming" for m in hourly)
    times = [datetime.fromisoformat(m["time"]) for m in marks]
    assert times == sorted(times)
    # A wait has no place in the day until what it waits for comes.
    session = new_session(client)
    wakeups.add(
        agent.current().ctx, session, "Compare", None, True, WaitFor(on="mail", sender="Ravi")
    )
    assert "Compare" not in json.dumps(ask(client, "routines.day"))


def test_the_first_change_can_be_put_back(client: TestClient) -> None:
    """2026-12-24: a routine made on the page kept no version until it was changed, so its first
    change was for good."""
    do(client, "schedules.save", title="News", prompt="Find news", every="day", time="08:00")
    routine = ask(client, "routines.list")["routines"][0]["id"]
    schedule = {**schedule_of(client, routine), "prompt": "Find storage news", "time": "09:00"}
    do(client, "routines.save", id=routine, schedule=schedule)
    versions = ask(client, "routines.get", id=routine)["versions"]
    assert [v["version"] for v in versions] == [2, 1]
    do(client, "routines.restore", id=routine, version=1)
    assert row_of(client, routine)["outcome"] == "Find news"
    assert schedule_of(client, routine)["time"] == "08:00"


def test_the_list_says_what_starts_each_and_which_are_over(client: TestClient) -> None:
    do(client, "schedules.save", title="News", prompt="Find news", every="day", time="08:00")
    tomorrow = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
    do(
        client,
        "schedules.save",
        title="Party",
        prompt="Plan",
        every="once",
        date=tomorrow,
        time="10:00",
    )
    do(
        client,
        "triggers.save",
        title="Alder",
        event="mail.received",
        prompt="Read",
        match_from="alder.example",
    )
    do(client, "checks.save", title="Status", url="https://127.0.0.1:9/health", every_minutes=30)
    rows = {row["name"]: row for row in ask(client, "routines.list")["routines"]}
    said = {name: (row["repeats"], row["over"], row["waits_text"]) for name, row in rows.items()}
    assert said["News"][:2] == (True, False)
    assert said["Party"][:2] == (False, False)
    assert said["Alder"] == (True, False, "Mail from alder.example")
    assert said["Status"] == (True, False, "Every 30 minutes")
    with db().transaction() as tx:
        tx.execute(
            "UPDATE schedules SET enabled = 0, next_run = NULL, date = '2026-01-01'"
            " WHERE title = 'Party'"
        )
    assert row_of(client, rows["Party"]["id"])["over"] is True


def test_one_wake_up_is_found_by_its_id_from_any_chat(client: TestClient) -> None:
    session = new_session(client)
    wait_for = WaitFor(on="mail", sender="Ravi")
    made = wakeups.add(agent.current().ctx, session, "Compare", None, True, wait_for)
    found = ask(client, "wakeups.get", id=made.id)
    assert (found["purpose"], found["waits_text"]) == ("Compare", "Mail from Ravi")
    assert client.post("/api/queries/wakeups.get", json={"id": 9999}).status_code == 404
