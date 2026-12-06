"""Holds, budgets and spend of tasks (fixes from the 2026-12-06 review): the person's pause is
theirs alone, held time doesn't count against a due time, every token a task spends counts,
and a long task is told when its budget is nearly used and when it can carry on."""

from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from nexusai.api.app import create_app
from nexusai.kernel.config import Config
from nexusai.kernel.module import Context
from nexusai.modules.agent import gateway, team
from nexusai.modules.agent import module as agent
from nexusai.modules.agent.providers import ModelRequest, TextChunk


class Quiet:
    name = "quiet"

    def stream(self, request: ModelRequest) -> Iterator[Any]:
        yield TextChunk("ok")


@pytest.fixture
def ctx(config: Config, monkeypatch: pytest.MonkeyPatch) -> Iterator[Context]:
    monkeypatch.setattr(gateway, "resolve_provider", lambda _: (Quiet(), "quiet-model"))
    with TestClient(create_app(config), base_url="http://127.0.0.1:4100"):
        yield agent.current().ctx


def _iso(delta: timedelta = timedelta(0)) -> str:
    return team._iso(team._now() + delta)


def add_task(ctx: Context, **values: Any) -> int:
    row: dict[str, Any] = {
        "objective": "Research",
        "expected_output": "A report",
        "done_criteria": "Checked",
        "assigner": "session",
        "owner": "session",
        "state": "working",
        "budget_tokens": 10000,
        "created": _iso(),
        "updated": _iso(),
        **values,
    }
    names = ", ".join(row)
    marks = ", ".join("?" for _ in row)
    with ctx.bus.db.transaction() as tx:
        cursor = tx.execute(
            f"INSERT INTO team_tasks ({names}) VALUES ({marks})",  # noqa: S608
            tuple(row.values()),
        )
        return int(cursor.lastrowid)


def spend(ctx: Context, session: str, tokens: int, day: str | None = None) -> None:
    with ctx.bus.db.transaction() as tx:
        tx.execute(
            "INSERT INTO model_calls (time, day, session, agent, provider, model, input_tokens,"
            " output_tokens, layers, status) VALUES (?, ?, ?, 'session', 'p', 'm', ?, 0, '[]',"
            " 'ok')",
            (_iso(), day or team._today(), session, tokens),
        )


def get(ctx: Context, task: int) -> Any:
    found = team.get(ctx.bus.db, task)
    assert found is not None
    return found


