"""The research book is a list of these. Everything else (the tree, the pages, the scores) is
computed by folding them in order, so the book can be replayed, stepped through and checked.
"""

from typing import Annotated, Any, Literal

from pydantic import Field

from research_engine.contracts.common import (
    Contract,
    Cost,
    Id,
    NodeKind,
    NodeState,
    Score,
    ShortText,
    Text,
)
from research_engine.contracts.messages import (
    Blocker,
    Finding,
    PlanStep,
    Profile,
    Signal,
    Steer,
    TaskAssignment,
    TaskResult,
    Trigger,
)


class RootStarted(Contract):
    kind: Literal["root.started"] = "root.started"
    title: ShortText
    goal: Text
    started_by: ShortText = "person"
    watch_terms: list[ShortText] = []
    profile: Profile | None = None
    """What kind of research this book does. None means the default (3GPP patents)."""


class RunStarted(Contract):
    """A run is one page of the book: one tick, from a schedule, a signal or a person."""

    kind: Literal["run.started"] = "run.started"
    reason: ShortText
    trigger: Trigger | None = None
    """What started this cycle. None in books written before cycles existed."""


class RunEnded(Contract):
    kind: Literal["run.ended"] = "run.ended"
    summary: str = ""
    """Written by the model; the only free text on a page. Every other line comes from entries."""


class NodeProposed(Contract):
    kind: Literal["node.proposed"] = "node.proposed"
    node_kind: NodeKind
    parent_id: Id | None
    title: ShortText
    question: Text
    why: Text
    domain: ShortText | None = None


class NodeMoved(Contract):
    """A node changed state. The fold refuses any move not in `tree.TRANSITIONS`."""

    kind: Literal["node.moved"] = "node.moved"
    to: NodeState
    reason: Text


class TaskAssigned(Contract):
    kind: Literal["task.assigned"] = "task.assigned"
    assignment: TaskAssignment
    prompt_hash: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    session: Id | None = None
    """The worker session that took the task, so the book shows who did what."""
    engine: Id | None = None
    """The engine (process) that handed the task out. After a restart, an engine hands back
    only its own tasks; another engine's run until their lease ends."""
    lease_seconds: Annotated[int, Field(ge=1)] | None = None
    """The task is handed back if its worker is silent this long. Every tool call or reply
    for the task renews it."""


class ModelReplied(Contract):
    kind: Literal["model.replied"] = "model.replied"
    task_id: Id
    raw: str
    parsed: dict[str, Any] | None = None
    error: str | None = None
    cost: Cost = Cost()


class ToolCalled(Contract):
    kind: Literal["tool.called"] = "tool.called"
    task_id: Id
    tool: Id
    role: ShortText
    args: dict[str, Any]
    ok: bool
    summary: str = ""
    source_ids: list[Id] = []
    error: str | None = None
    cost: Cost = Cost()
    listed_ids: list[Id] = []
    """Ids the call only listed (search results): nameable, not citable."""


class FindingAdded(Contract):
    kind: Literal["finding.added"] = "finding.added"
    finding_id: Id
    finding: Finding


class BlockerAdded(Contract):
    kind: Literal["blocker.added"] = "blocker.added"
    blocker_id: Id
    blocker: Blocker


class ScoreChanged(Contract):
    kind: Literal["score.changed"] = "score.changed"
    score: Score
    parts: dict[str, Score]
    reason: ShortText


class SignalReceived(Contract):
    kind: Literal["signal.received"] = "signal.received"
    signal: Signal
    matched: list[Id] = []


class BudgetReserved(Contract):
    kind: Literal["budget.reserved"] = "budget.reserved"
    cost: Cost


class BudgetSettled(Contract):
    """What a node actually spent. Its reservation is released at the same time."""

    kind: Literal["budget.settled"] = "budget.settled"
    reserved: Cost
    spent: Cost


class BudgetRefused(Contract):
    kind: Literal["budget.refused"] = "budget.refused"
    needed: Cost
    left: Cost


class ArtifactDrafted(Contract):
    kind: Literal["artifact.drafted"] = "artifact.drafted"
    artifact: Literal["invention_disclosure", "paper_outline"]
    title: ShortText
    markdown: str


class SessionLinked(Contract):
    """The harness opened a chat session for a task: the link between the book and the
    harness's own logs."""

    kind: Literal["session.linked"] = "session.linked"
    task_id: Id
    session: Id


