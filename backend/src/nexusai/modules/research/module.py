"""Research: the research engine (the research-engine package), plugged into NexusAI.

The engine does all the work: the tree, the book, the budget and every check. This file only
hands it NexusAI's doors: the model gateway (masking, pacing, logging, the daily cap), the
person's connector tools (only those set to run without asking), the Home folder and the bus.
"""

import re
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import structlog
from research_engine import EngineError, SqliteStore
from research_engine.config import EngineConfig
from research_engine.contracts import Cost, NodeState, Signal, ToolResult, ToolSpec
from research_engine.contracts.events import NodeMoved
from research_engine.engine import Engine
from research_engine.ports import Completion
from research_engine.views import shelf_card, story

from nexusai.contracts.research import (
    GetResearchSettings,
    GetResearchStory,
    ListResearch,
    ResearchBook,
    ResearchBooks,
    ResearchChanged,
    ResearchSettings,
    ResearchStory,
    ResearchTool,
    RunResearch,
    SignalResearch,
    StartResearch,
)
from nexusai.kernel.module import CommandError, Context, Module
from nexusai.modules.agent import gateway, policy
from nexusai.modules.agent.providers import Message
from nexusai.modules.connectors import module as connectors

research_module = Module(name="research")
log = structlog.get_logger()
_ctx: Context | None = None
_engine: Engine | None = None
_busy: set[str] = set()
_lock = threading.Lock()


# ---- the two ports: model and tools -----------------------------------------------------------


class GatewayModel:
    """The engine's model is NexusAI's gateway, so research is masked, paced and counted."""

    def __init__(self, ctx: Context, model: str | None) -> None:
        self.ctx, self.model = ctx, model

    def complete(self, prompt: str) -> Completion:
        r = gateway.call_model(
            self.ctx,
            agent="research",
            session=None,
            layers=[gateway.Layer("research", "Do the research task below exactly as it says.")],
            messages=[Message(role="user", text=prompt)],
            model_override=self.model,
        )
        used = r.usage.input_tokens + r.usage.output_tokens if r.usage else 0
        return Completion(text=r.text, cost=Cost(tokens=used))


class ConnectorTools:
    """The person's connector tools that research may use: given a role in research settings,
    and set to run without asking (nobody is there to answer during a background run)."""

    def __init__(self, ctx: Context, roles: list[ResearchTool]) -> None:
        self.ctx = ctx
        self.roles = {r.tool: r for r in roles}

    def _usable(self) -> dict[str, connectors.AgentTool]:
        perms = policy.load_permissions(self.ctx.bus.db)
        return {
            t.id: t
            for t in connectors.agent_tools(self.ctx)
            if t.id in self.roles and policy.connector_level(perms, t.id) == "allow"
        }

    def list(self) -> list[ToolSpec]:
        return [
            ToolSpec(
                name=t.id,
                role=self.roles[t.id].role,
                description=t.description[:2000] or t.name,
                input_schema=t.parameters,
                external=t.audience != "internal",
            )
            for t in self._usable().values()
        ]

    def call(self, name: str, args: dict[str, Any]) -> ToolResult:
        tool = self._usable().get(name)
        if tool is None:
            return ToolResult(ok=False, error=f"{name} is off or not allowed for research.")
        answer = connectors.call(self.ctx, tool, args)
        if answer.failed is not None:
            return ToolResult(ok=False, error=f"{tool.connector_name}: {answer.text}"[:2000])
        return ToolResult(
            ok=True, content=answer.text, source_ids=_sources(self.roles[name], args, answer.text)
        )


def _sources(r: ResearchTool, args: dict[str, Any], text: str) -> list[str]:
    """What a call fetched, so may be cited: a read's own id argument, or ids in an answer that
    carries whole documents (patents). A search lists ids but fetches nothing."""
    pattern = re.compile(r.source_pattern) if r.source_pattern else None
    if r.role in ("doc_read", "outcomes"):
        wanted = [v for v in args.values() if isinstance(v, str)]
        return [v for v in wanted if pattern is None or pattern.fullmatch(v)][:5]
    if r.role == "prior_art" and pattern is not None:
        return list(dict.fromkeys(pattern.findall(text)))[:20]
    return []


# ---- the engine --------------------------------------------------------------------------------


def _folder(ctx: Context) -> Path:
    folder = ctx.config.home / "research"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _settings(ctx: Context) -> ResearchSettings:
    path = _folder(ctx) / "settings.json"
    return (
        ResearchSettings.model_validate_json(path.read_text(encoding="utf-8"))
        if path.exists()
        else ResearchSettings()
    )


