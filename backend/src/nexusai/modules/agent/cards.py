"""Who each agent is. Names, handles and mascots live in the agent files (`plugins.py`) and the
person's renames, and nowhere else, so changing a name is a change in one place."""

import hashlib
import re
import sqlite3
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from functools import cache
from typing import Any

from nexusai.contracts.agent import HANDLE_PATTERN, AgentCard, AgentMascot
from nexusai.kernel.database import Database, Migration
from nexusai.kernel.module import CommandError
from nexusai.modules.agent import plugins

MIGRATION = Migration(
    "agent_cards_001",
    """
CREATE TABLE agent_card_overrides (
  id TEXT PRIMARY KEY, name TEXT, handle TEXT, mascot_seed TEXT, updated TEXT NOT NULL);
""",
)
# The person's choice of model for an agent, from Settings › Models (2026-12-05): the model as the
# gateway routes it. Kept apart from the name overrides, so resetting a name never touches it.
MODELS_MIGRATION = Migration(
    "agent_cards_models_001",
    "CREATE TABLE agent_models (id TEXT PRIMARY KEY, model TEXT NOT NULL, updated TEXT NOT NULL)",
)
# Chats of the person's own schedules and triggers belong to those agents, not the template.
YOURS_MIGRATION = Migration(
    "agent_cards_yours_001",
    """
UPDATE agent_sessions SET agent = 'schedule-' || (
  SELECT id FROM schedules WHERE last_session = agent_sessions.id AND kind = 'prompt')
  WHERE id IN (SELECT last_session FROM schedules WHERE kind = 'prompt');
UPDATE agent_sessions SET agent = 'trigger-' || (
  SELECT id FROM agent_triggers WHERE session = agent_sessions.id AND kind = 'custom')
  WHERE id IN (SELECT session FROM agent_triggers WHERE kind = 'custom');
""",
)
PERSON = "person"
HANDLE = re.compile(HANDLE_PATTERN)
# An @handle at the very start of a message: "@mail why is this in Finance?"
ADDRESSED = re.compile(r"^\s*@([a-z][a-z0-9-]{1,40}(?::[a-z0-9-]{1,64})?)\b[\s,:]*", re.IGNORECASE)
PLACEHOLDER = re.compile(r"\{\{\s*(self|agent\.([a-z0-9-]+))\.(name|handle)\s*\}\}")


@dataclass(frozen=True)
class Card:
    id: str
    name: str
    handle: str
    role: str
    can_do: tuple[str, ...]
    default: bool
    may_assign_to: tuple[str, ...]
    talks_to_person: bool
    accepts: tuple[str, ...]
    mascot_style: str
    mascot_seed: str
    version: str
    renamed: bool = False
    # "yours" for an agent the person made. Its name is its schedule's or trigger's title.
    kind: str = "built_in"
    # Whose prompt and tools it runs with. Built-in agents are their own engine.
    engine: str = ""
    instructions: str = ""
    # A template for the person's own agents, not a member of the team.
    hidden: bool = False
    # It reads mail from anyone, so it may never send, delete or change settings.
    untrusted_mail: bool = False
    # The model its definition names (Anthropic's `model` field), or the person's choice in
    # Settings, which comes first; used when a chat names none. Empty, or "inherit", is the
    # default chosen in Settings.
    model: str = ""
    model_chosen: bool = False
    # Its own switch on its plugin's page (2026-12-02). Off: not offered work, @ doesn't reach it.
    enabled: bool = True
    # What it does, said to the agent itself ("You judge the person's mail…"). role is the same
    # thing said to the person, for the Agents page; the prompt never uses that.
    you_are: str = ""
    # It may give work to itself, run as subagents: new instances in child sessions
    # (SUBAGENTS_RESEARCH_MESSAGES_PLAN A1). How many open at once, its tasks' default budget, and
    # which of the person's layers a subagent of it still gets (memory, about).
    subagents: bool = False
    max_parallel: int = 0
    task_budget: int = 0
    subagent_context: tuple[str, ...] = ()

    @property
    def at(self) -> str:
        return f"@{self.handle}"


def _model(value: object) -> str:
    text = str(value or "").strip()
    return "" if text.lower() == "inherit" else text


def model_of(db: Database, agent: str) -> str | None:
    """The model an agent's definition names, or None for the one chosen in Settings."""
    found = card(db, agent)
    return found.model if found is not None and found.model not in ("", "inherit") else None


