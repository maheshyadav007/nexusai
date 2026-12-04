"""The app's own commands, for changes no tool covers (docs/TOOLS_PLAN.md §4, decided 2026-11-27).

A change made this way goes through its module as if the person had clicked it: checked against the
command's contract, saved with its event, shown on screen, undoable where the command is. Writing to
the database directly would skip all of that and leave no record of what changed or why.

Only the commands below can be run: small changes to the person's own data. Never permissions,
approvals, sign-ins, models, accounts, settings, connectors, plugins, prompts, sending, or what the
AI reads; and nothing a tool already does, since the tool says it better.
"""

from typing import Any

from pydantic import BaseModel

from nexusai.kernel.module import Endpoint

# Each allowed command, with what it does, for the agent to choose from.
ALLOWED: dict[str, str] = {
    "matters.done": "Close a matter, as done.",
    "matters.reopen": "Open a closed matter again.",
    "matters.attach": "Link a conversation, task or reminder to a matter.",
    "matters.unlink": "Take something out of a matter.",
    "matters.merge": "Fold one matter into another.",
    "matters.unmerge": "Undo a merge of matters.",
    "matters.closeItems": "Close several of a matter's items at once.",
    "matters.reopenItems": "Open several of a matter's items again.",
    "thread.setImportance": "Mark a conversation important or not.",
    "thread.addCategory": "Show a conversation in another folder too.",
    "thread.removeCategory": "Take a conversation out of an extra folder.",
    "thread.addToFolder": "Add a conversation to a folder on the mail server.",
    "thread.removeFromFolder": "Take a conversation out of a folder on the mail server.",
    "thread.toInbox": "Put a conversation back in the inbox.",
    "thread.summarize": "Write a conversation's summary again.",
    "notifications.markRead": "Mark notifications read.",
    "notifications.clear": "Clear notifications (they can be restored).",
    "notifications.restore": "Bring cleared notifications back.",
    "reminders.snooze": "Snooze a reminder until later.",
    "mail.markFolderRead": "Mark everything in a folder read.",
    "mail.history.more": "Bring down more of the older mail.",
    "pst.pause": "Pause a PST import.",
    "pst.resume": "Resume a paused or stopped PST import.",
    "pst.restart": "Start a PST import that isn't moving again.",
    "documents.readAgain": "Read a document's text again.",
    "research.start": "Start a research book: an id, a title, the goal, and a profile"
    " (3gpp-patents, ml-research, general). It doesn't run yet.",
    "research.run": "Run a research book's next cycle: research agent sessions take its tasks.",
    "research.continue": "Run a research book's next cycle in a new direction: a note, topics"
    " to focus on, topics to avoid.",
    "research.pause": "Pause a research book: no new tasks start; running ones finish.",
    "research.resume": "Resume a paused research book.",
    "research.wrapUp": "End a research book's current cycle: running tasks finish, then what was"
    " found is consolidated and ranked.",
    "channel.dismiss": "Dismiss a message on the team channel.",
    "session.rename": "Rename a chat.",
    "session.archive": "Archive a chat.",
}

_commands: dict[str, Endpoint] = {}


def register(commands: dict[str, Endpoint]) -> None:
    """Told once, when the app is put together, which commands exist."""
    _commands.clear()
    _commands.update({name: commands[name] for name in ALLOWED if name in commands})


def endpoint(name: str) -> Endpoint | None:
    return _commands.get(name)


def available() -> list[str]:
    return sorted(_commands)


def fields(name: str) -> dict[str, Any]:
    """The input a command takes, in short, for the agent to fill."""
    found = _commands.get(name)
    if found is None:
        return {}
    schema = found.input_model.model_json_schema()
    required = set(schema.get("required", []))

    def kind(value: dict[str, Any]) -> str:
        if "enum" in value:
            return " or ".join(str(choice) for choice in value["enum"])
        if "anyOf" in value:
            return " or ".join(
                kind(option) for option in value["anyOf"] if option.get("type") != "null"
            )
        return str(value.get("type", "value"))

    return {
        key: f"{kind(value)}{'' if key in required else ', optional'}"
        for key, value in schema.get("properties", {}).items()
    }


SAID_CHARS = 400


def said(returned: object) -> str:
    """What a command returned, short enough to read in one line."""
    if not isinstance(returned, BaseModel):
        return ""
    text = returned.model_dump_json(exclude_none=True)
    return "" if text in {"{}", ""} else text[:SAID_CHARS]