def _build(ctx: Context) -> Engine:
    s = _settings(ctx)
    cfg = EngineConfig(
        max_parallel=s.max_parallel,
        max_parallel_tools=s.max_parallel_tools,
        daily_cap=Cost(tokens=s.daily_tokens, usd_micros=0, tool_calls=400),
        node_budget=EngineConfig().node_budget.model_copy(
            update={"max_cost": Cost(tokens=max(1, s.daily_tokens // 10), tool_calls=8)}
        ),
    )
    return Engine(
        SqliteStore(_folder(ctx) / "books.db"),
        cfg,
        tools=ConnectorTools(ctx, s.tools),
        model=GatewayModel(ctx, s.model),
        name="nexusai",
    )


def _engine_for(ctx: Context) -> Engine:
    global _engine
    with _lock:
        if _engine is None:
            _engine = _build(ctx)
        return _engine


def _changed(ctx: Context, root_id: str, what: str) -> None:
    with ctx.bus.unit_of_work() as work:
        work.emit(
            "research.changed",
            ResearchChanged(root_id=root_id, what=what).model_dump(),
            source=research_module.name,
            trace_id=ctx.trace_id,
        )


def _run_in_background(ctx: Context, root_id: str, reason: str) -> bool:
    """One run per book at a time, off the request thread. False when one is going already."""
    with _lock:
        if root_id in _busy:
            return False
        _busy.add(root_id)

    def work() -> None:
        try:
            _engine_for(ctx).tick(root_id, reason)
        except Exception:
            log.exception("research_run_failed", root_id=root_id)
        finally:
            with _lock:
                _busy.discard(root_id)
            _changed(ctx, root_id, "run ended")

    threading.Thread(target=work, name=f"research-{root_id}", daemon=True).start()
    return True


def _books(ctx: Context) -> ResearchBooks:
    e = _engine_for(ctx)
    out = []
    for root in e.store.roots():
        st = e.book(root).state
        card = shelf_card(e.store.read(root), e.cfg)
        out.append(
            ResearchBook(
                id=root,
                title=st.title,
                goal=st.goal,
                nodes=card["nodes"],
                ideas=card["ideas"],
                running=[n.id for n in st.nodes.values() if n.state is NodeState.running],
                spent_today=card["spent_today"],
                last_run=st.runs[-1].reason if st.runs else None,
                note=_note(e, root),
            )
        )
    return ResearchBooks(books=out)


def _note(e: Engine, root: str) -> str | None:
    """The latest reason something went waiting, if it still waits."""
    st = e.book(root).state
    waiting = {n.id for n in st.nodes.values() if n.state is NodeState.waiting}
    for x in reversed(e.store.read(root)):
        ev = x.event
        if isinstance(ev, NodeMoved) and ev.to is NodeState.waiting and x.node_id in waiting:
            return ev.reason
    return None


def _refused(e: EngineError) -> CommandError:
    return CommandError("research.refused", str(e), 409)


# ---- commands, queries, events ------------------------------------------------------------------


def _startup(ctx: Context) -> None:
    global _ctx
    _ctx = ctx


def _shutdown() -> None:
    global _engine
    _engine = None


research_module.on_start.append(_startup)
research_module.on_stop.append(_shutdown)


@research_module.query("research.settings")
def get_settings(query: GetResearchSettings, ctx: Context) -> ResearchSettings:
    return _settings(ctx)


@research_module.command("research.settings.save")
def save_settings(command: ResearchSettings, ctx: Context) -> ResearchSettings:
    global _engine
    for t in command.tools:
        if t.source_pattern:
            try:
                re.compile(t.source_pattern)
            except re.error as e:
                raise CommandError("research.bad_pattern", f"{t.tool}: {e}", 400) from e
    (_folder(ctx) / "settings.json").write_text(command.model_dump_json(indent=2), encoding="utf-8")
    with _lock:
        _engine = None  # the next use builds it with the new settings
    return command


@research_module.query("research.list")
def list_books(query: ListResearch, ctx: Context) -> ResearchBooks:
    return _books(ctx)


@research_module.query("research.story")
def get_story(query: GetResearchStory, ctx: Context) -> ResearchStory:
    e = _engine_for(ctx)
    try:
        e.book(query.root_id)
    except EngineError as err:
        raise CommandError("research.no_book", str(err), 404) from err
    return ResearchStory(root_id=query.root_id, story=story(e.store.read(query.root_id), e.cfg))


@research_module.command("research.start")
def start(command: StartResearch, ctx: Context) -> ResearchBooks:
    try:
        _engine_for(ctx).start(command.root_id, command.title, command.goal, command.watch_terms)
    except EngineError as e:
        raise _refused(e) from e
    _changed(ctx, command.root_id, "started")
    return _books(ctx)


@research_module.command("research.run")
def run(command: RunResearch, ctx: Context) -> ResearchBooks:
    try:
        _engine_for(ctx).book(command.root_id)
    except EngineError as e:
        raise CommandError("research.no_book", str(e), 404) from e
    _run_in_background(ctx, command.root_id, command.reason)
    return _books(ctx)


@research_module.command("research.signal")
def signal(command: SignalResearch, ctx: Context) -> ResearchBooks:
    """A new document: matching nodes in every book go stale, and those books run again."""
    e = _engine_for(ctx)
    sig = Signal(
        signal_id=f"{command.source}:{command.doc_id}",
        source=command.source,
        doc_id=command.doc_id,
        title=command.title,
        text=command.text,
        terms=command.terms,
        published=datetime.now(UTC).date().isoformat(),
    )
    for root in e.store.roots():
        if e.signal(root, sig):
            _changed(ctx, root, f"new {command.doc_id}")
            _run_in_background(ctx, root, f"new {command.doc_id}")
    return _books(ctx)


def busy() -> set[str]:
    """Books with a run going now."""
    with _lock:
        return set(_busy)
