import json
import re
import shutil
import threading
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast

import httpx
import structlog

from nexusai.contracts.agent import (
    ActivityList,
    ActivityRow,
    AddPluginServers,
    AddSkill,
    AgentChannelList,
    AgentDone,
    AgentKnowledge,
    AgentMap,
    AgentQueue,
    AgentQueueItem,
    AgentRegistry,
    AnswerSession,
    ApprovalList,
    AttachToMatter,
    BriefLine,
    BriefReacted,
    BriefSections,
    BudgetSettings,
    BuiltInPlugins,
    BuiltInRoutine,
    CancelTeamTask,
    CardList,
    ChangeLearnedNote,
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
    ContextItem,
    ContextSettings,
    ContinueTeamTask,
    CreateSession,
    DecideApproval,
    DecideApprovals,
    DecideMailSuggestion,
    DecideMemoryProposal,
    DecideSkill,
    DismissChannel,
    DoneItem,
    DraftedReply,
    DraftThreadReply,
    DueItem,
    EditQueued,
    ExpireLearnedNote,
    ExportedPlugin,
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
    GetPermissions,
    GetPluginFiles,
    GetPreferences,
    GetQuietHours,
    GetRawReplies,
    GetRunTree,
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
    ListActivity,
    ListAgentChannel,
    ListAgents,
    ListApprovals,
    ListCards,
    ListChannel,
    ListChatEntries,
    ListChecks,
    ListJobs,
    ListMailSuggestions,
    ListMatters,
    ListMemory,
    ListPipelines,
    ListPlugins,
    ListPrompts,
    ListRoutineRuns,
    ListRoutines,
    ListRuns,
    ListSchedules,
    ListSessions,
    ListSkills,
    ListTeamTasks,
    ListUnreadAnswers,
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
    MemoryList,
    MergeMatters,
    ModelCallView,
    NoteOnTeamTask,
    PausePipeline,
    PauseTeamTask,
    Permissions,
    PipelineList,
    PipelineMore,
    PluginFile,
    PluginFiles,
    PluginList,
    PluginName,
    PreferenceDecision,
    PreferenceHistory,
    PreferenceList,
    PreferencePreview,
    PreferenceSimulation,
    PreferenceVersions,
    PreviewAgent,
    PreviewMail,
    PreviewPreference,
    PromptFile,
    PromptHistory,
    PromptLayer,
    PromptList,
    PromptVersion,
    PromptVersions,
    ProposePlugin,
    QueueAction,
    QueueMessage,
    QuietHours,
    RateMessage,
    RawReplies,
    RawReply,
    ReactToBrief,
    ReadMoreMail,
    ReadPluginFile,
    RecordInteraction,
    RemoveMemory,
    RemoveQueued,
    RemoveSchedule,
    RemoveTrigger,
    RenameAgent,
    RenameSession,
    ReopenMatterItems,
    ResetAgentName,
    RespondChannel,
    RestorePreference,
    RestorePrompt,
    RestoreRoutine,
    ResumeTeamTask,
    RetryTeamTask,
    RewriteText,
    RewrittenText,
    RoutineDetail,
    RoutineId,
    RoutineList,
    RoutineRun,
    RoutineRuns,
    RoutineUsage,
    RunAgain,
    RunList,
    RunMailAgent,
    RunPipeline,
    RunSchedule,
    RunSpan,
    SaveCheck,
    SaveMemory,
    SavePreference,
    SavePrompt,
    SaveTrigger,
    Schedule,
    ScheduleList,
    SeeAlerts,
    SessionAction,
    SessionContext,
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
    SetTopicMuted,
    SimulatePreference,
    SinceLastLook,
    SkillList,
    SkillName,
    SourceRef,
    SummarizeThread,
    TeamTaskList,
    TeamTaskView,
    TestGuardRules,
    ThreadRuns,
    ThreadSummary,
    TodayThread,
    TodayView,
    ToolCatalog,
    ToolInfo,
    ToolSection,
    TriageEstimate,
    TriageExisting,
    TriggerList,
    UndoActivity,
    UnlinkThread,
    UnreadAnswers,
    UpcomingRun,
    UsageView,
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
    ListRoomSessions,
    OpenRoomSession,
    RoomSession,
    RoomSessionList,
)
from nexusai.contracts.semantic import IndexInfo
from nexusai.kernel import backups
from nexusai.kernel.database import Database, Migration
from nexusai.kernel.module import CommandError, Context, Module
from nexusai.modules.agent import (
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
    monitor,
    personalization,
    pipelines,
    plugins,
    policy,
    prompts_builder,
    providers,
    registry,
    rooms,
    routines,
    runtime,
    scheduler,
    signals,
    skills,
    suggestions,
    summaries,
    team,
    tools,
    trace,
    triggers,
)
from nexusai.modules.connectors import module as connectors
from nexusai.modules.mail import accounts, pst_search, pst_upload
from nexusai.modules.mail import export as mail_export
from nexusai.modules.mail import module as mail
from nexusai.modules.mail.source import thread_source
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
        summaries.MIGRATION,
        cards.MIGRATION,
        cards.YOURS_MIGRATION,
        cards.MODELS_MIGRATION,
        skills.MIGRATION,
        monitor.MIGRATION,
        team.MIGRATION,
        runtime.LINEAGE_MIGRATION,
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
    ],
)
_runtime: runtime.SessionRuntime | None = None
_triggers: triggers.Triggers | None = None
_scheduler: scheduler.Scheduler | None = None
_runtime_lock = threading.Lock()


