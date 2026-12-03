"""Profiles: what kind of research a book does. The rules stay; the words and ratings change."""

import pytest

from research_engine.contracts import TaskResult
from research_engine.contracts.messages import Criterion, Profile
from research_engine.engine import Engine, EngineError
from research_engine.profiles import ML_RESEARCH, PROFILES
from research_engine.store import MemoryStore
from research_engine.testing import FakeTools, FixedClock

GOAL = "Find ways to make sparse attention cheaper for long context."


def engine(external: bool = False) -> Engine:
    return Engine(MemoryStore(), tools=FakeTools(prior_art_external=external), clock=FixedClock())


def test_a_profile_sets_the_words_and_the_ratings_asked_for() -> None:
    e = engine()
    e.start("ml", "Sparse attention", GOAL, profile="ml-research")
    a = e.next_task("ml")
    assert a is not None
    assert "research ideas worth a paper in machine learning research" in a.prompt
    role = a.prompt.split("## Goal")[0]
    assert "3GPP" not in role and "patent" not in role
    assert '"impact": 0.5' in a.prompt and "impact: how much it would matter" in a.prompt


def test_the_default_is_3gpp_patents_as_before() -> None:
    e = engine()
    e.start("redcap", "RedCap", "Cut UE power.")
    a = e.next_task("redcap")
    assert a is not None
    assert "patentable ideas in 3GPP work" in a.prompt and '"patentability": 0.5' in a.prompt


def test_the_score_uses_the_profile_criteria_and_ignores_others() -> None:
    e = engine()
    e.start("ml", "Sparse attention", GOAL, profile=ML_RESEARCH)
    a = e.next_task("ml")
    assert a is not None
    out = e.submit_result(
        "ml",
        TaskResult.model_validate(
            {
                "task_id": a.task_id,
                "status": "done",
                "summary": "s",
                "reason": "r",
                "ratings": {
                    "novelty": 1,
                    "fit": 1,
                    "feasibility": 1,
                    "impact": 1,
                    "patentability": 0,
                },
            }
        ),
    )
    assert out.score == 0.8  # four ones and evidence 0; patentability is not this profile's


def test_a_result_with_none_of_the_criteria_gets_no_score() -> None:
    e = engine()
    e.start("ml", "Sparse attention", GOAL, profile="ml-research")
    a = e.next_task("ml")
    assert a is not None
    out = e.submit_result(
        "ml",
        TaskResult.model_validate(
            {
                "task_id": a.task_id,
                "status": "done",
                "summary": "s",
                "reason": "r",
                "ratings": {"x": 1},
            }
        ),
    )
    assert out.score is None


def test_public_research_may_send_its_question_to_outside_tools() -> None:
    for pid, refused in (("3gpp-patents", True), ("ml-research", False)):
        e = engine(external=True)
        e.start("b", "Sparse attention", GOAL, profile=pid)
        a = e.next_task("b")
        assert a is not None
        why = e.check_tool("b", a.task_id, "prior_art", {"query": GOAL})
        assert (why is not None) is refused, pid


def test_an_unknown_profile_is_refused_with_the_known_ones() -> None:
    with pytest.raises(EngineError, match="ml-research"):
        engine().start("b", "x", "y", profile="astrology")


def test_a_custom_profile_is_kept_in_the_book() -> None:
    mine = Profile(
        id="market",
        domain="the EV charger market",
        aim="gaps a product could fill",
        criteria=[Criterion(name="size", means="how big the gap is")],
        confidential=True,
    )
    e = engine()
    e.start("ev", "Chargers", "Where is the gap?", profile=mine)
    assert e.book("ev").state.profile == mine
    again = Engine(e.store, clock=FixedClock())  # a later process folds it from the book
    assert again.book("ev").state.profile == mine
    assert set(PROFILES) == {"3gpp-patents", "ml-research", "general"}
