"""Gemini straight from Google's Code Assist service, the one Gemini CLI itself calls, without the
CLI (which NexusAI no longer uses, 2026-12-09). Chosen by model name: `gemini` for the default, or
`gemini/<model>`. Setup: docs/GEMINI.md.

Read from Gemini CLI's own source (packages/core/src/code_assist, 2026-12-09):

- **Sign-in:** Google's sign-in with Gemini CLI's app id and its "secret", which Google says an
  installed app can't keep secret (oauth2.ts). They're public in Gemini CLI's source, but kept out
  of this repository (a secret scanner stops them): the company's .env gives them as
  NEXUSAI_GEMINI_CLIENT_ID and NEXUSAI_GEMINI_CLIENT_SECRET. The sign-in itself, "paste a code": the
  page at codeassist.google.com/authcode shows a code, which is pasted on the Gemini row in
  Settings › Models. NexusAI keeps the renewable sign-in with its other secrets, like ChatGPT's.
- **Setup, once:** `loadCodeAssist` says the plan (tier) and project; `onboardUser` sets the
  account up when it has none yet. A Standard or Enterprise licence needs the company's Google
  Cloud project (`NEXUSAI_GEMINI_PROJECT`). Google no longer serves the free plan to apps other
  than its own (UNSUPPORTED_CLIENT), so this is for a licensed account.
- **Each call:** `streamGenerateContent?alt=sse` with `{model, project, request}`, where `request`
  is the ordinary Gemini request: instructions, contents, tools (JSON Schema), thinking.

Each call's full usage (prompt, answer, thinking and cached tokens, and how full the context
window is) goes to the log as `gemini_usage`.
"""

import base64
import hashlib
import json
import re
import secrets
import threading
import time
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode

import httpx
import structlog

from nexusai import __version__
from nexusai.kernel.module import Context
from nexusai.kernel.secrets import secret_store
from nexusai.modules.agent.providers import (
    CONTEXT_HELP,
    DEFAULT_EFFORT,
    Chunk,
    Message,
    ModelContextExceeded,
    ModelFlagged,
    ModelNotConfigured,
    ModelRateLimited,
    ModelRequest,
    ModelServerError,
    ModelUnavailable,
    ReasoningChunk,
    TextChunk,
    ToolCall,
    Usage,
)
from nexusai.modules.models.chatgpt import DROPPED

log = structlog.get_logger()

SERVICE = "https://cloudcode-pa.googleapis.com/v1internal"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"  # noqa: S105 - an address, not a secret
REDIRECT = "https://codeassist.google.com/authcode"
SCOPE = " ".join(
    [
        "https://www.googleapis.com/auth/cloud-platform",
        "https://www.googleapis.com/auth/userinfo.email",
        "https://www.googleapis.com/auth/userinfo.profile",
    ]
)
TOKENS = "gemini.tokens"
# The CLI's own default model when none is chosen.
DEFAULT_MODEL = "gemini-3.8-flash"
# Every Gemini model Code Assist serves takes about a million tokens of input.
CONTEXT_WINDOW = 1_048_576
METADATA = {
    "ideType": "IDE_UNSPECIFIED",
    "platform": "PLATFORM_UNSPECIFIED",
    "pluginType": "GEMINI",
}
# Sent back with a function call whose signature wasn't kept (an earlier run of the backend), so
# Gemini 3 accepts the call instead of refusing the whole request (Gemini API docs).
SKIP_SIGNATURE = "skip_thought_signature_validator"
TIMEOUT = httpx.Timeout(300, connect=15)

PREFIX = "gemini"
# Gemini 3 takes a thinking level, 2.5 a budget in tokens.
LEVELS = {"minimal": "MINIMAL", "low": "LOW", "medium": "MEDIUM", "high": "HIGH", "xhigh": "HIGH"}
BUDGETS = {"minimal": 512, "low": 1024, "medium": 8192, "high": 24576, "xhigh": 32768}

# Tests swap in a fake Google.
transport: httpx.BaseTransport | None = None


def wanted(model: str) -> bool:
    return model == PREFIX or model.startswith(f"{PREFIX}/")


def chosen_default(ctx: Context) -> str:
    """The first model NEXUSAI_GEMINI_MODELS names, else the built-in pair's first."""
    return ctx.config.gemini_models[0]


