"""Agents can create, change and remove everything the person keeps here, and do many at once."""
# ruff: noqa: F811

import json
import threading
import time
from typing import Any

from fastapi.testclient import TestClient

from fake_mail import FakeMail, make_mail
from nexusai.contracts.agent import Permissions
from nexusai.modules.agent import cards, tools
from nexusai.modules.agent import module as agent_module
from nexusai.modules.agent.providers import TextChunk, ToolCall
from test_agent_work import (
    Script,
    app_config,  # noqa: F401
    client,  # noqa: F401
    connect,
    fake,  # noqa: F401
    script,  # noqa: F401
    triage_reply,
    triaged,
    wait,
)


def new_session(client: TestClient) -> str:
    identifier: str = client.post("/api/commands/session.create", json={}).json()["id"]
    return identifier


def chat(client: TestClient, session: str, text: str) -> None:
    with client.stream(
        "POST", "/api/sessions/chat", json={"id": session, "text": text}
    ) as response:
        list(response.iter_lines())


def chat_in_background(client: TestClient, session: str, text: str) -> list[bool]:
    done: list[bool] = []

    def run() -> None:
        chat(client, session, text)
        done.append(True)

    threading.Thread(target=run, daemon=True).start()
    return done


def last_result(script: Script) -> str:
    text: str = script.requests[-1].messages[-1].text
    return text


def ask_first(client: TestClient, *names: str) -> None:
    body = Permissions(tools={name: "ask" for name in names}).model_dump()
    client.post("/api/commands/permissions.save", json=body)


def use_tool(client: TestClient, script: Script, call: ToolCall) -> str:
    session = new_session(client)
    script.replies = [[call], [TextChunk("Done.")]]
    chat(client, session, f"{owner_of(call.name)}Do it")
    return last_result(script)


def owner_of(name: str) -> str:
    """The @handle a tool belongs to when it isn't the lead's, with a space, so the message goes to it."""
    from nexusai.modules.agent import jobs

    owner = jobs.handed_over_tools("session").get(name)
    found = cards.card(agent_module.current().db, owner) if owner else None
    return f"{found.at} " if found else ""


def pending(client: TestClient, count: int) -> list[dict[str, Any]]:
    def enough() -> list[dict[str, Any]] | None:
        found: list[dict[str, Any]] = client.post("/api/queries/approvals.list").json()["approvals"]
        return found if len(found) == count else None

    result: list[dict[str, Any]] = wait(enough, f"{count} approvals")
    return result


def approve_one(client: TestClient) -> dict[str, Any]:
    approval = pending(client, 1)[0]
    client.post("/api/commands/approvals.decide", json={"id": approval["id"], "choice": "once"})
    return approval


def subjects(client: TestClient, **query: Any) -> list[str]:
    threads = client.post("/api/queries/threads.list", json=query).json()["threads"]
    return [t["subject"] for t in threads]


def category_named(client: TestClient, name: str) -> dict[str, Any] | None:
    rows = client.post("/api/queries/categories.list").json()["categories"]
    found: dict[str, Any] | None = next((c for c in rows if c["name"] == name), None)
    return found


def rules_of(client: TestClient) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = client.post("/api/queries/rules.get").json()["rules"]
    return found


def tasks_of(client: TestClient, **query: Any) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = client.post("/api/queries/tasks.list", json=query).json()["tasks"]
    return found


def two_filed_threads(client: TestClient, script: Script, fake: FakeMail) -> list[int]:
    connect(client, fake)
    client.post("/api/commands/categories.save", json={"name": "Reports", "mode": "smart"})
    script.replies = [
        triage_reply(smart_folders=["Reports"]),
        triage_reply(smart_folders=["Reports"]),
    ]
    fake.state.deliver(make_mail(subject="Report one"))
    first = triaged(client, "Report one")["id"]
    fake.state.deliver(make_mail(subject="Report two"))
    return [first, triaged(client, "Report two")["id"]]


# Categories


