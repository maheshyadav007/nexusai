import json
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

import httpx
import structlog

from nexusai.contracts.models import (
    AvailableModel,
    AvailableModels,
    CancelCliSignIn,
    CancelModelLogin,
    CliSignIn,
    DisconnectModel,
    GetModelProvider,
    GetModelStatus,
    GetProviders,
    ListModels,
    ListProviderModels,
    ModelLogin,
    ModelProviderView,
    ModelReply,
    ModelsChanged,
    ModelStatus,
    OpenCliTerminal,
    ProviderList,
    ProviderRow,
    SaveDefaultModel,
    SaveModelProvider,
    SelectModel,
    SendCliCode,
    SignOutCli,
    StartCliSignIn,
    StartModelLogin,
    TestModel,
)
from nexusai.contracts.notifications import NotificationRequested
from nexusai.kernel.config import SystemModel
from nexusai.kernel.database import Migration
from nexusai.kernel.module import CommandError, Context, Module
from nexusai.kernel.network import system_ssl_context
from nexusai.kernel.secrets import secret_store
from nexusai.modules.models.chatgpt import (
    ChatGptClient,
    ChatGptError,
    DeviceCode,
    SignInRequired,
    Tokens,
    account_email,
    is_expiring,
    model_timeout,
    plan_type,
)

log = structlog.get_logger()
TOKENS = "chatgpt.tokens"
LITELLM_KEY = "litellm.key"
# Under this name in the choices table, so a ChatGPT choice survives the setting being removed.
SYSTEM_PROVIDER = "system"

models_module = Module(
    name="models",
    migrations=[
        Migration(
            "models_001",
            "CREATE TABLE model_selection (provider TEXT PRIMARY KEY, model TEXT NOT NULL)",
        ),
        Migration(
            "models_002",
            "CREATE TABLE model_provider_settings ("
            " id INTEGER PRIMARY KEY CHECK (id = 1), value TEXT NOT NULL)",
        ),
        Migration(
            "models_gemini_name_001",
            # Gemini CLI is gone; the default saved as `gemini-cli…` is `gemini…` now (2026-12-09).
            "UPDATE model_provider_settings SET value = replace(value, '\"gemini-cli', '\"gemini');"
            " UPDATE model_selection SET provider = 'gemini' WHERE provider = 'gemini-cli';",
        ),
    ],
)


@dataclass
class _Login:
    """The sign-in in progress, in memory: after a restart the user just starts again."""

    state: ModelLogin = field(default_factory=lambda: ModelLogin(state="idle"))
    stop: threading.Event | None = None


_login = _Login()
_login_lock = threading.Lock()
# Renewing can replace the refresh token, so two renewals at once could sign the user out.
_refresh_lock = threading.Lock()


def reset_login() -> None:
    with _login_lock:
        if _login.stop:
            _login.stop.set()
        _login.state = ModelLogin(state="idle")
        _login.stop = None


def _announce(ctx: Context, change: str) -> None:
    with ctx.bus.unit_of_work() as work:
        work.emit(
            "models.changed",
            ModelsChanged.model_validate({"change": change}).model_dump(),
            source=models_module.name,
            trace_id=ctx.trace_id,
        )


def _stored_tokens(ctx: Context) -> Tokens | None:
    value = secret_store(ctx.config.secrets_test_file).get(TOKENS)
    return Tokens.from_json(value) if value else None


def _forget_tokens(ctx: Context) -> None:
    secret_store(ctx.config.secrets_test_file).delete(TOKENS)


def _sign_in_ended(ctx: Context) -> None:
    _forget_tokens(ctx)
    with ctx.bus.unit_of_work() as work:
        work.emit(
            "models.changed",
            ModelsChanged(change="disconnected").model_dump(),
            source=models_module.name,
            trace_id=ctx.trace_id,
        )
        work.emit(
            "notification.requested",
            NotificationRequested(
                kind="model",
                title="ChatGPT was disconnected",
                detail="Your sign-in ended. Connect ChatGPT again in Settings.",
                link="/settings?section=models",
            ).model_dump(),
            source=models_module.name,
            trace_id=ctx.trace_id,
        )