def models(ctx: Context) -> list[tuple[str, str]]:
    """(id, name) of each model offered, the default ("") first: `gemini-3.1-pro-preview` shows
    as "3.1 Pro Preview", since the provider's name already says Gemini."""
    names = ctx.config.gemini_models
    return [("", _label(names[0])), *((name, _label(name)) for name in names[1:])]


def _label(model: str) -> str:
    words = model.removeprefix("gemini-").split("-")
    return " ".join(word if word[:1].isdigit() else word.capitalize() for word in words)


def levels_of(model: str) -> tuple[str, ...]:
    """The thinking levels a Gemini model takes, as Google lists them: Pro no minimal, Flash all."""
    return ("low", "medium", "high") if "-pro" in model else ("minimal", "low", "medium", "high")


def fit(model: str, effort: str) -> str:
    """The level nearest to `effort` that `model` takes, so a default never gets a call refused."""
    levels = levels_of(model)
    if effort in levels or effort not in LEVELS:
        return effort
    order = list(LEVELS)
    return min(levels, key=lambda level: abs(order.index(level) - order.index(effort)))


def _key(request: ModelRequest) -> str:
    if request.thread:
        return request.thread
    first = request.messages[0].text if request.messages else ""
    return hashlib.sha256(f"{request.instructions}\n{first}".encode()).hexdigest()


def _http(ctx: Context, model: str = DEFAULT_MODEL) -> httpx.Client:
    # The company network inspects TLS with its own certificate, which Python doesn't trust.
    return httpx.Client(
        timeout=TIMEOUT,
        transport=transport,
        headers={"User-Agent": user_agent(ctx, model)},
        verify=False,  # noqa: S501 - the company's TLS inspection (2026-12-09)
    )


def user_agent(ctx: Context, model: str) -> str:
    """NexusAI's own name, unless the company set NEXUSAI_GEMINI_USER_AGENT: the interim setup its
    IT and Google agreed (2026-12-09, until Antigravity's API) has these calls named as Gemini
    CLI's, so neither side handles them apart. `{model}` becomes the model, as the CLI's does."""
    chosen = ctx.config.gemini_user_agent
    return chosen.replace("{model}", model) if chosen else f"NexusAI/{__version__}"


# --- Sign-in ---------------------------------------------------------------------------------


@dataclass
class Pending:
    verifier: str
    url: str


def _app(ctx: Context) -> tuple[str, str]:
    """The sign-in app's id and secret, from .env."""
    config = ctx.config
    if not config.gemini_client_id or not config.gemini_client_secret:
        raise ModelNotConfigured(
            "Gemini directly needs NEXUSAI_GEMINI_CLIENT_ID and NEXUSAI_GEMINI_CLIENT_SECRET in"
            " .env: Gemini CLI's sign-in app, OAUTH_CLIENT_ID and OAUTH_CLIENT_SECRET in its"
            " source (packages/core/src/code_assist/oauth2.ts)."
        )
    return config.gemini_client_id, config.gemini_client_secret


def sign_in_link(ctx: Context) -> Pending:
    """The link to Google's sign-in, and what's needed to turn its code into a sign-in."""
    client_id, _ = _app(ctx)
    verifier = _b64(secrets.token_bytes(32))
    challenge = _b64(hashlib.sha256(verifier.encode()).digest())
    query = {
        "client_id": client_id,
        "redirect_uri": REDIRECT,
        "response_type": "code",
        "scope": SCOPE,
        "access_type": "offline",
        "prompt": "consent",
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "state": secrets.token_hex(16),
    }
    return Pending(verifier, f"{AUTH_URL}?{urlencode(query)}")


def finish_sign_in(ctx: Context, pending: Pending, code: str) -> str:
    """Turns the pasted code into a kept sign-in and sets the account up. Returns a few words on
    the plan and project; raises ModelNotConfigured with Google's reason when it can't."""
    client_id, client_secret = _app(ctx)
    with _http(ctx) as http:
        response = http.post(
            TOKEN_URL,
            data={
                "code": code.strip(),
                "client_id": client_id,
                "client_secret": client_secret,
                "redirect_uri": REDIRECT,
                "grant_type": "authorization_code",
                "code_verifier": pending.verifier,
            },
        )
    if response.status_code != 200:
        raise ModelNotConfigured(
            f"Google didn't accept that code ({_oauth_reason(response)}). Copy the whole code"
            " from the page and paste it again, or start the sign-in again."
        )
    tokens = response.json()
    if not tokens.get("refresh_token"):
        raise ModelNotConfigured("Google signed in without a renewable sign-in. Try again.")
    _save(ctx, tokens["refresh_token"], tokens["access_token"], tokens.get("expires_in"))
    forget()
    try:
        found = setup(ctx)
    except ModelNotConfigured:
        _forget_tokens(ctx)
        raise
    return found.describe()


