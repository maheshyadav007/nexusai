"""The one door for model calls. Nothing else in the app talks to a model."""

import json
import sqlite3
import threading
import time
from collections import deque
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import structlog

from nexusai.contracts.agent import (
    GenerationPhase,
    GenerationState,
    GetGeneration,
    ModelCallView,
    PromptLayerView,
    UsageRow,
    UsageView,
)
from nexusai.contracts.notifications import NotificationRequested
from nexusai.kernel.database import Database, Migration
from nexusai.kernel.module import Context
from nexusai.modules.agent import claude_cli, gemini_api, pictures
from nexusai.modules.agent import guard as guards
from nexusai.modules.agent.guard import DataGuard
from nexusai.modules.agent.providers import (
    UNREADABLE_KEY,
    ChatGptProvider,
    Chunk,
    Message,
    ModelFlagged,
    ModelNotConfigured,
    ModelProvider,
    ModelRateLimited,
    ModelRequest,
    ModelResponseInvalid,
    ModelServerError,
    ModelUnavailable,
    Picture,
    RawText,
    ReasoningChunk,
    TextChunk,
    ToolCall,
    ToolSpec,
    Usage,
    active_provider,
    provider_named,
)
from nexusai.modules.models import module as models

log = structlog.get_logger()
MIGRATION = Migration(
    "agent_gateway_001",
    """
CREATE TABLE model_calls (
  id INTEGER PRIMARY KEY AUTOINCREMENT, time TEXT NOT NULL, day TEXT NOT NULL, session TEXT, agent TEXT NOT NULL,
  provider TEXT NOT NULL, model TEXT NOT NULL, input_tokens INTEGER NOT NULL DEFAULT 0,
  output_tokens INTEGER NOT NULL DEFAULT 0, layers TEXT NOT NULL, status TEXT NOT NULL, error TEXT);
CREATE INDEX model_calls_day ON model_calls (day, agent);
CREATE INDEX model_calls_session ON model_calls (session, id);
CREATE TABLE model_limits (id INTEGER PRIMARY KEY CHECK (id = 1), daily_cap INTEGER NOT NULL);
""",
)
NEAR_CAP_SHARE = 0.8

GENERATION_MIGRATION = Migration(
    "model_generation_001",
    """
CREATE TABLE model_generation (
  call_id INTEGER PRIMARY KEY, trace_id TEXT NOT NULL, session TEXT, phase TEXT NOT NULL);
CREATE INDEX model_generation_trace ON model_generation (trace_id, call_id);
CREATE INDEX model_generation_session ON model_generation (session, call_id);
""",
)

# What each model call's reply was, exactly as the server sent it (developer options, "Copy raw
# reply"), with the chat turn it was for. Only the newest are kept.
RAW_REPLIES_MIGRATION = Migration(
    "model_replies_001",
    """
CREATE TABLE model_replies (
  call_id INTEGER PRIMARY KEY, session TEXT NOT NULL, turn INTEGER, text TEXT NOT NULL);
CREATE INDEX model_replies_turn ON model_replies (session, turn, call_id);
""",
)
RAW_REPLIES_KEPT = 2000


def _keep_raw(db: Database, call_id: int, session: str | None, text: str) -> None:
    if not session:
        return
    # Only for looking into a reply later: failing to keep it never fails the reply itself.
    try:
        _save_raw(db, call_id, session, text)
    except Exception as error:  # noqa: BLE001
        log.warning("raw_reply_not_kept", kind=type(error).__name__)


def _save_raw(db: Database, call_id: int, session: str, text: str) -> None:
    with db.transaction() as tx:
        open_turn = tx.execute(
            "SELECT id FROM agent_turns WHERE session = ? AND closed = 0 ORDER BY id DESC LIMIT 1",
            (session,),
        ).fetchone()
        tx.execute(
            "INSERT OR REPLACE INTO model_replies (call_id, session, turn, text) VALUES (?, ?, ?, ?)",
            (call_id, session, open_turn["id"] if open_turn else None, text),
        )
        tx.execute("DELETE FROM model_replies WHERE call_id <= ?", (call_id - RAW_REPLIES_KEPT,))


