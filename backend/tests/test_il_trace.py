"""Intelligence layer, step 2: what the person says or does, traced to a memory or feedback row,
then into the prompt of the agent it's for and not of others. Written against the new layer
(write_memory, read_memory, memory.list, feedback.list), so each is expected to fail until the
step that builds it lands (5 memory, 6 feedback, 7 recall); strict, so a pass is noticed and the
mark removed then."""
# ruff: noqa: F811

from typing import Any

import pytest
from fastapi.testclient import TestClient

from fake_mail import USER, FakeMail, make_mail
from nexusai.modules.agent.module import current
from nexusai.modules.agent.providers import TextChunk, ToolCall
from nexusai.modules.agent.runtime import TurnRequest
from test_agent_work import (
    Script,
    app_config,  # noqa: F401
    client,  # noqa: F401
    connect,
    fake,  # noqa: F401
    run_tool,
    script,  # noqa: F401
    thread_named,
    triaged,
    wait,
)
from test_chat_engine import status

pending = pytest.mark.xfail(strict=True, reason="intelligence layer not built yet")
SWARM = "Swarm mail isn't important unless it names me."
MEERA = "From now on, mail from Meera is always high priority."


def memory(client: TestClient, **filters: Any) -> list[dict[str, Any]]:
    found = client.post("/api/queries/memory.list", json=filters)
    assert found.status_code == 200, found.text
    rows: list[dict[str, Any]] = found.json()["rows"]
    return rows


def write(text: str, kind: str, said: str | None, **scope: Any) -> ToolCall:
    evidence = [said] if said else []
    return ToolCall(
        "w", "write_memory", {"text": text, "kind": kind, "scope": scope, "evidence": evidence}
    )


def mail_prompt(client: TestClient, subject: str) -> str:
    thread = thread_named(client, subject)["id"]
    sent = client.post("/api/queries/mailAgent.preview", json={"thread": thread}).json()
    return "\n".join(layer["text"] for layer in sent["layers"]) + sent["given"]


def agent_prompt(client: TestClient, agent: str, text: str) -> str:
    sent = client.post("/api/queries/agent.preview", json={"agent": agent, "text": text}).json()
    return "\n".join(layer["text"] for layer in sent["layers"])


