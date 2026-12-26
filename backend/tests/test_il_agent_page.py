# ruff: noqa: F811 - pytest fixtures are imported and then named as arguments.
"""The agent page's backend (IL-2, IL-3, IL-4, IL-6, IL-7, IL-8, IL-9)."""

from typing import Any

from fastapi.testclient import TestClient

from fake_mail import FakeMail, make_mail
from nexusai.modules.agent.providers import ToolCall
from test_agent_work import (  # noqa: F401  (fixtures)
    Script,
    app_config,
    client,
    connect,
    fake,
    run_tool,
    script,
    triaged,
    wait,
)


def post(client: TestClient, kind: str, name: str, **body: Any) -> Any:
    found = client.post(f"/api/{kind}/{name}", json=body)
    assert found.status_code == 200, found.text
    return found.json()


def test_every_agent_shows_its_parts_on_and_off(client: TestClient) -> None:
    """IL-2: all seven agents, each part named and on or off as its file says."""
    for agent in ("session", "daily-prep", "routines", "scheduled", "computer", "interview"):
        shown = post(client, "queries", "agent.preview", agent=agent, text="Hello")
        on = [p["name"] for p in shown["parts"] if p["on"]]
        assert on[0] == "system" and shown["layers"], agent
    # The lead knows what counts at work too, so it judges mail the way the Mail agent does.
    lead = post(client, "queries", "agent.preview", agent="session")["parts"]
    assert {p["name"]: p["on"] for p in lead}["know-how"] is True


def test_mail_agent_preview_needs_an_email_and_shows_its_switches(
    client: TestClient, fake: FakeMail
) -> None:
    connect(client, fake)
    fake.state.deliver(make_mail("Budget review"))
    thread = triaged(client, "Budget review")["id"]
    shown = post(client, "queries", "agent.preview", agent="mail", thread=thread)
    parts = {p["name"]: p for p in shown["parts"]}
    assert parts["know-how"]["on"] and not parts["corrections"]["on"]
    assert parts["role"]["editable"] and "Budget review" in shown["given"]


def test_an_edited_role_is_used_next_run_with_versions_and_built_in_last(
    client: TestClient,
) -> None:
    """IL-3 and IL-4: edit in place, every version kept, built-in always there to go back to."""
    built_in = post(client, "queries", "agent.partVersions", agent="session", part="role")
    original = built_in["versions"][-1]["text"]
    mine = original + "\n\nAlways answer in one sentence."
    saved = post(client, "commands", "agent.editPart", agent="session", part="role", text=mine)
    assert [v["by"] for v in saved["versions"]] == ["You", "built-in"]
    assert saved["versions"][0]["live"] and not saved["versions"][1]["live"]
    sent = post(client, "queries", "agent.preview", agent="session", text="Hi")
    assert "Always answer in one sentence." in "".join(layer["text"] for layer in sent["layers"])
    assert {p["name"]: p for p in sent["parts"]}["role"]["edited"]
    back = post(client, "commands", "agent.restorePart", agent="session", part="role")
    assert back["versions"][-1]["live"] and len(back["versions"]) == 2
    sent = post(client, "queries", "agent.preview", agent="session", text="Hi")
    assert "Always answer in one sentence." not in "".join(x["text"] for x in sent["layers"])
    again = post(
        client,
        "commands",
        "agent.restorePart",
        agent="session",
        part="role",
        version=saved["versions"][0]["id"],
    )
    assert again["versions"][0]["live"] and again["versions"][0]["text"] == mine.strip()


def test_shared_know_how_edits_reach_the_mail_agent(client: TestClient, fake: FakeMail) -> None:
    connect(client, fake)
    fake.state.deliver(make_mail("Jira digest"))
    thread = triaged(client, "Jira digest")["id"]
    post(
        client,
        "commands",
        "agent.editPart",
        agent="mail",
        part="know-how",
        text="Jira digests are always low.",
    )
    shown = post(client, "queries", "agent.preview", agent="mail", thread=thread)
    assert "Jira digests are always low." in "".join(x["text"] for x in shown["layers"])


def test_the_run_view_shows_what_was_fed_why_and_what_changed(
    client: TestClient, script: Script
) -> None:
    """IL-7, IL-8, IL-9: one run's record from the tables a run already writes."""
    said = "Remember that Arun owns the modem bugs, please."
    write = {"text": "Arun owns the modem bugs", "kind": "fact", "evidence": [said]}
    run_tool(client, script, ToolCall("w", "write_memory", write), said)
    session, _ = run_tool(
        client, script, ToolCall("r", "read_memory", {"query": "modem"}), "Who owns modem bugs?"
    )
    from test_chat_engine import view

    turn = view(client, session)["messages"][-1]["metadata"]["turn"]
    shown = post(client, "queries", "run.view", turn=turn)
    assert shown["agent"] and shown["layers"]
    assert [r["text"] for r in shown["pushed"]] == ["Arun owns the modem bugs"]
    assert [r["text"] for r in shown["pulled"]] == ["Arun owns the modem bugs"]
    assert "modem" in shown["matched"]


def test_what_it_was_fed_opens_from_an_email_and_from_activity(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    """IL-7, IL-9: an email and an Activity row each know the run that made them."""
    connect(client, fake)
    fake.state.deliver(make_mail("Fed check", body="Numbers."))
    thread = triaged(client, "Fed check")["id"]
    turn = post(client, "queries", "triage.runs", thread=thread)["runs"][0]["turn"]
    # The email is judged by the run's tool call, a moment before the run ends.
    wait(lambda: post(client, "queries", "run.view", turn=turn)["decided"], "the run to end")
    shown = post(client, "queries", "run.view", turn=turn)
    # A judgement's tool input was logged as plain text, which broke this view (2026-12-13).
    assert shown["agent"] == "mail" and shown["decided"]
    client.post("/api/commands/permissions.save", json={"command": "allow"})
    session, _ = run_tool(client, script, ToolCall("c", "run_command", {"command": "echo hi"}))
    from test_chat_engine import view

    ran = view(client, session)["messages"][-1]["metadata"]["turn"]
    items = post(client, "queries", "activity.list")["items"]
    assert any(item["turn"] == ran for item in items)


def test_try_it_judges_one_email_and_saves_nothing(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    """IL-6."""
    connect(client, fake)
    fake.state.deliver(make_mail("Budget review"))
    thread = triaged(client, "Budget review")
    script.replies = [
        [
            ToolCall(
                "t",
                "record_triage",
                {
                    "importance": "high",
                    "status": "waiting_on_you",
                    "next_action": "reply",
                    "reason": "Sara asks you to approve.",
                },
            )
        ]
    ]
    tried = post(client, "commands", "mailAgent.tryIt", thread=thread["id"])
    assert tried["decided"].startswith("high · waiting_on_you") and "approve" in tried["reason"]
    assert tried["turn"] is None and tried["layers"]
    after = triaged(client, "Budget review")
    assert (after["importance"], after["status"]) == (thread["importance"], thread["status"])


def test_unknown_agents_and_runs_are_refused(client: TestClient) -> None:
    assert client.post("/api/queries/agent.preview", json={"agent": "nobody"}).status_code == 404
    assert client.post("/api/queries/run.view", json={"turn": 999}).status_code == 404
