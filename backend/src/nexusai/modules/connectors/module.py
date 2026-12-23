"""Where the agent's outside tools come from: Email, always, and any MCP server the person adds."""

import hashlib
import json
import os
import re
import threading
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import structlog
from mcp import StdioServerParameters

from nexusai.contracts.connectors import (
    AddBuiltIn,
    AddConnector,
    BuiltInIntegration,
    BuiltIns,
    CancelGitHubSignIn,
    Connector,
    ConnectorAction,
    Connectors,
    ConnectorState,
    ConnectorTest,
    ConnectorTool,
    GetBuiltIns,
    GetConnectors,
    GetGitHubAccount,
    GitHubAccount,
    IntegrationField,
    SetBuiltInFields,
    SetConnectorEnabled,
    StartGitHubSignIn,
    TestConnector,
)
from nexusai.contracts.mail import GetMailStatus, MailStatus
from nexusai.kernel.database import Migration
from nexusai.kernel.module import CommandError, Context, Module
from nexusai.kernel.secrets import secret_store
from nexusai.modules.connectors import client, github_account, github_gh, local
from nexusai.modules.connectors.client import ConnectorUnavailable
from nexusai.modules.mail import module as mail

log = structlog.get_logger()
connectors_module = Module(
    name="connectors",
    migrations=[
        Migration(
            "connectors_001",
            """
CREATE TABLE connectors (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, url TEXT NOT NULL, audience TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1,
  state TEXT NOT NULL, detail TEXT, tools TEXT NOT NULL DEFAULT '[]', tools_hash TEXT NOT NULL, new_tools TEXT, created TEXT NOT NULL);
""",
        ),
        Migration(
            "connectors_headers_001",
            # Which headers a server is sent. Their values are secrets, kept in the system's
            # secure store, never here.
            "ALTER TABLE connectors ADD COLUMN header_names TEXT NOT NULL DEFAULT '[]';",
        ),
        Migration(
            "connectors_transport_001",
            # How a server is reached, and how long its tools may take.
            "ALTER TABLE connectors ADD COLUMN transport TEXT NOT NULL DEFAULT 'http';"
            "ALTER TABLE connectors ADD COLUMN timeout_seconds INTEGER;",
        ),
        Migration(
            "connectors_stdio_001",
            # A program server: its command and arguments, and the names of its environment
            # variables. Their values are secrets, kept in the system's secure store.
            "ALTER TABLE connectors ADD COLUMN command TEXT;"
            "ALTER TABLE connectors ADD COLUMN args TEXT NOT NULL DEFAULT '[]';"
            "ALTER TABLE connectors ADD COLUMN env_names TEXT NOT NULL DEFAULT '[]';",
        ),
        Migration(
            "integration_fields_001",
            # The person's own values for a built-in integration's fields (GitHub's server and
            # organisation). Addresses and names, never a secret.
            "CREATE TABLE integration_fields ("
            " integration TEXT NOT NULL, name TEXT NOT NULL, value TEXT NOT NULL,"
            " PRIMARY KEY (integration, name));",
        ),
    ],
)
EMAIL = "email"
HEADER_NAME = re.compile(r"^[A-Za-z0-9-]{1,64}$")
# The MCP client sets these itself, and a server mustn't be told something else.
RESERVED_HEADERS = frozenset(
    {
        "host",
        "content-length",
        "content-type",
        "accept",
        "connection",
        "mcp-session-id",
        "authorization",
    }
)
MOST_HEADER_CHARS = 4000
PREFIX = "mcp_"
# The model API only takes this much of a name, in these characters.
NAME_LIMIT = 64
NOT_NAME = re.compile(r"[^a-zA-Z0-9_-]+")
DESCRIPTION_LIMIT = 1000
CHANGED_DETAIL = "Its tools have changed, so they're stopped until you check them."
LIST_SECONDS = 10.0
CALL_SECONDS = 60.0
# A built-in server's calls: a page load or a slow app can take a while.
LOCAL_CALL_SECONDS = 120
EMAIL_STATES: dict[str, tuple[ConnectorState, str]] = {
    "live": ("ok", "Up to date"),
    "off": ("off", "Not connected"),
    "failed": ("failed", "It couldn't sign in"),
    "offline": ("failed", "It can't reach the server"),
}


@dataclass(frozen=True)
class AgentTool:
    id: str
    name: str
    description: str
    parameters: dict[str, Any]
    connector: str
    connector_name: str
    url: str
    audience: str
    transport: str = "http"
    timeout_seconds: int | None = None


def _token_key(identifier: str) -> str:
    return f"connector:{identifier}"


