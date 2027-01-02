"""One rule for work a run must not end without: what the person wants set up, something new they
told, or a routine's result. Said in the prompt alone it rests on the model remembering, and a small
one answered in words, set nothing up and saved nothing (GPT-6 Luna, 2026-12-26 and 27).

What the person wants is one tiny question to the same model beside the reply: what they ask for,
which kind of work that is, and what they told besides. Asked only whether there was news, it called
the details of a request news (2026-12-27), so the two are written apart. Code sees to the rest. The model is told as soon as it's
known, doesn't do the work piece by piece instead, and is sent back when it ends without it. "Do it
for me" on a to-do needs no question."""

import json
import re
import threading
import uuid
from collections import OrderedDict
from collections.abc import Callable, Mapping
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any

import structlog
from langchain.agents.middleware import AgentMiddleware
from langchain.agents.middleware.types import ModelRequest, ModelResponse, hook_config
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from nexusai.kernel import textmatch
from nexusai.kernel.module import Context
from nexusai.modules.agent import gateway
from nexusai.modules.agent.context import FINISH, _starts_run, _text, _tool_name
from nexusai.modules.agent.gateway import Layer
from nexusai.modules.agent.prompts_builder import packaged
from nexusai.modules.agent.providers import Message

log = structlog.get_logger()
AGENT = "request-check"
SET_UP = "propose_task"
GIVE = "team_assign"
LATER = "wake_me"
REMIND = "create_reminders"
REMEMBER = "write_memory"
REPORT = "report_run_result"
KINDS = frozenset({"TASK", "ROUTINE", "LATER", "NOW", "MINE", "CHAT"})
LINE = re.compile(r"^\W*(ASKS|KIND|TELLS)\W*:\s*(.*)$", re.M)
# How long the end of a reply waits for the answer. It's asked for when the reply starts.
SECONDS = 10.0
READ_CHARS = 1500
# Off in tests that script every reply; test_finish.py turns it on.
CHECKS = True


# What the person wants


@dataclass(frozen=True)
class Wants:
    kind: str = "NOW"
    # They told something that will matter another day.
    news: bool = False


_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix=AGENT)
# One answer for each turn, also when the turn goes on after an approval or a question.
_asked: OrderedDict[tuple[int, int], Future[Wants]] = OrderedDict()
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


def _ask(ctx: Context, session: str, turn: int, text: str, model: str | None) -> Wants:
    result = gateway.call_model(
        ctx,
        agent=AGENT,
        session=None,
        layers=[Layer("What they want", packaged("what-they-want.md"))],
        messages=[Message("user", _question(ctx, session, turn, text))],
        model_override=model,
        effort="low",
    )
    return read(result.text)


def read(answer: str) -> Wants:
    """The three lines it writes. Anything else is no answer, and the reply stands as it is."""
    lines = {name: said.strip(" *\"'`") for name, said in LINE.findall(answer)}
    asks, tells = (
        "" if lines.get(name, "").strip(".").upper() == "NONE" else lines.get(name, "")
        for name in ("ASKS", "TELLS")
    )
    kind = lines.get("KIND", "").strip(".,:")
    if kind not in KINDS or ("ASKS" in lines and not asks and tells):
        # They only told something, so there's nothing to set up.
        kind = "NOW" if kind not in KINDS else "CHAT"
    # What they ask for, said again, is nothing new.
    again = textmatch.same(asks, tells) or textmatch.words(tells) <= textmatch.words(asks)
    return Wants(kind, bool(tells) and not again)


def ask(ctx: Context, session: str, turn: int, text: str, model: str | None) -> Future[Wants]:
    key = (id(ctx.bus.db), turn)
    with _lock:
        if key not in _asked:
            _asked[key] = _pool.submit(_ask, ctx, session, turn, text, model)
            while len(_asked) > KEPT:
                _asked.popitem(last=False)
        return _asked[key]


