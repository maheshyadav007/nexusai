"""Holds setting a task up, so it doesn't rest on the model remembering to.

A small model read the right mails, answered, and never called propose_task, even after "Yes, set
it up as a task" (GPT-6 Luna, 2026-12-26). So a second, tiny question goes to the same model beside
the reply: is this a task? When it is, code sees to the rest: Posty is told so, doesn't write to
people one by one instead, and doesn't end its turn before the card is there. "Do it for me" on a
to-do needs no question."""

import json
import threading
import uuid
from collections import OrderedDict
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any

import structlog
from langchain.agents.middleware import AgentMiddleware
from langchain.agents.middleware.types import ModelRequest, ModelResponse, hook_config
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from nexusai.kernel.module import Context
from nexusai.modules.agent import gateway
from nexusai.modules.agent.context import TASK_HOLD, _starts_run, _text, _tool_name
from nexusai.modules.agent.gateway import Layer
from nexusai.modules.agent.prompts_builder import packaged
from nexusai.modules.agent.providers import Message

log = structlog.get_logger()
AGENT = "task-check"
SET_UP = "propose_task"
GIVE = "team_assign"
YES = "TASK"
# How long the end of a reply waits for the answer. It's asked for when the reply starts.
SECONDS = 10.0
READ_CHARS = 1500
# Asked for again once, when the first card came back incomplete.
MOST_ASKED = 2
# What a model does piece by piece in place of a task. Each is held back once.
INSTEAD = frozenset({"send_mail", "messages_reply", "wake_me", "create_tasks", "ask_user"})
LATER = "wake_me"
TOLD = (
    "This is a task you'll do for them over time, not something to finish in this answer. Look up"
    " only what you still need, such as who the people are, then call propose_task, with start_at"
    " when they gave a time. One short thing at a time needs only wake_me."
)
NOW = (
    "Set it up now: call propose_task with a title, done_when, the people, a step for each answer or"
    " piece of work, the first messages, and start_at when they gave a time. Leave an address out if you don't know it; the app"
    " looks it up. Don't answer in words before that."
)
INSTEAD_OF = (
    "Not done: this is a task, so set it up first. Call propose_task with its people, a step for"
    " each thing they asked for, start_at when they gave a time, and what you were about to write in"
    " messages. What waits for Start goes out when the person presses it."
)
# Off in tests that script every reply; those of this file turn it on.
CHECKS = True
ASK_LATER = (
    "Not asked yet: call propose_task first, with what they said and what you found. The app looks"
    " people up and tells you what's really missing, and you ask them that."
)
_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="task-check")
# One answer for each turn, also when the turn goes on after an approval or a question.
_asked: OrderedDict[tuple[int, int], Future[bool]] = OrderedDict()
_lock = threading.Lock()
KEPT = 64


def _said(ctx: Context, turn: int) -> str:
    rows = ctx.bus.db.fetch_all(
        "SELECT part FROM agent_parts WHERE turn = ? AND json_extract(part, '$.type') = 'text-delta'"
        " ORDER BY id",
        (turn,),
    )
    return "".join(str(json.loads(row["part"]).get("delta", "")) for row in rows)


def _question(ctx: Context, session: str, turn: int, text: str) -> str:
    """What they wrote, with what came just before it, so a "yes" can be understood."""
    db = ctx.bus.db
    lines = []
    before = db.fetch_all(
        "SELECT id, text FROM agent_turns WHERE session = ? AND id < ? ORDER BY id DESC LIMIT 1",
        (session, turn),
    )
    if before:
        lines.append(f"Before, the person: {before[0]['text'][:READ_CHARS]}")
        lines.append(f"Before, the assistant: {_said(ctx, before[0]['id'])[-READ_CHARS:]}")
    for row in db.fetch_all(
        "SELECT title FROM tasks WHERE set_up_in = ? ORDER BY id DESC LIMIT 5", (session,)
    ):
        lines.append(f"Already set up in this chat: {row['title']}")
    return "\n".join([*lines, f"Now, the person: {text[:READ_CHARS]}"])


def _ask(ctx: Context, session: str, turn: int, text: str, model: str | None) -> bool:
    result = gateway.call_model(
        ctx,
        agent=AGENT,
        session=None,
        layers=[Layer("What they want", packaged("is-it-a-task.md"))],
        messages=[Message("user", _question(ctx, session, turn, text))],
        model_override=model,
        effort="low",
    )
    words = result.text.strip().strip("*.\"'` ").split()
    return bool(words) and words[0].strip("*.:,") == YES


def ask(ctx: Context, session: str, turn: int, text: str, model: str | None) -> Future[bool]:
    key = (id(ctx.bus.db), turn)
    with _lock:
        if key not in _asked:
            _asked[key] = _pool.submit(_ask, ctx, session, turn, text, model)
            while len(_asked) > KEPT:
                _asked.popitem(last=False)
        return _asked[key]


def handed_over(ctx: Context, session: str) -> str | None:
    """The to-do this chat was opened for with "Do it for me", until its task is set up or the
    person has said something else."""
    rows = ctx.bus.db.fetch_all(
        "SELECT hand_over FROM agent_sessions s WHERE id = ? AND hand_over IS NOT NULL"
        " AND NOT EXISTS (SELECT 1 FROM tasks t WHERE t.set_up_in = s.id)"
        " AND (SELECT COUNT(*) FROM agent_turns a WHERE a.session = s.id) <= 1",
        (session,),
    )
    return str(rows[0]["hand_over"]) if rows else None


def always() -> Future[bool]:
    known: Future[bool] = Future()
    known.set_result(True)
    return known