def _fresh_tokens(ctx: Context, client: ChatGptClient, *, force: bool = False) -> Tokens:
    """A usable access token, renewed if it's about to expire."""
    with _refresh_lock:
        tokens = _stored_tokens(ctx)
        if tokens is None:
            raise CommandError("models.not_connected", "Connect ChatGPT first.", 409)
        if not force and not is_expiring(
            tokens.access_token, ctx.config.chatgpt.refresh_skew_seconds
        ):
            return tokens
        try:
            renewed = client.refresh(tokens)
        except SignInRequired as error:
            _sign_in_ended(ctx)
            raise CommandError("models.sign_in_required", str(error), 401) from error
        except ChatGptError as error:
            raise CommandError("models.unavailable", str(error), 502) from error
        secret_store(ctx.config.secrets_test_file).set(TOKENS, renewed.to_json())
        return renewed


def _with_token[T](ctx: Context, call: Callable[[ChatGptClient, str], T]) -> T:
    """Runs a call with a fresh token, renewing once if ChatGPT says the token has ended."""
    client = ChatGptClient(ctx.config.chatgpt)
    try:
        try:
            return call(client, _fresh_tokens(ctx, client).access_token)
        except SignInRequired:
            return call(client, _fresh_tokens(ctx, client, force=True).access_token)
    except SignInRequired as error:
        _sign_in_ended(ctx)
        raise CommandError("models.sign_in_required", str(error), 401) from error
    except ChatGptError as error:
        raise CommandError("models.unavailable", str(error), 502) from error


def _selected(ctx: Context, provider: str = "chatgpt") -> str | None:
    rows = ctx.bus.db.fetch_all("SELECT model FROM model_selection WHERE provider = ?", (provider,))
    return rows[0]["model"] if rows else None


def _system_selected(ctx: Context, system: SystemModel) -> str | None:
    """Their choice, or the first model listed. A choice since taken off the list doesn't count."""
    chosen = _selected(ctx, SYSTEM_PROVIDER)
    if system.names and chosen not in system.names:
        return system.names[0]
    return chosen


def _names_from_server(base_url: str, key: str, timeout: float) -> list[str]:
    try:
        response = httpx.get(
            f"{base_url.rstrip('/')}/models",
            headers={"Authorization": f"Bearer {key}"},
            verify=system_ssl_context(),
            timeout=timeout,
        )
        response.raise_for_status()
        return sorted(str(item["id"]) for item in response.json().get("data", []))
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError) as error:
        raise CommandError(
            "models.unreachable",
            "Couldn't list models from that server. Check the address and key.",
            502,
        ) from error


def _system_names(ctx: Context, system: SystemModel) -> list[str]:
    if system.names:
        return list(system.names)
    return _names_from_server(
        system.base_url, system.api_key, ctx.config.network_check_timeout_seconds
    )


def _status(ctx: Context) -> ModelStatus:
    with _login_lock:
        login = _login.state
    if system := ctx.config.system_model:
        return ModelStatus(
            connected=True, selected_model=_system_selected(ctx, system), login=login, managed=True
        )
    # A model server set up in Settings counts just as a ChatGPT sign-in does.
    saved = _provider_row(ctx)
    if saved.get("provider") in CLI_PROVIDERS:
        # Whether it's signed in is on Settings › Models, from the CLI itself.
        return ModelStatus(connected=True, selected_model=saved.get("model"), login=login)
    if saved.get("provider") == "litellm":
        ready = bool(saved.get("base_url") and saved.get("model") and litellm_key(ctx))
        return ModelStatus(connected=ready, selected_model=saved.get("model"), login=login)
    tokens = _stored_tokens(ctx)
    if tokens is None:
        return ModelStatus(connected=False, login=login)
    return ModelStatus(
        connected=True,
        account_email=account_email(tokens.access_token),
        plan=plan_type(tokens.access_token),
        selected_model=_selected(ctx),
        login=login,
    )


