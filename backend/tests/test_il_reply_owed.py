# ruff: noqa: F811 - pytest fixtures are imported and then named as arguments.
"""IL-37, the label only (2026-12-13): mail waiting on a reply says so, and replying clears it."""

from fastapi.testclient import TestClient

from fake_mail import USER, FakeMail, make_mail
from test_agent_work import (  # noqa: F401  (fixtures)
    Script,
    app_config,
    client,
    connect,
    fake,
    script,
    thread_named,
    triage_reply,
    triaged,
    wait,
)


def test_a_reply_owed_is_marked_and_replying_clears_it(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    script.replies = [triage_reply(next_action="reply")]
    connect(client, fake)
    first = "<owed-1@example.com>"
    fake.state.deliver(
        make_mail("Approve Q3 numbers", body="Can you approve by Friday?", message_id=first)
    )
    assert triaged(client, "Approve Q3 numbers")["reply_owed"] is True
    script.replies = [triage_reply(status="waiting_on_others", next_action=None)]
    fake.state.deliver(
        make_mail(
            "Re: Approve Q3 numbers",
            USER,
            "sara@example.com",
            "Approved.",
            in_reply_to=first,
            references=first,
        ),
        box="Sent",
    )
    wait(
        lambda: not thread_named(client, "Approve Q3 numbers")["reply_owed"] or None,
        "reply owed cleared",
    )