def signed_in(ctx: Context) -> bool:
    return bool(secret_store(ctx.config.secrets_test_file).get(TOKENS))


def sign_out(ctx: Context) -> None:
    _forget_tokens(ctx)
    forget()


def _save(ctx: Context, refresh: str, access: str, expires_in: Any) -> None:
    value = {
        "refresh_token": refresh,
        "access_token": access,
        "expires_at": time.time() + float(expires_in or 3600),
    }
    secret_store(ctx.config.secrets_test_file).set(TOKENS, json.dumps(value))


def _forget_tokens(ctx: Context) -> None:
    secret_store(ctx.config.secrets_test_file).delete(TOKENS)


_token_lock = threading.Lock()


def _token(ctx: Context, *, renew: bool = False) -> str:
    """A usable access token, renewed when it is about to end (or Google said it had)."""
    with _token_lock:
        raw = secret_store(ctx.config.secrets_test_file).get(TOKENS)
        if not raw:
            raise ModelNotConfigured(NOT_SIGNED_IN)
        saved = json.loads(raw)
        if not renew and saved.get("expires_at", 0) - 60 > time.time():
            return str(saved["access_token"])
        client_id, client_secret = _app(ctx)
        with _http(ctx) as http:
            response = http.post(
                TOKEN_URL,
                data={
                    "refresh_token": saved["refresh_token"],
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "grant_type": "refresh_token",
                },
            )
        if response.status_code in (400, 401):
            _forget_tokens(ctx)
            raise ModelNotConfigured(
                f"The Google sign-in has ended ({_oauth_reason(response)}). {NOT_SIGNED_IN}"
            )
        if response.status_code != 200:
            raise ModelUnavailable(
                f"Couldn't renew the Google sign-in (HTTP {response.status_code})."
            )
        fresh = response.json()
        _save(
            ctx,
            fresh.get("refresh_token") or saved["refresh_token"],
            fresh["access_token"],
            fresh.get("expires_in"),
        )
        return str(fresh["access_token"])


NOT_SIGNED_IN = (
    "Gemini isn't signed in. The person signs in with Sign in on Gemini's row in Settings › Models"
    " (/settings?section=models)."
)


# --- Talking to the service --------------------------------------------------------------------


def _call(ctx: Context, method: str, body: dict[str, Any]) -> dict[str, Any]:
    """One request to the service, renewing the sign-in once if Google says it has ended."""
    with _http(ctx) as http:
        for attempt in (0, 1):
            response = http.post(
                f"{SERVICE}:{method}",
                json=body,
                headers={"Authorization": f"Bearer {_token(ctx, renew=attempt == 1)}"},
            )
            if response.status_code == 401 and attempt == 0:
                continue
            if response.status_code != 200:
                raise _failure(response.status_code, response.text)
            result: dict[str, Any] = response.json()
            return result
    raise AssertionError("unreachable")


@dataclass
class Setup:
    project: str
    tier: str
    tier_name: str

    def describe(self) -> str:
        return f"{self.tier_name or self.tier} · {self.project}"


_setup: Setup | None = None
_setup_lock = threading.Lock()


def forget() -> None:
    """After a sign-in or sign-out, the account's setup is asked again."""
    global _setup
    with _setup_lock:
        _setup = None


