"""The daily budget. Work reserves its cost before it starts and settles what it spent after.

A node that doesn't fit today's remainder is moved to `waiting` and goes first tomorrow.
"""

from research_engine.book import Book, BookState
from research_engine.config import EngineConfig
from research_engine.contracts.common import Cost, NodeState
from research_engine.contracts.events import BudgetRefused, BudgetReserved, BudgetSettled, NodeMoved


def _minus(a: Cost, b: Cost) -> Cost:
    return Cost(
        tokens=max(0, a.tokens - b.tokens),
        usd_micros=max(0, a.usd_micros - b.usd_micros),
        tool_calls=max(0, a.tool_calls - b.tool_calls),
    )


def fits(need: Cost, left: Cost) -> bool:
    return (
        need.tokens <= left.tokens
        and need.usd_micros <= left.usd_micros
        and need.tool_calls <= left.tool_calls
    )


def left_today(state: BookState, cfg: EngineConfig, day: str) -> Cost:
    """Today's cap, less what was spent today and what is reserved for running work."""
    spent = state.spent_by_day.get(day, Cost())
    return _minus(_minus(cfg.daily_cap, spent), state.reserved)


def reserve(book: Book, node_id: str, cfg: EngineConfig, run_id: str | None = None) -> bool:
    """Reserve the node's budget, or record why not and park the node. True when reserved."""
    need = cfg.node_budget.max_cost
    day = book.clock.now().date().isoformat()
    left = left_today(book.state, cfg, day)
    if fits(need, left):
        book.append(BudgetReserved(cost=need), node_id=node_id, run_id=run_id)
        return True
    book.append(BudgetRefused(needed=need, left=left), node_id=node_id, run_id=run_id)
    if book.state.nodes[node_id].state in (NodeState.queued, NodeState.running):
        book.append(
            NodeMoved(to=NodeState.waiting, reason="Not enough budget left today."),
            node_id=node_id,
            run_id=run_id,
        )
    return False


def settle(book: Book, node_id: str, run_id: str | None = None) -> None:
    """Release the node's reservation, recording what its task actually spent."""
    held = book.state.nodes[node_id].reserved
    if held == Cost():
        return
    spent = book.state.task_spent(node_id)
    book.append(BudgetSettled(reserved=held, spent=spent), node_id=node_id, run_id=run_id)


def over(spent: Cost, limit: Cost) -> bool:
    """True when spending has reached any part of a limit (a zero limit part means no limit)."""
    return any(
        lim and val >= lim
        for val, lim in (
            (spent.tokens, limit.tokens),
            (spent.usd_micros, limit.usd_micros),
            (spent.tool_calls, limit.tool_calls),
        )
    )
