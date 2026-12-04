"""What goes down to a worker and what comes back up.

A harness never needs more than these to take part: it reads a `TaskAssignment`, does the work
with its own model and tools, and returns a `TaskResult` (pull driver), or the engine runs the
loop itself and the model answers one `Decision` per turn (push driver).
"""

from typing import Annotated, Any, Literal

from pydantic import Field

from research_engine.contracts.common import (
    Confidence,
    Contract,
    Cost,
    Id,
    NodeKind,
    Score,
    ShortText,
    Text,
)

ToolRole = Literal["doc_search", "doc_read", "outcomes", "prior_art", "papers", "book", "other"]


class ToolSpec(Contract):
    """One tool as the harness offers it (MCP-shaped), plus the role the engine uses it for."""

    name: Id
    role: ToolRole
    description: Text
    input_schema: dict[str, Any] = Field(default_factory=dict)
    external: bool = False
    """True when the tool sends its arguments outside the company. Idea text never goes to one."""


class SkillRef(Contract):
    name: Id
    text: Text


class NodeBudget(Contract):
    max_cost: Cost
    max_steps: Annotated[int, Field(ge=1, le=50)] = 8


class FindingRef(Contract):
    """A finding as a child sees it: an id to cite, the claim, and where it came from."""

    id: Id
    claim: Text
    cites: list[Id]


class ContextSlice(Contract):
    """The part of the book a child is shown. Never the whole book."""

    root_goal: Text
    parent_brief: Text
    top_findings: Annotated[list[FindingRef], Field(max_length=8)] = []
    open_blockers: Annotated[list[ShortText], Field(max_length=5)] = []
    already_tried: Annotated[list[ShortText], Field(max_length=10)] = []
    sibling_titles: Annotated[list[ShortText], Field(max_length=10)] = []
    signals_since_last_run: Annotated[list[ShortText], Field(max_length=5)] = []
    in_progress: Annotated[list[ShortText], Field(max_length=12)] = []
    """Directions open or running anywhere in the tree right now, so a task doesn't repeat one."""
    queries_run: Annotated[list[ShortText], Field(max_length=20)] = []
    """Searches already run in this book, newest first."""
    sources_read: Annotated[list[Id], Field(max_length=40)] = []
    """Sources already read in this book, newest first."""
    steer: Text | None = None
    """The person's direction for the book (focus, avoid, a note), as the model reads it."""
    ideas: Annotated[list[ShortText], Field(max_length=30)] = []
    """Consolidate tasks only: every finished direction, as "id: title (score): summary"."""
    all_findings: Annotated[list[FindingRef], Field(max_length=40)] = []
    """Consolidate tasks only: the book's findings, so duplicates can be named."""


TaskKind = Literal["plan", "explore", "probe", "rank", "draft", "consolidate"]


class PlanStep(Contract):
    """One step of a task's checklist. The shape of an Agent Client Protocol plan entry."""

    content: ShortText
    status: Literal["pending", "in_progress", "completed"] = "pending"
    priority: Literal["high", "medium", "low"] = "medium"
    note: Annotated[str, Field(max_length=300)] = ""
    """What the step found or why it changed, in a few words."""


class Criterion(Contract):
    name: Annotated[str, Field(pattern=r"^[a-z][a-z_]{1,30}$")]
    means: ShortText


class Profile(Contract):
    """What kind of research a book does: the words the model reads and what it rates."""

    contract: Literal["Profile@1"] = "Profile@1"
    id: Id
    domain: ShortText
    """Where the research happens, as in "a search for <aim> in <domain>"."""
    aim: ShortText
    """What the research looks for."""
    criteria: Annotated[list[Criterion], Field(min_length=1, max_length=6)]
    """What the model rates each result on, 0 to 1. The engine adds evidence itself."""
    confidential: bool = True
    """True: the idea must not leave the company, so external tools never get its text."""


class TaskAssignment(Contract):
    contract: Literal["TaskAssignment@1"] = "TaskAssignment@1"
    task_id: Id
    root_id: Id
    node_id: Id
    node_kind: NodeKind
    kind: TaskKind
    goal: Text
    why: Text
    context: ContextSlice
    instructions: list[ShortText]
    skills: list[SkillRef] = []
    tools: list[ToolSpec] = []
    budget: NodeBudget
    profile: Profile | None = None
    """The book's profile. None means the default (3GPP patents)."""
    returns: Literal["TaskResult@1"] = "TaskResult@1"
    prompt: str = ""
    """The exact text the engine rendered for this task. A harness may send it as is."""
    parallel_tools: Annotated[int, Field(ge=1, le=10)] = 1
    """How many tool calls the worker may make at once (one `call_tools` turn)."""
    cycle: Annotated[int, Field(ge=1)] | None = None
    """The cycle (run) this task belongs to."""
    reply_via: Literal["json", "mcp"] | None = None
    """How the worker reports: one JSON reply (default), or the research_submit tool (kit)."""
    plan: Annotated[list[PlanStep], Field(max_length=12)] = []
    """The task's checklist to start from: the task profile's steps, or, when the task runs
    again after a halt, the steps as the last session left them."""
    title: ShortText | None = None
    """A short name for the session, e.g. "Explore · Page-aware wake-up"."""
    tool_prefix: Annotated[str, Field(max_length=40)] | None = None
    """How the session's research tools are named, when not "research_" (a harness may add
    its own prefix to MCP tools, as NexusAI's "mcp_research_")."""


