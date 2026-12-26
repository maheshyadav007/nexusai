"""Item 37: what @ points at besides agents, and what the agent reads once it's picked."""
# ruff: noqa: F811

from typing import Any

from fastapi.testclient import TestClient

from fake_mail import FakeMail, make_mail
from nexusai.modules.agent.attached import resolve as resolve_context
from nexusai.modules.agent.module import current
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


def things(client: TestClient, text: str) -> list[dict[str, Any]]:
    response = client.post("/api/queries/chat.things", json={"text": text})
    assert response.status_code == 200, response.text
    items: list[dict[str, Any]] = response.json()["items"]
    return items


def test_at_finds_mail_but_never_mail_kept_from_the_ai(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    connect(client, fake)
    fake.state.deliver(make_mail(subject="Tower shutdown plan"))
    fake.state.deliver(make_mail(subject="Tower payslip", sender="Payroll <pay@example.com>"))
    shown = thread_named(client, "Tower shutdown plan")
    kept = thread_named(client, "Tower payslip")
    with client.app.state.bus.db.transaction() as tx:  # type: ignore[attr-defined]
        tx.execute("UPDATE threads SET category = 'Automated' WHERE id = ?", (kept["id"],))
    found = wait(lambda: [i for i in things(client, "Tower") if i["kind"] == "mail"], "mail")
    assert [item["ref"] for item in found] == [f"thread:{shown['id']}"]
    # A person means "about them": their mail the AI may read, and never the kept one.
    about = resolve_context(current().ctx, "person:pay@example.com")
    assert "Tower payslip" not in about
    assert "Tower shutdown plan" in resolve_context(
        current().ctx,
        "person:priya@example.com",
    )


def test_at_finds_open_tasks_and_a_picked_one_is_what_the_agent_reads(client: TestClient) -> None:
    client.post("/api/commands/tasks.save", json={"title": "Calibration sheets by Friday"})
    [task] = [i for i in things(client, "calibration") if i["kind"] == "task"]
    assert task["title"] == "Calibration sheets by Friday"
    text = resolve_context(current().ctx, task["ref"])
    assert "Calibration sheets by Friday" in text
    assert things(client, "  ") == []
