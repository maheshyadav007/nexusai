"""Task profiles: what a session is told to be and do, per kind of task.

A harness may have one agent with one fixed system prompt. So the role and instructions travel
in the task itself: every session's first message starts with its task profile, then the task.
The research profile (`profiles.py`) says what the book looks for; the task profile says what
this one step does.

- `plan`: the kickoff. Splits the problem into directions; researches nothing itself.
- `explore`: researches one direction and reports findings, prior art and next directions.
- `probe`: answers one narrow question.
- `consolidate`: runs once at the end of a cycle, after every direction of the cycle is done.
  It ranks the ideas, names duplicate findings and proposes the next cycle's directions.
"""

from dataclasses import dataclass

from research_engine.contracts.messages import TaskKind


@dataclass(frozen=True)
class TaskProfile:
    kind: TaskKind
    role: str
    """One line. `{aim}` and `{domain}` are filled from the book's research profile."""
    instructions: tuple[str, ...]
    common: bool = True
    """Also give the instructions every research task gets (`COMMON_INSTRUCTIONS`)."""
    steps: tuple[str, ...] = ("Read what the book knows", "Do the task", "Submit")
    """The checklist a session starts from. It may split or add steps; the last is Submit."""
    label: str = ""
    """How a session for this task is named: "<label> · <direction title>"."""


COMMON_INSTRUCTIONS: tuple[str, ...] = (
    "Cite only source ids returned by your own tool calls in this task, "
    "or finding ids listed above.",
    'If the question can\'t be answered, report status "blocked" with a blocker that says what '
    "fails, why, and up to 3 other fields to try.",
    "Propose at most 3 new threads, and only ones clearly different from those listed.",
    "Keep the summary under 120 words.",
)

TASK_PROFILES: dict[TaskKind, TaskProfile] = {
    "plan": TaskProfile(
        "plan",
        "You plan research directions for a search for {aim} in {domain}.",
        ("Propose 1 to 3 research directions as proposals. Don't research them yourself.",),
        steps=(
            "Read what the book knows",
            "Split the problem into 1 to 3 distinct directions",
            "Submit the directions",
        ),
        label="Plan",
    ),
    "explore": TaskProfile(
        "explore",
        "You research one direction in a search for {aim} in {domain}.",
        (
            "Research this direction and report findings with their sources.",
            "Papers first, for methods and results; then the web where it helps, for code, "
            "benchmarks, products and the newest work.",
            "If only an experiment could settle the question, don't report it blocked: report "
            "what the sources show, and in the summary say what to test and how.",
            "Read a source before you cite it; what you only saw in a search listing goes in "
            "search_results.",
            "For an idea, name in prior_art the closest sources you read and how it differs.",
        ),
        steps=(
            "Read what the book knows",
            "Search for sources on this direction",
            "Read the most relevant sources",
            "Find the closest prior art and how this differs",
            "Submit findings, the idea and next directions",
        ),
        label="Explore",
    ),
    "probe": TaskProfile(
        "probe",
        "You answer one narrow question in a search for {aim} in {domain}.",
        (
            "Answer only this narrow question. Report findings with their sources.",
            "If only an experiment could settle it, report what the sources show and say what "
            "to test and how; that is not a blocker.",
            "Read a source before you cite it; what you only saw in a search listing goes in "
            "search_results.",
        ),
        steps=(
            "Read what the book knows",
            "Find the source that answers the question",
            "Submit the answer with its source",
        ),
        label="Probe",
    ),
    "rank": TaskProfile(
        "rank",
        "You compare two candidate ideas from a search for {aim} in {domain}.",
        ("Compare the two ideas and report which is stronger, with ratings.",),
        label="Rank",
    ),
    "draft": TaskProfile(
        "draft",
        "You draft a document from research findings in {domain}.",
        ("Write the draft from the findings listed; cite every claim.",),
        label="Draft",
    ),
    "consolidate": TaskProfile(
        "consolidate",
        "You close one cycle of a search for {aim} in {domain}: you rank what was found and "
        "choose the next directions.",
        (
            "Judge only what the book holds. Don't search for new material.",
            "Rank the finished directions in consolidation.ranking, best first, each with a "
            "one-line reason and your own score from 0 to 1: the criteria in the reply format, "
            "the evidence, and the closest prior art. Don't copy their own scores.",
            "Name findings that say the same thing in consolidation.duplicates; keep the "
            "best-supported one.",
            "List up to 12 key findings in consolidation.key_findings, best first.",
            "Propose up to 3 directions for the next cycle: gaps the ranking showed, not repeats "
            "of anything listed.",
            "Keep the summary under 120 words: what this cycle found and what comes next.",
        ),
        common=False,
        steps=(
            "Read the finished directions and findings",
            "Rank the directions",
            "Name duplicate findings",
            "Choose the next directions",
            "Submit the checkpoint",
        ),
        label="Checkpoint",
    ),
}


def instructions(kind: TaskKind) -> list[str]:
    p = TASK_PROFILES[kind]
    return [*p.instructions, *(COMMON_INSTRUCTIONS if p.common else ())]
