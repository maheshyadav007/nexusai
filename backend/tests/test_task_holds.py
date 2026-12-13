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


def test_an_agent_cant_give_a_task_less_than_the_usual_budget(ctx: Context) -> None:
    """Asked-for budgets of 12,000 were refused and starved a whole team run (2026-12-13): the
    usual budget, 5M unless the person changes it, is the least a task gets."""
    lead = team.cards.card(ctx.bus.db, "session")
    assert lead is not None
    usual = team.budget_settings(ctx)
    assert (usual.task_tokens, usual.long_task_tokens) == (5_000_000, 5_000_000)
    assert team._budget_for(ctx, lead, 12000, False) == (5_000_000, None)
    assert team._budget_for(ctx, lead, 5000, True, daily=5000) == (5_000_000, None)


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


def test_the_persons_usual_budgets_are_what_work_gets_when_none_is_named(ctx: Context) -> None:
    lead = team.cards.card(ctx.bus.db, "session")
    assert lead is not None
    usual = team.budget_settings(ctx)
    assert usual.long_task_daily_tokens is None
    team.save_budget_settings(
        ctx,
        usual.model_copy(
            update={
                "task_tokens": 40000,
                "long_task_tokens": 250000,
                "long_task_daily_tokens": 60000,
            }
        ),
    )
    assert team._budget_for(ctx, lead, None, False) == (40000, None)
    assert team._budget_for(ctx, lead, None, True) == (250000, None)
    # Named by whoever gives it: more than the usual wins, less is raised to it.
    assert team._budget_for(ctx, lead, 400000, True) == (400000, None)
    assert team._budget_for(ctx, lead, 90000, True) == (250000, None)
    assert team.budget_settings(ctx).long_task_daily_tokens == 60000


def test_budgets_below_a_run_cant_be_saved(config: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(gateway, "resolve_provider", lambda _: (Quiet(), "quiet-model"))
    with TestClient(create_app(config), base_url="http://127.0.0.1:4100") as client:
        shown = client.post("/api/queries/budgets.get", json={}).json()
        refused = client.post(
            "/api/commands/budgets.save", json={**shown, "long_task_tokens": 5000}
        )
        assert refused.status_code == 422
        saved = client.post(
            "/api/commands/budgets.save", json={**shown, "long_task_daily_tokens": 80000}
        )
        assert saved.status_code == 200 and saved.json()["long_task_daily_tokens"] == 80000


def test_resuming_after_raising_the_usual_budget_lifts_the_task_to_it(ctx: Context) -> None:
    """Found 2026-12-06: the person raised the usual budget in Back office and pressed Resume on
    a task held for its 5,000-token budget; nothing happened."""
    root = add_task(ctx, long_running=1, owner_session="long-chat", budget_tokens=50000)
    spend(ctx, "long-chat", 60000)
    team.hold_if_over_budget(ctx, get(ctx, root))
    assert get(ctx, root)["held"] == "budget_tree"
    team.save_budget_settings(
        ctx, team.budget_settings(ctx).model_copy(update={"long_task_tokens": 50000})
    )
    # The usual is no more: it stays held, with the reason.
    assert team.resume(ctx, root, team.PERSON).startswith("Not resumed")
    # An agent's resume doesn't raise anything.
    assert team.resume(ctx, root, "session").startswith("Not resumed")
    # Raising the usual one lets it carry on by itself; no Resume needed.
    team.save_budget_settings(
        ctx, team.budget_settings(ctx).model_copy(update={"long_task_tokens": 300000})
    )
    assert get(ctx, root)["budget_tokens"] == 300000 and get(ctx, root)["state"] == "working"
    told, _ = team.fresh_text(ctx.bus.db, get(ctx, root))
    assert "budget was raised to 300000 tokens" in told


def test_raising_the_usual_budget_lets_held_work_carry_on_by_itself(ctx: Context) -> None:
    held = add_task(ctx, long_running=1, owner_session="a-chat", budget_tokens=50000)
    paused = add_task(ctx, long_running=1, owner_session="b-chat", budget_tokens=50000)
    spend(ctx, "a-chat", 60000)
    spend(ctx, "b-chat", 60000)
    team.hold_if_over_budget(ctx, get(ctx, held))
    team.pause(ctx, paused, team.PERSON)
    usual = team.budget_settings(ctx)
    carried_on = team.save_budget_settings(
        ctx, usual.model_copy(update={"long_task_tokens": 400000})
    )
    assert carried_on == [held]
    assert get(ctx, held)["state"] == "working" and get(ctx, held)["budget_tokens"] == 400000
    # What the person paused stays paused, with its own budget.
    assert get(ctx, paused)["state"] == "paused" and get(ctx, paused)["budget_tokens"] == 50000


def test_resuming_with_no_usual_daily_cap_drops_a_tasks_small_one(ctx: Context) -> None:
    """Found 2026-12-06: a task with 5,000 a day stayed held after the person raised their
    budgets and resumed it, as its own daily cap was kept."""
    root = add_task(
        ctx, long_running=1, owner_session="long-chat", budget_tokens=5000, daily_budget_tokens=5000
    )
    spend(ctx, "long-chat", 11000)
    team.hold_if_over_budget(ctx, get(ctx, root))
    usual = team.budget_settings(ctx)
    assert usual.long_task_daily_tokens is None
    team.save_budget_settings(ctx, usual.model_copy(update={"task_tokens": 100000}))
    row = get(ctx, root)
    assert row["state"] == "working"
    assert row["budget_tokens"] == usual.long_task_tokens and row["daily_budget_tokens"] is None
