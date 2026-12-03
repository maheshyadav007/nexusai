from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

# "starting": a server NexusAI runs itself, being started for the first time.
ConnectorState = Literal["ok", "failed", "changed", "off", "starting"]
Audience = Literal["internal", "public"]
# "local": a built-in server NexusAI runs itself (`local:<id>` as its address). "stdio": a program
# the person added (`stdio:<id>`), run the same way: started by NexusAI, talked to over its input
# and output, kept running between calls (2026-12-01).
Transport = Literal["http", "sse", "local", "stdio"]
# What a program server is given: its command, arguments and environment.
MOST_ARGS = 50
MOST_ENV = 30


def _reached(model: Any) -> Any:
    """A program needs its command; anything else needs a web address."""
    if model.transport == "stdio":
        if not (model.command or "").strip():
            raise ValueError("A program server needs the command that starts it.")
    elif not model.url.strip():
        raise ValueError("A server needs its web address.")
    return model


class GetConnectors(BaseModel):
    pass


class ConnectorTool(BaseModel):
    # The name the agent uses, which also carries its permission in Settings.
    id: str
    name: str
    description: str
    parameters: dict[str, Any] = Field(default_factory=dict)


class Connector(BaseModel):
    """Never carries a token."""

    id: str
    name: str
    kind: Literal["email", "mcp"]
    url: str | None = None
    audience: Audience | None = None
    enabled: bool = True
    state: ConnectorState
    detail: str | None = None
    tools: list[ConnectorTool] = Field(default_factory=list)
    has_token: bool = False
    # The names of the headers it sends, never their values.
    header_names: list[str] = Field(default_factory=list)
    transport: Transport = "http"
    timeout_seconds: int | None = None
    # A program server: what runs, and the names of the variables it's given (never their values).
    command: str | None = None
    args: list[str] = Field(default_factory=list)
    env_names: list[str] = Field(default_factory=list)


class Connectors(BaseModel):
    connectors: list[Connector]


class TestConnector(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: str = Field(default="", max_length=2000)
    token: str | None = Field(default=None, max_length=8000)
    headers: dict[str, str] = Field(default_factory=dict, max_length=10)
    transport: Transport = "http"
    command: str | None = Field(default=None, max_length=1000)
    args: list[str] = Field(default_factory=list, max_length=MOST_ARGS)
    env: dict[str, str] = Field(default_factory=dict, max_length=MOST_ENV)

    @model_validator(mode="after")
    def _reachable(self) -> TestConnector:
        return _reached(self)  # type: ignore[no-any-return]


class ConnectorTest(BaseModel):
    ok: bool
    error: str | None = None
    tools: list[ConnectorTool] = Field(default_factory=list)


class AddConnector(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=60)
    url: str = Field(default="", max_length=2000)
    token: str | None = Field(default=None, max_length=8000)
    audience: Audience
    # Headers the server needs, such as an API key or a tenant id. Every value is kept as a
    # secret, never in the database, and never shown again or given to an agent.
    headers: dict[str, str] = Field(default_factory=dict, max_length=10)
    # How it's reached: streamable HTTP (the standard now) or the older server-sent events.
    transport: Transport = "http"
    # How long a tool call may take before it's given up, in seconds. None is the app's default.
    timeout_seconds: int | None = Field(default=None, ge=1, le=600)
    # A program server (transport "stdio"): the command, its arguments, and its environment. The
    # values are kept as secrets, like headers.
    command: str | None = Field(default=None, max_length=1000)
    args: list[str] = Field(default_factory=list, max_length=MOST_ARGS)
    env: dict[str, str] = Field(default_factory=dict, max_length=MOST_ENV)

    @model_validator(mode="after")
    def _reachable(self) -> AddConnector:
        return _reached(self)  # type: ignore[no-any-return]


class ConnectorAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(max_length=64)


class SetConnectorEnabled(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(max_length=64)
    enabled: bool


class GetBuiltIns(BaseModel):
    pass


class IntegrationField(BaseModel):
    """A setting of a built-in integration, such as GitHub's server. A company can fill it in its
    .env, so the person doesn't have to (from_company); what the person types wins."""

    name: str
    label: str
    hint: str
    value: str
    # What the company's .env gives, shown when the person hasn't typed their own.
    company: str = ""
    from_company: bool = False


class BuiltInIntegration(BaseModel):
    """One of the integrations NexusAI sets up by itself, and whether it's added here."""

    id: str
    name: str
    by: str
    description: str
    note: str
    # Not offered on this computer (Windows apps on a Mac).
    available: bool
    # The connector it became, once added.
    connector: Connector | None = None
    fields: list[IntegrationField] = Field(default_factory=list)


class BuiltIns(BaseModel):
    integrations: list[BuiltInIntegration]


class AddBuiltIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(max_length=40)


class SetBuiltInFields(BaseModel):
    """The person's own values for an integration's fields. An empty one goes back to the
    company's, if there is one."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(max_length=40)
    values: dict[str, str] = Field(default_factory=dict)


class GetGitHubAccount(BaseModel):
    pass


class GitHubSignIn(BaseModel):
    """A sign-in going on: gh's one-time code and where to enter it. The code isn't a credential
    by itself; it only works for the person who signs in at the link."""

    state: Literal["idle", "waiting", "failed"] = "idle"
    user_code: str | None = None
    verification_url: str | None = None
    error: str | None = None


class GitHubAccount(BaseModel):
    """Whether GitHub can work here: gh installed, signed in to the server it will use. Asked of
    gh each time; it never carries a token."""

    # no_gh, signed_out, signed_in, unreachable (the server didn't answer) or error.
    state: Literal["no_gh", "signed_out", "signed_in", "unreachable", "error"]
    # The server it uses, github.com when none is set.
    host: str
    # Whether a server is set (the company's .env or the person's own), not just github.com.
    host_set: bool = False
    host_from_company: bool = False
    login: str | None = None
    # What's wrong, in words for the person.
    detail: str = ""
    # What to run to install gh on this computer, and to sign in from a terminal instead.
    install: str = ""
    sign_in_command: str = ""
    sign_in: GitHubSignIn = Field(default_factory=GitHubSignIn)


class StartGitHubSignIn(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CancelGitHubSignIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
