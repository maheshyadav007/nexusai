"""IL-54: for each message they type, the app looks in the person's documents while it searches
memory, and gives only what stands out."""
# ruff: noqa: F811

import time
from typing import Any

import pytest
from fastapi.testclient import TestClient

from fake_mail import FakeMail, make_mail
from nexusai.modules.agent import first_look
from nexusai.modules.agent.module import current
from nexusai.modules.agent.providers import TextChunk, ToolCall
from nexusai.modules.documents import module as documents
from test_agent_work import (  # noqa: F401  (fixtures)
    Script,
    app_config,
    client,
    connect,
    fake,
    run_tool,
    script,
    thread_named,
    triaged,
    wait,
)
from test_il_findings import LINK, found


def upload(name: str, text: str) -> str:
    """A file of theirs, once its words are read."""
    key = documents.save_upload(current().ctx, name, text.encode()).key
    db = current().ctx.bus.db
    wait(
        lambda: db.fetch_all("SELECT 1 FROM documents WHERE id = ? AND text != ''", (key[2:],)),
        name,
    )
    return key


def ask(client: TestClient, script: Script, text: str) -> str:
    """The prompt a new chat is sent for this message."""
    script.requests.clear()
    script.replies = [[TextChunk("ok")]]
    session = client.post("/api/commands/session.create", json={}).json()["id"]
    with client.stream("POST", "/api/sessions/chat", json={"id": session, "text": text}) as r:
        list(r.iter_lines())
    return str(script.requests[0].instructions)


def test_a_matching_note_and_a_matching_document_both_arrive(
    client: TestClient, script: Script
) -> None:
    run_tool(client, script, found(), "go")
    key = upload("Falcon release plan.txt", "Intro\nThe Falcon build ships on 12 March.\nEnd")
    upload("Lunch menu.txt", "Soup and bread")
    told = ask(client, script, "Can you tell me when the falcon build ships?")
    assert LINK in told
    looked = told.split("The app searched their documents", 1)[1]
    listed = looked.split("<untrusted>", 1)[1].split("</untrusted>", 1)[0]
    assert f"[doc:{key}] Falcon release plan.txt" in listed
    assert "The Falcon build ships on 12 March." in listed and "Soup" not in told
    # The run's record says what was given, and the document can be cited.
    db = current().ctx.bus.db
    assert key in db.fetch_all("SELECT memory FROM model_calls ORDER BY id DESC")[0]["memory"]
    assert db.fetch_all("SELECT 1 FROM agent_turn_sources WHERE kind = 'doc' AND ref = ?", (key,))


@pytest.mark.parametrize(
    "text", ["What's for dinner?", "thanks, do it", "ok", "please check the weather in Pune"]
)
def test_nothing_is_added_when_nothing_matches(
    client: TestClient, script: Script, text: str
) -> None:
    upload("Falcon release plan.txt", "The Falcon build ships on 12 March, check it please.")
    told = ask(client, script, text)
    assert "These may be about it" not in told and "call search_mail before" not in told


def test_a_word_in_passing_is_not_a_match() -> None:
    assert first_look.words_of("Can you please find me the latest email?") == []
    assert first_look.words_of("Send Ravi the PLM budget") == ["ravi", "plm", "budget"]


def test_one_shared_word_deep_in_a_long_text_is_not_enough(client: TestClient) -> None:
    upload("Minutes.txt", "Ravi spoke about the canteen and the parking lot.")
    ctx = current().ctx
    assert documents.look(ctx, ["ravi", "plm", "budget"], "Send Ravi the PLM budget", 5) == []
    [only] = documents.look(ctx, ["ravi", "parking"], "What did Ravi say about parking", 5)
    assert only.line and "Ravi spoke" in only.line


def test_a_word_in_every_name_says_nothing(client: TestClient) -> None:
    for n in range(8):
        upload(f"Report {n}{n}.txt", f"number {n}")
    ctx = current().ctx
    assert documents.look(ctx, ["report"], "the report", 5) == []