class ResultSubmitted(Contract):
    """A worker's result exactly as it came in, before any check. What the engine did with it
    follows in the next entries."""

    kind: Literal["result.submitted"] = "result.submitted"
    task_id: Id
    result: TaskResult


class PlanUpdated(Contract):
    """A session's checklist, whole (each update replaces the last). Also a sign of life."""

    kind: Literal["plan.updated"] = "plan.updated"
    task_id: Id
    steps: Annotated[list[PlanStep], Field(min_length=1, max_length=12)]
    title: ShortText | None = None
    """A better name for the session, once it knows what the task is really about."""


class BookPaused(Contract):
    """No new task starts until the book is resumed: out of budget, a quota error, or the
    person. `until` is when it resumes by itself (ISO time), if known."""

    kind: Literal["book.paused"] = "book.paused"
    reason: ShortText
    until: str | None = None


class BookResumed(Contract):
    kind: Literal["book.resumed"] = "book.resumed"
    reason: ShortText


class ResultRefused(Contract):
    """A result the checks sent back: what was wrong. The session fixes it and sends again."""

    kind: Literal["result.refused"] = "result.refused"
    task_id: Id
    problems: Annotated[list[str], Field(min_length=1)]


class UsageRecorded(Contract):
    """What a harness session spent on a task, as the harness counted it."""

    kind: Literal["usage.recorded"] = "usage.recorded"
    task_id: Id
    session: Id | None = None
    cost: Cost


class WrapUpAsked(Contract):
    """The person asked to end this cycle's exploring: running tasks finish, nothing new
    starts, then the consolidate task runs."""

    kind: Literal["wrapup.asked"] = "wrapup.asked"
    reason: ShortText


class SteerGiven(Contract):
    kind: Literal["steer.given"] = "steer.given"
    steer: Steer


class FindingsMerged(Contract):
    """Findings that say the same thing. The dropped ones point to the kept one from now on."""

    kind: Literal["findings.merged"] = "findings.merged"
    keep: Id
    dropped: Annotated[list[Id], Field(min_length=1)]
    why: ShortText


class CheckpointIdea(Contract):
    node_id: Id
    title: ShortText
    rank: Annotated[int, Field(ge=1)]
    score: Score | None = None
    """The direction's own score: its self-ratings plus its evidence."""
    why: Annotated[str, Field(max_length=300)] = ""
    """The consolidator's reason, or the engine's when it ranked the idea itself."""
    consolidator_score: Score | None = None
    """The consolidator's score, when it gave one."""


class CheckpointWritten(Contract):
    """Where a cycle left the book: what to read, and what the next cycle starts from."""

    kind: Literal["checkpoint.written"] = "checkpoint.written"
    cycle: Annotated[int, Field(ge=1)]
    summary: Annotated[str, Field(max_length=1200)]
    ideas: list[CheckpointIdea] = []
    key_findings: list[Id] = []
    directions: list[Id] = []
    """Nodes queued for the next cycle, best first."""
    coverage: dict[str, int] = Field(default_factory=dict)
    """Counts: directions tried, merged, sources read, searches run."""
    spent: Cost = Cost()
    by: Literal["consolidator", "engine"] = "consolidator"
    """`engine` when the consolidate task failed and the engine ranked by score alone."""


Event = Annotated[
    RootStarted
    | RunStarted
    | RunEnded
    | NodeProposed
    | NodeMoved
    | TaskAssigned
    | ModelReplied
    | ToolCalled
    | FindingAdded
    | BlockerAdded
    | ScoreChanged
    | SignalReceived
    | BudgetReserved
    | BudgetSettled
    | BudgetRefused
    | ArtifactDrafted
    | SessionLinked
    | ResultSubmitted
    | SteerGiven
    | PlanUpdated
    | ResultRefused
    | UsageRecorded
    | WrapUpAsked
    | BookPaused
    | BookResumed
    | FindingsMerged
    | CheckpointWritten,
    Field(discriminator="kind"),
]


Actor = Literal["engine", "model", "person", "harness"]


class LedgerEntry(Contract):
    contract: Literal["LedgerEntry@1"] = "LedgerEntry@1"
    root_id: Id
    seq: Annotated[int, Field(ge=1)]
    at: Annotated[str, Field(pattern=r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")]
    node_id: Id | None = None
    run_id: Id | None = None
    actor: Actor = "engine"
    event: Event
    prev_hash: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    hash: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
