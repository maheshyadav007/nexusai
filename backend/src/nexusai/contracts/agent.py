from datetime import datetime
from typing import Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator

GuardAction = Literal["mask", "block"]

GenerationPhase = Literal["idle", "queued", "generating", "done", "failed", "stopped"]


class GetGeneration(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trace_id: str | None = Field(default=None, max_length=128)
    session: str | None = Field(default=None, max_length=64)


class GenerationState(BaseModel):
    call_id: int = 0
    trace_id: str | None = None
    session: str | None = None
    phase: GenerationPhase = "idle"


class GuardRule(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    kind: str = Field(pattern=r"^[A-Z][A-Z_]*$", max_length=32)
    pattern: str = Field(min_length=1, max_length=2000)
    action: GuardAction = "mask"
    enabled: bool = True


class GuardRules(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rules: list[GuardRule] = Field(max_length=200)


class GetGuardRules(BaseModel):
    pass


class TestGuardRules(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rules: list[GuardRule] = Field(max_length=200)
    sample: str = Field(max_length=20000)


class GuardFinding(BaseModel):
    rule: str
    value: str
    action: GuardAction


class GuardTestResult(BaseModel):
    masked: str
    findings: list[GuardFinding]
    errors: list[str]


class PromptLayerView(BaseModel):
    name: str
    real: str
    masked: str


class ModelCallView(BaseModel):
    id: int
    time: str
    session: str | None
    agent: str
    provider: str
    model: str
    input_tokens: int
    output_tokens: int
    # The part of the input the server had cached. None: it didn't say.
    cached_tokens: int | None = None
    layers: list[PromptLayerView]
    status: str
    error: str | None = None


class GetModelCall(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int | None = None
    session: str | None = Field(default=None, max_length=64)


class GetRawReplies(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session: str = Field(max_length=64)
    turn: int


class RawReply(BaseModel):
    """One model call of a turn: what the server sent back, as it came, with masked values
    still masked."""

    call_id: int
    time: str
    model: str
    status: str
    error: str | None = None
    text: str


class RawReplies(BaseModel):
    calls: list[RawReply] = Field(default_factory=list)


class GetUsage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Today, or the last seven days with today.
    period: Literal["today", "week"] = "today"


class UsageRow(BaseModel):
    agent: str
    input_tokens: int
    output_tokens: int
    calls: int
    # The part of the input the server had cached. None: it didn't say.
    cached_tokens: int | None = None


class RoutineUsage(BaseModel):
    title: str
    tokens: int


class UsageView(BaseModel):
    # By agent, for the period asked for (named today from before there was a choice).
    today: list[UsageRow]
    total_today: int
    daily_cap: int
    near_cap: bool
    agent_cap: int = 0
    period: Literal["today", "week"] = "today"
    # The period's own total, the one before it to compare with, and how many calls it took.
    total: int = 0
    previous: int = 0
    calls: int = 0
    by_routine: list[RoutineUsage] = Field(default_factory=list)


class SetDailyCap(BaseModel):
    model_config = ConfigDict(extra="forbid")

    daily_cap: int = Field(ge=0)
    # The number is the limit for each agent instead of the one for everyone.
    per_agent: bool = False


class AgentChanged(BaseModel):
    """Short facts only."""

    kind: str
    id: str | int | None = None
    detail: dict[str, Any] = Field(default_factory=dict)


SessionStatus = Literal["queued", "running", "waiting", "done", "failed", "stopped"]
Permission = Literal["off", "ask", "allow"]
ApprovalStatus = Literal["pending", "approved", "denied"]
ApprovalChoice = Literal["once", "session", "deny"]


class CreateSession(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, max_length=200)
    context: list[str] = Field(default_factory=list, max_length=20)
    agent: Literal["session", "interview"] = "session"
    # Empty means the model chosen in Settings.
    model: str | None = Field(default=None, max_length=128)
    # How much the model thinks, in its provider's words. Empty: the agent's, else the default.
    effort: str | None = Field(default=None, max_length=16)
    # The to-do it's opened for with "Do it for me", so this chat ends with that task set up.
    hand_over: str | None = Field(default=None, pattern=r"^(task|reminder):\d+$")


class SessionRow(BaseModel):
    id: str
    title: str
    agent: str
    status: SessionStatus
    step: str | None
    error: str | None
    untrusted: bool
    input_tokens: int
    output_tokens: int
    created: str
    updated: str
    archived: bool
    model: str | None = None
    effort: str | None = None
    # The start of the last reply, for lists. Only the session list fills it.
    preview: str | None = None
    # A subagent's chat: the chat of the agent that gave it the task.
    parent_session: str | None = None
    # The agent an "@handle" addressed; later messages go to it until the chat's own is named.
    talking_to: str | None = None
    # A room's chat: the messenger room it's about, whose messages show in it.
    room: int | None = None
    pinned: bool = False
    # The person's own chat, theirs to pin and delete: not an agent's, a room's or a routine's.
    own: bool = False


class ListSessions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(default="", max_length=200)
    archived: bool = False


class SessionList(BaseModel):
    sessions: list[SessionRow]
    running: int
    limit: int


class SessionAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(max_length=64)


class RenameSession(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(max_length=64)
    title: str = Field(min_length=1, max_length=200)


class PinSession(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(max_length=64)
    pinned: bool


class SetSessionModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(max_length=64)
    model: str | None = Field(default=None, max_length=128)
    effort: str | None = Field(default=None, max_length=16)


class GetChatChoice(BaseModel):
    pass


class ChatChoice(BaseModel):
    """The model and thinking level last picked in a chat: a new chat starts on them. Both empty
    means Default (2026-12-09)."""

    model_config = ConfigDict(extra="forbid")

    model: str | None = Field(default=None, max_length=128)
    effort: str | None = Field(default=None, max_length=16)


class ChooseVersion(BaseModel):
    """Which answer to keep going from, after trying a message again."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(max_length=64)
    turn: int


class RateMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    turn: int
    value: Literal["up", "down"] | None = None


class SessionCompaction(BaseModel):
    after_turn: int
    time: str
    before_tokens: int
    after_tokens: int
    how: str


class SessionView(BaseModel):
    session: SessionRow
    messages: list[dict[str, Any]]
    active: bool
    compactions: list[SessionCompaction] = Field(default_factory=list)
    # The task this chat is for, when an agent was given one: whose chat it is, and the way back.
    task: int | None = None


class ListFilesMade(BaseModel):
    pass


class FileMade(BaseModel):
    session: str
    name: str
    path: str


class FilesMade(BaseModel):
    """Files sessions made, each hanging under the work it came from."""

    files: list[FileMade]


class ApprovalPreview(BaseModel):
    """What's being approved, briefly, with all of it a click away."""

    kind: Literal["command", "file", "mail", "change", "other"]
    summary: str
    language: str = "text"
    content: str = ""
    location: str | None = None


class ToolApproval(BaseModel):
    preview: ApprovalPreview | None = None
    id: int
    session: str
    session_title: str
    tool_call_id: str
    tool: str
    summary: str
    reason: str
    detail: str
    undoable: bool
    status: ApprovalStatus
    time: str
    tool_label: str = ""
    # Whether saying yes for the rest of the session would actually hold.
    can_remember: bool = False


class ListApprovals(BaseModel):
    pass


class ApprovalList(BaseModel):
    approvals: list[ToolApproval]


class DecideApproval(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int
    choice: ApprovalChoice


class DecideApprovals(BaseModel):
    """Several at once, so a run making many calls doesn't take as many clicks."""

    model_config = ConfigDict(extra="forbid")

    allow: list[int] = Field(default_factory=list, max_length=500)
    deny: list[int] = Field(default_factory=list, max_length=500)
    remember: bool = False


class AgentDone(BaseModel):
    ok: bool = True


class GetPermissions(BaseModel):
    pass


# YOLO is on unless the person turns it off (2026-12-01).
YOLO_DEFAULT = True


class Permissions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    read: Permission = "allow"
    write: Permission = "allow"
    command: Permission = "ask"
    # Changes to the person's own data, such as tasks, reminders and categories.
    data: Permission = "allow"
    # Sending mail and messages. Asks by default; Allow and YOLO let it send without asking.
    send: Permission = "ask"
    # One tool's setting, which wins over the groups above.
    tools: dict[str, Permission] = Field(default_factory=dict)
    # Folders outside the Home the agents may read. Those also in writable_folders may be written;
    # the rest are read only.
    folders: list[str] = Field(default_factory=list, max_length=100)
    writable_folders: list[str] = Field(default_factory=list, max_length=100)
    full_computer_access: bool = False
    # One switch, on by default (2026-12-01, the person's call): every tool runs without asking,
    # with full computer access, even after a chat read mail, sending included (2026-12-07). What's
    # turned off stays off. Turned off, each tool or section asks or runs as set.
    yolo: bool = YOLO_DEFAULT
    # Selected shared preset. None migrates the earlier YOLO switch on read.
    mode: str | None = Field(default=None, min_length=1, max_length=64)


class PermissionMode(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    description: str
    instructions: str
    read_only: bool = False
    confirm_actions: bool = False
    yolo: bool = False
    # Empty: use the person's existing granular settings.
    levels: dict[str, Literal["allow", "ask", "off"]] = Field(default_factory=dict)


class GetPermissionModes(BaseModel):
    pass


class PermissionModes(BaseModel):
    modes: list[PermissionMode]
    active: str


class ToolInfo(BaseModel):
    name: str
    group: str
    label: str
    description: str
    level: Permission
    # Which of the permission page's sections it's set with, and whether it has its own safer
    # default (such as trash asking) that the section's setting leaves alone.
    section: str = ""
    own_default: bool = False


class ToolSection(BaseModel):
    name: str
    note: str


class GetToolCatalog(BaseModel):
    pass


class ToolCatalog(BaseModel):
    tools: list[ToolInfo]
    sections: list[ToolSection] = Field(default_factory=list)


class AnswerSession(BaseModel):
    """Answers whatever the session is asking, from its card or the message box."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(max_length=64)
    answer: str = Field(min_length=1, max_length=20000)


class ActivityRow(BaseModel):
    id: int
    time: str
    session: str | None
    summary: str
    undoable: bool
    undone: bool
    # The run that made the change, for "What it was fed" (IL-9).
    turn: int | None = None


class ListActivity(BaseModel):
    pass


class ActivityList(BaseModel):
    items: list[ActivityRow]


class UndoActivity(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int


class SessionChat(BaseModel):
    """What the chat screen sends: which session, and what the person typed."""

    model_config = ConfigDict(extra="ignore")

    id: str = Field(max_length=64)
    text: str = Field(min_length=1, max_length=200000)
    # Asks the latest message again, keeping the answer it already has.
    retry: bool = False
    acknowledge_managed: bool = False


# Memory: what's believed or asked, one row each (docs/INTELLIGENCE_LAYER.md §8).
MemoryKind = Literal["instruction", "fact"]
MemoryStatus = Literal["proposed", "active", "declined"]
# What a row is about; empty is a row with none (docs/NIGHT_SHIFT_PLAN.md §2).
# "found" is what an agent worked out itself: a link, a project fact, a way that worked.
MemoryTopic = Literal["me", "person", "project", "style", "habit", "found", ""]


class MemoryRow(BaseModel):
    id: int
    version: int
    kind: MemoryKind
    text: str
    topic: MemoryTopic = ""
    # Who wrote it: You, Posty, Mail agent, Brief agent, Setup, or another agent's name.
    source: str
    status: MemoryStatus
    # Which agent it's for, or "all".
    agent: str
    account: str | None = None
    # The addresses or handles it's about; empty means anyone.
    who: list[str] = Field(default_factory=list)
    evidence: list[str] = Field(default_factory=list)
    expires_at: str | None = None
    expired: bool = False
    # The row Night shift kept instead of this one, when it tidied up.
    replaced_by: int | None = None
    created: str
    updated: str


class ListMemory(BaseModel):
    model_config = ConfigDict(extra="forbid")

    agent: str | None = Field(default=None, max_length=64)
    status: MemoryStatus | None = None
    kind: MemoryKind | None = None


class MemoryList(BaseModel):
    rows: list[MemoryRow]


class SaveMemory(BaseModel):
    """The person's own edit or new row on the Memory page: theirs, so active."""

    model_config = ConfigDict(extra="forbid")

    id: int | None = None
    version: int | None = None
    kind: MemoryKind = "instruction"
    text: str = Field(min_length=1, max_length=4000)
    agent: str = Field(default="all", max_length=64)
    account: str | None = Field(default=None, max_length=128)
    who: list[str] = Field(default_factory=list)

    @field_validator("who")
    @classmethod
    def few_people(cls, value: list[str]) -> list[str]:
        # A validator, not max_length, so the generated TypeScript type stays a plain array.
        if len(value) > 20:
            raise ValueError("at most 20 people")
        return value

    expires_at: AwareDatetime | None = None
    # Declined stops a row being used; it stays listed, with its versions.
    status: Literal["active", "declined"] = "active"


class ResolveMemory(BaseModel):
    """The one way a proposal is decided: yes, yes as a rule, not quite (with new text), no."""

    model_config = ConfigDict(extra="forbid")

    id: int
    answer: Literal["yes", "rule", "edit", "no"]
    text: str | None = Field(default=None, max_length=4000)


class MemoryHistory(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int


class MemoryVersions(BaseModel):
    versions: list[MemoryRow]


class RestoreMemory(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int
    version: int
    to_version: int


SourceKind = Literal["mail", "doc", "matter", "task", "reminder"]


class SourcePlace(BaseModel):
    """One place in a document an answer points to. The words are the document's own, found there by
    code; without them only the page is known."""

    page: str | None = None
    before: str = ""
    words: str = ""
    after: str = ""


class SourceRef(BaseModel):
    """Where something came from: an email thread, a document, a matter or a task or reminder.
    Its title, detail and date are read from the database, never written by a model."""

    kind: SourceKind
    # The thread id, or the document key.
    ref: str
    # One message in the thread, when it's that message in particular.
    message: int | None = None
    page: str | None = None
    title: str
    # Who sent it, or where the document came from.
    detail: str = ""
    date: str | None = None
    # Its number in the text that cites it. None when it was read but not cited.
    n: int | None = None
    # The matter a matter, task or reminder opens on, when it has one.
    matter: int | None = None
    # The text's #cite-1-2 is the second of these.
    places: list[SourcePlace] = Field(default_factory=list)


class SessionLine(BaseModel):
    """One line in a chat about a session its agent started: that it started, or what came back."""

    id: int
    kind: Literal["started", "told", "said", "asked", "finished", "failed", "stopped"]
    # Posty's own task, or work given to an agent, and its number.
    work: Literal["task", "agent"]
    ref: int
    agent: str | None = None
    # None once its chat was deleted.
    session: str | None = None
    title: str
    text: str = ""
    time: str
    # The turn of this chat it belongs to, none while the chat's agent hasn't heard yet; and the
    # tool call it follows, or "start" or "end".
    turn: int | None = None
    place: str = "end"
    answered: bool = False
    # Where given work is now, and whether its chat waits for the person.
    state: str | None = None
    waiting: bool = False
    # Why nothing runs until the model is back.
    held: str | None = None
    # A question with choices: its message to the person (channel.list), and what was answered.
    question: int | None = None
    answer: str | None = None
    # What its text cites, by number.
    sources: list[SourceRef] = Field(default_factory=list)


class SessionLines(BaseModel):
    lines: list[SessionLine]


class ChannelQuestion(BaseModel):
    """One of several questions asked together in one card."""

    question: str
    # A word or two for its tab, such as "Who matters".
    header: str = ""
    options: list[str] = Field(default_factory=list)
    # What each option means, in a few words, by position; may be shorter than options.
    details: list[str] = Field(default_factory=list)
    multiple: bool = False


class ChannelMessage(BaseModel):
    id: int
    kind: Literal["ask", "suggest", "tell"]
    agent: str
    session: str | None
    thread: int | None
    text: str
    options: list[str]
    multiple: bool = False
    # Asked together: when set, the card steps through these and answers them all at once.
    questions: list[ChannelQuestion] = Field(default_factory=list)
    status: Literal["open", "answered", "dismissed"]
    answer: str | None
    time: str
    urgent: bool
    count: int
    source_ref: SourceRef | None = None


class ListChannel(BaseModel):
    pass


class ChannelList(BaseModel):
    messages: list[ChannelMessage]


class RespondChannel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int
    answer: str = Field(min_length=1, max_length=4000)


class DismissChannel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int


class TriageRun(BaseModel):
    id: int
    message: int
    thread: int
    time: str
    status: Literal["done", "failed"]
    summary: str | None
    reason: str | None
    facts: list[str]
    suggested_action: str | None
    provisional: bool
    error: str | None
    call_id: int | None
    # The run that judged it, for "What it was fed" (IL-7).
    turn: int | None = None


class GetThreadRuns(BaseModel):
    model_config = ConfigDict(extra="forbid")

    thread: int


class ThreadRuns(BaseModel):
    runs: list[TriageRun]


class TriageExisting(BaseModel):
    """Older mail is only triaged on request, after showing how much work it is."""

    model_config = ConfigDict(extra="forbid")

    confirm: bool = False


class TriageEstimate(BaseModel):
    untriaged: int
    queued: int
    approx_tokens: int


class SummarizeThread(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int


class DraftThreadReply(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int


class DraftedReply(BaseModel):
    body: str
    # Set when it's a draft already saved, so changes to it go there and not to a second one.
    draft_id: int | None = None


class RewriteText(BaseModel):
    """Posty's pen in the composer: the person's own words, changed the one way they picked."""

    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=20000)
    how: Literal["improve", "shorter", "friendlier", "ask"]
    # Only with how="ask": what they typed, such as "more formal".
    ask: str | None = Field(default=None, max_length=500)


class RewrittenText(BaseModel):
    text: str


class ThreadSummary(BaseModel):
    partial: bool = False
    changed: bool = False
    thread: int
    text: str | None
    covered: int
    new_messages: int
    updated: str | None


class Job(BaseModel):
    id: str
    kind: Literal[
        "sync",
        "pst",
        "pst-search",
        "pst-upload",
        "triage",
        "session",
        "schedule",
        "trigger",
        "model",
        "index",
        "reading",
        "export",
        "task",
    ]
    title: str
    status: str
    progress: int | None = None
    total: int | None = None
    link: str | None = None


class ListJobs(BaseModel):
    pass


class PipelineFact(BaseModel):
    label: str
    value: str


class Pipeline(BaseModel):
    """Work that runs on a timer with no agent or model involved."""

    id: str
    title: str
    cadence: str
    state: Literal["running", "waiting", "stopped", "problem"]
    # What's going on, when that isn't just waiting for the next run.
    message: str | None = None
    facts: list[PipelineFact] = Field(default_factory=list)
    last_run: str | None = None
    next_run: str | None = None
    # False when there's nothing it could do yet, such as no account to sync.
    available: bool = True
    # Older work is still coming, so Stop means something. Get more is offered once it's done.
    history_open: bool = False
    # How much is still out there to get.
    left: int = 0
    link: str | None = None


class ListPipelines(BaseModel):
    pass


class PipelineList(BaseModel):
    pipelines: list[Pipeline]


class PausePipeline(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(max_length=64)
    paused: bool


class RunPipeline(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(max_length=64)


class PipelineMore(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(max_length=64)
    # Empty means all that's left.
    count: int | None = Field(default=None, ge=1)


class UpcomingRun(BaseModel):
    id: int
    title: str
    when: str


class HealthItem(BaseModel):
    id: str
    label: str
    state: Literal["ok", "working", "problem", "off"]
    detail: str
    link: str | None = None
    when: str | None = None


ContextMode = Literal["trim", "auto_compact"]
TriggerEvent = Literal["mail.received", "mail.urgent"]


class Trigger(BaseModel):
    """Something that starts an agent. The built-in one looks after new mail."""

    id: str
    title: str
    kind: Literal["mail", "custom"]
    event: str
    prompt: str = ""
    enabled: bool = True
    token_limit: int = 0
    context_mode: ContextMode | None = None
    keep_messages: int | None = None
    session: str | None = None
    # Only for mail like this, checked with no model: from an address or domain, words in the
    # subject, words anywhere in it. Empty means any. A run starts only for mail that matches all.
    match_from: str = Field(default="", max_length=200)
    match_subject: str = Field(default="", max_length=200)
    match_words: str = Field(default="", max_length=500)
    # Only mail that names the person, by the names they set for who they are, with no model.
    match_me: bool = False


class TriggerChoice(BaseModel):
    event: str
    label: str


class GetTriggers(BaseModel):
    pass


class TriggerList(BaseModel):
    triggers: list[Trigger]
    events: list[TriggerChoice]


class SaveTrigger(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str | None = Field(default=None, max_length=64)
    title: str = Field(min_length=1, max_length=200)
    # Only from this list, because an event an agent can cause could set off a loop.
    event: TriggerEvent = "mail.urgent"
    prompt: str = Field(default="", max_length=20000)
    enabled: bool = True
    token_limit: int = Field(default=0, ge=0)
    context_mode: ContextMode | None = None
    keep_messages: int | None = Field(default=None, ge=0, le=1000)
    # Only for mail like this, checked with no model: from an address or domain, words in the
    # subject, words anywhere in it. Empty means any. A run starts only for mail that matches all.
    match_from: str = Field(default="", max_length=200)
    match_subject: str = Field(default="", max_length=200)
    match_words: str = Field(default="", max_length=500)
    # Only mail that names the person, by the names they set for who they are, with no model.
    match_me: bool = False


class RemoveTrigger(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(max_length=64)


class GetCockpit(BaseModel):
    pass


class Cockpit(BaseModel):
    """What's going on in the app, right now."""

    jobs: list[Job]
    upcoming: list[UpcomingRun]
    health: list[HealthItem]


class GetCockpitEvents(BaseModel):
    model_config = ConfigDict(extra="forbid")

    filter: Literal["all", "agents", "mail", "indexing", "problems"] = "all"
    before: int | None = None
    limit: int = Field(default=50, ge=1, le=200)


class CockpitEvent(BaseModel):
    seq: int
    time: str
    type: str
    group: str
    title: str
    detail: str | None = None
    link: str | None = None
    problem: bool = False


class CockpitEvents(BaseModel):
    events: list[CockpitEvent]


class JobList(BaseModel):
    jobs: list[Job]


class SetSessionContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(max_length=64)
    context: list[str] = Field(max_length=20)


class AttachToSession(BaseModel):
    """Adds to what waits in the chat's box, keeping what's there."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(max_length=64)
    # thread:12, document:u:3, room:4, link:https://… and so on.
    refs: list[str] = Field(min_length=1, max_length=20)


class ContextItem(BaseModel):
    ref: str
    label: str
    # Who or where it's from: the sender, or the messenger. Empty where its name says it all.
    detail: str = ""


class ReadLink(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: str = Field(max_length=2000, pattern=r"^https?://\S+$")


class LinkRead(BaseModel):
    """A web page put beside a message: its title, or why it couldn't be opened."""

    url: str
    title: str
    problem: str | None = None


class SessionContext(BaseModel):
    items: list[ContextItem]


class QuietHours(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    start: str = Field(default="22:00", pattern=r"^\d{2}:\d{2}$")
    end: str = Field(default="07:00", pattern=r"^\d{2}:\d{2}$")
    channel_daily_limit: int = Field(default=20, ge=0, le=500)
    # Token spikes and daily caps stay on the agent map. Off, they don't fill the notifications.
    token_alerts: bool = False


class GetQuietHours(BaseModel):
    pass


class ContextProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: ContextMode = "trim"
    keep_messages: int = Field(default=40, ge=0, le=1000)
    trim_saved_history: bool = False


class CompactSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trigger_tokens: int = Field(default=15000, ge=1000)
    keep_messages: int = Field(default=12, ge=0, le=1000)
    summarize_up_to_tokens: int = Field(default=4000, ge=500)
    # The working size: past it, any chat's older turns are summarized, whatever its mode. Every
    # step resends the whole context, so a full 1M one costs 1M a step and reads worse (2026-12-14).
    working_tokens: int = Field(default=200000, ge=10000)


class ToolResultSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    clear_after_tokens: int = Field(default=100000, ge=1000)
    keep_recent: int = Field(default=3, ge=0, le=100)


class ContextSettings(BaseModel):
    """How much of a conversation the model is sent. The chat always shows all of it."""

    model_config = ConfigDict(extra="forbid")

    chat: ContextProfile
    triggered: ContextProfile
    compact: CompactSettings
    tool_results: ToolResultSettings


class GetContextSettings(BaseModel):
    pass


class BudgetSettings(BaseModel):
    """The budgets work gets when whoever gives it doesn't name one, set once by the person."""

    model_config = ConfigDict(extra="forbid")

    # An ordinary task, in tokens.
    task_tokens: int = Field(ge=20000, le=5000000)
    # A long-running task in all, its subagents included.
    long_task_tokens: int = Field(ge=50000, le=5000000)
    # A long-running task in a day; none means no daily cap.
    long_task_daily_tokens: int | None = Field(default=None, ge=20000, le=1000000)


class GetBudgetSettings(BaseModel):
    pass


class CompactResult(BaseModel):
    compacted: bool


MailMode = Literal["each", "hourly", "both"]


class MailAgentSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: MailMode = "each"
    # How many past emails the rule engine didn't catch it reads before going live.
    learn_emails: int | None = Field(default=None, ge=0, le=5000)
    # Filled in when read, to say how that's going.
    learning_state: str | None = None
    learning_done: int | None = None
    learning_total: int | None = None
    tokens_per_email: int | None = None
    # What it does on its own besides judging each email.
    morning_brief: bool | None = None


class GetMailAgentSettings(BaseModel):
    pass


class RunMailAgent(BaseModel):
    pass


class MailAgentRun(BaseModel):
    outcome: Literal["started", "nothing"]


class Schedule(BaseModel):
    timezone: str | None = None

    @field_validator("timezone")
    @classmethod
    def valid_timezone(cls, value: str | None) -> str | None:
        if value is not None:
            try:
                ZoneInfo(value)
            except (ZoneInfoNotFoundError, ValueError) as error:
                raise ValueError("Use a named timezone, such as Asia/Kolkata.") from error
        return value

    @field_validator("time")
    @classmethod
    def valid_time(cls, value: str) -> str:
        datetime.strptime(value, "%H:%M")
        return value

    id: int | None = None
    title: str = Field(min_length=1, max_length=200)
    prompt: str = Field(default="", max_length=20000)
    kind: Literal["prompt", "daily-prep", "mail-hourly", "mail-brief", "night-shift", "wakeup"] = (
        "prompt"
    )
    # Weekdays are Monday to Friday. A month day past the month's end runs on its last day.
    every: Literal["once", "hour", "day", "weekdays", "week", "month", "year"] = "day"
    time: str = Field(default="08:00", pattern=r"^\d{2}:\d{2}$")
    weekday: int = Field(default=0, ge=0, le=6)
    month_day: int = Field(default=1, ge=1, le=31)
    month: int = Field(default=1, ge=1, le=12)
    date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    # The last day it runs on. Empty means it keeps going.
    until: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    enabled: bool = True
    token_limit: int = Field(default=0, ge=0)
    # Empty means the default for events and schedules.
    context_mode: ContextMode | None = None
    keep_messages: int | None = Field(default=None, ge=0, le=1000)


class ScheduleRow(Schedule):
    next_run: str | None
    last_run: str | None
    last_session: str | None
    created: str | None = None
    updated: str | None = None


class ListSchedules(BaseModel):
    pass


class WaitFor(BaseModel):
    """The one mail, room message or file a wake-up or a task's step waits for. Its room, folder,
    address and flags are facts that have to match. The rest describes it (wait_checks.py)."""

    model_config = ConfigDict(extra="forbid")

    # A file, or the person's own yes ("you"), only for a step of a task.
    on: Literal["mail", "message", "file", "you"]
    # An address, a domain or a name; in a room, who wrote it.
    sender: str = Field(default="", max_length=200)
    # What it is, in plain words, such as "the result of the lift inspection".
    words: str = Field(default="", max_length=500)
    # Mail only.
    subject: str = Field(default="", max_length=200)
    mentions_me: bool = False
    urgent: bool = False
    # Messages only: the room, and the message (its id) that has to be answered.
    room: int | None = None
    answer_to: int | None = None
    # Files only: the folder it lands in, by name or path; empty is anywhere in Documents.
    folder: str = Field(default="", max_length=500)


class WakeUp(BaseModel):
    """A routine that runs once, in the chat it was set in: at a time, or when a mail or a room
    message comes (WAKEUPS_AND_TODOS_PLAN §4)."""

    id: int
    # The chat it wakes. A new one, once the chat it was set in was archived.
    session: str
    # A few words for lists and its line in the chat. purpose is what Posty told itself to do.
    title: str
    purpose: str
    # In UTC. None when it waits for something to come rather than a time.
    due: str | None
    waits_for: WaitFor | None = None
    # That in words: "Mail from Ravi".
    waits_text: str = ""
    set_by: Literal["person", "posty", "app"]
    set_at: str
    # The run it was set in, to show it on that message.
    set_in_turn: int | None
    # queued: its time came and the chat, or the model, wasn't free. missed: the app was closed
    # too long; it runs only with Run now.
    status: Literal["waiting", "queued", "running", "done", "failed", "missed", "cancelled"]
    # It started well after its time.
    late: bool
    error: str | None
    # Its own run, once it started.
    turn: int | None
    # When that run started, in UTC.
    ran: str | None = None
    # Its chat's title, for a list across chats.
    chat: str = ""
    # The task it's part of, and that task's name.
    task: int | None = None
    # It's the one that starts that task.
    starts_task: bool = False
    task_title: str = ""


class WakeUpList(BaseModel):
    wakeups: list[WakeUp]


class ListWakeUps(BaseModel):
    # One chat's, or, left out, every chat's that still wait, run or need the person.
    session: str | None = None
    # Every chat's that are finished, newest first.
    finished: bool = False


class WakeUpId(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int


class SaveWakeUp(BaseModel):
    """Changes one that hasn't run. What's left out stays; a time or a wait replaces the other."""

    model_config = ConfigDict(extra="forbid")

    id: int
    title: str | None = Field(default=None, min_length=1, max_length=60)
    purpose: str | None = Field(default=None, min_length=1, max_length=1000)
    # YYYY-MM-DDTHH:MM in this computer's time.
    when: str | None = Field(default=None, max_length=40)
    waits_for: WaitFor | None = None


class RoutineCheck(BaseModel):
    """A routine that starts on a check: a web address looked at every so often, with no model."""

    id: int
    title: str
    url: str
    every_minutes: int
    expect_status: int = 200
    enabled: bool = True
    state: Literal["unknown", "ok", "failing"] = "unknown"
    failures: int = 0
    next_check: str | None = None
    last_checked: str | None = None
    last_result: str | None = None


class SaveCheck(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int | None = None
    title: str = Field(min_length=1, max_length=200)
    url: str = Field(min_length=1, max_length=2000)
    every_minutes: int = Field(default=60, ge=5, le=1440)
    expect_status: int = Field(default=200, ge=100, le=599)
    enabled: bool = True


class CheckList(BaseModel):
    checks: list[RoutineCheck]


class ListChecks(BaseModel):
    pass


class CheckId(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int


class ListRoutineRuns(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schedule: int | None = None
    trigger: str | None = Field(default=None, max_length=64)


class RunAgain(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run: int


# Routines: one shape for everything that runs by itself (SKILLS_AND_ROUTINES_PLAN §4).
RoutineKind = Literal["time", "mail", "check"]
RoutineResult = Literal["done", "nothing_new", "needs_you", "failed"]


class RoutineRunRow(BaseModel):
    """One run: when, its checked result (done, nothing_new, needs_you, failed) and its chat."""

    id: int
    time: str
    status: str
    result: RoutineResult | None = None
    summary: str | None = None
    session: str | None = None
    # A try, before the person kept it: it changed nothing.
    trial: bool = False
    seen: bool = False


class RoutineRuns(BaseModel):
    runs: list[RoutineRunRow]


class RoutineRow(BaseModel):
    id: int
    kind: RoutineKind
    # Its trigger's own id: the schedule, mail trigger or check behind it.
    ref: str
    name: str
    # When it runs, as a sentence: "Every Friday at 16:00", "When new mail arrives from acme.com".
    trigger: str
    # What it waits for, in a few words: "Mail from acme.com", "Every 5 minutes". Empty at a time.
    waits_text: str = ""
    enabled: bool
    # proposed: tried, waiting for Keep it; kept: runs.
    status: Literal["kept", "proposed"]
    skills: list[str]
    arguments: dict[str, str]
    outcome: str
    context: str
    deliver_to: str
    success_check: str
    avoid: str
    # Agents its latest run handed work to (the card's "Who helps").
    helpers: list[str]
    next_run: str | None = None
    last_run: RoutineRunRow | None = None
    trial: RoutineRunRow | None = None
    # Its next run was moved past the one it would have had (Skip next time).
    skipped: bool = False
    # Runs again and again, so one can be skipped; and one whose last time has passed.
    repeats: bool = True
    over: bool = False
    version: int


class RoutineList(BaseModel):
    routines: list[RoutineRow]


class ListRoutines(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # The proposals made from one chat, for its cards; empty lists every kept routine.
    proposed_in: str | None = Field(default=None, max_length=64)


class RoutineVersion(BaseModel):
    version: int
    time: str
    summary: str


class RoutineDetail(BaseModel):
    routine: RoutineRow
    runs: list[RoutineRunRow]
    versions: list[RoutineVersion]


class RoutineId(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int


class SetRoutineEnabled(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int
    enabled: bool


class SetRoutineInputs(BaseModel):
    """The values a routine gives its skill's arguments, for this routine only."""

    model_config = ConfigDict(extra="forbid")

    id: int
    arguments: dict[str, str] = Field(max_length=20)


class SkipRoutine(BaseModel):
    """Leaves out a routine's next run, or takes that back."""

    model_config = ConfigDict(extra="forbid")

    id: int
    skip: bool = True


class SaveRoutine(BaseModel):
    """Everything the routine's own page changes, saved together as one version: what starts it,
    in the shape of its kind, and what a run is told."""

    model_config = ConfigDict(extra="forbid")

    id: int
    schedule: Schedule | None = None
    trigger: SaveTrigger | None = None
    check: SaveCheck | None = None
    success_check: str = Field(default="", max_length=2000)
    arguments: dict[str, str] = Field(default_factory=dict, max_length=20)


class DayMark(BaseModel):
    """One thing on today's ruler: a routine's run or a wake-up, past or to come."""

    # In UTC.
    time: str
    # queued: its time came and it waits for the model or for its last run to end.
    state: Literal["done", "problem", "running", "queued", "upcoming"]
    name: str
    routine: int | None = None
    wakeup: int | None = None
    # The task it's part of: all its wake-ups are one mark.
    task: int | None = None
    # Where that task is while it isn't finished. A run that ended hasn't finished its task.
    task_state: (
        Literal["planned", "working", "waiting_you", "waiting_others", "open", "canceled"] | None
    ) = None
    # The run itself, once there is one: its chat, checked result and what it said.
    run: int | None = None
    session: str | None = None
    result: Literal["done", "nothing_new", "needs_you", "failed"] | None = None
    summary: str | None = None


class RoutineDay(BaseModel):
    marks: list[DayMark]


class GetRoutineDay(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RestoreRoutine(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int
    version: int


class PluginServer(BaseModel):
    """An MCP server a plugin or pasted settings bring: at a web address, or a program NexusAI runs
    (stdio). From a plugin, secrets are only ${user_config.KEY} placeholders."""

    name: str
    url: str = ""
    headers: dict[str, str] = Field(default_factory=dict)
    # The settings it asks the person for, such as an API key.
    needs: list[str] = Field(default_factory=list)
    transport: Literal["http", "sse", "stdio"] = "http"
    timeout_seconds: int | None = None
    # A program: what runs, with what, and its environment.
    command: str = ""
    args: list[str] = Field(default_factory=list)
    env: dict[str, str] = Field(default_factory=dict)


class PluginPart(BaseModel):
    """One thing a plugin brings, for its page: what it is, and whether NexusAI uses it."""

    kind: Literal["skill", "server", "agent", "command", "hook", "other"]
    name: str
    description: str = ""
    used: bool
    # Why it isn't used here, in words for the person.
    why: str = ""


class PluginAgent(BaseModel):
    """An agent a plugin brings, as its page shows it (PLUGIN_AGENTS_HOOKS_PLAN step 4)."""

    id: str
    name: str
    handle: str
    description: str = ""
    # Its own switch. Off: it isn't offered work and @ doesn't reach it.
    enabled: bool = True
    # Why it can't work now, in words (a server it needs isn't added), or None.
    waiting: str | None = None
    # Tools its file asks for that NexusAI doesn't have; it works without them.
    unknown_tools: list[str] = Field(default_factory=list)
    # Whether the person may switch it (not an agent the app can't do without).
    switchable: bool = True


class BuiltInPlugin(BaseModel):
    """A plugin that comes with the app and brings an integration (Browser, Windows apps, GitHub)
    or an agent (Computer): one row on Integrations, its server, skills and agents together."""

    name: str
    display_name: str
    description: str = ""
    by: str = ""
    # The built-in integration it brings (connectors' id), if any.
    server: str | None = None
    skills: list[str] = Field(default_factory=list)
    agents: list[PluginAgent] = Field(default_factory=list)


class BuiltInPlugins(BaseModel):
    plugins: list[BuiltInPlugin] = Field(default_factory=list)


class GetBuiltInPlugins(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SetAgentEnabled(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=200)
    enabled: bool


class InstalledPlugin(BaseModel):
    name: str
    display_name: str
    version: str = ""
    description: str = ""
    source: str
    skills: list[str] = Field(default_factory=list)
    servers: list[PluginServer] = Field(default_factory=list)
    # The connectors added for its servers.
    connector_ids: list[str] = Field(default_factory=list)
    # What it has that isn't used here, such as hooks or servers that run on this computer.
    skipped: list[str] = Field(default_factory=list)
    # Everything it brings, used or not (2026-12-02). Empty for plugins installed before.
    parts: list[PluginPart] = Field(default_factory=list)
    homepage: str = ""
    # Off: its skills and servers are off together.
    enabled: bool = True
    created: str = ""
    # Its agents, each with its own switch (2026-12-02).
    agents: list[PluginAgent] = Field(default_factory=list)


class PluginList(BaseModel):
    plugins: list[InstalledPlugin]


PLUGIN_NAME = r"^[a-z0-9][a-z0-9-]{0,63}$"


class GetPluginFiles(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # A plugin's name as installs.NAME has it, so it can't reach outside its own folder (review
    # 2026-12-02: ".." listed and read the Home's system folder).
    name: str = Field(min_length=1, max_length=64, pattern=PLUGIN_NAME)


class PluginFiles(BaseModel):
    paths: list[str]


class ReadPluginFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # A plugin's name as installs.NAME has it, so it can't reach outside its own folder (review
    # 2026-12-02: ".." listed and read the Home's system folder).
    name: str = Field(min_length=1, max_length=64, pattern=PLUGIN_NAME)
    path: str = Field(min_length=1, max_length=500)


class PluginFile(BaseModel):
    path: str
    text: str


class GetGuide(BaseModel):
    model_config = ConfigDict(extra="forbid")


class GuidePage(BaseModel):
    """One page of the NexusAI guide, names filled in, for Help and guide."""

    path: str
    title: str
    description: str
    text: str


class Guide(BaseModel):
    pages: list[GuidePage]


class InstallSomething(BaseModel):
    """A link, a folder path or pasted MCP settings, from the Integrations page's one box."""

    model_config = ConfigDict(extra="forbid")

    source: str = Field(min_length=1, max_length=200_000)


class ExportedPlugin(BaseModel):
    path: str


class MarketplacePlugin(BaseModel):
    """One plugin a marketplace lists, and the link that installs it."""

    name: str
    description: str = ""
    source: str


class InstallResult(BaseModel):
    """What one install did: what's on, what waits for the person's review, which servers were
    added, which settings they still need, and what isn't used here. A marketplace (a repository
    that lists several plugins) installs nothing yet: it says which plugins it has to pick from."""

    kind: Literal["plugin", "skill", "servers", "marketplace"]
    name: str
    on: list[str] = Field(default_factory=list)
    waiting: list[str] = Field(default_factory=list)
    servers: list[str] = Field(default_factory=list)
    needs: list[str] = Field(default_factory=list)
    skipped: list[str] = Field(default_factory=list)
    choices: list[MarketplacePlugin] = Field(default_factory=list)


class ListPlugins(BaseModel):
    pass


class ProposePlugin(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: str = Field(min_length=1, max_length=2000)


class AddPluginServers(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=64)
    values: dict[str, str] = Field(default_factory=dict, max_length=20)


class PluginName(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # A plugin's name as installs.NAME has it, so it can't reach outside its own folder (review
    # 2026-12-02: ".." listed and read the Home's system folder).
    name: str = Field(min_length=1, max_length=64, pattern=PLUGIN_NAME)


class BuiltInRoutine(BaseModel):
    """A routine that comes with the app: its plugin's routine file, and the row that runs it."""

    name: str
    title: str
    description: str
    agent: str
    plugin: str
    enabled: bool
    # HH:MM for one that runs at a time; None for one an event starts.
    time: str | None = None
    next_run: str | None = None
    # The row that runs it, so its last result can show as new until it's opened.
    routine: int | None = None
    last_run: RoutineRunRow | None = None


class SetBuiltInRoutine(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    enabled: bool


# What Night shift learns from besides chats, each with its own switch.
NightPart = Literal["corrections", "habits", "drafts", "tidy"]


class NightNote(BaseModel):
    """One thing a night noted or reworded, as it wrote it."""

    # The memory row.
    id: int
    text: str
    # The version to go back to when it reworded a note it had, or none when the note is new.
    before: int | None = None
    # False once something newer stands in its place, or the person has answered it.
    can_undo: bool = True
    # Only suggested: it isn't used until the person says so.
    suggested: bool = False


class NightChat(BaseModel):
    """A chat a night read."""

    session: str
    title: str


class NightRun(BaseModel):
    """One night of learning about the person: when, how it ended and what it noted."""

    id: int
    time: str
    state: Literal["running", "paused", "done", "skipped", "failed"]
    # What was learned that night, newest first. Not what they declined, undid or wrote over.
    notes: list[NightNote] = Field(default_factory=list)
    error: str | None = None
    finished: str | None = None
    # How much it went through: messages, changes to mail and edited drafts.
    read: int = 0
    # The chats among them that are still there. Nights before 2026-12-26 know only those a note
    # came from.
    chats: list[NightChat] = Field(default_factory=list)
    # Its own notes it joined, replaced or let go.
    tidied: int = 0


class ScheduleList(BaseModel):
    schedules: list[ScheduleRow]
    built_in: list[BuiltInRoutine] = Field(default_factory=list)
    time_check_enabled: bool
    live_mail_enabled: bool
    # The built-in morning brief, shown with the other built-in routines.
    morning_brief_enabled: bool = False
    morning_brief_time: str | None = None
    morning_brief_next: str | None = None
    # Learning about the person from their chats overnight.
    night_shift_enabled: bool = False
    # Its agent's name, and HH:MM in this computer's time.
    night_shift_name: str = ""
    # Its schedule, to run it now; whether a run waits to start, for a quiet moment or the model.
    night_shift_id: int | None = None
    night_shift_waiting: bool = False
    night_shift_time: str | None = None
    # How many days from one run to the next, and when that is.
    night_shift_every: int = 1
    night_shift_next: str | None = None
    # The latest nights, newest first.
    nights: list[NightRun] = Field(default_factory=list)
    night_parts: dict[NightPart, bool] = Field(default_factory=dict)


class RemoveSchedule(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int


class RunSchedule(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int


class SetDefaults(BaseModel):
    model_config = ConfigDict(extra="forbid")

    time_check_enabled: bool | None = None
    live_mail_enabled: bool | None = None
    morning_brief_enabled: bool | None = None
    morning_brief_time: str | None = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    night_shift_enabled: bool | None = None
    night_shift_every: int | None = Field(default=None, ge=1, le=7)
    night_shift_time: str | None = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    night_parts: dict[NightPart, bool] | None = None


class TodayThread(BaseModel):
    id: int
    subject: str
    people: list[str]
    importance: str
    status: str
    category: str | None
    last_date: str
    why: str | None
    # How long since anyone wrote, for mail that's waiting on someone else.
    quiet_days: int = 0
    next_action: str | None = None
    follow_up_on: str | None = None


class DueItem(BaseModel):
    kind: Literal["task", "reminder"]
    title: str
    when: str
    overdue: bool
    # Where it lives in the planner.
    link: str
    task_id: int | None = None
    source_ref: SourceRef | None = None


class ReactToBrief(BaseModel):
    """What the person thought of a morning brief, which the next one goes by."""

    model_config = ConfigDict(extra="forbid")

    session: str = Field(max_length=64)
    artifact: int | None = None
    comment: str = Field(min_length=1, max_length=2000)


class TickBriefLine(BaseModel):
    """A line of the brief that has no matter, ticked off on Today, or put back. One with a matter
    follows the matter's own Done."""

    model_config = ConfigDict(extra="forbid")

    artifact: int
    # The line as Today shows it: its place changes as others come in above it.
    text: str = Field(min_length=1, max_length=10_000)
    done: bool


class BriefReaction(BaseModel):
    day: str
    comment: str = ""


class BriefReacted(BaseModel):
    comment: str = ""
    memory: int


class AgentEntry(BaseModel):
    id: str
    name: str
    does: str
    state: Literal["running", "active", "finished", "off", "past", "failed"]
    when: str
    next_run: str | None = None
    # What it's waiting for, when that isn't a time.
    next_condition: str | None = None
    last_run: str | None = None
    session: str | None = None
    tokens: int = 0


class ListAgents(BaseModel):
    pass


class AgentRegistry(BaseModel):
    agents: list[AgentEntry]


# Agent cards: who each agent is. Names live only in the card files and the person's renames.

TaskState = Literal[
    "queued",
    "working",
    "input_required",
    "blocked",
    "reported",
    "verified",
    "rejected",
    "failed",
    "canceled",
    # Long-running tasks (SUBAGENTS_RESEARCH_MESSAGES_PLAN A2): held, not closed.
    "paused",
    "waiting_budget",
    "waiting_event",
]
OPEN_TASK_STATES = (
    "queued",
    "working",
    "input_required",
    "blocked",
    "reported",
    "paused",
    "waiting_budget",
    "waiting_event",
)
PlanStepState = Literal["pending", "in_progress", "done"]


class TaskPlanStep(BaseModel):
    """One step of a long task's plan, kept by its agent with update_plan."""

    text: str
    state: PlanStepState = "pending"
    note: str | None = None


class TaskCheckpoint(BaseModel):
    """What a long task's last run left for the next: a fresh run starts from this."""

    summary: str
    next_steps: list[str] = Field(default_factory=list)
    artifacts: list[str] = Field(default_factory=list)
    time: str
    # Written by the harness when the run ended without saving one.
    automatic: bool = False


HANDLE_PATTERN = r"^[a-z][a-z0-9-]{1,23}$"


class AgentMascot(BaseModel):
    style: str
    seed: str


class AgentNow(BaseModel):
    """What the agent is doing this moment, worked out from runs and tasks."""

    state: Literal["idle", "working", "waiting", "blocked", "off"]
    task_id: int | None = None
    waiting_on: str | None = None
    since: str | None = None
    reason: str | None = None


class AgentUsage(BaseModel):
    tokens_today: int = 0
    tokens_week: int = 0
    # Its average day over the last week, so today's number has something to be read against.
    tokens_usual_day: int = 0
    messages_today: int = 0
    tasks_verified: int = 0
    tasks_rejected: int = 0
    tasks_blocked: int = 0


class AgentStart(BaseModel):
    """Something that starts an agent by itself: a built-in routine, by key, and its time if any."""

    key: Literal["on-new-mail", "every-hour", "every-morning"]
    time: str | None = None


class AgentCard(BaseModel):
    id: str
    name: str
    handle: str
    role: str
    can_do: list[str]
    default: bool
    may_assign_to: list[str]
    talks_to_person: bool
    accepts: list[str]
    mascot: AgentMascot
    version: str
    renamed: bool = False
    # "yours" for an agent the person made, named by its schedule's or trigger's title.
    kind: Literal["built_in", "yours", "plugin"] = "built_in"
    tools: list[str] = Field(default_factory=list)
    now: AgentNow = Field(default_factory=lambda: AgentNow(state="idle"))
    usage: AgentUsage = Field(default_factory=AgentUsage)
    # The plugin its file came from, by its display name. None for the person's own.
    plugin: str | None = None
    # The jobs that are this agent's alone (jobs.py), in a few words each.
    jobs: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    starts: list[AgentStart] = Field(default_factory=list)
    # It reads mail from anyone, so it never gets tools that send, delete or change settings.
    reads_untrusted_mail: bool = False
    # The model it uses, as the gateway routes it (`claude-cli/opus`), when not the default; and
    # whether that's the person's choice in Settings rather than its file's.
    model: str | None = None
    model_chosen: bool = False


class SetAgentModel(BaseModel):
    """The person's choice of model for one agent; none goes back to its file's, or the default."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=100)
    model: str | None = Field(default=None, max_length=200)


class ListCards(BaseModel):
    pass


class CardList(BaseModel):
    cards: list[AgentCard]


class RenameAgent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(max_length=40)
    name: str = Field(min_length=1, max_length=40)
    handle: str = Field(pattern=HANDLE_PATTERN)

    @field_validator("name")
    @classmethod
    def _trimmed(cls, value: str) -> str:
        value = " ".join(value.split())
        if not value:
            raise ValueError("A name can't be blank.")
        return value


class ResetAgentName(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(max_length=40)


class SetMascot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(max_length=40)
    seed: str = Field(min_length=1, max_length=40)


class TeamTask(BaseModel):
    id: int
    # What it's called on screen; the objective is what its agent was told.
    title: str
    objective: str
    expected_output: str
    done_criteria: str
    references: list[str]
    assigner: str
    owner: str
    state: TaskState
    outcome: str | None = None
    evidence: list[str] = Field(default_factory=list)
    verdict: str | None = None
    failure: str | None = None
    untrusted: bool
    parent: int | None = None
    due: str | None = None
    budget_tokens: int
    tokens_used: int = 0
    attempts: int = 0
    owner_session: str | None = None
    assigner_session: str | None = None
    # The call that gave it, so a chat finds the task while that call still waits for its result.
    tool_call: str | None = None
    created: str
    updated: str
    # A subagent: the agent gave this to itself, run as a new instance in a child session.
    subagent: bool = False
    # Long-running: continues in fresh runs from its plan and checkpoint, within its budgets.
    long_running: bool = False
    plan: list[TaskPlanStep] = Field(default_factory=list)
    checkpoint: TaskCheckpoint | None = None
    daily_budget_tokens: int | None = None
    # Rolled up over its subagents.
    tokens_today: int = 0
    # Why it's held (paused, waiting_budget, waiting_event), in words.
    held_because: str | None = None


class TeamMessage(BaseModel):
    id: int
    task_id: int | None
    kind: str
    sender: str
    recipient: str | None
    text: str
    time: str
    untrusted: bool


class ListTeamTasks(BaseModel):
    model_config = ConfigDict(extra="forbid")

    open_only: bool = False


class TeamTaskList(BaseModel):
    tasks: list[TeamTask]


class GetTeamTask(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int


class TaskStep(BaseModel):
    """One tool call the agent doing a task made, for following the work as it happens."""

    tool: str
    input: dict[str, Any] = Field(default_factory=dict)
    status: str
    started: str


class TeamTaskView(BaseModel):
    task: TeamTask
    messages: list[TeamMessage]
    children: list[TeamTask]
    # The doing agent's latest steps on this task, oldest first.
    steps: list[TaskStep] = Field(default_factory=list)


class NoteOnTeamTask(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int
    text: str = Field(min_length=1, max_length=2000)


class CancelTeamTask(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int


class RetryTeamTask(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int


class PauseTeamTask(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int


class ResumeTeamTask(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int


class ContinueTeamTask(BaseModel):
    """Continue a held or working task, with a steering note for its next run."""

    model_config = ConfigDict(extra="forbid")

    id: int
    note: str = Field(default="", max_length=2000)
    # Only the person raises a budget: no agent can raise its own.
    budget_tokens: int | None = Field(default=None, ge=1000, le=100_000_000)


class BriefLine(BaseModel):
    text: str
    # The matter it's about, so the line can follow it during the day.
    matter: int | None = None
    # Code changed it since the morning: added for a matter that came up, or updated; or the
    # person marked its matter done or dismissed it from here, which the line says until morning.
    mark: Literal["added", "updated", "done", "dismissed"] | None = None
    at: str | None = None


class BriefSections(BaseModel):
    """The brief in the parts Today lays out: one line on what matters most, then what's new and
    what's still open, one line per matter."""

    # The first line, as a line like the rest with its matter (a list of one, or none), so it has
    # the matter's menu and follows the matter through the day too.
    lead: list[BriefLine] = Field(default_factory=list)
    new: list[BriefLine] = Field(default_factory=list)
    open: list[BriefLine] = Field(default_factory=list)


class DoneItem(BaseModel):
    title: str
    when: str | None = None
    why: str = ""


class TodayView(BaseModel):
    brief: str
    needs_you: list[TodayThread]
    # Waiting on someone, and it's time to chase them.
    follow_ups: list[TodayThread] = Field(default_factory=list)
    waiting: list[TodayThread]
    automated_count: int
    prep_session: str | None
    prep_text: str | None
    prep_sections: BriefSections | None = None
    # When code last kept the brief in step with a matter, after the run wrote it.
    prep_updated: str | None = None
    # What got done since yesterday began, worked out by the app rather than the brief.
    prep_done: list[DoneItem] = Field(default_factory=list)
    # What the brief's citation numbers point to.
    prep_sources: list[SourceRef] = Field(default_factory=list)
    prep_at: str | None = None
    prep_artifact: int | None = None
    # The run that wrote it, for "What it was fed" (IL-7).
    prep_run: int | None = None
    prep_freshness: Literal["fresh", "stale", "partial", "failed", "none"] = "none"
    prep_comment: str = ""
    due: list[DueItem] = Field(default_factory=list)


class MarkTodaySeen(BaseModel):
    pass


class MailSuggestion(BaseModel):
    id: int
    category: str
    senders: list[str]
    reason: str
    # Also keeps this mail away from the agent, and archives what's old and read.
    quiet: bool
    emails: int
    # Counted by the app, so the person never has to take the agent's word for it.
    opened: int
    replied: int
    to_archive: int


class ListMailSuggestions(BaseModel):
    pass


class MailSuggestionList(BaseModel):
    suggestions: list[MailSuggestion]


class DecideMailSuggestion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int
    accept: bool


class ContactRow(BaseModel):
    address: str
    written: int
    last: str


class CorrectionRow(BaseModel):
    sender: str
    field: str
    value: str
    said: str
    times: int
    latest: str


class KnowledgeLayer(BaseModel):
    name: str
    text: str
    trust: str


class AgentKnowledge(BaseModel):
    brief_reactions: list[BriefReaction] = Field(default_factory=list)
    layers: list[KnowledgeLayer]
    corrections: list[CorrectionRow]
    contacts: list[ContactRow]
    judged: int
    learning_state: str
    learning_done: int
    learning_total: int
    conversations_unread: int


class GetAgentKnowledge(BaseModel):
    pass


class PreviewMail(BaseModel):
    model_config = ConfigDict(extra="forbid")

    thread: int


class PreviewAgent(BaseModel):
    """What an agent would be sent, for a message like this one (the Mail agent: for an email)."""

    model_config = ConfigDict(extra="forbid")

    agent: str = Field(min_length=1, max_length=120)
    text: str = Field(default="", max_length=2000)
    thread: int | None = None


class AgentPart(BaseModel):
    """One named part of what an agent is sent (decision 25): on or off in its file."""

    name: str
    layer: str
    on: bool
    editable: bool = False
    edited: bool = False


class MailPreview(BaseModel):
    layers: list[KnowledgeLayer]
    given: str
    instruction: str
    approx_tokens: int
    parts: list[AgentPart] = Field(default_factory=list)


EditablePart = Literal["role", "know-how"]


class EditAgentPart(BaseModel):
    """Your own words for an agent's role or the shared know-how (IL-3); the next run uses it."""

    model_config = ConfigDict(extra="forbid")

    agent: str = Field(min_length=1, max_length=120)
    part: EditablePart
    text: str = Field(min_length=1, max_length=40000)


class GetPartVersions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    agent: str = Field(min_length=1, max_length=120)
    part: EditablePart


class RestoreAgentPart(BaseModel):
    """Bring back an earlier version, or the built-in one (version None). Nothing is lost."""

    model_config = ConfigDict(extra="forbid")

    agent: str = Field(min_length=1, max_length=120)
    part: EditablePart
    version: int | None = None


class PartVersion(BaseModel):
    id: int | None
    time: str | None
    by: str
    text: str
    live: bool


class PartVersions(BaseModel):
    """Newest first; the built-in one always last (IL-4)."""

    versions: list[PartVersion]


class GetRunView(BaseModel):
    model_config = ConfigDict(extra="forbid")

    turn: int


class RunMemory(BaseModel):
    id: int
    kind: str
    text: str
    status: str


class RunChange(BaseModel):
    tool: str
    detail: str
    status: str
    activity: int | None = None
    undoable: bool = False


class RunView(BaseModel):
    """One run: what it was fed, why it decided, what it changed (IL-7, IL-8, IL-9). Try it
    returns the same shape with nothing saved (IL-6)."""

    turn: int | None
    agent: str
    time: str
    decided: str = ""
    reason: str = ""
    layers: list[KnowledgeLayer] = Field(default_factory=list)
    pushed: list[RunMemory] = Field(default_factory=list)
    pulled: list[RunMemory] = Field(default_factory=list)
    cut: list[RunMemory] = Field(default_factory=list)
    matched: list[str] = Field(default_factory=list)
    changes: list[RunChange] = Field(default_factory=list)


class TryAgent(BaseModel):
    """The Mail agent on one chosen email, nothing saved. Spends allowance, so only on request."""

    model_config = ConfigDict(extra="forbid")

    thread: int


class ReadMoreMail(BaseModel):
    model_config = ConfigDict(extra="forbid")

    count: int = Field(ge=1, le=5000)


class GetToday(BaseModel):
    pass


MemoryList.model_rebuild()


class UseStarters(BaseModel):
    pass


class AgentQueueItem(BaseModel):
    id: int
    title: str
    status: str
    time: str
    error: str | None = None
    session: str | None = None


class GetAgentQueue(BaseModel):
    pass


class AgentQueue(BaseModel):
    pending: int
    running: int
    failed: int
    oldest_pending: str | None = None
    items: list[AgentQueueItem]


class QueueAction(BaseModel):
    id: int
    action: Literal["retry", "cancel"]


# Skills: know-how an agent loads when it needs it.


class SkillFile(BaseModel):
    path: str
    text: str


class Skill(BaseModel):
    name: str
    description: str
    origin: Literal["built_in", "yours"]
    active: bool
    problem: str | None = None
    # Turned off by the person: installed, but no agent is offered it (2026-12-02).
    off: bool = False
    agents: list[str]
    needs_tools: list[str]
    files: list[str]
    body: str
    loads: int = 0
    last_loaded: str | None = None
    # What changes between uses ($for, $period), each with its usual value (plan §4.1).
    arguments: list[SkillArgument] = Field(default_factory=list)
    # The routines that use it (its page's Used by).
    used_by: list[SkillUse] = Field(default_factory=list)


class SkillArgument(BaseModel):
    name: str
    default: str = ""


class SkillUse(BaseModel):
    id: int
    name: str
    trigger: str
    last_result: str | None = None
    last_time: str | None = None


class SkillProposal(BaseModel):
    id: int
    name: str
    description: str
    agents: list[str]
    needs_tools: list[str]
    source: str
    files: list[SkillFile]
    flags: list[str]
    status: Literal["waiting", "approved", "rejected"]
    proposed_by: str
    created: str


class ListSkills(BaseModel):
    pass


class SetSkillEnabled(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=64)
    enabled: bool


class SetPluginEnabled(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=64)
    enabled: bool


class SkillList(BaseModel):
    skills: list[Skill]
    proposals: list[SkillProposal]


class AddSkill(BaseModel):
    """From a link, or the text of a SKILL.md. Either way it's a proposal to review first."""

    model_config = ConfigDict(extra="forbid")

    url: str | None = Field(default=None, max_length=2000)
    text: str | None = Field(default=None, max_length=200_000)


class DecideSkill(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int
    approve: bool


class SkillName(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=64)


# Monitoring and the agent map


class MonitorAlert(BaseModel):
    id: int
    kind: str
    agent: str | None = None
    task_id: int | None = None
    detail: str
    time: str
    seen: bool = False


class MapEdge(BaseModel):
    """One open task between two agents: who gave it, who has it, and how it's going."""

    task_id: int
    source: str
    target: str
    state: str
    objective: str
    messages: int
    waiting: str
    trouble: str | None = None


class GetAgentMap(BaseModel):
    pass


class AgentMap(BaseModel):
    cards: list[AgentCard]
    edges: list[MapEdge]
    cycles: list[list[str]]
    alerts: list[MonitorAlert]


class RunSpan(BaseModel):
    """One step of a run: the run itself, a model call, a tool call, a skill load or a message."""

    kind: Literal["run", "model", "tool", "skill", "message"]
    id: str
    name: str
    agent: str | None = None
    time: str
    status: str | None = None
    detail: str | None = None
    tokens: int = 0
    children: list[RunSpan] = Field(default_factory=list)


class ListRuns(BaseModel):
    model_config = ConfigDict(extra="forbid")

    limit: int = Field(default=30, ge=1, le=200)
    # One agent's runs, for its Runs tab.
    agent: str | None = Field(default=None, max_length=120)


class RunList(BaseModel):
    runs: list[RunSpan]


class GetRunTree(BaseModel):
    model_config = ConfigDict(extra="forbid")

    turn: int


class SeeAlerts(BaseModel):
    pass


# Matters: one record for each real thing going on (docs/MATTERS_PLAN.md).
MatterState = Literal["waiting_on_you", "waiting_on_others", "fyi", "done"]
MatterEventKind = Literal[
    "started",
    "joined",
    "mail",
    "sent",
    "task",
    "due",
    "closed",
    "done",
    "dismissed",
    "reopened",
    "moved",
    "merged",
    "linked",
    "kept",
    "looks_done",
    "suggested",
    "accepted",
    "declined",
]
MatterMarkKind = Literal["in", "sent", "due", "reminder", "closed", "reopened", "step"]


class MatterWork(BaseModel):
    kind: Literal["task", "reminder"]
    id: int
    title: str
    when: str | None = None
    thread: int | None = None
    proposed: bool = False
    # A reminder that belongs to a task names it: it's listed under it, and goes with it.
    parent: int | None = None


class MatterRow(BaseModel):
    id: int
    title: str
    state: MatterState
    # What happens next, in a few words: the open task, or what the latest email asks.
    next: str | None = None
    # What its newest email with something to do asks of the person, and that conversation.
    action: Literal["reply", "do", "decide", "read"] | None = None
    action_thread: int | None = None
    due: str | None = None
    importance: str = "normal"
    people: list[str] = Field(default_factory=list)
    emails: int = 0
    threads: int = 0
    work: list[MatterWork] = Field(default_factory=list)
    last_date: str
    quiet_days: int = 0
    started: str | None = None
    # The newest conversation in it, to open the email itself.
    latest: SourceRef | None = None


class MatterChange(BaseModel):
    id: int
    matter: int
    title: str
    time: str
    kind: MatterEventKind
    text: str
    why: str = ""
    source: SourceRef | None = None
    # An email's sender and its first line, so the timeline reads as what was said (2026-12-14).
    who: str = ""
    excerpt: str = ""


class MatterDue(BaseModel):
    matter: int
    title: str
    what: str
    when: str
    kind: Literal["task", "reminder"]


class MattersBrief(BaseModel):
    seen: str | None = None
    changes: list[MatterChange]
    needs_you: list[MatterRow]
    waiting: list[MatterRow]
    fyi: list[MatterRow]
    # Matters with only Posty's suggestions open, for the "show suggested too" switch.
    suggested: list[MatterRow] = Field(default_factory=list)
    next: list[MatterDue]


class MatterMark(BaseModel):
    time: str
    kind: MatterMarkKind
    label: str


class MatterLane(BaseModel):
    matter: MatterRow
    marks: list[MatterMark]


class MattersWeek(BaseModel):
    start: str
    lanes: list[MatterLane]


class MatterThread(BaseModel):
    id: int
    subject: str
    status: str
    emails: int
    last_date: str
    how: str
    why: str


class MatterLinkRow(BaseModel):
    """Another matter this one is like, without being the same thing."""

    matter: int
    title: str
    state: MatterState
    why: str


class MatterFile(BaseModel):
    ref: str
    title: str
    # The email it came with, when it came by mail.
    source: SourceRef | None = None


class MatterDetail(BaseModel):
    matter: MatterRow
    # The latest changes, oldest first; `earlier` says there are more before them.
    events: list[MatterChange]
    earlier: bool = False
    threads: list[MatterThread]
    people: list[str]
    related: list[MatterLinkRow] = Field(default_factory=list)
    files: list[MatterFile] = Field(default_factory=list)
    # What's finished in it, newest first, shown closed under its open work.
    done: list[MatterWork] = Field(default_factory=list)


class GetMatterEvents(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int
    # The oldest change shown so far; the page before it comes back.
    before: int


class MatterEvents(BaseModel):
    events: list[MatterChange]
    earlier: bool


class MatterItem(BaseModel):
    """Something else open in the matter, offered when one thing in it is finished."""

    ref: str
    kind: Literal["task", "reminder", "thread"]
    title: str
    when: str | None = None
    # Ticked to start with: the same email asked for it, so it's most likely finished too.
    suggested: bool = False
    # An AI suggestion not yet accepted, shown as one wherever it appears.
    proposed: bool = False
    why: str = ""


class GetMatterRelated(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # What was just finished, as "task:88" or "thread:12".
    ref: str = Field(max_length=40)


class MatterRelated(BaseModel):
    matter: int | None = None
    title: str = ""
    items: list[MatterItem] = Field(default_factory=list)


class CloseMatterItems(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trigger: str = Field(max_length=40)
    close: list[str] = Field(default_factory=list, max_length=100)
    # Left open on purpose, so they aren't offered again for the same thing.
    keep: list[str] = Field(default_factory=list, max_length=100)


class ReopenMatterItems(BaseModel):
    model_config = ConfigDict(extra="forbid")

    refs: list[str] = Field(max_length=100)


class MergeMatters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int
    into: int


class AttachToMatter(BaseModel):
    model_config = ConfigDict(extra="forbid")

    matter: int
    ref: str = Field(max_length=40)
    why: str = Field(default="", max_length=300)


class GetMattersBrief(BaseModel):
    model_config = ConfigDict(extra="forbid")


class GetMattersWeek(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # The Monday the week starts on; the current week when left out.
    start: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    # How many days from there. The Week tab loads more as it's scrolled, up to half a year.
    days: int = Field(default=7, ge=1, le=186)


class ListMatters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    include_done: bool = False


class MatterList(BaseModel):
    matters: list[MatterRow]


class GetMatter(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int


class MatterAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int


class UnlinkThread(BaseModel):
    model_config = ConfigDict(extra="forbid")

    thread: int


class MatterDone(BaseModel):
    closed: int = 0


class QueueMessage(BaseModel):
    """A message typed while the chat's agent is working. It waits, then goes with the others."""

    model_config = ConfigDict(extra="forbid")

    session: str = Field(max_length=64)
    text: str = Field(min_length=1, max_length=20000)


class EditQueued(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int
    text: str = Field(min_length=1, max_length=20000)


class RemoveQueued(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int


class GetSessionQueue(BaseModel):
    session: str = Field(max_length=64)


class QueuedMessage(BaseModel):
    id: int
    text: str
    created: str
    attached: list[ContextItem] = Field(default_factory=list)


class SessionQueue(BaseModel):
    """Oldest first. They go together as one message when the agent is free."""

    items: list[QueuedMessage]


class QueueChanged(BaseModel):
    session: str


class ListUnreadAnswers(BaseModel):
    pass


class UnreadAnswer(BaseModel):
    session: str
    title: str
    agent: str
    # The first line of the newest answer, so the list says what arrived.
    preview: str
    at: str
    # The routine whose last run this chat is, so the Routines page and its count can say so.
    routine: int | None = None


class UnreadAnswers(BaseModel):
    """Chats with an answer the person hasn't seen, newest first. Separate from what's waiting on
    them: an answer is news, not a question."""

    items: list[UnreadAnswer]


ChatEntryKind = Literal[
    "skill", "routine", "action", "agent", "mail", "matter", "task", "document", "person"
]
ChatEntrySource = Literal["built_in", "plugin", "yours"]


class ListChatEntries(BaseModel):
    pass


class ChatEntry(BaseModel):
    """One line in the chat's / or @ list."""

    kind: ChatEntryKind
    # What's typed after / or @, with no spaces.
    name: str
    title: str
    line: str
    source: ChatEntrySource
    # For a thing picked with @: what the message carries, as an attached item ("thread:12"),
    # and its date (YYYY-MM-DD), which the chat writes the person's way.
    ref: str | None = None
    date: str | None = None


class FindChatThings(BaseModel):
    """What @ points at besides agents, found as the person types after it."""

    model_config = ConfigDict(extra="forbid")

    text: str = Field(max_length=200)


class ChatThings(BaseModel):
    items: list[ChatEntry]


class ChatEntries(BaseModel):
    """The one registry behind / (things to do) and @ (who to ask). Mail, documents, matters and
    tasks for @ come from search as the person types, so they aren't listed here."""

    slash: list[ChatEntry]
    at: list[ChatEntry]


Skill.model_rebuild()


class ListFeedback(BaseModel):
    """What the person did, newest first (IL-26)."""

    model_config = ConfigDict(extra="forbid")
    action: str | None = None
    limit: int = Field(default=100, ge=1, le=500)


class FeedbackRow(BaseModel):
    id: str
    time: str
    action: str
    target: str
    target_id: str
    old: Any = None
    new: Any = None
    refs: dict[str, Any] = Field(default_factory=dict)
    run: int | None = None
    origin: str
    account: str | None = None
    # The row this one takes back, when it's an undo.
    undo_of: str | None = None


class FeedbackList(BaseModel):
    rows: list[FeedbackRow]