def setup(ctx: Context) -> Setup:
    """The account's plan and project, asked once per run of the backend, as Gemini CLI does
    (setup.ts): load, and onboard when the account isn't set up yet."""
    global _setup
    with _setup_lock:
        if _setup is not None:
            return _setup
        project = ctx.config.gemini_project
        if project and project.isdigit():
            raise ModelNotConfigured(
                f"NEXUSAI_GEMINI_PROJECT is {project}, a project number. Google wants the"
                " project ID, the name like my-project-123."
            )
        load = _call(
            ctx,
            "loadCodeAssist",
            {"cloudaicompanionProject": project, "metadata": {**METADATA, "duetProject": project}},
        )
        current = load.get("paidTier") or load.get("currentTier")
        if current:
            found = load.get("cloudaicompanionProject") or project
            if not found:
                raise ModelNotConfigured(_needs_project(load))
            _setup = Setup(str(found), str(current.get("id") or ""), str(current.get("name") or ""))
            return _setup
        tier = next((t for t in load.get("allowedTiers") or [] if t.get("isDefault")), None)
        if tier is None:
            raise ModelNotConfigured(_needs_project(load))
        free = tier.get("id") == "free-tier"
        body = {
            "tierId": tier.get("id"),
            "cloudaicompanionProject": None if free else project,
            "metadata": METADATA if free else {**METADATA, "duetProject": project},
        }
        done = _call(ctx, "onboardUser", body)
        for _ in range(24):  # Google sets an account up within a few seconds; two minutes at most
            if done.get("done"):
                break
            time.sleep(5)
            done = _call(ctx, "onboardUser", body)
        found = ((done.get("response") or {}).get("cloudaicompanionProject") or {}).get("id")
        found = found or project
        if not found:
            raise ModelNotConfigured(_needs_project(load))
        _setup = Setup(str(found), str(tier.get("id") or ""), str(tier.get("name") or ""))
        return _setup


def _needs_project(load: dict[str, Any]) -> str:
    reasons = [
        str(t.get("reasonMessage"))
        for t in load.get("ineligibleTiers") or []
        if t.get("reasonMessage")
    ]
    why = f" Google says: {' '.join(reasons)}" if reasons else ""
    return (
        "This Google account needs its company's Google Cloud project: set NEXUSAI_GEMINI_PROJECT"
        f" to the project ID and sign in again.{why}"
    )


# --- Errors ------------------------------------------------------------------------------------


def _failure(status: int, body: str) -> Exception:
    """Google's own words for what went wrong, as the error the gateway knows."""
    try:
        error = json.loads(body).get("error") or {}
    except ValueError, AttributeError:
        error = {}
    if isinstance(error, list):  # a stream's error comes as a list of one
        error = (error[0] if error else {}).get("error") or {}
    message = str(error.get("message") or body[:300] or f"HTTP {status}")
    details = error.get("details") or []
    reasons = {d.get("reason") for d in details if isinstance(d, dict)}
    meta = next((d.get("metadata") or {} for d in details if d.get("reason")), {})
    said = f"Google says ({status}): {message}"
    if status == 401:
        return ModelNotConfigured(f"{said} {NOT_SIGNED_IN}")
    if "VALIDATION_REQUIRED" in reasons:
        link = meta.get("validation_url")
        return ModelNotConfigured(
            "Google wants the person to verify their account before Gemini answers"
            + (f": they open {link} and follow the steps." if link else ".")
        )
    if status == 403:
        return ModelNotConfigured(
            f"{said} The Google account needs a Gemini Code Assist licence, and"
            " NEXUSAI_GEMINI_PROJECT set to its company's project."
        )
    if status == 429:
        return ModelRateLimited(f"Gemini's quota is used up for now. {said}", _retry_after(details))
    if status == 400 and re.search(r"token count|exceeds the maximum|too long", message, re.I):
        return ModelContextExceeded(CONTEXT_HELP)
    return ModelServerError(said) if status >= 500 else ModelUnavailable(said)


def _retry_after(details: list[Any]) -> float | None:
    for detail in details:
        delay = detail.get("retryDelay") if isinstance(detail, dict) else None
        if isinstance(delay, str) and delay.endswith("s"):
            try:
                return float(delay[:-1])
            except ValueError:
                return None
    return None


def _oauth_reason(response: httpx.Response) -> str:
    try:
        data = response.json()
        return str(data.get("error_description") or data.get("error") or response.status_code)
    except ValueError:
        return f"HTTP {response.status_code}"


# --- The provider ------------------------------------------------------------------------------

# Gemini 3 must get back the signature of each function call it made; kept by call id.
_signatures: dict[str, str] = {}
SIGNATURES_KEPT = 2000
CARRY_ON = "Carry on."


def model_of(name: str, default: str | None = None) -> str:
    _, _, model = name.partition("/")
    return model or default or DEFAULT_MODEL