def _startup(ctx: Context) -> None:
    global _runtime, _triggers, _scheduler
    guard.load_rules(ctx.config.home)
    # Prompt files written before instructions had one place move into it, once (step 3).
    try:
        personalization.move_prompt_files(ctx)
    except Exception:
        structlog.get_logger().exception("prompt_files_not_moved")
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
        _triggers.start()
        # Completion/hold listeners must exist before recovered workers can finish.
        _runtime.resume_after_restart()
        # By default it runs on each email. The hourly run follows the chosen mode, so a Home
        # that was on the old default of "both" stops running it.
        scheduler.set_hourly(ctx, mail_agent.mode(ctx) != "each")
        scheduler.start_built_ins(ctx)
        _scheduler = scheduler.Scheduler(ctx, _runtime.prune_checkpoints)
        _scheduler.start()
        # What was open before matters existed becomes matters, once, and work takes its matter.
        matters.backfill(ctx)
        matters.adopt_all(ctx)
        # Sends whose handling failed before mail.sent carried its message.
        if mail_agent.repair_failed_sends(ctx):
            _triggers.wake.set()
        memory.settle_proposals(ctx.bus.db, ctx.config.home)
        # Mail may have finished coming down while this wasn't running, or before it existed.
        synced = cast(MailStatus, mail.get_status(GetMailStatus(), ctx))
        _triggers.consider_learning(history_finished=synced.history_finished)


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
    """The person's instructions and what the agents remember, as Markdown."""
    target = Path(str(event.payload["folder"]))
    rows = ctx.bus.db.fetch_all(
        "SELECT purpose, sender, topic, instruction, status FROM preferences"
        " WHERE status IN ('active', 'proposed') ORDER BY purpose, id"
    )
    lines = ["# Your instructions", ""]
    for row in rows:
        scope = ", ".join(x for x in (row["purpose"], row["sender"], row["topic"]) if x)
        waiting = " (suggested, not kept)" if row["status"] == "proposed" else ""
        lines.append(f"- {row['instruction']} — for {scope}{waiting}")
    (target / "instructions.md").write_text("\n".join(lines) + "\n", "utf-8")
    memory_root = ctx.config.home / "memory"
    if memory_root.exists():
        shutil.copytree(memory_root, target / "memory", dirs_exist_ok=True)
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
    """A conversation's status or importance moved its matter: the brief follows."""
    thread = event.payload.get("thread_id") or event.payload.get("id")
    matter = matters.matter_of(ctx.bus.db, int(thread)) if thread else None
    if matter is not None:
        briefs.follow(ctx, matter)


@agent_module.on("tasks.changed", "agent.brief_follows_task")
def brief_follows_task(event: AppEvent, ctx: Context) -> None:
    """A task kept or ticked changes whether its matter waits on the person."""
    thread = event.payload.get("thread")
    matter = matters.matter_of(ctx.bus.db, int(thread)) if thread else None
    if matter is not None:
        briefs.follow(ctx, matter)


@agent_module.on("message.tagged", "agent.posty_tag")
def posty_tag(event: AppEvent, ctx: Context) -> None:
    """A tag decided at ingest: Posty answers in the room's chat when the room allows it."""
    rooms.on_tagged(ctx, current(), event.payload)


@agent_module.query("messages.roomSessions")
def room_sessions(query: ListRoomSessions, ctx: Context) -> RoomSessionList:
    """Each room's chat, and whether an agent is working in it, for the rooms' rows."""
    runtime = current()
    return RoomSessionList(
        items=[
            RoomSession(
                room=row["room"],
                session=row["session"],
                running=runtime.active_turn(row["session"]) is not None,
            )
            for row in ctx.bus.db.fetch_all("SELECT room, session FROM agent_room_sessions")
        ]
    )