def _poll_login(
    ctx: Context, client: ChatGptClient, stop: threading.Event, code: DeviceCode
) -> None:
    deadline = time.monotonic() + ctx.config.chatgpt.login_timeout_seconds
    failure: str
    try:
        while time.monotonic() < deadline:
            if stop.wait(code.interval):
                return
            tokens = client.poll_device_code(code)
            if tokens is None:
                continue
            if stop.is_set():
                return
            secret_store(ctx.config.secrets_test_file).set(TOKENS, tokens.to_json())
            with _login_lock:
                _login.state = ModelLogin(state="idle")
                _login.stop = None
            _announce(ctx, "connected")
            return
        failure = "The sign-in code expired. Start again to get a new one."
    except ChatGptError as error:
        failure = str(error)
    except Exception:
        log.exception("chatgpt_login_failed")
        failure = "Sign-in hit a problem. Try again."
    if stop.is_set():
        return
    with _login_lock:
        _login.state = ModelLogin(state="failed", error=failure)
        _login.stop = None
    _announce(ctx, "login_failed")


def chatgpt_events(ctx: Context, body: dict[str, Any]) -> Iterator[dict[str, Any]]:
    """ChatGPT's reply as it arrives. A rejected token is renewed once, before anything streams."""
    client = ChatGptClient(ctx.config.chatgpt)

    def access_token(*, force: bool = False) -> str:
        try:
            return _fresh_tokens(ctx, client, force=force).access_token
        except CommandError as error:
            raise SignInRequired(error.message) from error

    stream = client.stream_events(access_token(), body)
    try:
        first = next(stream, None)
    except SignInRequired:
        stream = client.stream_events(access_token(force=True), body)
        try:
            first = next(stream, None)
        except SignInRequired:
            _sign_in_ended(ctx)
            raise
    if first is not None:
        yield first
        yield from stream


@dataclass(frozen=True)
class ActiveModel:
    provider: str
    model: str | None
    base_url: str | None
    supports_tools: bool


def saved_effort(ctx: Context) -> str | None:
    """The thinking level chosen for the default model in Settings, if one was."""
    effort = _provider_row(ctx).get("effort")
    return str(effort) if effort else None


def _provider_row(ctx: Context) -> dict[str, Any]:
    rows = ctx.bus.db.fetch_all("SELECT value FROM model_provider_settings")
    return json.loads(rows[0]["value"]) if rows else {"provider": "chatgpt"}


def makes_pictures(ctx: Context) -> bool:
    """Only the ChatGPT sign-in makes pictures, and only where it's the model in use."""
    return active_settings(ctx).provider == "chatgpt" and _stored_tokens(ctx) is not None


def chatgpt_model(ctx: Context) -> str | None:
    """The ChatGPT model picked, whatever the default provider is."""
    return _selected(ctx)


def active_settings(ctx: Context) -> ActiveModel:
    raw = _provider_row(ctx)
    if system := ctx.config.system_model:
        # The company's server is the default unless another provider was made the default here.
        chosen = raw.get(COMPANY_DEFAULT)
        if chosen == "chatgpt":
            return ActiveModel("chatgpt", _selected(ctx), None, True)
        if chosen in CLI_PROVIDERS:
            return ActiveModel(chosen, raw.get(COMPANY_MODEL), None, False)
        return ActiveModel(
            "litellm", _system_selected(ctx, system), system.base_url, system.supports_tools
        )
    provider = raw.get("provider", "chatgpt")
    if provider == "litellm":
        return ActiveModel(
            "litellm", raw.get("model"), raw.get("base_url"), bool(raw.get("supports_tools"))
        )
    if provider in CLI_PROVIDERS:
        return ActiveModel(provider, raw.get("model"), None, False)
    return ActiveModel("chatgpt", _selected(ctx), None, True)


