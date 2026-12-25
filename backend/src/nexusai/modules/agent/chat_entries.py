"""What / and @ offer in the chat, from one place (TODO item 37). Skills, routines and agents come
from their own registries, so a plugin's skill or a routine the person makes shows up here with no
chat code; the few chat actions are listed once, below."""

import re
from typing import cast

from nexusai.contracts.agent import ChatEntries, ChatEntry, ChatEntryKind, ChatThings
from nexusai.contracts.documents import DocumentLibrary, ListDocuments
from nexusai.contracts.mail import (
    RecipientSuggestions,
    SearchMail,
    SearchResults,
    SuggestRecipients,
)
from nexusai.kernel.module import CommandError, Context
from nexusai.modules.agent import cards, plugins, skills
from nexusai.modules.documents.module import list_documents
from nexusai.modules.mail.module import run_search, suggest_recipients
from nexusai.modules.mail.store import hidden_from_ai

# What a chat can do by itself. Each is handled by the chat screen.
ACTIONS: tuple[tuple[str, str, str], ...] = (
    ("new", "New chat", "Start a new chat"),
    ("compact", "Make room", "Summarize what's older so the chat has room"),
    ("save-as-skill", "Save as skill", "Keep how this chat did the job, as a skill"),
    ("save-as-routine", "Save as routine", "Make this chat's job run by itself"),
    ("remember", "Remember", "Keep something for every chat"),
    ("prompt", "View final prompt", "See exactly what the model was sent"),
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
            runs = (
                ctx.bus.db.fetch_all("SELECT id FROM schedules WHERE kind = ?", (routine.key,))
                if routine.table == "schedules"
                else []
            )
            slash.append(
                ChatEntry(
                    kind="routine",
                    name=routine.name,
                    title=routine.title,
                    line=routine.description,
                    source="built_in",
                    # Picking a routine runs it; one an event starts has no row to run.
                    ref=f"schedule:{runs[0]['id']}" if runs else None,
                )
            )
            taken.add(routine.name)
    for row in ctx.bus.db.fetch_all(
        "SELECT id, title, prompt FROM schedules WHERE kind = 'prompt' ORDER BY title"
    ):
        name = slug(row["title"])
        if name and name not in taken:
            first = next(
                (line.strip() for line in str(row["prompt"]).splitlines() if line.strip()), ""
            )
            slash.append(
                ChatEntry(
                    kind="routine",
                    name=name,
                    title=row["title"],
                    line=first[:120],
                    source="yours",
                    ref=f"schedule:{row['id']}",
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


# How many of each kind @ shows, so one long list never pushes the others out of view.
EACH = 3


def find(ctx: Context, text: str) -> ChatThings:
    """Mail, matters, tasks, documents and people matching what's typed after @. Mail the person
    keeps from the AI is left out: pointing at it would hand it to the AI."""
    words = text.strip()
    if not words:
        return ChatThings(items=[])
    db = ctx.bus.db
    like = f"%{words}%"
    items: list[ChatEntry] = []
    # With no mail account yet there's no mail or people to find; the rest still is.
    try:
        hits = cast(SearchResults, run_search(SearchMail(query=words), ctx)).hits
        people = cast(
            RecipientSuggestions, suggest_recipients(SuggestRecipients(text=words), ctx)
        ).people
    except CommandError:
        hits, people = [], []
    shown = {
        row["id"]
        for row in db.fetch_all(
            f"SELECT id FROM threads WHERE id IN ({','.join('?' * len(hits)) or 'NULL'})"  # noqa: S608
            f" AND NOT {hidden_from_ai('category')}",
            tuple(hit.thread.id for hit in hits),
        )
    }
    for hit in [hit for hit in hits if hit.thread.id in shown][:EACH]:
        items.append(
            _thing(
                "mail",
                f"thread:{hit.thread.id}",
                hit.thread.subject,
                hit.thread.sender_name or (hit.thread.participants or [""])[0],
                hit.thread.last_date[:10],
            )
        )
    for row in db.fetch_all(
        "SELECT id, title FROM matters WHERE title LIKE ? ORDER BY updated DESC LIMIT ?",
        (like, EACH),
    ):
        items.append(_thing("matter", f"matter:{row['id']}", row["title"], ""))
    for row in db.fetch_all(
        "SELECT id, title, due FROM tasks WHERE title LIKE ? AND status NOT IN ('done', 'stopped')"
        " ORDER BY id DESC LIMIT ?",
        (like, EACH),
    ):
        items.append(_thing("task", f"task:{row['id']}", row["title"], "", row["due"]))
    library = cast(DocumentLibrary, list_documents(ListDocuments(query=words, limit=EACH), ctx))
    for document in library.documents:
        items.append(_thing("document", f"document:{document.key}", document.name, ""))
    for person in people[:EACH]:
        items.append(
            _thing(
                "person", f"person:{person.address}", person.name or person.address, person.address
            )
        )
    return ChatThings(items=items)


def _thing(
    kind: ChatEntryKind, ref: str, title: str, line: str, date: str | None = None
) -> ChatEntry:
    return ChatEntry(
        kind=kind, name=slug(title)[:60], title=title, line=line, source="yours", ref=ref, date=date
    )


# A / word anywhere in a message: at its start or after a space.
SLASH = re.compile(r"(?:^|\s)/([a-z0-9][a-z0-9-]*)")
# The chat actions the agent carries out; new, compact and prompt are done by the chat screen.
ASKED = {
    # Routines are the Routines agent's job (jobs.py). The lead writes the skill first, from what
    # the chat did, then hands over the Routine form (SKILLS_AND_ROUTINES_PLAN §4.2).
    "save-as-routine": f"The person asked to make this chat's job a routine that runs by itself."
    f" Load {skills.CREATOR} with load_skill and follow it for a routine, starting with"
    " read_chat_steps.",
    "remember": "The person asked you to remember what their message says: save it with write_memory, quoting their words.",
    # Named in full, with the first tool, so a small model starts the right way every time.
    "save-as-skill": f"The person asked to save how this chat did the job as a skill. Load"
    f" {skills.CREATOR} with load_skill and follow it, starting with read_chat_steps.",
}


# The older words for it still work.
ASKED["routine"] = ASKED["schedule"] = ASKED["save-as-routine"]


def asked_for(ctx: Context, text: str) -> str:
    """What the person picked with /, said plainly beside their message, so even a small model
    loads the skill or does the action rather than reading "/weekly-status" as words."""
    active = {name for name, skill in skills.all_skills(ctx).items() if skill.active}
    lines = []
    for name in dict.fromkeys(SLASH.findall(text.casefold())):
        if name in active:
            lines.append(
                f"The person asked for the skill {name}: load it with load_skill and follow it."
            )
        elif name in ASKED:
            found = cards.card(ctx.bus.db, "routines")
            lines.append(ASKED[name].replace("{routines}", found.at if found else "@routines"))
    return "".join(f"{line}\n" for line in lines) + ("\n" if lines else "")
