"""Golden prompts, the prompt lint, and the book slice each node is shown.

Set UPDATE_GOLDEN=1 to rewrite tests/golden/ after a deliberate change, then read the diff.
"""

import os
from pathlib import Path

import pytest

from helpers import assign, fetched, move, new_book, propose
from research_engine.config import EngineConfig
from research_engine.context import build_assignment, build_slice
from research_engine.contracts import (
    Blocker,
    BlockerAdded,
    Finding,
    FindingAdded,
    NodeState,
    Signal,
    SignalReceived,
    SkillRef,
    ToolSpec,
)
from research_engine.parse import parse
from research_engine.policy import WordOverlap
from research_engine.prompts import approx_tokens, lint, render, with_prompt

GOLDEN = Path(__file__).parent / "golden"
S = NodeState
SIM = WordOverlap()
TOOLS = [
    ToolSpec(
        name="doc_search",
        role="doc_search",
        description="Search 3GPP contributions.",
        input_schema={
            "type": "object",
            "properties": {"query": {"type": "string"}, "wg": {"type": "string"}},
            "required": ["query"],
        },
    ),
    ToolSpec(
        name="doc_read",
        role="doc_read",
        description="Read one contribution by id.",
        input_schema={"properties": {"id": {"type": "string"}}, "required": ["id"]},
    ),
]
SKILLS = [SkillRef(name="3gpp-reading", text="FFS means for further study: an open problem.")]


def scene():  # type: ignore[no-untyped-def]
    """A small, fixed book: root planned, two threads (one blocked), a probe, findings, a signal."""
    book = new_book()
    move(book, "redcap", S.running, S.reported, S.merged)
    propose(book, "t1", "redcap", title="Wake-up signal sequence design")
    propose(book, "t2", "redcap", title="Reuse NTN timing tricks")
    move(book, "t1", S.queued, S.running)
    assign(book, "t1", "task-a")
    fetched(book, "t1", "task-a", "R1-2408001", "R1-2409002")
    book.append(
        FindingAdded(
            finding_id="f1",
            finding=Finding(
                claim="No proposal uses cyclic shifts for LP-WUS sub-grouping.",
                cites=["R1-2408001", "R1-2409002"],
                confidence="med",
                kind="gap",
            ),
        ),
        node_id="t1",
    )
    move(book, "t1", S.reported, S.merged)
    move(book, "t2", S.queued, S.running)
    book.append(
        BlockerAdded(
            blocker_id="b1",
            blocker=Blocker(
                what_fails="NTN timing reuse",
                because="It needs satellite ephemeris; there is none on the ground.",
                try_domains=["radar"],
            ),
        ),
        node_id="t2",
    )
    move(book, "t2", S.blocked)
    propose(book, "p1", "t1", "probe", title="Cyclic-shift sub-group id")
    move(book, "p1", S.queued, S.running, S.reported, S.merged, S.stale)
    book.append(
        SignalReceived(
            signal=Signal(
                signal_id="s1",
                source="tdoc",
                doc_id="R1-2411003",
                title="LP-WUS sub-grouping",
                published="2026-12-02",
            ),
            matched=["p1"],
        )
    )
    return book


@pytest.mark.parametrize("node", ["redcap", "t1", "p1"])
def test_golden_prompts(node: str) -> None:
    book = scene()
    a = build_assignment(book.state, node, f"task-{node}", EngineConfig(), SIM, TOOLS, SKILLS)
    text = render(a)
    path = GOLDEN / f"{a.kind}.txt"
    if os.environ.get("UPDATE_GOLDEN"):
        GOLDEN.mkdir(exist_ok=True)
        path.write_text(text, encoding="utf-8")
    assert path.exists(), "run with UPDATE_GOLDEN=1 once"
    assert text == path.read_text(encoding="utf-8")


@pytest.mark.parametrize("node", ["redcap", "t1", "t2", "p1"])
def test_every_rendered_prompt_passes_the_lint(node: str) -> None:
    book = scene()
    a = build_assignment(book.state, node, "task-x", EngineConfig(), SIM, TOOLS, SKILLS)
    assert lint(render(a), a) == []


