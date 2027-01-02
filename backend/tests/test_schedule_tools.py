"""Posty sets up schedules by asking: a wrong call is fixed before the person sees it, the card
says when it runs in plain words, and the result tells the model what happened and what's next."""
# ruff: noqa: F811

from typing import Any

from fastapi.testclient import TestClient

from nexusai.contracts.agent import Permissions
from nexusai.modules.agent.providers import TextChunk, ToolCall
from test_agent_work import Script, app_config, client, fake, script, wait  # noqa: F401
from test_chat_engine import (
    approve_when_asked,
    chat,
    chat_in_background,
    last_tool_result,
    new_session,
)


def schedules(client: TestClient) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = client.post("/api/queries/schedules.list").json()["schedules"]
    return rows


def approvals(client: TestClient) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = client.post("/api/queries/approvals.list").json()["approvals"]
    return found


def call(client: TestClient, script: Script, name: str, arguments: dict[str, Any]) -> str:
    """A call that's refused before asking: it returns at once, with no approval."""
    script.replies = [[ToolCall("c1", name, arguments)], [TextChunk("Ok.")]]
    # Routines are the Routines agent's job, so the work goes to it.
    chat(client, new_session(client), "@routines Do it")
    told = last_tool_result(script)
    tries_done()
    return told


def tries_done() -> None:
    """A proposal's try runs by itself; wait for it so it can't take the next step's replies."""
    from nexusai.modules.agent.module import current

    db = current().db
    wait(
        lambda: (
            not db.fetch_all(
                "SELECT 1 FROM trigger_runs WHERE trial = 1 AND status IN ('pending', 'running')"
            )
        ),
        "the try",
    )


def approved(
    client: TestClient, script: Script, name: str, arguments: dict[str, Any]
) -> tuple[dict[str, Any], str]:
    script.replies = [[ToolCall("c1", name, arguments)], [TextChunk("Ok.")]]
    done = chat_in_background(client, new_session(client), "@routines Do it")
    card = approve_when_asked(client)
    wait(lambda: done, "finish")
    return card, last_tool_result(script)


FRIDAY = {
    "name": "Friday status",
    "instructions": "Write my team status.",
    "every": "week",
    "weekday": "Friday",
    "time": "17:00",
}


def test_a_wrong_call_is_explained_and_never_reaches_the_person(
    client: TestClient, script: Script
) -> None:
    told = call(
        client,
        script,
        "create_routine",
        {"name": "Status", "instructions": "Write it.", "every": "week"},
    )
    assert "every='week' needs weekday" in told
    assert "Example: create_routine(" in told
    told = call(client, script, "create_routine", {**FRIDAY, "time": "5pm"})
    assert "time" in told and "Not run" in told
    told = call(client, script, "create_routine", {**FRIDAY, "every": "fortnightly"})
    assert "every" in told and "Not run" in told
    told = call(client, script, "create_routine", {**FRIDAY, "every": "once", "date": "2020-01-01"})
    assert "in the past" in told
    assert approvals(client) == []
    assert schedules(client) == []


def proposals(client: TestClient) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = client.post(
        "/api/queries/routines.list", json={"proposed_in": None}
    ).json()["routines"]
    db = __import__("nexusai.modules.agent.module", fromlist=["current"]).current().db
    from nexusai.modules.agent import routines

    found = [
        routines.row_of(db, routines._routine(r)) for r in db.fetch_all("SELECT * FROM routines")
    ]
    return [row.model_dump() for row in found if row is not None] or rows


def kept(client: TestClient, script: Script, arguments: dict[str, Any]) -> dict[str, Any]:
    """Proposed by the Routines agent, then kept on its card, as the person would."""
    told = call(client, script, "create_routine", arguments)
    assert told.startswith("Proposed routine"), told
    made = next(r for r in proposals(client) if r["name"] == arguments["name"])
    client.post("/api/commands/routines.keep", json={"id": made["id"]})
    return made


def test_the_card_says_when_in_plain_words_and_the_result_says_what_happens_next(
    client: TestClient, script: Script
) -> None:
    """A routine is proposed, not made: nothing asks first, and the card says when in words."""
    script.default = [ToolCall("r", "report_run_result", {"result": "done", "summary": "Tried."})]
    told = call(client, script, "create_routine", FRIDAY)
    assert approvals(client) == []
    [made] = proposals(client)
    assert told.startswith(f"Proposed routine {made['id']}: Friday status.")
    assert "nothing runs until they keep it" in told
    assert (made["trigger"], made["status"], made["enabled"]) == (
        "Every Friday at 17:00",
        "proposed",
        False,
    )
    [row] = schedules(client)
    assert (row["title"], row["every"], row["weekday"], row["time"], row["enabled"]) == (
        "Friday status",
        "week",
        4,
        "17:00",
        False,
    )