def _contents(messages: list[Message], model: str = DEFAULT_MODEL) -> list[dict[str, Any]]:
    """Our conversation as Gemini's: the assistant is `model`, tool results go back as the user's
    `functionResponse` parts, and turns in a row from one side are joined.

    What's said right after a tool's result (the next message after a Stop, a steer, the app's own
    notes) goes inside that result, as Google asks. Beside it, Gemini refuses the whole request
    with "Requests ending with a model turn are not supported", though it ends with the user's
    (2026-12-28). Only Google's company services do, this one and Vertex AI, from 3.6 on; the public
    Gemini API took it from 3.6 Flash, so a free key can't show the error.
    github.com/google-gemini/gemini-cli/issues/30229 (this service, 3.8 Flash)
    docs.cloud.google.com/gemini/platform/models/guides/gemini-3-5-flash-lite
    """
    names = {call.id: call.name for m in messages for call in m.tool_calls}
    contents: list[dict[str, Any]] = []
    for message in messages:
        parts: list[dict[str, Any]] = []
        shown = [{"inlineData": {"mimeType": p.mime, "data": p.data}} for p in message.pictures]
        if message.role == "tool":
            role = "user"
            answer: dict[str, Any] = {
                "name": names.get(message.tool_call_id or "", "tool"),
                "response": {"output": message.text},
            }
            # As Gemini CLI does: inside the tool's answer from Gemini 3 on, beside it before.
            if shown and not model.startswith("gemini-2"):
                answer["parts"] = shown
                shown = []
            parts += [{"functionResponse": answer}, *shown]
        else:
            role = "model" if message.role == "assistant" else "user"
            parts += shown
            if message.text.strip():
                parts.append({"text": message.text})
            for call in message.tool_calls:
                parts.append(
                    {
                        "functionCall": {"name": call.name, "args": call.arguments},
                        "thoughtSignature": _signatures.get(call.id, SKIP_SIGNATURE),
                    }
                )
        if not parts:
            continue
        joined = contents[-1]["parts"] if contents and contents[-1]["role"] == role else None
        results = [p["functionResponse"] for p in joined or [] if "functionResponse" in p]
        if results and message.role == "user":
            if message.text.strip():
                results[-1]["response"]["output"] += f"\n\n{message.text}"
            parts = shown
            if shown and not model.startswith("gemini-2"):
                results[-1].setdefault("parts", []).extend(shown)
                parts = []
        if joined is not None:
            joined.extend(parts)
        else:
            contents.append({"role": role, "parts": parts})
    # Nothing we know of leaves the model's own words last (a blank message would), but Gemini
    # refuses it, and the chat with it.
    if contents and contents[-1]["role"] == "model":
        contents.append({"role": "user", "parts": [{"text": CARRY_ON}]})
    return contents


def _body(
    request: ModelRequest, project: str, effort: str | None = None, default: str | None = None
) -> dict[str, Any]:
    """`effort` and `default` are .env's, used when the request names none."""
    model = model_of(request.model, default)
    effort = request.effort or effort
    thinking: dict[str, Any] = {"includeThoughts": True}
    if effort:
        if model.startswith("gemini-3"):
            thinking["thinkingLevel"] = LEVELS.get(fit(model, effort), "HIGH")
        else:
            thinking["thinkingBudget"] = BUDGETS.get(effort, 8192)
    # As Gemini CLI does: one session id per conversation (here per chat, or its first message for
    # a one-off) and one prompt id per person's message, kept across its tool steps. Google keeps a
    # conversation's calls together by them, which helps its prompt cache.
    session = str(uuid.UUID(bytes=hashlib.sha256(_key(request).encode()).digest()[:16]))
    asked = sum(1 for message in request.messages if message.role == "user")
    inner: dict[str, Any] = {
        "contents": _contents(request.messages, model),
        "generationConfig": {"thinkingConfig": thinking},
        "session_id": session,
    }
    # What stays comes first: Google reuses a request's unchanged start by itself.
    if request.instructions:
        text = "\n\n".join(part for part in request.parts() if part)
        inner["systemInstruction"] = {"role": "user", "parts": [{"text": text}]}
    # A forced call reuses nothing on Gemini whatever it sends (3 Flash, 2027-01-02), so it
    # offers only what fits, which is fewer tokens.
    if request.tools:
        inner["tools"] = [
            {
                "functionDeclarations": [
                    {
                        "name": t.name,
                        "description": t.description,
                        "parametersJsonSchema": t.parameters,
                    }
                    for t in (request.narrowed() if request.must else request).tools
                ]
            }
        ]
    if request.must and request.tools:
        inner["toolConfig"] = {"functionCallingConfig": {"mode": "ANY"}}
    return {
        "model": model,
        "project": project,
        "user_prompt_id": f"{session}########{asked}",
        "request": inner,
    }


