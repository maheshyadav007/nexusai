import json
import re
import threading
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast, get_args

import httpx
import structlog

from nexusai.contracts.agent import (
    ActivityList,
    ActivityRow,
    AddPluginServers,
    AddSkill,
    AgentDone,
    AgentKnowledge,
    AgentMap,
    AgentQueue,
    AgentQueueItem,
    AgentRegistry,
    AnswerSession,
    ApprovalList,
    AttachToMatter,
    AttachToSession,
    BriefLine,
    BriefReacted,
    BriefSections,
    BudgetSettings,
    BuiltInPlugins,
    BuiltInRoutine,
    CancelTeamTask,
    CardList,
    ChannelList,
    ChatChoice,
    ChatEntries,
    ChatThings,
    CheckId,
    CheckList,
    ChooseVersion,
    CloseMatterItems,
    Cockpit,
    CockpitEvents,
    CompactResult,
    ContextSettings,
    ContinueTeamTask,
    CreateSession,
    DecideApproval,
    DecideApprovals,
    DecideMailSuggestion,
    DecideSkill,
    DismissChannel,
    DoneItem,
    DraftedReply,
    DraftThreadReply,
    DueItem,
    EditAgentPart,
    EditQueued,
    ExportedPlugin,
    FeedbackList,
    FilesMade,
    FindChatThings,
    GenerationState,
    GetAgentKnowledge,
    GetAgentMap,
    GetAgentQueue,
    GetBudgetSettings,
    GetBuiltInPlugins,
    GetChatChoice,
    GetCockpit,
    GetCockpitEvents,
    GetContextSettings,
    GetGeneration,
    GetGuardRules,
    GetGuide,
    GetMailAgentSettings,
    GetMatter,
    GetMatterEvents,
    GetMatterRelated,
    GetMattersBrief,
    GetMattersWeek,
    GetModelCall,
    GetPartVersions,
    GetPermissions,
    GetPluginFiles,
    GetQuietHours,
    GetRawReplies,
    GetRoutineDay,
    GetRunTree,
    GetRunView,
    GetSessionQueue,
    GetTeamTask,
    GetThreadRuns,
    GetToday,
    GetToolCatalog,
    GetTriggers,
    GetUsage,
    GuardRules,
    GuardTestResult,
    Guide,
    HealthItem,
    InstalledPlugin,
    InstallResult,
    InstallSomething,
    Job,
    JobList,
    LinkRead,
    ListActivity,
    ListAgents,
    ListApprovals,
    ListCards,
    ListChannel,
    ListChatEntries,
    ListChecks,
    ListFeedback,
    ListFilesMade,
    ListJobs,
    ListMailSuggestions,
    ListMatters,
    ListMemory,
    ListPipelines,
    ListPlugins,
    ListRoutineRuns,
    ListRoutines,
    ListRuns,
    ListSchedules,
    ListSessions,
    ListSkills,
    ListTeamTasks,
    ListUnreadAnswers,
    ListWakeUps,
    MailAgentRun,
    MailAgentSettings,
    MailPreview,
    MailSuggestionList,
    MarkTodaySeen,
    MatterAction,
    MatterDetail,
    MatterDone,
    MatterEvents,
    MatterList,
    MatterRelated,
    MattersBrief,
    MattersWeek,
    MemoryHistory,
    MemoryList,
    MemoryRow,
    MemoryVersions,
    MergeMatters,
    ModelCallView,
    NightPart,
    NoteOnTeamTask,
    PartVersions,
    PausePipeline,
    PauseTeamTask,
    Permissions,
    PinSession,
    PipelineList,
    PipelineMore,
    PluginFile,
    PluginFiles,
    PluginList,
    PluginName,
    PreviewAgent,
    PreviewMail,
    ProposePlugin,
    QueueAction,
    QueueMessage,
    QuietHours,
    RateMessage,
    RawReplies,
    RawReply,
    ReactToBrief,
    ReadLink,
    ReadMoreMail,
    ReadPluginFile,
    RemoveQueued,
    RemoveSchedule,
    RemoveTrigger,
    RenameAgent,
    RenameSession,
    ReopenMatterItems,
    ResetAgentName,
    ResolveMemory,
    RespondChannel,
    RestoreAgentPart,
    RestoreMemory,
    RestoreRoutine,
    ResumeTeamTask,
    RetryTeamTask,
    RewriteText,
    RewrittenText,
    RoutineDay,
    RoutineDetail,
    RoutineId,
    RoutineList,
    RoutineRuns,
    RoutineUsage,
    RunAgain,
    RunList,
    RunMailAgent,
    RunPipeline,
    RunSchedule,
    RunSpan,
    RunView,
    SaveCheck,
    SaveMemory,
    SaveRoutine,
    SaveTrigger,
    SaveWakeUp,
    Schedule,
    ScheduleList,
    SeeAlerts,
    SessionAction,
    SessionContext,
    SessionLines,
    SessionList,
    SessionQueue,
    SessionRow,
    SessionView,
    SetAgentEnabled,
    SetAgentModel,
    SetBuiltInRoutine,
    SetDailyCap,
    SetDefaults,
    SetMascot,
    SetPluginEnabled,
    SetRoutineEnabled,
    SetRoutineInputs,
    SetSessionContext,
    SetSessionModel,
    SetSkillEnabled,
    SkillList,
    SkillName,
    SkipRoutine,
    SourceRef,
    SummarizeThread,
    TeamTaskList,
    TeamTaskView,
    TestGuardRules,
    ThreadRuns,
    ThreadSummary,
    TickBriefLine,
    TodayThread,
    TodayView,
    ToolCatalog,
    ToolInfo,
    ToolSection,
    TriageEstimate,
    TriageExisting,
    TriggerList,
    TryAgent,
    UndoActivity,
    UnlinkThread,
    UnreadAnswers,
    UpcomingRun,
    UsageView,
    UseStarters,
    WakeUp,
    WakeUpId,
    WakeUpList,
)
from nexusai.contracts.events import AppEvent
from nexusai.contracts.mail import (
    FinishMailLearning,
    GetMailStatus,
    MailOrganization,
    MailSent,
    MailStatus,
)
from nexusai.contracts.messages import (
    AskBeforeSending,
    ListRoomSessions,
    OpenRoomSession,
    RoomSession,
    RoomSessionList,
)
from nexusai.contracts.planner import PlannerDone, SendMessages, StartTask
from nexusai.contracts.semantic import IndexInfo
from nexusai.kernel import backups
from nexusai.kernel.database import Database, Migration
from nexusai.kernel.module import CommandError, Context, Module
from nexusai.modules.agent import (
    agent_page,
    briefs,
    bulk_learning,
    cards,
    channel,
    checks,
    citations,
    cli_runs,
    cockpit,
    context,
    conversations,
    delete_chat,
    drafts,
    facts,
    feedback,
    gateway,
    guard,
    guide,
    installs,
    knowledge,
    links,
    mail_agent,
    matters,
    memory,
    memory_rows,
    monitor,
    night_shift,
    personalization,
    pipelines,
    plugins,
    policy,
    prepared,
    prompts_builder,
    providers,
    registry,
    rooms,
    routines,
    runtime,
    scheduler,
    session_lines,
    signals,
    skills,
    suggestions,
    summaries,
    task_runs,
    task_setup,
    team,
    tools,
    trace,
    triggers,
    wait_checks,
    waits,
    wakeups,
)
from nexusai.modules.agent import attached as attached_items
from nexusai.modules.connectors import module as connectors
from nexusai.modules.mail import accounts, pst_search, pst_upload
from nexusai.modules.mail import export as mail_export
from nexusai.modules.mail import module as mail
from nexusai.modules.mail.source import thread_source
from nexusai.modules.models.module import makes_pictures
from nexusai.modules.planner import outgoing
from nexusai.modules.planner import work as planner_work
from nexusai.modules.semantic import module as semantic

STARTER_PROMPTS = ("importance", "categories")
# Agents whose prompt the person can add to, titled by their cards.
AGENT_PROMPTS = ("session", "mail", "daily-prep", "routines")

agent_module = Module(
    name="agent",
    migrations=[
        guard.MIGRATION,
        gateway.MIGRATION,
        gateway.GENERATION_MIGRATION,
        gateway.AGENT_CAP_MIGRATION,
        gateway.RUN_LIMIT_MIGRATION,
        gateway.RUN_LIMIT_SINCE_MIGRATION,
        policy.MIGRATION,
        tools.MIGRATION,
        runtime.MIGRATION,
        runtime.EDIT_MIGRATION,
        runtime.RETRY_MIGRATION,
        runtime.COMPACTIONS_MIGRATION,
        citations.MIGRATION,
        conversations.MIGRATION,
        conversations.HIDDEN_MIGRATION,
        conversations.ASKED_MIGRATION,
        matters.MIGRATION,
        matters.KEPT_MIGRATION,
        links.MIGRATION,
        runtime.TRIGGER_MIGRATION,
        memory.MIGRATION,
        channel.MIGRATION,
        channel.QUESTIONS_MIGRATION,
        channel.MANY_QUESTIONS_MIGRATION,
        channel.HANDOFF_MIGRATION,
        mail_agent.MIGRATION,
        mail_agent.TRIGGER_MIGRATION,
        mail_agent.EVIDENCE_MIGRATION,
        bulk_learning.MIGRATION,
        scheduler.MIGRATION,
        scheduler.TIMES_MIGRATION,
        scheduler.CONTEXT_MIGRATION,
        triggers.MIGRATION,
        triggers.MATCH_MIGRATION,
        triggers.MATCH_ME_MIGRATION,
        checks.MIGRATION,
        installs.MIGRATION,
        installs.PARTS_MIGRATION,
        installs.ENABLED_MIGRATION,
        skills.OFF_MIGRATION,
        scheduler.BUILT_IN_MIGRATION,
        feedback.MIGRATION,
        feedback.BRIEF_MIGRATION,
        Migration(
            "agent_know_you_better_001",
            "UPDATE agent_sessions SET title = 'Know you better'"
            " WHERE agent = 'interview' AND title = 'Interview';",
        ),
        suggestions.MIGRATION,
        scheduler.RELIABILITY_MIGRATION,
        scheduler.CADENCE_MIGRATION,
        personalization.MIGRATION,
        briefs.MIGRATION,
        briefs.SOURCES_MIGRATION,
        briefs.SECTIONS_MIGRATION,
        briefs.LIVE_MIGRATION,
        facts.MIGRATION,
        memory_rows.MIGRATION,
        personalization.FEEDBACK_MIGRATION,
        summaries.MIGRATION,
        cards.MIGRATION,
        cards.YOURS_MIGRATION,
        cards.MODELS_MIGRATION,
        skills.MIGRATION,
        monitor.MIGRATION,
        team.MIGRATION,
        runtime.LINEAGE_MIGRATION,
        runtime.PICTURES_MIGRATION,
        runtime.HANDED_MIGRATION,
        cli_runs.MIGRATION,
        Migration(
            "agent_friendly_names_001",
            "UPDATE schedules SET title='Your brief' WHERE kind='mail-brief' AND title='Morning brief';"
            "UPDATE agent_sessions SET title='Your brief' WHERE agent='daily-prep' AND title='Morning brief';"
            "UPDATE agent_sessions SET title='First meeting' WHERE agent='interview' AND title='Know you better';",
        ),
        Migration(
            "agent_no_mail_suggestions_001",
            # Posty no longer suggests folders, Priority folders or filing whole groups of mail,
            # so the weekly review that made those suggestions goes, and what's waiting is cleared.
            "UPDATE trigger_runs SET status='skipped' WHERE status IN ('pending','running')"
            " AND schedule IN (SELECT id FROM schedules WHERE kind='mail-review');"
            "DELETE FROM schedules WHERE kind='mail-review';"
            "UPDATE mail_suggestions SET status='declined' WHERE status='open';"
            "UPDATE mail_categories SET priority_suggested=0 WHERE priority_suggested=1;"
            "DELETE FROM mail_category_votes WHERE name IN"
            " (SELECT name FROM mail_categories WHERE proposed=1);"
            "DELETE FROM mail_categories WHERE proposed=1;",
        ),
        scheduler.TASK_OVERDUE_MIGRATION,
        Migration(
            "agent_organizer_folded_001",
            # The Organizer folded into the lead, which now keeps tasks and reminders itself. Its
            # chats, team tasks and messages become the lead's, so nothing is left with no agent.
            "UPDATE agent_sessions SET agent='session' WHERE agent='organizer';"
            "UPDATE team_tasks SET owner='session' WHERE owner='organizer';"
            "UPDATE team_tasks SET assigner='session' WHERE assigner='organizer';"
            "UPDATE agent_channel SET sender_agent='session' WHERE sender_agent='organizer';"
            "UPDATE agent_channel SET sender='session' WHERE sender='organizer';"
            "UPDATE agent_channel SET recipient='session' WHERE recipient='organizer';"
            "DELETE FROM agent_card_overrides WHERE id='organizer';",
        ),
        tools.CAUSE_MIGRATION,
        Migration(
            "agent_session_queue_001",
            # Messages typed while the chat's agent works, sent together when it's free.
            "CREATE TABLE session_queue (id INTEGER PRIMARY KEY, session TEXT NOT NULL,"
            " text TEXT NOT NULL, created TEXT NOT NULL);"
            "CREATE INDEX session_queue_session ON session_queue (session, id);",
        ),
        runtime.WITH_MIGRATION,
        attached_items.PAGES_MIGRATION,
        Migration(
            "agent_sessions_seen_001",
            # The newest run the person has seen in each chat. Chats that exist already count as
            # seen, so nothing lights up on upgrade.
            "ALTER TABLE agent_sessions ADD COLUMN seen_turn INTEGER NOT NULL DEFAULT 0;"
            "UPDATE agent_sessions SET seen_turn = COALESCE("
            "(SELECT MAX(id) FROM agent_turns WHERE session = agent_sessions.id), 0);",
        ),
        Migration(
            "agent_turn_resumes_001",
            # How many times a run was picked up again after the app stopped mid-run, so one that
            # brings the app down each time doesn't do it forever.
            "ALTER TABLE agent_turns ADD COLUMN resumes INTEGER NOT NULL DEFAULT 0;",
        ),
        gateway.RAW_REPLIES_MIGRATION,
        gateway.RUN_RECORD_MIGRATION,
        gateway.CACHED_MIGRATION,
        tools.TURN_MIGRATION,
        agent_page.AUTHOR_MIGRATION,
        agent_page.ACTIVITY_TURN_MIGRATION,
        Migration(
            "agent_switches_001",
            # An agent's own switch on its plugin's page (2026-12-02); no row means on.
            "CREATE TABLE agent_switches (agent TEXT PRIMARY KEY, enabled INTEGER NOT NULL);",
        ),
        routines.MIGRATION,
        team.LONG_MIGRATION,
        rooms.MIGRATION,
        team.SESSIONS_MIGRATION,
        rooms.WAITING_MIGRATION,
        memory_rows.TOPIC_MIGRATION,
        memory_rows.REPLACED_MIGRATION,
        night_shift.MIGRATION,
        night_shift.READ_AGAIN_MIGRATION,
        night_shift.CHECKED_MIGRATION,
        night_shift.CHATS_MIGRATION,
        wakeups.MIGRATION,
        routines.OUTCOME_MIGRATION,
        wakeups.WAITS_MIGRATION,
        task_runs.MIGRATION,
        drafts.MIGRATION,
        Migration(
            "agent_sessions_effort_001",
            # How much the chat's model thinks, chosen beside its model (2026-12-09).
            "ALTER TABLE agent_sessions ADD COLUMN effort TEXT;",
        ),
        Migration(
            "agent_gemini_name_001",
            # Gemini CLI is gone; its models are `gemini…` now (2026-12-09).
            "UPDATE agent_models SET model = 'gemini' || substr(model, 11)"
            " WHERE model = 'gemini-cli' OR model LIKE 'gemini-cli/%';"
            " UPDATE agent_sessions SET model = 'gemini' || substr(model, 11)"
            " WHERE model = 'gemini-cli' OR model LIKE 'gemini-cli/%';",
        ),
        Migration(
            "agent_chat_choice_001",
            "CREATE TABLE agent_chat_choice (id INTEGER PRIMARY KEY CHECK (id = 1), model TEXT,"
            " effort TEXT);",
        ),
        Migration(
            "agent_sessions_pinned_001",
            "ALTER TABLE agent_sessions ADD COLUMN pinned INTEGER NOT NULL DEFAULT 0;",
        ),
        team.TITLE_MIGRATION,
        session_lines.MIGRATION,
        session_lines.QUESTIONS_MIGRATION,
        session_lines.ASKING_MIGRATION,
        session_lines.REOPENED_MIGRATION,
        wait_checks.MIGRATION,
        policy.KEEP_AUTO_MIGRATION,
        policy.SEND_ROW_MIGRATION,
    ],
)
_runtime: runtime.SessionRuntime | None = None
_triggers: triggers.Triggers | None = None
_scheduler: scheduler.Scheduler | None = None
_runtime_lock = threading.Lock()


