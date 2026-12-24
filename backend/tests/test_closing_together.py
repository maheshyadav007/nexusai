# ruff: noqa: F811
"""A to-do and the matter it's for close together, both ways, and Undo opens both again
(docs/TODAY_LETTER_PLAN.md, "Closing one closes the other")."""

import dataclasses
from typing import Any

import pytest
from fastapi.testclient import TestClient

from fake_mail import FakeMail, make_mail
from nexusai.modules.agent import briefs
from nexusai.modules.agent.module import current
from nexusai.modules.agent.providers import TextChunk, ToolCall
from nexusai.modules.agent.runtime import TurnRequest
from nexusai.modules.planner import module as planner
from test_agent_work import (  # noqa: F401  (fixtures)
    Script,
    app_config,
    client,
    connect,
    fake,
    script,
    triage_reply,
    triaged,
    wait,
)


def run(client: TestClient, name: str, /, **body: Any) -> dict[str, Any]:
    answer = client.post(f"/api/commands/{name}", json=body)
    assert answer.status_code == 200, answer.text
    return dict(answer.json())


def ask(client: TestClient, name: str, **body: Any) -> dict[str, Any]:
    return dict(client.post(f"/api/queries/{name}", json=body).json())


def matter_with_brief(client: TestClient, script: Script, fake: FakeMail, **judged: Any) -> int:
    """One matter waiting on the person, with its line in the brief."""
    connect(client, fake)
    script.replies = [triage_reply(**judged)]
    fake.state.deliver(make_mail(subject="Badge renewal"))
    thread = triaged(client, "Badge renewal")["id"]
    matter = wait(lambda: ask(client, "matters.list")["matters"], "matter")[0]["id"]
    session = str(current().create("Your brief", [], "daily-prep").id)
    script.replies = [
        [ToolCall("p", "list_open_work", {})],
        [ToolCall("b", "update_brief", {"lead": f"Renew your badge. [mail:{thread}]"})],
        [TextChunk("Updated.")],
    ]
    current().dispatch(TurnRequest(session, "Brief me", "schedule"))
    wait(lambda: ask(client, "today.view")["prep_sections"], "brief")
    wait(lambda: current().active_turn(session) is None, "the brief run to finish")
    return int(matter)


def settle() -> None:
    """Every listener has seen every event so far."""
    bus = current().ctx.bus
    wait(
        lambda: (
            bus.db.fetch_all("SELECT MIN(seq) AS seq FROM event_cursors")[0]["seq"]
            >= bus.latest_seq()
        ),
        "the events to be handled",
    )


def mark(client: TestClient) -> str | None:
    lead = ask(client, "today.view")["prep_sections"]["lead"]
    return lead[0]["mark"] if lead else "gone"


def is_open(client: TestClient) -> bool:
    return bool(ask(client, "matters.list")["matters"])


def file_on(matter: int, kind: str, title: str, proposed: bool = False) -> int:
    """Work on the matter with no email of its own, such as from a room."""
    ctx = current().ctx
    if kind == "task":
        return planner.add_task(ctx, title, None, None, "agent", proposed, matter=matter)
    return planner.add_reminder(
        ctx, title, "2099-01-09T09:00", "none", None, None, "agent", proposed, matter=matter
    )


def titles(client: TestClient) -> set[str]:
    return {t["title"] for t in ask(client, "tasks.list")["tasks"]} | {
        r["title"] for r in ask(client, "reminders.list")["reminders"]
    }


@pytest.mark.parametrize("way", ["done", "dismiss"])
def test_closing_the_matter_closes_work_filed_on_it_without_an_email(
    client: TestClient, script: Script, fake: FakeMail, way: str
) -> None:
    matter = matter_with_brief(client, script, fake)
    for kind in ("task", "reminder"):
        file_on(matter, kind, f"A {kind} from a room")
    planner.add_task(current().ctx, "Something else", None, None, "user", False)
    answer = run(client, f"matters.{way}", id=matter)
    assert titles(client) == {"Something else"} and not is_open(client)
    if way == "done":
        assert answer["closed"] == 2
    run(client, {"done": "matters.reopen", "dismiss": "matters.undismiss"}[way], id=matter)
    assert titles(client) == {"Something else", "A task from a room", "A reminder from a room"}
    assert is_open(client)