def _subagent_fields(raw: dict[str, Any]) -> dict[str, Any]:
    """The subagent settings an agent file's nexusai section may give."""

    def number(key: str) -> int:
        value = raw.get(key, 0)
        return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else 0

    context = raw.get("subagentContext", ())
    return {
        "subagents": raw.get("subagents") is True,
        "max_parallel": number("maxParallel"),
        "task_budget": number("taskBudget"),
        "subagent_context": tuple(
            str(item) for item in (context if isinstance(context, list) else ())
        ),
    }


@cache
def _files() -> dict[str, Card]:
    found: dict[str, Card] = {}
    # Sorted by file name, as the card folder was, so the team is listed in the same order.
    for file in sorted(plugins.built_in_agent_files().values(), key=lambda item: item.name):
        raw: dict[str, Any] = file.ours
        mascot = raw.get("mascot", {}) if isinstance(raw.get("mascot"), dict) else {}
        for key in ("displayName", "handle", "role"):
            if not str(raw.get(key, "")).strip():
                raise ValueError(f"Agent {file.name} needs nexusai.{key}")
        card = Card(
            id=file.name,
            name=str(raw["displayName"]),
            handle=str(raw["handle"]),
            role=str(raw["role"]),
            you_are=" ".join(str(raw.get("youAre", "")).split()),
            can_do=tuple(str(item) for item in raw.get("canDo", ())),
            default=bool(raw.get("lead", False)),
            may_assign_to=tuple(str(item) for item in raw.get("mayAssignTo", ())),
            talks_to_person=bool(raw.get("talksToPerson", False)),
            accepts=tuple(str(item) for item in raw.get("accepts", ())),
            mascot_style=str(mascot.get("style", "round")),
            mascot_seed=str(mascot.get("seed", file.name)),
            version=file.hash,
            engine=file.name,
            hidden=bool(raw.get("hidden", False)),
            untrusted_mail=bool(raw.get("readsUntrustedMail", False)),
            model=_model(file.front.get("model")),
            **_subagent_fields(raw),
        )
        if not HANDLE.match(card.handle):
            raise ValueError(f"Card {card.id} has a handle that isn't allowed: {card.handle}")
        found[card.id] = card
    defaults = [card.id for card in found.values() if card.default]
    if len(defaults) != 1:
        raise ValueError(f"Exactly one card must be the default, found {defaults or 'none'}")
    handles = [card.handle for card in found.values()]
    if len(set(handles)) != len(handles):
        raise ValueError("Two cards share a handle")
    return found


def all_cards(db: Database, *, include_hidden: bool = False) -> dict[str, Card]:
    """Every card: the files, the agents the person made, and the person's renames on top."""
    cards = {card.id: card for card in _files().values() if include_hidden or not card.hidden}
    yours = _yours(db, {card.handle for card in _files().values()})
    cards.update(yours)
    installed = _installed({card.handle for card in cards.values()})
    cards.update(installed)
    off = {
        row["agent"] for row in db.fetch_all("SELECT agent FROM agent_switches WHERE enabled = 0")
    }
    for agent in off & set(cards):
        if not cards[agent].default:
            cards[agent] = replace(cards[agent], enabled=False)
    lead = next(card for card in cards.values() if card.default)
    # An installed agent another one leads gets its work through that one, as routines go
    # through the Routines agent; the person can still @ it.
    led = {member for card in installed.values() for member in card.may_assign_to}
    installed = {key: card for key, card in installed.items() if key not in led}
    # The lead may give work to any agent the person made or installed, as well as those in its
    # file, unless it's switched off. Whether one can work now is checked when it's offered
    # (knowledge._waiting).
    cards[lead.id] = replace(
        lead,
        may_assign_to=tuple(
            agent
            for agent in (*lead.may_assign_to, *yours, *installed)
            if cards.get(agent) is None or cards[agent].enabled
        ),
    )
    # A routine runs as the lead and may hand work to the same team (decided 2026-12-02), but not
    # to another routine.
    team = tuple(
        agent
        for agent in (*lead.may_assign_to, *installed)
        if agent not in yours and (cards.get(agent) is None or cards[agent].enabled)
    )
    for agent in yours:
        cards[agent] = replace(cards[agent], may_assign_to=team)
    for row in db.fetch_all("SELECT * FROM agent_card_overrides"):
        card = cards.get(row["id"])
        if card is None:
            continue
        cards[card.id] = replace(
            card,
            # A person's agent is named by its title, so only its handle and face are overridden.
            name=(row["name"] if card.kind == "built_in" else None) or card.name,
            handle=row["handle"] or card.handle,
            mascot_seed=row["mascot_seed"] or card.mascot_seed,
            renamed=bool(row["name"] or row["handle"]),
        )
    for row in db.fetch_all("SELECT id, model FROM agent_models"):
        if row["id"] in cards:
            cards[row["id"]] = replace(cards[row["id"]], model=row["model"], model_chosen=True)
    return cards