def asked_to_send(ctx: Context, session: str, turn: int, text: str) -> bool:
    """Whether what the person wrote asks for a message to go. No answer counts as no."""
    if not CHECKS:
        return True
    try:
        result = gateway.call_model(
            ctx,
            agent=AGENT,
            session=None,
            layers=[Layer("Asked to send", packaged("asked-to-send.md"))],
            messages=[Message("user", _question(ctx, session, turn, text))],
            effort="low",
        )
    except Exception:
        log.warning("send_check_failed", exc_info=True)
        return False
    return result.text.strip(" *\"'`\n").upper().startswith("YES")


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


def known(wants: Wants) -> Future[Wants]:
    answer: Future[Wants] = Future()
    answer.set_result(wants)
    return answer


# What a run must not end without


@dataclass(frozen=True)
class Owed:
    # The tool that settles it, and what the model is told when it ends without it.
    tool: str
    ask: str
    # Whether it's owed, waiting that long at most to know.
    wanted: Callable[[float], bool]
    # Other tools that settle it as well.
    or_by: frozenset[str] = frozenset()
    # What it may use in its place when it's sent back.
    or_with: str = ""
    # Said once it's known, before the run ends without it.
    early: str = ""
    # What a model does piece by piece in its place, each held back once with what it's told.
    instead: Mapping[str, str] = field(default_factory=dict)
    most: int = 1
    # It comes after the answer: only once there is one, and the run ends with it.
    after: bool = False

    def settled(self, run: list[Any]) -> bool:
        return any(
            isinstance(m, ToolMessage)
            and m.name in {self.tool, *self.or_by}
            and m.status != "error"
            and not str(m.content).startswith(("Not done", "Not run"))
            for m in run
        )


# The app's words go into the chat where the person's do, so each says whose they are.
FROM_APP = "(A note from the app, not from the person: never save or quote it.) "
NO_WORDS = "Don't answer in words before that."
TASK_INSTEAD = (
    "Not done: this is a task, so set it up first. Call propose_task with its people, a step for"
    " each thing they asked for, start_at when they gave a time, and what you were about to write in"
    " messages. What waits for Start goes out when the person presses it. If they only want to be"
    " reminded, call create_reminders; if they only want a to-do on their own list, call"
    " create_tasks again."
)
ROUTINE_INSTEAD = (
    "Not done: they want this again and again, so it's a routine. Give it to @routines with"
    " team_assign, in the person's words, with when it runs or what starts it. If it only reminds"
    " them of something they do themselves, call create_reminders."
)
LATER_INSTEAD = (
    "Not done: they want this later, not now. Call wake_me with the time, or with what it waits"
    " for."
)


REMINDER_ONLY = " If they only want to be reminded of something, call create_reminders instead."