def test_a_budget_hold_never_replaces_the_persons_pause(
    ctx: Context, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = add_task(
        ctx,
        long_running=1,
        owner_session="long-chat",
        daily_budget_tokens=1000,
        state="paused",
        held="person",
        paused_from="working",
    )
    spend(ctx, "long-chat", 5000)
    assert team.hold_if_over_budget(ctx, get(ctx, root))
    assert (get(ctx, root)["state"], get(ctx, root)["held"]) == ("paused", "person")
    tomorrow = team._now() + timedelta(days=1)
    monkeypatch.setattr(team, "_now", lambda: tomorrow)
    team.resume_new_day(ctx)
    assert (get(ctx, root)["state"], get(ctx, root)["held"]) == ("paused", "person")


def test_only_the_person_lifts_their_own_pause(ctx: Context) -> None:
    root = add_task(ctx, long_running=1, owner_session="long-chat")
    child = add_task(ctx, parent=root, subagent=1, owner_session="sub-chat")
    team.pause(ctx, root, team.PERSON)
    for task in (root, child):
        assert team.resume(ctx, task, "session").startswith("Not done: the person paused")
        assert team.continue_task(ctx, task, "session", "go on").startswith("Not done")
    assert get(ctx, root)["state"] == "paused"
    # A pause by the lead, the lead can lift.
    assert team.resume(ctx, root, team.PERSON).startswith(f"Task {root} resumed")
    team.pause(ctx, root, "session")
    assert team.resume(ctx, root, "session").startswith(f"Task {root} resumed")


def test_time_held_doesnt_count_against_a_subagents_due_time(
    ctx: Context, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = add_task(ctx, long_running=1, owner_session="long-chat", daily_budget_tokens=1000)
    child = add_task(ctx, parent=root, subagent=1, due=_iso(timedelta(minutes=30)))
    spend(ctx, "long-chat", 2000)
    assert team.hold_if_over_budget(ctx, get(ctx, root))
    assert get(ctx, child)["held"] == "ancestor" and get(ctx, child)["held_since"]
    # Held overnight; its 30 minutes were still to go when it was held.
    tomorrow = team._now() + timedelta(days=1)
    monkeypatch.setattr(team, "_now", lambda: tomorrow)
    team.resume_new_day(ctx)
    released = get(ctx, child)
    assert released["state"] == "working" and released["held_since"] is None
    assert released["due"] > team._iso(tomorrow + timedelta(minutes=29))


def test_every_chat_a_task_ran_in_counts_towards_its_spend(ctx: Context) -> None:
    root = add_task(ctx, long_running=1, owner_session="long-chat")
    child = add_task(ctx, parent=root, subagent=1, owner_session="second-try")
    with ctx.bus.db.transaction() as tx:
        team.record_session(tx, child, "first-try")
        team.record_session(tx, child, "second-try")
    spend(ctx, "first-try", 40000)
    spend(ctx, "second-try", 1000)
    spend(ctx, "long-chat", 500)
    assert team.tree_tokens(ctx.bus.db, root) == 41500
    # A lost run put back in line keeps what it spent.
    with ctx.bus.db.transaction() as tx:
        tx.execute("UPDATE team_tasks SET owner_session = NULL WHERE id = ?", (child,))
    assert team.tree_tokens(ctx.bus.db, root) == 41500


def test_a_long_task_is_told_once_when_its_budget_is_nearly_used(ctx: Context) -> None:
    root = add_task(ctx, long_running=1, owner_session="long-chat", budget_tokens=1000)
    spend(ctx, "long-chat", 500)
    assert team.take_notes(ctx, "long-chat") == ""
    spend(ctx, "long-chat", 400)
    told = team.take_notes(ctx, "long-chat")
    assert "Budget: task" in told and "save_checkpoint" in told and "end this run" in told
    assert team.take_notes(ctx, "long-chat") == ""
    # Its subagent's run is told too, when it's the one nearing the limit.
    child = add_task(ctx, parent=root, subagent=1, owner_session="sub-chat", budget_tokens=500)
    assert get(ctx, child)["state"] == "working"
    with ctx.bus.db.transaction() as tx:
        tx.execute("UPDATE team_tasks SET told = '[]' WHERE id = ?", (root,))
    assert "Budget: task" in team.take_notes(ctx, "sub-chat")


def test_a_new_day_tells_the_task_it_can_carry_on_as_nexusai(
    ctx: Context, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = add_task(ctx, long_running=1, owner_session="long-chat", daily_budget_tokens=1000)
    spend(ctx, "long-chat", 2000)
    team.hold_if_over_budget(ctx, get(ctx, root))
    assert get(ctx, root)["held"] == "budget_day"
    tomorrow = team._now() + timedelta(days=1)
    monkeypatch.setattr(team, "_now", lambda: tomorrow)
    team.resume_new_day(ctx)
    assert get(ctx, root)["state"] == "working"
    note = ctx.bus.db.fetch_all(
        "SELECT sender_agent, text FROM agent_channel WHERE task = ? ORDER BY id DESC LIMIT 1",
        (root,),
    )[0]
    assert note["sender_agent"] == team.HARNESS and "carry on" in note["text"]
    told, _ = team.fresh_text(ctx.bus.db, get(ctx, root))
    assert "from NexusAI: A new day" in told and "from the person" not in told


def test_raising_a_budget_tells_the_task_it_can_carry_on(ctx: Context) -> None:
    root = add_task(ctx, long_running=1, owner_session="long-chat", budget_tokens=1000)
    spend(ctx, "long-chat", 2000)
    team.hold_if_over_budget(ctx, get(ctx, root))
    assert get(ctx, root)["held"] == "budget_tree"
    team.continue_task(ctx, root, team.PERSON, budget_tokens=100000)
    assert get(ctx, root)["state"] == "working"
    told, _ = team.fresh_text(ctx.bus.db, get(ctx, root))
    assert "budget was raised to 100000" in told


def test_continuing_a_reported_task_says_nothing_runs(ctx: Context) -> None:
    task = add_task(ctx, state="reported", owner_session="chat")
    said = team.continue_task(ctx, task, team.PERSON, "also check X")
    assert "already reported, so nothing runs" in said
    assert get(ctx, task)["state"] == "reported"


def test_subagents_keep_running_while_their_long_task_waits_for_them(ctx: Context) -> None:
    root = add_task(ctx, long_running=1, owner_session="long-chat", state="waiting_event")
    add_task(ctx, parent=root, subagent=1, owner_session="sub-chat")
    assert not team.run_should_end(ctx, "sub-chat")
    team.pause(ctx, root, team.PERSON)
    assert team.run_should_end(ctx, "sub-chat")


def test_a_budget_hold_still_applies_while_a_long_task_waits_for_its_subagents(
    ctx: Context,
) -> None:
    root = add_task(
        ctx, long_running=1, owner_session="long-chat", state="waiting_event", budget_tokens=1000
    )
    add_task(ctx, parent=root, subagent=1, owner_session="sub-chat")
    spend(ctx, "sub-chat", 2000)
    assert team.run_should_end(ctx, "sub-chat")
    assert get(ctx, root)["state"] == "waiting_budget"


def test_a_task_cant_report_while_what_it_handed_out_is_open(ctx: Context) -> None:
    root = add_task(ctx, long_running=1, owner_session="long-chat")
    child = add_task(ctx, parent=root, subagent=1, owner_session="sub-chat", state="reported")
    said = team.close(
        ctx,
        session="long-chat",
        sender="session",
        task=root,
        action="report",
        outcome="All done",
        evidence=[],
    )
    assert said.startswith("Not done") and f"{child} (reported)" in said
    assert get(ctx, root)["state"] == "working"


def test_a_budget_too_small_for_one_run_is_refused_with_the_reason(ctx: Context) -> None:
    lead = team.cards.card(ctx.bus.db, "session")
    assert lead is not None
    _, refused = team._budget_for(ctx, lead, 5000, True)
    assert refused and "at least 50000" in refused
    _, refused = team._budget_for(ctx, lead, None, True, daily=5000)
    assert refused and "a day" in refused
    budget, refused = team._budget_for(ctx, lead, 80000, True, daily=30000)
    assert (budget, refused) == (80000, None)


def test_the_person_raises_a_long_tasks_daily_budget_and_it_carries_on(
    ctx: Context, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = add_task(
        ctx,
        long_running=1,
        owner_session="long-chat",
        daily_budget_tokens=20000,
        budget_tokens=500000,
    )
    spend(ctx, "long-chat", 25000)
    team.hold_if_over_budget(ctx, get(ctx, root))
    assert get(ctx, root)["held"] == "budget_day"
    # An agent can't raise it.
    said = team.continue_task(ctx, root, "session", daily_budget_tokens=100000)
    assert said.startswith("Not done")
    team.continue_task(ctx, root, team.PERSON, daily_budget_tokens=100000)
    assert get(ctx, root)["state"] == "working"
    assert get(ctx, root)["daily_budget_tokens"] == 100000
    told, _ = team.fresh_text(ctx.bus.db, get(ctx, root))
    assert "100000 tokens a day" in told
