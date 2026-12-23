"""What an agent is told when a tool call can't run: what was wrong and what to do next.

A small model that sees its failed call repeated back tends to make the same call again, so these
messages never repeat the arguments. They name the problem, show the right shape with an example,
and point to the next move."""

import difflib
import json
from collections.abc import Callable
from typing import Any

import structlog
from langchain.agents.middleware import AgentMiddleware
from langchain_core.messages import ToolMessage
from langgraph.errors import GraphBubbleUp
from pydantic import BaseModel, ValidationError

from nexusai.modules.agent import results
from nexusai.modules.agent.gateway import DailyCapReached, RunLimitReached

log = structlog.get_logger()
FIND_TOOLS = "find_tools"
# Tools renamed on 2026-11-27 (docs/TOOLS_PLAN.md §5). For one release an old name is answered with
# the new one, so a run in flight, an eval or a person's own skill still finds it.
RENAMED: dict[str, str] = {
    "delete_drafts": "remove_drafts",
    "list_categories": "list_mail_folders",
    "create_categories": "create_mail_folders",
    "delete_categories": "remove_mail_folders",
    "delete_rules": "remove_rules",
    "move_sender": "set_sender_reading",
    "find_matters": "search_matters",
    "open_item": "read_item",
    "read_plate": "list_open_work",
    "delete_tasks": "remove_tasks",
    "delete_reminders": "remove_reminders",
    "delete_documents": "remove_documents",
    "list_folder": "list_files",
    "delete_file": "remove_file",
    "list_schedules": "list_routines",
    "create_schedule": "create_routine",
    "update_schedule": "update_routine",
    "remove_schedules": "remove_routines",
    "run_schedule": "run_routine",
    # One place for instructions (docs/PREFERENCES_PLAN.md step 2, 2026-11-28).
    # One memory (docs/INTELLIGENCE_LAYER.md step 5, 2026-12-12): write_memory and read_memory.
    "propose_preference": "write_memory",
    "save_personal_prompt": "write_memory",
    "save_preference": "write_memory",
    "remember": "write_memory",
    "save_what_i_learned": "write_memory",
    "update_memory": "write_memory",
    "forget": "write_memory",
    "forget_memory": "write_memory",
    "list_memory": "read_memory",
    # Search by meaning is a way of searching (TOOLS_PLAN §2): search_mail or search_documents.
    "semantic_search": "search_mail",
    # One tool for changing, merging and ordering folders (TOOLS_PLAN §2).
    "update_category": "update_mail_folders",
    "merge_categories": "update_mail_folders",
    "reorder_categories": "update_mail_folders",
    # One way to install anything (TOOLS_PLAN §2).
    "propose_skill": "install",
    "propose_plugin": "install",
    "add_mcp_server": "install",
    "add_plugin_servers": "add_servers",
    "list_plugins": "list_installed",
    "remove_plugin": "uninstall",
}
# Filled in by the app, never by the model, so never shown or asked for.
INJECTED = frozenset({"tool_call_id"})
# These write the whole of something, so there's no "nothing given": a quiet day's brief is a line.
WRITES_WHOLE = frozenset({"update_brief", "update_plan"})
CLOSEST = 3
DESCRIPTION_WORDS = 14


def _short(text: str) -> str:
    first = text.split(". ")[0].strip().rstrip(".")
    words = first.split()
    return " ".join(words[:DESCRIPTION_WORDS]) + ("…" if len(words) > DESCRIPTION_WORDS else "")


def _resolve(schema: dict[str, Any], node: dict[str, Any]) -> dict[str, Any]:
    ref = node.get("$ref")
    if isinstance(ref, str) and ref.startswith("#/$defs/"):
        return dict(schema.get("$defs", {}).get(ref.rsplit("/", 1)[-1], {}))
    for key in ("anyOf", "oneOf"):
        options = [o for o in node.get(key, []) if o.get("type") != "null"]
        if options:
            return _resolve(schema, options[0])
    return node


def _example(schema: dict[str, Any], node: dict[str, Any], depth: int = 0) -> Any:
    node = _resolve(schema, node)
    kind = node.get("type")
    if "enum" in node:
        return node["enum"][0]
    if kind == "integer":
        return 1
    if kind == "number":
        return 1.5
    if kind == "boolean":
        return True
    if kind == "array":
        return [_example(schema, node.get("items", {}), depth + 1)] if depth < 3 else []
    if kind == "object" or "properties" in node:
        required = node.get("required", [])
        return {
            name: _example(schema, prop, depth + 1)
            for name, prop in node.get("properties", {}).items()
            if name in required and name not in INJECTED
        }
    return "…"