def _slug(name: str) -> str:
    return NOT_NAME.sub("-", name.lower()).strip("-")[:30] or "server"


def _tool_id(connector: str, name: str) -> str:
    return f"{PREFIX}{connector}_{NOT_NAME.sub('_', name)}"[:NAME_LIMIT]


def _tools_from(identifier: str, listed: list[client.Listed]) -> list[dict[str, Any]]:
    return [
        {
            "id": _tool_id(identifier, tool.name),
            "name": tool.name,
            "description": tool.description[:DESCRIPTION_LIMIT],
            "parameters": tool.parameters,
        }
        for tool in listed
    ]


def _hash(tools: list[dict[str, Any]]) -> str:
    """Covers descriptions too, because the model reads them and they could carry instructions."""
    return hashlib.sha256(json.dumps(tools, sort_keys=True).encode()).hexdigest()


def _token(ctx: Context, identifier: str) -> str | None:
    return secret_store(ctx.config.secrets_test_file).get(_token_key(identifier))


def _headers_key(identifier: str) -> str:
    return f"connector-headers:{identifier}"


def _headers(ctx: Context, identifier: str) -> dict[str, str]:
    stored = secret_store(ctx.config.secrets_test_file).get(_headers_key(identifier))
    if not stored:
        return {}
    found = json.loads(stored)
    return {str(k): str(v) for k, v in found.items()} if isinstance(found, dict) else {}


def _env_key(identifier: str) -> str:
    return f"connector-env:{identifier}"


def _env(ctx: Context, identifier: str) -> dict[str, str]:
    stored = secret_store(ctx.config.secrets_test_file).get(_env_key(identifier))
    found = json.loads(stored) if stored else {}
    return {str(k): str(v) for k, v in found.items()} if isinstance(found, dict) else {}


ENV_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,127}$")


def checked_env(env: dict[str, str]) -> dict[str, str]:
    for name, value in env.items():
        if not ENV_NAME.match(name) or "\0" in value:
            raise CommandError("connector.env", f"{name!r} can't be used as a variable.", 422)
    return dict(env)


def _program(command: str, args: list[str], env: dict[str, str]) -> StdioServerParameters:
    """How a program server is started. It gets its own variables and the safe few, never
    NexusAI's own environment. `node` is the one NexusAI ships when there is one: a work computer
    may have no Node, or one too old (Glean's plugin needs 22 or newer)."""
    shipped = os.environ.get(local.NODE)
    if command == "node" and shipped and Path(shipped).exists():
        command = shipped
    return StdioServerParameters(command=command, args=list(args), env=local.passed_env(env))


def checked_headers(headers: dict[str, str]) -> dict[str, str]:
    """Headers as given, or a plain error saying which one can't be sent and why."""
    clean: dict[str, str] = {}
    for name, value in headers.items():
        name = name.strip()
        if not HEADER_NAME.match(name):
            raise CommandError(
                "connector.header", f"{name!r} isn't a header name. Use letters, digits and -.", 422
            )
        if name.lower() in RESERVED_HEADERS:
            raise CommandError(
                "connector.header",
                f"{name} is set by the app itself. For a bearer token, use the token field.",
                422,
            )
        if not value.strip() or len(value) > MOST_HEADER_CHARS or "\n" in value or "\r" in value:
            raise CommandError("connector.header", f"The value for {name} can't be used.", 422)
        clean[name] = value.strip()
    return clean


def _announce(ctx: Context, identifier: str, state: str) -> None:
    with ctx.bus.unit_of_work() as work:
        work.emit(
            "connectors.changed",
            {"id": identifier, "state": state},
            source="connectors",
            trace_id=ctx.trace_id,
        )


def _email(ctx: Context) -> Connector:
    status = cast(MailStatus, mail.get_status(GetMailStatus(), ctx))
    state, detail = EMAIL_STATES.get(status.state, ("ok", "Downloading"))
    return Connector(
        id=EMAIL,
        name="Email",
        kind=EMAIL,
        state=state,
        detail=status.message or detail,
        enabled=status.account is not None,
    )


def _row(ctx: Context, row: Any) -> Connector:
    # While changed tools wait for a yes, what's listed is the new set, so it can be read first.
    tools = json.loads(row["new_tools"] or row["tools"])
    return Connector(
        id=row["id"],
        name=row["name"],
        kind="mcp",
        url=row["url"],
        audience=row["audience"],
        enabled=bool(row["enabled"]),
        state=row["state"] if row["enabled"] else "off",
        detail=row["detail"],
        tools=[ConnectorTool(**tool) for tool in tools],
        has_token=_token(ctx, row["id"]) is not None,
        header_names=json.loads(row["header_names"] or "[]"),
        transport=row["transport"] or "http",
        timeout_seconds=row["timeout_seconds"],
        command=row["command"],
        args=json.loads(row["args"] or "[]"),
        env_names=json.loads(row["env_names"] or "[]"),
    )


