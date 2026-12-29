# ruff: noqa: F811
"""GitHub's daily tools (2026-12-03): issues with labels, pull requests, reviews, comments, labels,
releases and CI runs, from github_commands' table.

Every tool is run, against the fake gh and its exact arguments checked; and every tool's command
line is handed to the real gh (when it's installed), signed out, to prove gh accepts its flags:
gh rejects an unknown flag or argument before it checks the sign-in.
"""

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from nexusai.modules.connectors import github_commands, github_gh, local
from nexusai.modules.connectors.github_commands import COMMANDS, Arg, Command
from test_agent_work import Script, app_config, client, fake, script, wait  # noqa: F401
from test_github_integration import company, gh, github_client, github_row, ran  # noqa: F401
from test_github_sign_in import use_fake
from waiting import SECONDS

SAMPLE: dict[str, Any] = {
    "repo": "acme/web",
    "owner": "acme",
    "number": 5,
    "text": "Some words",
    "name": "bug",
    "names": ["bug", "ui"],
    "flag": True,
    "limit": 10,
}


def sample(arg: Arg) -> Any:
    if arg.kind in {"choice", "switch"}:
        return arg.choices[0]
    return SAMPLE[arg.kind]


def values_for(command: Command, everything: bool = True) -> dict[str, Any]:
    return {
        arg.name: sample(arg)
        for arg in github_gh.args_of(command)
        if arg is not github_gh.OFFSET and (everything or arg.required)
    }


@pytest.mark.parametrize("command", COMMANDS, ids=lambda command: command.tool)
def test_every_tool_runs_gh_with_what_it_was_given(gh: Path, command: Command) -> None:
    said = github_gh.call(command, values_for(command))
    argv = ran(gh)[-1]["args"]
    assert argv[: len(command.gh)] == list(command.gh)
    assert all(flag in argv for flag in command.always)
    for arg in command.args:
        if arg.kind == "flag":
            assert arg.flag in argv, arg.name
        elif arg.kind == "switch":
            assert f"--{arg.choices[0]}" in argv, arg.name
        elif arg.flag:
            value = sample(arg)
            for item in value if isinstance(value, list) else [value]:
                assert f"{arg.flag}={item}" in argv, arg.name
        else:
            # Positional arguments come after --, so none can be read as a flag.
            assert str(sample(arg)) in argv[argv.index("--") :], arg.name
    if command.repo == "flag":
        assert "--repo=acme/web" in argv
    elif command.repo == "positional":
        assert argv[argv.index("--") + 1] == "acme/web"
    if command.json:
        assert f"--json={command.json}" in argv
        assert json.loads(said)["fields"] == command.json.split(",")
    if command.writes:
        assert "done" in said


@pytest.mark.parametrize("command", COMMANDS, ids=lambda command: command.tool)
def test_every_tool_works_with_only_what_it_needs(gh: Path, command: Command) -> None:
    github_gh.call(command, values_for(command, everything=False))
    assert ran(gh)[-1]["args"][: len(command.gh)] == list(command.gh)


def test_a_missing_requirement_is_said_and_gh_isnt_run(gh: Path) -> None:
    create = github_commands.BY_TOOL["create_issue"]
    with pytest.raises(ValueError, match="create_issue needs body"):
        github_gh.call(create, {"repo": "acme/web", "title": "Login fails"})
    assert not gh.exists()


@pytest.mark.skipif(shutil.which("gh") is None, reason="the real gh isn't installed here")
@pytest.mark.parametrize("command", COMMANDS, ids=lambda command: command.tool)
def test_the_real_gh_accepts_every_tools_flags(command: Command, tmp_path: Path) -> None:
    """Signed out on purpose (an empty config folder): gh checks flags and arguments first, so an
    answer that asks to sign in means it took the command line as it is."""
    argv = github_gh.argv_of(command, values_for(command))
    env = {
        **{k: v for k, v in os.environ.items() if not k.startswith("GH_") and k != "GITHUB_TOKEN"},
        "GH_CONFIG_DIR": str(tmp_path),
        "GH_PROMPT_DISABLED": "1",
    }
    done = subprocess.run(
        [str(shutil.which("gh")), *argv],
        capture_output=True,
        text=True,
        env=env,
        cwd=tmp_path,
        timeout=SECONDS,
        check=False,
    )
    said = done.stdout + done.stderr
    assert "gh auth login" in said, f"gh {' '.join(argv)}\n{said}"


