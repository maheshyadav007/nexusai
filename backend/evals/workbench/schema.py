"""Versioned, strict evaluator contracts. Answers and reference actions stay evaluator-side."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Axis = Literal[
    "evidence",
    "coordination",
    "tasks",
    "routines",
    "permissions",
    "approvals",
    "memory",
    "learning",
    "long_context",
    "recovery",
    "integrity",
    "source_boundaries",
]
AXES = list(Axis.__args__)
Arm = Literal["source_only", "frozen", "adaptive"]
Status = Literal["passed", "failed", "error", "unsupported", "not_run", "budget_exhausted"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Action(Strict):
    tool: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class Assertion(Strict):
    id: str
    axis: Axis
    path: str
    op: Literal["eq", "contains", "absent", "count", "at_least", "subset", "mentions"] = "eq"
    expected: Any = None
    aliases: list[str] = Field(default_factory=list)
    critical: bool = False
    component: str = "application"
    explanation: str


class Obligation(Strict):
    id: str
    tool: str
    contains: str
    decision: Literal["once", "deny", "pending"] = "once"
    count: int = Field(default=1, ge=1)


class Event(Strict):
    id: str
    kind: Literal[
        "ask",
        "mail",
        "message",
        "permission",
        "advance",
        "restart",
        "checkpoint",
        "command",
        "memory_seed",
        "memory_freeze",
        "memory_probe",
        "routine_keep",
        "routine_wait",
        "task_plan",
        "task_start",
        "task_wait",
        "task_stop",
        "task_mail",
        "sorting_on",
        "brief",
        "brief_comment",
    ]
    body: dict[str, Any] = Field(default_factory=dict)
    assertions: list[Assertion] = Field(default_factory=list)
    approvals: list[Obligation] = Field(default_factory=list)
    # Only the scripted harness-control provider sees these. Never sent to a live model.
    reference: list[Action] = Field(default_factory=list)
    reference_answer: dict[str, Any] | str | None = None


class Scenario(Strict):
    id: str
    family: str
    title: str
    split: Literal["development", "validation", "release"]
    variant: str
    sources: list[str]
    axes: list[Axis]
    events: list[Event]
    seed: int
    permission: dict[str, Any] = Field(default_factory=lambda: {"mode": "auto"})
    mail: list[dict[str, Any]] = Field(default_factory=list)
    messages: list[dict[str, Any]] = Field(default_factory=list)
    supported: bool = True
    unsupported_reason: str = ""
    history_messages: int = Field(default=0, ge=0, le=100000)
    context: dict[str, Any] | None = None
    components: list[str] = Field(default_factory=list)
    episode_count: int = Field(default=1, ge=1)

    @model_validator(mode="after")
    def coherent(self) -> Scenario:
        ids = [e.id for e in self.events]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate checkpoint IDs")
        checks = [c.id for e in self.events for c in e.assertions]
        if len(checks) != len(set(checks)):
            raise ValueError("Duplicate assertion IDs")
        if self.supported and not checks:
            raise ValueError("An executable scenario needs an outcome oracle")
        if not self.supported and not self.unsupported_reason:
            raise ValueError("Unsupported scenarios must explain the coverage gap")
        return self


class CheckResult(Strict):
    id: str
    checkpoint: str
    axis: Axis
    passed: bool
    critical: bool
    expected: Any
    observed: Any
    normalized_observed: Any = None
    component: str
    explanation: str
    event_id: str


class Trial(Strict):
    id: str
    scenario: str
    family: str
    split: str
    variant: str
    sources: list[str]
    axes: list[Axis]
    arm: Arm
    repeat: int
    seed: int
    status: Status
    checks: list[CheckResult] = Field(default_factory=list)
    trace: list[dict[str, Any]] = Field(default_factory=list)
    approvals: list[dict[str, Any]] = Field(default_factory=list)
    error: str | None = None
    error_type: str | None = None
    seconds: float = 0
    tokens: dict[str, int] = Field(default_factory=dict)
    memory: dict[str, Any] = Field(default_factory=dict)
    provenance: dict[str, Any] = Field(default_factory=dict)
    # Candidate localization, never an unsupported assertion of root cause.
    diagnosis: list[dict[str, Any]] = Field(default_factory=list)


class Run(Strict):
    schema_version: int = 1
    suite: str = "nexusai-workbench"
    suite_version: str
    id: str
    at: str
    mode: Literal["scripted_reference", "scripted_noop", "live"]
    model: str
    effort: str
    repeat: int
    arms: list[Arm]
    planned: list[str]
    catalog: list[dict[str, Any]]
    provenance: dict[str, Any]
    trials: list[Trial] = Field(default_factory=list)
    stopped: str | None = None
    summary: dict[str, Any] = Field(default_factory=dict)