# Claude Code and Gemini, run as the person signed in to them (claude_cli.py, gemini_api.py).
CLI_PROVIDERS = ("claude-cli", "gemini")
# With a company server, the provider made the default over it here, and that provider's model.
# Kept apart from the hand-set server's fields so taking the company server away changes nothing.
COMPANY_DEFAULT, COMPANY_MODEL = "company_default", "company_model"


def litellm_url(ctx: Context) -> str | None:
    """The internal server's address as saved, even while another provider is the default."""
    if system := ctx.config.system_model:
        return system.base_url
    value = _provider_row(ctx).get("base_url")
    return str(value) if value else None


def litellm_tools(ctx: Context) -> bool:
    if system := ctx.config.system_model:
        return system.supports_tools
    return bool(_provider_row(ctx).get("supports_tools"))


def litellm_key(ctx: Context) -> str | None:
    if system := ctx.config.system_model:
        return system.api_key
    return secret_store(ctx.config.secrets_test_file).get(LITELLM_KEY)


def _save_provider(ctx: Context, values: dict[str, Any]) -> None:
    with ctx.bus.unit_of_work() as work:
        work.tx.execute(
            "INSERT INTO model_provider_settings (id, value) VALUES (1, ?)"
            " ON CONFLICT (id) DO UPDATE SET value = excluded.value",
            (json.dumps(values),),
        )
        work.emit(
            "models.changed",
            ModelsChanged(change="selected").model_dump(),
            source=models_module.name,
            trace_id=ctx.trace_id,
        )


def _provider_view(ctx: Context) -> ModelProviderView:
    raw = _provider_row(ctx)
    return ModelProviderView(
        provider=raw.get("provider", "chatgpt"),
        base_url=raw.get("base_url"),
        model=raw.get("model"),
        supports_tools=bool(raw.get("supports_tools")),
        has_key=litellm_key(ctx) is not None,
    )


@models_module.query("models.provider")
def get_provider(query: GetModelProvider, ctx: Context) -> ModelProviderView:
    return _provider_view(ctx)


@models_module.command("models.provider.save")
def save_provider(command: SaveModelProvider, ctx: Context) -> ModelProviderView:
    address = command.base_url if command.provider == "litellm" else None
    if address and urlparse(address).scheme not in {"http", "https"}:
        raise CommandError(
            "models.bad_address", "Use an http:// or https:// address for the model server.", 422
        )
    if command.api_key:
        secret_store(ctx.config.secrets_test_file).set(LITELLM_KEY, command.api_key)
    _save_provider(
        ctx,
        {
            **_provider_row(ctx),
            "provider": command.provider,
            "base_url": command.base_url,
            "model": command.model,
            "supports_tools": command.supports_tools,
        },
    )
    _announce(ctx, "connected")
    return _provider_view(ctx)


@models_module.command("models.provider.listModels")
def list_provider_models(command: ListProviderModels, ctx: Context) -> AvailableModels:
    key = command.api_key or litellm_key(ctx)
    if not key:
        raise CommandError("models.no_key", "Enter the API key first.", 422)
    names = _names_from_server(command.base_url, key, ctx.config.network_check_timeout_seconds)
    return AvailableModels(models=[AvailableModel(id=name, name=name) for name in names])


@models_module.query("models.status")
def get_status(query: GetModelStatus, ctx: Context) -> ModelStatus:
    return _status(ctx)


