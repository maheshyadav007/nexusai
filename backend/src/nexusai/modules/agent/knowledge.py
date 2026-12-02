"""Everything an agent is told about the person. The run and the page showing it use the same code."""

import hashlib
import json
import re
from collections.abc import Collection
from typing import Any

from nexusai.contracts.agent import AgentKnowledge, KnowledgeLayer, LearnedNote, MailPreview
from nexusai.kernel.module import Context
from nexusai.modules.agent import (
    briefs,
    facts,
    feedback,
    mail_agent,
    memory,
    personalization,
    prompts_builder,
    signals,
    skills,
)
from nexusai.modules.agent import guard as guards
from nexusai.modules.agent.gateway import Layer
from nexusai.modules.agent.guard import DataGuard
from nexusai.modules.semantic import module as semantic
from nexusai.modules.settings.module import load_profile

NOTE = re.compile(r"^- (?P<text>.*?)(?: \[mail:(?P<thread>\d+)\])?$")
CHARS_PER_TOKEN = 4
# What each layer is, in the order the model reads it, and how far to trust it.
TRUST = {
    "System prompt": "built-in",
    "Agent prompt": "built-in",
    "Your instructions": "yours",
    "About the person": "yours",
    "Personalized prompts": "yours",
    "What you corrected": "yours",
    "How they want the brief": "yours",
    "The brief on Today now": "mixed",
    "Your day": "mixed",
    "What the mailbox shows": "counted",
    "Memory": "mixed",
    "Approved preferences": "yours",
    "Scoped facts": "mixed",
}


def about_person(ctx: Context) -> str:
    """From Settings. Every agent reads it, because it's the person's own words about themselves."""
    profile = load_profile(ctx)
    addresses = sorted(signals.own_addresses(ctx))
    lines = [
        f"Name: {profile.name}" if profile.name else "",
        f"Role: {profile.role}" if profile.role else "",
        f"Their mail addresses: {', '.join(addresses)}" if addresses else "",
        f"People who matter most to them, in their own words:\n{profile.vips}"
        if profile.vips
        else "",
        f"About them, in their own words:\n{profile.about}" if profile.about else "",
        f"Their signature:\n{profile.signature}" if profile.signature else "",
    ]
    said = "\n".join(line for line in lines if line)
    return (
        f"{said}\nTone for anything written as them: {profile.tone}" if said or profile.tone else ""
    )


def decision_context_version(ctx: Context, agent: str, account: str) -> str:
    """Only explicit decision settings; inferred notes must not invalidate other work."""
    data = {
        "personal": prompts_builder.personal_prompts(ctx.config.home),
        "agent": prompts_builder.agent_prompt(ctx.config.home, agent),
        "profile": about_person(ctx),
        "preferences": [
            item.model_dump(mode="json")
            for item in personalization.listing(ctx)
            if item.status == "active" and (not item.account or item.account == account)
        ],
        "folders": [
            dict(row)
            for row in ctx.bus.db.fetch_all(
                "SELECT name,mode,description,sender,subject,in_priority,proposed FROM mail_categories ORDER BY name"
            )
        ],
    }
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def sender_scope(ctx: Context, threads: list[int]) -> set[str]:
    identities: set[str] = set()
    for offset in range(0, len(threads), 500):
        batch = threads[offset : offset + 500]
        marks = ",".join("?" for _ in batch)
        rows = ctx.bus.db.fetch_all(
            "SELECT m.from_addr FROM messages m WHERE m.thread_id IN ("
            + marks
            + ") AND m.id=(SELECT id FROM messages latest WHERE latest.thread_id=m.thread_id ORDER BY date DESC,id DESC LIMIT 1)",
            batch,
        )  # noqa: S608
        identities.update(row["from_addr"].casefold() for row in rows)
    return identities


def layers_for(
    ctx: Context,
    agent: str,
    task_text: str,
    capabilities: str = "",
    *,
    account: str | None = None,
    exclude_preference: int | None = None,
    senders: set[str] | None = None,
    tools: Collection[str] | None = None,
    **values: str,
) -> list[Layer]:
    from nexusai.modules.mail import accounts

    config = ctx.config
    account = account or accounts.current_account(config)
    is_mail = agent == mail_agent.AGENT
    engine = semantic.engine()
    selected_memory = memory.relevant(
        config.home,
        agent,
        task_text,
        config.agent.memory_max_chars,
        include_learned=False,
        # Looked up, not called, here: the index can be closing while Home switches.
        similar=getattr(engine, "similarity", None),
    )
    layers = prompts_builder.build_layers(
        config,
        agent,
        memory=selected_memory,
        capabilities=capabilities,
        about=about_person(ctx),
        corrections=feedback.layer(ctx.bus.db, account) if is_mail else "",
        brief_wishes=feedback.brief_layer(ctx.bus.db) if agent == "daily-prep" else "",
        mailbox=signals.mailbox_layer(ctx, account) if is_mail else "",
        db=ctx.bus.db,
        skills=skills.index(ctx, agent, task_text),
        tools=tools,
        waiting=_waiting(ctx, agent),
        **values,
    )

    if agent == "daily-prep":
        layers.append(Layer("The brief on Today now", briefs.current_layer(ctx)))
    learned = facts.layer(
        ctx, account, task_text, max(0, config.agent.memory_max_chars - len(selected_memory))
    )
    if learned:
        layers.append(Layer("Scoped facts", learned))
    instructions = personalization.layer(
        ctx, agent, task_text, account, exclude_preference, senders=senders
    )
    if instructions:
        layers.append(Layer("Approved preferences", instructions))
    return layers