def _startup(ctx: Context) -> None:
    global _runtime, _triggers, _scheduler
    guard.load_rules(ctx.config.home)
    # Installed plugins' agents join the team (PLUGIN_AGENTS_HOOKS_PLAN step 3).
    try:
        installs.load_agents(ctx)
    except Exception:
        structlog.get_logger().exception("plugin_agents_not_loaded")
    # A name changed in a card file reaches the chats and schedules titled after it.
    cards.sync(ctx.bus.db)
    # A process that ended cannot still be generating; resumed sessions start a new call.
    with ctx.bus.db.transaction() as tx:
        tx.execute(
            "UPDATE model_generation SET phase = 'stopped' WHERE phase IN ('queued', 'generating')"
        )
    # A start that finds the last one's work still running stops it first: left alone, its loop
    # went on polling a database that had closed, ten times a second (seen in tests 2026-12-01).
    _shutdown()
    with _runtime_lock:
        _runtime = runtime.SessionRuntime(ctx)
        _triggers = triggers.Triggers(ctx, _runtime)
        # What was being sent when the app closed waits for the person, before anything runs.
        outgoing.interrupted(ctx)
        _triggers.start()
        # Completion/hold listeners must exist before recovered workers can finish.
        _runtime.resume_after_restart()
        # By default it runs on each email. The hourly run follows the chosen mode, so a Home
        # that was on the old default of "both" stops running it.
        scheduler.set_hourly(ctx, mail_agent.mode(ctx) != "each")
        scheduler.start_built_ins(ctx)
        routines.adopt(ctx)
        _scheduler = scheduler.Scheduler(ctx, _runtime.prune_checkpoints)
        _scheduler.start()
        # What was open before matters existed becomes matters, once, and work takes its matter.
        matters.backfill(ctx)
        matters.adopt_all(ctx)
        # Sends whose handling failed before mail.sent carried its message.
        if mail_agent.repair_failed_sends(ctx):
            _triggers.wake.set()
        # Mail may have finished coming down while this wasn't running, or before it existed.
        synced = cast(MailStatus, mail.get_status(GetMailStatus(), ctx))
        _triggers.consider_learning(history_finished=synced.history_finished)
        # Each task goes on from where its steps say it stands.
        task_runs.sync(ctx, _runtime)


def _shutdown() -> None:
    global _runtime, _triggers, _scheduler
    with _runtime_lock:
        if _scheduler:
            _scheduler.stop()
            _scheduler = None
        if _triggers:
            _triggers.stop()
            _triggers = None
        if _runtime:
            _runtime.close()
            _runtime = None


@agent_module.on("data.exportRequested", "agent.export")
def export_agent(event: AppEvent, ctx: Context) -> None:
    """What the agents know about you: each memory row with whom it's for, and your feedback."""
    target = Path(str(event.payload["folder"]))
    lines = ["# Memory", ""]
    for row in memory_rows.listing(ctx):
        if row.status == "declined":
            continue
        scope = ", ".join(x for x in (row.agent, row.account, *row.who) if x)
        waiting = " (suggested, not kept)" if row.status == "proposed" else ""
        lines.append(f"- {row.text} — {row.kind} for {scope}, from {row.source}{waiting}")
    (target / "memory.md").write_text("\n".join(lines) + "\n", "utf-8")
    # What you did, one line each, as the agents read it (IL-26).
    done = ctx.bus.db.fetch_all(
        "SELECT time, action, artifact, artifact_id, old_value, new_value, refs, run"
        " FROM feedback WHERE actor = 'person' ORDER BY rowid"
    )
    (target / "feedback.jsonl").write_text(
        "".join(json.dumps(dict(row), ensure_ascii=False) + "\n" for row in done), "utf-8"
    )
    with ctx.bus.unit_of_work() as work:
        work.emit("data.exported", {"part": "agent"}, source="agent", trace_id=ctx.trace_id)


@agent_module.on("plugins.changed", "agent.plugin_agents_follow")
def plugin_agents_follow(event: AppEvent, ctx: Context) -> None:
    """A plugin installed, switched or removed: the team's agents follow at once."""
    installs.load_agents(ctx)


@agent_module.on("connectors.added", "agent.ask_first_on_risky_tools")
def ask_first_on_risky_tools(event: AppEvent, ctx: Context) -> None:
    """A built-in integration's tools that can change anything (PowerShell, the registry) start
    as Ask. What the person already set for a tool stays as they set it."""
    risky = [str(tool) for tool in event.payload.get("ask_first") or []]
    with ctx.bus.db.serialized():
        permissions = policy.load_permissions(ctx.bus.db)
        unset = {tool: "ask" for tool in risky if tool not in permissions.tools}
        if unset:
            tools = {**permissions.tools, **unset}
            policy.save_permissions(ctx.bus.db, permissions.model_copy(update={"tools": tools}))


@agent_module.on("matters.changed", "agent.brief_follows_matter")
def brief_follows_matter(event: AppEvent, ctx: Context) -> None:
    if event.payload.get("matter"):
        briefs.follow(ctx, int(event.payload["matter"]), event.payload.get("what"))


@agent_module.on("mail.triaged", "agent.brief_follows_triage")
@agent_module.on("thread.updated", "agent.brief_follows_thread")
def brief_follows_thread(event: AppEvent, ctx: Context) -> None:
    """A conversation's status or importance moved its matter: the brief follows. Opening or
    starring a mail changes nothing the line says, so its words stay the brief's own."""
    if event.payload.get("field") in {"read", "flagged", "named"}:
        return
    thread = event.payload.get("thread_id") or event.payload.get("id")
    matter = matters.matter_of(ctx.bus.db, int(thread)) if thread else None
    if matter is not None:
        briefs.follow(ctx, matter)


def _moves_a_line(event: dict[str, Any]) -> bool:
    """Whether a brief line says something else now: the to-do was ticked, kept, moved or removed.
    A suggestion, a note or a new name leaves the brief's own words."""
    if event.get("proposed") or (event.get("removed") or {}).get("proposed"):
        return False
    changes, old = event.get("changes"), event.get("old") or {}
    if changes is None:
        return True
    ticked = (changes.get("status") == "done") != (old.get("status") == "done")
    return ("status" in changes and ticked) or any(
        name in changes and changes[name] != old.get(name)
        for name in ("due", "due_at", "proposed", "fired")
    )


def _brief_follows_work(ctx: Context, kind: str, event: dict[str, Any]) -> None:
    if not _moves_a_line(event):
        return
    if event.get("id"):
        matter = matters.home(ctx.bus.db, kind, int(event["id"]))[0]
    elif gone := event.get("removed"):
        matter = gone["matter"] or matters.matter_of(ctx.bus.db, gone["thread"])
    else:
        return
    if matter is not None:
        # One removed wasn't done, so its line isn't crossed out.
        briefs.follow(ctx, matter, None if event.get("removed") else "finished")


@agent_module.on("reminders.changed", "agent.matter_follows_reminder")
def matter_follows_reminder(event: AppEvent, ctx: Context) -> None:
    """One ticked by the person finishes what it was for, as a task does, and back."""
    done = event.payload.get("done", event.payload.get("changes", {}).get("fired"))
    if event.payload.get("by") == "person" and done is not None:
        finish = conversations.work_finished if done else conversations.work_reopened
        finish(ctx, "reminder", int(event.payload["id"]))
    _brief_follows_work(ctx, "reminder", event.payload)


@agent_module.on("message.tagged", "agent.posty_tag")
def posty_tag(event: AppEvent, ctx: Context) -> None:
    """A tag decided at ingest: Posty answers in the room's chat when the room allows it."""
    rooms.on_tagged(ctx, current(), event.payload)
    # A DM waits for a quiet moment: the clock has to know when that is.
    if _scheduler:
        _scheduler.poke()


@agent_module.query("messages.roomSessions")
def room_sessions(query: ListRoomSessions, ctx: Context) -> RoomSessionList:
    """Each room's chat, and whether an agent is working in it, for the rooms' rows."""
    return _room_sessions(ctx)


def _room_sessions(ctx: Context) -> RoomSessionList:
    runtime = current()
    always = {row["kind"] for row in ctx.bus.db.fetch_all("SELECT kind FROM session_allowances")}
    return RoomSessionList(
        items=[
            RoomSession(
                room=row["room"],
                session=row["session"],
                running=runtime.active_turn(row["session"]) is not None,
                status=row["status"],
                always=policy.send_kind(row["room"]) in always,
            )
            for row in ctx.bus.db.fetch_all(
                "SELECT r.room, r.session, s.status FROM agent_room_sessions r"
                " JOIN agent_sessions s ON s.id = r.session"
            )
        ]
    )


@agent_module.command("messages.roomSession")
def room_session(command: OpenRoomSession, ctx: Context) -> RoomSession:
    return rooms.open_session(ctx, current(), command.id)


@agent_module.command("messages.askAgain")
def ask_before_sending(command: AskBeforeSending, ctx: Context) -> RoomSessionList:
    with ctx.bus.unit_of_work() as work:
        work.tx.execute(
            "DELETE FROM session_allowances WHERE kind = ?", (policy.send_kind(command.id),)
        )
        work.emit("messages.changed", {}, source="agent", trace_id=ctx.trace_id)
    return _room_sessions(ctx)


@agent_module.on("team.changed", "agent.team_changed")
def team_changed(event: AppEvent, ctx: Context) -> None:
    if _triggers:
        _triggers.wake.set()


def _card_list(ctx: Context) -> CardList:
    runtime = current()
    return CardList(
        cards=team.listing(ctx, lambda session: runtime.active_turn(session) is not None)
    )


@agent_module.query("agents.cards")
def agent_cards(query: ListCards, ctx: Context) -> CardList:
    return _card_list(ctx)


@agent_module.command("agent.rename")
def rename_agent(command: RenameAgent, ctx: Context) -> CardList:
    cards.rename(ctx.bus.db, command.id, command.name, command.handle)
    _cards_changed(ctx)
    return _card_list(ctx)


@agent_module.command("agent.setModel")
def set_agent_model(command: SetAgentModel, ctx: Context) -> CardList:
    """Settings › Models: which model one agent uses, or back to the default."""
    cards.set_model(ctx.bus.db, command.id, command.model)
    _cards_changed(ctx)
    return _card_list(ctx)


@agent_module.command("agent.resetName")
def reset_agent_name(command: ResetAgentName, ctx: Context) -> CardList:
    cards.reset_name(ctx.bus.db, command.id)
    _cards_changed(ctx)
    return _card_list(ctx)


@agent_module.command("agent.setMascot")
def set_agent_mascot(command: SetMascot, ctx: Context) -> CardList:
    cards.set_mascot(ctx.bus.db, command.id, command.seed)
    _cards_changed(ctx)
    return _card_list(ctx)


def _cards_changed(ctx: Context) -> None:
    with ctx.bus.unit_of_work() as work:
        work.emit("agents.changed", {}, source="person", trace_id=ctx.trace_id)


@agent_module.query("agents.map")
def get_agent_map(query: GetAgentMap, ctx: Context) -> AgentMap:
    runtime = current()
    return trace.agent_map(ctx, lambda session: runtime.active_turn(session) is not None)


@agent_module.query("runs.list")
def list_runs(query: ListRuns, ctx: Context) -> RunList:
    return RunList(runs=trace.recent_runs(ctx, query.limit, query.agent))


@agent_module.query("run.tree")
def get_run_tree(query: GetRunTree, ctx: Context) -> RunSpan:
    return trace.run_tree(ctx, query.turn)


@agent_module.command("monitor.seen")
def see_alerts(command: SeeAlerts, ctx: Context) -> AgentDone:
    with ctx.bus.unit_of_work() as work:
        work.tx.execute("UPDATE monitor_alerts SET seen = 1 WHERE seen = 0")
        work.emit("monitor.alerted", {}, source="person", trace_id=ctx.trace_id)
    return AgentDone()


@agent_module.query("skills.list")
def list_skills(query: ListSkills, ctx: Context) -> SkillList:
    return skills.listing(ctx)


@agent_module.command("skills.add")
def add_skill(command: AddSkill, ctx: Context) -> SkillList:
    """The person adds one from a link or text: on at once, since they gave it, with its own switch
    to turn it off (2026-12-02). Skills an agent proposes still wait for the person."""
    if command.url:
        try:
            files = skills.fetch(command.url)
        except httpx.HTTPError as error:
            raise CommandError(
                "skill.fetch", "That link couldn't be fetched. Check it and the network.", 422
            ) from error
        found = skills.propose(ctx, files, command.url, cards.PERSON)
    elif command.text:
        found = skills.propose(ctx, {skills.ENTRY: command.text}, "pasted", cards.PERSON)
    else:
        raise CommandError("skill.empty", "Give a link or the text of a SKILL.md.", 422)
    skills.decide(ctx, found.id, True)
    return skills.listing(ctx)


@agent_module.command("skills.decide")
def decide_skill(command: DecideSkill, ctx: Context) -> SkillList:
    skills.decide(ctx, command.id, command.approve)
    return skills.listing(ctx)


@agent_module.command("skills.reapprove")
def reapprove_skill(command: SkillName, ctx: Context) -> SkillList:
    skills.approve_current(ctx, command.name)
    return skills.listing(ctx)


@agent_module.command("skills.setEnabled")
def set_skill_enabled(command: SetSkillEnabled, ctx: Context) -> SkillList:
    skills.set_enabled(ctx, command.name, command.enabled)
    return skills.listing(ctx)


@agent_module.query("plugins.builtIn")
def list_built_in_plugins(query: GetBuiltInPlugins, ctx: Context) -> BuiltInPlugins:
    return installs.built_in_plugins(ctx)


@agent_module.command("agents.setEnabled")
def set_agent_enabled(command: SetAgentEnabled, ctx: Context) -> BuiltInPlugins:
    installs.set_agent_enabled(ctx, command.id, command.enabled)
    return installs.built_in_plugins(ctx)


@agent_module.command("plugins.setEnabled")
def set_plugin_enabled(command: SetPluginEnabled, ctx: Context) -> PluginList:
    return installs.set_enabled(ctx, command.name, command.enabled)


@agent_module.command("skills.remove")
def remove_skill(command: SkillName, ctx: Context) -> SkillList:
    skills.remove(ctx, command.name)
    return skills.listing(ctx)


@agent_module.query("team.tasks")
def list_team_tasks(query: ListTeamTasks, ctx: Context) -> TeamTaskList:
    return TeamTaskList(tasks=team.task_list(ctx.bus.db, query.open_only))


@agent_module.query("team.task")
def get_team_task(query: GetTeamTask, ctx: Context) -> TeamTaskView:
    return team.view(ctx.bus.db, query.id)


@agent_module.command("team.note")
def note_team_task(command: NoteOnTeamTask, ctx: Context) -> TeamTaskView:
    team.note_from_person(ctx, command.id, command.text)
    return team.view(ctx.bus.db, command.id)