def _everything(ctx: Context) -> Connectors:
    rows = ctx.bus.db.fetch_all("SELECT * FROM connectors ORDER BY created")
    return Connectors(connectors=[_email(ctx), *[_row(ctx, row) for row in rows]])


@connectors_module.query("connectors.list")
def list_connectors(query: GetConnectors, ctx: Context) -> Connectors:
    return _everything(ctx)


@connectors_module.command("connectors.test")
def test_connector(command: TestConnector, ctx: Context) -> ConnectorTest:
    if command.transport == "stdio":
        # Started from what was given, read, and stopped again: nothing is kept.
        key = f"{local.STDIO}test-{uuid.uuid4().hex}"
        local.servers.given[key] = _program(
            command.command or "", command.args, checked_env(command.env)
        )
        try:
            listed = client.list_tools(key, None, local.START_SECONDS, None, "stdio")
        except ConnectorUnavailable as error:
            return ConnectorTest(ok=False, error=str(error))
        finally:
            local.servers.stop(key)
            local.servers.given.pop(key, None)
        tools = _tools_from("new", listed)
        return ConnectorTest(ok=True, tools=[ConnectorTool(**tool) for tool in tools])
    if command.transport == "local":
        return ConnectorTest(ok=False, error="Built-in integrations are added on their own tab.")
    try:
        client.check_url(command.url)
        listed = client.list_tools(
            command.url,
            command.token,
            LIST_SECONDS,
            checked_headers(command.headers),
            command.transport,
        )
    except ConnectorUnavailable as error:
        return ConnectorTest(ok=False, error=str(error))
    tools = _tools_from("new", listed)
    return ConnectorTest(ok=True, tools=[ConnectorTool(**tool) for tool in tools])


def _free_id(ctx: Context, name: str) -> str:
    slug = _slug(name)
    taken = {row["id"] for row in ctx.bus.db.fetch_all("SELECT id FROM connectors")}
    if slug not in taken and slug != EMAIL:
        return slug
    number = 2
    while f"{slug}-{number}" in taken:
        number += 1
    return f"{slug}-{number}"


@connectors_module.command("connectors.add")
def add_connector(command: AddConnector, ctx: Context) -> Connectors:
    identifier = _free_id(ctx, command.name)
    if command.transport == "stdio":
        return _add_program(command, identifier, ctx)
    if command.transport == "local":
        raise CommandError(
            "connector.local", "Built-in integrations are added on their own tab.", 422
        )
    headers = checked_headers(command.headers)
    try:
        client.check_url(command.url)
        listed = client.list_tools(
            command.url, command.token, LIST_SECONDS, headers, command.transport
        )
    except ConnectorUnavailable as error:
        raise CommandError("connector.unreachable", str(error), 422) from error
    tools = _tools_from(identifier, listed)
    if command.token:
        secret_store(ctx.config.secrets_test_file).set(_token_key(identifier), command.token)
    if headers:
        secret_store(ctx.config.secrets_test_file).set(
            _headers_key(identifier), json.dumps(headers)
        )
    with ctx.bus.db.transaction() as tx:
        tx.execute(
            "INSERT INTO connectors (id, name, url, audience, state, tools, tools_hash, created,"
            " header_names, transport, timeout_seconds) VALUES (?, ?, ?, ?, 'ok', ?, ?, ?, ?, ?, ?)",
            (
                identifier,
                command.name,
                command.url,
                command.audience,
                json.dumps(tools),
                _hash(tools),
                datetime.now(UTC).isoformat(),
                json.dumps(sorted(headers)),
                command.transport,
                command.timeout_seconds,
            ),
        )
    _announce(ctx, identifier, "ok")
    return _everything(ctx)