def test_the_same_name_points_to_the_one_that_exists(client: TestClient, script: Script) -> None:
    call(client, script, "create_routine", FRIDAY)
    told = call(
        client, script, "create_routine", {**FRIDAY, "name": "friday STATUS", "time": "18:00"}
    )
    assert "is already called Friday status" in told and "update_routine" in told
    assert len(schedules(client)) == 1


def test_a_change_shows_before_and_after_and_only_what_changed(
    client: TestClient, script: Script
) -> None:
    made = kept(client, script, FRIDAY)
    body = Permissions(tools={"update_routine": "ask"}).model_dump()
    client.post("/api/commands/permissions.save", json=body)
    card, told = approved(
        client, script, "update_routine", {"routine_id": made["id"], "time": "18:00"}
    )
    assert card["detail"] == "When: every Friday at 17:00 → every Friday at 18:00"
    assert "next run Friday " in told
    told = call(client, script, "update_routine", {"routine_id": made["id"], "time": "18:00"})
    assert told.startswith("Nothing to change")
    card, told = approved(
        client, script, "update_routine", {"routine_id": made["id"], "enabled": False}
    )
    assert card["detail"] == "Paused"
    assert "paused" in told
    assert schedules(client)[0]["enabled"] is False


def test_new_cadences_and_an_end_date(client: TestClient, script: Script) -> None:
    call(
        client,
        script,
        "create_routine",
        {
            "name": "Month end",
            "instructions": "Sum up the month.",
            "every": "month",
            "month_day": 31,
            "time": "16:00",
            "until": "2099-12-31",
        },
    )
    call(
        client,
        script,
        "create_routine",
        {
            "name": "Standup notes",
            "instructions": "Note blockers.",
            "every": "weekdays",
            "time": "09:30",
        },
    )
    said = {row["name"]: row["trigger"] for row in proposals(client)}
    assert said["Month end"] == "On the last day of every month at 16:00, until 2099-12-31"
    assert said["Standup notes"] == "Every weekday (Monday to Friday) at 09:30"


def test_built_in_schedules_and_missing_ones_are_refused_with_the_way_forward(
    client: TestClient, script: Script
) -> None:
    listed = call(client, script, "list_routines", {})
    assert "Built in: Your brief — comes with the app" in listed
    told = call(client, script, "update_routine", {"routine_id": 1_000, "time": "09:00"})
    assert "no routine 1000" in told and "list_routines" in told
    told = call(client, script, "remove_routines", {"routine_ids": [1_000]})
    assert "no routine 1000" in told
    assert approvals(client) == []


def test_one_tool_makes_a_routine_on_mail_or_a_check(
    client: TestClient, script: Script, monkeypatch: Any
) -> None:
    """TOOLS_PLAN §2: create_routine sets up every kind the Routines page can, as a proposal."""
    from nexusai.modules.agent import checks

    monkeypatch.setattr(checks, "look", lambda url, expect: (True, "Answered 200"))
    told = call(
        client,
        script,
        "create_routine",
        {
            "name": "Jira digest",
            "instructions": "Sum up what changed",
            "starts": "mail",
            "mail_from": "jira@acme.com",
            "mentions_me": True,
        },
    )
    assert told.startswith("Proposed routine") and "No mail like this has come in yet" in told
    triggers = client.post("/api/queries/triggers.list", json={}).json()["triggers"]
    made = next(t for t in triggers if t["title"] == "Jira digest")
    assert (made["match_from"], made["match_me"], made["prompt"], made["enabled"]) == (
        "jira@acme.com",
        True,
        "Sum up what changed",
        False,
    )
    digest = next(r for r in proposals(client) if r["name"] == "Jira digest")
    assert digest["trigger"] == "When new mail arrives from jira@acme.com that names you"
    told = call(
        client,
        script,
        "create_routine",
        {
            "name": "Wiki up",
            "instructions": "Tell me if it's down",
            "starts": "check",
            "check_url": "https://wiki.acme.com",
            "check_every_minutes": 15,
        },
    )
    assert told.startswith("Proposed routine") and "Tried it: Answered 200." in told
    checks_list = client.post("/api/queries/checks.list", json={}).json()["checks"]
    assert [(c["url"], c["every_minutes"]) for c in checks_list if c["title"] == "Wiki up"] == [
        ("https://wiki.acme.com", 15)
    ]
    # A check needs its address.
    told = call(
        client,
        script,
        "create_routine",
        {"name": "No address", "instructions": "x", "starts": "check"},
    )
    assert "check_url" in told
