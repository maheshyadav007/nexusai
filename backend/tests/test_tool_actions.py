"""Every agent tool says what it does: reads, changes the person's data, writes files, runs
commands or sends. Checks that ask "could this run have changed something?" read it from one
place, `policy.action_of`, and never guess (2026-11-29).

The bug this guards: `update_brief` and `draft_reply` had no entry, so a task handed to the
Brief writer that saved the brief was reported to Posty as "changed nothing", and Posty rejected
work that was done and told the person the brief wasn't updated.
"""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from nexusai.modules.agent import module as agent_module
from nexusai.modules.agent import policy, team, tools
from test_agent_work import (
    app_config,  # noqa: F401
    client,  # noqa: F401
    fake,  # noqa: F401
    script,  # noqa: F401
)


def _every_tool_name() -> set[str]:
    """Every tool any agent can be given: the full set, and the jobs only one agent has."""
    ctx = agent_module.current().ctx
    control = tools.RunControl()
    names = {tool.name for tool in tools.build_tools(ctx, "s", control)}
    only = frozenset(tools.MAIL_AGENT_ONLY | tools.BRIEF_AGENT_ONLY | tools.BRIEF_TOOLS)
    names |= {tool.name for tool in tools.build_tools(ctx, "s", control, allowed=only)}
    return names


def test_every_agent_tool_says_what_it_does(client: TestClient) -> None:  # noqa: F811
    # A tool added without an entry fails here, before any check has to guess about it.
    missing = sorted(name for name in _every_tool_name() if policy.action_of(name) is None)
    assert not missing, f"Add these to policy.TOOL_ENTRIES or policy.UNLISTED_ACTIONS: {missing}"


def test_an_entry_is_never_in_both_places() -> None:
    # One answer per tool: a Settings row, or an unlisted action, not both.
    assert not set(policy.UNLISTED_ACTIONS) & set(policy.TOOLS_BY_NAME)


def test_what_changes_and_what_only_reads() -> None:
    for name in [
        "update_brief",
        "draft_reply",
        "draft_forward",
        "propose_task",
        "propose_reminder",
        "write_memory",
        "record_triage",
        "notify_person",
    ]:
        assert policy.changes_something(name), name
    for name in [
        "list_open_work",
        "read_feedback",
        "read_item",
        "search_mail",
        "find_tools",
        "load_skill",
    ]:
        assert not policy.changes_something(name), name
    # Tools from servers the person added can change anything, so they count as changes.
    assert policy.changes_something(f"{policy.CONNECTOR_PREFIX}server__do_it")
    # Something with no entry at all is taken as a change: never as "nothing happened".
    assert policy.changes_something("a_tool_nobody_listed")


def _report_note(tool_names: list[str]) -> str:
    """What the assigner would be told about a run that used these tools."""
    ctx = agent_module.current().ctx
    session = f"owner-{'-'.join(tool_names) or 'none'}"
    created = (datetime.now(UTC) - timedelta(minutes=1)).isoformat()
    for index, name in enumerate(tool_names):
        tools.record_call(ctx, session, f"call-{index}", name, {}, "Saved.", 5)
    return team._changed_nothing(ctx.bus.db, {"owner_session": session, "created": created})


def test_a_task_that_saved_the_brief_or_wrote_a_draft_is_not_said_to_have_changed_nothing(
    client: TestClient,  # noqa: F811
) -> None:
    assert _report_note(["list_open_work", "read_item", "update_brief", "team_close"]) == ""
    assert _report_note(["read_thread", "draft_reply"]) == ""
    assert _report_note(["propose_task"]) == ""


def test_a_task_that_only_read_or_talked_is_said_to_have_changed_nothing(
    client: TestClient,  # noqa: F811
) -> None:
    assert "changed nothing" in _report_note(["list_open_work", "read_item", "team_close"])
    # Notes and talking aren't the work either, though they write something.
    assert "changed nothing" in _report_note(["write_memory", "team_message"])
