# ruff: noqa: F811
"""Routines that use skills, end to end with the fake model (SKILLS_AND_ROUTINES_PLAN §6).

A routine is a trigger plus a skill with its arguments. A run starts fresh, with the skill in
full and only the tools it needs, never one that deletes, everything pre-approved. It must end
with report_run_result, and the app checks the claim. A new routine is tried first, changing
nothing, and runs only once the person keeps it."""

from typing import Any

from fastapi.testclient import TestClient

from nexusai.modules.agent import module as agent_module
from nexusai.modules.agent import routines, skills
from nexusai.modules.agent.providers import TextChunk, ToolCall
from test_agent_work import (
    Script,
    app_config,  # noqa: F401
    client,  # noqa: F401
    fake,  # noqa: F401
    script,  # noqa: F401
    wait,
)
from test_chat_engine_tools import chat, new_session

STATUS_SKILL = """## Steps
1. Read what $for's team finished in $period with search_mail.
2. Save a draft to $for with save_draft. Never send it.
"""


def post(client: TestClient, name: str, kind: str = "commands", **body: Any) -> Any:
    response = client.post(f"/api/{kind}/{name}", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def add_skill(name: str = "writing-weekly-status", tools: list[str] | None = None) -> None:
    ctx = agent_module.current().ctx
    files = skills.compose(
        name,
        "Writes a weekly team status. Use when asked for a status.",
        STATUS_SKILL,
        tools or ["search_mail", "save_draft"],
        {"for": "Ravi", "period": "since the last status"},
    )
    found = skills.propose(ctx, files, "a test", "person")
    skills.decide(ctx, found.id, True)


def make_routine(client: TestClient, **fields: Any) -> int:
    """A kept routine on a time, the way the Routines agent's create_routine and Keep it make one."""
    ctx = agent_module.current().ctx
    post(
        client,
        "schedules.save",
        title=fields.pop("name", "Friday status to Ravi"),
        prompt=fields.pop("outcome", "A status draft to Ravi"),
        every="week",
        weekday=4,
        time="16:00",
    )
    row = routines.listing(ctx).routines[-1]
    routines.set_fields(ctx, row.id, "set up", **fields)
    return row.id


def run_now(client: TestClient, routine: int) -> dict[str, Any]:
    post(client, "routines.runNow", id=routine)

    def finished() -> Any:
        runs = post(client, "routines.get", "queries", id=routine)["runs"]
        return runs if runs and runs[0]["result"] else None

    return wait(finished, "the run's result", 20)[0]


def report(result: str, summary: str) -> list[Any]:
    return [ToolCall("r", "report_run_result", {"result": result, "summary": summary})]


def test_a_skill_takes_its_arguments_in_chat_and_from_a_routine(
    client: TestClient, script: Script
) -> None:
    """Case 5: the same $for is filled by its default, by what the person said, and by a routine."""
    add_skill()
    ctx = agent_module.current().ctx
    session = new_session(client)
    usual = skills.load(ctx, session, "session", "writing-weekly-status")
    assert "what Ravi's team finished in since the last status" in usual
    named = skills.load(
        ctx, new_session(client), "session", "writing-weekly-status", {"for": "Meera"}
    )
    assert "Meera's team" in named and "With: for = Meera" in named
    routine = make_routine(client, skills=["writing-weekly-status"], arguments={"for": "Arun"})
    found = routines.get(agent_module.current().db, routine)
    assert found is not None
    text = dict(routines.skill_layers(ctx, found))["writing-weekly-status"]
    assert "Arun's team" in text and "$for" not in text


def test_a_run_starts_fresh_with_its_skill_and_only_its_tools(
    client: TestClient, script: Script
) -> None:
    add_skill()
    routine = make_routine(
        client,
        skills=["writing-weekly-status"],
        arguments={"for": "Arun"},
        deliver_to="task",
        success_check="a task for Arun's status exists",
        avoid="mail to anyone else",
    )
    script.replies = [
        [ToolCall("d", "create_tasks", {"tasks": [{"title": "Send Arun the status"}]})],
        report("done", "Added a task to send Arun the status."),
    ]
    first = run_now(client, routine)
    assert first["result"] == "done", first
    sent = script.requests[0]
    names = {tool.name for tool in sent.tools}
    assert {
        "report_run_result",
        "create_tasks",
        "save_draft",
        "search_mail",
        "team_assign",
    } <= names
    # Never anything that deletes, no asking (nobody is there), nothing it doesn't need.
    assert (
        not {
            "remove_tasks",
            "remove_drafts",
            "trash_mail",
            "ask_user",
            "run_command",
        }
        & names
    )
    assert (
        "Skill (writing-weekly-status)" in sent.instructions and "Arun's team" in sent.instructions
    )
    note = sent.messages[0].text
    assert "pre-approved" in note and "task" in note and "mail to anyone else" in note
    # Adding the task didn't ask: the person approved it when they kept the routine.
    assert post(client, "approvals.list", "queries")["approvals"] == []
    script.replies = [report("nothing_new", "No new sent mail since the last run.")]
    second = run_now(client, routine)
    assert second["result"] == "nothing_new" and second["session"] != first["session"]


def test_a_claim_is_checked_and_a_run_without_one_fails(client: TestClient, script: Script) -> None:
    routine = make_routine(client, deliver_to="draft to Ravi")
    script.replies = [report("done", "Wrote it.")]
    said_done = run_now(client, routine)
    assert (
        said_done["result"] == "failed" and "put nothing in draft to Ravi" in said_done["summary"]
    )
    script.replies = [[TextChunk("All finished.")], [TextChunk("It's all there.")]]
    silent = run_now(client, routine)
    assert silent["result"] == "failed" and "without reporting" in silent["summary"]


def test_a_run_that_answers_without_reporting_is_asked_for_its_result_once(
    client: TestClient, script: Script
) -> None:
    """Its answer was right and it counted as failed (GPT-6 Luna, 2026-12-27)."""
    routine = make_routine(client, deliver_to="chat")
    script.replies = [[TextChunk("Jin is blocked on the DBA.")], report("done", "Jin: the DBA.")]
    run = run_now(client, routine)
    assert (run["result"], run["summary"]) == ("done", "Jin: the DBA.")
    asked = script.requests[-1]
    assert asked.named() == ["report_run_result"] and len(asked.narrowed().tools) == 1
    # Without an answer there's nothing to report.
    before = len(script.requests)
    script.replies = [[TextChunk("")]]
    assert run_now(client, routine)["result"] == "failed" and len(script.requests) == before + 1


def test_needs_you_is_told_once_per_problem_and_shows_until_seen(
    client: TestClient, script: Script
) -> None:
    routine = make_routine(client)
    db = agent_module.current().db

    def notices() -> int:
        return len(
            db.fetch_all(
                "SELECT 1 FROM events WHERE type = 'notification.requested'"
                " AND payload LIKE '%needs you%'"
            )
        )

    script.replies = [report("needs_you", "The portal asked you to sign in again.")]
    run_now(client, routine)
    assert notices() == 1
    script.replies = [report("needs_you", "Still waiting for you to sign in.")]
    run_now(client, routine)
    assert notices() == 1
    today = post(client, "routines.attention", "queries")["routines"]
    assert [row["id"] for row in today] == [routine]
    post(client, "routines.seen", id=routine)
    assert post(client, "routines.attention", "queries")["routines"] == []


def test_a_removed_skill_fails_the_run_at_once(client: TestClient, script: Script) -> None:
    add_skill()
    routine = make_routine(client, skills=["writing-weekly-status"])
    skills.remove(agent_module.current().ctx, "writing-weekly-status")
    failed = run_now(client, routine)
    assert failed["result"] == "failed" and "writing-weekly-status" in failed["summary"]
    assert script.requests == []


def test_a_try_changes_nothing(client: TestClient, script: Script) -> None:
    session = new_session(client)
    script.replies = [
        [
            ToolCall(
                "c",
                "create_routine",
                {
                    "name": "Weekly status",
                    "instructions": "A status draft to Ravi",
                    "every": "week",
                    "weekday": "Friday",
                    "time": "16:00",
                    "deliver_to": "task",
                },
            )
        ],
        [TextChunk("Proposed.")],
        [ToolCall("d", "create_tasks", {"tasks": [{"title": "Send Ravi the status"}]})],
        report("done", "Would add a task to send Ravi the status."),
    ]
    chat(client, session, "@routines Every Friday at 4, a status draft to Ravi")
    card = wait(
        lambda: [
            r
            for r in post(client, "routines.list", "queries", proposed_in=session)["routines"]
            if r["trial"] and r["trial"]["result"]
        ],
        "the try",
    )[0]
    assert card["trial"]["result"] == "done"
    db = agent_module.current().db
    tried = db.fetch_all("SELECT status FROM tool_calls WHERE tool = 'create_tasks'")
    assert [row["status"] for row in tried] == ["tried"]
    assert post(client, "tasks.list", "queries")["tasks"] == []
    # Nothing runs until it's kept.
    assert not card["enabled"] and card["next_run"] is None
    post(client, "routines.remove", id=card["id"])
    assert post(client, "routines.list", "queries", proposed_in=session)["routines"] == []


def test_a_run_hands_work_to_the_team_and_is_judged_on_its_report(
    client: TestClient, script: Script
) -> None:
    """Decided 2026-12-02: a routine runs as Posty and may hand work on, waiting for the report."""
    routine = make_routine(client, deliver_to="chat")
    db = agent_module.current().db
    script.replies = [
        [ToolCall("a", "team_assign", {"to": "@mail", "objective": "File last week's PLM mail"})],
        [TextChunk("Handed over.")],
        # The Mail agent's run.
        [
            ToolCall(
                "m",
                "team_close",
                {"task": 1, "action": "report", "outcome": "Filed 3.", "evidence": ["thread 1"]},
            )
        ],
        # The routine's run again, woken by the report.
        [ToolCall("v", "team_close", {"task": 1, "action": "verify", "outcome": "Checked"})],
        report("done", "The Mail agent filed 3 conversations."),
    ]
    post(client, "routines.runNow", id=routine)
    run = wait(
        lambda: (lambda runs: runs[0] if runs and runs[0]["result"] else None)(
            post(client, "routines.get", "queries", id=routine)["runs"]
        ),
        "judged after the report",
        30,
    )
    assert run["result"] == "done" and "filed 3" in run["summary"]
    assert db.fetch_all("SELECT state FROM team_tasks")[0]["state"] == "verified"


def test_every_kind_is_listed_changed_and_removed_by_id(client: TestClient, script: Script) -> None:
    """Plan step 1: the Routines agent couldn't see routines started by mail, or checks."""
    post(
        client,
        "triggers.save",
        title="Invoices from Acme",
        event="mail.received",
        prompt="File it",
        match_from="acme.com",
    )
    post(client, "checks.save", title="Build server", url="https://build.example/health")
    ctx = agent_module.current().ctx
    listed = {row.name: row for row in routines.listing(ctx).routines}
    assert listed["Invoices from Acme"].trigger == "When new mail arrives from acme.com"
    assert listed["Build server"].kind == "check"
    script.replies = [
        [ToolCall("l", "list_routines", {})],
        [
            ToolCall(
                "u",
                "update_routine",
                {"routine_id": listed["Invoices from Acme"].id, "mail_from": "acme.io"},
            )
        ],
        [ToolCall("x", "remove_routines", {"routine_ids": [listed["Build server"].id]})],
        [TextChunk("Done.")],
    ]
    post(client, "permissions.save", yolo=True)
    chat(client, new_session(client), "@routines Acme moved to acme.io, and drop the build check")
    seen = [
        m for m in script.requests[1].messages if "Invoices from Acme" in getattr(m, "text", "")
    ]
    assert seen, "list_routines shows mail routines"
    after = {row.name: row for row in routines.listing(ctx).routines}
    assert after["Invoices from Acme"].trigger == "When new mail arrives from acme.io"
    assert "Build server" not in after


def test_a_change_is_kept_as_a_version_and_can_be_put_back(client: TestClient) -> None:
    routine = make_routine(client, deliver_to="chat")
    ctx = agent_module.current().ctx
    routines.set_fields(ctx, routine, "Result to a draft", deliver_to="draft to Ravi")
    detail = post(client, "routines.get", "queries", id=routine)
    assert detail["routine"]["deliver_to"] == "draft to Ravi"
    first = min(v["version"] for v in detail["versions"])
    post(client, "routines.restore", id=routine, version=first)
    assert post(client, "routines.get", "queries", id=routine)["routine"]["deliver_to"] == "chat"


def test_a_skill_page_shows_its_inputs_and_what_uses_it(client: TestClient) -> None:
    add_skill()
    make_routine(client, skills=["writing-weekly-status"])
    found = next(
        s
        for s in post(client, "skills.list", "queries")["skills"]
        if s["name"] == "writing-weekly-status"
    )
    assert found["arguments"] == [
        {"name": "for", "default": "Ravi"},
        {"name": "period", "default": "since the last status"},
    ]
    assert [use["name"] for use in found["used_by"]] == ["Friday status to Ravi"]


def test_changing_when_it_runs_from_its_page_is_a_version(client: TestClient) -> None:
    """Real run 2026-12-02: a time changed from the routine's own form left no version to put back."""
    routine = make_routine(client)
    ctx = agent_module.current().ctx
    found = routines.get(agent_module.current().db, routine)
    assert found is not None
    before = len(post(client, "routines.get", "queries", id=routine)["versions"])
    row = next(
        r
        for r in post(client, "schedules.list", "queries")["schedules"]
        if str(r["id"]) == found.ref
    )
    saved = {
        k: v
        for k, v in row.items()
        if k not in {"next_run", "last_run", "last_session", "created", "updated", "routine"}
    }
    response = client.post("/api/commands/schedules.save", json={**saved, "time": "17:30"})
    assert response.status_code == 200, response.text
    versions = post(client, "routines.get", "queries", id=routine)["versions"]
    assert len(versions) == before + 1 and versions[0]["summary"] == "Changed when it runs"
    assert ctx is not None