@agent_module.command("team.cancel")
def cancel_team_task(command: CancelTeamTask, ctx: Context) -> TeamTaskView:
    """Stop: the task and everything it handed out, with any run doing them."""
    if team.get(ctx.bus.db, command.id) is None:
        raise CommandError("task.not_found", "That task no longer exists.", 404)
    for owner in team.stop_tree(ctx, command.id, team.PERSON, "Canceled by the person."):
        if current().active_turn(owner) is not None:
            current().stop(owner)
    return team.view(ctx.bus.db, command.id)


@agent_module.command("team.pause")
def pause_team_task(command: PauseTeamTask, ctx: Context) -> TeamTaskView:
    team.pause(ctx, command.id, team.PERSON)
    return team.view(ctx.bus.db, command.id)


@agent_module.command("team.resume")
def resume_team_task(command: ResumeTeamTask, ctx: Context) -> TeamTaskView:
    said = team.resume(ctx, command.id, team.PERSON)
    if said.startswith("Not resumed"):
        raise CommandError("task.over_budget", said.removeprefix("Not resumed: "), 409)
    if _triggers:
        _triggers.wake.set()
    return team.view(ctx.bus.db, command.id)


@agent_module.command("team.continue")
def continue_team_task(command: ContinueTeamTask, ctx: Context) -> TeamTaskView:
    said = team.continue_task(ctx, command.id, team.PERSON, command.note, command.budget_tokens)
    if said.startswith("Not continued"):
        raise CommandError("task.over_budget", said.removeprefix("Not continued: "), 409)
    if said.startswith("Task") and "can't be continued" in said:
        raise CommandError("task.closed", said, 409)
    if _triggers:
        _triggers.wake.set()
    return team.view(ctx.bus.db, command.id)


@agent_module.command("team.retry")
def retry_team_task(command: RetryTeamTask, ctx: Context) -> TeamTaskView:
    team.retry(ctx, command.id)
    return team.view(ctx.bus.db, command.id)


@agent_module.on("mail.needsTriage", "agent.triage")
def needs_triage(event: AppEvent, ctx: Context) -> None:
    if mail_agent.enabled(ctx):
        mail_agent.enqueue(
            ctx, int(event.payload["message_id"]), int(event.payload["thread_id"]), event=event.id
        )
        if _triggers:
            _triggers.wake.set()


@agent_module.on("mail.sent", "agent.person_replied")
def person_replied(event: AppEvent, ctx: Context) -> None:
    sent = MailSent.model_validate(event.payload)
    if mail_agent.handle_sent(ctx, sent.message_id, sent.thread_id, event.id) and _triggers:
        _triggers.wake.set()


@agent_module.on("mail.received", "agent.they_answered")
def they_answered(event: AppEvent, ctx: Context) -> None:
    mail_agent.they_answered(ctx, int(event.payload["message_id"]), int(event.payload["thread_id"]))
    # The agent links mail to matters after judging it. What a folder keeps from the AI never
    # joins one: matters are what the AI works from.


def conversation_work(event: AppEvent, ctx: Context) -> None:
    """Done, from anywhere, closes the conversation's work; opening it again brings that back."""
    if event.payload.get("field") != "status":
        return
    thread, value, old = (
        int(event.payload["thread_id"]),
        event.payload.get("value"),
        event.payload.get("old_value"),
    )
    if value == "resolved" and old != "resolved":
        closed = conversations.close_work(ctx, thread)
        matters.note(ctx, thread, "closed", "Conversation marked done",
                     f"Closed {closed} open item{'' if closed == 1 else 's'} with it" if closed else "", "person")  # fmt: skip
    elif old == "resolved" and value != "resolved":
        conversations.reopen_work(ctx, thread)
        matters.note(ctx, thread, "reopened", "Conversation opened again", by="person")


def conversation_task(event: AppEvent, ctx: Context) -> None:
    matters.follow_kept_tasks(ctx)
    removed = event.payload.get("removed")
    if removed and removed.get("proposed") and event.payload.get("by") == "person":
        matters.note(
            ctx, removed.get("thread"), "declined", f'Task: "{removed["title"]}"', by="person"
        )
    if not event.payload.get("id"):
        return
    now, before = event.payload.get("changes", {}), event.payload.get("old", {})
    if event.payload.get("by") != "person":
        # An agent finished a task. It never closes the rest of the matter by itself: it says
        # what's still open there, and the person decides.
        if now.get("status") == "done" and before.get("status") != "done":
            _tell_what_else_is_open(ctx, int(event.payload["id"]))
        return
    if now.get("proposed") is False and before.get("proposed"):
        accepted = ctx.bus.db.fetch_all(
            "SELECT title FROM tasks WHERE id = ?", (event.payload["id"],)
        )
        if accepted:
            matters.note(
                ctx,
                event.payload.get("thread"),
                "accepted",
                f'Task: "{accepted[0]["title"]}"',
                by="person",
            )
    if now.get("status") == "done" and before.get("status") != "done":
        title = ctx.bus.db.fetch_all("SELECT title FROM tasks WHERE id = ?", (event.payload["id"],))
        if title:
            matters.note(
                ctx,
                event.payload.get("thread"),
                "closed",
                f'Task done: "{title[0]["title"]}"',
                by="person",
            )
        conversations.work_finished(ctx, "task", int(event.payload["id"]))
    elif before.get("status") == "done" and now.get("status") not in {None, "done"}:
        title = ctx.bus.db.fetch_all("SELECT title FROM tasks WHERE id = ?", (event.payload["id"],))
        if title:
            matters.note(
                ctx,
                event.payload.get("thread"),
                "reopened",
                f'Task opened again: "{title[0]["title"]}"',
                by="person",
            )
        conversations.work_reopened(ctx, "task", int(event.payload["id"]))


def _tell_what_else_is_open(ctx: Context, task: int) -> None:
    rest = matters.related_open(ctx, f"task:{task}")
    if not rest.items:
        return
    names = "; ".join(item.title for item in rest.items[:5])
    channel.post(
        ctx,
        "tell",
        cards.name(ctx.bus.db, mail_agent.AGENT),
        f'I finished a task in "{rest.title}". Still open there: {names}. Open the matter to close the rest.',
    )


@agent_module.on("thread.updated", "agent.learn_from_corrections")
def learn_from_corrections(event: AppEvent, ctx: Context) -> None:
    """What the person changes teaches the agent. What an agent changes doesn't count."""
    # Here rather than a listener of its own: each listener slows every event for the rest.
    conversation_work(event, ctx)
    if event.payload.get("by", "person") != "person":
        return
    thread = int(event.payload["thread_id"])
    field = str(event.payload["field"])
    action = personalization.THREAD_ACTIONS.get(field)
    if action is None:
        return
    state = ctx.bus.db.fetch_all(
        "SELECT account,decision_version FROM threads WHERE id=?", (thread,)
    )
    if not state:
        return
    account = state[0]["account"]
    if event.payload.get("undo"):
        taken = feedback.undone(ctx.bus.db, thread, field, event.payload.get("old_value"))
        if taken:
            personalization.observe(
                ctx, "undone", "thread", str(thread), account=account, undo_of=taken
            )
        return
    sender = feedback.sender_of(ctx.bus.db, thread, signals.own_addresses(ctx))
    subject = ctx.bus.db.fetch_all("SELECT subject FROM threads WHERE id=?", (thread,))
    personalization.observe(
        ctx,
        action,
        "thread",
        str(thread),
        account=account,
        version=str(state[0]["decision_version"]),
        run=personalization.last_turn(ctx, thread),
        old=event.payload.get("old_value"),
        new=event.payload.get("value"),
        event_id=event.id,
        refs={
            "field": field,
            "email": thread,
            "sender": sender,
            "subject": subject[0]["subject"] if subject else None,
        },
    )


@agent_module.on("mail.changed", "agent.learn_when_enough_mail")
def learn_when_enough_mail(event: AppEvent, ctx: Context) -> None:
    if _triggers and event.payload.get("reason") != "group-learning":
        _triggers.consider_learning()


@agent_module.on("mail.changed", "agent.follow_folders")
@agent_module.on("rules.changed", "agent.follow_folders_rules")
@agent_module.on("categories.changed", "agent.follow_folders_categories")
@agent_module.on("thread.updated", "agent.follow_folders_thread")
def follow_folders(event: AppEvent, ctx: Context) -> None:
    """Mail filed into Kept from the AI, however it got there, leaves the AI's work."""
    if event.payload.get("reason") != "status":
        conversations.follow_folders(ctx)


@agent_module.on("mail.historyFinished", "agent.learn_when_history_finished")
def learn_when_history_finished(event: AppEvent, ctx: Context) -> None:
    if _triggers:
        _triggers.consider_learning(history_finished=True)


@agent_module.on("mail.sorted", "agent.learn_after_sorting")
def learn_after_sorting(event: AppEvent, ctx: Context) -> None:
    """Sorted or skipped, the wait is over: learning starts on what the AI may read."""
    if _triggers:
        _triggers.consider_learning(history_finished=True)


@agent_module.on("pst.progress", "agent.learn_from_pst")
def learn_from_pst(event: AppEvent, ctx: Context) -> None:
    if _triggers and event.payload.get("status") == "done":
        _triggers.consider_learning(history_finished=True)


@agent_module.on("mail.*", "agent.custom_triggers")
def custom_triggers(event: AppEvent, ctx: Context) -> None:
    if event.type in triggers.EVENT_CHOICES:
        _came(event, ctx)
        if _triggers:
            _triggers.on_event(event)


def _came(event: AppEvent, ctx: Context) -> None:
    """Mail, a message or a file, for whatever waits for it."""
    came = _runtime is not None and task_runs.came(ctx, _runtime, event)
    # Kept even while the app is starting or stopping: what it waited for comes once.
    if (wait_checks.came(ctx, _runtime, event) or came) and _triggers:
        _triggers.wake.set()


@agent_module.on("message.received", "agent.message_waits")
def message_waits(event: AppEvent, ctx: Context) -> None:
    _came(event, ctx)


@agent_module.on("documents.changed", "agent.file_waits")
def file_waits(event: AppEvent, ctx: Context) -> None:
    """A file added or changed goes to the tasks that wait for one."""
    _came(event, ctx)


@agent_module.on("task.*", "agent.task_work")
def task_work(event: AppEvent, ctx: Context) -> None:
    """Handed over, handed back, or changed by hand: Posty starts, stops or looks again."""
    if not _runtime:
        return
    task = int(event.payload["id"])
    if event.type == "task.handed":
        task_runs.handed(ctx, _runtime, task, str(event.payload["to"]))
    elif event.type == "task.edited":
        task_runs.edited(ctx, _runtime, task, str(event.payload["by"]))


@agent_module.on("schedule.due", "agent.schedule_due")
def schedule_due(event: AppEvent, ctx: Context) -> None:
    schedule = int(event.payload["id"])
    # Kept even while the app is starting or stopping: each comes due only once, and a routine
    # due as the app closed was skipped until its next time.
    if not wakeups.came_due(ctx, event.id, schedule):
        triggers.line_up_schedule(ctx, event.id, schedule)
        wake_triggers()


@agent_module.on("wakeups.changed", "agent.wakeups_changed")
def wakeups_changed(event: AppEvent, ctx: Context) -> None:
    if _scheduler:
        _scheduler.poke()
    wake_triggers()


@agent_module.query("wakeups.list")
def list_wakeups(query: ListWakeUps, ctx: Context) -> WakeUpList:
    if query.session is None:
        found = wakeups.finished(ctx.bus.db) if query.finished else wakeups.everywhere(ctx.bus.db)
        return WakeUpList(wakeups=wakeups.one_each(found.wakeups))
    return wakeups.listing(ctx.bus.db, query.session)


@agent_module.command("wakeups.runNow")
def run_wakeup_now(command: WakeUpId, ctx: Context) -> AgentDone:
    wakeups.run_now(ctx, command.id)
    return AgentDone()


@agent_module.command("wakeups.cancel")
def cancel_wakeup(command: WakeUpId, ctx: Context) -> AgentDone:
    wakeups.cancel(ctx, command.id)
    return AgentDone()


@agent_module.query("wakeups.get")
def get_wakeup(query: WakeUpId, ctx: Context) -> WakeUp:
    return wakeups.get(ctx.bus.db, query.id)


@agent_module.command("wakeups.save")
def save_wakeup(command: SaveWakeUp, ctx: Context) -> AgentDone:
    if command.when is not None and command.waits_for is not None:
        raise CommandError("wakeup.when", "Give a time or what to wait for, not both.", 422)
    wakeups.change(
        ctx,
        command.id,
        command.purpose,
        wakeups.due_at(command.when, None) if command.when is not None else None,
        waits.check(ctx.bus.db, command.waits_for) if command.waits_for is not None else None,
        command.title,
    )
    return AgentDone()


@agent_module.command("wakeups.seen")
def wakeup_seen(command: WakeUpId, ctx: Context) -> AgentDone:
    wakeups.seen(ctx, command.id)
    return AgentDone()


@agent_module.command("wakeups.undo")
def undo_wakeup_cancel(command: WakeUpId, ctx: Context) -> AgentDone:
    wakeups.undo(ctx, command.id)
    return AgentDone()


@agent_module.on("models.changed", "agent.triage_model_back")
def model_changed(event: AppEvent, ctx: Context) -> None:
    if _triggers:
        _triggers.model_changed()


@agent_module.on("reminders.changed", "agent.scheduler_reminders")
@agent_module.on("habits.changed", "agent.scheduler_habits")
def reminders_changed(event: AppEvent, ctx: Context) -> None:
    if _scheduler:
        _scheduler.poke()


agent_module.on_start.append(_startup)
agent_module.on_stop.append(_shutdown)


def current() -> runtime.SessionRuntime:
    if _runtime is None:
        raise CommandError("agent.not_ready", "The agent isn't ready yet.", 409)
    return _runtime


@agent_module.command("session.create")
def create_session(command: CreateSession, ctx: Context) -> SessionRow:
    row = current().create(
        command.title,
        command.context,
        command.agent,
        command.model,
        effort=command.effort,
        hand_over=command.hand_over,
    )
    if command.agent == "interview":
        request = mail_agent.interview_turn(ctx, row.id)
        if request.task:
            current()._set(row.id, untrusted=1)
        current().dispatch(request)
    return row


@agent_module.query("sessions.list")
def list_sessions(query: ListSessions, ctx: Context) -> SessionList:
    rows = ctx.bus.db.fetch_all(
        # A room's chat is listed with its room, not here.
        f"SELECT s.*, ({delete_chat.OWN}) AS own FROM agent_sessions s"  # noqa: S608
        " WHERE s.archived = ? AND s.title LIKE ?"
        " AND s.id NOT IN (SELECT session FROM agent_room_sessions)"
        # Pinned ones first, so an old one isn't among those left out.
        " ORDER BY s.pinned DESC, s.updated DESC LIMIT 200",
        (int(query.archived), f"%{query.query}%"),
    )
    running = ctx.bus.db.fetch_all(
        "SELECT COUNT(*) AS n FROM agent_sessions WHERE status = 'running'"
    )[0]["n"]
    previews = _previews(ctx.bus.db, [row["id"] for row in rows])
    return SessionList(
        sessions=[
            runtime._row(row).model_copy(
                update={"preview": previews.get(row["id"]), "own": bool(row["own"])}
            )
            for row in rows
        ],
        running=running,
        limit=ctx.config.agent.max_running_sessions,
    )


PREVIEW_CHARS = 140
# Markdown and citation links, which read as noise in a one-line preview.
CITE_LINK = re.compile(r"\[\d+\]\(#cite-\d+\)")
MARKUP = re.compile(r"[*_`#>|]+")