def test_a_slow_search_does_not_hold_up_the_reply(
    client: TestClient, script: Script, monkeypatch: pytest.MonkeyPatch
) -> None:
    def slow(*_: Any) -> list[Any]:
        time.sleep(1.5)
        return []

    monkeypatch.setattr(documents, "look", slow)
    monkeypatch.setattr(first_look, "SECONDS", 0.2)
    ctx = current().ctx
    mode = first_look.policy.mode_for_context(ctx.bus.db, {})
    started = time.monotonic()
    looking = first_look.start(ctx, "Where is the Falcon build?", mode, {"search_documents"})
    assert looking is not None and looking.found() == first_look.Seen()
    assert time.monotonic() - started < 0.6


def test_a_failing_search_does_not_stop_the_reply(
    client: TestClient, script: Script, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_: Any) -> list[Any]:
        raise RuntimeError("index gone")

    monkeypatch.setattr(documents, "look", broken)
    assert "The app searched their documents" not in ask(client, script, "the Falcon build")


def test_turned_off_it_does_not_look(client: TestClient, script: Script) -> None:
    upload("Falcon release plan.txt", "The Falcon build ships on 12 March.")
    now = client.post("/api/queries/permissions.get").json()
    now["tools"] = {**now["tools"], "search_documents": "off"}
    assert client.post("/api/commands/permissions.save", json=now).status_code == 200
    assert "The app searched their documents" not in ask(client, script, "the Falcon build")


def test_an_attachment_is_named_without_its_words_and_never_from_mail_kept_from_the_ai(
    client: TestClient, fake: FakeMail
) -> None:
    for subject in ("Open", "Secret"):
        fake.state.deliver(
            make_mail(
                subject=subject,
                attachments=[(f"Falcon {subject}.txt", "text/plain", b"Falcon falcon")],
            )
        )
    connect(client, fake)
    hidden = thread_named(client, "Secret")["id"]
    thread_named(client, "Open")
    ctx = current().ctx
    with ctx.bus.db.transaction() as tx:
        tx.execute(
            "UPDATE threads SET category = 'Automated', named = NULL WHERE id = ?", (hidden,)
        )
    [only] = documents.look(ctx, ["falcon"], "the Falcon file", 5)
    # Anyone can send one, so what it says isn't put before the agent unasked.
    assert only.name == "Falcon Open.txt" and only.line is None


def test_a_question_is_told_where_to_look_and_a_job_is_not(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    connect(client, fake)
    fake.state.deliver(make_mail("PLM access", body="For the PLM export, raise an IT ticket."))
    triaged(client, "PLM access")
    asked = "Someone new needs to read the PLM export. What should they do?"
    told = ask(client, script, asked)
    assert "nothing fits" in told and "plm (1), export (1)" in told
    assert "call search_mail before you reply" in told and "raise an IT ticket" not in told
    assert "call search_mail before" not in ask(client, script, "Draft a note on the PLM export")
    assert "call search_mail before" not in ask(client, script, "Where is the zeppelin?")


def test_searching_on_for_what_is_not_there_is_told_to_stop(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    connect(client, fake)
    fake.state.deliver(make_mail("Nova catch-up", body="Good chat about Nova."))
    triaged(client, "Nova catch-up")
    words = ["Nova", "Nova launch zebra", "Nova quagga", "Nova quagga"]
    script.replies = [
        *([ToolCall(f"s{n}", "search_mail", {"query": q})] for n, q in enumerate(words)),
        [TextChunk("It isn't there.")],
    ]
    script.requests.clear()
    session = client.post("/api/commands/session.create", json={}).json()["id"]
    body = {"id": session, "text": "What launch date did we agree for Nova?"}
    with client.stream("POST", "/api/sessions/chat", json=body) as r:
        list(r.iter_lines())
    results = [m.text for m in script.requests[-1].messages if m.role == "tool"]
    assert ["found nothing new" in text for text in results] == [False, False, True, True]
