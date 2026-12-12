"""Intelligence layer, step 4 (IL-20, IL-24, IL-32): every field the Mail and Brief agents answer
with has something that reads it, so a weak model isn't asked for what nothing uses."""
# ruff: noqa: F811

import inspect
import re

from fastapi.testclient import TestClient

from fake_mail import FakeMail, make_mail
from nexusai.modules.agent import mail_agent, tools
from test_agent_work import (
    Script,
    app_config,  # noqa: F401
    client,  # noqa: F401
    connect,
    fake,  # noqa: F401
    script,  # noqa: F401
    triage_reply,
    triaged,
)

# Each field, and what reads it: the plan's table (INTELLIGENCE_LAYER.md §11).
TRIAGE_READERS = {
    "summary": "Mail list, Why",
    "facts": "Thread view, run card",
    "smart_folders": "Filing",
    "status": "Needs you, plate, To chase",
    "next_action": "Needs you, replies owed",
    "follow_up_on": "To chase",
    "deadlines": "Tasks, run card",
    "suggested_action": "Thread view",
    "question": "Posty asks",
    "importance": "Lists, plate",
    "notify": "Notifications",
    "reason": "Why, plate",
    "confidence": "Review, run card",
    "review_reason": "Review, run card",
    "matter": "Matters",
    "in_priority": "Priority",
    "priority_reason": "Priority, hover",
    "tasks": "Tasks",
    "reminders": "Reminders",
    "finished": "Tasks, reminders",
    "draft": "Drafts",
    "source_messages": "Why, checks",
}
BRIEF_READERS = {"lead": "Today", "new": "Today", "still_open": "Today"}


def fields(schema: type) -> set[str]:
    return set(schema.model_fields) - {"tool_call_id"}  # type: ignore[attr-defined]


def test_every_judgement_field_has_a_reader_in_the_code() -> None:
    assert fields(tools._RecordTriage) == set(TRIAGE_READERS)
    code = inspect.getsource(mail_agent)
    unread = [f for f in TRIAGE_READERS if not re.search(rf"parsed(?:\.get\(|\[)\"{f}\"", code)]
    assert unread == []


def test_every_brief_field_has_a_reader() -> None:
    assert fields(tools._Brief) == set(BRIEF_READERS)


def test_older_fields_are_gone_and_groups_have_their_own_setup_tool() -> None:
    assert not {"category", "learned", "groups"} & fields(tools._RecordTriage)
    assert fields(tools._RecordGroups) == {"groups"}
    assert "record_groups" not in tools.TRIAGE_TOOLS


def test_the_mail_agent_puts_mail_in_priority_with_its_reason(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    """IL-24, its backend: low importance, and still in Priority because it was asked for."""
    script.default = triage_reply(
        importance="low", status="fyi", in_priority=True, priority_reason="you asked for [x] mail"
    )
    connect(client, fake)
    fake.state.deliver(make_mail("[x] weekly numbers", body="Numbers attached."))
    thread = triaged(client, "[x] weekly numbers")["id"]
    listed = client.post("/api/queries/threads.list", json={"folder": "priority"}).json()
    assert thread in [t["id"] for t in listed["threads"]]
