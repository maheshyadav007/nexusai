# ruff: noqa: F811
"""GitHub's page asks gh before anything is called connected, and signs in from the app
(2026-12-03). A fake gh stands in for the real one, acting out the device-code sign-in."""

import os
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from nexusai.modules.connectors import github_account, github_gh
from test_agent_work import Script, app_config, client, fake, script, wait  # noqa: F401
from test_github_integration import company, gh, github_client, github_row, ran  # noqa: F401


def use_fake(client: TestClient) -> None:
    """Names the fake gh in the integration's field, as a person with gh somewhere unusual would."""
    response = client.post(
        "/api/commands/integrations.setFields",
        json={"id": "github", "values": {"gh_path": os.environ[github_gh.GH]}},
    )
    assert response.is_success, response.text


def account(client: TestClient) -> dict[str, Any]:
    response = client.post("/api/queries/integrations.githubAccount")
    assert response.is_success, response.text
    return dict(response.json())


@pytest.fixture(autouse=True)
def no_sign_in_left() -> Any:
    yield
    github_account.sign_ins.close()


def test_gh_is_asked_who_is_signed_in_to_the_server_in_use(gh: Path) -> None:
    found = github_account.check("github.example.com", os.environ[github_gh.GH])
    assert found == github_account.Account("signed_in", login="mahesh")
    asked = ran(gh)[-1]
    assert asked["args"] == [
        "auth",
        "status",
        "--hostname",
        "github.example.com",
        "--json",
        "hosts",
    ]
    assert asked["env"]["GH_PROMPT_DISABLED"] == "1"


def test_signed_out_and_missing_gh_are_told_apart(
    gh: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (gh.parent / "signed-out").touch()
    found = github_account.check("github.example.com", os.environ[github_gh.GH])
    assert found.state == "signed_out" and "github.example.com" in found.detail

    monkeypatch.setenv("PATH", str(tmp_path / "nothing"))
    monkeypatch.setattr(github_gh, "INSTALLED", {})
    missing = github_account.check("github.example.com", "")
    assert missing.state == "no_gh" and "isn't installed" in missing.detail


def test_the_page_says_which_server_and_who_is_signed_in(
    github_client: TestClient, gh: Path
) -> None:
    use_fake(github_client)
    seen = account(github_client)
    assert seen["state"] == "signed_in" and seen["login"] == "mahesh"
    assert seen["host"] == "github.example.com"
    assert seen["host_set"] and seen["host_from_company"]
    assert seen["sign_in_command"] == "gh auth login --hostname github.example.com --web"
    assert seen["sign_in"]["state"] == "idle"


def test_with_no_server_set_it_says_github_com(
    github_client: TestClient, gh: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_fake(github_client)
    # The person's own value for the server wins over the company's; github.com is stored empty.
    github_client.post(
        "/api/commands/integrations.setFields",
        json={"id": "github", "values": {"host": "github.com"}},
    )
    monkeypatch.setattr(
        "nexusai.modules.connectors.module._company_value", lambda ctx, integration, name: ""
    )
    seen = account(github_client)
    assert seen["host"] == "github.com" and not seen["host_set"]


def test_connect_is_refused_until_gh_is_signed_in(github_client: TestClient, gh: Path) -> None:
    use_fake(github_client)
    (gh.parent / "signed-out").touch()
    refused = github_client.post("/api/commands/integrations.addBuiltIn", json={"id": "github"})
    assert refused.status_code == 422
    assert "github.example.com" in refused.text
    assert github_row(github_client)["connector"] is None


def test_signing_in_shows_the_code_and_ends_signed_in(github_client: TestClient, gh: Path) -> None:
    use_fake(github_client)
    (gh.parent / "signed-out").touch()
    assert account(github_client)["state"] == "signed_out"

    started = github_client.post("/api/commands/integrations.githubSignIn.start", json={})
    assert started.is_success, started.text
    sign_in = started.json()["sign_in"]
    assert sign_in == {
        "state": "waiting",
        "user_code": "ABCD-1234",
        "verification_url": "https://github.example.com/login/device",
        "error": None,
    }
    login = next(call for call in ran(gh) if call["args"][:2] == ["auth", "login"])
    # No --git-protocol: the person's git settings are left alone.
    assert login["args"] == [
        "auth",
        "login",
        "--hostname",
        "github.example.com",
        "--web",
        "--skip-ssh-key",
    ]
    # Asked again while waiting, the same sign-in goes on.
    again = github_client.post("/api/commands/integrations.githubSignIn.start", json={})
    assert again.json()["sign_in"]["user_code"] == "ABCD-1234"
    assert sum(call["args"][:2] == ["auth", "login"] for call in ran(gh)) == 1

    # The person finishes in the browser.
    (gh.parent / "approved").touch()
    wait(lambda: account(github_client)["state"] == "signed_in", "signed in", seconds=20)
    assert account(github_client)["sign_in"]["state"] == "idle"
    connected = github_client.post("/api/commands/integrations.addBuiltIn", json={"id": "github"})
    assert connected.is_success, connected.text


def test_a_refused_sign_in_says_so(github_client: TestClient, gh: Path) -> None:
    use_fake(github_client)
    (gh.parent / "signed-out").touch()
    github_client.post("/api/commands/integrations.githubSignIn.start", json={})
    (gh.parent / "refused").touch()
    wait(lambda: account(github_client)["sign_in"]["state"] == "failed", "failed", seconds=20)
    seen = account(github_client)
    assert "access_denied" in seen["sign_in"]["error"] and seen["state"] == "signed_out"


def test_a_sign_in_can_be_cancelled(github_client: TestClient, gh: Path) -> None:
    use_fake(github_client)
    (gh.parent / "signed-out").touch()
    github_client.post("/api/commands/integrations.githubSignIn.start", json={})
    cancelled = github_client.post("/api/commands/integrations.githubSignIn.cancel", json={})
    assert cancelled.json()["sign_in"] == {
        "state": "idle",
        "user_code": None,
        "verification_url": None,
        "error": None,
    }
    # gh was stopped: finishing in the browser now changes nothing.
    (gh.parent / "approved").touch()
    assert account(github_client)["state"] == "signed_out"
