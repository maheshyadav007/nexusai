"""What / and @ offer in the chat, from one place (TODO item 37). Skills, routines and agents come
from their own registries, so a plugin's skill or a routine the person makes shows up here with no
chat code; the few chat actions are listed once, below."""

import re

from nexusai.contracts.agent import ChatEntries, ChatEntry
from nexusai.kernel.module import Context
from nexusai.modules.agent import cards, plugins, skills

# What a chat can do by itself. Each is handled by the chat screen.
ACTIONS: tuple[tuple[str, str, str], ...] = (
    ("new", "New chat", "Start a new chat"),
    ("compact", "Make room", "Summarize what's older so the chat has room"),
    ("routine", "Make a routine", "Make this a routine that runs by itself"),
    ("remember", "Remember", "Keep something for every chat"),
)


def slug(text: str) -> str:
    """What's typed after / for something with a title: lower case, words joined by hyphens."""
    return re.sub(r"[^a-z0-9]+", "-", text.casefold()).strip("-")


def entries(ctx: Context) -> ChatEntries:
    slash: list[ChatEntry] = []
    for skill in sorted(skills.all_skills(ctx).values(), key=lambda found: found.name):
        if not skill.active:
            continue
        # Skills installed from a plugin are kept as the person's own ("yours") today.
        source = "yours" if skill.origin == "yours" else "built_in"
        slash.append(
            ChatEntry(
                kind="skill",
                name=skill.name,
                title=skill.name,
                line=skill.description,
                source=source,
            )
        )
    taken = {entry.name for entry in slash}
    for routine in plugins.routine_files():
        if routine.name not in taken:
            slash.append(
                ChatEntry(
                    kind="routine",
                    name=routine.name,
                    title=routine.title,
                    line=routine.description,
                    source="built_in",
                )
            )
            taken.add(routine.name)
    for row in ctx.bus.db.fetch_all(
        "SELECT title, prompt FROM schedules WHERE kind = 'prompt' ORDER BY title"
    ):
        name = slug(row["title"])
        if name and name not in taken:
            first = next(
                (line.strip() for line in str(row["prompt"]).splitlines() if line.strip()), ""
            )
            slash.append(
                ChatEntry(
                    kind="routine", name=name, title=row["title"], line=first[:120], source="yours"
                )
            )
            taken.add(name)
    slash += [
        ChatEntry(kind="action", name=name, title=title, line=line, source="built_in")
        for name, title, line in ACTIONS
    ]
    at = [
        ChatEntry(
            kind="agent",
            name=card.handle,
            title=card.name,
            line=card.role,
            source="yours" if card.kind == "yours" else "built_in",
        )
        for card in cards.all_cards(ctx.bus.db).values()
        if cards.PERSON in card.accepts
    ]
    return ChatEntries(slash=slash, at=at)