@models_module.command("models.login.start")
def start_login(command: StartModelLogin, ctx: Context) -> ModelStatus:
    client = ChatGptClient(ctx.config.chatgpt)
    with _login_lock:
        waiting = _login.state.state == "waiting"
    if waiting:
        return _status(ctx)
    try:
        code = client.request_device_code()
    except ChatGptError as error:
        with _login_lock:
            _login.state = ModelLogin(state="failed", error=str(error))
        _announce(ctx, "login_failed")
        return _status(ctx)
    stop = threading.Event()
    with _login_lock:
        _login.state = ModelLogin(
            state="waiting", user_code=code.user_code, verification_url=client.verification_url
        )
        _login.stop = stop
    threading.Thread(target=_poll_login, args=(ctx, client, stop, code), daemon=True).start()
    _announce(ctx, "login_started")
    return _status(ctx)


@models_module.command("models.login.cancel")
def cancel_login(command: CancelModelLogin, ctx: Context) -> ModelStatus:
    reset_login()
    _announce(ctx, "login_cancelled")
    return _status(ctx)


@models_module.command("models.disconnect")
def disconnect(command: DisconnectModel, ctx: Context) -> ModelStatus:
    reset_login()
    _forget_tokens(ctx)
    with ctx.bus.unit_of_work() as work:
        work.tx.execute("DELETE FROM model_selection WHERE provider = ?", ("chatgpt",))
        work.emit(
            "models.changed",
            ModelsChanged(change="disconnected").model_dump(),
            source=models_module.name,
            trace_id=ctx.trace_id,
        )
    return _status(ctx)


def _forget(ctx: Context) -> None:
    store = secret_store(ctx.config.secrets_test_file)
    store.delete(TOKENS)
    store.delete(LITELLM_KEY)


models_module.on_reset.append(_forget)


@models_module.query("models.list")
def list_models(query: ListModels, ctx: Context) -> AvailableModels:
    if system := ctx.config.system_model:
        names = _system_names(ctx, system)
        return AvailableModels(models=[AvailableModel(id=n, name=n) for n in names])
    pairs = _with_token(ctx, lambda client, token: client.list_models(token))
    return AvailableModels(models=[AvailableModel(id=i, name=n) for i, n in pairs])


@models_module.command("models.select")
def select_model(command: SelectModel, ctx: Context) -> ModelStatus:
    if system := ctx.config.system_model:
        offered = set(_system_names(ctx, system))
    else:
        pairs = _with_token(ctx, lambda client, token: client.list_models(token))
        offered = {model_id for model_id, _ in pairs}
    if command.model not in offered:
        raise CommandError("models.not_available", "Your plan doesn't offer that model.", 422)
    _remember(ctx, SYSTEM_PROVIDER if ctx.config.system_model else "chatgpt", command.model)
    return _status(ctx)


def _remember(ctx: Context, provider: str, model: str) -> None:
    with ctx.bus.unit_of_work() as work:
        work.tx.execute(
            "INSERT INTO model_selection (provider, model) VALUES (?, ?)"
            " ON CONFLICT (provider) DO UPDATE SET model = excluded.model",
            (provider, model),
        )
        work.emit(
            "models.changed",
            ModelsChanged(change="selected").model_dump(),
            source=models_module.name,
            trace_id=ctx.trace_id,
        )


def _test_system_model(ctx: Context, system: SystemModel, prompt: str) -> ModelReply:
    model = _system_selected(ctx, system)
    if model is None:
        raise CommandError("models.none_selected", "Choose a model first.", 409)
    try:
        response = httpx.post(
            f"{system.base_url}/chat/completions",
            headers={"Authorization": f"Bearer {system.api_key}"},
            json={"model": model, "messages": [{"role": "user", "content": prompt}]},
            timeout=model_timeout(ctx.config.chatgpt),
        )
        response.raise_for_status()
        text = str(response.json()["choices"][0]["message"]["content"] or "")
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as error:
        raise CommandError(
            "models.unavailable", "The model server didn't answer. Try again.", 502
        ) from error
    if not text.strip():
        raise CommandError("models.empty_reply", "The model sent an empty reply. Try again.", 502)
    return ModelReply(model=model, text=text)