def _fields(schema: dict[str, Any]) -> list[str]:
    required = set(schema.get("required", []))
    lines = []
    for name, prop in schema.get("properties", {}).items():
        if name in INJECTED:
            continue
        need = "required" if name in required else "optional"
        about = _short(
            str(_resolve(schema, prop).get("description") or prop.get("description") or "")
        )
        lines.append(f"- {name} ({need}){': ' + about if about else ''}")
    return lines


def _example_call(schema: dict[str, Any]) -> str:
    values = _example(schema, schema)
    return ", ".join(f"{k}={json.dumps(v, ensure_ascii=False)}" for k, v in values.items())


def bad_arguments(tool: str, schema_type: type[BaseModel] | None, error: ValidationError) -> str:
    """The fields that were wrong, the shape the tool takes, and an example. Never the failed call."""
    missing, wrong, rules = [], [], []
    for item in error.errors(include_url=False, include_input=False):
        place = ".".join(str(part) for part in item.get("loc", ()) if part not in INJECTED)
        if not place:
            # A rule across fields, such as "week needs weekday". Its own words say what to fix.
            reason = str(item.get("msg", "")).removeprefix("Value error, ")
            if reason:
                rules.append(f"{reason}.")
            continue
        if item.get("type") == "missing":
            missing.append(place)
        else:
            wrong.append(f"{place} ({str(item.get('msg', '')).lower()})")
    problems = []
    if missing:
        problems.append(f"{tool} is missing {', '.join(missing)}.")
    if wrong:
        problems.append(f"Wrong value for {'; '.join(wrong)}.")
    problems += rules
    lines = [f"Not run: {' '.join(problems) or f'{tool} needs different arguments.'}"]
    if schema_type is not None:
        schema = schema_type.model_json_schema()
        fields = _fields(schema)
        if fields:
            lines += ["It takes:", *fields]
        example = _example_call(schema)
        if example:
            lines.append(f"Example: {tool}({example})")
    lines.append("Fix the call and try again.")
    return "\n".join(lines)


def changes_nothing(tool: str, args: dict[str, Any], parsed: BaseModel) -> str | None:
    """Why an update_ call wouldn't change what was asked: a setting the tool doesn't have, or
    none given. Run as it is, the tool would leave everything alone and still answer Updated."""
    if not tool.startswith("update_") or tool in WRITES_WHOLE:
        return None
    many = getattr(parsed, "changes", None)
    pairs = (
        list(zip(args["changes"], many, strict=False))
        if isinstance(many, list) and isinstance(args.get("changes"), list)
        else [(args, parsed)]
    )
    for given, one in pairs:
        if not isinstance(given, dict) or not isinstance(one, BaseModel):
            continue
        fields = type(one).model_fields
        settings = [n for n, f in fields.items() if n not in INJECTED and not f.is_required()]
        unknown = [name for name in given if name not in fields and name not in INJECTED]
        if unknown:
            problem = f"{tool} has no setting called {', '.join(unknown)}"
        elif settings and all(
            getattr(one, name) == fields[name].get_default(call_default_factory=True)
            for name in settings
        ):
            problem = "nothing to change was given"
        else:
            continue
        return results.not_done(
            problem,
            "bad_input",
            changed="Nothing was changed.",
            next_move=f"It can change: {', '.join(settings)}.",
        )
    return None


def unknown_tool(name: str, available: list[str], owner: str | None = None) -> str:
    """The nearest names, and how to find the right one."""
    if name in RENAMED:
        new = RENAMED[name]
        reach = (
            ""
            if new in available
            else f' If it isn\'t in your list yet, find_tools("{new}") adds it.'
        )
        return (
            f"{name} is now called {new}. Call {new} with the same arguments; nothing was done"
            f" yet.{reach}"
        )
    if owner:
        return (
            f"Not run: {name} is {owner}'s work, not yours. Give it to {owner} with team_assign, "
            "with the objective in a sentence and any ids. The result comes back to you."
        )
    words = set(name.lower().replace("-", "_").split("_"))
    # Removing tools say remove, but a model often writes delete.
    if "delete" in words:
        words.add("remove")
    by_words = sorted(
        (n for n in available if words & set(n.split("_")) and n != FIND_TOOLS),
        key=lambda n: -len(words & set(n.split("_"))),
    )
    near = difflib.get_close_matches(name, available, n=CLOSEST, cutoff=0.5)
    # Shared words say more than a similar spelling, so they come first.
    closest = list(dict.fromkeys([*by_words, *near]))[:CLOSEST]
    lines = [f"Not run: there's no tool called {name}."]
    if closest:
        lines.append(f"Closest: {', '.join(closest)}.")
    if FIND_TOOLS in available:
        lines.append(f"Use one of those, or {FIND_TOOLS} with a few words for the job.")
    else:
        lines.append("Use one of the tools you were given.")
    return " ".join(lines)


def failed(tool: str, error: Exception) -> str:
    """A tool that broke. The run carries on, so the agent can try another way. It hears the
    cause and the next move, never the exception's own text, which can hold paths, SQL or
    internals; the log has the full error."""
    return results.crashed(tool, error)[1]


