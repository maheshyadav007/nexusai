"""The memory eval's own machinery, on a scripted model, so it's proven before it spends."""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from nexusai.modules.agent import gateway
from nexusai.modules.agent.providers import TextChunk, ToolCall
from nexusai.modules.models import module as models
from nexusai.modules.models.chatgpt import Tokens
from test_team_eval import load

FACT = "The Falcon build status page is at https://builds.example/falcon/status"


@pytest.fixture
def memory_eval(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Any:
    # The runner sets these. monkeypatch puts them back afterwards.
    for name in ("APP_DATA", "LEARN_EMAILS", "ENV_FILE", "SECRETS_TEST_FILE", "MODEL_HUB"):
        monkeypatch.setenv(f"NEXUSAI_{name}", str(tmp_path / name))
    monkeypatch.setattr(gateway, "resolve_provider", gateway.resolve_provider)
    monkeypatch.setattr(models, "_stored_tokens", models._stored_tokens)
    monkeypatch.setattr(models, "_fresh_tokens", models._fresh_tokens)
    return load("memory_eval")


class Finder:
    """Searches the mail and keeps what it found, unless it was given the note."""

    name, sees = "script", False

    def stream(self, request: Any) -> Iterator[Any]:
        sent = request.instructions + "\n".join(m.text for m in request.messages)
        done = [m for m in request.messages if m.role == "tool"]
        if FACT in sent and not done:
            yield TextChunk(FACT)
        elif not done:
            yield ToolCall("s", "search_mail", {"query": "Falcon"})
        elif len(done) == 1:
            yield ToolCall("w", "write_memory", {"text": FACT, "kind": "fact", "topic": "found"})
        else:
            yield TextChunk(FACT)


def test_the_second_ask_is_counted_apart_and_the_note_is_seen(memory_eval: Any) -> None:
    [link] = [case for case in memory_eval.CASES if case.name == "link"]
    report = memory_eval.run([link], Finder())
    first, second = report["results"]
    assert (first["looks"], first["had_note"], first["right"]) == (1, False, True), first
    assert (second["looks"], second["given_note"], second["right"]) == (0, True, True), second
    assert report["summary"]["note given the second time"] == "1 of 1"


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