def set_model(db: Database, agent: str, model: str | None) -> Card:
    """The person's model for one agent; none goes back to its file's, or the default."""
    if card(db, agent) is None:
        raise CommandError("agent.not_found", "There's no agent with that id.", 404)
    with db.transaction() as tx:
        if model and model != "inherit":
            tx.execute(
                "INSERT INTO agent_models (id, model, updated) VALUES (?, ?, ?)"
                " ON CONFLICT (id) DO UPDATE SET model = excluded.model, updated = excluded.updated",
                (agent, model, _now()),
            )
        else:
            tx.execute("DELETE FROM agent_models WHERE id = ?", (agent,))
    return all_cards(db)[agent]


YOURS = (
    ("schedule", "SELECT id, title, prompt, created FROM schedules WHERE kind = 'prompt'"),
    ("trigger", "SELECT id, title, prompt, created FROM agent_triggers WHERE kind = 'custom'"),
)
SHAPES = ("round", "square", "tall")
# A routine the person made runs as the lead, with the lead's prompt, tools and know-how. The
# routine template adds only what's different about a run nobody is waiting on (ROUTINE_NOTE).
ENGINE = "session"
ROUTINE_NOTE = "scheduled"


def _slug(title: str) -> str:
    words = re.sub(r"[^a-z0-9]+", "-", title.casefold()).strip("-")
    words = words if words[:1].isalpha() else f"agent-{words}"
    return (words or "agent")[:20].rstrip("-")


def _yours(db: Database, taken: set[str]) -> dict[str, Card]:
    """Each schedule and trigger the person made is an agent with a card of its own."""
    found: dict[str, Card] = {}
    used = set(taken)
    for prefix, query in YOURS:
        for row in db.fetch_all(query):
            identifier = f"{prefix}-{row['id']}"
            handle = _slug(row["title"])
            base, number = handle, 2
            while handle in used:
                handle, number = f"{base[:17]}-{number}", number + 1
            used.add(handle)
            prompt = " ".join(str(row["prompt"] or "").split())
            role = prompt if len(prompt) <= 140 else prompt[:139].rstrip() + "…"
            found[identifier] = Card(
                id=identifier,
                name=row["title"],
                handle=handle,
                role=role or "Runs the instructions you gave it.",
                can_do=(),
                default=False,
                may_assign_to=(),
                talks_to_person=True,
                accepts=("person", "assign", "ask", "note"),
                mascot_style=SHAPES[int(hashlib.sha256(identifier.encode()).hexdigest(), 16) % 3],
                mascot_seed=identifier,
                version=hashlib.sha256(f"{row['title']}\n{prompt}".encode()).hexdigest()[:12],
                kind="yours",
                engine=ENGINE,
                instructions=str(row["prompt"] or ""),
            )
    return found