@models_module.command("models.test")
def test_model(command: TestModel, ctx: Context) -> ModelReply:
    """Sends only the text the user typed. Mail and files never reach this."""
    if command.model:
        return _test_any(ctx, command.model, command.prompt)
    if (system := ctx.config.system_model) and active_settings(ctx).provider == "litellm":
        return _test_system_model(ctx, system, command.prompt)
    if ctx.config.system_model or _provider_row(ctx).get("provider") in (*CLI_PROVIDERS, "litellm"):
        return _test_any(ctx, None, command.prompt)
    model = _selected(ctx)
    if model is None:
        raise CommandError("models.none_selected", "Choose a model first.", 409)

    def call(client: ChatGptClient, token: str) -> str:
        parts = client.stream_reply(
            token, model, ctx.config.chatgpt.test_instructions, command.prompt
        )
        return "".join(parts)

    text = _with_token(ctx, call)
    if not text.strip():
        raise CommandError("models.empty_reply", "ChatGPT sent an empty reply. Try again.", 502)
    return ModelReply(model=model, text=text)


def _test_any(ctx: Context, model: str | None, prompt: str) -> ModelReply:
    """A test through the same door the agents use, to any provider: only the typed text is sent."""
    from nexusai.modules.agent import gateway, providers

    provider, name = gateway.route(ctx, model)
    request = providers.ModelRequest(
        name, ctx.config.chatgpt.test_instructions, [providers.Message("user", prompt)], []
    )
    try:
        text = "".join(
            chunk.text
            for chunk in provider.stream(request)
            if isinstance(chunk, providers.TextChunk)
        )
    except providers.ModelNotConfigured as error:
        raise CommandError("models.sign_in_required", str(error), 401) from error
    except providers.ModelRateLimited as error:
        raise CommandError("models.rate_limited", str(error), 429) from error
    except (providers.ModelUnavailable, providers.ModelResponseInvalid) as error:
        raise CommandError("models.unavailable", str(error), 502) from error
    if not text.strip():
        raise CommandError("models.empty_reply", "The model sent an empty reply. Try again.", 502)
    return ModelReply(model=name, text=text)


# What Claude Code takes as --model: the latest of each, by Anthropic's short names.
CLAUDE_MODELS = (("opus", "Opus"), ("sonnet", "Sonnet"), ("haiku", "Haiku"), ("fable", "Fable"))


def _cli_models(
    provider: str, names: tuple[tuple[str, str], ...] | list[tuple[str, str]]
) -> list[AvailableModel]:
    return [
        AvailableModel(id=f"{provider}/{model}" if model else provider, name=label)
        for model, label in names
    ]


def _with_efforts(ctx: Context, row: ProviderRow) -> ProviderRow:
    """Each model's thinking levels in its provider's words, and the one a chat starts on."""
    from nexusai.modules.agent import gemini_api
    from nexusai.modules.agent.providers import DEFAULT_EFFORT, EFFORT_LEVELS

    levels = list(EFFORT_LEVELS.get(row.id, ()))
    first = ctx.config.gemini_effort if row.id == "gemini" else None
    if row.id == active_settings(ctx).provider:
        first = saved_effort(ctx) or first

    def of(model: AvailableModel) -> list[str]:
        if row.id != "gemini":
            return levels
        name = gemini_api.model_of(model.id, gemini_api.chosen_default(ctx))
        return list(gemini_api.levels_of(name))

    return row.model_copy(
        update={
            "models": [m.model_copy(update={"efforts": of(m)}) for m in row.models],
            # An internal server is sent none unless one is picked, so none shows as chosen.
            "default_effort": ((first or DEFAULT_EFFORT) if row.id != "litellm" else first)
            if levels
            else None,
        }
    )


