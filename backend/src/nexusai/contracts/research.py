"""Research: books of research threads, run by the research engine (the research-engine package)."""

from typing import Literal

from pydantic import BaseModel, Field

ToolRole = Literal["doc_search", "doc_read", "outcomes", "prior_art"]


class ResearchTool(BaseModel):
    """One of the person's connector tools, given a role the research engine understands."""

    tool: str = Field(description="The connector tool's id, as the agents know it (mcp_…).")
    role: ToolRole
    source_pattern: str | None = Field(
        default=None,
        description="A regular expression for the document ids in this tool's answer. A read "
        "tool's id argument counts too. Only ids a node fetched can be cited.",
    )


class ResearchSettings(BaseModel):
    tools: list[ResearchTool] = []
    builtin_tools: list[Literal["arxiv", "web"]] = ["arxiv", "web"]
    """Tools research has without any connector: arXiv papers and web search."""
    model: str | None = Field(default=None, description="A model for research, else Settings'.")
    runner: Literal["sessions", "model"] = Field(
        default="sessions",
        description="sessions: each task is a chat session of the research agent (the kit);"
        " model: the engine calls the model itself.",
    )
    max_parallel: int = Field(default=1, ge=1, le=16)
    cycle_tasks: int | None = Field(
        default=25,
        ge=1,
        le=1000,
        description="A cycle stops exploring after this many tasks, then consolidates. None: no"
        " limit.",
    )
    cycle_hours: float | None = Field(
        default=None, gt=0, le=720, description="A cycle stops exploring after this many hours."
    )
    cycle_tokens: int | None = Field(
        default=None, ge=1, description="A cycle stops exploring after spending this many tokens."
    )
    max_parallel_tools: int = Field(default=1, ge=1, le=10)
    daily_tokens: int = Field(
        default=2_000_000, ge=1, description="Model tokens per book, per day."
    )


class GetResearchSettings(BaseModel):
    pass


class StartResearch(BaseModel):
    root_id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,62}$")
    title: str = Field(min_length=1, max_length=300)
    goal: str = Field(min_length=1, max_length=4000)
    watch_terms: list[str] = []
    profile: str = Field(
        default="3gpp-patents", description="3gpp-patents, ml-research or general."
    )


class RunResearch(BaseModel):
    root_id: str
    reason: str = "run now"


class ContinueResearch(BaseModel):
    """Start the book's next cycle, maybe in a new direction."""

    root_id: str
    note: str | None = Field(default=None, max_length=4000, description="Direction, in words.")
    focus: list[str] = Field(default=[], max_length=8)
    avoid: list[str] = Field(default=[], max_length=8)


class PauseResearch(BaseModel):
    """Start no new research tasks in a book until it is resumed; running ones finish."""

    root_id: str
    reason: str = Field(default="Paused by the person.", max_length=300)


class ResumeResearch(BaseModel):
    root_id: str


class WrapUpResearch(BaseModel):
    """End this cycle's exploring: running tasks finish, then the findings are consolidated."""

    root_id: str
    reason: str = Field(default="asked by the person", max_length=300)


class SignalResearch(BaseModel):
    """A new document. Every book's matching nodes go stale and run again."""

    doc_id: str
    title: str
    text: str = ""
    terms: list[str] = []
    source: str = "tdoc"


class ListResearch(BaseModel):
    pass


class GetResearchStory(BaseModel):
    root_id: str


class ResearchBook(BaseModel):
    id: str
    title: str
    goal: str
    nodes: int
    ideas: int
    running: list[str]
    """Nodes running now."""
    spent_today: str
    last_run: str | None
    note: str | None = None
    """Why work is waiting, when it is: the model failing, or no budget left today."""


class ResearchBooks(BaseModel):
    books: list[ResearchBook]
    viewer: str | None = None
    """Where the research viewer (shelf, canvas, book) is open on this computer."""


class ResearchStory(BaseModel):
    """The book told as a story: verdict, ideas, findings and blockers (the viewer's Story)."""

    root_id: str
    story: dict[str, object]


class ResearchChanged(BaseModel):
    root_id: str
    what: str