def _installed(taken: set[str]) -> dict[str, Card]:
    """The agents of installed plugins, as team members (PLUGIN_AGENTS_HOOKS_PLAN step 3). A file
    written for Claude Code has only name and description; ours under nexusai are optional. They
    work for the lead, as Anthropic's subagents do: they take tasks and the person may @ them,
    but they don't start conversations with the person. One may lead a team inside its own plugin
    (nexusai.mayAssignTo, by name); a plugin can't give itself the app's own agents."""
    found: dict[str, Card] = {}
    used = set(taken)
    files = plugins.installed_agent_files()
    for identifier, file in sorted(files.items()):
        raw: dict[str, Any] = file.ours
        mascot = raw.get("mascot", {}) if isinstance(raw.get("mascot"), dict) else {}
        short = identifier.split(":", 1)[-1]
        wanted = str(raw.get("handle") or "") or _slug(identifier.replace(":", "-"))
        handle = wanted if HANDLE.match(wanted) else _slug(short)
        base, number = handle, 2
        while handle in used:
            handle, number = f"{base[:20]}-{number}", number + 1
        used.add(handle)
        description = " ".join(file.description.split())
        first = re.split(r"(?<=[.!?])\s", description, maxsplit=1)[0]
        found[identifier] = Card(
            id=identifier,
            name=str(raw.get("displayName") or short.replace("-", " ").capitalize()),
            handle=handle,
            role=str(raw.get("role") or first)[:200],
            can_do=tuple(str(item) for item in raw.get("canDo", ())),
            default=False,
            may_assign_to=tuple(
                dict.fromkeys(
                    f"{file.plugin}:{name}"
                    for name in (raw.get("mayAssignTo") or ())
                    if isinstance(name, str)
                    and f"{file.plugin}:{name}" in files
                    and f"{file.plugin}:{name}" != identifier
                )
            ),
            talks_to_person=False,
            accepts=("person", "assign", "ask", "note"),
            mascot_style=str(mascot.get("style") or SHAPES[int(file.hash, 16) % 3]),
            mascot_seed=str(mascot.get("seed") or identifier),
            version=file.hash,
            kind="plugin",
            engine=identifier,
            model=_model(file.front.get("model")),
            **_subagent_fields(raw),
        )
    return found


def card(db: Database, agent: str) -> Card | None:
    return all_cards(db, include_hidden=True).get(agent)


def engine(db: Database, agent: str) -> str:
    """Whose prompt file and tools an agent runs with: itself, or the template it was made from."""
    found = card(db, agent)
    return found.engine if found is not None and found.engine else agent


def name(db: Database, agent: str) -> str:
    """The agent's name, for anything the person or a model reads. Helpers have no card, so
    their id stands in, which is never meant to be shown."""
    found = card(db, agent)
    return found.name if found else agent


def file_default() -> Card:
    """The default card as its file says, for before a Home, and so a database, exists."""
    return next(card for card in _files().values() if card.default)


def lead_name(source: Database | sqlite3.Connection) -> str:
    """The lead agent's name, its rename included, from a database or an open transaction: for
    names that carry it, such as the home "Read by" it."""
    lead = next(card for card in _files().values() if card.default)
    sql = "SELECT name FROM agent_card_overrides WHERE id = ?"
    rows = (
        source.fetch_all(sql, (lead.id,))
        if isinstance(source, Database)
        else source.execute(sql, (lead.id,)).fetchall()
    )
    return (rows[0]["name"] if rows else None) or lead.name


def default(db: Database) -> Card:
    return next(card for card in all_cards(db).values() if card.default)


def by_handle(db: Database, handle: str) -> Card | None:
    wanted = handle.removeprefix("@").casefold()
    return next((card for card in all_cards(db).values() if card.handle.casefold() == wanted), None)


def resolve(db: Database, recipient: str) -> Card | None:
    """A recipient written by a model or the person: an @handle, a handle or an id."""
    # "@plugin:name" (Anthropic's naming) is an installed agent's id.
    return by_handle(db, recipient) or card(db, recipient.strip().removeprefix("@"))


def addressed(db: Database, text: str) -> tuple[Card | None, str, str | None]:
    """Who a typed message is for, and the message without the @handle. An @ that names no agent
    is left in the text, and comes back as the third value so the person can be told."""
    match = ADDRESSED.match(text)
    if not match:
        return None, text, None
    named = match.group(1)
    # A handle, or an installed agent's "plugin:name" (Anthropic's naming). Never another id: an
    # agent renamed away from its old handle isn't reached by it.
    found = by_handle(db, named) or (card(db, named.casefold()) if ":" in named else None)
    # Switched off on its plugin's page: as if it weren't there.
    if found is None or not found.enabled:
        return None, text, named
    return found, text[match.end() :] or text, None


def fill(db: Database, text: str, agent: str) -> str:
    """Puts names into a prompt: {{self.name}}, {{self.handle}}, {{agent.mail.name}}."""
    cards = all_cards(db, include_hidden=True)

    def value(match: re.Match[str]) -> str:
        target = cards.get(agent if match.group(1) == "self" else match.group(2) or "")
        if target is None:
            return match.group(0)
        return target.name if match.group(3) == "name" else target.at

    return PLACEHOLDER.sub(value, text)