def test_lint_catches_what_it_should() -> None:
    book = scene()
    a = build_assignment(book.state, "t1", "task-x", EngineConfig(), SIM, TOOLS)
    good = render(a)
    assert "missing section '## Goal'" in lint(good.replace("## Goal", "## Aim"), a)
    assert "unfilled placeholder '{root_goal}'" in lint(good + "{root_goal}", a)
    assert "an empty section" in lint(good.replace("## Budget\n", "## Budget\n## Empty\n"), a)
    assert "tool doc_read is not listed" in lint(good.replace("- doc_read(", "- other("), a)
    assert "instruction 2 is missing" in lint(good.replace("2. ", "2) "), a)
    assert any("over the cap" in p for p in lint(good, a, token_cap=200))
    assert "the reply format doesn't name this task id" in lint(
        good.replace('"task_id": "task-x"', '"task_id": "?"'), a
    )


def test_the_example_in_the_prompt_parses() -> None:
    """The reply format we show must itself be a valid reply, or a weak model copies an error."""
    book = scene()
    a = build_assignment(book.state, "t1", "task-x", EngineConfig(), SIM, TOOLS)
    text = render(a)
    lines = text.split("## Reply format\n", 1)[1].splitlines()
    call, report = lines[1], lines[3]
    assert parse(call, TOOLS, "task-x").ok
    assert parse(report.replace("<source id>", "R1-1"), TOOLS, "task-x").ok


def test_trimming_drops_the_slice_never_the_instructions() -> None:
    book = scene()
    for i in range(30):
        book.append(
            FindingAdded(
                finding_id=f"g{i}",
                finding=Finding(
                    claim="A long claim about paging " * 20, cites=["f1"], confidence="low"
                ),
            ),
            node_id="redcap",
        )
    a = build_assignment(book.state, "t1", "task-x", EngineConfig(), SIM, TOOLS)
    full, cut = render(a, token_cap=100_000), render(a, token_cap=900)
    assert approx_tokens(cut) < approx_tokens(full)
    assert approx_tokens(cut) <= 900 or "[g" not in cut
    for ins in a.instructions:
        assert ins in cut
    assert "## Reply format" in cut


def test_with_prompt_carries_text_and_hash_the_book_accepts() -> None:
    import hashlib

    from research_engine.contracts import TaskAssigned

    book = scene()
    a = build_assignment(book.state, "t1", "task-x", EngineConfig(), SIM, TOOLS)
    a, h = with_prompt(a)
    assert a.prompt and h == hashlib.sha256(a.prompt.encode()).hexdigest()
    book.append(TaskAssigned(assignment=a, prompt_hash=h), node_id="t1")


# ---- the slice ----------------------------------------------------------------------------


def test_a_node_sees_its_siblings_by_title_only() -> None:
    book = scene()
    c = build_slice(book.state, "t1", SIM)
    assert c.sibling_titles == ["Reuse NTN timing tricks"]
    rendered = render(build_assignment(book.state, "t1", "task-x", EngineConfig(), SIM, TOOLS))
    assert "Question for t2?" not in rendered


def test_findings_come_with_their_ids_and_cites() -> None:
    c = build_slice(scene().state, "p1", SIM)
    assert c.top_findings[0].id == "f1"
    assert c.top_findings[0].cites == ["R1-2408001", "R1-2409002"]


def test_blocked_and_failed_work_shows_as_already_tried_and_open_blockers() -> None:
    c = build_slice(scene().state, "p1", SIM)
    assert c.already_tried[0].startswith("Reuse NTN timing tricks (blocked")
    assert c.open_blockers == [
        "NTN timing reuse: It needs satellite ephemeris; there is none on the ground."
    ]


def test_only_a_stale_node_is_told_what_is_new() -> None:
    st = scene().state
    assert build_slice(st, "p1", SIM).signals_since_last_run == [
        "R1-2411003: LP-WUS sub-grouping (2026-12-02)"
    ]
    assert build_slice(st, "t1", SIM).signals_since_last_run == []


def test_task_kind_follows_the_node() -> None:
    st = scene().state
    kinds = {
        n: build_assignment(st, n, "t", EngineConfig(), SIM, TOOLS).kind
        for n in ("redcap", "t1", "p1")
    }
    assert kinds == {"redcap": "plan", "t1": "explore", "p1": "probe"}
