"""What the person puts beside a message (PC-36 to PC-41): any mix of mail, documents, Messenger
rooms and web pages, read by Posty and kept with the message it went with."""
# ruff: noqa: F811

import threading
from typing import Any

import pytest
from fastapi.testclient import TestClient

import fake_messages
from fake_mail import FakeMail, make_mail
from nexusai.modules.agent import attached, tools, web
from nexusai.modules.agent.module import current
from nexusai.modules.agent.providers import TextChunk
from test_agent_work import (  # noqa: F401
    Script,
    app_config,
    client,
    connect,
    fake,
    script,
    thread_named,
    wait,
)
from test_chat_engine import chat, new_session

PAGE = "# Support plans [link](https://x.example)\n\nThe gold plan answers within an hour."


def do(client: TestClient, name: str, status: int = 200, **body: Any) -> Any:
    response = client.post(f"/api/commands/{name}", json=body)
    assert response.status_code == status, response.text
    return response.json()


def ask(client: TestClient, name: str, **body: Any) -> Any:
    return client.post(f"/api/queries/{name}", json=body).json()


def waiting(client: TestClient, session: str) -> list[str]:
    return [item["ref"] for item in ask(client, "session.context", id=session)["items"]]


def upload(client: TestClient, name: str, words: str) -> str:
    key: str = client.post(
        "/api/documents/upload", params={"name": name}, content=words.encode()
    ).json()["key"]
    wait(
        lambda: ask(client, "documents.get", key=key)["document"]["status"] != "pending", "the file"
    )
    return f"document:{key}"


def a_room(client: TestClient) -> str:
    do(
        client,
        "messages.sources.save",
        source=fake_messages.source("knox", "push", fake_messages.KNOX_LIKE),
    )
    do(
        client,
        "messages.ingest",
        **fake_messages.batch(
            "knox",
            [fake_messages.room("vendors", "vendor-review")],
            [fake_messages.message("k1", "vendors", fake_messages.ANA, "The audit report is late")],
        ),
    )
    return f"room:{ask(client, 'messages.rooms')['rooms'][0]['id']}"


def test_a_mix_is_read_together_and_stays_with_its_message(
    client: TestClient, script: Script, fake: FakeMail, monkeypatch: pytest.MonkeyPatch
) -> None:
    connect(client, fake)
    fake.state.deliver(make_mail(subject="Revised quote", body="The yearly price is 42,000"))
    mail = f"thread:{thread_named(client, 'Revised quote')['id']}"
    monkeypatch.setattr(web, "read", lambda _url: PAGE)
    page = do(client, "chat.readLink", url="https://contoso.example/plans")
    assert page == {
        "url": "https://contoso.example/plans",
        "title": "Support plans link",
        "problem": None,
    }
    refs = [
        mail,
        upload(client, "budget.txt", "The budget is 40,000"),
        a_room(client),
        "link:https://contoso.example/plans",
    ]
    session = new_session(client)
    # One by one, as they're gathered from different pages. The same one twice stays one.
    for ref in [*refs, mail]:
        do(client, "session.attach", id=session, refs=[ref])
    items = ask(client, "session.context", id=session)["items"]
    assert [(i["ref"], i["label"], i["detail"]) for i in items] == [
        (refs[0], "Revised quote", "Priya Nair"),
        (refs[1], "budget.txt", ""),
        (refs[2], "vendor-review", items[2]["detail"]),
        (refs[3], "Support plans link", ""),
    ]
    assert items[2]["detail"]
    script.default = [TextChunk("ok")]
    chat(client, session, "Which one fits?")
    sent = script.requests[-1].messages[0].text
    for words in ("42,000", "40,000", "The audit report is late", "within an hour"):
        assert words in sent
    # The box is empty for the next message, and what went stands with the question.
    assert waiting(client, session) == []
    said = ask(client, "session.get", id=session)["messages"][0]
    assert said["metadata"]["attached"] == items
    # The person gave the link, so the rest of the page can be read; no other one.
    ctx = current().ctx
    assert tools.person_asked_for(ctx, session, ["https://contoso.example/plans"])
    assert not tools.person_asked_for(ctx, session, ["https://other.example/plans"])
    # Trying again sends the same things and keeps showing them.
    chat(client, session, "Which one fits?", retry=True)
    assert "The audit report is late" in script.requests[-1].messages[0].text
    again = ask(client, "session.get", id=session)["messages"][0]
    assert again["metadata"]["attached"] == items