def _previews(db: Database, sessions: list[str]) -> dict[str, str]:
    """The start of each session's last reply, read in one pass."""
    if not sessions:
        return {}
    marks = ",".join("?" * len(sessions))
    rows = db.fetch_all(
        "SELECT t.session, json_extract(p.part, '$.delta') AS delta FROM agent_parts p"
        f" JOIN (SELECT session, MAX(id) AS id FROM agent_turns WHERE session IN ({marks})"  # noqa: S608
        " GROUP BY session) t ON p.turn = t.id"
        " WHERE json_extract(p.part, '$.type') = 'text-delta' ORDER BY p.id",
        tuple(sessions),
    )
    texts: dict[str, str] = {}
    for row in rows:
        so_far = texts.get(row["session"], "")
        if len(so_far) < PREVIEW_CHARS * 3:
            texts[row["session"]] = so_far + (row["delta"] or "")
    previews = {}
    for session, text in texts.items():
        clean = " ".join(MARKUP.sub("", CITE_LINK.sub("", text)).split())
        if clean:
            previews[session] = clean[:PREVIEW_CHARS]
    return previews


@agent_module.query("session.get")
def get_session(query: SessionAction, ctx: Context) -> SessionView:
    return current().view(query.id)


def model_waits() -> str | None:
    """Why what's queued waits for the model: signed out, over a limit, or away."""
    return _triggers.waiting_for_model if _triggers else None


@agent_module.query("session.lines")
def get_session_lines(query: SessionAction, ctx: Context) -> SessionLines:
    return session_lines.lines(ctx, query.id)


@agent_module.query("sessions.files")
def files_made(query: ListFilesMade, ctx: Context) -> FilesMade:
    return session_lines.files(ctx)


@agent_module.command("session.stop")
def stop_session(command: SessionAction, ctx: Context) -> AgentDone:
    current().stop(command.id)
    return AgentDone()


@agent_module.query("chat.entries")
def chat_entries_list(query: ListChatEntries, ctx: Context) -> ChatEntries:
    """What / and @ offer, from one registry the agents and plugins add to."""
    from nexusai.modules.agent import chat_entries

    return chat_entries.entries(ctx)


@agent_module.query("chat.things")
def chat_things(query: FindChatThings, ctx: Context) -> ChatThings:
    """What @ points at besides agents: mail, matters, tasks, documents and people."""
    from nexusai.modules.agent import chat_entries

    return chat_entries.find(ctx, query.text)


@agent_module.query("sessions.unread")
def unread_answers(query: ListUnreadAnswers, ctx: Context) -> UnreadAnswers:
    return current().unread()


@agent_module.command("session.seen")
def mark_seen(command: SessionAction, ctx: Context) -> AgentDone:
    """Opened, or open and in view when the answer came."""
    current().mark_seen(command.id)
    return AgentDone()


@agent_module.query("session.queue")
def session_queue(query: GetSessionQueue, ctx: Context) -> SessionQueue:
    return current().queued(query.session)


@agent_module.command("session.queue.add")
def queue_message(command: QueueMessage, ctx: Context) -> SessionQueue:
    return current().queue(command.session, command.text)


@agent_module.command("session.queue.edit")
def edit_queued(command: EditQueued, ctx: Context) -> SessionQueue:
    return current().edit_queued(command.id, command.text)


@agent_module.command("session.queue.remove")
def remove_queued(command: RemoveQueued, ctx: Context) -> SessionQueue:
    return current().remove_queued(command.id)


@agent_module.command("session.queue.sendNow")
def send_queue_now(command: SessionAction, ctx: Context) -> AgentDone:
    """Stops what the agent is doing; what's waiting goes as soon as it has stopped."""
    current().send_queue_now(command.id)
    return AgentDone()


@agent_module.command("session.rename")
def rename_session(command: RenameSession, ctx: Context) -> AgentDone:
    current().require_personal(command.id)
    current()._set(command.id, said=False, title=command.title)
    return AgentDone()


@agent_module.command("session.pin")
def pin_session(command: PinSession, ctx: Context) -> AgentDone:
    delete_chat.require_own(ctx.bus.db, command.id)
    current()._set(command.id, said=False, pinned=int(command.pinned))
    return AgentDone()


@agent_module.command("session.delete")
def delete_session(command: SessionAction, ctx: Context) -> AgentDone:
    """Not one agents may run (app_commands.py): it can't be undone."""
    current().delete(command.id)
    return AgentDone()


@agent_module.on("session.deleted", "agent.chat_files_go")
def chat_files_go(event: AppEvent, ctx: Context) -> None:
    """Again after the command's own clean-up, in case the app stopped before it was done."""
    delete_chat.clean_up(current(), event.payload["chats"], event.payload["tasks"])


@agent_module.command("session.archive")
def archive_session(command: SessionAction, ctx: Context) -> AgentDone:
    current().require_personal(command.id)
    current()._set(command.id, archived=1)
    return AgentDone()


@agent_module.query("approvals.list")
def list_approvals(query: ListApprovals, ctx: Context) -> ApprovalList:
    return runtime.approvals_view(ctx.bus.db)


@agent_module.command("approvals.decide")
def decide_approval(command: DecideApproval, ctx: Context) -> AgentDone:
    current().decide(command.id, command.choice)
    return AgentDone()


@agent_module.command("approvals.decideMany")
def decide_approvals(command: DecideApprovals, ctx: Context) -> AgentDone:
    current().decide_many(command.allow, command.deny, command.remember)
    return AgentDone()


@agent_module.query("permissions.get")
def get_permissions(query: GetPermissions, ctx: Context) -> Permissions:
    saved = policy.load_permissions(ctx.bus.db)
    return saved.model_copy(update={"mode": policy.active_mode_id(saved)})


@agent_module.command("permissions.save")
def save_permissions(command: Permissions, ctx: Context) -> Permissions:
    policy.save_permissions(ctx.bus.db, command)
    with ctx.bus.unit_of_work() as work:
        work.emit("permissions.changed", {}, source="agent", trace_id=ctx.trace_id)
    return command


@agent_module.query("guard.rules")
def get_guard_rules(query: GetGuardRules, ctx: Context) -> GuardRules:
    return guard.load_rules(ctx.config.home)


@agent_module.command("guard.save")
def save_guard_rules(command: GuardRules, ctx: Context) -> GuardRules:
    errors = guard.rule_errors(command)
    if errors:
        raise CommandError("guard.bad_rule", errors[0], 422)
    guard.save_rules(ctx.config.home, command)
    return command


@agent_module.command("guard.test")
def test_guard_rules(command: TestGuardRules, ctx: Context) -> GuardTestResult:
    return guard.test_rules(GuardRules(rules=command.rules), command.sample)


@agent_module.query("modelCall.get")
def get_model_call(query: GetModelCall, ctx: Context) -> ModelCallView:
    view = gateway.call_view(ctx.bus.db, query.id, query.session)
    if view is None:
        raise CommandError("model_call.not_found", "No model call has been made here yet.", 404)
    return view


@agent_module.query("modelReplies.get")
def get_raw_replies(query: GetRawReplies, ctx: Context) -> RawReplies:
    """A chat turn's replies as the model sent them, for developer options' "Copy raw reply"."""
    rows = gateway.raw_replies(ctx.bus.db, query.session, query.turn)
    return RawReplies(
        calls=[
            RawReply(
                call_id=int(row["call_id"]),
                time=str(row["time"]),
                model=str(row["model"]),
                status=str(row["status"]),
                error=row["error"],
                text=str(row["text"]),
            )
            for row in rows
        ]
    )


@agent_module.query("usage.get")
def get_usage(query: GetUsage, ctx: Context) -> UsageView:
    view = gateway.usage_view(ctx, query.period)
    # Which routines used it: the chats a routine runs in, by the agent that runs them.
    rows = ctx.bus.db.fetch_all(
        "SELECT s.title, SUM(m.input_tokens + m.output_tokens) AS n FROM model_calls m"
        " JOIN agent_sessions s ON s.id = m.session WHERE m.day >= ?"
        " AND (s.agent IN ('scheduled', 'daily-prep') OR s.agent LIKE 'schedule-%'"
        " OR s.agent LIKE 'trigger-%')"
        # A task handed to that agent runs in a chat of its own, and isn't a routine.
        " AND s.id NOT IN (SELECT owner_session FROM team_tasks WHERE owner_session IS NOT NULL)"
        " GROUP BY s.title ORDER BY n DESC LIMIT 8",
        (gateway.period_start(query.period),),
    )
    view.by_routine = [RoutineUsage(title=row["title"], tokens=int(row["n"])) for row in rows]
    return view


@agent_module.command("usage.setCap")
def set_daily_cap(command: SetDailyCap, ctx: Context) -> UsageView:
    if command.per_agent:
        daily = ctx.config.agent.daily_token_cap
        gateway.set_agent_cap(ctx.bus.db, command.daily_cap, gateway.daily_cap(ctx.bus.db, daily))
    else:
        gateway.set_cap(ctx.bus.db, command.daily_cap)
    # Work waiting at the old limit carries on now.
    if _triggers:
        _triggers.model_changed()
    return gateway.usage_view(ctx)


@agent_module.query("activity.list")
def list_activity(query: ListActivity, ctx: Context) -> ActivityList:
    rows = ctx.bus.db.fetch_all("SELECT * FROM activity ORDER BY id DESC LIMIT 200")
    return ActivityList(
        items=[
            ActivityRow(
                id=row["id"],
                time=row["time"],
                session=row["session"],
                summary=row["summary"],
                undoable=bool(row["undo_path"]) and not row["undone"],
                undone=bool(row["undone"]),
                turn=row["turn"],
            )
            for row in rows
        ]
    )


@agent_module.command("activity.undo")
def undo_activity(command: UndoActivity, ctx: Context) -> AgentDone:
    problem = tools.undo(ctx, command.id)
    if problem:
        raise CommandError("activity.not_undoable", problem, 422)
    return AgentDone()


@agent_module.command("session.setModel")
def set_session_model(command: SetSessionModel, ctx: Context) -> AgentDone:
    current().require_personal(command.id)
    current()._set(command.id, model=command.model, effort=command.effort)
    save_chat_choice(ChatChoice(model=command.model, effort=command.effort), ctx)
    return AgentDone()


@agent_module.query("chat.choice")
def chat_choice(query: GetChatChoice, ctx: Context) -> ChatChoice:
    rows = ctx.bus.db.fetch_all("SELECT model, effort FROM agent_chat_choice WHERE id = 1")
    return ChatChoice(model=rows[0]["model"], effort=rows[0]["effort"]) if rows else ChatChoice()


@agent_module.command("chat.choice.save")
def save_chat_choice(command: ChatChoice, ctx: Context) -> ChatChoice:
    """Kept whenever a chat's picker changes, a new chat's included, so the next chat starts on
    it; Settings' default only counts until one is picked."""
    with ctx.bus.unit_of_work() as work:
        work.tx.execute(
            "INSERT INTO agent_chat_choice (id, model, effort) VALUES (1, ?, ?)"
            " ON CONFLICT (id) DO UPDATE SET model = excluded.model, effort = excluded.effort",
            (command.model, command.effort),
        )
    return command


@agent_module.command("session.chooseVersion")
def choose_version(command: ChooseVersion, ctx: Context) -> SessionView:
    current().choose_version(command.id, command.turn)
    return current().view(command.id)


@agent_module.command("message.rate")
def rate_message(command: RateMessage, ctx: Context) -> AgentDone:
    current().rate(command.turn, command.value)
    return AgentDone()


@agent_module.query("session.context")
def session_context(query: SessionAction, ctx: Context) -> SessionContext:
    return SessionContext(items=attached_items.items(ctx, current().refs(query.id)))


@agent_module.command("session.attach")
def attach_to_session(command: AttachToSession, ctx: Context) -> SessionContext:
    current().attach(command.id, command.refs)
    return SessionContext(items=attached_items.items(ctx, current().refs(command.id)))


@agent_module.command("chat.readLink")
def read_link(command: ReadLink, ctx: Context) -> LinkRead:
    return attached_items.read_link(ctx, command.url)


@agent_module.command("session.setContext")
def set_session_context(command: SetSessionContext, ctx: Context) -> AgentDone:
    current().require_box(command.id)
    current()._set(command.id, context=json.dumps(command.context))
    return AgentDone()


# Memory: what the agents know about you, one row each (docs/INTELLIGENCE_LAYER.md §5).


@agent_module.command("prompts.useStarters")
def use_starter_prompts(command: UseStarters, ctx: Context) -> AgentDone:
    """Starts the Mail agent's instructions with the starter set, when it has none: a default the
    app ships, so active, with source Setup (decision 21). Nothing is overwritten."""
    if not memory_rows.listing(ctx, agent="mail", kind="instruction"):
        for name in STARTER_PROMPTS:
            text = prompts_builder.packaged(f"starter-{name}.md")
            for block in _blocks(text):
                memory_rows.write(
                    ctx,
                    text=block[:4000],
                    kind="instruction",
                    source="Setup",
                    status="active",
                    agent="mail",
                )
    return AgentDone()


def _blocks(text: str) -> list[str]:
    """A starter file as separate instructions: one per paragraph, a heading kept with what's
    under it."""
    blocks: list[str] = []
    heading = ""
    for block in (b.strip() for b in re.split(r"\n\s*\n", text.strip())):
        lines = block.splitlines()
        if lines and lines[0].lstrip().startswith("#"):
            title, rest = lines[0].lstrip("# ").strip(), "\n".join(lines[1:]).strip()
            if not rest:
                heading = f"{heading}\n{title}".strip()
                continue
            block = f"{title}\n{rest}"
        if block:
            blocks.append(f"{heading}\n{block}" if heading else block)
            heading = ""
    return blocks


@agent_module.query("memory.list")
def list_memory(query: ListMemory, ctx: Context) -> MemoryList:
    return MemoryList(
        rows=memory_rows.listing(ctx, agent=query.agent, status=query.status, kind=query.kind)
    )


@agent_module.command("memory.save")
def save_memory(command: SaveMemory, ctx: Context) -> MemoryRow:
    """The person's own row or edit: theirs, so active (or declined, to stop it being used)."""
    if ctx.actor != "person":
        raise CommandError("memory.review", "Only you can save on the Memory page.", 403)
    fields = command.model_dump(exclude={"id", "version"})
    fields["who"] = [w.strip().casefold() for w in command.who if w.strip()]
    if command.expires_at:
        fields["expires_at"] = command.expires_at.astimezone(UTC).isoformat()
    if command.id is None:
        row, _ = memory_rows.write(ctx, source="You", **fields)
        return row
    return memory_rows.edit(ctx, command.id, command.version or 0, **fields)


@agent_module.command("memory.resolve")
def resolve_memory(command: ResolveMemory, ctx: Context) -> MemoryRow:
    if ctx.actor != "person":
        raise CommandError("memory.review", "Only you can decide a suggestion.", 403)
    return memory_rows.resolve(ctx, command.id, command.answer, command.text)


@agent_module.query("memory.history")
def memory_history(query: MemoryHistory, ctx: Context) -> MemoryVersions:
    return MemoryVersions(versions=memory_rows.history(ctx, query.id))


@agent_module.command("memory.restore")
def restore_memory(command: RestoreMemory, ctx: Context) -> MemoryRow:
    return memory_rows.restore(ctx, command.id, command.version, command.to_version)


# Channels


@agent_module.query("channel.list")
def list_channel(query: ListChannel, ctx: Context) -> ChannelList:
    return channel.messages(ctx.bus.db)


@agent_module.command("channel.respond")
def respond_channel(command: RespondChannel, ctx: Context) -> AgentDone:
    row = channel.get(ctx.bus.db, command.id)
    channel.close(ctx, command.id, "answered", command.answer)
    if row["triage_message"]:
        # The Mail agent's best guess gets corrected with the real answer.
        mail_agent.enqueue(ctx, row["triage_message"], row["thread"], command.answer)
        if _triggers:
            _triggers.wake.set()
    if row["session"] and row["session"] != mail_agent.SESSION_ID:
        current().answered(row["session"])
    return AgentDone()


