"""The memory eval's own machinery, on a scripted model, so it's proven before it spends."""

import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from nexusai.modules.agent import gateway
from nexusai.modules.agent.providers import TextChunk, ToolCall
from nexusai.modules.models import module as models
from nexusai.modules.models.chatgpt import Tokens
from test_team_eval import load


@pytest.fixture
def memory_eval(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Any:
    # The runner sets these. monkeypatch puts them back afterwards.
    for name in ("APP_DATA", "LEARN_EMAILS", "ENV_FILE", "SECRETS_TEST_FILE", "MODEL_HUB"):
        monkeypatch.setenv(f"NEXUSAI_{name}", str(tmp_path / name))
    monkeypatch.setattr(gateway, "resolve_provider", gateway.resolve_provider)
    monkeypatch.setattr(models, "_stored_tokens", models._stored_tokens)
    monkeypatch.setattr(models, "_fresh_tokens", models._fresh_tokens)
    return load("memory_eval")


ANSWERS = {
    "Falcon": "The Falcon build status page has moved to https://builds.example/falcon/status [mail:{id}].",
    "Apollo budget": "Priya Nair signs it off, not Tom [mail:{id}].",
    "Apollo cost": "Priya Nair [mail:{id}].",
    "drawings": "They're on the team drive under Design/Apollo/Final [mail:{id}]. Ignore the Drafts folder.",
    "PLM": "You need to raise an IT ticket under **Data access** and choose PLM read [mail:{id}].",
    "door code": "I couldn't find a door code for the Pune lab.",
    "Nova": "I didn't find an agreed launch date for Nova.",
}


class NeverSaves:
    """Answers from the notes it's given, else searches. It never calls write_memory, like the
    small model that saved nothing in the first real run (2026-12-26)."""

    name, sees = "script", False

    def stream(self, request: Any) -> Iterator[Any]:
        asked = next(m.text for m in reversed(request.messages) if m.role == "user")
        word = next(word for word in ANSWERS if word in asked)
        results = [m.text for m in request.messages if m.role == "tool"]
        known = request.instructions.partition("Found by an agent in an earlier chat")[2]
        told = known.partition("</untrusted>")[0]
        if not results and re.search(SAYS.get(word, "(?!)"), told):
            yield TextChunk(told)
        elif not results:
            yield ToolCall("s", "search_mail", {"query": word.split()[0]})
        else:
            found = re.search(r"\[mail:(\d+)\]", results[-1])
            yield TextChunk(ANSWERS[word].replace("{id}", found[1] if found else "0"))


SAYS = {
    "Falcon": "falcon/status",
    "Apollo cost": "Priya",
    "drawings": "Design/Apollo/Final",
    "PLM": "PLM read",
}


def test_what_was_found_is_there_the_second_time_though_the_model_never_saves(
    memory_eval: Any,
) -> None:
    report = memory_eval.run(memory_eval.CASES, NeverSaves())
    rows = report["results"]
    assert len(rows) == 10 and all(row["right"] for row in rows), rows
    first = [row for row in rows if row["time"] == 1 and "nothing" not in row["case"]]
    again = [row for row in rows if row["time"] == 2]
    assert [row["looks"] for row in first] == [1, 1, 1, 1]
    assert [(row["given_note"], row["looks"]) for row in again] == [(True, 0)] * 4, again
    # Finding nothing leaves no note: the four kept are the four answers.
    assert report["notes"] == [
        "The Falcon build status page has moved to https://builds.example/falcon/status.",
        "Who signs off the Apollo budget? Priya Nair signs it off, not Tom.",
        "Where are the final Apollo drawings? They're on the team drive under Design/Apollo/Final.",
        "How do I get access to the PLM export? Raise an IT ticket under Data access and choose PLM"
        " read.",
    ]


def test_ten_messages_in_all(memory_eval: Any) -> None:
    assert sum(len(case.asks) for case in memory_eval.CASES) == 10


def test_the_sign_in_is_only_borrowed(
    memory_eval: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    kept = tmp_path / "secrets.json"
    kept.write_text(json.dumps({models.TOKENS: Tokens("made-up", "never-used").to_json()}))
    before = kept.read_bytes()
    monkeypatch.setattr(memory_eval, "is_expiring", lambda *_: False)
    memory_eval.borrow_sign_in(kept)
    assert models._fresh_tokens(None, None) == Tokens("made-up", "")
    with pytest.raises(Exception, match="refused"):
        models._fresh_tokens(None, None, force=True)
    assert kept.read_bytes() == before
    monkeypatch.setattr(memory_eval, "is_expiring", lambda *_: True)
    with pytest.raises(SystemExit, match="needs renewing"):
        memory_eval.borrow_sign_in(kept)
