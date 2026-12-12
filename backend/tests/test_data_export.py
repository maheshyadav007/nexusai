"""Exporting the person's data: every part, in open formats, in a new folder in their Home."""
# ruff: noqa: F811

import json
from pathlib import Path

from fastapi.testclient import TestClient

from fake_mail import FakeMail, make_mail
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


def test_export_writes_mail_documents_tasks_and_instructions(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    connect(client, fake)
    fake.state.deliver(make_mail(subject="Tower shutdown plan"))
    thread_named(client, "Tower shutdown plan")
    client.post("/api/documents/upload", params={"name": "notes.txt"}, content=b"my notes")
    client.post("/api/commands/tasks.save", json={"title": "Send the RCA"})
    client.post("/api/commands/memory.save", json={"text": "Copy Meera on budget mail"})
    started = client.post("/api/commands/data.export", json={})
    assert started.status_code == 200, started.text
    folder = Path(started.json()["folder"])
    assert folder.parent.name == "exports"
    exported = wait(
        lambda: (
            lambda parts: parts if {"mail", "documents", "planner", "agent"} <= parts else None
        )(
            {
                e["payload"].get("part")
                for e in client.post("/api/events/log", json={}).json()["events"]
                if e["type"] == "data.exported"
            }
        ),
        "every part",
    )
    assert exported
    emails = list((folder / "mail").rglob("*.eml"))
    assert emails and any(b"Tower shutdown plan" in path.read_bytes() for path in emails)
    assert (folder / "documents" / "notes.txt").read_bytes() == b"my notes"
    tasks = json.loads((folder / "tasks.json").read_text("utf-8"))
    assert [task["title"] for task in tasks] == ["Send the RCA"]
    memory = (folder / "memory.md").read_text("utf-8")
    assert (
        memory.startswith("# Memory")
        and "- Copy Meera on budget mail — instruction for all" in memory
    )