def test_a_page_that_cant_be_opened_says_so_before_and_to_posty(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(_url: str) -> str:
        raise web.WebUnavailable("unavailable", "HTTP 403")

    monkeypatch.setattr(web, "read", refuse)
    found = do(client, "chat.readLink", url="https://closed.example/a/b/")
    assert found["title"] == "closed.example/a/b" and found["problem"] == "HTTP 403"
    ctx = current().ctx
    assert "couldn't be opened: HTTP 403" in attached.resolve(
        ctx, "link:https://closed.example/a/b/"
    )
    # A page that failed is tried again; one that was read isn't fetched twice.
    monkeypatch.setattr(web, "read", lambda _url: PAGE)
    assert do(client, "chat.readLink", url="https://closed.example/a/b/")["problem"] is None
    monkeypatch.setattr(web, "read", refuse)
    assert do(client, "chat.readLink", url="https://closed.example/a/b/")["problem"] is None
    do(client, "chat.readLink", 422, url="file:///etc/passwd")


def test_too_much_together_is_shared_out_and_says_how_to_read_on(client: TestClient) -> None:
    ctx = current().ctx
    refs = [upload(client, "short.txt", "Only this line.")]
    refs += [upload(client, f"long-{n}.txt", f"Part {n}. " + "word " * 6000) for n in range(5)]
    said = attached.text(ctx, refs)
    assert len(said) <= ctx.config.agent.max_attached_chars + 200 * len(refs)
    assert "Only this line." in said
    for n in range(5):
        assert f"Part {n}." in said
    assert said.count("Read the rest with read_document") == 5


def test_a_long_conversation_keeps_its_newest_messages(client: TestClient, fake: FakeMail) -> None:
    connect(client, fake)
    ids = [f"<long-{n}@example.com>" for n in range(4)]
    for n, message_id in enumerate(ids):
        fake.state.deliver(
            make_mail(
                subject="Long one" if n == 0 else "Re: Long one",
                body=f"Number {n} says " + "word " * 1000,
                message_id=message_id,
                **({"references": ids[0], "in_reply_to": ids[0]} if n else {}),
            )
        )
    thread = thread_named(client, "Long one")
    wait(lambda: thread_named(client, "Long one")["message_count"] == 4, "the whole conversation")
    said = attached.resolve(current().ctx, f"thread:{thread['id']}", 11_000)
    assert "Number 3 says" in said and "Number 0 says" not in said
    assert "2 earlier messages aren't here" in said


def test_a_message_that_waits_takes_what_was_in_the_box(client: TestClient, script: Script) -> None:
    first, second = upload(client, "a.txt", "Alpha words"), upload(client, "b.txt", "Beta words")
    session = new_session(client)
    script.gate = threading.Event()
    done = threading.Thread(target=chat, args=(client, session, "Start"))
    done.start()
    wait(lambda: ask(client, "session.get", id=session)["active"], "the first run")
    do(client, "session.attach", id=session, refs=[first])
    [queued] = do(client, "session.queue.add", session=session, text="About this")["items"]
    assert [item["label"] for item in queued["attached"]] == ["a.txt"]
    # Added after it was sent, so it's for the next message.
    do(client, "session.attach", id=session, refs=[second])
    script.gate.set()
    done.join(20)

    def sent() -> list[str]:
        return [r.messages[-1].text for r in script.requests if "About this" in r.messages[-1].text]

    wait(lambda: bool(sent()), "the waiting message")
    told = sent()[0]
    assert "Alpha words" in told and "Beta words" not in told
    assert waiting(client, session) == [second]


def test_no_more_than_a_message_takes(client: TestClient) -> None:
    session = new_session(client)
    do(client, "session.attach", id=session, refs=[f"text:{n}" for n in range(19)])
    error = do(client, "session.attach", 422, id=session, refs=["text:a", "text:b"])
    assert error["code"] == "session.attached_full"
    assert len(waiting(client, session)) == 19