def _add_program(command: AddConnector, identifier: str, ctx: Context) -> Connectors:
    """A program the person added: saved, then started in the background, since its first start
    may fetch packages. Its card says Setting up until its tools are read."""
    env = checked_env(command.env)
    if env:
        secret_store(ctx.config.secrets_test_file).set(_env_key(identifier), json.dumps(env))
    url = f"{local.STDIO}{identifier}"
    with ctx.bus.db.transaction() as tx:
        tx.execute(
            "INSERT INTO connectors (id, name, url, audience, state, tools, tools_hash, created,"
            " transport, timeout_seconds, command, args, env_names)"
            " VALUES (?, ?, ?, ?, 'starting', '[]', ?, ?, 'stdio', ?, ?, ?, ?)",
            (
                identifier,
                command.name,
                url,
                command.audience,
                _hash([]),
                datetime.now(UTC).isoformat(),
                command.timeout_seconds,
                command.command,
                json.dumps(command.args),
                json.dumps(sorted(env)),
            ),
        )
    _announce(ctx, identifier, "starting")
    threading.Thread(
        target=_set_up, args=(ctx, url, "stdio", identifier, ()), daemon=True, name="mcp-setup"
    ).start()
    return _everything(ctx)


def _found(ctx: Context, identifier: str) -> Any:
    rows = ctx.bus.db.fetch_all("SELECT * FROM connectors WHERE id = ?", (identifier,))
    if not rows:
        raise CommandError("connector.not_found", "That connector no longer exists.", 404)
    return rows[0]


def _refresh(ctx: Context, row: Any) -> str:
    identifier = row["id"]
    detail: str | None
    # A server NexusAI runs itself may have to start first, which can take a while (a program
    # fetched with npx too: review 2026-12-02, it was given 10 seconds and read as failed).
    local_server = (row["transport"] or "http") in {"local", "stdio"}
    try:
        listed = client.list_tools(
            row["url"],
            _token(ctx, identifier),
            local.START_SECONDS if local_server else LIST_SECONDS,
            _headers(ctx, identifier),
            row["transport"] or "http",
        )
    except ConnectorUnavailable as error:
        now = _found(ctx, identifier)
        if now["state"] == "changed" and row["state"] != "changed":
            # A held server's start found its tools changed (_tools_checked) and saved them for
            # the person to check: that stands, rather than reading as failed.
            return "changed"
        state, detail, new_tools = "failed", str(error), row["new_tools"]
    else:
        tools = _tools_from(identifier, listed)
        changed = _hash(tools) != row["tools_hash"]
        state = "changed" if changed else "ok"
        detail = CHANGED_DETAIL if changed else None
        new_tools = json.dumps(tools) if changed else None
    with ctx.bus.db.transaction() as tx:
        tx.execute(
            "UPDATE connectors SET state = ?, detail = ?, new_tools = ? WHERE id = ?",
            (state, detail, new_tools, identifier),
        )
    if state != row["state"]:
        _announce(ctx, identifier, state)
    return state


@connectors_module.command("connectors.refresh")
def refresh_connector(command: ConnectorAction, ctx: Context) -> Connectors:
    _refresh(ctx, _found(ctx, command.id))
    _announce(ctx, command.id, "refreshed")
    return _everything(ctx)


@connectors_module.command("connectors.approve")
def approve_connector(command: ConnectorAction, ctx: Context) -> Connectors:
    """The person has read the changed tools, so they become the ones in use."""
    row = _found(ctx, command.id)
    if row["new_tools"]:
        tools = json.loads(row["new_tools"])
        built_in = local.identifier_of(row["url"]) if row["transport"] == "local" else None
        ask_first = local.BY_ID[built_in].ask_first if built_in in local.BY_ID else ()
        risky = sorted(tool["id"] for tool in tools if tool["name"] in ask_first)
        with ctx.bus.unit_of_work() as work:
            work.tx.execute(
                "UPDATE connectors SET state = 'ok', detail = NULL, tools = ?, tools_hash = ?, new_tools = NULL WHERE id = ?",
                (row["new_tools"], _hash(tools), command.id),
            )
            if risky:
                # A built-in's new tools that change anything start as Ask, as when it was first
                # added (2026-12-03: GitHub gained its write tools after people had added it).
                work.emit(
                    "connectors.added",
                    {"id": command.id, "ask_first": risky},
                    source="connectors",
                    trace_id=ctx.trace_id,
                )
    _announce(ctx, command.id, "ok")
    return _everything(ctx)


@connectors_module.command("connectors.setEnabled")
def set_enabled(command: SetConnectorEnabled, ctx: Context) -> Connectors:
    row = _found(ctx, command.id)
    held = local.key_of(row["url"], row["transport"])
    if held is not None and not command.enabled:
        # Turned off, its program stops; it starts again when next used.
        local.servers.stop(held)
    with ctx.bus.db.transaction() as tx:
        tx.execute(
            "UPDATE connectors SET enabled = ? WHERE id = ?", (int(command.enabled), command.id)
        )
    _announce(ctx, command.id, "enabled" if command.enabled else "off")
    return _everything(ctx)


