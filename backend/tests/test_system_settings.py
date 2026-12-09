"""A company install: servers set once in .env, POP3 mail, plain SMTP and a plain http model."""

import json
import os
import poplib
import sys
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from fake_mail import PASSWORD, USER, FakeMail, make_mail, start_fake_mail
from fake_pop3 import FakePop3, start_fake_pop3
from nexusai.api.app import create_app
from nexusai.kernel.config import Config, SystemMail, SystemModel, load_config
from nexusai.modules.mail import rules, store, sync
from nexusai.modules.mail.parse import parse_message
from nexusai.modules.mail.pop3 import Pop3Session
from test_mail_sync import status, threads, wait


@pytest.fixture
def pop3() -> Iterator[FakePop3]:
    server = start_fake_pop3()
    yield server
    server.stop()


@pytest.fixture
def smtp() -> Iterator[FakeMail]:
    server = start_fake_mail()
    yield server
    server.stop()


def with_servers(config: Config, pop3: FakePop3, smtp: FakeMail) -> Config:
    mail = replace(
        config.mail, connect_timeout_seconds=3, reconnect_min_seconds=0.1, check_every_seconds=1
    )
    system = SystemMail(
        label="Company mail",
        protocol="pop3",
        host="127.0.0.1",
        port=pop3.port,
        secure=False,
        verify_cert=True,
        smtp_host="127.0.0.1",
        smtp_port=smtp.smtp_port,
        smtp_secure=False,
        domain="corp.example",
    )
    return replace(config, mail=mail, system_mail=system)


@pytest.fixture
def client(config: Config, pop3: FakePop3, smtp: FakeMail) -> Iterator[TestClient]:
    app = create_app(with_servers(config, pop3, smtp))
    with TestClient(app, base_url="http://127.0.0.1:4100") as test:
        yield test


def login_only_profile() -> dict[str, Any]:
    """What the form sends: the servers in it don't matter, since the system settings win."""
    placeholder = {"host": "ignored.example", "port": 1, "secure": False}
    return {
        "label": "Company mail",
        "system": True,
        "imap": placeholder,
        "smtp": placeholder,
        "auth": {"type": "password", "user": USER},
    }


def connect(client: TestClient) -> None:
    saved = client.post(
        "/api/commands/mail.accounts.save",
        json={"name": "work", "profile": login_only_profile(), "password": PASSWORD},
    )
    assert saved.status_code == 200, saved.text
    wait(lambda: status(client)["state"] == "live", "sync to go live")


def subjects(client: TestClient, **body: Any) -> set[str]:
    return {row["subject"] for row in threads(client, **body)}