@agent_module.command("messages.roomSession")
def room_session(command: OpenRoomSession, ctx: Context) -> RoomSession:
    return rooms.open_session(ctx, current(), command.id)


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
    return RunList(runs=trace.recent_runs(ctx, query.limit))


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
            ctx, removed.get("thread"), "declined", f'To-do: "{removed["title"]}"', by="person"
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
                f'To-do: "{accepted[0]["title"]}"',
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
        conversations.task_finished(ctx, int(event.payload["id"]))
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
        conversations.task_reopened(ctx, int(event.payload["id"]))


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
    if event.payload.get("undo"):
        feedback.take_back(ctx.bus.db, thread, field, event.payload.get("old_value"))
        return
    state = ctx.bus.db.fetch_all(
        "SELECT account,decision_version FROM threads WHERE id=?", (thread,)
    )
    if not state:
        return
    personalization.observe(
        ctx,
        "corrected" if field in feedback.FIELDS else field,
        "thread",
        str(thread),
        account=state[0]["account"],
        version=str(state[0]["decision_version"]),
        old=event.payload.get("old_value"),
        new={"field": field, "value": event.payload.get("value")},
        event_id=event.id,
    )
    feedback.note(
        ctx.bus.db,
        int(event.payload["thread_id"]),
        str(event.payload["field"]),
        event.payload.get("value"),
        signals.own_addresses(ctx),
        event_id=event.id,
        old_value=event.payload.get("old_value"),
    )
    if field in feedback.FIELDS:
        rows = ctx.bus.db.fetch_all(
            "SELECT f.id,f.sender,f.value,f.thread FROM mail_feedback f JOIN threads t ON t.id=f.thread WHERE t.account=? AND f.field=? ORDER BY f.id DESC LIMIT 200",
            (state[0]["account"], field),
        )
        sender = next((r["sender"] for r in rows if r["thread"] == thread), None)
        if sender:
            latest_by_thread: dict[int, Any] = {}
            for row in rows:
                if row["sender"] == sender:
                    latest_by_thread.setdefault(row["thread"], row)
            recent = list(latest_by_thread.values())[: feedback.HABIT]
            if len(recent) == feedback.HABIT and all(
                r["value"] == str(event.payload.get("value")) for r in recent
            ):
                personalization.propose_from_correction(
                    ctx,
                    sender,
                    field,
                    str(event.payload["value"]),
                    state[0]["account"],
                    [f"correction:{r['id']}" for r in recent],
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
    if _triggers and event.type in triggers.EVENT_CHOICES:
        _triggers.on_event(event)


@agent_module.on("schedule.due", "agent.schedule_due")
def schedule_due(event: AppEvent, ctx: Context) -> None:
    if _triggers:
        _triggers.fire_schedule(event.id, int(event.payload["id"]))


@agent_module.on("models.changed", "agent.triage_model_back")
def model_changed(event: AppEvent, ctx: Context) -> None:
    if _triggers:
        _triggers.model_changed()


@agent_module.on("reminders.changed", "agent.scheduler_reminders")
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
        command.title, command.context, command.agent, command.model, effort=command.effort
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
        "SELECT * FROM agent_sessions WHERE archived = ? AND title LIKE ?"
        " AND id NOT IN (SELECT session FROM agent_room_sessions)"
        " ORDER BY updated DESC LIMIT 200",
        (int(query.archived), f"%{query.query}%"),
    )
    running = ctx.bus.db.fetch_all(
        "SELECT COUNT(*) AS n FROM agent_sessions WHERE status = 'running'"
    )[0]["n"]
    previews = _previews(ctx.bus.db, [row["id"] for row in rows])
    return SessionList(
        sessions=[
            runtime._row(row).model_copy(update={"preview": previews.get(row["id"])})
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
    current()._set(command.id, title=command.title)
    return AgentDone()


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
    return policy.load_permissions(ctx.bus.db)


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
    gateway.set_cap(ctx.bus.db, command.daily_cap)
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
    rows = ctx.bus.db.fetch_all("SELECT context FROM agent_sessions WHERE id = ?", (query.id,))
    refs = json.loads(rows[0]["context"]) if rows else []
    return SessionContext(
        items=[ContextItem(ref=ref, label=runtime.context_label(ctx, ref)) for ref in refs]
    )


@agent_module.command("session.setContext")
def set_session_context(command: SetSessionContext, ctx: Context) -> AgentDone:
    current().require_personal(command.id)
    current()._set(command.id, context=json.dumps(command.context))
    return AgentDone()


# Memory and prompts


@agent_module.query("prompts.list")
def list_prompts(query: ListPrompts, ctx: Context) -> PromptList:
    agents = []
    folder = ctx.config.home / "prompts" / "agents"
    for name in (*AGENT_PROMPTS, triggers.CUSTOM_AGENT):
        title = cards.name(ctx.bus.db, name)
        path = folder / f"{name}.md"
        # The same parts a run would send, with the tools the agent has when you message it.
        layers = knowledge.layers_for(
            ctx,
            name,
            "",
            "",
            tools=tools.allowed_for(name, "person", False),
            scratch="your scratch folder",
        )
        agents.append(
            PromptFile(
                name=name,
                title=title,
                kind="agent",
                content=path.read_text("utf-8") if path.exists() else "",
                base=prompts_builder.agent_base(name),
                layers=[PromptLayer(name=layer.name, text=layer.text) for layer in layers],
                group="schedules" if name == triggers.CUSTOM_AGENT else "agents",
            )
        )
    # The personal files moved into instructions (preferences step 3), so only agents are listed.
    return PromptList(prompts=agents)


@agent_module.command("prompts.save")
def save_prompt(command: SavePrompt, ctx: Context) -> AgentDone:
    if command.kind == "personal" or command.name in personalization.MOVED_AGENTS:
        # Moved into instructions (preferences step 3); a file here would no longer be read.
        raise CommandError(
            "prompt.moved",
            "Instructions are kept in Settings › Your agents now. Add or change them there.",
            409,
        )
    folder = ctx.config.home / "prompts" / "agents"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{command.name}.md"
    personalization.save_prompt_version(
        ctx, command.kind, command.name, path.read_text("utf-8") if path.exists() else ""
    )
    path.write_text(command.content, "utf-8")
    personalization.save_prompt_version(ctx, command.kind, command.name, command.content)
    with ctx.bus.unit_of_work() as work:
        work.emit("prompts.changed", {"name": command.name}, source="agent", trace_id=ctx.trace_id)
    return AgentDone()


@agent_module.command("prompts.useStarters")
def use_starter_prompts(command: ListPrompts, ctx: Context) -> AgentDone:
    """Starts the Mail agent's instructions with a starter set for the person to edit, when it has
    none. Nothing is overwritten."""
    mail_rows = [
        item
        for item in personalization.listing(ctx)
        if item.purpose in {"mail", "draft"} and item.status in {"active", "proposed"}
    ]
    if not mail_rows:
        for name in STARTER_PROMPTS:
            text = prompts_builder.packaged(f"starter-{name}.md")
            for block in personalization.instruction_blocks(text):
                personalization.save(ctx, SavePreference(purpose="mail", instruction=block))
    with ctx.bus.unit_of_work() as work:
        work.emit("prompts.changed", {}, source="agent", trace_id=ctx.trace_id)
    return AgentDone()


@agent_module.query("memory.list")
def list_memory(query: ListMemory, ctx: Context) -> MemoryList:
    return MemoryList(
        files=memory.list_files(ctx.config.home, query.query),
        proposals=memory.proposals(ctx.bus.db),
    )


@agent_module.command("memory.save")
def save_memory(command: SaveMemory, ctx: Context) -> AgentDone:
    memory.save_file(
        ctx.config.home, command.path, command.name, command.level, command.agent, command.content
    )
    _memory_changed(ctx)
    return AgentDone()


@agent_module.command("memory.remove")
def remove_memory(command: RemoveMemory, ctx: Context) -> AgentDone:
    memory.remove_file(ctx.config.home, command.path)
    _memory_changed(ctx)
    return AgentDone()


@agent_module.command("memory.decide")
def decide_memory(command: DecideMemoryProposal, ctx: Context) -> AgentDone:
    memory.decide_proposal(ctx.bus.db, ctx.config.home, command.id, command.accept)
    _memory_changed(ctx)
    return AgentDone()


def _memory_changed(ctx: Context) -> None:
    with ctx.bus.unit_of_work() as work:
        work.emit("memory.changed", {}, source="agent", trace_id=ctx.trace_id)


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


@agent_module.query("agentChannel.list")
def list_agent_channel(query: ListAgentChannel, ctx: Context) -> AgentChannelList:
    return channel.agent_messages(ctx.bus.db)


@agent_module.command("agentChannel.setMuted")
def set_topic_muted(command: SetTopicMuted, ctx: Context) -> AgentDone:
    channel.set_muted(ctx.bus.db, command.topic, command.muted)
    with ctx.bus.unit_of_work() as work:
        work.emit("agentChannel.posted", {}, source="agent", trace_id=ctx.trace_id)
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
        f"SELECT * FROM schedules WHERE kind NOT IN ({','.join('?' * len(scheduler.BUILT_IN_KINDS))}) ORDER BY id",  # noqa: S608
        scheduler.BUILT_IN_KINDS,
    )
    brief = ctx.bus.db.fetch_all(
        "SELECT enabled, time, next_run FROM schedules WHERE kind = ?", (scheduler.BRIEF_KIND,)
    )
    return ScheduleList(
        schedules=[scheduler.row_to_schedule(row) for row in rows],
        built_in=_built_in_routines(ctx),
        time_check_enabled=scheduler.time_check_enabled(ctx),
        live_mail_enabled=mail_agent.enabled(ctx),
        morning_brief_enabled=bool(brief and brief[0]["enabled"]),
        morning_brief_time=brief[0]["time"] if brief else None,
        morning_brief_next=brief[0]["next_run"] if brief and brief[0]["enabled"] else None,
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
        else:
            rows = db.fetch_all(
                "SELECT id, enabled, time, next_run FROM schedules WHERE kind = ?", (file.key,)
            )
            routine = rows[0]["id"] if rows else None
            time = rows[0]["time"] if rows else None
            next_run = rows[0]["next_run"] if rows and rows[0]["enabled"] else None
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
    """A routine's latest runs, newest first."""
    if query.schedule is not None:
        where, value = "schedule = ?", str(query.schedule)
    elif query.trigger:
        where, value = "trigger = ?", query.trigger
    else:
        return RoutineRuns(runs=[])
    rows = ctx.bus.db.fetch_all(
        f"SELECT id, time, status, error, session, manual FROM trigger_runs WHERE {where}"  # noqa: S608
        " ORDER BY id DESC LIMIT ?",
        (value, RUNS_SHOWN),
    )
    return RoutineRuns(
        runs=[
            RoutineRun(
                id=row["id"],
                time=row["time"],
                status=row["status"],
                error=row["error"],
                session=row["session"],
                manual=bool(row["manual"]),
            )
            for row in rows
        ]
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
    if _scheduler:
        _scheduler.poke()
    return routines.listing(ctx)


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


@agent_module.command("schedules.save")
def save_schedule(command: Schedule, ctx: Context) -> ScheduleList:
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
    next_run = scheduler.next_scheduled_run(command, datetime.now(UTC)) if command.enabled else None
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
    routines.trigger_changed(ctx, "time", command.id)
    return _schedule_list(ctx)


@agent_module.command("schedules.remove")
def remove_schedule(command: RemoveSchedule, ctx: Context) -> ScheduleList:
    _stop_running(ctx, schedule=command.id)
    with ctx.bus.unit_of_work() as work:
        work.tx.execute("DELETE FROM schedules WHERE id = ?", (command.id,))
        work.emit("schedule.changed", {}, source="agent", trace_id=ctx.trace_id)
    routines.adopt(ctx)
    return _schedule_list(ctx)


@agent_module.command("schedules.runNow")
def run_schedule_now(command: RunSchedule, ctx: Context) -> AgentDone:
    rows = ctx.bus.db.fetch_all("SELECT * FROM schedules WHERE id = ?", (command.id,))
    if not rows:
        raise CommandError("schedule.not_found", "That schedule no longer exists.", 404)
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
    return knowledge.agent_preview(ctx, query.agent, query.text)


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


@agent_module.command("memory.removeNote")
def remove_note(command: ChangeLearnedNote, ctx: Context) -> AgentDone:
    facts.sync(ctx)
    managed = ctx.bus.db.fetch_all("SELECT 1 FROM learned_facts WHERE line=?", (command.line,))
    if managed:
        facts.change(ctx, command.line, "retired")
    if (
        command.line in memory.learned(ctx.config.home).splitlines()
        or command.line in memory.confirmed(ctx.config.home).splitlines()
    ):
        memory.remove_learned(ctx.config.home, command.line)
    _memory_changed(ctx)
    return AgentDone()


@agent_module.command("memory.confirmNote")
def confirm_note(command: ChangeLearnedNote, ctx: Context) -> AgentDone:
    facts.change(ctx, command.line, "confirmed")
    if command.line in memory.learned(ctx.config.home).splitlines():
        memory.remove_learned(ctx.config.home, command.line)
    _memory_changed(ctx)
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
    with ctx.bus.db.transaction() as tx:
        tx.execute(
            "INSERT INTO brief_artifact_feedback(artifact,rating,comment,updated) VALUES(?,?,?,?) ON CONFLICT(artifact) DO UPDATE SET rating=excluded.rating,comment=excluded.comment,updated=excluded.updated",
            (item["id"], command.rating, command.comment.strip(), personalization.now()),
        )
    personalization.observe(
        ctx,
        "brief_rated",
        "brief",
        str(item["id"]),
        account=item["account"],
        version=str(item["turn"]),
        new={"rating": command.rating, "comment": command.comment},
    )
    return BriefReacted(rating=command.rating, comment=command.comment.strip())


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
    result = triggers.save_trigger(ctx, command)
    routines.adopt(ctx)
    routines.trigger_changed(ctx, "mail", command.id)
    if _triggers:
        _triggers.wake.set()
    return result


@agent_module.command("triggers.remove")
def remove_trigger(command: RemoveTrigger, ctx: Context) -> TriggerList:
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
    counts = f"{info.indexed} of {info.total} ready"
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
            "/backoffice?section=local-models",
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
        " ORDER BY next_run LIMIT 5"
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
    stalled = bool(_triggers and _triggers.waiting_for_model)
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
                link="/backoffice?section=local-models",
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
                    progress=semantic_status.indexed,
                    total=semantic_status.total,
                    link="/backoffice?section=local-models",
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
                title=row["objective"][:120],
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
    rating, comment = (artifact["rating"], artifact["comment"] or "") if artifact else (None, "")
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
        prep_freshness=freshness,
        prep_rating=rating,
        prep_comment=comment,
        due=due,
        since_last_look=_since_last_look(ctx),
    )


def _waiting_for_person(ctx: Context) -> int:
    """Everything an agent is holding for an answer, the same as the Needs you list."""
    return int(
        ctx.bus.db.fetch_all(
            "SELECT (SELECT COUNT(*) FROM tool_approvals WHERE status = 'pending')"
            " + (SELECT COUNT(*) FROM channel_messages WHERE kind = 'ask' AND status = 'open')"
            " + (SELECT COUNT(*) FROM tasks WHERE proposed = 1 AND status != 'done')"
            " + (SELECT COUNT(*) FROM reminders WHERE proposed = 1 AND fired = 0)"
            " + (SELECT COUNT(*) FROM mail_categories WHERE proposed = 1)"
            " + (SELECT COUNT(*) FROM mail_suggestions WHERE status = 'open')"
            " + (SELECT COUNT(*) FROM memory_proposals WHERE status = 'pending') AS n"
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
        "SELECT id, title, due, thread FROM tasks WHERE proposed = 0 AND status != 'done' AND due IS NOT NULL AND due <= ? ORDER BY due",
        (today,),
    ):
        items.append(
            DueItem(
                kind="task",
                title=row["title"],
                when=row["due"],
                overdue=row["due"] < today,
                link="/planner/tasks",
                task_id=row["id"],
                source_ref=thread_source(db, row["thread"]),
            )
        )
    for row in db.fetch_all(
        "SELECT title, due_at, thread FROM reminders WHERE proposed = 0 AND fired = 0 AND due_at <= ? ORDER BY due_at",
        (f"{today}T23:59",),
    ):
        items.append(
            DueItem(
                kind="reminder",
                title=row["title"],
                when=row["due_at"],
                overdue=row["due_at"][:10] < today,
                link="/planner/reminders",
                source_ref=thread_source(db, row["thread"]),
            )
        )
    items.sort(key=lambda item: (not item.overdue, item.when))
    return items[:DUE_LIMIT]


def _since_last_look(ctx: Context) -> SinceLastLook:
    db = ctx.bus.db
    rows = db.fetch_all("SELECT value FROM agent_defaults WHERE key = ?", (LAST_SEEN,))
    since = rows[0]["value"] if rows else None
    after = since or ""
    counted = db.fetch_all(
        "SELECT COUNT(*) AS mail, COALESCE(SUM(json_extract(payload, '$.rule') IS NOT NULL), 0) AS filed"
        " FROM events WHERE type = 'mail.received' AND time > ?",
        (after,),
    )[0]
    judged = db.fetch_all(
        "SELECT COUNT(DISTINCT r.thread) AS judged, COUNT(DISTINCT CASE WHEN t.importance = 'high' THEN r.thread END) AS important"
        " FROM triage_runs r JOIN threads t ON t.id = r.thread WHERE r.status = 'done' AND r.time > ?",
        (after,),
    )[0]
    proposed = db.fetch_all(
        "SELECT (SELECT COUNT(*) FROM tasks WHERE proposed = 1 AND created > ?) AS n", (after,)
    )[0]["n"]
    return SinceLastLook(
        since=since,
        mail=counted["mail"],
        important=judged["important"],
        filed=counted["filed"],
        judged=judged["judged"],
        proposed=proposed,
    )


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
    """Not interested: closes the matter, kept apart from done (2026-11-29)."""
    return MatterDone(closed=matters.dismiss(ctx, command.id))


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
        ],
        sections=[ToolSection(name=name, note=note) for name, note in policy.SECTIONS],
    )


@agent_module.query("preferences.list")
def list_preferences(query: GetPreferences, ctx: Context) -> PreferenceList:
    return PreferenceList(preferences=personalization.listing(ctx))


@agent_module.command("preferences.save")
def save_preference(command: SavePreference, ctx: Context) -> PreferenceList:
    if ctx.actor != "person":
        raise CommandError("preference.review", "Only the person can approve an instruction.", 403)
    personalization.save(ctx, command)
    return PreferenceList(preferences=personalization.listing(ctx))


@agent_module.query("preferences.history")
def preference_history(query: PreferenceHistory, ctx: Context) -> PreferenceVersions:
    from nexusai.contracts.agent import Preference, PreferenceEvidence

    rows = ctx.bus.db.fetch_all(
        "SELECT snapshot FROM preference_versions WHERE preference=? ORDER BY revision DESC",
        (query.id,),
    )
    versions = [Preference.model_validate_json(row["snapshot"]) for row in rows]
    identifiers = list(
        dict.fromkeys(identifier for version in versions for identifier in version.evidence)
    )
    evidence = (
        ctx.bus.db.fetch_all(
            "SELECT time,action,artifact,artifact_id,old_value,new_value FROM interaction_events WHERE id IN ("
            + ",".join("?" for _ in identifiers)
            + ") ORDER BY time DESC",
            identifiers,
        )
        if identifiers
        else []
    )
    return PreferenceVersions(
        versions=versions,
        evidence=[PreferenceEvidence.model_validate(dict(row)) for row in evidence],
    )


@agent_module.command("preferences.restore")
def restore_preference(command: RestorePreference, ctx: Context) -> PreferenceList:
    rows = ctx.bus.db.fetch_all(
        "SELECT snapshot FROM preference_versions WHERE preference=? AND revision=?",
        (command.id, command.restore_revision),
    )
    if not rows:
        raise CommandError("preference.not_found", "That version no longer exists.", 404)
    data = json.loads(rows[0]["snapshot"])
    data.update(revision=command.revision, status="active")
    for key in ("created", "updated"):
        data.pop(key, None)
    return cast(PreferenceList, save_preference(SavePreference.model_validate(data), ctx))


@agent_module.command("preferences.preview")
def preview_preference(command: PreviewPreference, ctx: Context) -> PreferencePreview:
    # A scope preview is deterministic. It never promises a model decision changed.

    account = command.account
    rows = ctx.bus.db.fetch_all(
        "SELECT id,subject FROM threads WHERE (? IS NULL OR account=?) AND in_trash=0 ORDER BY last_date DESC LIMIT 100",
        (account, account),
    )
    matched = []
    for row in rows:
        senders = ctx.bus.db.fetch_all(
            "SELECT from_addr FROM messages WHERE thread_id=?", (row["id"],)
        )
        if command.sender and not any(
            r["from_addr"].lower() == command.sender.lower() for r in senders
        ):
            continue
        if command.topic:
            _, _, task = mail_agent.task_for(ctx, row["id"])
            if command.topic.casefold() not in task.casefold():
                continue
        matched.append(row)
    return PreferencePreview(
        matched=len(matched),
        total=len(rows),
        examples=[r["subject"] for r in matched[:5]],
        instruction=command.instruction,
        explanation="Scope preview of the most recent 100 conversations. It shows where this instruction could apply; it does not predict or change model decisions.",
    )


@agent_module.command("interactions.record")
def record_interaction(command: RecordInteraction, ctx: Context) -> AgentDone:
    rows = ctx.bus.db.fetch_all(
        "SELECT account,decision_version FROM threads WHERE id=?", (command.thread,)
    )
    if not rows:
        raise CommandError("thread.not_found", "That conversation no longer exists.", 404)
    personalization.observe(
        ctx,
        command.action,
        "thread",
        str(command.thread),
        account=rows[0]["account"],
        version=str(rows[0]["decision_version"]),
        event_id=command.id,
    )
    return AgentDone()


@agent_module.query("prompts.history")
def prompt_history(query: PromptHistory, ctx: Context) -> PromptVersions:
    rows = ctx.bus.db.fetch_all(
        "SELECT id,content,time FROM prompt_versions WHERE kind=? AND name=? ORDER BY id DESC LIMIT 50",
        (query.kind, query.name),
    )
    return PromptVersions(versions=[PromptVersion(**dict(row)) for row in rows])


@agent_module.command("prompts.restore")
def restore_prompt(command: RestorePrompt, ctx: Context) -> AgentDone:
    rows = ctx.bus.db.fetch_all(
        "SELECT content FROM prompt_versions WHERE id=? AND kind=? AND name=?",
        (command.version, command.kind, command.name),
    )
    if not rows:
        raise CommandError("prompt.not_found", "That prompt version no longer exists.", 404)
    return cast(
        AgentDone,
        save_prompt(
            SavePrompt(kind=command.kind, name=command.name, content=rows[0]["content"]), ctx
        ),
    )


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


@agent_module.on("tasks.changed", "agent.observe_task_outcomes")
def observe_task_outcomes(event: AppEvent, ctx: Context) -> None:
    conversation_task(event, ctx)
    if event.payload.get("by") != "person" or not event.payload.get("id"):
        return
    changes = event.payload.get("changes", {})
    old = event.payload.get("old", {})
    if changes.get("status") == "done" and old.get("status") != "done":
        action = "task_completed"
    elif old.get("status") == "done" and changes.get("status") != "done":
        action = "task_reopened"
    elif changes.get("proposed") is False and old.get("proposed"):
        action = "task_accepted"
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
        origin="planner",
        event_id=event.id,
    )


