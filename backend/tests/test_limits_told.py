"""TODO 101 and 113: what the person is told when a run stops, and the limits."""
# ruff: noqa: F401,F811

import json

import pytest

from nexusai.contracts.agent import SetDailyCap
from nexusai.kernel.module import Context
from nexusai.modules.agent import gateway, runtime, triggers, ui_stream
from nexusai.modules.agent import module as agent
from nexusai.modules.agent.context import TurnRequest
from test_mail_organization import ctx


def told(ctx: Context) -> list[str]:
    rows = ctx.bus.db.fetch_all("SELECT payload FROM events WHERE type = 'notification.requested'")
    return [json.loads(r["payload"])["title"] for r in rows]


def statuses(ctx: Context) -> list[str]:
    rows = ctx.bus.db.fetch_all("SELECT payload FROM events WHERE type = 'session.changed'")
    return [r["payload"] for r in rows if '"done"' in r["payload"]]


def test_held_runs_never_finish_and_are_told_once(
    ctx: Context, monkeypatch: pytest.MonkeyPatch
) -> None:
    engine = runtime.SessionRuntime(ctx)
    try:
        monkeypatch.setattr(engine, "_submit", lambda *_: None)
        engine.on_hold = triggers.Triggers(ctx, engine).hold_for_model
        for title in ("First", "Second"):
            session = engine.create(title, [], "scheduled").id
            turn = engine.dispatch(TurnRequest(session, "Test", "schedule"))
            assert engine._hold(session, turn, "Model offline.")
        assert statuses(ctx) == []
        assert told(ctx) == ["Work is waiting for the model"]
    finally:
        engine.close()


def test_a_typed_chat_that_fails_says_so(ctx: Context, monkeypatch: pytest.MonkeyPatch) -> None:
    engine = runtime.SessionRuntime(ctx)
    try:
        monkeypatch.setattr(engine, "_submit", lambda *_: None)
        session = engine.create("Typed", [], "session").id
        turn = engine.dispatch(TurnRequest(session, "Hello", runtime.PERSON))
        engine._finish(
            session, turn, ui_stream.UiTranslator(started=True), "failed", "Why.", "error"
        )
        assert told(ctx) == ["A chat stopped"]
    finally:
        engine.close()


def test_each_agents_limit_is_off_and_set_apart_from_the_daily_one(ctx: Context) -> None:
    before = gateway.usage_view(ctx)
    assert before.agent_cap == 0
    after = agent.set_daily_cap(SetDailyCap(daily_cap=500, per_agent=True), ctx)
    assert (after.agent_cap, after.daily_cap) == (500, before.daily_cap)
    assert agent.set_daily_cap(SetDailyCap(daily_cap=900), ctx).agent_cap == 500