class GeminiApiProvider:
    name = PREFIX
    sees = True

    def __init__(self, ctx: Context) -> None:
        self.ctx = ctx

    def stream(self, request: ModelRequest) -> Iterator[Chunk]:
        try:
            yield from self._stream(request)
        except DROPPED as error:
            raise ModelServerError("The connection to Gemini dropped. Try again.") from error
        except httpx.HTTPError as error:
            raise ModelUnavailable("Couldn't reach Gemini.") from error

    def _stream(self, request: ModelRequest) -> Iterator[Chunk]:
        body = _body(
            request,
            setup(self.ctx).project,
            self.ctx.config.gemini_effort or DEFAULT_EFFORT,
            chosen_default(self.ctx),
        )
        usage: dict[str, Any] = {}
        finish = None
        with _http(self.ctx, body["model"]) as http:
            for attempt in (0, 1):
                token = _token(self.ctx, renew=attempt == 1)
                with http.stream(
                    "POST",
                    f"{SERVICE}:streamGenerateContent",
                    params={"alt": "sse"},
                    json=body,
                    headers={"Authorization": f"Bearer {token}"},
                ) as response:
                    if response.status_code == 401 and attempt == 0:
                        continue
                    if response.status_code != 200:
                        raise _failure(
                            response.status_code, response.read().decode(errors="replace")
                        )
                    for line in response.iter_lines():
                        if not line.startswith("data:"):
                            continue
                        reply = json.loads(line[5:]).get("response") or {}
                        if blocked := (reply.get("promptFeedback") or {}).get("blockReason"):
                            raise ModelFlagged(f"Gemini refused the request ({blocked}).")
                        usage = reply.get("usageMetadata") or usage
                        for candidate in reply.get("candidates") or []:
                            finish = candidate.get("finishReason") or finish
                            yield from _read_parts(
                                (candidate.get("content") or {}).get("parts") or []
                            )
                break
        if finish in ("SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII", "RECITATION"):
            raise ModelFlagged(f"Gemini stopped the answer ({finish}).")
        if finish == "MALFORMED_FUNCTION_CALL":
            raise ModelUnavailable("Gemini wrote a tool call it couldn't finish. Try again.")
        if usage:
            yield _usage(body["model"], usage)


def _read_parts(parts: list[dict[str, Any]]) -> Iterator[Chunk]:
    for part in parts:
        if call := part.get("functionCall"):
            call_id = f"call_{secrets.token_hex(8)}"
            if signature := part.get("thoughtSignature"):
                if len(_signatures) >= SIGNATURES_KEPT:
                    _signatures.pop(next(iter(_signatures)))
                _signatures[call_id] = signature
            yield ToolCall(call_id, str(call.get("name")), dict(call.get("args") or {}))
        elif text := part.get("text"):
            yield ReasoningChunk(text) if part.get("thought") else TextChunk(text)


def _usage(model: str, usage: dict[str, Any]) -> Usage:
    prompt = int(usage.get("promptTokenCount") or 0)
    answer = int(usage.get("candidatesTokenCount") or 0)
    thoughts = int(usage.get("thoughtsTokenCount") or 0)
    cached = int(usage.get("cachedContentTokenCount") or 0)
    tools = int(usage.get("toolUsePromptTokenCount") or 0)
    percent = round(100 * (prompt + tools) / CONTEXT_WINDOW, 1)
    log.info(
        "gemini_usage",
        model=model,
        prompt_tokens=prompt,
        answer_tokens=answer,
        thinking_tokens=thoughts,
        cached_tokens=cached,
        tool_prompt_tokens=tools,
        context_percent=percent,
    )
    # Thinking is billed as output, and counts toward the allowance like it.
    return Usage(prompt + tools, answer + thoughts, usage.get("cachedContentTokenCount"))


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()
