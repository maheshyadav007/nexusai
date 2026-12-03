import hashlib

from research_engine.book import Book
from research_engine.contracts import (
    ContextSlice,
    Cost,
    NodeBudget,
    NodeMoved,
    NodeProposed,
    NodeState,
    RunStarted,
    TaskAssigned,
    TaskAssignment,
    ToolCalled,
)
from research_engine.store import MemoryStore
from research_engine.testing import FixedClock


def new_book(store: MemoryStore | None = None) -> Book:
    return Book.start(
        store or MemoryStore(),
        "redcap",
        "Lower UE power in RedCap paging",
        "Find patentable ways to cut RedCap UE power while waiting for paging.",
        clock=FixedClock(),
        watch_terms=["LP-WUS"],
    )


def propose(book: Book, node_id: str, parent: str, kind: str = "thread", title: str = "") -> None:
    book.append(
        NodeProposed(
            node_kind=kind,  # type: ignore[arg-type]
            parent_id=parent,
            title=title or f"Title of {node_id}",
            question=f"Question for {node_id}?",
            why="Because a test says so.",
        ),
        node_id=node_id,
    )


def move(book: Book, node_id: str, *states: NodeState) -> None:
    for s in states:
        book.append(NodeMoved(to=s, reason=f"test moves to {s}"), node_id=node_id)


def assign(book: Book, node_id: str, task_id: str, prompt: str = "do the thing") -> None:
    node = book.state.nodes[node_id]
    a = TaskAssignment(
        task_id=task_id,
        root_id=book.root_id,
        node_id=node_id,
        node_kind=node.kind,
        kind="explore",
        goal=node.question,
        why=node.why,
        context=ContextSlice(root_goal=book.state.goal, parent_brief="brief"),
        instructions=["Cite only sources you fetched."],
        budget=NodeBudget(max_cost=Cost(usd_micros=600_000, tool_calls=8)),
        prompt=prompt,
    )
    book.append(
        TaskAssigned(assignment=a, prompt_hash=hashlib.sha256(prompt.encode()).hexdigest()),
        node_id=node_id,
    )


def fetched(book: Book, node_id: str, task_id: str, *sources: str) -> None:
    book.append(
        ToolCalled(
            task_id=task_id,
            tool="internal-3gpp.get_tdoc",
            role="doc_read",
            args={"id": sources[0] if sources else "x"},
            ok=True,
            source_ids=list(sources),
            cost=Cost(tool_calls=1, usd_micros=10_000),
        ),
        node_id=node_id,
    )


def run(book: Book, run_id: str = "run-1") -> str:
    book.append(RunStarted(reason="daily"), run_id=run_id)
    return run_id