def test_daily_work_runs_the_commands_a_person_would_type(gh: Path) -> None:
    def ran_for(tool: str, **values: Any) -> list[str]:
        github_gh.call(github_commands.BY_TOOL[tool], {"repo": "acme/web", **values})
        return list(ran(gh)[-1]["args"])

    # A feature request with labels.
    assert ran_for(
        "create_issue",
        title="Export to CSV",
        body="It would help to export the list.",
        labels=["enhancement", "good first issue"],
    ) == [
        "issue",
        "create",
        "--repo=acme/web",
        "--title=Export to CSV",
        "--body=It would help to export the list.",
        "--label=enhancement",
        "--label=good first issue",
    ]
    assert ran_for("comment_on_pull_request", number=12, body="Looks good.") == [
        "pr",
        "comment",
        "--repo=acme/web",
        "--body=Looks good.",
        "--",
        "12",
    ]
    assert ran_for("review_pull_request", number=12, event="approve") == [
        "pr",
        "review",
        "--repo=acme/web",
        "--approve",
        "--",
        "12",
    ]
    assert ran_for(
        "create_pull_request", head="fix-login", title="Fix login", body="Fixes #7."
    ) == [
        "pr",
        "create",
        "--repo=acme/web",
        "--head=fix-login",
        "--title=Fix login",
        "--body=Fixes #7.",
    ]
    assert ran_for("close_issue", number=7, reason="not planned") == [
        "issue",
        "close",
        "--repo=acme/web",
        "--reason=not planned",
        "--",
        "7",
    ]
    assert ran_for("mark_as_draft", number=12) == [
        "pr",
        "ready",
        "--undo",
        "--repo=acme/web",
        "--",
        "12",
    ]
    assert ran_for("read_run_log", run_id=99, which="log-failed")[-3:] == [
        "--log-failed",
        "--",
        "99",
    ]


def test_text_that_looks_like_a_flag_stays_text(gh: Path) -> None:
    github_gh.call(
        github_commands.BY_TOOL["comment_on_issue"],
        {"repo": "acme/web", "number": 3, "body": "--delete-last --yes"},
    )
    assert ran(gh)[-1]["args"] == [
        "issue",
        "comment",
        "--repo=acme/web",
        "--body=--delete-last --yes",
        "--",
        "3",
    ]


@pytest.mark.parametrize(
    ("tool", "values", "says"),
    [
        ("create_label", {"name": "--force"}, "doesn't start with -"),
        ("edit_issue", {"number": 3, "add_labels": ["ok", "bad\nline"]}, "single line"),
        ("comment_on_issue", {"number": 0, "body": "x"}, "number from 1 up"),
        ("close_issue", {"number": 3, "reason": "wontfix"}, "one of: completed"),
        ("review_pull_request", {"number": 3, "event": "merge"}, "one of: approve"),
        ("comment_on_issue", {"number": 3, "body": "x" * 30_001}, "at most 30000"),
    ],
)
def test_bad_arguments_are_refused_before_gh_runs(
    gh: Path, tool: str, values: dict[str, Any], says: str
) -> None:
    with pytest.raises(ValueError, match=says):
        github_gh.call(github_commands.BY_TOOL[tool], {"repo": "acme/web", **values})
    with pytest.raises(ValueError, match="owner/name"):
        github_gh.call(github_commands.BY_TOOL[tool], {**values, "repo": "../etc"})
    assert not gh.exists()


def test_one_label_given_as_text_is_one_label(gh: Path) -> None:
    github_gh.call(github_commands.BY_TOOL["list_issues"], {"repo": "acme/web", "label": "bug"})
    assert "--label=bug" in ran(gh)[-1]["args"]


def test_a_long_list_is_capped(gh: Path) -> None:
    github_gh.call(github_commands.BY_TOOL["list_issues"], {"repo": "acme/web", "limit": 5000})
    assert "--limit=100" in ran(gh)[-1]["args"]