@agent_module.command("channel.dismiss")
def dismiss_channel(command: DismissChannel, ctx: Context) -> AgentDone:
    row = channel.get(ctx.bus.db, command.id)
    channel.close(ctx, command.id, "dismissed", None)
    if row["session"] and row["session"] != mail_agent.SESSION_ID and row["kind"] == "ask":
        current().answered(row["session"])
    return AgentDone()


@agent_module.query("quietHours.get")
def get_quiet_hours(query: GetQuietHours, ctx: Context) -> QuietHours:
    return channel.load_quiet(ctx.bus.db)


@agent_module.command("quietHours.save")
def save_quiet_hours(command: QuietHours, ctx: Context) -> QuietHours:
    channel.save_quiet(ctx.bus.db, command)
    return command


# Mail agent


@agent_module.query("triage.runs")
def thread_runs(query: GetThreadRuns, ctx: Context) -> ThreadRuns:
    return mail_agent.thread_runs(ctx, query.thread)


@agent_module.query("triage.estimate")
def triage_estimate(query: ListJobs, ctx: Context) -> TriageEstimate:
    return mail_agent.estimate(ctx)


@agent_module.command("triage.existing")
def triage_existing(command: TriageExisting, ctx: Context) -> TriageEstimate:
    if command.confirm:
        mail_agent.queue_existing(ctx)
        if _triggers:
            _triggers.wake.set()
    return mail_agent.estimate(ctx)


@agent_module.query("thread.summary")
def thread_summary(query: SummarizeThread, ctx: Context) -> ThreadSummary:
    return mail_agent.summary_view(ctx, query.id)


@agent_module.query("generation.get")
def get_generation(query: GetGeneration, ctx: Context) -> GenerationState:
    return gateway.generation_state(ctx, query)


@agent_module.command("thread.summarize")
def summarize_thread(command: SummarizeThread, ctx: Context) -> ThreadSummary:
    return mail_agent.summarize(ctx, command.id)


@agent_module.command("thread.draftReply")
def draft_thread_reply(command: DraftThreadReply, ctx: Context) -> DraftedReply:
    return mail_agent.draft_reply(ctx, command.id)


@agent_module.command("text.rewrite")
def rewrite_text(command: RewriteText, ctx: Context) -> RewrittenText:
    return RewrittenText(text=mail_agent.rewrite(ctx, command.text, command.how, command.ask))


# Schedules


def _schedule_list(ctx: Context) -> ScheduleList:
    rows = ctx.bus.db.fetch_all(
        f"SELECT * FROM schedules WHERE kind NOT IN ({','.join('?' * len(scheduler.NOT_ROUTINES))}) ORDER BY id",  # noqa: S608
        scheduler.NOT_ROUTINES,
    )
    brief = ctx.bus.db.fetch_all(
        "SELECT enabled, time, next_run FROM schedules WHERE kind = ?", (scheduler.BRIEF_KIND,)
    )
    night = ctx.bus.db.fetch_all(
        "SELECT id, time FROM schedules WHERE kind = ?", (scheduler.NIGHT_KIND,)
    )
    return ScheduleList(
        schedules=[scheduler.row_to_schedule(row) for row in rows],
        built_in=_built_in_routines(ctx),
        time_check_enabled=scheduler.time_check_enabled(ctx),
        live_mail_enabled=mail_agent.enabled(ctx),
        morning_brief_enabled=bool(brief and brief[0]["enabled"]),
        morning_brief_time=brief[0]["time"] if brief else None,
        morning_brief_next=brief[0]["next_run"] if brief and brief[0]["enabled"] else None,
        night_shift_enabled=scheduler.built_in_on(ctx, scheduler.NIGHT_KIND),
        night_shift_name=cards.name(ctx.bus.db, night_shift.AGENT),
        night_shift_id=night[0]["id"] if night else None,
        night_shift_waiting=night_shift.waiting(ctx.bus.db),
        night_shift_time=night[0]["time"] if night else None,
        night_shift_every=night_shift.every(ctx.bus.db),
        night_shift_next=night_shift.next_run(ctx.bus.db),
        nights=night_shift.nights(ctx.bus.db),
        night_parts={part: night_shift.part_on(ctx, part) for part in get_args(NightPart)},
    )


def _built_in_routines(ctx: Context) -> list[BuiltInRoutine]:
    """The routines that come with the app, from their files, with the state of the row that runs
    each one. A file whose row is missing is left out rather than shown as something it isn't."""
    db = ctx.bus.db
    found = []
    for file in plugins.routine_files():
        if file.table == "agent_triggers":
            rows = db.fetch_all("SELECT enabled FROM agent_triggers WHERE id = ?", (file.key,))
            time = next_run = routine = None
            last = routines.last_run(db, trigger=str(file.key))
        else:
            rows = db.fetch_all(
                "SELECT id, enabled, time, next_run FROM schedules WHERE kind = ?", (file.key,)
            )
            routine = rows[0]["id"] if rows else None
            time = rows[0]["time"] if rows else None
            next_run = rows[0]["next_run"] if rows and rows[0]["enabled"] else None
            last = routines.last_run(db, schedule=routine) if routine else None
        if not rows:
            continue
        plugin = next((p for p in plugins.built_in() if p.name == file.plugin), None)
        found.append(
            BuiltInRoutine(
                name=file.name,
                title=file.title,
                description=file.description,
                agent=file.agent,
                plugin=plugin.display_name if plugin else file.plugin,
                enabled=bool(rows[0]["enabled"]),
                time=time,
                next_run=next_run,
                routine=routine,
                last_run=last,
            )
        )
    return found


@agent_module.query("checks.list")
def list_checks(query: ListChecks, ctx: Context) -> CheckList:
    return checks.listing(ctx)


@agent_module.command("checks.save")
def save_check(command: SaveCheck, ctx: Context) -> CheckList:
    found = checks.save(ctx, command)
    routines.adopt(ctx)
    routines.trigger_changed(ctx, "check", command.id)
    if _scheduler:
        _scheduler.poke()
    return found


@agent_module.command("checks.remove")
def remove_check(command: CheckId, ctx: Context) -> CheckList:
    found = checks.remove(ctx, command.id)
    routines.adopt(ctx)
    return found


@agent_module.command("checks.run")
def run_check(command: CheckId, ctx: Context) -> CheckList:
    checks.run(ctx, command.id)
    return checks.listing(ctx)


RUNS_SHOWN = 10


@agent_module.query("routines.runs")
def routine_runs(query: ListRoutineRuns, ctx: Context) -> RoutineRuns:
    """A routine's latest runs, newest first: the same rows as on its own page."""
    return RoutineRuns(
        runs=routines.latest_runs(
            ctx.bus.db, RUNS_SHOWN, schedule=query.schedule, trigger=query.trigger
        )
    )


@agent_module.query("routines.list")
def list_routines(query: ListRoutines, ctx: Context) -> RoutineList:
    """Kept routines, or the proposals made from one chat (its cards)."""
    return routines.listing(ctx, query.proposed_in)


@agent_module.query("routines.get")
def get_routine(query: RoutineId, ctx: Context) -> RoutineDetail:
    return routines.detail(ctx, query.id)


@agent_module.query("routines.attention")
def routines_attention(query: GetCockpit, ctx: Context) -> RoutineList:
    """Routines whose last run needs the person or failed, until they look (Today)."""
    return routines.attention(ctx)


@agent_module.command("routines.keep")
def keep_routine(command: RoutineId, ctx: Context) -> RoutineList:
    routines.keep(ctx, command.id)
    if _scheduler:
        _scheduler.poke()
    return routines.listing(ctx)


@agent_module.command("routines.remove")
def remove_routine(command: RoutineId, ctx: Context) -> RoutineList:
    """No thanks on a proposal, or Remove on a routine's page."""
    routines.remove(ctx, command.id)
    return routines.listing(ctx)


@agent_module.command("routines.setEnabled")
def set_routine_enabled(command: SetRoutineEnabled, ctx: Context) -> RoutineList:
    routines.set_enabled(ctx, command.id, command.enabled)
    routine = routines.get(ctx.bus.db, command.id)
    if routine is not None and not command.enabled:
        if routine.kind == "time":
            _stop_running(ctx, schedule=int(routine.ref))
        elif routine.kind == "mail":
            _stop_running(ctx, trigger=routine.ref)
    if _scheduler:
        _scheduler.poke()
    return routines.listing(ctx)


@agent_module.command("routines.skipNext")
def skip_routine(command: SkipRoutine, ctx: Context) -> RoutineList:
    routines.skip_next(ctx, command.id, command.skip)
    if _scheduler:
        _scheduler.poke()
    return routines.listing(ctx)


@agent_module.query("routines.day")
def routine_day(query: GetRoutineDay, ctx: Context) -> RoutineDay:
    """Today's runs and wake-ups, done and to come (the Routines page's ruler)."""
    return routines.day(ctx)


@agent_module.command("routines.save")
def save_routine(command: SaveRoutine, ctx: Context) -> RoutineDetail:
    """The routine page's form: when it runs and what it does, as one change."""
    routine = routines.get(ctx.bus.db, command.id)
    if routine is None:
        raise CommandError("routine.not_found", "That routine no longer exists.", 404)
    if routine.kind == "time" and command.schedule is not None:
        _save_schedule(
            command.schedule.model_copy(update={"id": int(routine.ref)}), ctx, parts=command
        )
    elif routine.kind == "mail" and command.trigger is not None:
        _save_trigger(command.trigger.model_copy(update={"id": routine.ref}), ctx, parts=command)
    elif routine.kind == "check" and command.check is not None:
        save_check(command.check.model_copy(update={"id": int(routine.ref)}), ctx)
    else:
        raise CommandError("routine.kind", "That isn't how this routine starts.", 422)
    return routines.detail(ctx, command.id)


@agent_module.command("routines.setInputs")
def set_routine_inputs(command: SetRoutineInputs, ctx: Context) -> RoutineDetail:
    routines.set_fields(ctx, command.id, "Inputs changed", arguments=command.arguments)
    return routines.detail(ctx, command.id)


@agent_module.command("routines.restore")
def restore_routine(command: RestoreRoutine, ctx: Context) -> RoutineDetail:
    routines.restore(ctx, command.id, command.version)
    if _scheduler:
        _scheduler.poke()
    return routines.detail(ctx, command.id)


@agent_module.command("routines.seen")
def routine_seen(command: RoutineId, ctx: Context) -> AgentDone:
    routines.mark_seen(ctx, command.id)
    return AgentDone()


@agent_module.command("routines.runNow")
def run_routine_now(command: RoutineId, ctx: Context) -> AgentDone:
    routine = routines.get(ctx.bus.db, command.id)
    if routine is None:
        raise CommandError("routine.not_found", "That routine no longer exists.", 404)
    if routine.kind == "time":
        run_schedule_now(RunSchedule(id=int(routine.ref)), ctx)
        return AgentDone()
    if routine.kind == "check":
        checks.run(ctx, int(routine.ref))
        return AgentDone()
    raise CommandError("routine.on_mail", "A routine on mail runs when mail like it arrives.", 409)


@agent_module.command("routines.runAgain")
def run_again(command: RunAgain, ctx: Context) -> AgentDone:
    """A failed run, tried again: a schedule runs now; a trigger's run goes back in the queue with
    the same email, so it's done once, as if it had worked the first time."""
    rows = ctx.bus.db.fetch_all("SELECT * FROM trigger_runs WHERE id = ?", (command.run,))
    if not rows:
        raise CommandError("run.not_found", "That run is no longer kept.", 404)
    row = rows[0]
    if row["status"] != "failed" and row["result"] != "needs_you":
        raise CommandError("run.not_failed", "Only a run that failed can be tried again.", 409)
    if row["schedule"] is not None:
        run_schedule_now(RunSchedule(id=int(row["schedule"])), ctx)
        return AgentDone()
    if row["trigger"] == mail_agent.MAIL_TRIGGER:
        raise CommandError(
            "run.built_in",
            f"New mail is read again from {cards.name(ctx.bus.db, mail_agent.AGENT)}'s settings.",
            409,
        )
    with ctx.bus.unit_of_work() as work:
        work.tx.execute(
            "UPDATE trigger_runs SET status = 'pending', error = NULL, claim = NULL, result = NULL,"
            " summary = NULL, started = NULL WHERE id = ? AND status IN ('failed', 'done')",
            (command.run,),
        )
        work.emit("triggers.changed", {}, source="agent", trace_id=ctx.trace_id)
    if _triggers:
        _triggers.wake.set()
    return AgentDone()


@agent_module.query("plugins.list")
def list_plugins(query: ListPlugins, ctx: Context) -> PluginList:
    return installs.listing(ctx)


@agent_module.query("plugins.files")
def plugin_files(query: GetPluginFiles, ctx: Context) -> PluginFiles:
    return installs.files_of(ctx, query.name)


@agent_module.query("guide.pages")
def guide_pages(query: GetGuide, ctx: Context) -> Guide:
    """The NexusAI guide's pages for Help and guide: what the agents read, for the person."""
    return guide.pages(ctx)


@agent_module.query("plugins.file")
def plugin_file(query: ReadPluginFile, ctx: Context) -> PluginFile:
    return installs.file_of(ctx, query.name, query.path)


@agent_module.command("plugins.propose")
def propose_plugin(command: ProposePlugin, ctx: Context) -> InstalledPlugin:
    return installs.propose(ctx, command.source, "person")


@agent_module.command("plugins.addServers")
def add_plugin_servers(command: AddPluginServers, ctx: Context) -> InstalledPlugin:
    return installs.add_servers(ctx, command.name, command.values)


@agent_module.command("plugins.install")
def install_something(command: InstallSomething, ctx: Context) -> InstallResult:
    """The Integrations page's one box. The person typed it, so it's installed in one step."""
    return installs.install(ctx, command.source, "person")


@agent_module.command("plugins.export")
def export_plugin(command: PluginName, ctx: Context) -> ExportedPlugin:
    return ExportedPlugin(path=str(installs.export(ctx, command.name)))


@agent_module.command("plugins.remove")
def remove_plugin(command: PluginName, ctx: Context) -> PluginList:
    return installs.remove(ctx, command.name)


def _stop_running(ctx: Context, *, schedule: int | None = None, trigger: str | None = None) -> None:
    """Turning a routine off stops what it's running now, not only what it would run next (bug
    32). A run the person started themselves (Run now) is theirs and keeps going."""
    if _runtime is None:
        return
    where, value = ("schedule = ?", schedule) if schedule is not None else ("trigger = ?", trigger)
    for row in ctx.bus.db.fetch_all(
        f"SELECT session FROM trigger_runs WHERE {where} AND status = 'running' AND manual = 0"
        " AND session IS NOT NULL",
        (value,),
    ):
        _runtime.stop(row["session"])


@agent_module.command("schedules.setBuiltIn")
def set_built_in_routine(command: SetBuiltInRoutine, ctx: Context) -> ScheduleList:
    """Turns a built-in routine on or off, through the row that runs it."""
    file = next((f for f in plugins.routine_files() if f.name == command.name), None)
    if file is None:
        raise CommandError("routine.not_found", "There's no built-in routine with that name.", 404)
    if file.table == "agent_triggers":
        with ctx.bus.db.transaction() as tx:
            tx.execute(
                "UPDATE agent_triggers SET enabled = ? WHERE id = ?",
                (int(command.enabled), file.key),
            )
        if _triggers:
            _triggers.wake.set()
        if not command.enabled:
            _stop_running(ctx, trigger=str(file.key))
    else:
        scheduler.set_built_in(ctx, file.key, command.enabled)
        if not command.enabled:
            ids = ctx.bus.db.fetch_all("SELECT id FROM schedules WHERE kind = ?", (file.key,))
            for row in ids:
                _stop_running(ctx, schedule=row["id"])
        if _scheduler:
            _scheduler.poke()
    with ctx.bus.unit_of_work() as work:
        work.emit("schedule.changed", {}, source="agent", trace_id=ctx.trace_id)
        # The Mail agent's settings show the same switches.
        work.emit("mailAgent.changed", {}, source="agent", trace_id=ctx.trace_id)
    return _schedule_list(ctx)