# How a tool's own reply says nothing was done.
REFUSED_START = (
    "Not run", "Not allowed", "Not assigned", "Not proposed", "Not saved", "Not sent", "Not done",
    "Not changed", "Not created", "Not removed", "Not added", "Not moved", "Not fetched",
    "Not exported", "Error",
)  # fmt: skip
# The same call with the same answer again: worth saying so rather than sending it all again.
SAME_ANSWER_CHARS = 400
SAME_ANSWER = (
    "Same answer as the last time you made this exact call: nothing has changed. To read further,"
    " call it with the next page or offset its answer gave; to find something else, change the"
    " arguments."
)
SAME_CAUSE = (
    "\n{tool} has now failed {count} times for the same reason, with different arguments."
    " Changing the arguments isn't working: try another tool or another way, or tell the"
    " person what you tried."
)
REPEATED = (
    "\nThis same call has now failed {count} times. Don't make it again. Try another way: "
    "different arguments, another tool, or find_tools. If nothing works, tell the person what "
    "you tried and what they can do."
)


def _failed(result: Any) -> bool:
    if getattr(result, "status", None) == "error":
        return True
    content = getattr(result, "content", "")
    return isinstance(content, str) and content.startswith(REFUSED_START)


class ToolFeedback(AgentMiddleware):
    """Checks each call before it runs, and turns any failure into a message the agent can act
    on, so one bad call never ends the run. The same failing call made again is pointed elsewhere,
    so a small model doesn't loop on it."""

    def __init__(self, names: list[str], owners: dict[str, str] | None = None) -> None:
        super().__init__()
        self.names = sorted(names)
        # Tools another agent owns, by name, to that agent's @handle.
        self.owners = owners or {}
        # Failures this run, by tool and arguments.
        self.failures: dict[str, int] = {}
        # The last answer to each call this run, by tool and arguments.
        self.answers: dict[str, str] = {}
        # Failures this run, by tool and cause, so changing only the arguments is noticed too.
        self.causes: dict[str, int] = {}

    def wrap_tool_call(self, request: Any, handler: Callable[[Any], Any]) -> Any:
        result = self._checked(request, handler)
        call = request.tool_call
        key = (
            f"{call.get('name')}:{json.dumps(call.get('args') or {}, sort_keys=True, default=str)}"
        )
        if not _failed(result):
            content = getattr(result, "content", None)
            if not isinstance(content, str) or len(content) < SAME_ANSWER_CHARS:
                return result
            # A small model given the first part of something calls again for the same part.
            if self.answers.get(key) == content:
                return result.model_copy(update={"content": SAME_ANSWER})
            self.answers[key] = content
            return result
        self.failures[key] = self.failures.get(key, 0) + 1
        if not isinstance(result.content, str):
            return result
        if self.failures[key] >= 2:
            return result.model_copy(
                update={"content": result.content + REPEATED.format(count=self.failures[key])}
            )
        name = str(call.get("name"))
        cause = getattr(result, "artifact", None) or results.cause_of_reply(result.content)
        if cause and cause not in {"nothing_found", "declined"}:
            seen = f"{name}:{cause}"
            self.causes[seen] = self.causes.get(seen, 0) + 1
            if self.causes[seen] >= 2:
                note = SAME_CAUSE.format(tool=name, count=self.causes[seen])
                return result.model_copy(update={"content": result.content + note})
        return result

    def _checked(self, request: Any, handler: Callable[[Any], Any]) -> Any:
        call = request.tool_call
        name = str(call.get("name") or "")
        call_id = str(call.get("id") or "")

        def told(text: str) -> ToolMessage:
            return ToolMessage(content=text, tool_call_id=call_id, name=name, status="error")

        tool = request.tool
        if tool is None:
            return told(unknown_tool(name, self.names, self.owners.get(name)))
        schema = getattr(tool, "args_schema", None)
        if isinstance(schema, type) and issubclass(schema, BaseModel):
            try:
                args = call.get("args") or {}
                parsed = schema.model_validate({**args, "tool_call_id": call_id})
            except ValidationError as error:
                return told(bad_arguments(name, schema, error))
            if nothing := changes_nothing(name, args, parsed):
                return told(nothing)
        try:
            return handler(request)
        except GraphBubbleUp, RunLimitReached, DailyCapReached:
            # Questions and approvals pause the run this way, and a limit ends it. Not failures.
            raise
        except Exception as error:  # noqa: BLE001 - any failure becomes a message to act on
            cause, said = results.crashed(name, error)
            log.warning("tool_failed", tool=name, cause=cause, exc_info=True)
            return ToolMessage(
                content=said, tool_call_id=call_id, name=name, status="error", artifact=cause
            )