def _chatgpt_row(ctx: Context) -> ProviderRow:
    tokens = _stored_tokens(ctx)
    if tokens is None:
        return ProviderRow(id="chatgpt", state="signed_out")
    detail = " · ".join(
        part
        for part in (account_email(tokens.access_token), plan_type(tokens.access_token))
        if part
    )
    try:
        pairs = _with_token(ctx, lambda client, token: client.list_models(token))
    except CommandError:
        pairs = []
    models = [AvailableModel(id=f"chatgpt/{i}", name=n) for i, n in pairs]
    # A choice the plan no longer lists still shows, so it isn't silently blank.
    chosen = _selected(ctx)
    if chosen and not any(model.id == f"chatgpt/{chosen}" for model in models):
        models.append(AvailableModel(id=f"chatgpt/{chosen}", name=f"{chosen} (no longer offered)"))
    return ProviderRow(id="chatgpt", state="ready", detail=detail or None, models=models)


def _litellm_row(ctx: Context) -> ProviderRow:
    raw = _provider_row(ctx)
    url, model = raw.get("base_url"), raw.get("model") if raw.get("provider") == "litellm" else None
    model = model or raw.get("litellm_model")
    if not url or not litellm_key(ctx) or not model:
        return ProviderRow(id="litellm", state="not_set_up", detail=url or None)
    return ProviderRow(
        id="litellm",
        state="ready",
        detail=urlparse(url).netloc or url,
        models=[AvailableModel(id=f"litellm/{model}", name=model)],
    )


def _company_row(ctx: Context, system: SystemModel) -> ProviderRow:
    """The company's server: always set up, its models as listed. Its address isn't shown."""
    try:
        names = _system_names(ctx, system)
    except CommandError:
        chosen = _system_selected(ctx, system)
        names = [chosen] if chosen else []
    return ProviderRow(
        id="litellm",
        state="ready",
        models=[AvailableModel(id=f"litellm/{name}", name=name) for name in names],
    )


@models_module.query("models.providers")
def get_providers(query: GetProviders, ctx: Context) -> ProviderList:
    return _providers(ctx)


def _providers(ctx: Context) -> ProviderList:
    """Every provider on Settings › Models with whether it can be used now. Claude Code's sign-in
    is read from `claude auth status`, which costs nothing; Gemini's from the sign-in kept here."""
    from nexusai.modules.agent import claude_cli, cli_sign_in, gemini_api

    system = ctx.config.system_model

    def signing(provider: str) -> CliSignIn | None:
        found = cli_sign_in.state(provider)
        if found is None:
            return None
        return CliSignIn(
            state=found.state, url=found.url, error=found.error, asks_code=found.asks_code
        )

    claude_state, claude_detail = claude_cli.sign_in_state(ctx)
    gemini_ready = gemini_api.signed_in(ctx)
    active = active_settings(ctx)
    default_model: str | None
    if active.provider in CLI_PROVIDERS:
        default_model = f"{active.provider}/{active.model}" if active.model else active.provider
    else:
        default_model = f"{active.provider}/{active.model}" if active.model else None
    return ProviderList(
        providers=[
            _with_efforts(ctx, row)
            for row in [
                _chatgpt_row(ctx),
                ProviderRow(
                    id="claude-cli",
                    state=claude_state,
                    detail=claude_detail,
                    models=_cli_models("claude-cli", CLAUDE_MODELS)
                    if claude_state == "ready"
                    else [],
                    sign_in=signing("claude-cli"),
                ),
                ProviderRow(
                    id="gemini",
                    state="ready" if gemini_ready else "signed_out",
                    models=_cli_models("gemini", gemini_api.models(ctx)) if gemini_ready else [],
                    sign_in=signing("gemini"),
                ),
                _company_row(ctx, system) if system else _litellm_row(ctx),
            ]
        ],
        default_provider=active.provider,
        default_model=default_model,
        managed=system is not None,
    )


