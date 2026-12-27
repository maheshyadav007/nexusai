"""The small questions eval's own machinery, on a scripted model, so it's proven before it spends."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from fake_chatgpt import CHECKS
from nexusai.modules.agent import found_answer, gateway, wait_checks
from nexusai.modules.agent.prompts_builder import packaged
from nexusai.modules.agent.providers import ModelUnavailable, TextChunk
from test_team_eval import load

WRITE, JUDGE = found_answer.write, wait_checks.judge


@pytest.fixture
def small(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Any:
    # The runner sets these. monkeypatch puts them back afterwards.
    for name in ("APP_DATA", "ENV_FILE", "SECRETS_TEST_FILE"):
        monkeypatch.setenv(f"NEXUSAI_{name}", str(tmp_path / name))
    monkeypatch.setattr(gateway, "resolve_provider", gateway.resolve_provider)
    monkeypatch.setattr(found_answer, "write", WRITE)
    monkeypatch.setattr(wait_checks, "judge", JUDGE)
    return load("small_questions_eval")


class Knows:
    """Gives the right answer to everything, in order."""

    name = "script"

    def __init__(self, small: Any) -> None:
        self.sent: list[str] = []
        self.answers = [
            *(
                f"ASKS: it\nKIND: {s.kinds.split()[0]}\nTELLS: {'A new fact.' if s.news else 'NONE'}"
                for s in small.SAID
            ),
            *(
                "\n".join(
                    f"{'ABC'[place]}: {', '.join(str(n + 1) for n in want) or 'none'}"
                    for place, (_, want) in enumerate(came.items)
                )
                for came in small.CAME
            ),
            *(found.answer if found.says else "NONE" for found in small.FOUND),
        ]

    def stream(self, request: Any) -> Iterator[Any]:
        self.sent.append(request.messages[-1].text)
        yield TextChunk(self.answers[len(self.sent) - 1])


class SaysNo(Knows):
    def stream(self, request: Any) -> Iterator[Any]:
        text = request.messages[-1].text
        lines = [f"{letter}: none" for letter in "ABC" if f"\n{letter}. " in text]
        yield TextChunk("\n".join(lines) if "Came:" in text else "NONE")


class Away(Knows):
    def stream(self, request: Any) -> Iterator[Any]:
        raise ModelUnavailable("Away.")
        yield


def test_right_answers_are_counted_right(small: Any) -> None:
    script = Knows(small)
    report = small.run(script)
    assert [row for row in report["results"] if not row["right"]] == []
    assert len(script.sent) == report["asked"] == 104
    assert (report["no answer"], report["stopped"]) == (0, "")
    # The model sees what came just before a "yes", and the room by its name.
    [offer] = [text for text in script.sent if "dale" in text]
    assert "te avise" in offer
    assert any("in the room workshop" in text for text in script.sent)


def test_always_no_is_right_only_where_no_is(small: Any) -> None:
    found = small.run(SaysNo(small))["summary"]
    assert found["came"] == "13 of 31" and found["arrivals missed"] == 18
    assert found["note"] == "8 of 17" and found["notes missed"] == 9
    assert found["came, new wordings"] == "2 of 4"
    assert found["news missed"] == 13 and found["news where there was none"] == 0


def test_it_stops_when_the_model_is_away_or_the_budget_is_used(small: Any) -> None:
    away = small.run(Away(small))
    assert away["no answer"] == 3 and "three calls" in away["stopped"]
    assert "budget" in small.run(Knows(small), budget=0)["stopped"]


def test_the_browser_checks_fake_knows_every_question(small: Any) -> None:
    """It answers by words of the prompts, so a prompt that changes takes its answer along."""
    prompts = [packaged(f"{name}.md") for name in ("what-they-want", "worth-a-note", "is-it-here")]
    assert all(any(words in prompt for words in CHECKS) for prompt in prompts)