@agent_module.query("schedules.list")
def list_schedules(query: ListSchedules, ctx: Context) -> ScheduleList:
    return _schedule_list(ctx)


def _not_a_wakeup(ctx: Context, schedule: int | None, kind: str = "") -> None:
    """A wake-up's time is changed only with the wake-up (wakeups.py), never as a schedule."""
    rows = ctx.bus.db.fetch_all("SELECT kind FROM schedules WHERE id = ?", (schedule,))
    if scheduler.WAKEUP_KIND in {kind, *(row["kind"] for row in rows)}:
        raise CommandError("schedule.wakeup", "A wake-up is changed in the chat it's in.", 409)


@agent_module.command("schedules.save")
def save_schedule(command: Schedule, ctx: Context) -> ScheduleList:
    return _save_schedule(command, ctx)


# What a schedule's next run is worked out from. Saved without changing these, it keeps the run it
# has: one just due isn't lost, and one skipped stays skipped.
_CADENCE = ("every", "time", "weekday", "month_day", "month", "date", "until", "timezone")


def _next_for(ctx: Context, command: Schedule) -> str | None:
    if not command.enabled:
        return None
    rows = ctx.bus.db.fetch_all("SELECT * FROM schedules WHERE id = ?", (command.id,))
    if rows and rows[0]["enabled"] and rows[0]["next_run"]:
        before = routines.schedule_from(rows[0])
        if all(getattr(before, key) == getattr(command, key) for key in _CADENCE):
            return str(rows[0]["next_run"])
    return scheduler.upcoming(command)


def _save_schedule(
    command: Schedule, ctx: Context, parts: SaveRoutine | None = None
) -> ScheduleList:
    _not_a_wakeup(ctx, command.id, command.kind)
    if command.kind in scheduler.BUILT_IN_KINDS:
        raise CommandError(
            "schedule.reserved",
            f"That schedule belongs to {cards.name(ctx.bus.db, mail_agent.AGENT)}.",
            422,
        )
    if command.timezone is None:
        previous = (
            ctx.bus.db.fetch_all("SELECT timezone FROM schedules WHERE id=?", (command.id,))
            if command.id
            else []
        )
        command = command.model_copy(
            update={
                "timezone": previous[0]["timezone"] if previous else scheduler.system_timezone()
            }
        )
    next_run = _next_for(ctx, command)
    values = (
        command.title,
        command.prompt,
        command.kind,
        command.every,
        command.time,
        command.weekday,
        command.date,
        int(command.enabled),
        command.token_limit,
        next_run,
        command.context_mode,
        command.keep_messages,
        command.timezone,
        command.month_day,
        command.month,
        command.until,
    )
    now = datetime.now(UTC).isoformat()
    with ctx.bus.unit_of_work() as work:
        if command.id is None:
            work.tx.execute(
                "INSERT INTO schedules (title, prompt, kind, every, time, weekday, date, enabled, token_limit, next_run, context_mode, keep_messages, timezone, month_day, month, until, created, updated)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (*values, now, now),
            )
        else:
            work.tx.execute(
                "UPDATE schedules SET title = ?, prompt = ?, kind = ?, every = ?, time = ?, weekday = ?, date = ?, enabled = ?, token_limit = ?, next_run = ?, context_mode = ?, keep_messages = ?, timezone = ?, month_day = ?, month = ?, until = ?, updated = ? WHERE id = ?",
                (*values, now, command.id),
            )
        if command.id is not None and not command.enabled:
            work.tx.execute(
                "UPDATE trigger_runs SET status = 'skipped', error = 'Schedule paused' WHERE schedule = ? AND status = 'pending' AND manual = 0",
                (command.id,),
            )
        work.emit("schedule.changed", {}, source="agent", trace_id=ctx.trace_id)
    if command.id is not None and not command.enabled:
        _stop_running(ctx, schedule=command.id)
    if _scheduler:
        _scheduler.poke()
    routines.adopt(ctx)
    routines.trigger_changed(ctx, "time", command.id, parts)
    return _schedule_list(ctx)


@agent_module.command("schedules.remove")
def remove_schedule(command: RemoveSchedule, ctx: Context) -> ScheduleList:
    _not_a_wakeup(ctx, command.id)
    _stop_running(ctx, schedule=command.id)
    with ctx.bus.unit_of_work() as work:
        work.tx.execute("DELETE FROM schedules WHERE id = ?", (command.id,))
        work.emit("schedule.changed", {}, source="agent", trace_id=ctx.trace_id)
    routines.adopt(ctx)
    return _schedule_list(ctx)


@agent_module.command("schedules.runNow")
def run_schedule_now(command: RunSchedule, ctx: Context) -> AgentDone:
    _not_a_wakeup(ctx, command.id)
    rows = ctx.bus.db.fetch_all("SELECT * FROM schedules WHERE id = ?", (command.id,))
    if not rows:
        raise CommandError("schedule.not_found", "That schedule no longer exists.", 404)
    going = ctx.bus.db.fetch_all(
        "SELECT status FROM trigger_runs WHERE schedule = ? AND trial = 0"
        " AND status IN ('pending', 'running') ORDER BY status DESC LIMIT 1",
        (command.id,),
    )
    if going:
        # Pressed twice, or just as its time came: one run, not two of the same.
        word = "running" if going[0]["status"] == "running" else "waiting to start"
        raise CommandError("schedule.going", f"It's already {word}.", 409)
    with ctx.bus.unit_of_work() as work:
        work.tx.execute(
            "UPDATE schedules SET last_run = ? WHERE id = ?",
            (datetime.now().astimezone().strftime("%Y-%m-%dT%H:%M"), command.id),
        )
        work.emit("schedule.changed", {}, source="agent", trace_id=ctx.trace_id)
    if _triggers:
        _triggers.fire_schedule(uuid.uuid4().hex, command.id, manual=True)
        _triggers.tick()
    return AgentDone()


@agent_module.query("mailAgent.get")
def get_mail_agent(query: GetMailAgentSettings, ctx: Context) -> MailAgentSettings:
    done, total = mail_agent.learning_progress(ctx)
    return MailAgentSettings(
        mode=mail_agent.mode(ctx),
        learn_emails=mail_agent.learn_count(ctx),
        learning_state=mail_agent.learning_state(ctx),
        learning_done=done,
        learning_total=total,
        tokens_per_email=mail_agent.APPROX_TOKENS_PER_MESSAGE,
        morning_brief=scheduler.built_in_on(ctx, scheduler.BRIEF_KIND),
    )


@agent_module.command("mailAgent.save")
def save_mail_agent(command: MailAgentSettings, ctx: Context) -> MailAgentSettings:
    scheduler.set_default(ctx, "mail_mode", command.mode)
    scheduler.set_hourly(ctx, command.mode != "each")
    if command.learn_emails is not None:
        mail_agent.set_learn_count(ctx, command.learn_emails)
    if command.morning_brief is not None:
        scheduler.set_built_in(ctx, scheduler.BRIEF_KIND, command.morning_brief)
    with ctx.bus.unit_of_work() as work:
        work.emit("mailAgent.changed", {}, source="agent", trace_id=ctx.trace_id)
    if _scheduler:
        _scheduler.poke()
    if _triggers:
        _triggers.wake.set()
    return command


@agent_module.query("mailAgent.knowledge")
def mail_agent_knowledge(query: GetAgentKnowledge, ctx: Context) -> AgentKnowledge:
    return knowledge.view(ctx)


@agent_module.query("agent.preview")
def agent_preview(query: PreviewAgent, ctx: Context) -> MailPreview:
    return knowledge.agent_preview(ctx, query.agent, query.text, query.thread)


@agent_module.command("agent.editPart")
def edit_agent_part(command: EditAgentPart, ctx: Context) -> PartVersions:
    if ctx.actor != "person":
        raise CommandError("agent.edit", "Only you can change an agent's role here.", 403)
    return agent_page.save(ctx, command.agent, command.part, command.text)


@agent_module.query("agent.partVersions")
def agent_part_versions(query: GetPartVersions, ctx: Context) -> PartVersions:
    return agent_page.versions(ctx.bus.db, query.agent, query.part)


@agent_module.command("agent.restorePart")
def restore_agent_part(command: RestoreAgentPart, ctx: Context) -> PartVersions:
    if ctx.actor != "person":
        raise CommandError("agent.edit", "Only you can change an agent's role here.", 403)
    return agent_page.restore(ctx, command.agent, command.part, command.version)


@agent_module.query("run.view")
def run_view(query: GetRunView, ctx: Context) -> RunView:
    return agent_page.run_view(ctx, query.turn)


@agent_module.command("mailAgent.tryIt")
def try_mail_agent(command: TryAgent, ctx: Context) -> RunView:
    return knowledge.try_it(ctx, command.thread)


@agent_module.query("mailAgent.preview")
def mail_agent_preview(query: PreviewMail, ctx: Context) -> MailPreview:
    return knowledge.preview(ctx, query.thread)


@agent_module.command("mailAgent.readMore")
def mail_agent_read_more(command: ReadMoreMail, ctx: Context) -> AgentDone:
    if _triggers is None:
        raise CommandError("agent.not_ready", "The agent isn't ready yet.", 409)
    _triggers.read_more(command.count)
    with ctx.bus.unit_of_work() as work:
        work.emit("mailAgent.changed", {}, source="agent", trace_id=ctx.trace_id)
    return AgentDone()


@agent_module.query("suggestions.list")
def list_suggestions(query: ListMailSuggestions, ctx: Context) -> MailSuggestionList:
    return MailSuggestionList(suggestions=suggestions.waiting(ctx))


@agent_module.command("suggestions.decide")
def decide_suggestion(command: DecideMailSuggestion, ctx: Context) -> AgentDone:
    suggestions.decide(ctx, command.id, command.accept)
    return AgentDone()


@agent_module.command("mailAgent.runNow")
def run_mail_agent(command: RunMailAgent, ctx: Context) -> MailAgentRun:
    if _triggers is None:
        raise CommandError("agent.not_ready", "The agent isn't ready yet.", 409)
    outcome = _triggers.run_mail_now()
    return MailAgentRun(outcome="started" if outcome == "started" else "nothing")


@agent_module.query("context.get")
def get_context(query: GetContextSettings, ctx: Context) -> ContextSettings:
    return context.load_settings(ctx.bus.db, ctx.config)


@agent_module.command("context.save")
def save_context(command: ContextSettings, ctx: Context) -> ContextSettings:
    context.save_settings(ctx.bus.db, command)
    with ctx.bus.unit_of_work() as work:
        work.emit("context.changed", {}, source="agent", trace_id=ctx.trace_id)
    return command


@agent_module.query("budgets.get")
def get_budgets(query: GetBudgetSettings, ctx: Context) -> BudgetSettings:
    return team.budget_settings(ctx)


@agent_module.command("budgets.save")
def save_budgets(command: BudgetSettings, ctx: Context) -> BudgetSettings:
    if team.save_budget_settings(ctx, command) and _triggers:
        _triggers.wake.set()
    return team.budget_settings(ctx)


@agent_module.command("session.compact")
def compact_session(command: SessionAction, ctx: Context) -> CompactResult:
    return CompactResult(compacted=current().compact(command.id))


@agent_module.command("brief.react")
def react_to_brief(command: ReactToBrief, ctx: Context) -> BriefReacted:
    """The next brief reads this, and the person sees it under What it knows."""
    artifact = (
        ctx.bus.db.fetch_all(
            "SELECT * FROM brief_artifacts WHERE id=? AND session=?",
            (command.artifact, command.session),
        )
        if command.artifact
        else []
    )
    if not artifact:
        latest = briefs.latest(ctx)
        if command.artifact or not latest or latest["session"] != command.session:
            raise CommandError(
                "brief.not_found", "That brief is no longer available. Reload and try again.", 404
            )
        artifact = [latest]
    item = artifact[0]
    said = command.comment.strip()
    # Their words about the brief are an instruction for it, in force from the next one (IL-23).
    row, _ = memory_rows.write(
        ctx,
        text=said,
        kind="instruction",
        source="You",
        status="active",
        agent="daily-prep",
        evidence=[said],
    )
    personalization.observe(
        ctx,
        "reacted",
        "brief",
        str(item["id"]),
        account=item["account"],
        run=item["turn"],
        new={"comment": said, "memory": row.id},
    )
    return BriefReacted(comment=said, memory=row.id)


@agent_module.command("brief.tick")
def tick_brief_line(command: TickBriefLine, ctx: Context) -> AgentDone:
    if not briefs.tick(ctx, command.artifact, command.text, command.done):
        raise CommandError(
            "brief.not_found", "That brief is no longer available. Reload and try again.", 404
        )
    return AgentDone()


@agent_module.query("agents.registry")
def agents_registry(query: ListAgents, ctx: Context) -> AgentRegistry:
    runtime = current()
    return AgentRegistry(
        agents=registry.entries(ctx, lambda session: runtime.active_turn(session) is not None)
    )


@agent_module.query("triggers.list")
def list_triggers(query: GetTriggers, ctx: Context) -> TriggerList:
    return triggers.list_triggers(ctx)


def wake_triggers() -> None:
    """Something to start is waiting, such as a routine's try."""
    if _triggers:
        _triggers.wake.set()


@agent_module.command("triggers.save")
def save_trigger(command: SaveTrigger, ctx: Context) -> TriggerList:
    return _save_trigger(command, ctx)


def _save_trigger(
    command: SaveTrigger, ctx: Context, parts: SaveRoutine | None = None
) -> TriggerList:
    result = triggers.save_trigger(ctx, command)
    routines.adopt(ctx)
    routines.trigger_changed(ctx, "mail", command.id, parts)
    # New mail's own trigger holds its mail while it's off; a routine's pause drops what waits.
    if command.id and command.id != mail_agent.MAIL_TRIGGER and not command.enabled:
        with ctx.bus.db.transaction() as tx:
            routines.drop_waiting(tx, "mail", command.id)
        _stop_running(ctx, trigger=command.id)
    if _triggers:
        _triggers.wake.set()
    return result


@agent_module.command("triggers.remove")
def remove_trigger(command: RemoveTrigger, ctx: Context) -> TriggerList:
    _stop_running(ctx, trigger=command.id)
    found = triggers.remove_trigger(ctx, command.id)
    routines.adopt(ctx)
    return found


@agent_module.command("schedules.setDefaults")
def set_defaults(command: SetDefaults, ctx: Context) -> ScheduleList:
    if command.time_check_enabled is not None:
        scheduler.set_default(ctx, "time_check_enabled", command.time_check_enabled)
    if command.live_mail_enabled is not None:
        with ctx.bus.db.transaction() as tx:
            tx.execute(
                "UPDATE agent_triggers SET enabled = ? WHERE id = ?",
                (int(command.live_mail_enabled), mail_agent.MAIL_TRIGGER),
            )
        if _triggers:
            _triggers.wake.set()
    if command.morning_brief_enabled is not None:
        # The same switch as the Mail agent's settings: one place decides whether it runs.
        scheduler.set_built_in(ctx, scheduler.BRIEF_KIND, command.morning_brief_enabled)
        if _scheduler:
            _scheduler.poke()
    if command.morning_brief_time is not None:
        scheduler.set_built_in_time(ctx, scheduler.BRIEF_KIND, command.morning_brief_time)
        if _scheduler:
            _scheduler.poke()
    if command.night_shift_time is not None:
        scheduler.set_built_in_time(ctx, scheduler.NIGHT_KIND, command.night_shift_time)
        scheduler.set_default(ctx, night_shift.MOVED_KEY, memory_rows.now())
        if _scheduler:
            _scheduler.poke()
    if command.night_shift_enabled is not None:
        scheduler.set_built_in(ctx, scheduler.NIGHT_KIND, command.night_shift_enabled)
        if _scheduler:
            _scheduler.poke()
    if command.night_shift_every is not None:
        scheduler.set_default(ctx, night_shift.EVERY_KEY, str(command.night_shift_every))
    for part, on in (command.night_parts or {}).items():
        scheduler.set_default(ctx, f"night_{part}", on)
    with ctx.bus.unit_of_work() as work:
        work.emit("schedule.changed", {}, source="agent", trace_id=ctx.trace_id)
        if command.morning_brief_enabled is not None:
            # The Mail agent's settings show the same switch.
            work.emit("mailAgent.changed", {}, source="agent", trace_id=ctx.trace_id)
    return _schedule_list(ctx)