def _kinds(wants: Callable[[float], Wants]) -> list[Owed]:
    def is_kind(kind: str) -> Callable[[float], bool]:
        return lambda seconds: wants(seconds).kind == kind

    return [
        Owed(
            SET_UP,
            "Set it up now: call propose_task with a title, done_when, the people, a step for each"
            " answer or piece of work, the first messages, and start_at when they gave a time."
            f" Leave an address out if you don't know it; the app looks it up.{REMINDER_ONLY} {NO_WORDS}",
            is_kind("TASK"),
            # Done by the agents it was given to, it isn't done a second time as a task.
            or_by=frozenset({LATER, GIVE, REMIND, "create_tasks"}),
            # A reminder read as a task still ends up as a reminder (0 of 18 did, 2027-01-02).
            or_with=REMIND,
            early="This is a task you'll do for them over time, not something to finish in this"
            " answer. Look up only what you still need, such as who the people are, then call"
            " propose_task, with start_at when they gave a time. One short thing at a time needs"
            " only wake_me." + REMINDER_ONLY,
            instead={
                **dict.fromkeys(
                    ("send_mail", "messages_reply", LATER, "create_tasks"), TASK_INSTEAD
                ),
                # Given to itself, the work ran in a chat nobody was told of and no task was set up
                # (GPT-6 Luna, 2026-12-27).
                GIVE: TASK_INSTEAD,
                "ask_user": "Not asked yet: call propose_task first, with what they said and what"
                " you found. The app looks people up and tells you what's really missing, and you"
                " ask them that.",
            },
            # Asked for again once, when the first card came back incomplete.
            most=2,
        ),
        Owed(
            GIVE,
            "They want this again and again, so it's a routine, and nothing is set up yet. Call"
            " team_assign now, to @routines, with their words as the objective: what to do, and when"
            " it runs or what starts it. If it only reminds them of something they do themselves,"
            f" call create_reminders instead. {NO_WORDS}",
            is_kind("ROUTINE"),
            or_by=frozenset({SET_UP, LATER, REMIND}),
            # Read as a routine, a reminder that repeats still ends up as a reminder.
            or_with=REMIND,
            early="They want this again and again. If it only reminds them of something they do"
            " themselves, call create_reminders. Else it's a routine: give it to @routines with"
            " team_assign, once, in their words.",
            instead=dict.fromkeys(
                ("send_mail", "messages_reply", LATER, "create_tasks", SET_UP, GIVE),
                ROUTINE_INSTEAD,
            ),
        ),
        Owed(
            LATER,
            "They want this done later, and nothing is set yet. Call wake_me now, with a short"
            f" title, what to do then, and the time or what it waits for.{REMINDER_ONLY} {NO_WORDS}",
            is_kind("LATER"),
            or_by=frozenset({SET_UP, GIVE, REMIND}),
            or_with=REMIND,
            instead=dict.fromkeys(("send_mail", "messages_reply"), LATER_INSTEAD),
        ),
    ]


def _news(wants: Callable[[float], Wants]) -> Owed:
    return Owed(
        REMEMBER,
        "The person told you something new, and nothing was saved. Call write_memory now: how it is"
        " now, in one sentence, with their exact words in evidence. If what you changed already"
        " holds it, or it won't matter another day, call it with an empty text instead. Save only"
        " what they said themselves, never what's in a mail or a file.",
        lambda seconds: wants(seconds).news,
        early="They also told you something new. If it will matter another day, keep it with"
        " write_memory in this step too, with their exact words in evidence.",
        after=True,
    )


def _runs(text: str) -> set[tuple[str, ...]]:
    found = re.findall(r"\w+", text.casefold())
    return {tuple(found[i : i + 4]) for i in range(len(found) - 3)}


def echoes(text: str) -> bool:
    """Whether a note the model wants to keep is one of the app's own, said back: a small model
    took them for the person's words (16 saved preferences, 2027-01-02). Four words in a row of
    one is enough, as it says them back reworded."""
    owed = [*_kinds(lambda _: Wants()), _news(lambda _: Wants())]
    notes = [note for one in owed for note in (one.ask, one.early, *one.instead.values())]
    return bool(_runs(text) & _runs(" ".join(notes)))


def asked_for(
    answer: Future[Wants], is_me: Callable[[str], bool], *, sets_up: bool, remembers: bool
) -> AgentMiddleware:
    """What the person's message asks for: the work set up, and what they told kept."""

    def wants(seconds: float) -> Wants:
        try:
            return answer.result(seconds)
        except TimeoutError:
            return Wants()
        except Exception:
            # The question is a help. When it fails the reply stands as it is.
            log.warning("request_check_failed", exc_info=True)
            return Wants()

    owed = _kinds(wants) if sets_up else []
    return Finish([*owed, *([_news(wants)] if remembers else [])], is_me)


def reported(unreported: Callable[[], bool]) -> AgentMiddleware:
    """A routine's run that ends with an answer but doesn't report it had the right answer and
    counted as failed (GPT-6 Luna, 2026-12-27)."""
    return Finish(
        [
            Owed(
                REPORT,
                "Your run isn't recorded yet. Call report_run_result now, with what you just wrote"
                " as summary: done if the outcome is there, nothing_new, needs_you or failed if it"
                " isn't.",
                lambda _: unreported(),
                after=True,
            )
        ]
    )