def who_you_are(
    db: Database,
    agent: str,
    skills: list[str] | None = None,
    waiting: Mapping[str, str] | None = None,
) -> str:
    """The stable part of the team block. It changes only when a card does, so it can be cached.

    An agent switched off isn't on the team, and one that can't work now (waiting, by id) isn't
    offered for tasks, the same as in the hand-over table, so the prompt never says both."""
    cards = all_cards(db)
    me = cards.get(agent)
    if me is None:
        return ""
    lead = next(c for c in cards.values() if c.default)
    if me.kind == "yours":
        # What it does is the person's own words, under "Your instructions".
        lines = [f"Your name is {me.name} ({me.at}): a routine the person set up."]
    else:
        lines = [f"Your name is {me.name} ({me.at})." + (f" {me.you_are}" if me.you_are else "")]
    assignable = [
        cards[a]
        for a in me.may_assign_to
        if a in cards and cards[a].enabled and not (waiting and a in waiting)
    ]
    if assignable:
        # What each one does is in the hand-over table; here only who is there.
        agents = [c.at for c in assignable if c.kind != "yours"]
        routines = [f"{c.name} ({c.at})" for c in assignable if c.kind == "yours"]
        if agents:
            lines.append(
                f"You may give tasks to: {', '.join(agents)}. Do the work yourself unless it"
                " stands on its own, with its own inputs and output."
            )
        if routines:
            lines.append(
                f"Routines the person set up, which run by themselves: {', '.join(routines)}."
                " Give one a task only to run it now."
            )
    else:
        lines.append(
            f"You're on {lead.name}'s team. You don't give tasks to other agents: do your own"
            " work, and report it."
        )
    if not me.talks_to_person:
        lines.append(
            f"You don't talk to the person directly unless they write to you. "
            f"{lead.name} ({lead.at}) tells them what matters."
        )
    lines += _jobs_lines(cards, me)
    if skills:
        lines.append("Skills you can load with load_skill when one fits the work:")
        lines += [f"- {line}" for line in skills]
    return "\n".join(lines)


def _jobs_lines(cards: dict[str, Card], me: Card) -> list[str]:
    """Which jobs are this agent's alone, and whose the others are, from jobs.py."""
    from nexusai.modules.agent import jobs

    engine = me.engine or me.id
    lines = []
    mine = [job.label for job in jobs.jobs_of(engine)]
    if mine:
        lines.append(f"Yours alone: {'; '.join(mine)}.")
    # A switched-off owner is named as off, so its job isn't handed to it, nor hunted for.
    theirs = [
        f"{job.label} is {cards[job.owner].at}'s"
        + ("" if cards[job.owner].enabled else ", which the person switched off")
        for job in jobs.OWNED
        if job.owner != engine and job.handed_over and job.owner in cards
    ]
    if theirs and me.accepts:
        lines.append(f"Not yours: {'; '.join(theirs)}.")
    return lines


def handovers(db: Database, agent: str, waiting: Mapping[str, str] | None = None) -> str:
    """The lead's hand-over table, one row per agent it may give work to, from each agent's
    description, so adding or changing an agent changes the table with it. An agent that can't
    work now (waiting: why, by id) isn't offered, so no work goes to one without its tools."""
    cards = all_cards(db)
    me = cards.get(agent)
    if me is None:
        return ""
    rows = ["| Work | Who |", "|---|---|"]
    for other in me.may_assign_to:
        if waiting and other in waiting:
            continue
        found = cards.get(other)
        if found is not None and found.kind == "yours":
            # It runs on the lead's prompt, so the lead's description would say it's the lead.
            rows.append(f"| Run the person's routine now: {found.role} | {found.at} |")
            continue
        file = plugins.agent_files().get(found.engine or other) if found else None
        if found is None or file is None:
            continue
        rows.append(f"| {' '.join(file.description.split())} | {found.at} |")
    if me.subagents:
        # The specialists own their work; anything else run side by side goes to copies of itself.
        rows.append(
            "| Anything else worth running side by side, or when the person asks for subagents:"
            f" a copy of you with your tools, one task per part | {me.at} |"
        )
    return "\n".join(rows) if len(rows) > 2 else ""


def to_contract(found: Card, tools: list[str] | None = None) -> AgentCard:
    return AgentCard(
        id=found.id,
        name=found.name,
        handle=found.handle,
        role=found.role,
        can_do=list(found.can_do),
        default=found.default,
        may_assign_to=list(found.may_assign_to),
        talks_to_person=found.talks_to_person,
        accepts=list(found.accepts),
        mascot=AgentMascot(style=found.mascot_style, seed=found.mascot_seed),
        version=found.version,
        renamed=found.renamed,
        kind=found.kind if found.kind in {"yours", "plugin"} else "built_in",
        tools=tools or [],
        model=found.model if found.model and found.model != "inherit" else None,
        model_chosen=found.model_chosen,
    )