def test_code_search_looks_in_the_company_by_default(
    gh: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(github_gh.ORG, "acme")
    github_gh.call(github_commands.BY_TOOL["search_code"], {"words": "def login"})
    assert ran(gh)[-1]["args"] == [
        "search",
        "code",
        "--owner=acme",
        "--json=path,repository,url,textMatches",
        "--",
        "def login",
    ]


def test_a_folder_is_listed(gh: Path) -> None:
    listed = json.loads(github_gh.list_folder("acme/web", "src", "main"))
    assert listed == [{"name": "app.py", "type": "file", "size": 14, "path": "src/app.py"}]
    assert ran(gh)[-1]["args"][-1] == "repos/acme/web/contents/src?ref=main"
    with pytest.raises(ValueError, match="folder's path"):
        github_gh.list_folder("acme/web", "../secrets")


def test_gh_runs_in_an_empty_folder_of_its_own(gh: Path, tmp_path: Path) -> None:
    place = github_gh._empty_folder()
    assert place.is_dir() and not any(place.iterdir())


def test_nothing_deletes_merges_or_touches_secrets() -> None:
    names = {command.tool for command in COMMANDS} | set(github_commands.FIRST_TOOLS)
    for word in ("delete", "merge", "transfer", "secret", "variable", "codespace", "api"):
        assert not any(word in name for name in names), word
    for command in COMMANDS:
        argv = " ".join(command.gh + command.always)
        assert "delete" not in argv and "merge" not in argv
        assert not any(arg.flag in {"--delete-branch", "--force"} for arg in command.args)


def test_tools_that_change_github_are_exactly_the_writes() -> None:
    writes = {command.tool for command in COMMANDS if command.writes}
    assert set(github_commands.WRITES) == writes
    assert local.BY_ID["github"].ask_first == github_commands.WRITES
    reads = {command.tool for command in COMMANDS if not command.writes}
    assert {"create_issue", "comment_on_pull_request", "review_pull_request"} <= writes
    assert {"list_issues", "pull_request_checks", "read_run_log"} <= reads


def test_added_every_tool_reaches_the_agents_and_writes_ask_first(
    github_client: TestClient, gh: Path
) -> None:
    use_fake(github_client)
    added = github_client.post("/api/commands/integrations.addBuiltIn", json={"id": "github"})
    assert added.is_success, added.text
    wait(
        lambda: (github_row(github_client)["connector"] or {}).get("state") in {"ok", "failed"},
        "set up",
        seconds=60,
    )
    connector = github_row(github_client)["connector"]
    assert connector["state"] == "ok", connector.get("detail")
    names = {tool["name"] for tool in connector["tools"]}
    assert names == set(github_commands.FIRST_TOOLS) | {command.tool for command in COMMANDS}

    tools = github_client.post("/api/queries/permissions.get").json()["tools"]
    prefix = f"mcp_{connector['id']}_"
    wait(
        lambda: all(
            github_client.post("/api/queries/permissions.get").json()["tools"].get(prefix + name)
            == "ask"
            for name in github_commands.WRITES
        ),
        "writes set to ask",
    )
    tools = github_client.post("/api/queries/permissions.get").json()["tools"]
    assert prefix + "list_issues" not in tools and prefix + "read_issue" not in tools

    # A write and a read, through the real server program.
    from nexusai.modules.connectors import client as mcp_client

    said, failed = mcp_client.call_tool(
        local.url_of("github"),
        None,
        "create_issue",
        {"repo": "acme/web", "title": "Export", "body": "Please.", "labels": ["enhancement"]},
        30,
        transport="local",
    )
    assert not failed and "acme/web/issue/9" in said, said
    assert ran(gh)[-1]["args"][:2] == ["issue", "create"]
    said, failed = mcp_client.call_tool(
        local.url_of("github"),
        None,
        "pull_request_checks",
        {"repo": "acme/web", "number": 4},
        30,
        transport="local",
    )
    assert not failed and json.loads(said)["command"] == ["pr", "checks"]
    # A bad argument is the tool's own error, in words.
    said, failed = mcp_client.call_tool(
        local.url_of("github"),
        None,
        "review_pull_request",
        {"repo": "acme/web", "number": 4, "event": "merge"},
        30,
        transport="local",
    )
    assert failed and "one of: approve" in said


def test_after_an_update_new_writes_on_an_added_github_ask_first(
    github_client: TestClient, gh: Path
) -> None:
    """Someone added GitHub when it only read; the update brings write tools. Once they approve the
    changed tools, the new writes start as Ask, as for a new connection."""
    from nexusai.modules.agent import module as agent_module
    from nexusai.modules.agent import policy

    use_fake(github_client)
    github_client.post("/api/commands/integrations.addBuiltIn", json={"id": "github"})
    wait(lambda: (github_row(github_client)["connector"] or {}).get("state") == "ok", "set up", 60)
    connector = github_row(github_client)["connector"]
    db = agent_module.current().ctx.bus.db
    everything = db.fetch_all("SELECT tools FROM connectors WHERE id = ?", (connector["id"],))[0][
        "tools"
    ]
    only_reads = [
        tool for tool in json.loads(everything) if tool["name"] in github_commands.FIRST_TOOLS
    ]
    with db.transaction() as tx:
        tx.execute(
            "UPDATE connectors SET tools = ?, state = 'changed', new_tools = ? WHERE id = ?",
            (json.dumps(only_reads), everything, connector["id"]),
        )
    with db.serialized():
        permissions = policy.load_permissions(db)
        policy.save_permissions(db, permissions.model_copy(update={"tools": {}}))

    approved = github_client.post("/api/commands/connectors.approve", json={"id": connector["id"]})
    assert approved.is_success, approved.text
    prefix = f"mcp_{connector['id']}_"
    wait(
        lambda: (
            github_client.post("/api/queries/permissions.get")
            .json()["tools"]
            .get(prefix + "create_pull_request")
            == "ask"
        ),
        "new writes set to ask",
    )
    tools = github_client.post("/api/queries/permissions.get").json()["tools"]
    assert all(tools.get(prefix + name) == "ask" for name in github_commands.WRITES)
    assert prefix + "read_diff" not in tools
