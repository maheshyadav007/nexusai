# ruff: noqa: F811
"""GitHub through the person's own gh (TODO item 30, 2026-12-02): a built-in integration whose
server runs only a fixed list of gh reading commands. A fake gh stands in for the real one."""

import json
import os
import stat
import sys
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from nexusai.kernel.config import Config, SystemGitHub, load_config
from nexusai.modules.connectors import github_gh, local
from test_agent_work import (  # noqa: F401
    Script,
    app_config,
    client,
    fake,
    script,
    wait,
)

FAKE = Path(__file__).with_name("fake_gh.py")


@pytest.fixture
def gh(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The fake gh as a program of its own, named in the settings like a real path would be."""
    program = tmp_path / ("gh.cmd" if os.name == "nt" else "gh")
    log = tmp_path / "gh.log"
    # The log's place is in the launcher: the integration passes gh only a few of its settings.
    if os.name == "nt":
        program.write_text(f'@set FAKE_GH_LOG={log}\n@"{sys.executable}" "{FAKE}" %*\n')
    else:
        program.write_text(
            f'#!/bin/sh\nFAKE_GH_LOG="{log}" exec "{sys.executable}" "{FAKE}" "$@"\n'
        )
        program.chmod(program.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv(github_gh.GH, str(program))
    monkeypatch.delenv("GH_HOST", raising=False)
    monkeypatch.delenv(github_gh.ORG, raising=False)
    return log


def ran(log: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in log.read_text().splitlines()]


def test_it_runs_gh_with_no_prompts_against_the_chosen_server(
    gh: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GH_HOST", "github.example.com")
    monkeypatch.setenv(github_gh.ORG, "acme")
    assert "acme/web" in github_gh.list_repos()
    call = ran(gh)[-1]
    assert call["args"][:3] == ["repo", "list", "acme"]
    assert call["env"]["GH_HOST"] == "github.example.com"
    # Nothing ever waits for a person at a terminal.
    assert call["env"]["GH_PROMPT_DISABLED"] == "1"


def test_search_words_are_only_words(gh: Path) -> None:
    github_gh.search("--repo evil/x login", repo="acme/web")
    args = ran(gh)[-1]["args"]
    assert args[-2:] == ["--", "--repo evil/x login"]
    assert args[args.index("--repo") + 1] == "acme/web"


@pytest.mark.parametrize("repo", ["acme/web; rm -rf /", "../etc", "a/b/c", "-R/x"])
def test_a_repository_must_look_like_owner_and_name(gh: Path, repo: str) -> None:
    with pytest.raises(ValueError, match="owner/name"):
        github_gh.view_issue(repo, 1)
    assert not gh.exists()


def test_a_bare_repository_name_takes_the_organisation(
    gh: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(github_gh.ORG, "acme")
    github_gh.view_pr("web", 12)
    assert ran(gh)[-1]["args"][:5] == ["pr", "view", "12", "--repo", "acme/web"]


def test_a_file_is_read_inside_the_repository_only(
    gh: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GH_HOST", "github.example.com")
    assert github_gh.read_file("acme/web", "/src/app.py", "main") == "print('hello')\n"
    args = ran(gh)[-1]["args"]
    assert args[:3] == ["api", "--hostname", "github.example.com"]
    assert args[-1] == "repos/acme/web/contents/src/app.py?ref=main"
    for path in ("../secrets", "a/../../b", "x?y=1"):
        with pytest.raises(ValueError):
            github_gh.read_file("acme/web", path)
    with pytest.raises(ValueError):
        github_gh.read_file("acme/web", "a.py", "main;rm")


def test_a_long_diff_comes_in_parts(gh: Path) -> None:
    first = github_gh.pr_diff("acme/web", 5)
    assert "Next: offset 20000" in first and len(first) < github_gh.PART_CHARS + 200
    rest = github_gh.pr_diff("acme/web", 5, offset=20_000)
    assert rest.startswith(" line") or "line" in rest[:20]


def test_signed_out_says_how_to_sign_in(gh: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_GH_STATE", "signed-out")
    monkeypatch.setenv("GH_HOST", "github.example.com")
    with pytest.raises(
        github_gh.GhProblem, match=r"gh auth login --hostname github.example.com --web"
    ):
        github_gh.list_items("acme/web")


def test_not_installed_says_how_to_install(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv(github_gh.GH, raising=False)
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setattr(github_gh, "INSTALLED", {})
    with pytest.raises(github_gh.GhProblem, match="isn't installed"):
        github_gh.signed_in()


def test_the_company_env_names_the_server(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    env = tmp_path / ".env"
    env.write_text(
        "NEXUSAI_GITHUB_HOST=https://github.example.com/\nNEXUSAI_GITHUB_ORG=acme\n", "utf-8"
    )
    monkeypatch.setenv("NEXUSAI_ENV_FILE", str(env))
    assert load_config().system_github == SystemGitHub("github.example.com", "acme", "")


@pytest.fixture
def company(app_config: Config) -> Config:
    return replace(app_config, system_github=SystemGitHub("github.example.com", "acme", ""))


@pytest.fixture
def github_client(company: Config, script: Script) -> Iterator[TestClient]:
    from nexusai.api.app import create_app

    with TestClient(create_app(company), base_url="http://127.0.0.1:4100") as test:
        yield test
    local.servers.stop_all()


def github_row(client: TestClient) -> dict[str, Any]:
    rows = client.post("/api/queries/integrations.builtIns").json()["integrations"]
    return next(row for row in rows if row["id"] == "github")


def fields_of(client: TestClient) -> dict[str, dict[str, Any]]:
    return {field["name"]: field for field in github_row(client)["fields"]}


def test_the_company_fills_the_fields_and_the_person_can_change_them(
    github_client: TestClient,
) -> None:
    fields = fields_of(github_client)
    assert fields["host"]["value"] == "github.example.com" and fields["host"]["from_company"]
    assert fields["org"]["value"] == "acme" and fields["gh_path"]["value"] == ""

    response = github_client.post(
        "/api/commands/integrations.setFields",
        json={"id": "github", "values": {"host": "https://git.other.test/x", "org": "team"}},
    )
    assert response.is_success, response.text
    fields = fields_of(github_client)
    assert fields["host"]["value"] == "git.other.test" and not fields["host"]["from_company"]
    assert fields["host"]["company"] == "github.example.com"
    assert fields["org"]["value"] == "team"

    # Emptied, a field goes back to the company's.
    github_client.post(
        "/api/commands/integrations.setFields", json={"id": "github", "values": {"host": ""}}
    )
    assert fields_of(github_client)["host"]["value"] == "github.example.com"
    bad = github_client.post(
        "/api/commands/integrations.setFields", json={"id": "github", "values": {"token": "x"}}
    )
    assert bad.status_code == 422


def test_its_program_is_given_the_fields(tmp_path: Path) -> None:
    started = local.command("github", tmp_path, {"host": "github.example.com", "org": "acme"})
    assert started.args == ["-m", "nexusai.modules.connectors.github_gh"]
    assert started.env is not None
    assert started.env["GH_HOST"] == "github.example.com"
    assert started.env["NEXUSAI_GITHUB_ORG"] == "acme"
    # github.com is gh's own default, so nothing is set for it.
    assert "GH_HOST" not in (local.command("github", tmp_path, {"host": ""}).env or {})


def test_added_its_read_only_tools_reach_the_agents_and_run_gh(
    github_client: TestClient, gh: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The real server program, talking to the fake gh named in the integration's own field.
    github_client.post(
        "/api/commands/integrations.setFields",
        json={"id": "github", "values": {"gh_path": os.environ[github_gh.GH]}},
    )
    assert github_client.post(
        "/api/commands/integrations.addBuiltIn", json={"id": "github"}
    ).is_success
    wait(
        lambda: (github_row(github_client)["connector"] or {}).get("state") in {"ok", "failed"},
        "set up",
        seconds=60,
    )
    connector = github_row(github_client)["connector"]
    assert connector["state"] == "ok", connector.get("detail")
    names = {tool["name"] for tool in connector["tools"]}
    assert names == {
        "status",
        "list_repos",
        "search",
        "list",
        "read_issue",
        "read_pull_request",
        "read_diff",
        "read_file",
    }
    # As the agents see them: one prefix, the connector's.
    assert "mcp_github_read_pull_request" in {tool["id"] for tool in connector["tools"]}
    # Nothing that writes, merges or runs anything else.
    assert not any(word in name for name in names for word in ("merge", "create", "comment", "api"))

    from nexusai.modules.connectors import client as mcp_client

    said, failed = mcp_client.call_tool(
        local.url_of("github"), None, "status", {}, 30, transport="local"
    )
    assert not failed and "Logged in to github.example.com" in said
    assert ran(gh)[-1]["env"]["GH_HOST"] == "github.example.com"
    # A bad argument comes back as the tool's own error, and gh isn't run for it.
    before = len(ran(gh))
    said, failed = mcp_client.call_tool(
        local.url_of("github"),
        None,
        "read_issue",
        {"repo": "../x", "number": 1},
        30,
        transport="local",
    )
    assert failed and "owner/name" in said and len(ran(gh)) == before
