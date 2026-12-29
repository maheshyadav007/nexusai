# ruff: noqa: F811
"""Mail quoted inside an email is read and found when the conversation hasn't got it already:
what a forward brings, or what a late reply quotes. Quotes of mail that's here are still left out."""

from datetime import UTC, datetime
from email.utils import format_datetime
from pathlib import Path
from typing import Any

import pytest

from fake_mail import FakeMail, make_mail
from nexusai.contracts.mail import MoveThread
from nexusai.kernel.database import Database
from nexusai.modules.agent import attached, mail_agent, summaries
from nexusai.modules.mail import module as mail
from nexusai.modules.mail import quotes, store
from test_agent_sync import ctx_of, tool_said
from test_agent_work import (  # noqa: F401  (fixtures)
    Script,
    app_config,
    client,
    connect,
    fake,
    script,
    thread_named,
    wait,
)
from test_mcp_server import App, agent, app, said  # noqa: F401  (fixtures)

SAID = "The zanzibar launch moves to 14 January, please confirm the budget."
HEAD = "From: Ravi Kumar <ravi@corp.example>\nSent: Monday\nTo: Priya\nSubject: Launch\n\n"
FORWARDS = {
    "outlook": f"FYI\n\n{HEAD}{SAID}",
    "outlook line": f"FYI\n\n________________________________\n{HEAD}{SAID}",
    "outlook original": f"FYI\n\n-----Original Message-----\n{HEAD}{SAID}",
    "gmail": f"FYI\n\n---------- Forwarded message ---------\nFrom: Ravi\nDate: Mon\n\n{SAID}",
    "apple": f"FYI\n\nBegin forwarded message:\n\n> From: Ravi\n> Subject: Launch\n> \n> {SAID}",
    "thunderbird": f"FYI\n\n-------- Forwarded Message --------\nSubject: Launch\n\n{SAID}",
    "korean": f"FYI\n\n보낸 사람: Ravi\n보낸 날짜: 월요일\n제목: Launch\n\n{SAID}",
    "no note": f"---------- Forwarded message ---------\nFrom: Ravi\n\n{SAID}",
    "added late": f"Adding you.\n\nOn Mon, 28 Dec 2026 at 10:00, Ravi wrote:\n> {SAID}",
}
OUTLOOK_HTML = (
    "<html><body><p class=MsoNormal>FYI</p><div><p class=MsoNormal><b>From:</b> Ravi Kumar<br>"
    f"<b>Sent:</b> Monday<br><b>Subject:</b> Launch</p></div><p>{SAID}</p></body></html>"
)


def html_only(subject: str, html: str) -> bytes:
    return (
        f"From: Priya <priya@example.com>\r\nTo: me@example.com\r\nSubject: {subject}\r\n"
        f"Date: {format_datetime(datetime.now(UTC))}\r\nMessage-ID: <html@example.com>\r\n"
        f"MIME-Version: 1.0\r\nContent-Type: text/html; charset=utf-8\r\n\r\n{html}"
    ).encode()


@pytest.mark.parametrize("name", FORWARDS)
def test_what_a_forward_brings_is_kept(name: str) -> None:
    assert SAID in quotes.kept([(1, FORWARDS[name])])[1]


def test_a_chain_already_here_is_not_repeated() -> None:
    first = "Shall we meet on Tuesday to talk about the harbour plan?\n\nPriya"
    second = f"Tuesday works.\n\nOn Mon, 3 Jan 2026 at 10:00, Priya <p@x.example> wrote:\n> {first.replace(chr(10), chr(10) + '> ')}"
    # Plain text that Gmail wrapped, with a quote inside the quote.
    nested = "\n".join(f"> {line}" for line in second.splitlines())
    third = f"Booked.\n\nOn Tue, 4 Jan 2026 at 09:00, Me\n<me@x.example> wrote:\n{nested}"
    assert quotes.kept([(1, first), (2, second), (3, third)]) == {}
    # Without the first email, its words are kept once, where they're first quoted.
    left = quotes.kept([(2, second), (3, third)])
    assert list(left) == [2] and "harbour plan" in left[2] and "Tuesday works" not in left[2]


def test_an_answer_written_inside_the_quote_is_kept() -> None:
    asked = "Can the harbour team start in March?"
    answer = f"See below.\n\nOn Mon, 3 Jan 2026, Priya wrote:\n> {asked}\nYes, from the 9th."
    assert "Yes, from the 9th." in quotes.kept([(1, asked), (2, answer)])[2]


def test_a_short_quote_is_only_known_as_a_whole_email() -> None:
    quote = "Ok.\n\nOn Mon, 3 Jan 2026, Priya wrote:\n> Not approved"
    assert (
        "Not approved" in quotes.kept([(1, "It was not approved in May, was it?"), (2, quote)])[2]
    )
    assert quotes.kept([(1, "Not approved"), (2, quote)]) == {}


def test_posty_and_the_mail_agent_read_and_find_a_forward(
    client: Any, script: Script, fake: FakeMail
) -> None:
    for name, body in FORWARDS.items():
        fake.state.deliver(make_mail(subject=f"FW: {name}", body=body))
    fake.state.deliver(html_only("FW: html", OUTLOOK_HTML))
    connect(client, fake)
    ctx = ctx_of(client)
    for name in [*FORWARDS, "html"]:
        thread = thread_named(client, f"FW: {name}")["id"]
        assert SAID in tool_said(client, script, "read_thread", {"thread_ids": [thread]}), name
        assert SAID in mail_agent._thread_text(ctx, thread, 10, 20_000)[2], name
        assert SAID in attached.resolve(ctx, f"thread:{thread}"), name
        assert SAID in summaries._sources(ctx, thread)[0]["text"], name
    assert "zanzibar" in tool_said(client, script, "search_mail", {"query": "zanzibar"})