def raw_replies(db: Database, session: str, turn: int) -> list[sqlite3.Row]:
    """Every model call of a chat turn, oldest first, with what it replied as it came."""
    return db.fetch_all(
        "SELECT r.call_id, r.text, c.time, c.model, c.status, c.error FROM model_replies r"
        " JOIN model_calls c ON c.id = r.call_id WHERE r.session = ? AND r.turn = ?"
        " ORDER BY r.call_id",
        (session, turn),
    )


def generation_state(ctx: Context, query: GetGeneration) -> GenerationState:
    if not query.trace_id and not query.session:
        return GenerationState()
    field, value = ("trace_id", query.trace_id) if query.trace_id else ("session", query.session)
    rows = ctx.bus.db.fetch_all(
        f"SELECT * FROM model_generation WHERE {field} = ? ORDER BY call_id DESC LIMIT 1",
        (value,),
    )
    return GenerationState.model_validate(dict(rows[0])) if rows else GenerationState()


def _generation(ctx: Context, call_id: int, session: str | None, phase: GenerationPhase) -> None:
    state = GenerationState(call_id=call_id, trace_id=ctx.trace_id, session=session, phase=phase)
    with ctx.bus.unit_of_work() as work:
        work.tx.execute(
            "INSERT INTO model_generation VALUES (?, ?, ?, ?)"
            " ON CONFLICT(call_id) DO UPDATE SET phase = excluded.phase",
            (call_id, ctx.trace_id, session, phase),
        )
        work.emit("generation.changed", state.model_dump(), source="agent", trace_id=ctx.trace_id)


RUN_LIMIT_MIGRATION = Migration(
    "agent_gateway_run_limits_001",
    "CREATE TABLE model_run_limits (session TEXT PRIMARY KEY, token_limit INTEGER NOT NULL);",
)
RUN_LIMIT_SINCE_MIGRATION = Migration(
    "gateway_run_limit_since_001",
    "ALTER TABLE model_run_limits ADD COLUMN since INTEGER NOT NULL DEFAULT 0;",
)


class RunLimitReached(Exception):
    """This run has used what the person allowed it. What it already did is kept."""


class DailyCapReached(Exception):
    pass


@dataclass(frozen=True)
class Layer:
    name: str
    text: str
    # On the first layer of a run: the memory rows pushed and cut (recall.record), for its record.
    record: dict[str, Any] | None = field(default=None, compare=False)
    # New in each run, such as the time, so it's kept out of what the server can reuse.
    fresh: bool = field(default=False, compare=False)


# A run's record (IL-7): each call and tool call knows its turn, and a call the rows it was pushed.
RUN_RECORD_MIGRATION = Migration(
    "agent_run_record_001",
    """
ALTER TABLE model_calls ADD COLUMN turn INTEGER;
ALTER TABLE model_calls ADD COLUMN memory TEXT;
""",
)


# How much of a call's input the server had cached; empty when it doesn't say.
CACHED_MIGRATION = Migration(
    "agent_cached_tokens_001", "ALTER TABLE model_calls ADD COLUMN cached_tokens INTEGER;"
)


def open_turn(tx: Any, session: str | None) -> int | None:
    """The turn a session is working on now, which a call or a tool call belongs to."""
    if not session:
        return None
    try:
        row = tx.execute(
            "SELECT id FROM agent_turns WHERE session = ? AND closed = 0 ORDER BY id DESC LIMIT 1",
            (session,),
        ).fetchone()
    except Exception:  # noqa: BLE001 - a database without sessions keeps calls unattached
        return None
    return int(row["id"]) if row else None


@dataclass
class GatewayResult:
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    usage: Usage = field(default_factory=Usage)
    call_id: int = 0


TextListener = Callable[[str], None]
ProviderResolver = Callable[[Context], tuple[ModelProvider, str]]
# Tests swap this for a fake, so no test can reach a real model.
resolve_provider: ProviderResolver = active_provider
# Set only by evals, to run every call at one reasoning effort. The app leaves it to the model.
AGENT_CAP_MIGRATION = Migration(
    "agent_gateway_cap_001", "ALTER TABLE model_limits ADD COLUMN agent_cap INTEGER;"
)

EFFORT_OVERRIDE: str | None = None


def _today() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%d")