@models_module.command("models.default.save")
def save_default(command: SaveDefaultModel, ctx: Context) -> ProviderList:
    """Makes one provider, and one of its models, the default for every agent not set to another."""
    raw = {**_provider_row(ctx), "effort": command.effort}
    if system := ctx.config.system_model:
        _default_over_company(ctx, system, raw, command)
        _announce(ctx, "selected")
        return _providers(ctx)
    if command.provider == "chatgpt":
        if command.model:
            select_model(SelectModel(model=command.model), ctx)
        _save_provider(ctx, {**raw, "provider": "chatgpt"})
    elif command.provider == "litellm":
        model = command.model or raw.get("litellm_model") or raw.get("model")
        if not raw.get("base_url") or not litellm_key(ctx) or not model:
            raise CommandError(
                "models.not_set_up", "Set up the internal server first: its address and key.", 409
            )
        _save_provider(ctx, {**raw, "provider": "litellm", "model": model})
    else:
        # The internal server's model is kept, so going back to it needs no setting up again.
        keep = {"litellm_model": raw.get("model")} if raw.get("provider") == "litellm" else {}
        _save_provider(ctx, {**raw, **keep, "provider": command.provider, "model": command.model})
    _announce(ctx, "selected")
    return _providers(ctx)


def _default_over_company(
    ctx: Context, system: SystemModel, raw: dict[str, Any], command: SaveDefaultModel
) -> None:
    """With a company server, any provider can still be the default; the server stays as set."""
    if command.provider == "litellm":
        if command.model:
            if command.model not in _system_names(ctx, system):
                raise CommandError("models.not_available", "The server doesn't offer that.", 422)
            _remember(ctx, SYSTEM_PROVIDER, command.model)
        values = {key: raw[key] for key in raw if key not in (COMPANY_DEFAULT, COMPANY_MODEL)}
        _save_provider(ctx, values)
        return
    if command.provider == "chatgpt" and command.model:
        pairs = _with_token(ctx, lambda client, token: client.list_models(token))
        if command.model not in {model_id for model_id, _ in pairs}:
            raise CommandError("models.not_available", "Your plan doesn't offer that model.", 422)
        _remember(ctx, "chatgpt", command.model)
    _save_provider(ctx, {**raw, COMPANY_DEFAULT: command.provider, COMPANY_MODEL: command.model})


@models_module.command("models.cli.signIn")
def start_cli_sign_in(command: StartCliSignIn, ctx: Context) -> ProviderList:
    """Starts Claude Code's or Gemini's sign-in, with the company's SSO; the page shows the link
    and updates when it ends."""
    from nexusai.modules.agent import cli_sign_in

    cli_sign_in.start(ctx, command.provider, lambda: _announce(ctx, "connected"))
    return _providers(ctx)


@models_module.command("models.cli.code")
def send_cli_code(command: SendCliCode, ctx: Context) -> ProviderList:
    from nexusai.modules.agent import cli_sign_in

    cli_sign_in.send_code(ctx, command.provider, command.code)
    return _providers(ctx)


@models_module.command("models.cli.cancel")
def cancel_cli_sign_in(command: CancelCliSignIn, ctx: Context) -> ProviderList:
    from nexusai.modules.agent import cli_sign_in

    cli_sign_in.cancel(command.provider)
    return _providers(ctx)


@models_module.command("models.cli.signOut")
def sign_out_cli(command: SignOutCli, ctx: Context) -> ProviderList:
    from nexusai.modules.agent import cli_sign_in

    cli_sign_in.sign_out(ctx, command.provider)
    _announce(ctx, "disconnected")
    return _providers(ctx)


@models_module.command("models.cli.terminal")
def open_cli_terminal(command: OpenCliTerminal, ctx: Context) -> ProviderList:
    from nexusai.modules.agent import cli_sign_in

    cli_sign_in.open_terminal(command.provider)
    return _providers(ctx)