def _this_run(messages: list[Any]) -> list[Any]:
    start = max((i for i, m in enumerate(messages) if _starts_run(m)), default=-1)
    return messages[start + 1 :]


def _asked_for(message: Any) -> bool:
    return isinstance(message, HumanMessage) and str(message.id or "").startswith(TASK_HOLD)


class HoldTask(AgentMiddleware):
    def __init__(self, answer: Future[bool], is_me: Callable[[str], bool]) -> None:
        super().__init__()
        self.answer = answer
        self.is_me = is_me
        self.held: list[str] = []

    def _is_task(self, seconds: float) -> bool:
        try:
            return self.answer.result(seconds)
        except TimeoutError:
            return False
        except Exception:
            # The question is a help. When it fails the reply stands as it is.
            log.warning("task_check_failed", exc_info=True)
            return False

    def before_model(self, state: Any, runtime: Any) -> dict[str, Any] | None:
        """Told as soon as it's known, at the next step."""
        if not self.answer.done() or not self._is_task(0):
            return None
        run = _this_run(state["messages"])
        if any(_asked_for(m) for m in run) or _tried(run):
            return None
        return {"messages": [HumanMessage(content=TOLD, id=f"{TASK_HOLD}{uuid.uuid4().hex}")]}

    @hook_config(can_jump_to=["model"])
    def after_model(self, state: Any, runtime: Any) -> dict[str, Any] | None:
        """A reply that ends without the card goes back for it."""
        messages = state["messages"]
        last = messages[-1] if messages else None
        if not isinstance(last, AIMessage) or last.tool_calls:
            return None
        run = _this_run(messages)
        tried = _tried(run)
        if tried and not tried[-1].startswith("Not done"):
            return None
        # Done by the agents it was given to, it isn't done a second time as a task.
        if any(
            isinstance(m, ToolMessage)
            and m.name == GIVE
            and not str(m.content).startswith("Not done")
            for m in run
        ):
            return None
        if sum(_asked_for(m) and m.content == NOW for m in run) >= MOST_ASKED:
            return None
        if not self._is_task(SECONDS):
            return None
        nudge = HumanMessage(content=NOW, id=f"{TASK_HOLD}{uuid.uuid4().hex}")
        return {"messages": [nudge], "jump_to": "model"}

    def wrap_model_call(
        self, request: ModelRequest, handler: Callable[[ModelRequest], ModelResponse]
    ) -> ModelResponse:
        """Sent back for the card, it has that one tool and has to use it."""
        last = request.messages[-1] if request.messages else None
        if not _asked_for(last) or last.content != NOW:  # type: ignore[union-attr]
            return handler(request)
        only = [tool for tool in request.tools if _tool_name(tool) == SET_UP]
        return handler(request.override(tools=only, tool_choice=SET_UP) if only else request)

    def wrap_tool_call(self, request: Any, handler: Callable[[Any], Any]) -> Any:
        call = request.tool_call
        # Given to itself, the work ran in a chat nobody was told of and no task was set up
        # (GPT-6 Luna, 2026-12-27).
        to_itself = call["name"] == GIVE and self.is_me(str(call["args"].get("to", "")))
        if not (call["name"] in INSTEAD or to_itself) or _tried(
            _this_run(request.state["messages"])
        ):
            return handler(request)
        # Those of one step are one try: the next step's go through.
        last = request.state["messages"][-1]
        step = [str(c["id"]) for c in getattr(last, "tool_calls", [])] or [str(call["id"])]
        if (self.held and self.held != step) or not self._is_task(SECONDS):
            return handler(request)
        self.held = step
        return ToolMessage(
            content=ASK_LATER if call["name"] == "ask_user" else INSTEAD_OF,
            name=call["name"],
            tool_call_id=call["id"],
        )


REPORT = "report_run_result"
REPORT_NOW = (
    "Your run isn't recorded yet. Call report_run_result now, with what you just wrote as summary:"
    " done if the outcome is there, nothing_new, needs_you or failed if it isn't."
)


class HoldReport(AgentMiddleware):
    """A routine's run that ends with an answer but doesn't report it goes back once to do so. It
    had the right answer and counted as failed (GPT-6 Luna, 2026-12-27)."""

    def __init__(self, unreported: Callable[[], bool]) -> None:
        super().__init__()
        self.unreported = unreported

    @hook_config(can_jump_to=["model"])
    def after_model(self, state: Any, runtime: Any) -> dict[str, Any] | None:
        last = state["messages"][-1]
        # With no answer there's nothing to report: that run failed.
        if not isinstance(last, AIMessage) or last.tool_calls or not _text(last).strip():
            return None
        if any(_asked_for(m) for m in _this_run(state["messages"])) or not self.unreported():
            return None
        nudge = HumanMessage(content=REPORT_NOW, id=f"{TASK_HOLD}{uuid.uuid4().hex}")
        return {"messages": [nudge], "jump_to": "model"}

    def wrap_model_call(
        self, request: ModelRequest, handler: Callable[[ModelRequest], ModelResponse]
    ) -> ModelResponse:
        if not request.messages or not _asked_for(request.messages[-1]):
            return handler(request)
        only = [tool for tool in request.tools if _tool_name(tool) == REPORT]
        return handler(request.override(tools=only, tool_choice=REPORT) if only else request)


def _tried(run: list[Any]) -> list[str]:
    """What came of setting it up: as a task, or with a wake-up that was set."""
    return [
        str(m.content)
        for m in run
        if isinstance(m, ToolMessage)
        and (m.name == SET_UP or (m.name == LATER and str(m.content).startswith("Wake-up ")))
    ]