# Background and Today


INDEX_NAMES = {"mail": "Mail", "document": "Documents"}
LAST_SEEN = "today_last_seen"
DUE_LIMIT = 10


def _index_health(info: IndexInfo) -> tuple[Any, str]:
    counts = f"{info.indexed - info.stale} of {info.total} ready"
    if info.state == "off":
        return "off", "Search by meaning is off"
    if info.state == "out_of_date":
        return "problem", f"{info.stale} built with older settings"
    return ("working", counts) if info.state == "partial" else ("ok", counts)


def _health(ctx: Context, status: MailStatus) -> list[HealthItem]:
    mail_states: dict[str, tuple[Any, str]] = {
        "live": ("ok", f"Up to date, {status.messages} messages"),
        "off": ("off", "Not connected"),
        "paused": ("off", "Paused"),
        "failed": ("problem", status.message or "It couldn't sign in"),
        "offline": ("problem", status.message or "It can't reach the server"),
    }
    mail_state, mail_detail = mail_states.get(status.state, ("working", "Downloading"))
    try:
        gateway.resolve_provider(ctx)
        waiting = _triggers.waiting_for_model if _triggers else None
        model = ("problem", waiting) if waiting else ("ok", "Connected")
    except providers.ModelNotConfigured:
        model = ("off", "Not connected")
    engine = semantic.engine()
    meaning = engine.status() if engine is not None else None
    indexes = [
        (
            f"index-{info.kind}",
            f"{INDEX_NAMES[info.kind]} index",
            _index_health(info),
            "/settings?section=local-models",
        )
        for info in (meaning.indexes if meaning else [])
    ]
    linked = [row for row in connectors.list_mcp(ctx)]
    broken = [row for row in linked if row["state"] != "ok"]
    outside = (
        ("off", "None added")
        if not linked
        else ("problem", f"{len(broken)} of {len(linked)} need a look")
        if broken
        else ("ok", f"{len(linked)} connected")
    )
    copies = backups.listing(ctx.config.home)
    backup = ("ok", "Saved") if copies else ("off", "None yet")
    failed = len(ctx.bus.failed_events())
    listeners = ("problem", f"{failed} failed") if failed else ("ok", "None failed")
    rows = [
        ("mail", "Mail", (mail_state, mail_detail), "/settings?section=connectors"),
        ("connectors", "Other connectors", outside, "/settings?section=connectors"),
        ("model", "Model", model, "/settings?section=models"),
        *indexes,
        ("backup", "Last backup", backup, "/settings?section=home"),
        ("events", "Background handlers", listeners, "/backoffice?section=logs"),
    ]
    return [
        HealthItem(
            id=key,
            label=label,
            state=shown[0],
            detail=shown[1],
            link=link,
            when=copies[0].time.isoformat() if key == "backup" and copies else None,
        )
        for key, label, shown, link in rows
    ]


@agent_module.query("cockpit.view")
def cockpit_view(query: GetCockpit, ctx: Context) -> Cockpit:
    rows = ctx.bus.db.fetch_all(
        "SELECT id, title, kind, next_run FROM schedules WHERE enabled = 1 AND next_run IS NOT NULL"
        " AND kind NOT IN (?, ?) ORDER BY next_run LIMIT 5",
        (scheduler.NIGHT_KIND, scheduler.WAKEUP_KIND),
    )
    # The mail status is the costly part of both, so it's worked out once (2026-11-29).
    status = cast(MailStatus, mail.get_status(GetMailStatus(), ctx))
    return Cockpit(
        jobs=_jobs(ctx, status),
        upcoming=[UpcomingRun(id=r["id"], title=r["title"], when=r["next_run"]) for r in rows],
        health=_health(ctx, status),
    )


@agent_module.query("pipelines.list")
def list_pipelines(query: ListPipelines, ctx: Context) -> PipelineList:
    return PipelineList(pipelines=pipelines.views(ctx))


@agent_module.command("pipelines.pause")
def pause_pipeline(command: PausePipeline, ctx: Context) -> PipelineList:
    pipelines.entry(command.id).pause(ctx, command.paused)
    return PipelineList(pipelines=pipelines.views(ctx))


@agent_module.command("pipelines.stop")
def stop_pipeline(command: RunPipeline, ctx: Context) -> PipelineList:
    entry = pipelines.entry(command.id)
    if entry.stop is None:
        raise CommandError("pipelines.cant_stop", "This one has nothing to stop.", 409)
    entry.stop(ctx)
    return PipelineList(pipelines=pipelines.views(ctx))


@agent_module.command("pipelines.more")
def more_pipeline(command: PipelineMore, ctx: Context) -> PipelineList:
    entry = pipelines.entry(command.id)
    if entry.more is None:
        raise CommandError("pipelines.cant_stop", "This one has no more to fetch.", 409)
    entry.more(ctx, command.count)
    return PipelineList(pipelines=pipelines.views(ctx))


@agent_module.command("pipelines.run")
def run_pipeline(command: RunPipeline, ctx: Context) -> PipelineList:
    pipelines.entry(command.id).run(ctx)
    return PipelineList(pipelines=pipelines.views(ctx))


@agent_module.query("cockpit.events")
def cockpit_events(query: GetCockpitEvents, ctx: Context) -> CockpitEvents:
    return cockpit.events(query, ctx)


@agent_module.query("jobs.list")
def list_jobs(query: ListJobs, ctx: Context) -> JobList:
    return JobList(jobs=_jobs(ctx, cast(MailStatus, mail.get_status(GetMailStatus(), ctx))))


def _jobs(ctx: Context, syncing: MailStatus) -> list[Job]:
    db = ctx.bus.db
    jobs: list[Job] = []
    # Without a model nothing moves, and the row says so rather than "running".
    stalled = bool(model_waits())
    reading, read_total = mail_agent.learning_progress(ctx)
    if mail_agent.learning_state(ctx) == "reading" and read_total:
        jobs.append(
            Job(
                id="mail-learning",
                kind="trigger",
                title=f"{cards.name(db, mail_agent.AGENT)} reading your past mail",
                status="waiting for the model" if stalled else "running",
                progress=reading,
                total=read_total,
                link=f"/agent/sessions/{mail_agent.SESSION_ID}",
            )
        )
    if syncing.state in {"syncing", "backfilling"}:
        jobs.append(
            Job(
                id="mail-sync",
                kind="sync",
                title="Downloading mail",
                status=syncing.state,
                progress=syncing.done if syncing.total else None,
                total=syncing.total or None,
                link="/settings?section=connectors",
            )
        )
    exporting = mail_export.progress
    if exporting.running:
        jobs.append(
            Job(
                id="data-export",
                kind="export",
                title="Exporting your data",
                status="running",
                progress=exporting.done,
                total=exporting.total or None,
                link="/settings?section=home",
            )
        )
    looking = pst_search.search.status
    if looking.state == "running":
        jobs.append(
            Job(
                id="pst-search",
                kind="pst-search",
                title="Looking for PST files",
                status=looking.place or "running",
                link="/settings?section=connectors",
            )
        )
    for identifier, upload in pst_upload.in_progress():
        jobs.append(
            Job(
                id=f"upload-{identifier}",
                kind="pst-upload",
                title=f"Sending {upload.name}",
                status="running",
                progress=upload.received,
                total=upload.size,
                link="/settings?section=connectors",
            )
        )
    reading = db.fetch_all("SELECT COUNT(*) AS n FROM documents WHERE status = 'pending'")[0]["n"]
    if reading:
        jobs.append(
            Job(
                id="documents-reading",
                kind="reading",
                title="Reading documents",
                status="running",
                total=reading,
                link="/documents/uploaded",
            )
        )
    for row in db.fetch_all(
        "SELECT * FROM pst_imports WHERE status IN ('queued', 'running', 'paused') ORDER BY id DESC"
    ):
        jobs.append(
            Job(
                id=f"pst-{row['id']}",
                kind="pst",
                title=row["name"],
                status=row["status"],
                progress=row["position"],
                total=row["total"],
                link="/settings?section=connectors",
            )
        )
    engine = semantic.engine()
    if engine is not None:
        semantic_status = engine.status()
        jobs += [
            Job(
                id=f"model-{model.id}",
                kind="model",
                title="Downloading the search model",
                status="downloading",
                progress=model.downloaded_bytes,
                total=model.size_bytes,
                link="/settings?section=local-models",
            )
            for model in semantic_status.models
            if model.state == "downloading"
        ]
        if semantic_status.indexing:
            jobs.append(
                Job(
                    id="semantic-index",
                    kind="index",
                    title="Preparing search by meaning",
                    status="running",
                    # Documents being renewed are still to do, though search finds them meanwhile.
                    progress=semantic_status.indexed
                    - sum(
                        info.stale for info in semantic_status.indexes if info.kind == "document"
                    ),
                    total=semantic_status.total,
                    link="/settings?section=local-models",
                )
            )
    # Reading past mail is one job, shown above with its progress, not again as the queue.
    waiting = mail_agent.new_mail_waiting(ctx)
    if waiting:
        status = "waiting for the model" if stalled else "running"
        jobs.append(
            Job(
                id="triage",
                kind="triage",
                title=cards.name(db, mail_agent.AGENT),
                status=status,
                progress=None,
                total=waiting,
                link=f"/agent/sessions/{mail_agent.SESSION_ID}",
            )
        )
    # Long-running tasks, held or working, with their state (A6). Their chats aren't listed again.
    for row in db.fetch_all(
        "SELECT * FROM team_tasks WHERE long_running = 1 AND state NOT IN"
        " ('verified','rejected','failed','canceled') ORDER BY id DESC LIMIT 20"
    ):
        done = sum(1 for step in json.loads(row["plan"] or "[]") if step.get("state") == "done")
        steps = len(json.loads(row["plan"] or "[]"))
        jobs.append(
            Job(
                id=f"task-{row['id']}",
                kind="task",
                title=team.title_of(row),
                status=row["state"],
                progress=done if steps else None,
                total=steps or None,
                link=f"/agent/sessions/{row['owner_session'] or row['assigner_session']}",
            )
        )
    # A chat already shown as one of the jobs above isn't listed a second time as itself.
    shown = {job.link for job in jobs}
    for row in db.fetch_all(
        "SELECT id, title, status, agent FROM agent_sessions WHERE status IN ('queued', 'running', 'waiting') ORDER BY updated DESC"
    ):
        if f"/agent/sessions/{row['id']}" in shown:
            continue
        jobs.append(
            Job(
                id=f"session-{row['id']}",
                kind="schedule"
                if row["agent"] in {"scheduled", "daily-prep"}
                or row["agent"].startswith(("schedule-", "trigger-"))
                else "session",
                title=row["title"],
                status=row["status"],
                link=f"/agent/sessions/{row['id']}",
            )
        )
    return jobs


def _quiet_days(last_date: str) -> int:
    try:
        return max((datetime.now(UTC) - datetime.fromisoformat(last_date)).days, 0)
    except TypeError, ValueError:
        return 0


def _today_thread(row: Any) -> TodayThread:
    return TodayThread(
        id=row["id"], subject=row["subject"], people=json.loads(row["participants"])[:3], importance=row["importance"],
        status=row["status"], category=row["category"], last_date=row["last_date"], why=row["why"],
        quiet_days=_quiet_days(row["last_date"]), next_action=row["next_action"], follow_up_on=row["follow_up_on"],
    )  # fmt: skip


@agent_module.query("today.view")
def today_view(query: GetToday, ctx: Context) -> TodayView:
    db = ctx.bus.db
    account = accounts.current_account(ctx.config)
    needs = db.fetch_all(
        "SELECT * FROM threads WHERE account = ? AND in_inbox = 1 AND (status = 'waiting_on_you'"
        " OR (importance = 'high' AND status IN ('none', 'fyi')))"
        " ORDER BY importance = 'high' DESC, last_date DESC LIMIT 20",
        (account,),
    )
    local_day = datetime.now().astimezone().strftime("%Y-%m-%d")
    chase = db.fetch_all(
        "SELECT * FROM threads WHERE account = ? AND in_trash = 0 AND status = 'waiting_on_others'"
        " AND follow_up_on IS NOT NULL AND follow_up_on <= ? ORDER BY follow_up_on LIMIT 20",
        (account, local_day),
    )
    waiting = db.fetch_all(
        "SELECT * FROM threads WHERE account = ? AND in_trash = 0 AND status = 'waiting_on_others'"
        " AND (follow_up_on IS NULL OR follow_up_on > ?) ORDER BY last_date DESC LIMIT 20",
        (account, local_day),
    )
    automated = db.fetch_all(
        "SELECT COUNT(*) AS n FROM threads WHERE account = ? AND in_inbox = 1 AND unread_count > 0 AND category_source = 'rule'",
        (account,),
    )[0]["n"]
    artifact = briefs.latest(ctx)
    prep_session = artifact["session"] if artifact else None
    prep_text = artifact["text"] if artifact else None
    prep_sources = (
        [SourceRef.model_validate(source) for source in json.loads(artifact["sources"] or "[]")]
        if artifact
        else []
    )
    prep_at = artifact["created"] if artifact else None
    prep_updated = artifact["updated"] if artifact else None
    prep_sections = None
    if artifact and artifact["sections"]:
        saved = json.loads(artifact["sections"])
        prep_sections = BriefSections(
            lead=[
                BriefLine(**line)
                for line in briefs.lead_lines(ctx, saved, json.loads(artifact["sources"] or "[]"))
            ],
            new=[BriefLine(**line) for line in briefs.lines_of(saved.get("new"))],
            open=[BriefLine(**line) for line in briefs.lines_of(saved.get("open"))],
        )
    prep_done = [
        DoneItem(title=item["title"], when=item["when"], why=item["why"])
        for item in briefs.done_since(ctx, briefs.since_yesterday())
    ]
    comment = feedback.brief_comment(db, artifact["id"]) if artifact else ""
    freshness = "none"
    if artifact:
        freshness = (
            "stale"
            if _brief_overdue(ctx, datetime.fromisoformat(artifact["created"]))
            else "partial"
            if artifact["partial"]
            else "fresh"
        )
        failed = db.fetch_all(
            "SELECT 1 FROM trigger_runs r JOIN schedules s ON s.id=r.schedule WHERE s.kind='mail-brief' AND r.status='failed' AND r.time > ? LIMIT 1",
            (artifact["created"],),
        )
        if failed:
            freshness = "failed"
    due = _due_items(ctx)
    return TodayView(
        brief=_brief(_waiting_for_person(ctx), due, len(needs)),
        needs_you=[_today_thread(row) for row in needs],
        follow_ups=[_today_thread(row) for row in chase],
        waiting=[_today_thread(row) for row in waiting],
        automated_count=automated,
        prep_session=prep_session,
        prep_text=prep_text,
        prep_sections=prep_sections,
        prep_updated=prep_updated,
        prep_done=prep_done,
        prep_sources=prep_sources,
        prep_at=prep_at,
        prep_artifact=artifact["id"] if artifact else None,
        prep_run=artifact["turn"] if artifact else None,
        prep_freshness=freshness,
        prep_comment=comment,
        due=due,
    )