def _now() -> str:
    return datetime.now(UTC).isoformat()


def rename(db: Database, agent: str, new_name: str, new_handle: str) -> Card:
    cards = all_cards(db)
    current = cards.get(agent)
    if current is None:
        raise CommandError("agent.not_found", "There's no agent with that id.", 404)
    new_handle = new_handle.casefold()
    taken = next((c for c in cards.values() if c.id != agent and c.handle == new_handle), None)
    if taken is not None:
        raise CommandError(
            "agent.handle_taken", f"@{new_handle} already belongs to {taken.name}.", 409
        )
    taken = next(
        (c for c in cards.values() if c.id != agent and c.name.casefold() == new_name.casefold()),
        None,
    )
    if taken is not None:
        raise CommandError("agent.name_taken", f"Another agent is already called {new_name}.", 409)
    with db.transaction() as tx:
        tx.execute(
            "INSERT INTO agent_card_overrides (id, name, handle, updated) VALUES (?, ?, ?, ?)"
            " ON CONFLICT (id) DO UPDATE SET name = excluded.name, handle = excluded.handle,"
            " updated = excluded.updated",
            (agent, new_name if current.kind == "built_in" else None, new_handle, _now()),
        )
        if current.kind == "yours":
            # Its title is its name, so the schedule or trigger itself is renamed.
            table = "schedules" if agent.startswith("schedule-") else "agent_triggers"
            tx.execute(
                f"UPDATE {table} SET title = ? WHERE id = ?",  # noqa: S608
                (new_name, agent.split("-", 1)[1]),
            )
    sync(db)
    return all_cards(db)[agent]


def reset_name(db: Database, agent: str) -> Card:
    current = card(db, agent)
    original = _files().get(agent)
    if current is not None and current.kind == "yours":
        raise CommandError(
            "agent.not_built_in", "This agent is yours, so its name is the one you gave it.", 409
        )
    if current is None or original is None:
        raise CommandError("agent.not_found", "There's no agent with that id.", 404)
    taken = next(
        (c for c in all_cards(db).values() if c.id != agent and c.handle == original.handle),
        None,
    )
    if taken is not None:
        raise CommandError(
            "agent.handle_taken",
            f"@{original.handle} now belongs to {taken.name}. Rename that agent first.",
            409,
        )
    with db.transaction() as tx:
        tx.execute(
            "UPDATE agent_card_overrides SET name = NULL, handle = NULL, updated = ? WHERE id = ?",
            (_now(), agent),
        )
    sync(db)
    return all_cards(db)[agent]


def set_mascot(db: Database, agent: str, seed: str) -> Card:
    if card(db, agent) is None:
        raise CommandError("agent.not_found", "There's no agent with that id.", 404)
    with db.transaction() as tx:
        tx.execute(
            "INSERT INTO agent_card_overrides (id, mascot_seed, updated) VALUES (?, ?, ?)"
            " ON CONFLICT (id) DO UPDATE SET mascot_seed = excluded.mascot_seed,"
            " updated = excluded.updated",
            (agent, seed, _now()),
        )
    return all_cards(db)[agent]


# The rows an agent owns and titles after itself. Suffixes describe the run, never the agent. The
# brief's schedule is named for the brief, not for the agent that writes it.
BUILT_IN_TITLES = (
    ("agent_sessions", "id = 'mail-agent'", "mail", ""),
    ("agent_sessions", "agent = 'interview'", "interview", ""),
    ("agent_triggers", "id = 'mail-received'", "mail", ", on new mail"),
    ("schedules", "kind = 'mail-hourly'", "mail", ", hourly"),
)


def sync(db: Database) -> None:
    """Gives built-in chats, schedules and triggers their agent's current name. Runs at startup
    and after every rename, so a name changed in a card file reaches existing data too."""
    cards = all_cards(db)
    with db.transaction() as tx:
        for table, where, agent, suffix in BUILT_IN_TITLES:
            found = cards.get(agent)
            if found is not None:
                tx.execute(
                    f"UPDATE {table} SET title = ? WHERE {where}",  # noqa: S608
                    (found.name + suffix,),
                )