@connectors_module.command("connectors.remove")
def remove_connector(command: ConnectorAction, ctx: Context) -> Connectors:
    row = _found(ctx, command.id)
    held = local.key_of(row["url"], row["transport"])
    if held is not None:
        local.servers.stop(held)
    secret_store(ctx.config.secrets_test_file).delete(_token_key(command.id))
    secret_store(ctx.config.secrets_test_file).delete(_headers_key(command.id))
    secret_store(ctx.config.secrets_test_file).delete(_env_key(command.id))
    with ctx.bus.db.transaction() as tx:
        tx.execute("DELETE FROM connectors WHERE id = ?", (command.id,))
    _announce(ctx, command.id, "removed")
    return _everything(ctx)


# Built-in integrations: servers NexusAI runs itself, added with one click (2026-12-01)


def _built_in_row(ctx: Context, identifier: str) -> Any:
    rows = ctx.bus.db.fetch_all(
        "SELECT * FROM connectors WHERE transport = 'local' AND url = ?",
        (local.url_of(identifier),),
    )
    return rows[0] if rows else None


@connectors_module.query("integrations.builtIns")
def list_built_ins(query: GetBuiltIns, ctx: Context) -> BuiltIns:
    found = []
    for entry in local.CATALOG:
        row = _built_in_row(ctx, entry.id)
        found.append(
            BuiltInIntegration(
                id=entry.id,
                name=entry.name,
                by=entry.by,
                description=entry.description,
                note=entry.note,
                available=local.available(entry),
                connector=_row(ctx, row) if row is not None else None,
                fields=_fields(ctx, entry.id),
            )
        )
    return BuiltIns(integrations=found)


# A built-in integration's fields: (name, label, hint), and what the company's .env gives.
FIELDS: dict[str, tuple[tuple[str, str, str], ...]] = {
    "github": (
        (
            "host",
            "GitHub server",
            "Your company's GitHub address, such as github.example.com. Empty for github.com.",
        ),
        ("org", "Organisation", "Searches and lists look here unless told otherwise."),
        ("gh_path", "Where gh is", "Only if gh is installed somewhere unusual."),
    ),
}
FIELD_VALUE = re.compile(r"^[^\x00-\x1f]{0,300}$")
ORG_NAME = re.compile(r"^[A-Za-z0-9_.-]{0,100}$")


def _company_value(ctx: Context, integration: str, name: str) -> str:
    if integration != "github":
        return ""
    company = ctx.config.system_github
    return str({"host": company.host, "org": company.org, "gh_path": company.gh_path}[name])


def _fields(ctx: Context, integration: str) -> list[IntegrationField]:
    saved = {
        row["name"]: row["value"]
        for row in ctx.bus.db.fetch_all(
            "SELECT name, value FROM integration_fields WHERE integration = ?", (integration,)
        )
    }
    fields = []
    for name, label, hint in FIELDS.get(integration, ()):
        company = _company_value(ctx, integration, name)
        own = saved.get(name, "")
        fields.append(
            IntegrationField(
                name=name,
                label=label,
                hint=hint,
                value=own or company,
                company=company,
                from_company=bool(company) and not own,
            )
        )
    return fields


def _field_values(ctx: Context, integration: str) -> dict[str, str]:
    return {field.name: field.value for field in _fields(ctx, integration)}


def _clean_field(integration: str, name: str, value: str) -> str:
    value = value.strip()
    if not FIELD_VALUE.match(value):
        raise CommandError("integration.field", "That value has characters it can't hold.", 422)
    if integration == "github" and name == "host":
        # A pasted address works as well as the bare host name; github.com is the default.
        value = value.removeprefix("https://").removeprefix("http://").split("/")[0]
        return "" if value.lower() == "github.com" else value
    if integration == "github" and name == "org" and not ORG_NAME.match(value):
        raise CommandError(
            "integration.field", "An organisation is a name such as acme, with no spaces.", 422
        )
    return value


