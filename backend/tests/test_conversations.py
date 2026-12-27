"""One thing going on is one conversation, and its work goes with it (docs/MATTERS_PLAN.md, phase 1)."""
# ruff: noqa: F811

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from fake_mail import FakeMail, make_mail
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

SENDER = "Cloud Billing <billing@cloud.example>"


def tasks(client: TestClient, include_done: bool = False) -> list[dict[str, Any]]:
    return client.post("/api/queries/tasks.list", json={"include_done": include_done}).json()[
        "tasks"
    ]


def reminders(client: TestClient) -> list[dict[str, Any]]:
    return client.post("/api/queries/reminders.list", json={}).json()["reminders"]


def status(client: TestClient, thread: int, value: str) -> None:
    response = client.post("/api/commands/thread.setStatus", json={"id": thread, "status": value})
    assert response.status_code == 200, response.text


def test_a_reminder_email_joins_the_open_conversation_and_moves_its_task(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    connect(client, fake)
    script.replies = [
        triage_reply(tasks=[{"title": "Verify the billing account", "due": "2099-01-10"}]),
        triage_reply(
            tasks=[{"title": "Complete the account verification now", "due": "2099-01-05"}]
        ),
    ]
    fake.state.deliver(make_mail(subject="Verify your billing account", sender=SENDER))
    first = triaged(client, "Verify your billing account")
    wait(lambda: tasks(client), "first task")
    fake.state.deliver(make_mail(subject="Reminder: Verify your billing account", sender=SENDER))
    wait(lambda: len(script.requests) == 2, "second judgement")
    joined = wait(
        lambda: (lambda t: t if t["message_count"] == 2 else None)(
            thread_named(client, "billing account")
        ),
        "joined",
    )
    assert joined["id"] == first["id"]
    # Its open task is in front of the AI: in its matter, or listed for the conversation.
    shown = script.requests[-1].messages[-1].text
    assert "Already open for this conversation" in shown or "open: [task:" in shown
    found = wait(
        lambda: (lambda rows: rows if rows[0]["due"] == "2099-01-05" else None)(tasks(client)),
        "moved",
    )
    assert [(t["title"], t["thread"]) for t in found] == [
        ("Verify the billing account", first["id"])
    ]


def test_a_resend_of_a_finished_conversation_starts_a_new_one(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    connect(client, fake)
    fake.state.deliver(make_mail(subject="Submit the monthly timesheet", sender=SENDER))
    first = triaged(client, "monthly timesheet")
    status(client, first["id"], "resolved")
    fake.state.deliver(make_mail(subject="Submit the monthly timesheet", sender=SENDER))
    wait(
        lambda: (
            len(
                [
                    t
                    for t in client.post("/api/queries/threads.list", json={}).json()["threads"]
                    if "monthly timesheet" in t["subject"]
                ]
            )
            == 2
        ),
        "second conversation",
    )


def test_a_deadline_becomes_the_task_date_and_markers_leave_titles(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    connect(client, fake)
    script.replies = [
        triage_reply(
            tasks=[{"title": "Review the sign-in [mail:12] attempt", "due": None}],
            deadlines=[{"what": "Sign-in review due", "due": "2099-02-01"}],
        )
    ]
    fake.state.deliver(make_mail(subject="Please verify your device"))
    triaged(client, "verify your device")
    task = wait(lambda: tasks(client), "task")[0]
    assert (task["title"], task["due"]) == ("Review the sign-in attempt", "2099-02-01")
    assert len(tasks(client)) == 1


def test_done_closes_the_conversations_work_and_undo_brings_it_back(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    connect(client, fake)
    script.replies = [
        triage_reply(
            tasks=[{"title": "Send the budget", "due": "2099-01-10"}],
            reminders=[{"title": "Budget call", "when": "2099-01-09T09:00"}],
        )
    ]
    fake.state.deliver(make_mail(subject="Budget numbers"))
    thread = triaged(client, "Budget numbers")
    wait(lambda: tasks(client) and reminders(client), "work")
    status(client, thread["id"], "resolved")
    wait(lambda: not tasks(client) and not reminders(client), "closed")
    status(client, thread["id"], "waiting_on_you")
    wait(lambda: tasks(client) and reminders(client), "back")
    assert tasks(client)[0]["status"] == "todo"


def test_ticking_the_last_task_finishes_the_conversation(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    connect(client, fake)
    script.replies = [
        triage_reply(
            tasks=[{"title": "Send the deck", "due": None}],
            reminders=[{"title": "Deck call", "when": "2099-01-09T09:00"}],
        )
    ]
    fake.state.deliver(make_mail(subject="The deck"))
    triaged(client, "The deck")
    task = wait(lambda: tasks(client), "task")[0]
    save = {k: task[k] for k in ("id", "title", "notes", "due", "thread")}
    client.post("/api/commands/tasks.save", json={**save, "status": "done", "proposed": False})
    wait(lambda: thread_named(client, "The deck")["status"] == "resolved", "finished")
    wait(lambda: not reminders(client), "reminder closed")
    client.post("/api/commands/tasks.save", json={**save, "status": "todo", "proposed": False})
    wait(lambda: thread_named(client, "The deck")["status"] == "waiting_on_you", "open again")
    wait(lambda: reminders(client), "reminder back")


def test_mail_filed_where_the_ai_doesnt_read_leaves_its_work_and_comes_back_with_it(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    connect(client, fake)
    script.replies = [
        triage_reply(
            reason="Budget due.", tasks=[{"title": "Send the budget", "due": "2099-01-10"}]
        )
    ]
    fake.state.deliver(make_mail(subject="Budget numbers"))
    thread = triaged(client, "Budget numbers")
    wait(lambda: tasks(client), "work")

    def listed(folder: str) -> set[int]:
        found = client.post("/api/queries/threads.list", json={"folder": folder}).json()
        return {row["id"] for row in found["threads"]}

    def matters() -> list[Any]:
        return client.post("/api/queries/matters.list", json={}).json()["matters"]

    assert thread["id"] in listed("priority") and matters()
    moved = client.post(
        "/api/commands/thread.setCategory", json={"id": thread["id"], "category": "Automated"}
    )
    assert moved.status_code == 200, moved.text
    # Kept from the AI now: its task closes, and it leaves Priority and the matters.
    wait(lambda: not tasks(client), "closed")
    assert thread["id"] not in listed("priority") and thread["id"] in listed("kept")
    assert not matters()
    client.post("/api/commands/thread.setCategory", json={"id": thread["id"], "category": None})
    wait(lambda: tasks(client), "back")
    assert thread["id"] in listed("priority") and matters()


def test_hide_from_ai_takes_the_sender_away_whole_and_undo_brings_it_all_back(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    connect(client, fake)
    script.replies = [
        triage_reply(reason="Bill due.", tasks=[{"title": "Pay the bill", "due": "2099-01-10"}])
    ]
    fake.state.deliver(make_mail(subject="Your bill is ready", sender=SENDER))
    thread = triaged(client, "Your bill is ready")
    wait(lambda: tasks(client), "work")

    def ask(kind: str, name: str, body: dict[str, Any]) -> Any:
        response = client.post(f"/api/{kind}/{name}", json=body)
        assert response.status_code == 200, response.text
        return response.json()

    def listed(folder: str) -> set[int]:
        return {row["id"] for row in ask("queries", "threads.list", {"folder": folder})["threads"]}

    seen = ask("queries", "mail.hide.preview", {"thread": thread["id"]})
    assert seen["sender"] == "billing@cloud.example" and seen["sender_emails"] == 1
    assert seen["folder"] == "Cloud Billing"
    hidden = ask("commands", "mail.hide", {"thread": thread["id"], "scope": "sender"})
    assert hidden["folder"] == "Cloud Billing" and hidden["emails"] == 1
    wait(lambda: not tasks(client), "its work closed")
    assert thread["id"] in listed("kept") and thread["id"] not in listed("priority")
    folders = {c["name"]: c for c in ask("queries", "categories.list", {})["categories"]}
    assert folders["Cloud Billing"]["ai_reads"] is False
    # What comes next from the sender follows, and the AI isn't asked about it.
    asked = len(script.requests)
    fake.state.deliver(make_mail(subject="Your next bill", sender=SENDER))
    later = wait(lambda: thread_named(client, "Your next bill"), "the next bill")
    assert later["category"] == "Cloud Billing" and len(script.requests) == asked

    ask("commands", "mail.hide.undo", {"undo": hidden["undo"]})
    wait(lambda: tasks(client), "its work back")
    assert thread["id"] in listed("priority")
    folders = {c["name"] for c in ask("queries", "categories.list", {})["categories"]}
    rules = ask("queries", "rules.get", {})["rules"]
    assert not any(r["actions"].get("category") == "Cloud Billing" for r in rules)
    # The bill that came while it was hidden comes back too, and the folder hiding made goes.
    assert thread_named(client, "Your next bill")["category"] is None
    assert "Cloud Billing" not in folders


def test_hide_from_ai_one_conversation_leaves_the_sender_alone(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    connect(client, fake)
    script.replies = [triage_reply(reason="A question.")]
    fake.state.deliver(make_mail(subject="Quick question"))
    thread = triaged(client, "Quick question")
    hidden = client.post(
        "/api/commands/mail.hide", json={"thread": thread["id"], "scope": "conversation"}
    ).json()
    assert hidden["folder"] == "Automated"
    rules = client.post("/api/queries/rules.get", json={}).json()["rules"]
    assert not any(r["actions"].get("skip_agent") for r in rules if "priya" in json.dumps(r))
    client.post("/api/commands/mail.hide.undo", json={"undo": hidden["undo"]})
    back = thread_named(client, "Quick question")
    assert back["category"] == thread["category"]


def test_hide_by_tags_needs_every_tag_and_undo_takes_the_rule_and_folder_away(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    """PM-9: ticked tags all have to be in the subject, so a [Reminder] alone stays out."""
    connect(client, fake)
    script.replies = [triage_reply(reason="Noted.")] * 3
    fake.state.deliver(make_mail(subject="[PLM][ECO] Part 1104 changed", sender="plm@corp.example"))
    fake.state.deliver(make_mail(subject="[PLM] Part 2200 released", sender="plm@corp.example"))
    fake.state.deliver(make_mail(subject="[Reminder] Timesheet", sender="hr@corp.example"))
    both = triaged(client, "[PLM][ECO] Part 1104 changed")
    one = triaged(client, "[PLM] Part 2200 released")
    other = triaged(client, "[Reminder] Timesheet")

    def ask(kind: str, name: str, body: dict[str, Any]) -> Any:
        response = client.post(f"/api/{kind}/{name}", json=body)
        assert response.status_code == 200, response.text
        return response.json()

    seen = ask("queries", "mail.hide.preview", {"thread": both["id"]})
    assert [(c["value"], c["conversations"]) for c in seen["tags"]] == [("PLM", 2), ("ECO", 1)]
    assert [c["value"] for c in seen["senders"]] == ["plm@corp.example"]

    hidden = ask(
        "commands",
        "mail.hide.rule",
        {"thread": both["id"], "tags": ["PLM", "ECO"], "new_folder": "PLM", "in_priority": True},
    )
    assert hidden["folder"] == "PLM" and hidden["emails"] == 1
    assert thread_named(client, "[PLM][ECO] Part 1104 changed")["category"] == "PLM"
    assert thread_named(client, "[PLM] Part 2200 released")["category"] == one["category"]
    assert thread_named(client, "[Reminder] Timesheet")["category"] == other["category"]
    folders = {c["name"]: c for c in ask("queries", "categories.list", {})["categories"]}
    assert folders["PLM"]["ai_reads"] is False and folders["PLM"]["in_priority"] is True

    ask("commands", "mail.hide.undo", {"undo": hidden["undo"]})
    assert thread_named(client, "[PLM][ECO] Part 1104 changed")["category"] == both["category"]
    rules = ask("queries", "rules.get", {})["rules"]
    assert not any(r["name"].startswith("Hidden:") for r in rules)
    assert "PLM" not in {c["name"] for c in ask("queries", "categories.list", {})["categories"]}


def test_hide_by_senders_into_kept_private_itself_and_let_it_back_in(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    """Senders are any of them; the group itself is Kept private's own place, and Let the AI
    read with no folder brings the mail back to Read by Posty."""
    connect(client, fake)
    script.replies = [triage_reply(reason="Noted.")] * 2
    fake.state.deliver(make_mail(subject="Build 41 passed", sender="ci@corp.example"))
    thread = triaged(client, "Build 41 passed")
    hidden = client.post(
        "/api/commands/mail.hide.rule",
        json={"thread": thread["id"], "senders": ["CI@corp.example"]},
    ).json()
    assert hidden["folder"] == "Automated" and hidden["emails"] == 1
    assert thread_named(client, "Build 41 passed")["category"] == "Automated"
    back = client.post(
        "/api/commands/mail.hide.rule",
        json={"thread": thread["id"], "senders": ["ci@corp.example"], "reads": True},
    )
    assert back.status_code == 200, back.text
    assert thread_named(client, "Build 41 passed")["category"] is None
    nothing = client.post("/api/commands/mail.hide.rule", json={"thread": thread["id"]})
    assert nothing.status_code == 422


SHOP = "shop@food.example"


def ask(client: TestClient, kind: str, name: str, body: dict[str, Any]) -> Any:
    response = client.post(f"/api/{kind}/{name}", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def sender_rule(folder: str, hides: bool, *others: str, **more: Any) -> dict[str, Any]:
    return {
        "name": f"{folder}: {SHOP}",
        "conditions": [{"field": "sender", "value": SHOP, "values": list(others)}],
        "actions": {"category": folder, "skip_agent": hides},
        **more,
    }


@pytest.mark.parametrize("hides", [True, False])
@pytest.mark.parametrize(
    ("choice", "lands"),
    [
        ({"new_folder": "Food"}, "Food"),
        ({}, "Automated"),
        ({"reads": True, "new_folder": "Food"}, "Food"),
        ({"reads": True}, None),
    ],
)
def test_the_newest_choice_for_a_sender_beats_its_older_rule(
    client: TestClient,
    script: Script,
    fake: FakeMail,
    hides: bool,
    choice: dict[str, Any],
    lands: str | None,
) -> None:
    """Bug 2026-12-27: hiding a sender an older rule already kept from the AI said it was done,
    moved nothing, and the sender's new mail still followed the older rule."""
    connect(client, fake)
    script.replies = [triage_reply(reason="Noted.")] * 4
    ask(client, "commands", "rules.save", {"rules": [sender_rule("Shopping", hides)]})
    before = ask(client, "queries", "rules.get", {})["rules"]
    fake.state.deliver(make_mail(subject="Order one", sender=SHOP))
    thread = thread_named(client, "Order one")
    assert thread["category"] == "Shopping"
    if not hides and choice == {"reads": True}:
        lands = "Shopping"  # Posty reads it there already, so letting it in moves nothing.

    rule = {
        "name": "Let in: preview" if choice.get("reads") else "Hidden: preview",
        "conditions": [{"field": "sender_exact", "value": SHOP}],
        "actions": {
            "category": choice.get("new_folder") or (None if choice.get("reads") else "Automated"),
            "skip_agent": not choice.get("reads"),
        },
    }
    promised = ask(client, "queries", "rules.preview", {"rule": rule})["to_move"]
    done = ask(
        client, "commands", "mail.hide.rule", {"thread": thread["id"], "senders": [SHOP], **choice}
    )
    assert thread_named(client, "Order one")["category"] == lands
    assert done["emails"] == promised == int(lands != "Shopping")
    assert done["stayed"] == []

    fake.state.deliver(make_mail(subject="Order two", sender=SHOP))
    new = thread_named(client, "Order two")
    assert new["category"] == (None if choice == {"reads": True} else lands)

    ask(client, "commands", "mail.hide.undo", {"undo": done["undo"]})
    assert ask(client, "queries", "rules.get", {})["rules"] == before
    assert thread_named(client, "Order one")["category"] == "Shopping"


def test_hiding_says_what_could_not_move_and_what_keeps_it(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    """A subject rule is more specific than a sender, and what the person filed by hand stays:
    both are said, never counted as moved."""
    connect(client, fake)
    script.replies = [triage_reply(reason="Noted.")] * 4
    refunds = {
        "name": "Refunds",
        "conditions": [{"field": "subject", "value": "refund"}],
        "actions": {"category": "Money", "skip_agent": True},
    }
    ask(client, "commands", "rules.save", {"rules": [refunds, sender_rule("Shopping", True)]})
    for subject in ("Your refund", "Order one", "Order two"):
        fake.state.deliver(make_mail(subject=subject, sender=SHOP))
    for subject in ("Your refund", "Order one", "Order two"):
        thread_named(client, subject)
    by_hand = thread_named(client, "Order two")["id"]
    ask(client, "commands", "thread.setCategory", {"id": by_hand, "category": "Money"})
    done = ask(
        client,
        "commands",
        "mail.hide.rule",
        {"thread": by_hand, "senders": [SHOP], "new_folder": "Food"},
    )
    assert done["emails"] == 1
    assert sorted(done["stayed"], key=lambda s: s["why"]) == [
        {"conversations": 1, "folder": "Money", "why": "person"},
        {"conversations": 1, "folder": "Money", "why": "rule"},
    ]


def test_a_senders_rule_stays_for_the_others_it_names(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    connect(client, fake)
    script.replies = [triage_reply(reason="Noted.")]
    both = sender_rule("Shopping", True, "store@else.example")
    ask(client, "commands", "rules.save", {"rules": [both]})
    fake.state.deliver(make_mail(subject="Order one", sender=SHOP))
    thread = thread_named(client, "Order one")
    ask(
        client,
        "commands",
        "mail.hide.rule",
        {"thread": thread["id"], "senders": [SHOP], "new_folder": "Food"},
    )
    left = ask(client, "queries", "rules.get", {})["rules"]
    assert [(r["conditions"][0]["value"], r["actions"]["category"]) for r in left] == [
        ("store@else.example", "Shopping"),
        (SHOP, "Food"),
    ]
