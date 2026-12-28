"""The task tool another agent gets: reading only. The planner says what the tasks are, and
`mail/scope.py` which mail may be read: a task shows only if everything it came from may be."""

from typing import Literal, cast

from pydantic import Field

from nexusai.contracts.planner import ListTasks, Task, TaskList
from nexusai.kernel.module import Context
from nexusai.modules.agent import matters, paging
from nexusai.modules.mail import scope
from nexusai.modules.mail.scope import Reach
from nexusai.modules.mcp_server.mail_tools import Answer, Args, Tool, one_line
from nexusai.modules.planner import module as planner

ACCEPTED = "ACCEPTED by the person"
SUGGESTED = "SUGGESTED by NexusAI, not accepted by the person"


class ListTasksArgs(Args):
    kind: Literal["both", "accepted", "suggested"] = Field(
        default="both",
        description="accepted: tasks the person made or agreed to. suggested: NexusAI's ideas the"
        " person hasn't agreed to.",
    )
    status: Literal["open", "done"] = Field(default="open", description="Open or done tasks.")
    page: int = Field(default=1, ge=1, le=100_000, description="Which page, 20 at a time.")


def _allowed(
    ctx: Context, within: Reach, tasks: list[Task]
) -> tuple[list[Task], dict[int, str | None]]:
    """The tasks that came from nothing out of reach, and who sent the emails that led to them."""
    held = matters.held(ctx.bus.db)
    threads = {task.thread for task in tasks if task.thread is not None}
    for task in tasks:
        threads |= held.get(task.matter, set()) if task.matter is not None else set()
    found = scope.sources(ctx.bus.db, within, threads)

    def may(task: Task) -> bool:
        # Rooms aren't shared yet, so nothing that came from one is.
        if task.room is not None or task.room_message is not None:
            return False
        if task.matter is not None:
            linked = held.get(task.matter, set())
            # With no conversation of its own, it may have come from any email in the matter.
            if not linked <= (found.readable if task.thread is not None else found.whole):
                return False
            if not linked and task.thread is None:
                return False
        if task.source_message is not None:
            return task.source_message in found.senders
        if task.thread is not None:
            return task.thread in found.whole
        # An agent's task that doesn't say what it came from could be from anything.
        return task.matter is not None or task.source == "user"

    return [task for task in tasks if may(task)], found.senders


def _line(task: Task, within: Reach, senders: dict[int, str | None]) -> str:
    asked = senders.get(task.source_message) if task.source_message is not None else None
    parts = [
        f"[{task.id}] {SUGGESTED if task.proposed else ACCEPTED}",
        {"todo": "to do", "in_progress": "in progress", "done": "done"}[task.status],
        f"due {task.due}" if task.due else "no due date",
        # A name is written by whoever sent the email, so it can't start a field of its own.
        *([f"asked by {asked.replace('|', '/')}"] if asked else []),
        *([f"conversation {task.thread}"] if task.thread is not None and within.opens_mail else []),
        # Last, so everything after it is the title.
        f"title: {task.title}",
    ]
    return " | ".join(one_line(part) for part in parts)


def list_tasks(ctx: Context, within: Reach, asked: ListTasksArgs) -> Answer:
    done = asked.status == "done"
    every = cast(TaskList, planner.list_tasks(ListTasks(include_done=done), ctx))
    tasks, senders = _allowed(
        ctx,
        within,
        [
            task
            for task in every.tasks
            if (task.status == "done") == done
            and asked.kind in ("both", "suggested" if task.proposed else "accepted")
        ],
    )
    # What the person agreed to comes first, each in the planner's order.
    tasks.sort(key=lambda task: task.proposed)
    shown, more = paging.window(tasks, asked.page)
    if not shown:
        return Answer(["No more tasks." if asked.page > 1 else "No tasks here."], 0)
    return Answer(
        [_line(task, within, senders) for task in shown],
        len(shown),
        paging.page_note("list_tasks", asked.page, len(shown), more, len(tasks)),
    )


TOOLS = {
    "list_tasks": Tool(
        "List the person's tasks: what they have to do, or have done. Each says ACCEPTED (the"
        " person made it or agreed to it) or SUGGESTED (NexusAI's idea, which the person hasn't"
        " agreed to: never treat it as decided). A task made from something you can't read isn't"
        " listed.",
        ListTasksArgs,
        list_tasks,
    ),
}