@connectors_module.command("integrations.setFields")
def set_fields(command: SetBuiltInFields, ctx: Context) -> BuiltIns:
    """Saves the person's own values. The integration's program starts again with them when next
    used, so a new server or organisation applies at once."""
    known = {name for name, _, _ in FIELDS.get(command.id, ())}
    unknown = sorted(set(command.values) - known)
    if command.id not in local.BY_ID or unknown:
        raise CommandError(
            "integration.field", f"{command.id} has no field {', '.join(unknown) or ''}.", 422
        )
    cleaned = {
        name: _clean_field(command.id, name, value) for name, value in command.values.items()
    }
    with ctx.bus.db.transaction() as tx:
        for name, value in cleaned.items():
            if value:
                tx.execute(
                    "INSERT INTO integration_fields (integration, name, value) VALUES (?, ?, ?)"
                    " ON CONFLICT (integration, name) DO UPDATE SET value = excluded.value",
                    (command.id, name, value),
                )
            else:
                tx.execute(
                    "DELETE FROM integration_fields WHERE integration = ? AND name = ?",
                    (command.id, name),
                )
    held = local.key_of(local.url_of(command.id), "local")
    if held is not None:
        local.servers.stop(held)
    return cast(BuiltIns, list_built_ins(GetBuiltIns(), ctx))


def _set_up(
    ctx: Context, url: str, transport: str, connector: str, ask_first: tuple[str, ...]
) -> None:
    """Starts a server NexusAI runs itself and reads its tools, in the background: the first start
    can take a while."""
    try:
        listed = client.list_tools(url, None, local.START_SECONDS, None, transport)
    except ConnectorUnavailable as error:
        with ctx.bus.db.transaction() as tx:
            tx.execute(
                "UPDATE connectors SET state = 'failed', detail = ? WHERE id = ?",
                (str(error), connector),
            )
        _announce(ctx, connector, "failed")
        return
    _first_tools(ctx, connector, _tools_from(connector, listed), ask_first)


def _first_tools(
    ctx: Context, connector: str, tools: list[dict[str, Any]], ask_first: tuple[str, ...]
) -> None:
    """A server's tools as first listed: kept as the ones the person has, and it's ready."""
    risky = sorted(tool["id"] for tool in tools if tool["name"] in ask_first)
    with ctx.bus.unit_of_work() as work:
        work.tx.execute(
            "UPDATE connectors SET state = 'ok', detail = NULL, tools = ?, tools_hash = ?"
            " WHERE id = ?",
            (json.dumps(tools), _hash(tools), connector),
        )
        # The agent module keeps permissions: tools that can change anything start as Ask.
        work.emit(
            "connectors.added",
            {"id": connector, "ask_first": risky},
            source="connectors",
            trace_id=ctx.trace_id,
        )
    _announce(ctx, connector, "ok")


def _github_account(ctx: Context) -> GitHubAccount:
    fields = {field.name: field for field in _fields(ctx, "github")}
    host = fields["host"]
    found = github_account.check(host.value, fields["gh_path"].value)
    return GitHubAccount(
        state=found.state,
        host=host.value or github_account.DEFAULT_HOST,
        host_set=bool(host.value),
        host_from_company=host.from_company,
        login=found.login,
        detail=found.detail,
        install=github_gh.install_command(),
        sign_in_command=github_gh.sign_in_command(host.value),
        sign_in=github_account.sign_ins.state(),
    )


@connectors_module.query("integrations.githubAccount")
def github_account_status(query: GetGitHubAccount, ctx: Context) -> GitHubAccount:
    """Asks the person's gh, each time, whether it's there and signed in to the server in use."""
    return _github_account(ctx)


@connectors_module.command("integrations.githubSignIn.start")
def start_github_sign_in(command: StartGitHubSignIn, ctx: Context) -> GitHubAccount:
    """Runs gh's web sign-in and answers with its one-time code; the page opens the link. When the
    person has signed in, the page hears connectors.changed and asks again."""
    values = _field_values(ctx, "github")

    def finished(worked: bool) -> None:
        _announce(ctx, "github", "signed_in" if worked else "sign_in_ended")

    github_account.sign_ins.start(values["host"], values["gh_path"], finished)
    return _github_account(ctx)


@connectors_module.command("integrations.githubSignIn.cancel")
def cancel_github_sign_in(command: CancelGitHubSignIn, ctx: Context) -> GitHubAccount:
    github_account.sign_ins.cancel()
    return _github_account(ctx)


