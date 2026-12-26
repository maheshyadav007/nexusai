"""Assembles the prompt layers for every run, in the same order, top layer winning."""

import os
import platform
import re
import shutil
import sys
from collections.abc import Collection, Mapping, Sequence
from importlib import resources
from pathlib import Path

from nexusai.kernel.config import Config
from nexusai.kernel.database import Database
from nexusai.modules.agent import cards, plugins
from nexusai.modules.agent.gateway import Layer

SH_LIKE = frozenset({"bash", "zsh", "sh", "dash", "ksh"})
TOOLS_TO_REPORT = ("python3", "git", "node", "uv")
# A section marked like this under its heading is only for an agent that has one of those tools.
NEEDS = re.compile(r"^<!-- needs: ([a-z_, ]+) -->\n", re.M)


def packaged(name: str) -> str:
    return resources.files(__package__).joinpath("prompts", name).read_text("utf-8")


def edited(db: Database | None, kind: str, name: str) -> str | None:
    """The person's live version of a role or know-how pack (IL-3), or None for the built-in."""
    if db is None:
        return None
    try:
        rows = db.fetch_all(
            "SELECT content, author FROM prompt_versions WHERE kind = ? AND name = ?"
            " ORDER BY id DESC LIMIT 1",
            (kind, name),
        )
    except Exception:  # noqa: BLE001 - a database without the agent module's tables
        return None
    return str(rows[0]["content"]) if rows and rows[0]["author"] != "built-in" else None


def know_how(pack: str = "corp") -> str:
    """Shared know-how, one file read by every agent that lists it (IL-5)."""
    return (
        resources.files(__package__)
        .joinpath("prompts", "knowledge", f"{pack}.md")
        .read_text("utf-8")
        .strip()
    )


def posix_shell() -> str:
    """The shell commands run in here, and what the model is told, so its syntax suits it."""
    chosen = os.environ.get("SHELL", "")
    if Path(chosen).name in SH_LIKE and shutil.which(chosen):
        return chosen
    return shutil.which("bash") or shutil.which("zsh") or "/bin/sh"


def system_context(config: Config) -> str:
    """Told once, in the system prompt only, so commands suit this computer."""
    shell = "PowerShell" if sys.platform == "win32" else posix_shell()
    tools = [name for name in TOOLS_TO_REPORT if shutil.which(name)]
    home = config.home
    return "\n".join(
        [
            "This computer:",
            f"- {platform.system()} {platform.release()}, {platform.machine()}",
            f"- Shell: {shell}",
            f"- Installed: {', '.join(tools) or 'unknown'}",
            f"- NexusAI Home: {home}",
            f"- File tools reach {home}/scratch, memory, documents and artifacts by default.",
        ]
    )


def for_tools(text: str, tools: Collection[str] | None) -> str:
    """Leaves out "## " sections about tools this run doesn't have, so a small model isn't told to
    use what it can't. None keeps every section, for showing the whole prompt."""
    parts = re.split(r"(?m)^(?=## )", text)
    kept = []
    for part in parts:
        needs = NEEDS.search(part)
        if needs and tools is not None:
            wanted = {name.strip() for name in needs.group(1).split(",")}
            if not wanted & set(tools):
                continue
        kept.append(NEEDS.sub("", part))
    return "".join(kept).replace("\n\n\n", "\n\n")


def agent_base(agent: str) -> str:
    """An agent's own prompt: the body of its agent file. Prompts that aren't an agent's, such as
    the summary writer's, are still plain files in prompts/."""
    body = plugins.agent_body(agent)
    return body if body is not None else packaged(f"{agent}.md")


def build_layers(
    config: Config,
    agent: str,
    memory: str = "",
    instructions: str = "",
    capabilities: str = "",
    about: str = "",
    corrections: str = "",
    mailbox: str = "",
    brief_now: str = "",
    know: str = "",
    context: Sequence[str] | None = None,
    db: Database | None = None,
    skills: list[str] | None = None,
    tools: Collection[str] | None = None,
    waiting: Mapping[str, str] | None = None,
    **values: str,
) -> list[Layer]:
    # An agent the person made runs with its template's prompt, as itself.
    found = cards.card(db, agent) if db is not None else None
    base = found.engine if found is not None and found.engine else agent
    # Only the known fields are filled in, so braces in someone's own prompt stay as written.
    text = edited(db, "agent-role", base) or agent_base(base)
    for name, value in values.items():
        text = text.replace(f"{{{name}}}", value)
    if db is not None:
        # The lead's hand-over table comes from the other agents' descriptions (cards.handovers).
        text = text.replace("{{handovers}}", cards.handovers(db, agent, waiting))
        text = cards.fill(db, text, agent)
    text = for_tools(text, tools)
    system = for_tools(packaged("system.md"), tools)
    if db is not None:
        # Names come from the cards, so renaming the lead renames it here too.
        system = cards.fill(db, system, agent)
    layers = [
        Layer(
            "System prompt",
            system.format(system_context=system_context(config), capabilities=capabilities).strip(),
        )
    ]
    # How to talk with the person: for every agent that writes to them, not the Mail agent.
    talk = for_tools(packaged("conversation.md"), tools)
    if db is not None:
        talk = cards.fill(db, talk, agent)
    layers.append(Layer("Talking with the person", talk.strip()))
    # Second, and stable: it changes only when a card does, so the model server can cache it.
    # Skills are offered only to a run that can load them (a triage run can't).
    if tools is not None and "load_skill" not in tools:
        skills = None
    team = cards.who_you_are(db, agent, skills, waiting) if db is not None else ""
    if team:
        layers.append(Layer("Who you are", team))
    layers.append(Layer("Agent prompt", text))
    if know:
        layers.append(Layer("Know-how", know))
    if found is not None and found.kind == "yours":
        # Run as the lead, with what's different about a routine: nobody is waiting on it.
        note = agent_base(cards.ROUTINE_NOTE)
        for name, value in values.items():
            note = note.replace(f"{{{name}}}", value)
        layers.append(
            Layer("This routine", cards.fill(db, note, agent) if db is not None else note)
        )
    # The person's words for this agent, ranked above its prompt by the system prompt's rule 2:
    # the instructions on a card they made, and their instructions from memory.
    told = [
        part
        for part in (
            found.instructions.strip() if found is not None and found.instructions else "",
            instructions,
        )
        if part
    ]
    if told:
        layers.append(Layer("Your instructions", "\n\n".join(told)))
    if about:
        layers.append(Layer("About the person", about))
    if corrections:
        layers.append(Layer("What you corrected", corrections))
    if mailbox:
        layers.append(Layer("What the mailbox shows", mailbox))
    if memory:
        layers.append(Layer("Memory", memory, fresh=True))
    if brief_now:
        layers.append(Layer("The brief on Today now", brief_now))
    return in_order(layers, context)


def in_order(layers: list[Layer], context: Sequence[str] | None) -> list[Layer]:
    """The agent file's parts, in its order; a part it doesn't list is off (decision 25)."""
    if context is None:
        return layers
    from nexusai.modules.agent.recall import LAYER_OF

    by_name = {layer.name: layer for layer in layers}
    return [by_name[LAYER_OF[part]] for part in context if LAYER_OF.get(part) in by_name]