class Finding(Contract):
    claim: Text
    cites: Annotated[list[Id], Field(min_length=1, max_length=10)]
    confidence: Confidence
    kind: Literal["fact", "gap", "idea"] = "fact"
    builds_on: Annotated[list[Id], Field(max_length=10)] = []
    """Finding ids in the book this one extends. Unknown ids are dropped, with a note."""
    search_results: Annotated[list[Id], Field(max_length=10)] = []
    """Sources this finding draws on that were only seen in a search listing, not read."""


class PriorArt(Contract):
    """The closest thing already out there, and how the idea differs from it."""

    source: Id
    how_differs: ShortText


class RankedIdea(Contract):
    node_id: Id
    why: ShortText
    score: Score | None = None
    """The consolidator's own score, 0 to 1, beside the direction's self-rated one."""


class Duplicates(Contract):
    """Findings that say the same thing: keep one, the others point to it."""

    keep: Id
    drop: Annotated[list[Id], Field(min_length=1, max_length=10)]
    why: ShortText


class Consolidation(Contract):
    """What a consolidate task returns, besides its summary."""

    ranking: Annotated[list[RankedIdea], Field(max_length=30)] = []
    """Finished directions, best first. Ones left out are added after, by the engine's score."""
    duplicates: Annotated[list[Duplicates], Field(max_length=20)] = []
    key_findings: Annotated[list[Id], Field(max_length=12)] = []
    """The findings that matter most, best first."""


class Blocker(Contract):
    what_fails: ShortText
    because: Text
    cites: Annotated[list[Id], Field(max_length=10)] = []
    try_domains: Annotated[list[ShortText], Field(max_length=5)] = []


class ThreadProposal(Contract):
    title: ShortText
    question: Text
    why: Text
    expected_value: Literal["low", "med", "high"] = "med"
    domain: ShortText | None = None


class Rubric(Contract):
    """The model's ratings. The engine turns them, plus checks it does itself, into a score."""

    novelty: Score
    fit: Score
    feasibility: Score
    patentability: Score


class TaskResult(Contract):
    contract: Literal["TaskResult@1"] = "TaskResult@1"
    task_id: Id
    status: Literal["done", "blocked", "gave_up"]
    summary: Annotated[str, Field(min_length=1, max_length=1200)]
    findings: Annotated[list[Finding], Field(max_length=12)] = []
    blockers: Annotated[list[Blocker], Field(max_length=5)] = []
    proposals: Annotated[list[ThreadProposal], Field(max_length=3)] = []
    ratings: Annotated[dict[str, Score], Field(max_length=6)] | None = None
    """Each of the book's profile criteria, 0 to 1. Others are ignored."""
    reason: Text
    prior_art: Annotated[list[PriorArt], Field(max_length=5)] = []
    """For an idea: the closest sources read, and how it differs from each."""
    consolidation: Consolidation | None = None
    """Consolidate tasks only. Its proposals are the directions for the next cycle."""


class CallTool(Contract):
    action: Literal["call_tool"] = "call_tool"
    tool: Id
    args: dict[str, Any] = Field(default_factory=dict)


class Report(Contract):
    action: Literal["report"] = "report"
    result: TaskResult


class ToolCallSpec(Contract):
    tool: Id
    args: dict[str, Any] = Field(default_factory=dict)


class CallTools(Contract):
    """Several tool calls at once, for models that can make them. They run in parallel and each
    is checked and recorded on its own, exactly like a single call."""

    action: Literal["call_tools"] = "call_tools"
    calls: Annotated[list[ToolCallSpec], Field(min_length=1, max_length=10)]


class AskParent(Contract):
    action: Literal["ask_parent"] = "ask_parent"
    question: Text


Decision = Annotated[CallTool | CallTools | Report | AskParent, Field(discriminator="action")]
"""What the model may answer in one turn of the push driver. Exactly one action."""


class ToolResult(Contract):
    ok: bool
    content: str = ""
    source_ids: list[Id] = []
    """Ids of documents this call read. Only these may be cited by the node that called it."""
    listed_ids: list[Id] = []
    """Ids a search only listed (a title and a snippet). They may be named in a finding's
    search_results, not cited, until the node reads them."""
    error: str | None = None
    cost: Cost = Cost()


class Signal(Contract):
    """Something new outside the book: a tdoc, a meeting report, a patent publication."""

    contract: Literal["Signal@1"] = "Signal@1"
    signal_id: Id
    source: ShortText
    doc_id: Id
    title: ShortText
    published: Annotated[str, Field(pattern=r"^\d{4}-\d{2}-\d{2}")]
    text: str = ""
    terms: list[ShortText] = []


class Steer(Contract):
    """The person's direction for a book. Kept in the book, so every later task and the
    ranking follow it until the next steer replaces it."""

    contract: Literal["Steer@1"] = "Steer@1"
    focus: Annotated[list[ShortText], Field(max_length=8)] = []
    """Topics to favour: matching directions run first."""
    avoid: Annotated[list[ShortText], Field(max_length=8)] = []
    """Topics to stay away from: matching proposals are refused."""
    add_directions: Annotated[list[ThreadProposal], Field(max_length=5)] = []
    """New directions to open now, as threads under the root."""
    drop: Annotated[list[Id], Field(max_length=20)] = []
    """Nodes to prune, with what grew under them."""
    weights: Annotated[dict[str, Annotated[float, Field(ge=0.0, le=3.0)]], Field(max_length=6)] = (
        Field(default_factory=dict)
    )
    """How much each profile criterion counts in the score (1 = normal)."""
    note: Text | None = None
    """Anything else, in the person's words. Every task reads it."""


TriggerKind = Literal["user", "auto", "signal", "suggested", "schedule"]


class Trigger(Contract):
    """What started a cycle."""

    contract: Literal["Trigger@1"] = "Trigger@1"
    kind: TriggerKind
    note: Annotated[str, Field(max_length=300)] = ""