def _waiting_for_person(ctx: Context) -> int:
    """Everything an agent is holding for an answer, the same as the Needs you list."""
    return int(
        ctx.bus.db.fetch_all(
            "SELECT (SELECT COUNT(*) FROM tool_approvals WHERE status = 'pending')"
            " + (SELECT COUNT(*) FROM channel_messages WHERE kind = 'ask' AND status = 'open')"
            " + (SELECT COUNT(*) FROM tasks WHERE proposed = 1 AND status NOT IN ('done', 'stopped'))"
            " + (SELECT COUNT(*) FROM reminders WHERE proposed = 1 AND completed IS NULL)"
            " + (SELECT COUNT(*) FROM mail_categories WHERE proposed = 1)"
            " + (SELECT COUNT(*) FROM mail_suggestions WHERE status = 'open') AS n"
        )[0]["n"]
    )


def _brief(waiting: int, due: list[DueItem], important: int) -> str:
    """Built from facts with no model call, so the page never waits on one."""
    if waiting:
        first = (
            f"{waiting} thing{'' if waiting == 1 else 's'} need{'s' if waiting == 1 else ''} you."
        )
    elif important:
        first = f"{important} important email{'' if important == 1 else 's'} to look at."
    else:
        first = "Nothing needs you right now."
    if not due:
        return first
    late = next((item for item in due if item.overdue), None)
    item = late or due[0]
    return f"{first} {item.title} is {'overdue' if late else 'due today'}."


# How long a morning run has to write its brief before the last one counts as out of date.
BRIEF_GRACE = timedelta(minutes=30)


def _brief_overdue(ctx: Context, created: datetime) -> bool:
    """Out of date only once a scheduled morning brief should have replaced it. Read after
    midnight, last evening's brief is still the newest there is, and isn't stale for that."""
    rows = ctx.bus.db.fetch_all(
        "SELECT time FROM schedules WHERE kind='mail-brief' AND enabled=1 ORDER BY time LIMIT 1"
    )
    if not rows:
        return False
    try:
        hour, minute = (int(part) for part in str(rows[0]["time"]).split(":")[:2])
    except ValueError:
        return False
    now = datetime.now().astimezone()
    due = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if due > now:
        due -= timedelta(days=1)
    return now >= due + BRIEF_GRACE and created.astimezone() < due


def _due_items(ctx: Context) -> list[DueItem]:
    db = ctx.bus.db
    now = datetime.now().astimezone()
    today = now.strftime("%Y-%m-%d")
    items: list[DueItem] = []
    for row in db.fetch_all(
        "SELECT id, title, due, thread FROM tasks WHERE proposed = 0 AND status NOT IN ('done', 'stopped') AND due IS NOT NULL AND due <= ? ORDER BY due",
        (today,),
    ):
        items.append(
            DueItem(
                kind="task",
                title=row["title"],
                when=row["due"],
                overdue=row["due"] < today,
                link="/planner",
                task_id=row["id"],
                source_ref=thread_source(db, row["thread"]),
            )
        )
    for row in db.fetch_all(
        # One that went off waits for its tick. One that goes with a task is that task's.
        "SELECT title, COALESCE(rang_at, due_at) AS at, thread FROM reminders WHERE proposed = 0"
        " AND completed IS NULL AND COALESCE(rang_at, due_at) <= ?"
        " AND NOT EXISTS (SELECT 1 FROM tasks WHERE tasks.id = reminders.task) ORDER BY at",
        (f"{today}T23:59",),
    ):
        items.append(
            DueItem(
                kind="reminder",
                title=row["title"],
                when=row["at"],
                overdue=row["at"][:10] < today,
                link="/planner",
                source_ref=thread_source(db, row["thread"]),
            )
        )
    items.sort(key=lambda item: (not item.overdue, item.when))
    return items[:DUE_LIMIT]


def _seen(ctx: Context) -> str | None:
    rows = ctx.bus.db.fetch_all("SELECT value FROM agent_defaults WHERE key = ?", (LAST_SEEN,))
    return rows[0]["value"] if rows else None


@agent_module.query("matters.brief")
def matters_brief(query: GetMattersBrief, ctx: Context) -> MattersBrief:
    return matters.brief(ctx, _seen(ctx))


@agent_module.query("matters.week")
def matters_week(query: GetMattersWeek, ctx: Context) -> MattersWeek:
    return matters.week(ctx, query.start, query.days)


@agent_module.query("matters.list")
def matters_list(query: ListMatters, ctx: Context) -> MatterList:
    return MatterList(matters=matters._matters(ctx, query.include_done))


@agent_module.query("matters.get")
def matters_get(query: GetMatter, ctx: Context) -> MatterDetail:
    return matters.detail(ctx, query.id)


@agent_module.command("matters.done")
def matters_done(command: MatterAction, ctx: Context) -> MatterDone:
    return MatterDone(closed=matters.done(ctx, command.id))


@agent_module.command("matters.dismiss")
def matters_dismiss(command: MatterAction, ctx: Context) -> MatterDone:
    """Not useful for me: closes the matter, kept apart from done (2026-11-29). One feedback row,
    linked to its emails and the brief that showed it (IL-17)."""
    threads = [
        r["thread"]
        for r in ctx.bus.db.fetch_all(
            "SELECT thread FROM matter_threads WHERE matter=?", (command.id,)
        )
    ]
    closed = matters.dismiss(ctx, command.id)
    brief = briefs.latest(ctx)
    personalization.observe(
        ctx,
        "dismissed",
        "matter",
        str(command.id),
        account=accounts.current_account(ctx.config),
        run=brief["turn"] if brief else None,
        refs={"matter": command.id, "emails": threads},
    )
    return MatterDone(closed=closed)


@agent_module.command("matters.undismiss")
def matters_undismiss(command: MatterAction, ctx: Context) -> AgentDone:
    matters.undismiss(ctx, command.id)
    return AgentDone()


@agent_module.command("matters.reopen")
def matters_reopen(command: MatterAction, ctx: Context) -> AgentDone:
    matters.reopen(ctx, command.id)
    return AgentDone()


@agent_module.command("matters.unlink")
def matters_unlink(command: UnlinkThread, ctx: Context) -> MatterDone:
    matters.unlink(ctx, command.thread)
    return MatterDone()


@agent_module.query("matters.events")
def matters_events(query: GetMatterEvents, ctx: Context) -> MatterEvents:
    return matters.events(ctx, query.id, query.before)


@agent_module.query("matters.related")
def matters_related(query: GetMatterRelated, ctx: Context) -> MatterRelated:
    return matters.related_open(ctx, query.ref)


@agent_module.command("matters.closeItems")
def matters_close_items(command: CloseMatterItems, ctx: Context) -> MatterDone:
    return MatterDone(closed=matters.close_items(ctx, command.trigger, command.close, command.keep))


@agent_module.command("matters.reopenItems")
def matters_reopen_items(command: ReopenMatterItems, ctx: Context) -> MatterDone:
    return MatterDone(closed=matters.reopen_items(ctx, command.refs))


@agent_module.command("matters.merge")
def matters_merge(command: MergeMatters, ctx: Context) -> MatterDone:
    matters.merge(ctx, command.id, command.into)
    return MatterDone()


@agent_module.command("matters.unmerge")
def matters_unmerge(command: MatterAction, ctx: Context) -> MatterDone:
    matters.unmerge(ctx, command.id)
    return MatterDone()


@agent_module.command("matters.attach")
def matters_attach(command: AttachToMatter, ctx: Context) -> MatterDone:
    matters.attach(ctx, command.matter, command.ref, command.why)
    return MatterDone()


@agent_module.command("today.markSeen")
def mark_today_seen(command: MarkTodaySeen, ctx: Context) -> AgentDone:
    scheduler.set_default(ctx, LAST_SEEN, datetime.now(UTC).isoformat())
    return AgentDone()


@agent_module.command("tasks.start")
def start_task(command: StartTask, ctx: Context) -> PlannerDone:
    """What's ready goes out, and Posty begins."""
    task_setup.start(ctx, command.id)
    return PlannerDone(id=command.id)


@agent_module.command("tasks.send")
def send_messages(command: SendMessages, ctx: Context) -> PlannerDone:
    """The person's own Send on messages kept ready."""
    prepared.send_many(ctx, current(), command.ids)
    return PlannerDone()


@agent_module.command("session.answer")
def answer_session(command: AnswerSession, ctx: Context) -> AgentDone:
    current().answer(command.id, command.answer)
    return AgentDone()


@agent_module.query("tools.catalog")
def tool_catalog(query: GetToolCatalog, ctx: Context) -> ToolCatalog:
    permissions = policy.load_permissions(ctx.bus.db)
    return ToolCatalog(
        tools=[
            ToolInfo(
                name=entry.name,
                group=entry.group,
                label=entry.label,
                description=entry.description,
                level=policy.tool_level(permissions, entry),
                section=policy.section_of(entry),
                own_default=entry.default is not None,
            )
            for entry in policy.TOOL_ENTRIES
            if entry.name != "make_picture" or makes_pictures(ctx)
        ],
        sections=[ToolSection(name=name, note=note) for name, note in policy.SECTIONS],
    )


@agent_module.query("feedback.list")
def list_feedback(query: ListFeedback, ctx: Context) -> FeedbackList:
    return FeedbackList(rows=feedback.listing(ctx.bus.db, query.action, query.limit))


@agent_module.query("agentQueue.get")
def get_agent_queue(query: GetAgentQueue, ctx: Context) -> AgentQueue:
    counts = {
        row["status"]: row["n"]
        for row in ctx.bus.db.fetch_all(
            "SELECT status,COUNT(*) n FROM trigger_runs GROUP BY status"
        )
    }
    oldest = ctx.bus.db.fetch_all("SELECT MIN(time) time FROM trigger_runs WHERE status='pending'")[
        0
    ]["time"]
    rows = ctx.bus.db.fetch_all(
        "SELECT r.id,COALESCE(s.title,t.title,r.trigger) title,r.status,r.time,r.error,r.session FROM trigger_runs r LEFT JOIN schedules s ON s.id=r.schedule LEFT JOIN agent_triggers t ON t.id=r.trigger WHERE r.status IN ('pending','running','failed') ORDER BY CASE r.status WHEN 'failed' THEN 0 WHEN 'pending' THEN 1 ELSE 2 END,r.time LIMIT 30"
    )
    return AgentQueue(
        pending=counts.get("pending", 0),
        running=counts.get("running", 0),
        failed=counts.get("failed", 0),
        oldest_pending=oldest,
        items=[AgentQueueItem(**dict(row)) for row in rows],
    )


@agent_module.command("agentQueue.act")
def act_agent_queue(command: QueueAction, ctx: Context) -> AgentDone:
    with ctx.bus.unit_of_work() as work:
        row = work.tx.execute(
            "SELECT status,trigger,event FROM trigger_runs WHERE id=?", (command.id,)
        ).fetchone()
        if not row:
            raise CommandError("queue.not_found", "That work is no longer available.", 404)
        allowed = {"failed", "skipped"} if command.action == "retry" else {"pending"}
        if row["status"] not in allowed:
            raise CommandError(
                "queue.changed", "This work changed. Reload before trying again.", 409
            )
        work.tx.execute(
            "UPDATE trigger_runs SET status=?,error=?,turn=NULL,session=NULL,manual=1 WHERE id=?",
            (
                "pending" if command.action == "retry" else "skipped",
                None if command.action == "retry" else "Cancelled by the person",
                command.id,
            ),
        )
        if (
            command.action == "retry"
            and row["trigger"] == mail_agent.MAIL_TRIGGER
            and row["event"].startswith(bulk_learning.PREFIX)
        ):
            batch = int(row["event"][len(bulk_learning.PREFIX) :])
            work.tx.execute(
                "UPDATE mail_learning_batches SET attempts=0,error=NULL WHERE id=?", (batch,)
            )
            work.tx.execute(
                "UPDATE mail_learning_reviews SET state='learning',updated=? WHERE account=(SELECT account FROM mail_learning_batches WHERE id=?)",
                (mail_agent._now(), batch),
            )
            work.tx.execute(
                "INSERT INTO agent_defaults(key,value) VALUES(?,'reading') ON CONFLICT(key) DO UPDATE SET value='reading'",
                (mail_agent.LEARNING_STATE,),
            )
        work.emit("queue.changed", {}, source="agent", trace_id=ctx.trace_id)
    if _triggers:
        _triggers.wake.set()
    return AgentDone()


@agent_module.on("session.queueChanged", "agent.task_message_taken_back")
def task_message_taken_back(event: AppEvent, ctx: Context) -> None:
    """A task that stayed open for a message of theirs is done once they take it back."""
    if (
        _runtime is not None
        and planner_work.of_chat(ctx.bus.db, event.payload["session"]) is not None
    ):
        task_runs.sync(ctx, _runtime)


@agent_module.on("tasks.changed", "agent.observe_task_outcomes")
def observe_task_outcomes(event: AppEvent, ctx: Context) -> None:
    conversation_task(event, ctx)
    if _runtime:
        # Ticked, removed, opened again or put back, by anyone.
        task_runs.sync(ctx, _runtime)
    _brief_follows_work(ctx, "task", event.payload)
    if event.payload.get("by") != "person" or not event.payload.get("id"):
        return
    changes = event.payload.get("changes", {})
    old = event.payload.get("old", {})
    if changes.get("status") == "done" and old.get("status") != "done":
        action = "completed"
    elif old.get("status") == "done" and changes.get("status") != "done":
        action = "reopened"
    elif changes.get("proposed") is False and old.get("proposed"):
        action = "accepted"
    else:
        return
    thread = event.payload.get("thread")
    found = (
        ctx.bus.db.fetch_all("SELECT account FROM threads WHERE id=?", (thread,)) if thread else []
    )
    personalization.observe(
        ctx,
        action,
        "task",
        str(event.payload["id"]),
        account=found[0]["account"] if found else None,
        old=old,
        new=changes,
        event_id=event.id,
        refs={"email": thread} if thread else {},
    )


@agent_module.command("mailAgent.retryLearning")
def retry_learning(command: GetMailAgentSettings, ctx: Context) -> AgentDone:
    account = accounts.current_account(ctx.config)
    interview = ctx.bus.db.fetch_all(
        "SELECT r.interview FROM mail_learning_reviews r JOIN agent_sessions s ON s.id=r.interview WHERE r.account=? AND r.state='asking' AND s.status IN ('failed','stopped')",
        (account,),
    )
    if interview:
        with ctx.bus.db.transaction() as tx:
            tx.execute(
                "UPDATE mail_learning_reviews SET interview=NULL WHERE account=? AND interview=?",
                (account, interview[0]["interview"]),
            )
        mail_agent.set_learning_state(ctx, "asking")
        if _triggers:
            _triggers.wake.set()
        return AgentDone()
    if mail_agent.learning_state(ctx) != "failed":
        raise CommandError("learning.changed", "There is no failed learning wrap-up to retry.", 409)
    if ctx.bus.db.fetch_all(
        "SELECT 1 FROM mail_learning_batches WHERE account=? AND status!='done' AND attempts>=3 LIMIT 1",
        (accounts.current_account(ctx.config),),
    ):
        bulk_learning.queue(ctx, retry_failed=True, limit_groups=0)
    else:
        mail_agent.set_learning_state(ctx, "reading")
    if _triggers:
        _triggers.wake.set()
    return AgentDone()


@agent_module.query("mail.organization")
def mail_organization(query: GetMailStatus, ctx: Context) -> MailOrganization:
    return MailOrganization.model_validate(bulk_learning.overview(ctx))


@agent_module.command("mail.learning.finish")
def finish_mail_learning(command: FinishMailLearning, ctx: Context) -> MailOrganization:
    review = bulk_learning.overview(ctx)
    if review["state"] != "asking":
        raise CommandError(
            "learning.not_asking", "Wait until grouped learning finishes before continuing.", 409
        )
    bulk_learning.finalize(ctx, command.importance)
    if _triggers:
        _triggers.wake.set()
    return MailOrganization.model_validate(bulk_learning.overview(ctx))