def test_a_long_email_says_it_was_cut(client: Any, script: Script, fake: FakeMail) -> None:
    fake.state.deliver(make_mail(subject="Long", body=f"FYI\n\n{HEAD}" + "word " * 8000))
    connect(client, fake)
    thread = thread_named(client, "Long")["id"]
    assert "[Cut here" in tool_said(client, script, "read_thread", {"thread_ids": [thread]})


async def test_front_desk_reads_and_finds_a_forward(app: App, tmp_path: Path) -> None:
    """Through the real program, as another app connects."""
    threads = {name: app.email(f"FW: {name}", body)[0] for name, body in FORWARDS.items()}
    _, key = app.connect()
    async with agent(tmp_path, key) as desk:
        for name, thread in threads.items():
            assert SAID in await said(desk, "read_thread", thread_id=thread), name
        found = await said(desk, "search_mail", query="zanzibar")
        assert all(f"[{thread}]" in found for thread in threads.values())
        assert "zanzibar" in found.split("[", 1)[1]


def test_front_desk_never_shows_left_out_mail_through_a_quote(app: App) -> None:
    thread, first = app.email("Launch", SAID, days=200)
    # Quoted with words changed, so it can't be told that it's the older email.
    quote = f"Offline today.\n\nOn Mon, 3 Jan 2026, Ravi wrote:\n> Note: {SAID} Thanks"
    app.email("Re: Launch", quote, days=1, reply_to=first)
    identifier, key = app.connect(days=30)
    read = app.ask(key, "read_thread", thread_id=thread)
    assert "Offline today." in read and "Left out" in read and "zanzibar" not in read
    assert "Nothing found" in app.ask(key, "search_mail", query="zanzibar")
    found = app.ask(key, "search_mail", query="offline")
    assert f"[{thread}]" in found and "zanzibar" not in found
    app.person("commands", "mcp.update", id=identifier, days=None)
    assert "zanzibar" in app.ask(key, "read_thread", thread_id=thread)
    # The same when it's in Trash.
    alone, original = app.email("Harbour", "Harbour figures for the quokka review are ready now.")
    app.email(
        "Re: Harbour",
        "Seen.\n\nOn Mon, 3 Jan 2026, Ravi wrote:\n> So: Harbour figures for the quokka review",
        reply_to=original,
    )
    assert "quokka" in app.ask(key, "read_thread", thread_id=alone)
    mail.move_thread(MoveThread(id=alone, to="trash"), app.ctx)
    assert "quokka" not in app.ask(key, "search_mail", query="quokka").replace("query", "")


def test_a_draft_beside_a_forward_does_not_hide_it(app: App) -> None:
    thread, name = app.email("FW: Launch", FORWARDS["outlook"])
    app.email("Re: FW: Launch", "Unsent words", role="drafts", reply_to=name)
    _, key = app.connect()
    read = app.ask(key, "read_thread", thread_id=thread)
    assert SAID in read and "Unsent words" not in read
    assert f"[{thread}]" in app.ask(key, "search_mail", query="zanzibar")


def test_mail_stored_before_is_found_after_the_update(app: App) -> None:
    """The search table is made again with what it had, then the quotes are filled in."""
    db: Database = app.ctx.bus.db
    thread, _ = app.email("FW: Launch", FORWARDS["gmail"])
    _, first = app.email("Plan", "We start the harbour work on the ninth of March.")
    app.email(
        "Re: Plan",
        "Good.\n\nOn Mon, 3 Jan 2026, Priya wrote:\n> We start the harbour work on the ninth of March.",
        reply_to=first,
    )
    with db.transaction() as tx:
        tx.execute("DROP TABLE mail_search_vocab")
        tx.execute(
            "CREATE VIRTUAL TABLE before USING fts5(subject, sender, body, attachments, tokenize = 'unicode61')"
        )
        tx.execute(
            "INSERT INTO before (rowid, subject, sender, body, attachments)"
            " SELECT rowid, subject, sender, body, 'inside the file' FROM mail_search"
        )
        tx.execute("DROP TABLE mail_search")
        tx.execute("ALTER TABLE before RENAME TO mail_search")
        tx.execute("CREATE VIRTUAL TABLE mail_search_vocab USING fts5vocab(mail_search, row)")
        tx.execute("DROP INDEX messages_quotes_waiting")
        tx.execute("ALTER TABLE messages DROP COLUMN quotes_indexed")
        tx.execute("DELETE FROM migrations WHERE id = 'mail_search_quotes_001'")
    db.migrate([m for m in store.MIGRATIONS if m.id == "mail_search_quotes_001"])
    while store.index_quotes(db, 1):
        pass
    rows = db.fetch_all(
        "SELECT s.*, m.subject AS s FROM mail_search s JOIN messages m ON m.id = s.rowid"
    )
    assert len(rows) == 3 and all(row["attachments"] == "inside the file" for row in rows)
    assert {row["s"]: bool(row["quoted"]) for row in rows} == {
        "FW: Launch": True,
        "Plan": False,
        "Re: Plan": False,
    }
    _, key = app.connect()
    assert f"[{thread}]" in app.ask(key, "search_mail", query="zanzibar")