@pytest.mark.parametrize("kind", ["task", "reminder"])
def test_ticking_the_last_to_do_closes_its_matter_and_crosses_out_its_brief_line(
    client: TestClient, script: Script, fake: FakeMail, kind: str
) -> None:
    matter = matter_with_brief(client, script, fake)
    item = file_on(matter, kind, "Bring two photos")
    run(client, "todos.done", kind=kind, id=item)
    wait(lambda: mark(client) == "done", "the line crossed out")
    assert not is_open(client)
    # Nothing that follows takes the crossed out line away before the morning.
    settle()
    assert mark(client) == "done"
    run(client, "todos.done", kind=kind, id=item, done=False)
    wait(lambda: mark(client) not in {"done", "gone"}, "the line as it was")
    assert is_open(client) and "Bring two photos" in titles(client)
    # Closed by its to-do, it opens from the brief too, and the to-do with it.
    run(client, "todos.done", kind=kind, id=item)
    wait(lambda: mark(client) == "done", "the line crossed out again")
    run(client, "matters.reopen", id=matter)
    wait(lambda: mark(client) not in {"done", "gone"}, "the line as it was again")
    assert is_open(client) and "Bring two photos" in titles(client)


def test_a_reminder_from_the_email_closes_its_matter_too(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    matter_with_brief(
        client, script, fake, reminders=[{"title": "Visit HR", "when": "2099-01-09T09:00"}]
    )
    item = ask(client, "reminders.list")["reminders"][0]
    run(client, "todos.save", kind="reminder", id=item["id"], proposed=False)
    run(client, "todos.done", kind="reminder", id=item["id"])
    wait(lambda: mark(client) == "done", "the line crossed out")


def test_with_another_to_do_still_open_the_matter_stays(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    matter = matter_with_brief(client, script, fake)
    first, second = (file_on(matter, "task", title) for title in ("Photos", "Old badge"))
    run(client, "todos.done", kind="task", id=first)
    settle()
    assert is_open(client) and mark(client) != "done"
    run(client, "todos.done", kind="task", id=second)
    wait(lambda: mark(client) == "done", "the last one closes it")


def test_a_suggestion_never_kept_doesnt_hold_it_open(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    matter_with_brief(client, script, fake, tasks=[{"title": "Bring two photos", "due": None}])
    thread = ask(client, "tasks.list")["tasks"][0]["thread"]
    planner.add_task(current().ctx, "Pay the fee", None, thread, "agent", True)
    kept = next(t for t in ask(client, "tasks.list")["tasks"] if t["title"] == "Bring two photos")
    run(client, "todos.save", kind="task", id=kept["id"], proposed=False)
    run(client, "todos.done", kind="task", id=kept["id"])
    wait(lambda: mark(client) == "done", "the line crossed out")
    run(client, "todos.done", kind="task", id=kept["id"], done=False)
    wait(lambda: "Pay the fee" in titles(client), "the suggestion back")


def test_an_agent_finishing_one_leaves_the_conversation_to_the_person(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    matter = matter_with_brief(client, script, fake)
    agent = dataclasses.replace(current().ctx, actor="agent")
    planner.change_task(agent, file_on(matter, "task", "Photos"), {"status": "done"})
    settle()
    assert is_open(client)


def test_a_matter_says_what_its_newest_email_asks_for(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    matter_with_brief(client, script, fake, next_action="reply")
    row = ask(client, "matters.list")["matters"][0]
    assert row["action"] == "reply" and row["action_thread"]
    # An open to-do takes over its next step in words, and the action stays.
    file_on(row["id"], "task", "Photos")
    row = ask(client, "matters.list")["matters"][0]
    assert (row["next"], row["action"]) == ("Photos", "reply")


def test_undo_brings_back_what_it_asked_for(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    matter = matter_with_brief(client, script, fake, next_action="decide")
    run(client, "matters.done", id=matter)
    run(client, "matters.reopen", id=matter)
    assert ask(client, "matters.list")["matters"][0]["action"] == "decide"


def test_opening_a_mail_leaves_the_briefs_own_words(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    matter_with_brief(client, script, fake)
    before = ask(client, "today.view")["prep_sections"]["lead"]
    thread = ask(client, "threads.list", folder="all")["threads"][0]["id"]
    run(client, "thread.setRead", id=thread, read=True)
    run(client, "thread.setFlag", id=thread, flagged=True)
    settle()
    assert ask(client, "today.view")["prep_sections"]["lead"] == before


def test_a_suggestion_the_person_left_open_holds_it_open(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    matter_with_brief(client, script, fake, tasks=[{"title": "Bring two photos", "due": None}])
    one = ask(client, "tasks.list")["tasks"][0]
    run(client, "todos.save", kind="task", id=one["id"], proposed=False)
    ctx = current().ctx
    last = planner.add_task(ctx, "Pay the fee", None, one["thread"], "user", False)
    suggested = planner.add_task(ctx, "Ask for a receipt", None, one["thread"], "agent", True)
    run(client, "todos.done", kind="task", id=one["id"])
    run(
        client,
        "matters.closeItems",
        trigger=f"task:{one['id']}",
        close=[f"task:{last}"],
        keep=[f"task:{suggested}"],
    )
    settle()
    assert is_open(client) and "Ask for a receipt" in titles(client)


def test_a_line_with_nothing_new_to_say_is_not_marked_updated(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    matter = matter_with_brief(client, script, fake)
    ctx = current().ctx
    briefs.follow(ctx, matter)
    before = ask(client, "today.view")["prep_sections"]["lead"]
    assert not briefs.follow(ctx, matter)
    assert ask(client, "today.view")["prep_sections"]["lead"] == before


@pytest.mark.parametrize("closing", ["done", "dismiss"])
def test_undo_keeps_the_briefs_own_words(
    client: TestClient, script: Script, fake: FakeMail, closing: str
) -> None:
    matter = matter_with_brief(client, script, fake, tasks=[{"title": "Send it", "due": None}])
    before = ask(client, "today.view")["prep_sections"]["lead"]
    run(client, f"matters.{closing}", id=matter)
    settle()
    assert mark(client) in {"done", "dismissed"}
    run(client, "matters.reopen" if closing == "done" else "matters.undismiss", id=matter)
    settle()
    assert ask(client, "today.view")["prep_sections"]["lead"] == before


def lead_text(client: TestClient) -> str:
    settle()
    return str(ask(client, "today.view")["prep_sections"]["lead"][0]["text"])


def test_the_brief_line_follows_the_day_of_a_to_do_with_a_time(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    matter_with_brief(client, script, fake, status="waiting_on_you")
    thread = ask(client, "matters.list")["matters"][0]["action_thread"] or 1
    made = run(client, "todos.save", title="Take the photo", due="2031-05-01", thread=thread)
    assert "1 May" in lead_text(client)
    # Given a time, it's kept elsewhere, and its line says the new day.
    made = run(client, "todos.save", **{**made, "due": "2031-05-03", "time": "09:00"})
    assert made["kind"] == "reminder"
    assert "3 May" in lead_text(client)
    run(client, "todos.save", kind="reminder", id=made["id"], due="2031-05-05")
    assert "5 May" in lead_text(client)
    run(client, "reminders.remove", id=made["id"])
    assert "May" not in lead_text(client)


def test_a_note_on_a_to_do_leaves_the_briefs_own_words(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    matter_with_brief(client, script, fake, status="waiting_on_you", tasks=[{"title": "Photo"}])
    task = ask(client, "tasks.list")["tasks"][0]["id"]
    run(client, "todos.save", kind="task", id=task, notes="Blue background.")
    assert lead_text(client).startswith("Renew your badge.")
    run(client, "tasks.save", id=task, title="Photo", status="in_progress", proposed=True)
    assert lead_text(client).startswith("Renew your badge.")
