"""Research: the research engine (the research-engine package), plugged into NexusAI.

The engine does all the work: the tree, the book, the budget and every check. This file only
hands it NexusAI's doors: the model gateway (masking, pacing, logging, the daily cap), the
person's connector tools (only those set to run without asking), the Home folder and the bus.
"""

import hashlib
import os
import re
import threading
from datetime import UTC, datetime
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Any

import structlog
from research_engine import EngineError, SqliteStore
from research_engine.config import CycleLimits, EngineConfig
from research_engine.contracts import Cost, NodeState, Signal, Steer, ToolResult, ToolSpec
from research_engine.contracts.events import NodeMoved
from research_engine.engine import Engine
from research_engine.kit import Orchestrator, ProjectEvent, ResearchMcp
from research_engine.ports import Completion, Tools
from research_engine.server import serve
from research_engine.tools import ArxivTools, Combined
from research_engine.views import shelf_card, story

from nexusai.contracts.events import AppEvent
from nexusai.contracts.research import (
    ContinueResearch,
    GetResearchSettings,
    GetResearchStory,
    ListResearch,
    PauseResearch,
    ResearchBook,
    ResearchBooks,
    ResearchChanged,
    ResearchSettings,
    ResearchStory,
    ResearchTool,
    ResumeResearch,
    RunResearch,
    SignalResearch,
    StartResearch,
    WrapUpResearch,
)
from nexusai.kernel.module import CommandError, Context, Module
from nexusai.modules.agent import gateway, policy, web
from nexusai.modules.agent.providers import Message
from nexusai.modules.agent.tools import SESSION_TOOLS, ModuleTool
from nexusai.modules.connectors import module as connectors
from nexusai.modules.research.port import PREFIX, RESEARCHER, NexusAgentPort

research_module = Module(name="research")
log = structlog.get_logger()
_ctx: Context | None = None
_engine: Engine | None = None
_busy: set[str] = set()
_lock = threading.Lock()
_mcp: ResearchMcp | None = None
_orch: Orchestrator | None = None
_viewer: ThreadingHTTPServer | None = None
VIEWER_PORT = 4300
"""Where the research viewer is served; NEXUSAI_RESEARCH_VIEWER_PORT moves it, so a
second instance (or a test) beside the first gets a viewer of its own."""


def _viewer_port() -> int:
    return int(os.environ.get("NEXUSAI_RESEARCH_VIEWER_PORT", VIEWER_PORT))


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


def _web_id(url: str) -> str:
    return "web:" + hashlib.sha1(url.encode()).hexdigest()[:10]  # noqa: S324 - an id, not security


class WebTools:
    """NexusAI's own web search. A search lists pages and fetches nothing; a read fetches one
    page, which may then be cited by its id (web:…)."""

    def list(self) -> list[ToolSpec]:
        return [
            ToolSpec(
                name="web_search",
                role="doc_search",
                description="Search the web. Lists pages with a snippet; read one to cite it.",
                input_schema={
                    "type": "object",
                    "properties": {"query": {"type": "string"}},
                    "required": ["query"],
                },
                external=True,
            ),
            ToolSpec(
                name="web_read",
                role="doc_read",
                description="Read one web page by its address. Cite it by the id shown.",
                input_schema={
                    "type": "object",
                    "properties": {"url": {"type": "string"}},
                    "required": ["url"],
                },
                external=True,
            ),
        ]

    def call(self, name: str, args: dict[str, Any]) -> ToolResult:
        try:
            if name == "web_search":
                found = web.search(str(args.get("query", "")))
                lines = [f"[{_web_id(f.url)}] {f.title} — {f.url}\n{f.snippet}" for f in found]
                return ToolResult(
                    ok=True,
                    content="\n\n".join(lines) or "No results.",
                    listed_ids=[_web_id(f.url) for f in found],  # read one to cite it
                )
            if name == "web_read":
                url = str(args.get("url", ""))
                text = web.read(url)
                return ToolResult(
                    ok=True,
                    content=f"[{_web_id(url)}] {url}\n{text[:8000]}",
                    source_ids=[_web_id(url)],
                )
        except Exception as e:
            return ToolResult(ok=False, error=f"{type(e).__name__}: {e}"[:2000])
        return ToolResult(ok=False, error=f"No tool {name!r}.")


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