def test_a_category_can_be_renamed_with_its_mail_and_rule(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    two_filed_threads(client, script, fake)
    client.post(
        "/api/commands/categories.save",
        json={"name": "Reports", "subject": "report", "in_priority": True},
    )
    result = use_tool(
        client,
        script,
        ToolCall(
            "c",
            "update_mail_folders",
            {"action": "change", "name": "Reports", "new_name": "Reporting"},
        ),
    )
    assert result == "Updated Reporting."
    assert category_named(client, "Reports") is None
    renamed = category_named(client, "Reporting")
    assert renamed
    assert (renamed["count"], renamed["in_priority"], renamed["subject"]) == (2, True, "report")
    assert set(subjects(client, folder="all", category="Reporting")) == {"Report one", "Report two"}
    assert [r["name"] for r in rules_of(client)] == ["Category: Reporting"]
    # New mail follows the renamed rule.
    fake.state.deliver(make_mail(subject="Report three"))
    wait(lambda: "Report three" in subjects(client, folder="all", category="Reporting"), "new mail")


def test_renaming_onto_a_name_in_use_is_refused(client: TestClient, script: Script) -> None:
    client.post("/api/commands/categories.save", json={"name": "One"})
    client.post("/api/commands/categories.save", json={"name": "Two"})
    result = use_tool(
        client,
        script,
        ToolCall(
            "c", "update_mail_folders", {"action": "change", "name": "One", "new_name": "Two"}
        ),
    )
    assert "already a folder" in result
    assert category_named(client, "One")


def test_a_rule_can_be_set_changed_and_cleared_on_a_category(
    client: TestClient, script: Script
) -> None:
    client.post("/api/commands/categories.save", json={"name": "Bills"})
    use_tool(
        client,
        script,
        ToolCall(
            "a", "update_mail_folders", {"action": "change", "name": "Bills", "sender": "acme"}
        ),
    )
    assert rules_of(client)[0]["conditions"][0]["value"] == "acme"
    use_tool(
        client,
        script,
        ToolCall(
            "b", "update_mail_folders", {"action": "change", "name": "Bills", "sender": "globex"}
        ),
    )
    assert [r["conditions"][0]["value"] for r in rules_of(client)] == ["globex"]
    use_tool(
        client,
        script,
        ToolCall(
            "c", "update_mail_folders", {"action": "change", "name": "Bills", "clear_rule": True}
        ),
    )
    assert rules_of(client) == []
    assert (category_named(client, "Bills") or {})["sender"] is None


def test_categories_merge_and_keep_their_mail(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    two_filed_threads(client, script, fake)
    client.post("/api/commands/categories.save", json={"name": "Old", "sender": "nobody"})
    use_tool(
        client,
        script,
        ToolCall(
            "c",
            "update_mail_folders",
            {"action": "merge", "names": ["Reports", "Old"], "into": "Everything"},
        ),
    )
    assert category_named(client, "Reports") is None
    assert category_named(client, "Old") is None
    assert (category_named(client, "Everything") or {})["count"] == 2


def test_categories_keep_their_order_and_can_be_removed_in_bulk(
    client: TestClient, script: Script
) -> None:
    for name in ("Apples", "Bananas", "Cherries"):
        client.post("/api/commands/categories.save", json={"name": name})
    order = {"action": "reorder", "names": ["Cherries", "Apples", "Bananas"]}
    use_tool(client, script, ToolCall("c", "update_mail_folders", order))
    rows = client.post("/api/queries/categories.list").json()["categories"]
    assert [c["name"] for c in rows if c["name"] in order["names"]] == order["names"]
    use_tool(
        client, script, ToolCall("d", "remove_mail_folders", {"names": ["Cherries", "Apples"]})
    )
    rows = client.post("/api/queries/categories.list").json()["categories"]
    assert "Bananas" in {c["name"] for c in rows}
    assert not {"Cherries", "Apples"} & {c["name"] for c in rows}


def test_categories_saved_side_by_side_all_keep_their_rules(
    client: TestClient, script: Script
) -> None:
    """This used to fail with "No such file" and could lose a rule."""
    session = new_session(client)
    items = [{"categories": [{"name": f"C{n}", "sender": f"s{n}"}]} for n in range(6)]
    script.replies = [
        [ToolCall(f"c{n}", "create_mail_folders", item) for n, item in enumerate(items)],
        [TextChunk("Ok.")],
    ]
    chat(client, session, "Make them")
    assert {r["name"] for r in rules_of(client)} == {f"Category: C{n}" for n in range(6)}


# Mail


def test_many_conversations_change_in_one_call_with_one_approval(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    threads = two_filed_threads(client, script, fake)
    session = new_session(client)
    change = {"thread_ids": threads, "category": "Finance", "flagged": True, "status": "resolved"}
    script.replies = [
        [ToolCall("r", "read_thread", {"thread_ids": [threads[0]]})],
        [ToolCall("u", "update_mail", change)],
        [TextChunk("Done.")],
    ]
    # Filing mail is easy to put back, so it no longer asks after the chat read mail.
    chat(client, session, "Sort them")
    assert client.post("/api/queries/approvals.list").json()["approvals"] == []
    rows = client.post("/api/queries/threads.list", json={"folder": "all"}).json()["threads"]
    assert {(t["category"], t["flagged"], t["status"]) for t in rows} == {
        ("Finance", True, "resolved")
    }


def test_several_conversations_are_read_in_one_call(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    threads = two_filed_threads(client, script, fake)
    session = new_session(client)
    script.replies = [
        [ToolCall("r", "read_thread", {"thread_ids": [*threads, 999999]})],
        [TextChunk("Read both.")],
    ]
    done = chat_in_background(client, session, "Read them")
    wait(lambda: done, "finish")
    results = [m.text for m in script.requests[-1].messages if m.role == "tool"]
    assert len(results) == 1
    assert "Report one" in results[0] and "Report two" in results[0]
    assert "Conversation 999999 no longer exists." in results[0]


def test_mail_can_be_trashed_but_only_after_asking(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    threads = two_filed_threads(client, script, fake)
    ask_first(client, "trash_mail")
    session = new_session(client)
    script.replies = [
        [ToolCall("t", "trash_mail", {"thread_ids": threads[:1]})],
        [TextChunk("Ok.")],
    ]
    done = chat_in_background(client, session, "Delete it")
    approve_one(client)
    wait(lambda: done, "finish")
    wait(lambda: subjects(client, folder="all") == ["Report two"], "gone from all mail")


def test_rules_can_be_saved_changed_and_removed(client: TestClient, script: Script) -> None:
    first = {"name": "Bills", "sender": "acme", "category": "Bills"}
    use_tool(client, script, ToolCall("a", "save_rule", first))
    second = {"name": "Bills", "subject": "invoice", "skip_agent": True}
    use_tool(client, script, ToolCall("b", "save_rule", second))
    rules = rules_of(client)
    assert len(rules) == 1
    assert rules[0]["conditions"][0]["value"] == "invoice"
    assert rules[0]["actions"]["skip_agent"] is True
    assert "needs" in use_tool(client, script, ToolCall("c", "save_rule", {"name": "Empty"}))
    use_tool(client, script, ToolCall("d", "remove_rules", {"names": ["Bills"]}))
    assert rules_of(client) == []


# Tasks and reminders


def test_tasks_change_and_go_in_bulk_and_record_their_times(
    client: TestClient, script: Script
) -> None:
    made = {"tasks": [{"title": "One"}, {"title": "Two", "due": "2031-01-02"}, {"title": "Three"}]}
    use_tool(client, script, ToolCall("a", "create_tasks", made))
    rows = tasks_of(client)
    assert all(t["created"] and t["updated"] for t in rows)
    ids = {t["title"]: t["id"] for t in rows}
    changes = [
        {"task_id": ids["One"], "title": "First", "status": "done"},
        {"task_id": ids["Two"], "clear_due": True, "notes": "Soon"},
    ]
    use_tool(client, script, ToolCall("b", "update_tasks", {"changes": changes}))
    changed = {t["id"]: t for t in tasks_of(client, include_done=True)}
    first = changed[ids["One"]]
    assert (first["title"], first["status"]) == ("First", "done")
    assert first["completed"]
    assert first["updated"] >= first["created"]
    assert (changed[ids["Two"]]["due"], changed[ids["Two"]]["notes"]) == (None, "Soon")
    use_tool(
        client, script, ToolCall("c", "remove_tasks", {"task_ids": [ids["Two"], ids["Three"]]})
    )
    assert [t["title"] for t in tasks_of(client, include_done=True)] == ["First"]


def test_changing_a_task_records_when_and_reopening_clears_completed(client: TestClient) -> None:
    client.post("/api/commands/tasks.save", json={"title": "Mine"})
    task = tasks_of(client)[0]
    time.sleep(0.01)
    fields = {k: task[k] for k in ("id", "title", "notes", "due", "thread", "proposed")}
    client.post("/api/commands/tasks.save", json={**fields, "status": "done"})
    done = tasks_of(client, include_done=True)[0]
    assert done["completed"]
    assert done["updated"] > task["updated"]
    client.post("/api/commands/tasks.save", json={**fields, "status": "todo"})
    assert tasks_of(client)[0]["completed"] is None


def test_reminders_repeat_monthly_and_yearly_and_an_unknown_repeat_is_refused_out_loud(
    client: TestClient, script: Script
) -> None:
    made = {
        "reminders": [
            {"title": "Rent", "when": "2031-01-31T09:00", "repeat": "monthly"},
            {"title": "Renewal", "when": "2031-02-28T09:00", "repeat": "year"},
        ]
    }
    said = use_tool(client, script, ToolCall("a", "create_reminders", made))
    assert "every month" in said and "every year" in said
    rows = {r["title"]: r for r in client.post("/api/queries/reminders.list").json()["reminders"]}
    assert (rows["Rent"]["repeat"], rows["Renewal"]["repeat"]) == ("month", "year")
    # A word it doesn't know isn't saved, and the agent is told what to use.
    odd = {"reminders": [{"title": "Odd", "when": "2031-01-01T09:00", "repeat": "fortnightly"}]}
    said = use_tool(client, script, ToolCall("b", "create_reminders", odd))
    assert said.startswith("Not done") and "month" in said
    titles = {r["title"] for r in client.post("/api/queries/reminders.list").json()["reminders"]}
    assert "Odd" not in titles
    change = {"changes": [{"reminder_id": rows["Rent"]["id"], "repeat": "fortnightly"}]}
    said = use_tool(client, script, ToolCall("c", "update_reminders", change))
    assert said.startswith("Not done")


def test_a_search_for_nothing_says_what_to_give(client: TestClient, script: Script) -> None:
    said = use_tool(client, script, ToolCall("a", "search_mail", {"query": " "}))
    assert said.startswith("Not done: nothing to search for") and "a sender" in said


def test_a_proposal_with_a_day_that_doesnt_exist_is_refused_out_loud(
    client: TestClient, script: Script
) -> None:
    # They're the Mail agent's tools.
    def propose(call: ToolCall) -> str:
        script.replies = [[call], [TextChunk("Done.")]]
        chat(client, new_session(client), "@mail Do it")
        return last_result(script)

    said = propose(ToolCall("a", "propose_task", {"title": "X", "due": "2031-11-31"}))
    assert said.startswith("Not done: ") and "YYYY-MM-DD" in said
    said = propose(ToolCall("b", "propose_reminder", {"title": "Y", "when": "2031-02-30T09:00"}))
    assert said.startswith("Not done: ")
    assert client.post("/api/queries/reminders.list").json()["reminders"] == []


def test_a_reminder_with_a_repeat_the_app_doesnt_know_doesnt_break_the_list(
    client: TestClient,
) -> None:
    client.post("/api/commands/reminders.save", json={"title": "Fine", "when": "2031-01-01T09:00"})
    with agent_module.current().db.transaction() as tx:
        tx.execute(
            "INSERT INTO reminders (title, due_at, repeat, source, created) VALUES"
            " ('Old', '2031-01-02T09:00', 'fortnightly', 'agent', '2031-01-01T00:00')"
        )
    rows = client.post("/api/queries/reminders.list").json()["reminders"]
    assert {(r["title"], r["repeat"]) for r in rows} == {("Fine", "none"), ("Old", "none")}


def test_values_the_app_cant_use_are_refused_out_loud_and_never_saved(
    client: TestClient, script: Script
) -> None:
    def tasks() -> dict[str, Any]:
        return {t["title"]: t for t in tasks_of(client, include_done=True)}

    made = {"tasks": [{"title": "File it", "due": "2031-05-01"}]}
    use_tool(client, script, ToolCall("a", "create_tasks", made))
    task = tasks()["File it"]
    # Its own words for done become done; a word the app doesn't know is refused.
    change = {"changes": [{"task_id": task["id"], "status": "completed"}]}
    use_tool(client, script, ToolCall("b", "update_tasks", change))
    assert tasks()["File it"]["status"] == "done"
    odd = {"changes": [{"task_id": task["id"], "status": "parked"}]}
    assert use_tool(client, script, ToolCall("c", "update_tasks", odd)).startswith("Not done")
    late = {"tasks": [{"title": "Later", "due": "next week"}]}
    assert use_tool(client, script, ToolCall("d", "create_tasks", late)).startswith("Not done")
    assert "Later" not in tasks()
    vague = {"reminders": [{"title": "Call", "when": "tomorrow morning"}]}
    said = use_tool(client, script, ToolCall("e", "create_reminders", vague))
    assert said.startswith("Not done") and "YYYY-MM-DDTHH:MM" in said
    spaced = {"reminders": [{"title": "Call", "when": "2031-05-01 09:00:00"}]}
    use_tool(client, script, ToolCall("f", "create_reminders", spaced))
    reminders = client.post("/api/queries/reminders.list").json()["reminders"]
    assert [(r["title"], r["when"]) for r in reminders] == [("Call", "2031-05-01T09:00")]


def test_monthly_reminders_keep_their_day_through_short_months() -> None:
    from datetime import datetime

    from nexusai.modules.planner.module import next_due

    due = datetime(2031, 1, 31, 9, 0)
    steps = []
    for _ in range(3):
        due = next_due(due, "month", 31)
        steps.append(due.date().isoformat())
    assert steps == ["2031-02-28", "2031-03-31", "2031-04-30"]
    assert next_due(datetime(2032, 2, 29, 9), "year", 29).date().isoformat() == "2033-02-28"
    assert next_due(datetime(2031, 12, 15, 9), "month", 15).date().isoformat() == "2032-01-15"


def test_reminders_change_snooze_and_go_in_bulk_and_record_their_times(
    client: TestClient, script: Script
) -> None:
    made = {
        "reminders": [
            {"title": "One", "when": "2031-05-01T09:00"},
            {"title": "Two", "when": "2031-05-02T09:00"},
        ]
    }
    use_tool(client, script, ToolCall("a", "create_reminders", made))
    rows = client.post("/api/queries/reminders.list").json()["reminders"]
    assert all(r["created"] and r["updated"] for r in rows)
    one, two = sorted(rows, key=lambda r: r["title"])
    changes = [
        {"reminder_id": one["id"], "when": "2032-01-01T08:00", "repeat": "week"},
        {"reminder_id": two["id"], "snooze_minutes": 30},
    ]
    use_tool(client, script, ToolCall("b", "update_reminders", {"changes": changes}))
    rows = {r["id"]: r for r in client.post("/api/queries/reminders.list").json()["reminders"]}
    assert (rows[one["id"]]["when"], rows[one["id"]]["repeat"]) == ("2032-01-01T08:00", "week")
    assert rows[two["id"]]["when"] != two["when"]
    ids = {"reminder_ids": [one["id"], two["id"]]}
    use_tool(client, script, ToolCall("c", "remove_reminders", ids))
    assert client.post("/api/queries/reminders.list").json()["reminders"] == []


# Agents, memory, files and panels


def test_a_schedule_can_be_changed_paused_and_removed(client: TestClient, script: Script) -> None:
    client.post("/api/commands/schedules.save", json={"title": "Note", "prompt": "Say hi"})
    row = client.post("/api/queries/schedules.list").json()["schedules"][0]
    assert row["created"]
    assert row["updated"]
    ask_first(client, "update_routine", "remove_routines")
    session = new_session(client)
    # The tools take a routine's id, the same for every kind (SKILLS_AND_ROUTINES_PLAN step 1).
    routine = client.post("/api/queries/routines.list", json={}).json()["routines"][0]["id"]
    change = {"routine_id": routine, "enabled": False, "instructions": "Say bye"}
    script.replies = [[ToolCall("u", "update_routine", change)], [TextChunk("Paused.")]]
    done = chat_in_background(client, session, "@routines Pause it")
    approve_one(client)
    wait(lambda: done, "finish")
    changed = client.post("/api/queries/schedules.list").json()["schedules"][0]
    assert (changed["enabled"], changed["prompt"], changed["title"]) == (False, "Say bye", "Note")
    gone = {"routine_ids": [routine]}
    script.replies = [[ToolCall("r", "remove_routines", gone)], [TextChunk("Gone.")]]
    done = chat_in_background(client, session, "@routines Remove it")
    approve_one(client)
    wait(lambda: done, "removed")
    assert client.post("/api/queries/schedules.list").json()["schedules"] == []


def test_memory_can_be_changed_and_forgotten(client: TestClient, script: Script) -> None:
    row = client.post(
        "/api/commands/memory.save", json={"kind": "fact", "text": "Likes tea"}
    ).json()
    said = "I drink coffee now, not tea"
    change = {"text": "Likes coffee", "kind": "fact", "replaces": row["id"], "evidence": [said]}
    session = new_session(client)
    script.replies = [[ToolCall("a", "write_memory", change)], [TextChunk("Done.")]]
    chat(client, session, said)
    rows = client.post("/api/queries/memory.list", json={}).json()["rows"]
    assert [(r["text"], r["version"]) for r in rows] == [("Likes coffee", 2)]
    said = "Forget what I drink, it doesn't matter"
    gone = {**change, "forget": True, "evidence": [said]}
    script.replies = [[ToolCall("b", "write_memory", gone)], [TextChunk("Done.")]]
    chat(client, session, said)
    rows = client.post("/api/queries/memory.list", json={}).json()["rows"]
    assert [r["status"] for r in rows] == ["declined"]


def test_files_can_be_listed_moved_and_deleted_in_the_scratch_folder(
    client: TestClient, script: Script
) -> None:
    session = new_session(client)
    script.replies = [
        [ToolCall("w", "write_file", {"path": "a.txt", "content": "hello"})],
        [ToolCall("m", "move_file", {"source": "a.txt", "destination": "b.txt"})],
        [ToolCall("l", "list_files", {"path": "."})],
        [TextChunk("Listed.")],
    ]
    chat(client, session, "Do it")
    assert "b.txt" in last_result(script)
    ask_first(client, "remove_file")
    script.replies = [[ToolCall("d", "remove_file", {"path": "b.txt"})], [TextChunk("Gone.")]]
    done = chat_in_background(client, session, "Delete it")
    approve_one(client)
    wait(lambda: done, "deleted")
    assert last_result(script).startswith("Deleted")


def test_deleting_and_changing_routines_run_without_a_card_on_auto(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    threads = two_filed_threads(client, script, fake)
    use_tool(client, script, ToolCall("t", "trash_mail", {"thread_ids": threads[:1]}))
    wait(lambda: subjects(client, folder="all") == ["Report two"], "gone from all mail")
    session = new_session(client)
    script.replies = [
        [ToolCall("w", "write_file", {"path": "a.txt", "content": "hello"})],
        [ToolCall("d", "remove_file", {"path": "a.txt"})],
        [TextChunk("Gone.")],
    ]
    chat(client, session, "Do it")
    assert last_result(script).startswith("Deleted")
    client.post("/api/commands/schedules.save", json={"title": "Note", "prompt": "Say hi"})
    routine = client.post("/api/queries/routines.list", json={}).json()["routines"][0]["id"]
    change = {"routine_id": routine, "enabled": False}
    use_tool(client, script, ToolCall("u", "update_routine", change))
    assert client.post("/api/queries/schedules.list").json()["schedules"][0]["enabled"] is False
    use_tool(client, script, ToolCall("r", "remove_routines", {"routine_ids": [routine]}))
    assert client.post("/api/queries/schedules.list").json()["schedules"] == []


def test_panels_can_be_saved_and_removed(client: TestClient, script: Script) -> None:
    use_tool(client, script, ToolCall("a", "save_panel", {"title": "From Sam", "sender": "sam"}))
    panels = client.post("/api/queries/panels.board").json()["panels"]
    assert any(p["id"] == "from-sam" for p in panels)
    use_tool(client, script, ToolCall("b", "remove_panels", {"panel_ids": ["from-sam"]}))
    panels = client.post("/api/queries/panels.board").json()["panels"]
    assert not any(p["id"] == "from-sam" for p in panels)


def test_every_powerful_tool_has_a_row_in_settings(client: TestClient) -> None:
    """A new tool that forgets its row would otherwise be impossible to turn off."""
    catalog = {t["name"] for t in client.post("/api/queries/tools.catalog").json()["tools"]}
    context = agent_module.current().ctx
    built = {t.name for t in tools.build_tools(context, "s", tools.RunControl())}
    # These only talk to the person or other agents, or only suggest.
    talking = {
        "ask_user",
        "stay_silent",  # Only ends a run that a reply started.
        "suggest",
        "tell",
        "notify_person",
        "team_roster",
        "team_inbox",
        "team_assign",
        "team_message",
        "team_close",
        "load_skill",
        "read_skill_file",
        # Saving a chat as a skill: reading the chat, listing skills, and a save that always asks.
        "read_chat_steps",
        "list_skills",
        "save_skill",
        "read_feedback",
        "write_memory",
        "answer_suggestions",
        "find_tools",
        "propose_task",
        "propose_reminder",
        "draft_reply",
        "draft_forward",
        # A task's own plan and checkpoint, and the controls of tasks the agent gave (2026-12-06).
        "update_plan",
        "save_checkpoint",
        "pause_work",
        "resume_work",
        "continue_work",
        "stop_work",
        # Reading message rooms: switched per room, by its AI level (2026-12-06).
        "messages_rooms",
        "messages_participants",
        "messages_recent",
        "messages_thread",
        "messages_search",
    }
    assert built - catalog == talking
    # Merging is part of update_mail_folders, with a row of its own since it can't be undone.
    assert catalog - {"merge_mail_folders"} <= built


# Counts follow events


def category_events(client: TestClient) -> list[dict[str, Any]]:
    events = client.post("/api/events/log", json={}).json()["events"]
    return [e for e in events if e["type"] == "categories.changed"]


def test_moving_mail_announces_the_new_counts_without_being_asked(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    threads = two_filed_threads(client, script, fake)
    client.post("/api/commands/categories.save", json={"name": "Elsewhere"})
    client.post(
        "/api/commands/thread.setCategory", json={"id": threads[0], "category": "Elsewhere"}
    )

    def counts() -> dict[str, int] | None:
        found = category_events(client)
        if not found:
            return None
        latest = {c["name"]: c["count"] for c in found[-1]["payload"]["categories"]}
        return latest if latest.get("Elsewhere") == 1 else None

    assert wait(counts, "an event with the new counts")["Reports"] == 1


def test_nothing_is_announced_when_no_count_changed(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    threads = two_filed_threads(client, script, fake)
    client.post(
        "/api/commands/thread.setCategory", json={"id": threads[0], "category": "Elsewhere"}
    )
    wait(lambda: category_events(client), "first announcement")
    time.sleep(0.5)
    before = len(category_events(client))
    client.post("/api/commands/thread.setFlag", json={"id": threads[0], "flagged": True})
    time.sleep(0.5)
    assert len(category_events(client)) == before
    assert json.dumps(category_events(client)[-1]["payload"])


def test_category_tool_sets_and_reads_personalized_settings(
    client: TestClient, script: Script
) -> None:
    client.post("/api/commands/categories.save", json={"name": "Research"})
    result = use_tool(
        client,
        script,
        ToolCall(
            "personalize",
            "update_mail_folders",
            {
                "action": "change",
                "name": "Research",
                "mode": "smart",
                "description": "Only wireless network research",
                "in_priority": False,
            },
        ),
    )
    assert result == "Updated Research."
    saved = category_named(client, "Research")
    assert saved and saved["description"] == "Only wireless network research"
    assert saved["mode"] == "smart" and not saved["in_priority"]
    listed = use_tool(client, script, ToolCall("read-folders", "list_mail_folders", {}))
    assert "Only wireless network research" in listed and "mode: smart" in listed


def test_a_long_conversation_can_be_read_back_to_its_start(
    client: TestClient, script: Script, fake: FakeMail
) -> None:
    from test_mail_intelligence import plan_thread

    connect(client, fake)
    plan_thread(fake, 12)
    from test_mail_intelligence import mail_context

    thread = triaged(client, "Plan")["id"]
    wait(
        lambda: not agent_module.mail_agent.waiting_count(mail_context(client)) or None, "all read"
    )
    session = new_session(client)
    script.replies = [
        [ToolCall("r", "read_thread", {"thread_ids": [thread], "skip_newest": 10})],
        [TextChunk("Read the start.")],
    ]
    done = chat_in_background(client, session, "How did it start?")
    wait(lambda: done, "finish")
    result = next(m.text for m in script.requests[-1].messages if m.role == "tool")
    assert "Step 1 " in result and "Step 2 " in result and "Step 3 " not in result
    assert "[10 newer messages left out]" in result


def test_posty_finds_and_imports_pst_files_with_its_own_tools(
    client: TestClient, script: Script, tmp_path: Any, monkeypatch: Any
) -> None:
    # Asked to add PST mail, Posty ran Python through run_command, having no tool (2026-11-27).
    import sys
    from pathlib import Path

    from nexusai.modules.mail import pst, pst_search

    tests = Path(__file__).parent
    monkeypatch.setattr(
        pst,
        "worker_command",
        lambda path, start: [sys.executable, str(tests / "fake_pst_worker.py"), path, str(start)],
    )
    monkeypatch.setenv("PYTHONPATH", str(tests))
    archive = tmp_path / "Outlook Files" / "old.pst"
    archive.parent.mkdir()
    archive.write_bytes(b"x")
    monkeypatch.setattr(pst_search, "usual_places", lambda: [tmp_path])

    found = use_tool(client, script, ToolCall("f", "search_pst_files", {}))
    assert "Done: found 1" in found and str(archive) in found and "already imported" not in found

    started = use_tool(client, script, ToolCall("i", "import_pst", {"path": str(archive)}))
    assert started.startswith("Done: importing old.pst")
    wait(
        lambda: "finished" in use_tool(client, script, ToolCall("l", "list_pst_imports", {})),
        "import to finish",
    )
    assert "5 of 5 read, 5 added" in use_tool(client, script, ToolCall("l", "list_pst_imports", {}))
    assert "already imported" in use_tool(client, script, ToolCall("f", "search_pst_files", {}))

    again = use_tool(client, script, ToolCall("i", "import_pst", {"path": str(archive)}))
    assert again.startswith("Not done:") and "list_pst_imports" in again
    missing = use_tool(
        client, script, ToolCall("i", "import_pst", {"path": str(tmp_path / "no.pst")})
    )
    assert missing.startswith("Not done:") and "search_pst_files" in missing


def test_pst_tools_are_found_with_find_tools_not_shown_up_front(
    client: TestClient, script: Script
) -> None:
    assert not {"search_pst_files", "import_pst", "list_pst_imports"} & tools.LEAD_SHOWN
    found = use_tool(client, script, ToolCall("t", "find_tools", {"query": "import a PST archive"}))
    assert "import_pst" in found and "search_pst_files" in found