@connectors_module.command("integrations.addBuiltIn")
def add_built_in(command: AddBuiltIn, ctx: Context) -> BuiltIns:
    entry = local.BY_ID.get(command.id)
    if entry is None:
        raise CommandError("integration.not_found", "There's no such integration.", 404)
    if not local.available(entry):
        raise CommandError(
            "integration.unavailable", f"{entry.name} isn't available on this computer.", 422
        )
    if entry.id == "github":
        # Its server starts without gh, so starting it proves nothing: gh is asked first.
        account = _github_account(ctx)
        if account.state != "signed_in":
            raise CommandError(
                "integration.github_not_ready",
                account.detail or f"gh isn't signed in to {account.host}.",
                422,
            )
    row = _built_in_row(ctx, entry.id)
    if row is not None and row["enabled"] and row["state"] in {"ok", "starting"}:
        return cast(BuiltIns, list_built_ins(GetBuiltIns(), ctx))
    connector = row["id"] if row is not None else _free_id(ctx, entry.name)
    with ctx.bus.db.transaction() as tx:
        if row is None:
            tx.execute(
                "INSERT INTO connectors (id, name, url, audience, state, tools, tools_hash, created,"
                " transport, timeout_seconds) VALUES (?, ?, ?, 'internal', 'starting', '[]', ?, ?,"
                " 'local', ?)",
                (
                    connector,
                    entry.name,
                    local.url_of(entry.id),
                    _hash([]),
                    datetime.now(UTC).isoformat(),
                    LOCAL_CALL_SECONDS,
                ),
            )
        else:
            tx.execute(
                "UPDATE connectors SET state = 'starting', detail = NULL, enabled = 1 WHERE id = ?",
                (connector,),
            )
    _announce(ctx, connector, "starting")
    threading.Thread(
        target=_set_up,
        args=(ctx, local.url_of(entry.id), "local", connector, entry.ask_first),
        daemon=True,
        name="integration-setup",
    ).start()
    return cast(BuiltIns, list_built_ins(GetBuiltIns(), ctx))


def list_mcp(ctx: Context) -> list[Any]:
    return ctx.bus.db.fetch_all("SELECT id, state FROM connectors WHERE enabled = 1")


def agent_tools(ctx: Context) -> list[AgentTool]:
    """Read from what's saved, so starting an agent never waits on the network."""
    rows = ctx.bus.db.fetch_all(
        "SELECT * FROM connectors WHERE enabled = 1 AND state NOT IN ('changed', 'starting')"
        " ORDER BY created"
    )
    return [
        AgentTool(
            id=tool["id"],
            name=tool["name"],
            description=tool["description"],
            parameters=tool["parameters"],
            connector=row["id"],
            connector_name=row["name"],
            url=row["url"],
            audience=row["audience"],
            transport=row["transport"] or "http",
            timeout_seconds=row["timeout_seconds"],
        )
        for row in rows
        for tool in json.loads(row["tools"])
    ]


@dataclass(frozen=True)
class Answer:
    """What a server's tool gave back. `failed` says how it failed, so the agent hears a cause:
    unreachable, too slow, wanting a sign-in, or the server's own call failing."""

    text: str
    failed: str | None = None  # "unavailable", "timed_out", "not_allowed" or "server"
    # A screenshot from the built-in browser. Other servers' pictures aren't used.
    picture: bytes | None = None


def call(ctx: Context, tool: AgentTool, arguments: dict[str, Any]) -> Answer:
    """What happened, whatever happens. A server being down shouldn't stop the run."""
    pictures: list[bytes] = []
    try:
        text, failed = client.call_tool(
            tool.url,
            _token(ctx, tool.connector),
            tool.name,
            arguments,
            float(tool.timeout_seconds or CALL_SECONDS),
            _headers(ctx, tool.connector),
            tool.transport,
            pictures if tool.url == local.url_of("browser") else None,
        )
    except ConnectorUnavailable as error:
        said = str(error)
        kind = (
            "not_allowed"
            if "sign in" in said
            else "timed_out"
            if error.timed_out or "Timeout" in said
            else "unavailable"
        )
        return Answer(said, kind)
    if failed:
        return Answer(text, "server")
    return Answer(text or "It returned nothing.", picture=pictures[-1] if pictures else None)


def _check_all(ctx: Context) -> None:
    for row in ctx.bus.db.fetch_all("SELECT * FROM connectors WHERE enabled = 1"):
        try:
            held = row["transport"] in {"local", "stdio"}
            built_in = local.identifier_of(row["url"]) if row["transport"] == "local" else None
            never_listed = held and not json.loads(row["tools"] or "[]")
            if never_listed and row["state"] in {"starting", "failed", "changed"}:
                # NexusAI quit while it was being set up, or setting it up failed (often a first
                # start that took too long): finish that. With no tools the agents never call it,
                # so it would never start and never put itself right (2026-12-02, Windows apps).
                ask_first = local.BY_ID[built_in].ask_first if built_in in local.BY_ID else ()
                _set_up(ctx, row["url"], row["transport"], row["id"], ask_first)
            elif not held:
                _refresh(ctx, row)
            # A server NexusAI runs itself isn't started here: opening the app started every
            # one, programs included, used or not (review 2026-12-02). It starts when first used,
            # and its tools are checked then (_tools_checked).
        except Exception:
            log.exception("connector_check_failed", connector=row["id"])