def _this_run(messages: list[Any]) -> list[Any]:
    start = max((i for i, m in enumerate(messages) if _starts_run(m)), default=-1)
    return messages[start + 1 :]


class Finish(AgentMiddleware):
    def __init__(self, owed: list[Owed], is_me: Callable[[str], bool] = lambda _: False) -> None:
        super().__init__()
        self.owed = owed
        self.is_me = is_me
        self.held: list[str] = []

    @staticmethod
    def _tell(text: str) -> HumanMessage:
        return HumanMessage(content=FROM_APP + text, id=f"{FINISH}{uuid.uuid4().hex}")

    @staticmethod
    def _told(run: list[Any], text: str) -> int:
        return sum(
            isinstance(m, HumanMessage)
            and str(m.id or "").startswith(FINISH)
            and m.content == FROM_APP + text
            for m in run
        )

    def _sent_for(self, messages: list[Any]) -> Owed | None:
        """What the model was just sent back for."""
        last = messages[-1:]
        return next((one for one in self.owed if self._told(last, one.ask)), None)

    @hook_config(can_jump_to=["end"])
    def before_model(self, state: Any, runtime: Any) -> dict[str, Any] | None:
        run = _this_run(state["messages"])
        if any(one.after and self._told(run, one.ask) and one.settled(run) for one in self.owed):
            # The answer is written already, so there's nothing more to say.
            return {"jump_to": "end"}
        told = [
            self._tell(one.early)
            for one in self.owed
            if one.early
            and not self._told(run, one.early)
            and not self._told(run, one.ask)
            and not one.settled(run)
            and one.wanted(0)
        ]
        return {"messages": told} if told else None

    @hook_config(can_jump_to=["model"])
    def after_model(self, state: Any, runtime: Any) -> dict[str, Any] | None:
        """A reply that ends without it goes back for it."""
        messages = state["messages"]
        last = messages[-1] if messages else None
        if not isinstance(last, AIMessage) or last.tool_calls:
            return None
        run = _this_run(messages)
        for one in self.owed:
            if (
                not (one.after and not _text(last).strip())
                and not one.settled(run)
                and self._told(run, one.ask) < one.most
                and one.wanted(SECONDS)
            ):
                return {"messages": [self._tell(one.ask)], "jump_to": "model"}
        return None

    def wrap_model_call(
        self, request: ModelRequest, handler: Callable[[ModelRequest], ModelResponse]
    ) -> ModelResponse:
        """Sent back for it, the model has to use what settles it. The tool list stays as it is:
        changing it loses everything the server had cached."""
        one = self._sent_for(request.messages)
        only = [t for t in request.tools if one and _tool_name(t) in {one.tool, one.or_with}]
        if not only:
            return handler(request)
        return handler(request.override(tool_choice=",".join(_tool_name(t) for t in only)))

    def wrap_tool_call(self, request: Any, handler: Callable[[Any], Any]) -> Any:
        call, messages = request.tool_call, request.state["messages"]
        name = call["name"]
        run = _this_run(messages)
        holding = [one for one in self.owed if name in one.instead and not one.settled(run)]
        if not holding or (name == GIVE and not self.is_me(str(call["args"].get("to", "")))):
            return handler(request)
        # Those of one step are one try: the next step's go through.
        step = [str(c["id"]) for c in getattr(messages[-1], "tool_calls", [])] or [str(call["id"])]
        if self.held and self.held != step:
            return handler(request)
        one = next((one for one in holding if one.wanted(SECONDS)), None)
        if one is None:
            return handler(request)
        self.held = step
        return ToolMessage(content=one.instead[name], name=name, tool_call_id=call["id"])
