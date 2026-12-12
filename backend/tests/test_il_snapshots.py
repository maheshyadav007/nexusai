"""Intelligence layer, step 1: what each agent is sent today, kept as a file per agent, so every
later step shows up as a diff in review. Calls no model (the same previews the pages use).
Refresh with: NEXUSAI_UPDATE_SNAPSHOTS=1 uv run pytest -q tests/test_il_snapshots.py"""
# ruff: noqa: F811

import os
import re
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from fake_mail import FakeMail, make_mail
from nexusai.modules.agent import knowledge
from nexusai.modules.agent.module import current
from test_agent_work import (
    Script,
    app_config,  # noqa: F401
    client,  # noqa: F401
    connect,
    fake,  # noqa: F401
    script,  # noqa: F401
    triaged,
)

FOLDER = Path(__file__).parent / "fixtures" / "il_snapshots"
AGENTS = ["session", "daily-prep", "interview", "routines", "scheduled", "computer"]
EMAILS = {
    "mail-request": (
        "RRC timer review by Friday",
        "Meera Iyer <meera@example.com>",
        "Can you review the RRC timer change before Friday's sync?",
    ),
    "mail-tool": (
        "[Jira] MODEM-4519 updated",
        "Jira <jira@example.com>",
        "Status changed from Open to In Progress.",
    ),
}
# What changes between runs and machines, never between versions of the prompt.
VARIES = [
    (re.compile(r"\d{4}-\d{2}-\d{2}[T ][\d:.]+(?:Z|[+-]\d{2}:?\d{2})?"), "<time>"),
    (re.compile(r"\d{4}-\d{2}-\d{2}"), "<date>"),
    (
        re.compile(
            r"\b(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day,? \d{1,2} \w+ \d{4}|"
            r"\b(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun), \d{1,2} \w{3} \d{4}"
        ),
        "<day>",
    ),
    (re.compile(r"\b\d{1,2}:\d{2}(?::\d{2})?(?: ?[AP]M)?\b"), "<clock>"),
    (re.compile(r"(?:/private)?/(?:var|tmp)/\S+"), "<path>"),
    (re.compile(r"127\.0\.0\.1:\d+|localhost:\d+"), "<host>"),
    (re.compile(r"<[^<>@\s]+@example\.com>"), "<message-id>"),
]


def steady(text: str) -> str:
    for pattern, mark in VARIES:
        text = pattern.sub(mark, text)
    return text


def render(preview: dict[str, Any]) -> str:
    layers = preview["layers"]
    assert isinstance(layers, list)
    parts = [f"## {layer['name']} [{layer['trust']}]\n{layer['text']}" for layer in layers]
    parts.append(f"## Given\n{preview['given']}")
    if preview.get("instruction"):
        parts.append(f"## Instruction\n{preview['instruction']}")
    return steady("\n\n".join(parts).rstrip() + "\n")


def check(name: str, text: str) -> None:
    path = FOLDER / f"{name}.txt"
    if os.environ.get("NEXUSAI_UPDATE_SNAPSHOTS"):
        FOLDER.mkdir(parents=True, exist_ok=True)
        path.write_text(text, "utf-8")
    assert path.exists(), f"no snapshot for {name}: run with NEXUSAI_UPDATE_SNAPSHOTS=1"
    assert text == path.read_text("utf-8"), f"{name}'s prompt changed; review and refresh"


@pytest.mark.parametrize("agent", AGENTS)
def test_what_each_agent_is_sent(client: TestClient, agent: str) -> None:
    # The builder itself: the page's query only takes Posty and the brief writer.
    sent = knowledge.agent_preview(current().ctx, agent, "What's on today?")
    check(agent, render(sent.model_dump()))


def test_what_the_mail_agent_is_sent_for_fixed_emails(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    connect(client, fake)  # first, so the mail is new and gets judged
    for subject, sender, body in EMAILS.values():
        fake.state.deliver(make_mail(subject, sender, body=body))
    for name, (subject, _, _) in EMAILS.items():
        thread = triaged(client, subject)["id"]
        sent = client.post("/api/queries/mailAgent.preview", json={"thread": thread})
        assert sent.status_code == 200, sent.text
        check(name, render(sent.json()))