@agent_module.command("memory.expireNote")
def expire_note(command: ExpireLearnedNote, ctx: Context) -> AgentDone:
    if command.expires_at and command.expires_at.tzinfo is None:
        raise CommandError("memory.expiry", "Choose an expiry with a timezone.", 422)
    facts.change(
        ctx,
        command.line,
        expires_at=command.expires_at.astimezone(UTC).isoformat() if command.expires_at else None,
        revision=command.revision,
    )
    _memory_changed(ctx)
    return AgentDone()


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


@agent_module.command("preferences.simulate")
def simulate_preference(command: SimulatePreference, ctx: Context) -> PreferenceSimulation:
    """Read-only, bounded model preview. It cannot execute the model's tool calls."""

    if command.purpose not in {"mail", "all"}:
        raise CommandError(
            "preference.preview_scope",
            "Decision previews apply to mail judgement instructions.",
            422,
        )
    account = command.account
    candidates = ctx.bus.db.fetch_all(
        "SELECT id,account,subject,status,importance,next_action,importance_user_message,status_user_message,(SELECT MAX(id) FROM messages WHERE thread_id=threads.id) latest_message FROM threads WHERE (? IS NULL OR account=?) AND in_trash=0 ORDER BY last_date DESC LIMIT 100",
        (account, account),
    )
    schema = tools._RecordTriage.model_json_schema()
    schema["properties"].pop("tool_call_id", None)
    schema["required"] = [field for field in schema.get("required", []) if field != "tool_call_id"]
    specification = providers.ToolSpec(
        "record_triage", "Return a preview judgement. This is not applied.", schema
    )
    results = []
    for row in candidates:
        senders = ctx.bus.db.fetch_all(
            "SELECT from_addr FROM messages WHERE thread_id=?", (row["id"],)
        )
        if command.sender and not any(
            sender["from_addr"].casefold() == command.sender.casefold() for sender in senders
        ):
            continue
        subject, _, task = mail_agent.task_for(ctx, row["id"])
        if command.topic and command.topic.casefold() not in task.casefold():
            continue
        layers = knowledge.layers_for(
            ctx,
            "mail",
            task,
            account=row["account"],
            exclude_preference=command.id,
            senders=knowledge.sender_scope(ctx, [row["id"]]),
        )
        layers.append(
            gateway.Layer(
                "Candidate instruction — preview only",
                f"Use for {command.purpose}; sender {command.sender or 'any'}; topic {command.topic or 'any'}: {command.instruction}",
            )
        )
        try:
            result = gateway.call_model(
                ctx,
                agent="preference-preview",
                session=None,
                layers=layers,
                messages=[providers.Message("user", task + "\n\n" + mail_agent.live_instruction())],
                tools=[specification],
            )
        except (
            providers.ModelUnavailable,
            providers.ModelContextExceeded,
            providers.ModelResponseInvalid,
            providers.ModelNotConfigured,
            providers.ModelFlagged,
            gateway.DailyCapReached,
            guard.GuardBlocked,
        ) as error:
            raise CommandError("preference.preview_failed", str(error), 502) from error
        judgement = next(
            (call.arguments for call in result.tool_calls if call.name == "record_triage"), {}
        )
        protected = []
        if (
            row["importance_user_message"] is not None
            and row["importance_user_message"] >= row["latest_message"]
        ):
            judgement["importance"] = row["importance"]
            protected.append("importance")
        if (
            row["status_user_message"] is not None
            and row["status_user_message"] >= row["latest_message"]
        ):
            judgement.update(status=row["status"], next_action=row["next_action"])
            protected.append("status")
        if protected:
            judgement["reason"] = (
                str(judgement.get("reason") or "")
                + " Your explicit choices remain protected: "
                + ", ".join(protected)
                + "."
            )
        before = f"{row['importance']} · {row['status']} · {row['next_action'] or 'none'}"
        after = f"{judgement.get('importance', 'unknown')} · {judgement.get('status', 'unknown')} · {judgement.get('next_action', 'none')}"
        results.append(
            PreferenceDecision(
                thread=row["id"],
                subject=subject,
                before=before,
                after=after,
                reason=str(
                    judgement.get("reason") or "The model did not return a structured judgement."
                ),
            )
        )
        if len(results) == 3:
            break
    return PreferenceSimulation(decisions=results)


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
