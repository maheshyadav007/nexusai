# ruff: noqa: F811 - pytest fixtures are imported and then named as arguments.
"""M4 Feedback (IL-14, IL-17, IL-23, IL-26): one append-only table of what the person did."""

from typing import Any

from fastapi.testclient import TestClient

from fake_mail import FakeMail, make_mail
from nexusai.contracts.agent import Permissions
from nexusai.modules.agent.providers import TextChunk, ToolCall
from test_agent_work import (  # noqa: F401, F811  (fixtures)
    Script,
    app_config,  # noqa: F811
    client,  # noqa: F811
    connect,
    fake,  # noqa: F811
    run_tool,
    script,  # noqa: F811
    triage_reply,
    triaged,
    wait,
)
from test_chat_engine import chat, chat_in_background, new_session, view


def feedback(client: TestClient, action: str | None = None) -> list[dict[str, Any]]:
    rows = client.post("/api/queries/feedback.list", json={"action": action}).json()["rows"]
    return list(rows)


def test_a_re_mark_is_one_row_with_its_sender_subject_and_run(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    connect(client, fake)
    fake.state.deliver(make_mail("Budget review", body="Numbers for Q3."))
    thread = triaged(client, "Budget review")["id"]
    client.post("/api/commands/thread.setStatus", json={"id": thread, "status": "resolved"})
    [row] = wait(lambda: feedback(client, "re-marked"), "the re-mark")
    assert row["new"] == "resolved" and row["refs"]["field"] == "status"
    assert row["refs"]["subject"] == "Budget review" and "@" in row["refs"]["sender"]
    assert row["run"] and row["origin"] == "app"


def test_reading_opening_and_approving_make_no_row(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    """IL-14: nothing is learned from silence."""
    connect(client, fake)
    fake.state.deliver(make_mail("Lunch menu", body="Pasta today."))
    thread = triaged(client, "Lunch menu")["id"]
    before = feedback(client)
    client.post("/api/commands/thread.setRead", json={"id": thread, "read": True})
    client.post("/api/queries/thread.get", json={"id": thread})
    assert client.post("/api/commands/interactions.record", json={}).status_code == 404
    # A tool that asks first, approved.
    asks = Permissions(tools={"search_mail": "ask"}).model_dump()
    assert client.post("/api/commands/permissions.save", json=asks).is_success
    session = new_session(client)
    script.replies = [[ToolCall("s", "search_mail", {"query": "lunch"})], [TextChunk("Found.")]]
    done = chat_in_background(client, session, "Find lunch mail")
    pending = wait(lambda: client.post("/api/queries/approvals.list").json()["approvals"], "ask")
    client.post("/api/commands/approvals.decide", json={"id": pending[0]["id"], "choice": "once"})
    wait(lambda: done, "the run")
    assert feedback(client) == before


def test_undo_takes_a_re_mark_back_with_a_row_of_its_own(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    connect(client, fake)
    fake.state.deliver(make_mail("Sorted", body="x"))
    before = triaged(client, "Sorted")
    move = {"id": before["id"], "category": "Personal"}
    client.post("/api/commands/thread.setCategory", json=move)
    [remark] = wait(lambda: feedback(client, "re-marked"), "the re-mark")
    undo = {**move, "category": before["category"], "undo": True, "source": "agent"}
    client.post("/api/commands/thread.setCategory", json=undo)
    [undone] = wait(lambda: feedback(client, "undone"), "the undo")
    assert undone["refs"] == {} and len(feedback(client, "re-marked")) == 1
    knows = client.post("/api/queries/mailAgent.knowledge").json()
    assert remark["id"] and knows["corrections"] == []


def test_not_useful_for_me_is_one_dismissed_row_with_its_emails(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    """IL-17."""
    connect(client, fake)
    script.replies = [triage_reply(tasks=[{"title": "Read the vendor deck", "due": "2099-01-09"}])]
    fake.state.deliver(make_mail(subject="Vendor deck for the Q3 tooling review"))
    thread = triaged(client, "Vendor deck")["id"]
    matters = wait(
        lambda: client.post("/api/queries/matters.list", json={}).json()["matters"], "matter"
    )
    client.post("/api/commands/matters.dismiss", json={"id": matters[0]["id"]})
    [row] = feedback(client, "dismissed")
    assert row["target"] == "matter" and row["refs"]["emails"] == [thread]


def test_rating_an_answer_is_a_reacted_row_for_its_turn(client: TestClient, script: Script) -> None:
    session = new_session(client)
    script.replies = [[TextChunk("One.")]]
    chat(client, session, "First")
    turn = view(client, session)["messages"][-1]["metadata"]["turn"]
    client.post("/api/commands/message.rate", json={"turn": turn, "value": "up"})
    [row] = feedback(client, "reacted")
    assert (row["target"], row["run"], row["new"]) == ("turn", turn, "up")


def test_an_answer_in_chat_resolving_a_suggestion_is_one_answered_row(
    client: TestClient, script: Script
) -> None:
    run_tool(
        client,
        script,
        ToolCall(
            "w", "write_memory", {"text": "Arun owns modem bugs", "kind": "fact", "topic": "habit"}
        ),
        "ok",
    )
    [row] = client.post("/api/queries/memory.list", json={}).json()["rows"]
    client.post("/api/commands/memory.resolve", json={"id": row["id"], "answer": "yes"})
    [answered] = feedback(client, "answered")
    assert (answered["old"], answered["new"]) == ("proposed", "active")


def test_undoing_a_re_mark_restores_the_ai_choice_and_marks_the_row_undone(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    """IL-39: the Feedback page's Undo puts the field back as the AI had it and teaches nothing."""
    connect(client, fake)
    fake.state.deliver(make_mail("Budget review", body="Numbers for Q3."))
    thread = triaged(client, "Budget review")["id"]
    was = client.post("/api/queries/thread.get", json={"id": thread}).json()["thread"]["importance"]
    other = "low" if was != "low" else "high"
    client.post("/api/commands/thread.setImportance", json={"id": thread, "importance": other})
    [row] = wait(lambda: feedback(client, "re-marked"), "the re-mark")
    assert row["account"] and row["old"] == was and row["undo_of"] is None
    undo = {"id": thread, "importance": was, "undo": True}
    assert client.post("/api/commands/thread.setImportance", json=undo).is_success
    [taken] = wait(lambda: feedback(client, "undone"), "the undo")
    assert taken["undo_of"] == row["id"]
    shown = client.post("/api/queries/thread.get", json={"id": thread}).json()["thread"]
    assert shown["importance"] == was
    # Nothing new was learned: still the one re-mark.
    assert len(feedback(client, "re-marked")) == 1