def daily_cap(db: Database, default: int) -> int:
    rows = db.fetch_all("SELECT daily_cap FROM model_limits")
    return int(rows[0]["daily_cap"]) if rows else default


def agent_cap(db: Database, default: int) -> int:
    """What each agent's background work may use in a day; 0 is no limit."""
    rows = db.fetch_all("SELECT agent_cap FROM model_limits")
    return int(rows[0]["agent_cap"]) if rows and rows[0]["agent_cap"] is not None else default


def set_agent_cap(db: Database, cap: int, daily: int) -> None:
    """`daily` fills a row that isn't there yet, so the limit for everyone stays as it was."""
    with db.transaction() as tx:
        tx.execute(
            "INSERT INTO model_limits (id, daily_cap, agent_cap) VALUES (1, ?, ?)"
            " ON CONFLICT (id) DO UPDATE SET agent_cap = excluded.agent_cap",
            (daily, cap),
        )


def used_today(db: Database) -> int:
    rows = db.fetch_all(
        "SELECT COALESCE(SUM(input_tokens + output_tokens), 0) AS used FROM model_calls WHERE day = ?",
        (_today(),),
    )
    return int(rows[0]["used"])


def _mask_message(guard: DataGuard, message: Message) -> Message:
    return Message(
        role=message.role,
        text=guard.mask(message.text),
        tool_call_id=message.tool_call_id,
        tool_calls=[
            ToolCall(call.id, call.name, guard.mask_value(call.arguments))
            for call in message.tool_calls
        ],
        pictures=message.pictures,
    )


def _mask_tool(guard: DataGuard, tool: ToolSpec) -> ToolSpec:
    return ToolSpec(tool.name, guard.mask(tool.description), guard.mask_value(tool.parameters))


def _message_text(message: Message) -> str:
    parts = [message.text] if message.text else []
    parts += [f"[calls {call.name}] {json.dumps(call.arguments)}" for call in message.tool_calls]
    # The record says a picture went, never what was in it.
    parts += [f"[picture] {p.mime}, {p.size // 1000} KB" for p in message.pictures]
    return "\n".join(parts)


def set_run_limit(db: Database, session: str, token_limit: int) -> None:
    """For the run about to start. A chat can run many times, so earlier runs don't count."""
    with db.transaction() as tx:
        if not token_limit:
            tx.execute("DELETE FROM model_run_limits WHERE session = ?", (session,))
            return
        tx.execute(
            "INSERT INTO model_run_limits (session, token_limit, since)"
            " VALUES (?, ?, (SELECT COALESCE(MAX(id), 0) FROM model_calls))"
            " ON CONFLICT (session) DO UPDATE SET token_limit = excluded.token_limit, since = excluded.since",
            (session, token_limit),
        )


def instructions_text(layers: list[Layer]) -> str:
    """The prompt as the model reads it. Every section after the rules has its name as a heading,
    because the prompts point to sections by name, such as "About the person"."""
    return "\n\n".join(
        layer.text if index == 0 else f"# {layer.name}\n{layer.text}"
        for index, layer in enumerate(layers)
    )


def run_limits_on(ctx: Context) -> bool:
    """Every per-run token limit goes through here, so one setting turns them all off."""
    return bool(ctx.config.agent.run_token_limits)


def _check_run_limit(db: Database, session: str | None) -> None:
    """Checked before each call, so a run can pass its limit by at most the call in progress."""
    if not session:
        return
    limits = db.fetch_all(
        "SELECT token_limit, since FROM model_run_limits WHERE session = ?", (session,)
    )
    if not limits:
        return
    limit = int(limits[0]["token_limit"])
    used = db.fetch_all(
        "SELECT COALESCE(SUM(input_tokens + output_tokens), 0) AS used FROM model_calls"
        " WHERE session = ? AND id > ?",
        (session, limits[0]["since"]),
    )
    if int(used[0]["used"]) >= limit:
        raise RunLimitReached(f"Stopped at its limit of {limit} tokens. What it finished is kept.")