def _waiting(ctx: Context, agent: str) -> dict[str, str]:
    """The agents this one may hand work to that can't work now, and why."""
    from nexusai.modules.agent import cards
    from nexusai.modules.agent import tools as agent_tools

    me = cards.card(ctx.bus.db, agent)
    found = {
        other: agent_tools.waiting_reason(ctx, cards.engine(ctx.bus.db, other))
        for other in (me.may_assign_to if me is not None else ())
    }
    return {other: reason for other, reason in found.items() if reason}


def _notes(ctx: Context) -> list[LearnedNote]:
    notes: list[LearnedNote] = [
        LearnedNote(line=line, text=line.lstrip("- "), section="", thread=None, confirmed=True)
        for line in memory.confirmed(ctx.config.home).splitlines()
        if line.strip()
    ]
    facts.sync(ctx)
    for row in ctx.bus.db.fetch_all(
        "SELECT * FROM learned_facts WHERE status IN ('inferred','confirmed') ORDER BY status='confirmed' DESC,seen_at DESC"
    ):
        notes.append(
            LearnedNote(
                line=row["line"],
                text=row["text"],
                section="",
                thread=row["thread"],
                confirmed=row["status"] == "confirmed",
                account=row["account"],
                seen_at=row["seen_at"],
                expires_at=row["expires_at"],
                revision=row["revision"],
            )
        )
    return notes


def _shown(layers: list[Layer]) -> list[KnowledgeLayer]:
    return [
        KnowledgeLayer(name=layer.name, text=layer.text, trust=TRUST.get(layer.name, "built-in"))
        for layer in layers
    ]


def view(ctx: Context) -> AgentKnowledge:
    db = ctx.bus.db
    # The same layers as a real run, with no email in hand, and the whole of what's kept.
    layers = layers_for(ctx, mail_agent.AGENT, "", "", scratch="your scratch folder")
    judged = db.fetch_all("SELECT COUNT(*) AS n FROM triage_runs WHERE status = 'done'")[0]["n"]
    done, total = mail_agent.learning_progress(ctx)
    return AgentKnowledge(
        brief_reactions=feedback.brief_reactions(db),
        layers=_shown(layers),
        notes=_notes(ctx),
        corrections=feedback.recent(db),
        contacts=signals.contacts(ctx),
        judged=judged,
        learning_state=mail_agent.learning_state(ctx),
        learning_done=done,
        learning_total=total,
        conversations_unread=mail_agent.conversations_not_read(ctx),
    )


def preview(ctx: Context, thread: int) -> MailPreview:
    """Exactly what the model would be sent for this conversation, masked as it would be going
    out. Calls no model."""
    subject, _, task = mail_agent.task_for(ctx, thread)
    source = ctx.bus.db.fetch_all("SELECT account FROM threads WHERE id=?", (thread,))
    from nexusai.modules.agent import tools

    layers = layers_for(
        ctx,
        mail_agent.AGENT,
        f"{subject}\n{task}",
        "",
        # What a judging run has, so the preview leaves out the same sections.
        tools=tools.TRIAGE_TOOLS,
        scratch="your scratch folder",
        account=source[0]["account"] if source else None,
        senders=sender_scope(ctx, [thread]),
    )
    masking = DataGuard(ctx.bus.db, guards.load_rules(ctx.config.home))
    masked = [Layer(layer.name, masking.mask(layer.text)) for layer in layers]
    return MailPreview(
        layers=_shown(masked),
        given=masking.mask(task),
        instruction=mail_agent.live_instruction(),
        approx_tokens=_tokens(layers, task),
    )


def agent_preview(ctx: Context, agent: str, text: str) -> MailPreview:
    """What the brief writer's morning run, or Posty given this message, would be sent, with
    the tools such a run starts with. Calls no model."""
    from nexusai.modules.agent import cards, tools

    task = mail_agent.brief_task(ctx) if agent == "daily-prep" else ""
    message = text or (
        "Write my morning brief from what's on my plate." if agent == "daily-prep" else ""
    )
    engine = cards.engine(ctx.bus.db, agent)
    shown = tools.shown_for(engine, False)
    allowed = tools.allowed_for(engine, "schedule" if agent == "daily-prep" else "person", False)
    starting = shown or allowed
    layers = layers_for(
        ctx,
        agent,
        f"{message}\n{task}",
        "",
        tools=sorted(starting) if starting is not None else None,
        scratch="your scratch folder",
    )
    masking = DataGuard(ctx.bus.db, guards.load_rules(ctx.config.home))
    masked = [Layer(layer.name, masking.mask(layer.text)) for layer in layers]
    return MailPreview(
        layers=_shown(masked),
        given=masking.mask(f"{message}\n\n{task}".strip()),
        instruction="",
        approx_tokens=_tokens(layers, f"{message}\n{task}"),
    )


def _tokens(layers: list[Any], task: str) -> int:
    return (sum(len(layer.text) for layer in layers) + len(task)) // CHARS_PER_TOKEN
