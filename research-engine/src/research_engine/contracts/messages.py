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


TaskKind = Literal["plan", "explore", "probe", "rank", "draft"]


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


class Finding(Contract):
    claim: Text
    cites: Annotated[list[Id], Field(min_length=1, max_length=10)]
    confidence: Confidence
    kind: Literal["fact", "gap", "idea"] = "fact"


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
    """Ids of documents this call fetched. Only these may be cited by the node that called it."""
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