def test_env_file_sets_the_system_servers(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    env = tmp_path / "company.env"
    env.write_text(
        "# Company servers\n"
        "NEXUSAI_MODEL_URL=http://10.1.2.3:8000/v1/\n"
        'NEXUSAI_MODEL_API_KEY="secret-key"\n'
        "NEXUSAI_MODEL_NAMES=fast, slow\n"
        "NEXUSAI_MAIL_HOST=10.1.2.4\n"
        "NEXUSAI_MAIL_DOMAIN=corp.example\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("NEXUSAI_ENV_FILE", str(env))
    loaded = load_config(tmp_path)
    assert loaded.system_model is not None and loaded.system_mail is not None
    assert loaded.system_model.base_url == "http://10.1.2.3:8000/v1"
    assert loaded.system_model.names == ("fast", "slow")
    assert "secret-key" not in repr(loaded)
    mail = loaded.system_mail
    assert (mail.protocol, mail.port, mail.secure) == ("pop3", 995, True)
    assert (mail.smtp_host, mail.smtp_port, mail.smtp_secure) == ("10.1.2.4", 25, False)
    # Something really set wins over the file, and the key stays out of what commands inherit.
    monkeypatch.setenv("NEXUSAI_MAIL_PORT", "1995")
    again = load_config(tmp_path).system_mail
    assert again is not None and again.port == 1995
    assert "NEXUSAI_MODEL_API_KEY" not in os.environ


def test_without_settings_nothing_changes(config: Config) -> None:
    assert config.system_mail is None and config.system_model is None
    with TestClient(create_app(config), base_url="http://127.0.0.1:4100") as test:
        presets = test.post("/api/queries/mail.presets", json={}).json()["presets"]
        model = test.post("/api/queries/models.status", json={}).json()
    assert [row["domain"] for row in presets] == ["gmail.com"]
    assert presets[0]["protocol"] == "imap" and not presets[0]["system"]
    assert not model["managed"] and not model["connected"]


def test_system_server_is_offered_beside_gmail(client: TestClient) -> None:
    presets = client.post("/api/queries/mail.presets", json={}).json()["presets"]
    by_domain = {row["domain"]: row for row in presets}
    assert by_domain["gmail.com"]["protocol"] == "imap"
    assert by_domain["*"]["system"] and by_domain["*"]["protocol"] == "pop3"
    assert by_domain["*"]["address_domain"] == "corp.example"


def test_connection_test_counts_the_pop3_mailbox(client: TestClient, pop3: FakePop3) -> None:
    pop3.state.deliver(make_mail("First"))
    pop3.state.deliver(make_mail("Second"))
    result = client.post(
        "/api/commands/mail.accounts.test",
        json={"profile": login_only_profile(), "password": PASSWORD},
    ).json()
    assert result["ok"], result
    assert result["total"] == 2
    assert [row["role"] for row in result["counts"]] == ["inbox"]
    # A test only looks. It must not download anything.
    assert pop3.state.retrieved == []


def test_wrong_pop3_password_says_so(client: TestClient) -> None:
    result = client.post(
        "/api/commands/mail.accounts.test",
        json={"profile": login_only_profile(), "password": "wrong"},
    ).json()
    incoming = next(row for row in result["results"] if row["service"] == "imap")
    assert not incoming["ok"]
    assert "refused" in incoming["message"]


def test_mail_arrives_and_new_mail_needs_a_new_connection(
    client: TestClient, pop3: FakePop3
) -> None:
    pop3.state.deliver(make_mail("Old report"))
    connect(client)
    wait(lambda: "Old report" in subjects(client), "history")
    seen = pop3.state.connections
    pop3.state.deliver(make_mail("Fresh news"))
    wait(lambda: "Fresh news" in subjects(client), "new mail")
    assert pop3.state.connections > seen
    assert pop3.state.retrieved.count("id-0001") == 1


def test_pop3_long_line_skips_only_that_mail(
    client: TestClient, pop3: FakePop3, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(poplib, "_MAXLINE", 4096)
    pop3.state.deliver(make_mail("Before"))
    bad = pop3.state.deliver(b"Subject: Broken\r\n\r\n" + b"x" * 8192 + b"\r\n")
    pop3.state.deliver(make_mail("After"))
    connect(client)
    wait(lambda: {"Before", "After"} <= subjects(client), "healthy messages around long line")
    assert "Broken" not in subjects(client)
    pop3.state.deliver(make_mail("Next batch"))
    wait(lambda: "Next batch" in subjects(client), "sync continues after skipped message")
    assert pop3.state.retrieved.count(bad) == 1
    assert not pop3.state.deleted


def test_read_marks_stay_here_and_mail_the_server_dropped_stays_too(
    client: TestClient, pop3: FakePop3
) -> None:
    name = pop3.state.deliver(make_mail("Keep me"))
    connect(client)
    thread = wait(lambda: next((t for t in threads(client) if t["subject"] == "Keep me"), None))
    done = client.post("/api/commands/thread.setRead", json={"id": thread["id"], "read": True})
    assert done.status_code == 200
    pop3.state.drop(name)
    seen = pop3.state.connections
    wait(lambda: pop3.state.connections > seen + 1, "another couple of checks")
    row = next(t for t in threads(client) if t["subject"] == "Keep me")
    assert row["unread_count"] == 0


def test_restart_downloads_nothing_again(config: Config, pop3: FakePop3, smtp: FakeMail) -> None:
    pop3.state.deliver(make_mail("Only once"))
    made = with_servers(config, pop3, smtp)
    with TestClient(create_app(made), base_url="http://127.0.0.1:4100") as test:
        connect(test)
        wait(lambda: "Only once" in subjects(test))
    pop3.state.deliver(make_mail("After restart"))
    with TestClient(create_app(made), base_url="http://127.0.0.1:4100") as test:
        wait(lambda: "After restart" in subjects(test))
        assert "Only once" in subjects(test)
    assert pop3.state.retrieved.count("id-0001") == 1


def test_long_lines_and_one_refused_mail_dont_stop_the_rest(
    client: TestClient, pop3: FakePop3
) -> None:
    pop3.state.deliver(make_mail("Long line", body="x" * 5000))
    bad = pop3.state.deliver(make_mail("Refused"))
    pop3.state.refuse.add(bad)
    pop3.state.deliver(make_mail("After it"))
    connect(client)
    wait(lambda: {"Long line", "After it"} <= subjects(client), "the other mail")


def test_a_locked_mailbox_retries_instead_of_blaming_the_password(
    client: TestClient, pop3: FakePop3
) -> None:
    pop3.state.busy = True
    saved = client.post(
        "/api/commands/mail.accounts.save",
        json={"name": "work", "profile": login_only_profile(), "password": PASSWORD},
    )
    assert saved.status_code == 200
    wait(lambda: status(client)["state"] == "offline", "it to wait")
    pop3.state.busy = False
    wait(lambda: status(client)["state"] == "live", "it to carry on")


def _send(client: TestClient, subject: str, **extra: Any) -> None:
    draft = {
        "to": [{"name": "Priya", "address": "priya@corp.example"}],
        "cc": [],
        "bcc": [],
        "subject": subject,
        "body": "Hello",
        **extra,
    }
    sent = client.post("/api/commands/mail.send", json={"draft": draft})
    assert sent.status_code == 200, sent.text


def test_sent_mail_goes_by_plain_smtp_and_is_kept_here(
    client: TestClient, pop3: FakePop3, smtp: FakeMail
) -> None:
    connect(client)
    _send(client, "Status update")
    assert len(smtp.sent) == 1
    wait(lambda: "Status update" in subjects(client, folder="sent"), "the sent copy")


def failed_handlers(client: TestClient) -> list[dict[str, Any]]:
    log = client.post("/api/events/log", json={"since": 0}).json()
    return list(log["failed"])


def sent_events(client: TestClient) -> list[dict[str, Any]]:
    log = client.post("/api/events/log", json={"since": 0}).json()
    return [event["payload"] for event in log["events"] if event["type"] == "mail.sent"]


def test_a_reply_sent_here_waits_on_them_with_nothing_failing(
    client: TestClient, pop3: FakePop3, smtp: FakeMail
) -> None:
    """Regression: POP3 announced a send without its message, and handling it failed every time."""
    pop3.state.deliver(make_mail("Budget question", message_id="<budget@corp.example>"))
    connect(client)
    asked = wait(
        lambda: next((t for t in threads(client) if t["subject"] == "Budget question"), None)
    )
    _send(client, "Re: Budget question", thread_id=asked["id"])
    wait(
        lambda: (
            next(t for t in threads(client, folder="all") if t["id"] == asked["id"])["status"]
            == "waiting_on_others"
        ),
        "it to wait on them",
    )
    # A new email has no conversation until its copy is kept.
    _send(client, "Kickoff")
    wait(lambda: len(sent_events(client)) == 2, "both sends announced")
    assert all(event["message_id"] and event["thread_id"] for event in sent_events(client))
    assert failed_handlers(client) == []


def morning(config: Config, pop3: FakePop3, smtp: FakeMail) -> TestClient:
    """The app starting again next day with the password saved the day before."""
    return TestClient(
        create_app(with_servers(config, pop3, smtp)), base_url="http://127.0.0.1:4100"
    )


def test_a_saved_password_refused_one_morning_is_tried_again_without_asking(
    config: Config, pop3: FakePop3, smtp: FakeMail, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Regression: the company server refused a sign-in once, and mail asked for the password
    every morning, though the password was right."""
    monkeypatch.setattr(sync, "SIGN_IN_RETRY_SECONDS", 0.3)
    with morning(config, pop3, smtp) as client:
        connect(client)
    pop3.server.login = (USER, "not today")  # type: ignore[attr-defined]
    with morning(config, pop3, smtp) as client:
        wait(lambda: "Trying again" in (status(client)["message"] or ""), "a retry")
        assert status(client)["state"] != "failed"
        pop3.server.login = (USER, PASSWORD)  # type: ignore[attr-defined]
        wait(lambda: status(client)["state"] == "live", "it to sign in by itself")


def test_a_password_refused_every_time_is_asked_for_after_a_few_tries(
    config: Config, pop3: FakePop3, smtp: FakeMail, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sync, "SIGN_IN_RETRY_SECONDS", 0.05)
    with morning(config, pop3, smtp) as client:
        connect(client)
    pop3.server.login = (USER, "changed elsewhere")  # type: ignore[attr-defined]
    with morning(config, pop3, smtp) as client:
        wait(lambda: status(client)["state"] == "failed", "it to ask for the password")
        # What the server said is kept, so the next problem like this can be read from Status.
        assert "[AUTH] bad login" in status(client)["message"]
        tries = pop3.state.connections
        time.sleep(0.5)
        assert pop3.state.connections == tries


def test_a_relay_that_wants_no_sign_in_still_sends(
    client: TestClient, pop3: FakePop3, smtp: FakeMail
) -> None:
    smtp.servers[1].offers_auth = False  # type: ignore[attr-defined]
    connect(client)
    _send(client, "Through the relay")
    assert len(smtp.sent) == 1


def test_mail_to_yourself_is_one_email(client: TestClient, pop3: FakePop3, smtp: FakeMail) -> None:
    connect(client)
    _send(client, "Note to self")
    assert len(smtp.sent) == 1
    raw = smtp.sent[0]["raw"].replace(b"\r\n..", b"\r\n.")
    pop3.state.deliver(raw)
    wait(lambda: pop3.state.retrieved, "it to come back")
    wait(lambda: "Note to self" in subjects(client), "it in the inbox")
    assert sum(t["subject"] == "Note to self" for t in threads(client, folder="all")) == 1


def test_delete_stays_on_the_server_unless_allowed(client: TestClient, pop3: FakePop3) -> None:
    pop3.state.deliver(make_mail("Stay on server"))
    connect(client)
    thread = wait(
        lambda: next((t for t in threads(client) if t["subject"] == "Stay on server"), None)
    )
    moved = client.post("/api/commands/thread.move", json={"id": thread["id"], "to": "trash"})
    assert moved.status_code == 200
    seen = pop3.state.connections
    wait(lambda: pop3.state.connections > seen, "another check")
    assert pop3.state.deleted == []
    assert "Stay on server" not in subjects(client)
    assert "Stay on server" in subjects(client, folder="trash")


def test_pst_folders_survive_a_pop3_mailbox(client: TestClient, pop3: FakePop3) -> None:
    """POP3 has one mailbox, but mail brought in from a PST keeps the folders it came with."""
    connect(client)
    raw = make_mail("From the archive")
    database = client.app.state.bus.db  # type: ignore[attr-defined]
    with database.transaction() as tx:
        stored = store.store_message(
            tx,
            account="work",
            folder="pst:1:Projects/2024",
            role="other",
            uid=1,
            raw=raw,
            read=True,
            flagged=False,
            parsed=parse_message(raw),
            decision=rules.Decision(True, "No rule matched"),
            config=load_config().mail,
        )
    assert stored is not None
    seen = pop3.state.connections
    wait(lambda: pop3.state.connections > seen + 1, "more checks")
    places = database.fetch_all(
        "SELECT folder FROM message_locations WHERE message = ?", (stored.message,)
    )
    assert [row["folder"] for row in places] == ["pst:1:Projects/2024"]


class _ModelServer(BaseHTTPRequestHandler):
    seen_keys: list[str] = []
    prompts: list[Any] = []

    def _answer(self, body: dict[str, Any]) -> None:
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        self.seen_keys.append(self.headers.get("authorization", ""))
        self._answer({"data": [{"id": "model-b"}, {"id": "model-a"}]})

    def do_POST(self) -> None:
        self.seen_keys.append(self.headers.get("authorization", ""))
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        self.prompts.append(body)
        self._answer({"choices": [{"message": {"content": f"hello from {body['model']}"}}]})

    def log_message(self, *_: Any) -> None:
        pass


@pytest.fixture
def model_url() -> Iterator[str]:
    _ModelServer.seen_keys, _ModelServer.prompts = [], []
    server = ThreadingHTTPServer(("127.0.0.1", 0), _ModelServer)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}/v1"
    server.shutdown()
    server.server_close()


def model_client(config: Config, url: str, names: tuple[str, ...] = ()) -> Callable[[], TestClient]:
    system = SystemModel(url, "company-key", names, True)
    return lambda: TestClient(
        create_app(replace(config, system_model=system)), base_url="http://127.0.0.1:4100"
    )


def test_model_from_system_settings_only_shows_names(config: Config, model_url: str) -> None:
    with model_client(config, model_url)() as test:
        status_now = test.post("/api/queries/models.status", json={})
        assert status_now.json()["managed"] and status_now.json()["connected"]
        names = test.post("/api/queries/models.list", json={}).json()["models"]
        assert [row["id"] for row in names] == ["model-a", "model-b"]
        assert test.post("/api/commands/models.select", json={"model": "nope"}).status_code == 422
        chosen = test.post("/api/commands/models.select", json={"model": "model-b"}).json()
        assert chosen["selected_model"] == "model-b"
        reply = test.post("/api/commands/models.test", json={"prompt": "hi"}).json()
        assert reply["text"] == "hello from model-b"
        for query in ("models.status", "models.provider", "models.list"):
            answer = test.post(f"/api/queries/{query}", json={}).text
            assert "company-key" not in answer and model_url not in answer
    assert set(_ModelServer.seen_keys) == {"Bearer company-key"}


def test_a_company_server_is_one_row_and_the_others_still_show(
    config: Config, model_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Bug 2026-12-07: with the company's server set, Claude and Gemini were hidden and nothing
    else could be the default."""
    from nexusai.modules.agent.module import current
    from nexusai.modules.agent.providers import active_provider

    here = Path(__file__).parent
    monkeypatch.setenv("NEXUSAI_CLAUDE_CLI", f"{sys.executable} {here / 'fake_claude.py'}")
    monkeypatch.setenv("NEXUSAI_GEMINI_CLI", f"{sys.executable} {here / 'fake_gemini.py'}")
    with model_client(config, model_url, ("fast", "slow"))() as test:
        listed = test.post("/api/queries/models.providers", json={}).json()
        rows = {row["id"]: row for row in listed["providers"]}
        assert list(rows) == ["chatgpt", "claude-cli", "gemini-cli", "litellm"]
        assert listed["managed"] and listed["default_model"] == "litellm/fast"
        assert rows["litellm"]["state"] == "ready" and rows["litellm"]["detail"] is None
        assert [m["id"] for m in rows["litellm"]["models"]] == ["litellm/fast", "litellm/slow"]
        assert model_url not in json.dumps(listed)

        body = {"provider": "claude-cli", "model": "opus"}
        saved = test.post("/api/commands/models.default.save", json=body).json()
        assert saved["default_model"] == "claude-cli/opus"
        assert active_provider(current().ctx)[1] == "claude-cli/opus"

        body = {"provider": "litellm", "model": "slow"}
        saved = test.post("/api/commands/models.default.save", json=body).json()
        assert saved["default_model"] == "litellm/slow"
        assert active_provider(current().ctx)[1] == "slow"
        body["model"] = "nope"
        assert test.post("/api/commands/models.default.save", json=body).status_code == 422


def test_the_chat_picker_lists_the_default_providers_models_and_each_goes_to_its_own(
    config: Config, model_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Bug 2026-12-07: with Gemini made the default over the company server, the chat's list still
    showed the company's models, and a plain name picked there went to Gemini."""
    from nexusai.modules.agent import gateway
    from nexusai.modules.agent.module import current

    here = Path(__file__).parent
    monkeypatch.setenv("NEXUSAI_GEMINI_CLI", f"{sys.executable} {here / 'fake_gemini.py'}")
    with model_client(config, model_url, ("fast", "slow"))() as test:
        body = {"provider": "gemini-cli", "model": "gemini-3.1-pro-preview"}
        listed = test.post("/api/commands/models.default.save", json=body).json()
        rows = {row["id"]: row for row in listed["providers"]}
        assert listed["default_provider"] == "gemini-cli"
        assert listed["default_model"] == "gemini-cli/gemini-3.1-pro-preview"
        assert "gemini-cli/gemini-3.1-pro-preview" in [
            m["id"] for m in rows["gemini-cli"]["models"]
        ]
        ctx = current().ctx
        provider, name = gateway.route(ctx, "litellm/slow")
        assert provider.name != "gemini-cli" and name == "slow"
        provider, name = gateway.route(ctx, "gemini-cli/gemini-2.5-flash")
        assert provider.name == "gemini-cli"


def test_listed_model_names_need_no_server_and_the_first_is_the_default(
    config: Config, model_url: str
) -> None:
    with model_client(config, "http://127.0.0.1:9/v1", ("fast", "slow"))() as test:
        assert test.post("/api/queries/models.status", json={}).json()["selected_model"] == "fast"
        names = test.post("/api/queries/models.list", json={}).json()["models"]
        assert [row["id"] for row in names] == ["fast", "slow"]


def test_hand_entered_model_server_can_be_plain_http(config: Config, model_url: str) -> None:
    with TestClient(create_app(config), base_url="http://127.0.0.1:4100") as test:
        body = {"provider": "litellm", "base_url": "http://10.1.2.3:8000/v1", "model": "m"}
        assert test.post("/api/commands/models.provider.save", json=body).status_code == 200
        body["base_url"] = "https://llm.example/v1"
        assert test.post("/api/commands/models.provider.save", json=body).status_code == 200
        body["base_url"] = "ftp://llm.example/v1"
        assert test.post("/api/commands/models.provider.save", json=body).status_code == 422


@pytest.mark.parametrize(("size", "requests"), [(10, [10, 10, 10, 5]), (100, [35])])
def test_download_progress_moves_during_a_batch(
    config: Config,
    pop3: FakePop3,
    smtp: FakeMail,
    monkeypatch: pytest.MonkeyPatch,
    size: int,
    requests: list[int],
) -> None:
    """Mail comes down fetch_batch at a time, one request each, and the total is known first."""
    for number in range(35):
        pop3.state.deliver(make_mail(f"Mail {number}"))
    seen: list[tuple[int, int]] = []
    real = Pop3Session.fetch
    settings = with_servers(config, pop3, smtp)
    app = create_app(replace(settings, mail=replace(settings.mail, fetch_batch=size)))
    with TestClient(app, base_url="http://127.0.0.1:4100") as client:

        def noting(session: Pop3Session, uids: list[int]) -> Any:
            found = real(session, uids)
            seen.append((len(uids), status(client)["total"]))
            return found

        monkeypatch.setattr(Pop3Session, "fetch", noting)
        connect(client)
        wait(lambda: len(threads(client)) == 35, "all the mail")
    assert [count for count, _ in seen[: len(requests)]] == requests
    assert {total for _, total in seen[: len(requests)]} == {35}