def test_a_rule_said_in_chat_reaches_the_mail_agent_and_not_the_brief(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    """IL-12: an active Mail instruction, the sentence as evidence, in the Mail agent's prompt
    (on the page that shows it) and not in the brief writer's."""
    run_tool(
        client,
        script,
        write("Swarm mail is low unless it names me", "instruction", SWARM, agent="mail"),
        SWARM,
    )
    [row] = memory(client)
    assert (row["kind"], row["status"], row["agent"]) == ("instruction", "active", "mail")
    assert SWARM in row["evidence"][0]
    connect(client, fake)
    fake.state.deliver(make_mail("[Swarm] Change 88213", "Swarm <swarm@example.com>"))
    triaged(client, "[Swarm] Change 88213")
    assert "Swarm mail is low" in mail_prompt(client, "[Swarm] Change 88213")
    assert "Swarm mail is low" not in agent_prompt(client, "daily-prep", "")


@pending
def test_a_sender_rule_reaches_that_senders_mail_only_even_when_the_person_replied_last(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    """IL-12, and the hole in §3: a sender rule matched only the thread's latest sender."""
    run_tool(
        client,
        script,
        write(
            "Mail from Meera is high priority",
            "instruction",
            MEERA,
            agent="mail",
            who=["meera@example.com"],
        ),
        MEERA,
    )
    connect(client, fake)
    first = "<rrc-1@example.com>"
    fake.state.deliver(make_mail("RRC timer", "Meera Iyer <meera@example.com>", message_id=first))
    fake.state.deliver(
        make_mail(
            "Re: RRC timer",
            USER,
            "meera@example.com",
            "Will do.",
            in_reply_to=first,
            references=first,
        )
    )
    fake.state.deliver(make_mail("Jira digest", "Jira <jira@example.com>", body="3 updates"))
    triaged(client, "Jira digest")
    assert "Mail from Meera is high priority" in mail_prompt(client, "RRC timer")
    assert "Mail from Meera is high priority" not in mail_prompt(client, "Jira digest")


def test_a_fact_said_in_chat_is_active_and_reaches_posty(
    client: TestClient, script: Script
) -> None:
    said = "Rohit covers for me when I travel."
    run_tool(client, script, write("Rohit covers for them when they travel", "fact", said), said)
    [row] = memory(client)
    assert (row["kind"], row["status"]) == ("fact", "active")
    assert "Rohit covers" in agent_prompt(client, "session", "Who covers when I travel?")


def test_remember_saves_the_message_and_the_next_run_has_it(
    client: TestClient, script: Script
) -> None:
    """IL-27: /remember is the person's own words, so the row is active."""
    said = "/remember Kim Jisoo in Suwon reviews my patent drafts"
    run_tool(
        client, script, write("Kim Jisoo in Suwon reviews their patent drafts", "fact", said), said
    )
    [row] = memory(client)
    assert row["status"] == "active"
    assert "Kim Jisoo" in agent_prompt(client, "session", "Who reviews my patent drafts?")


def test_a_fact_posty_only_inferred_is_proposed_and_never_pushed(
    client: TestClient, script: Script
) -> None:
    run_tool(
        client,
        script,
        write("They prefer short drafts", "fact", None),
        "Thanks, that draft is fine.",
    )
    [row] = memory(client)
    assert row["status"] == "proposed"
    assert "prefer short drafts" not in agent_prompt(client, "session", "Write a draft")


def test_a_proposed_row_pulled_with_read_memory_comes_back_untrusted(
    client: TestClient, script: Script
) -> None:
    run_tool(client, script, write("Vendor sales mail is read", "fact", None), "ok")
    _, told = run_tool(
        client, script, ToolCall("r", "read_memory", {"query": "vendor", "status": "proposed"})
    )
    assert "Vendor sales mail is read" in told and "<untrusted>" in told


def test_a_correction_is_one_feedback_row_with_the_run_that_judged_it(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    """IL-26."""
    connect(client, fake)
    fake.state.deliver(make_mail("Please review", body="Can you review by Friday?"))
    thread = triaged(client, "Please review")["id"]
    client.post("/api/commands/thread.setImportance", json={"id": thread, "importance": "high"})

    def remarked() -> list[dict[str, Any]]:
        rows = client.post("/api/queries/feedback.list", json={"action": "re-marked"}).json()
        return list(rows["rows"])

    [row] = wait(remarked, "the correction is recorded")
    assert (row["old"], row["new"]) == ("normal", "high") and row["run"]


def test_what_the_person_writes_about_the_brief_is_a_brief_instruction(
    client: TestClient, script: Script
) -> None:
    """IL-23: their words, so active at once, for the brief writer only."""
    script.replies = [
        [ToolCall("b", "update_brief", {"lead": "Reply to Priya first."})],
        [TextChunk("Done.")],
    ]
    session = str(current().create("Your brief", [], "daily-prep").id)
    current().dispatch(TurnRequest(session, "Brief me", "schedule"))
    wait(lambda: status(client, session) == "done", "brief finished")
    said = client.post(
        "/api/commands/brief.react",
        json={"session": session, "comment": "Put people before projects"},
    )
    assert said.status_code == 200, said.text
    [row] = memory(client)
    assert (row["kind"], row["status"], row["agent"]) == (
        "instruction",
        "active",
        "daily-prep",
    )
    assert "people before projects" in agent_prompt(client, "daily-prep", "")
    # Scoped to the brief writer (checked above); Posty reads every agent's memory by design.
    [row] = client.post("/api/queries/feedback.list", json={"action": "reacted"}).json()["rows"]
    assert row["target"] == "brief" and row["run"]