def _held_row(ctx: Context, key: str) -> Any:
    """The saved connector a held server's key names, if any (the Add form's test has none)."""
    if key.startswith(local.STDIO):
        rows = ctx.bus.db.fetch_all(
            "SELECT * FROM connectors WHERE url = ? AND transport = 'stdio'", (key,)
        )
    else:
        rows = ctx.bus.db.fetch_all(
            "SELECT * FROM connectors WHERE url = ? AND transport = 'local'", (local.url_of(key),)
        )
    return rows[0] if rows else None


def _tools_checked(
    ctx: Context, key: str, described: list[tuple[str, str, dict[str, Any]]]
) -> None:
    """A held server just started: its tools must be the ones the person has, or it takes no call.
    Their descriptions reach the model, so a change is stopped until the person checks it, as for
    any connector. Being set up, or already waiting on the person, it's left to that step."""
    row = _held_row(ctx, key)
    never_listed = row is not None and not json.loads(row["tools"] or "[]")
    if (
        row is None
        or row["state"] == "starting"
        or (row["state"] == "changed" and not never_listed)
    ):
        return
    listed = [
        client.Listed(name, description, parameters) for name, description, parameters in described
    ]
    tools = _tools_from(row["id"], listed)
    if not json.loads(row["tools"] or "[]"):
        # Its tools were never listed: setting it up failed, often a first start that took too
        # long. This is its first list, not a change, so it's kept and the server is ready
        # (2026-12-02: Windows apps showed "tools changed" in red after a slow start).
        built_in = local.identifier_of(row["url"]) if row["transport"] == "local" else None
        ask_first = local.BY_ID[built_in].ask_first if built_in in local.BY_ID else ()
        _first_tools(ctx, row["id"], tools, ask_first)
        return
    if _hash(tools) != row["tools_hash"]:
        had = json.loads(row["tools"] or "[]")
        if all(tool in had for tool in tools):
            # Only tools gone, each one left as it was: nothing new reaches the model, so there's
            # nothing to check (2026-12-02: Windows apps lost its Registry tool by choice).
            with ctx.bus.db.transaction() as tx:
                tx.execute(
                    "UPDATE connectors SET tools = ?, tools_hash = ? WHERE id = ?",
                    (json.dumps(tools), _hash(tools), row["id"]),
                )
        else:
            with ctx.bus.db.transaction() as tx:
                tx.execute(
                    "UPDATE connectors SET state = 'changed', detail = ?, new_tools = ? WHERE id = ?",
                    (CHANGED_DETAIL, json.dumps(tools), row["id"]),
                )
            _announce(ctx, row["id"], "changed")
            raise local.LocalUnavailable(CHANGED_DETAIL)
    if row["state"] != "ok":
        with ctx.bus.db.transaction() as tx:
            tx.execute(
                "UPDATE connectors SET state = 'ok', detail = NULL WHERE id = ?", (row["id"],)
            )
        _announce(ctx, row["id"], "ok")


def _start(ctx: Context) -> None:
    home = ctx.config.home

    def start(key: str) -> StdioServerParameters:
        """How a held server starts: a built-in from its entry, a program from what was saved."""
        if not key.startswith(local.STDIO):
            return local.command(key, home, _field_values(ctx, key))
        rows = ctx.bus.db.fetch_all(
            "SELECT id, command, args FROM connectors WHERE url = ? AND transport = 'stdio'",
            (key,),
        )
        if not rows or not rows[0]["command"]:
            raise local.LocalUnavailable("That server no longer exists.")
        row = rows[0]
        return _program(row["command"], json.loads(row["args"] or "[]"), _env(ctx, row["id"]))

    def tools_checked(key: str, described: list[tuple[str, str, dict[str, Any]]]) -> None:
        _tools_checked(ctx, key, described)

    local.servers.starter = start
    local.servers.checker = tools_checked
    # In the background, because a slow server shouldn't hold up the app opening.
    threading.Thread(target=_check_all, args=(ctx,), daemon=True, name="connectors").start()


connectors_module.on_start.append(_start)
# Quitting stops the built-in servers' programs, so none is left running.
connectors_module.on_stop.append(local.servers.close)


def _forget(ctx: Context) -> None:
    store = secret_store(ctx.config.secrets_test_file)
    for row in ctx.bus.db.fetch_all("SELECT id FROM connectors"):
        store.delete(_token_key(row["id"]))
        store.delete(_headers_key(row["id"]))
        store.delete(_env_key(row["id"]))


connectors_module.on_reset.append(_forget)
