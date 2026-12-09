from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

LoginState = Literal["idle", "waiting", "failed"]


class GetModelStatus(BaseModel):
    pass


class ModelLogin(BaseModel):
    """A sign-in in progress. The code is shown to the user; it isn't a credential by itself."""

    state: LoginState
    user_code: str | None = None
    verification_url: str | None = None
    error: str | None = None


class ModelStatus(BaseModel):
    """Never carries tokens."""

    connected: bool
    account_email: str | None = None
    plan: str | None = None
    selected_model: str | None = None
    login: ModelLogin
    # The server is set for everyone, so the person only chooses a model.
    managed: bool = False


class StartModelLogin(BaseModel):
    pass


class CancelModelLogin(BaseModel):
    pass


class DisconnectModel(BaseModel):
    pass


class ListModels(BaseModel):
    pass


class AvailableModel(BaseModel):
    id: str
    name: str
    # The thinking levels it takes, in the provider's own words, least first. None: no choice.
    efforts: list[str] = Field(default_factory=list)


class AvailableModels(BaseModel):
    models: list[AvailableModel]


class SelectModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model: str = Field(min_length=1, max_length=128)


class TestModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prompt: str = Field(min_length=1, max_length=4000)
    # A provider's model to try (`claude-cli/opus`, `gemini-cli`); none tries the default.
    model: str | None = Field(default=None, max_length=200)


class ModelReply(BaseModel):
    model: str
    text: str


class ModelsChanged(BaseModel):
    """Facts only: no codes, tokens or account details."""

    change: Literal[
        "login_started", "login_failed", "login_cancelled", "connected", "disconnected", "selected"
    ]


ProviderName = Literal["chatgpt", "litellm", "claude-cli", "gemini-cli"]
# ready: usable now. signed_out: there but not signed in. missing: not on this computer.
# installed: there, and whether it's signed in is only known after a Check (Gemini CLI).
# not_set_up: the internal server has no address, key or model yet.
ProviderState = Literal["ready", "signed_out", "missing", "installed", "not_set_up"]


class GetProviders(BaseModel):
    pass


CliName = Literal["claude-cli", "gemini-cli"]


class CliSignIn(BaseModel):
    """A sign-in to Claude Code or Gemini CLI started from Settings: the link the CLI printed, for
    when the browser didn't open, and how it went. Never a token."""

    state: Literal["waiting", "done", "failed"]
    url: str | None = None
    error: str | None = None
    # The page shows a code to paste here (Claude Code when its browser can't hand back, Gemini
    # directly always).
    asks_code: bool = False


class StartCliSignIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: CliName


class SendCliCode(BaseModel):
    """A code the sign-in page showed, for a CLI that asks for it to be pasted."""

    model_config = ConfigDict(extra="forbid")

    provider: CliName
    code: str = Field(min_length=1, max_length=2000)


class CancelCliSignIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: CliName


class OpenCliTerminal(BaseModel):
    """Opens a terminal running the CLI, for a sign-in only a real terminal can do."""

    model_config = ConfigDict(extra="forbid")

    provider: CliName


class ProviderRow(BaseModel):
    """One provider on Settings › Models. Never carries a token or key."""

    id: ProviderName
    state: ProviderState
    # Who it's signed in as, a plan, a version or an address: a few words, or none.
    detail: str | None = None
    # Its models, each as the model choice the gateway routes (`claude-cli/opus`).
    models: list[AvailableModel] = Field(default_factory=list)
    sign_in: CliSignIn | None = None
    # Gemini only: reached through Google's service directly, not the CLI (NEXUSAI_GEMINI_MODE=api).
    direct: bool = False
    # The thinking level its models use when a chat picks none (Gemini's from .env).
    default_effort: str | None = None


class ProviderList(BaseModel):
    providers: list[ProviderRow]
    # The default model choice, as the gateway routes it, and its provider.
    default_provider: ProviderName
    default_model: str | None = None
    # The internal server is set for everyone (a company install): its row can't be changed
    # here, though another provider can still be the default.
    managed: bool = False


class SaveDefaultModel(BaseModel):
    """Makes a provider the default, with one of its models (a plain name; none is the CLI's own
    default)."""

    model_config = ConfigDict(extra="forbid")

    provider: ProviderName
    model: str | None = Field(default=None, max_length=200)
    # How much the default model thinks, in its provider's words. None: the provider's default.
    effort: str | None = Field(default=None, max_length=16)


class GetModelProvider(BaseModel):
    pass


class ModelProviderView(BaseModel):
    """Never carries the key."""

    provider: ProviderName
    base_url: str | None = None
    model: str | None = None
    supports_tools: bool = False
    has_key: bool = False


class SaveModelProvider(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: ProviderName
    base_url: str | None = Field(default=None, max_length=500)
    api_key: str | None = Field(default=None, max_length=2000)
    model: str | None = Field(default=None, max_length=200)
    supports_tools: bool = False


class ListProviderModels(BaseModel):
    model_config = ConfigDict(extra="forbid")

    base_url: str = Field(min_length=1, max_length=500)
    api_key: str | None = Field(default=None, max_length=2000)