def _config(s: ResearchSettings) -> EngineConfig:
    sessions = s.runner == "sessions"
    return EngineConfig(
        consolidate=sessions,
        max_halts=3 if sessions else None,
        cycle=CycleLimits(tasks=s.cycle_tasks, hours=s.cycle_hours, tokens=s.cycle_tokens),
        max_parallel=s.max_parallel,
        max_parallel_tools=s.max_parallel_tools,
        daily_cap=Cost(tokens=s.daily_tokens, usd_micros=0, tool_calls=400),
        node_budget=EngineConfig().node_budget.model_copy(
            update={"max_cost": Cost(tokens=max(1, s.daily_tokens // 10), tool_calls=8)}
        ),
    )


def _tools(ctx: Context, s: ResearchSettings) -> Tools:
    parts: list[Tools] = [ConnectorTools(ctx, s.tools)]  # the person's own tools first
    if "arxiv" in s.builtin_tools:
        parts.append(ArxivTools())
    if "web" in s.builtin_tools:
        parts.append(WebTools())
    return Combined(*parts)


def _apply(ctx: Context, e: Engine) -> None:
    """Settings take effect in place, so the running viewer keeps the same engine."""
    s = _settings(ctx)
    e.cfg, e.tools, e.model = _config(s), _tools(ctx, s), GatewayModel(ctx, s.model)
    e.reply_via = "mcp" if s.runner == "sessions" else None


def _engine_for(ctx: Context) -> Engine:
    global _engine, _viewer
    with _lock:
        if _engine is None:
            _engine = Engine(SqliteStore(_folder(ctx) / "books.db"), name="nexusai")
            _apply(ctx, _engine)
            _orchestrate(ctx, _engine)

            def run_now(root: str) -> None:  # the viewer's Run now keeps one run per book
                _run_in_background(ctx, root, "run now, asked in the viewer")

            try:
                _viewer = serve(_engine, _viewer_port(), on_run=run_now)
            except OSError:
                log.warning("research_viewer_not_started", port=_viewer_port())
        return _engine


def _orchestrate(ctx: Context, e: Engine) -> None:
    """The kit: each task a Researcher session, its tools the kit's MCP tools (in-process)."""
    global _mcp, _orch
    from nexusai.modules.research.stdio import secret

    _mcp = ResearchMcp(e, prefix=PREFIX, secret=secret(_folder(ctx)))
    _orch = Orchestrator(e, NexusAgentPort(lambda: _settings(ctx).model, lambda: ctx.bus.db), _mcp)
    _apply(ctx, e)  # the orchestrator's own settings, then the person's

    def tell(event: ProjectEvent) -> None:
        _changed(ctx, event.root_id, event.kind)

    _orch.listeners.append(tell)


def _sessions(ctx: Context) -> bool:
    return _settings(ctx).runner == "sessions"


def _session_tools(ctx: Context, session: str) -> list[ModuleTool]:
    """The kit's research tools, for Researcher sessions only."""
    rows = ctx.bus.db.fetch_all("SELECT agent FROM agent_sessions WHERE id = ?", (session,))
    if not rows or rows[0]["agent"] != RESEARCHER:
        return []
    if any(t.url == "local:research" for t in connectors.agent_tools(ctx)):
        return []  # the Research integration (stdio MCP) serves them
    mcp = _mcp
    if mcp is None:
        _engine_for(ctx)
        mcp = _mcp
    if mcp is None:
        return []
    found = mcp

    def runner(name: str) -> Any:
        return lambda arguments: found.call(name, arguments)

    return [
        ModuleTool(
            name=str(spec["name"]),
            description=str(spec["description"]),
            parameters=dict(spec["inputSchema"]),
            source="Research",
            run=runner(str(spec["name"])),
        )
        for spec in found.tools()
    ]


SESSION_TOOLS.append(_session_tools)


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
    viewer = f"http://127.0.0.1:{_viewer.server_address[1]}/" if _viewer is not None else None
    return ResearchBooks(books=out, viewer=viewer)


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
    global _engine, _viewer, _mcp, _orch
    if _viewer is not None:
        _viewer.shutdown()
        _viewer.server_close()
    _engine, _viewer, _mcp, _orch = None, None, None, None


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
        if _engine is not None:
            _apply(ctx, _engine)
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
        _engine_for(ctx).start(
            command.root_id,
            command.title,
            command.goal,
            command.watch_terms,
            profile=command.profile,
        )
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
    if _sessions(ctx) and _orch is not None:
        try:
            _orch.run(command.root_id, "user", note=command.reason)
        except EngineError as e:
            raise _refused(e) from e
    else:
        _run_in_background(ctx, command.root_id, command.reason)
    return _books(ctx)


@research_module.command("research.continue")
def continue_research(command: ContinueResearch, ctx: Context) -> ResearchBooks:
    """The next cycle, with the person's direction if they gave one."""
    e = _engine_for(ctx)
    try:
        e.book(command.root_id)
    except EngineError as err:
        raise CommandError("research.no_book", str(err), 404) from err
    steer = (
        Steer(focus=command.focus, avoid=command.avoid, note=command.note)
        if command.note or command.focus or command.avoid
        else None
    )
    try:
        if _sessions(ctx) and _orch is not None:
            _orch.run(command.root_id, "user", steer=steer)
        else:
            e.continue_(command.root_id, "user", steer=steer)
            _run_in_background(ctx, command.root_id, "continued by the person")
    except EngineError as err:
        raise _refused(err) from err
    _changed(ctx, command.root_id, "continued")
    return _books(ctx)


def _book_or_404(ctx: Context, root_id: str) -> Engine:
    e = _engine_for(ctx)
    try:
        e.book(root_id)
    except EngineError as err:
        raise CommandError("research.no_book", str(err), 404) from err
    return e


@research_module.command("research.pause")
def pause(command: PauseResearch, ctx: Context) -> ResearchBooks:
    """No new tasks start in this book; running ones finish."""
    e = _book_or_404(ctx, command.root_id)
    if _orch is not None:
        _orch.pause(command.root_id, command.reason)
    else:
        e.pause(command.root_id, command.reason)
    _changed(ctx, command.root_id, "paused")
    return _books(ctx)


@research_module.command("research.resume")
def resume(command: ResumeResearch, ctx: Context) -> ResearchBooks:
    e = _book_or_404(ctx, command.root_id)
    if _orch is not None:
        _orch.resume(command.root_id)
    else:
        e.resume(command.root_id)
    _changed(ctx, command.root_id, "resumed")
    return _books(ctx)


@research_module.command("research.wrapUp")
def wrap_up(command: WrapUpResearch, ctx: Context) -> ResearchBooks:
    """End this cycle's exploring: running tasks finish, then the consolidate task runs."""
    e = _book_or_404(ctx, command.root_id)
    done = (
        _orch.wrap_up(command.root_id, command.reason)
        if _orch
        else e.wrap_up(command.root_id, command.reason)
    )
    if not done:
        raise CommandError("research.no_cycle", "No cycle is running in this book.", 409)
    _changed(ctx, command.root_id, "wrapping up")
    return _books(ctx)


@research_module.on("session.changed", "research.session_ended")
def session_ended(event: AppEvent, ctx: Context) -> None:
    """A Researcher session's run ended: if its task wasn't submitted, it continues."""
    status = event.payload.get("status")
    orch = _orch
    sid = str(event.payload.get("id", ""))
    if orch is None or status not in ("done", "failed", "stopped") or sid not in orch.sessions:
        return
    threading.Thread(
        target=orch.session_ended, args=(sid, f"its run {status}"), daemon=True
    ).start()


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