class CallPacer:
    """Keeps model calls within what the server allows, across every agent in the app."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.recent: deque[float] = deque()
        self.not_before = 0.0

    def seconds_to_wait(self) -> float:
        """How long the server asked everyone to wait, which can be long."""
        return max(0.0, self.not_before - time.monotonic())

    def told_to_wait(self, seconds: float) -> None:
        with self.lock:
            self.not_before = max(self.not_before, time.monotonic() + seconds)

    def take_turn(self, per_minute: int, longest_wait: float) -> None:
        """Waits for a free slot. A wait too long to sit through goes back to whoever asked."""
        while True:
            with self.lock:
                now = time.monotonic()
                while self.recent and now - self.recent[0] >= CALL_WINDOW_SECONDS:
                    self.recent.popleft()
                wait = self.not_before - now
                if per_minute and len(self.recent) >= per_minute:
                    wait = max(wait, self.recent[0] + CALL_WINDOW_SECONDS - now)
                if wait <= 0:
                    self.recent.append(now)
                    return
            if wait > longest_wait:
                raise ModelRateLimited("The model server is limiting calls right now.", wait)
            time.sleep(min(wait, PACER_CHECK_SECONDS))


CALL_WINDOW_SECONDS = 60.0
UNREADABLE_SHOWN = 200
PACER_CHECK_SECONDS = 1.0
pacer = CallPacer()


def _within_limits(
    ctx: Context,
    provider: ModelProvider,
    request: ModelRequest,
    phase: Callable[[GenerationPhase], None],
) -> Iterator[Chunk]:
    """Waits its turn, and tries again if told to slow down, or if the server failed or let go of
    the call. Only while nothing has come back: what came is shown already. The one place for it,
    whichever provider it is."""
    config = ctx.config.agent
    came = False
    for attempt in range(config.rate_limit_retries + 1):
        phase("queued")
        pacer.take_turn(config.model_calls_per_minute, config.rate_limit_longest_wait)
        try:
            phase("generating")
            for chunk in provider.stream(request):
                came = True
                yield chunk
            return
        except ModelRateLimited as error:
            if came:
                raise
            wait = error.retry_after or config.rate_limit_wait_seconds * 2**attempt
            pacer.told_to_wait(wait)
            log.info("model_rate_limited", attempt=attempt, wait=wait)
            if attempt == config.rate_limit_retries or wait > config.rate_limit_longest_wait:
                raise
        except ModelServerError as error:
            log.info("model_server_failed", attempt=attempt, came=came)
            if came:
                raise ModelUnavailable(str(error)) from error
            if attempt == config.rate_limit_retries:
                raise
            time.sleep(config.server_error_wait_seconds * 3**attempt)


def route(ctx: Context, model: str | None) -> tuple[ModelProvider, str]:
    """Which provider a model goes to. `gemini…` goes to Google, `claude-cli…` (or Anthropic's
    short names) to Claude Code, and `chatgpt/…` or `litellm/…` to that provider, whatever is the
    default, so each agent can use its own; a plain name, or none, goes to the default."""
    if model and gemini_api.wanted(model):
        return gemini_api.GeminiApiProvider(ctx), model
    if model and claude_cli.wanted(model):
        return claude_cli.ClaudeCliProvider(ctx), model
    head, _, rest = (model or "").partition("/")
    if head in NAMED and rest:
        return provider_named(ctx, head), rest
    provider, default_model = resolve_provider(ctx)
    return provider, model or default_model


NAMED = ("chatgpt", "litellm")


def stream_model(
    ctx: Context,
    *,
    agent: str,
    session: str | None,
    layers: list[Layer],
    messages: list[Message],
    tools: list[ToolSpec] | None = None,
    model_override: str | None = None,
    effort: str | None = None,
    must: str | None = None,
) -> Iterator[Chunk]:
    """Every prompt layer, message and tool description is masked before it leaves.

    Whatever returns is restored: text as it streams, and tool arguments before any tool sees them.
    A damaged token in tool arguments marks that call, so that tool never runs.
    """
    db = ctx.bus.db
    guard = DataGuard(db, guards.load_rules(ctx.config.home))
    cap = daily_cap(db, ctx.config.agent.daily_token_cap)
    if cap and used_today(db) >= cap:
        raise DailyCapReached(
            "Today's model limit is used up. Raise it in Back office › Usage, or wait until tomorrow."
        )
    # Off by default, and then it costs nothing: no lookups on every call.
    if session and agent_cap(db, ctx.config.team.agent_tokens_per_day):
        from nexusai.modules.agent import monitor

        try:
            turns = db.fetch_all(
                "SELECT origin FROM agent_turns WHERE session = ? ORDER BY id DESC LIMIT 1",
                (session,),
            )
        except Exception:  # noqa: BLE001 - a database without sessions has no background work
            turns = []
        over = monitor.over_daily_cap(ctx, agent, turns[0]["origin"] if turns else "person")
        if over:
            raise DailyCapReached(over)
    if run_limits_on(ctx):
        _check_run_limit(db, session)

    # The chat's or agent's model (the runtime passes the agent's own), else the default.
    provider, model = route(ctx, model_override)
    effort = effort or EFFORT_OVERRIDE
    # Pictures go as they are, never masked or held back (the person, 2026-12-23).
    messages = pictures.added(ctx, session, messages, sees=getattr(provider, "sees", False))
    masked_layers = [
        Layer(layer.name, guard.mask(layer.text), fresh=layer.fresh) for layer in layers
    ]
    masked_messages = [_mask_message(guard, message) for message in messages]
    masked_tools = [_mask_tool(guard, tool) for tool in tools or []]
    request = ModelRequest(
        model=model,
        instructions=instructions_text(masked_layers),
        lasting=instructions_text([layer for layer in masked_layers if not layer.fresh]),
        fresh="\n\n".join(
            f"# {layer.name}\n{layer.text}" for layer in masked_layers if layer.fresh
        ),
        messages=masked_messages,
        tools=masked_tools,
        effort=effort,
        must=must,
        thread=f"{session}/{agent}" if session else None,
    )
    views = [
        {"name": layer.name, "real": layer.text, "masked": masked.text}
        for layer, masked in zip(layers, masked_layers, strict=True)
    ]
    if messages:
        views.append(
            {
                "name": "Task content",
                "real": "\n\n".join(_message_text(m) for m in messages),
                "masked": "\n\n".join(_message_text(m) for m in masked_messages),
            }
        )
    with db.transaction() as tx:
        cursor = tx.execute(
            "INSERT INTO model_calls (time, day, session, agent, provider, model, layers, status,"
            " turn, memory) VALUES (?, ?, ?, ?, ?, ?, ?, 'running', ?, ?)",
            (
                datetime.now(UTC).isoformat(),
                _today(),
                session,
                agent,
                provider.name,
                model,
                json.dumps(views),
                open_turn(tx, session),
                next((json.dumps(x.record) for x in layers if x.record is not None), None),
            ),
        )
        call_id = int(cursor.lastrowid or 0)

    usage = Usage()
    restorer = guard.stream_restorer()
    thought = guard.stream_restorer()
    raw_calls: list[ToolCall] = []
    # The reply as it came: the server's own words when the provider gives them, otherwise the
    # words and the tool calls as the provider read them.
    raw: list[str] = []
    read: list[str] = []

    def finish(status: str, error: str | None) -> None:
        with db.transaction() as tx:
            tx.execute(
                "UPDATE model_calls SET status = ?, error = ?, input_tokens = ?, output_tokens = ?,"
                " cached_tokens = ? WHERE id = ?",
                (
                    status,
                    error,
                    usage.input_tokens,
                    usage.output_tokens,
                    usage.cached_tokens,
                    call_id,
                ),
            )
        calls = "".join(
            f"\n[tool call] {call.name} {json.dumps(call.arguments, ensure_ascii=False)}"
            for call in raw_calls
        )
        _keep_raw(db, call_id, session, ("".join(raw) if raw else "".join(read)) + calls)

    last_phase: GenerationPhase | None = None

    def phase(value: GenerationPhase) -> None:
        nonlocal last_phase
        if last_phase != value:
            _generation(ctx, call_id, session, value)
            last_phase = value

    try:
        for chunk in _within_limits(ctx, provider, request, phase):
            if isinstance(chunk, RawText):
                raw.append(chunk.text)
            elif isinstance(chunk, TextChunk):
                read.append(chunk.text)
                text = restorer.feed(chunk.text)
                if text:
                    yield TextChunk(text)
            elif isinstance(chunk, ReasoningChunk):
                text = thought.feed(chunk.text)
                if text:
                    yield ReasoningChunk(text)
            elif isinstance(chunk, ToolCall):
                raw_calls.append(chunk)
            elif isinstance(chunk, Usage):
                usage = chunk
        text = thought.finish()
        if text:
            yield ReasoningChunk(text)
        text = restorer.finish()
        if text:
            yield TextChunk(text)
        for call in raw_calls:
            # A miscopied value no longer fails the whole run: the call is marked, the tool
            # doesn't run, and the model is told to copy the value exactly (context.Placeholders).
            broken = call.arguments.get(UNREADABLE_KEY)
            if broken is not None:
                # All of it is in the kept reply; the model needs only the start of it back.
                log.info("tool_call_unreadable", agent=agent, tool=call.name, chars=len(broken))
                yield ToolCall(call.id, call.name, {UNREADABLE_KEY: broken[:UNREADABLE_SHOWN]})
                continue
            yield ToolCall(call.id, call.name, guard.restore_call(call.arguments))
    except Exception as error:
        status = "flagged" if isinstance(error, ModelFlagged) else "failed"
        finish(status, str(error))
        phase("failed")
        log.info("model_call_failed", agent=agent, kind=type(error).__name__)
        raise
    except GeneratorExit:
        finish("stopped", None)
        phase("stopped")
        raise
    finish("done", None)
    phase("done")
    _warn_near_cap(ctx, cap)
    log.info("model_call", agent=agent, provider=provider.name, tokens=usage.output_tokens)
    yield usage


def call_model(
    ctx: Context,
    *,
    agent: str,
    session: str | None,
    layers: list[Layer],
    messages: list[Message],
    tools: list[ToolSpec] | None = None,
    on_text: TextListener | None = None,
    model_override: str | None = None,
    effort: str | None = None,
) -> GatewayResult:
    """The whole reply at once, for work with no one watching it arrive."""
    result = GatewayResult()
    parts: list[str] = []
    for chunk in stream_model(
        ctx,
        agent=agent,
        session=session,
        layers=layers,
        messages=messages,
        tools=tools,
        model_override=model_override,
        effort=effort,
    ):
        if isinstance(chunk, TextChunk):
            parts.append(chunk.text)
            if on_text:
                on_text(chunk.text)
        elif isinstance(chunk, ToolCall):
            if UNREADABLE_KEY in chunk.arguments:
                raise ModelResponseInvalid("The model sent an unreadable tool call.")
            result.tool_calls.append(chunk)
        elif isinstance(chunk, Usage):
            result.usage = chunk
    result.text = "".join(parts)
    rows = ctx.bus.db.fetch_all("SELECT MAX(id) AS id FROM model_calls WHERE agent = ?", (agent,))
    result.call_id = int(rows[0]["id"] or 0)
    return result


def _warn_near_cap(ctx: Context, cap: int) -> None:
    if not cap or used_today(ctx.bus.db) < cap * NEAR_CAP_SHARE:
        return
    day = _today()
    with ctx.bus.unit_of_work() as work:
        seen = work.tx.execute(
            "SELECT 1 FROM notifications WHERE kind = 'usage' AND time LIKE ?", (f"{day}%",)
        ).fetchone()
        if seen:
            return
        work.emit(
            "notification.requested",
            NotificationRequested(
                kind="usage",
                title="Close to today's model limit",
                detail="The agent stops when the limit is reached. You can raise it in Settings.",
                link="/settings?section=models",
            ).model_dump(),
            source="agent",
            trace_id=ctx.trace_id,
        )


def call_view(db: Database, query_id: int | None, session: str | None) -> ModelCallView | None:
    if query_id is not None:
        rows = db.fetch_all("SELECT * FROM model_calls WHERE id = ?", (query_id,))
    else:
        rows = db.fetch_all(
            "SELECT * FROM model_calls WHERE session = ? ORDER BY id DESC LIMIT 1", (session,)
        )
    if not rows:
        return None
    row = rows[0]
    layers = [PromptLayerView(**layer) for layer in json.loads(row["layers"])]
    return ModelCallView(
        id=row["id"],
        time=row["time"],
        session=row["session"],
        agent=row["agent"],
        provider=row["provider"],
        model=row["model"],
        input_tokens=row["input_tokens"],
        output_tokens=row["output_tokens"],
        cached_tokens=row["cached_tokens"],
        layers=layers,
        status=row["status"],
        error=row["error"],
    )


def period_days(period: str) -> int:
    return 7 if period == "week" else 1


def period_start(period: str) -> str:
    return (datetime.now(UTC) - timedelta(days=period_days(period) - 1)).strftime("%Y-%m-%d")


def usage_view(ctx: Context, period: str = "today") -> UsageView:
    """Model use for today or the last seven days, by agent and against the same stretch before
    it. A meter, not a limit; the daily cap is separate and off by default."""
    db = ctx.bus.db
    days = period_days(period)
    now = datetime.now(UTC)
    start = (now - timedelta(days=days - 1)).strftime("%Y-%m-%d")
    before = (now - timedelta(days=2 * days - 1)).strftime("%Y-%m-%d")
    rows = db.fetch_all(
        "SELECT agent, SUM(input_tokens) AS i, SUM(output_tokens) AS o, COUNT(*) AS c,"
        " SUM(cached_tokens) AS cached FROM model_calls"
        " WHERE day >= ? GROUP BY agent ORDER BY SUM(input_tokens + output_tokens) DESC",
        (start,),
    )
    previous = db.fetch_all(
        "SELECT COALESCE(SUM(input_tokens + output_tokens), 0) AS n FROM model_calls"
        " WHERE day >= ? AND day < ?",
        (before, start),
    )[0]["n"]
    used = used_today(db)
    cap = daily_cap(db, ctx.config.agent.daily_token_cap)
    agents = [
        UsageRow(
            agent=r["agent"],
            input_tokens=r["i"],
            output_tokens=r["o"],
            calls=r["c"],
            cached_tokens=r["cached"],
        )
        for r in rows
    ]
    return UsageView(
        today=agents,
        total_today=used,
        daily_cap=cap,
        agent_cap=agent_cap(db, ctx.config.team.agent_tokens_per_day),
        near_cap=bool(cap and used >= cap * NEAR_CAP_SHARE),
        period="week" if period == "week" else "today",
        total=sum(row.input_tokens + row.output_tokens for row in agents),
        previous=int(previous),
        calls=sum(row.calls for row in agents),
    )


def set_cap(db: Database, cap: int) -> None:
    with db.transaction() as tx:
        tx.execute(
            "INSERT INTO model_limits (id, daily_cap) VALUES (1, ?)"
            " ON CONFLICT (id) DO UPDATE SET daily_cap = excluded.daily_cap",
            (cap,),
        )


def make_picture(
    ctx: Context, *, agent: str, session: str | None, prompt: str, base: Picture | None = None
) -> bytes:
    """A picture from the ChatGPT sign-in, the only one here that makes them. The words are masked
    and the call is counted like any other; a picture given to change goes as it is."""
    db = ctx.bus.db
    cap = daily_cap(db, ctx.config.agent.daily_token_cap)
    if cap and used_today(db) >= cap:
        raise DailyCapReached(
            "Today's model limit is used up. Raise it in Settings, or wait until tomorrow."
        )
    masked = DataGuard(db, guards.load_rules(ctx.config.home)).mask(prompt)
    model = models.chatgpt_model(ctx)
    if not model:
        raise ModelNotConfigured("Pictures need the ChatGPT sign-in, in Settings, Models.")
    pacer.take_turn(
        ctx.config.agent.model_calls_per_minute, ctx.config.agent.rate_limit_longest_wait
    )
    data, usage = ChatGptProvider(ctx).picture(model, masked, base)
    with db.transaction() as tx:
        tx.execute(
            "INSERT INTO model_calls (time, day, session, agent, provider, model, layers, status,"
            " turn, input_tokens, output_tokens) VALUES (?, ?, ?, ?, 'chatgpt', ?, ?, 'done', ?, ?, ?)",
            (
                datetime.now(UTC).isoformat(),
                _today(),
                session,
                agent,
                model,
                json.dumps([{"name": "Picture asked for", "real": prompt, "masked": masked}]),
                open_turn(tx, session),
                usage.input_tokens,
                usage.output_tokens,
            ),
        )
    return data
