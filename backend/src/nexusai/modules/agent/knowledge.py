"""Everything an agent is told about the person. The run and the page showing it use the same code."""

import hashlib
import json
import re
from collections.abc import Collection
from typing import Any

from nexusai.contracts.agent import AgentKnowledge, KnowledgeLayer, MailPreview
from nexusai.kernel.module import Context
from nexusai.modules.agent import (
    briefs,
    cards,
    feedback,
    mail_agent,
    memory_rows,
    prompts_builder,
    recall,
    signals,
    skills,
)
from nexusai.modules.agent import guard as guards
from nexusai.modules.agent.gateway import Layer
from nexusai.modules.agent.guard import DataGuard
from nexusai.modules.settings.module import load_profile

NOTE = re.compile(r"^- (?P<text>.*?)(?: \[mail:(?P<thread>\d+)\])?$")
CHARS_PER_TOKEN = 4
# What each layer is, in the order the model reads it, and how far to trust it.
TRUST = {
    "System prompt": "built-in",
    "Agent prompt": "built-in",
    "Know-how": "built-in",
    "Your instructions": "yours",
    "About the person": "yours",
    "What you corrected": "yours",
    "The brief on Today now": "mixed",
    "Your day": "mixed",
    "What the mailbox shows": "counted",
    "Memory": "yours",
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
        "agent": prompts_builder.agent_base(agent),
        "profile": about_person(ctx),
        "memory": memory_rows.signature(ctx, account),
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
    exclude_memory: int | None = None,
    senders: set[str] | None = None,
    tools: Collection[str] | None = None,
    recorded: dict[str, Any] | None = None,
    **values: str,
) -> list[Layer]:
    """`recorded`, when given, gets the rows pushed and cut, for the run's record (IL-7)."""
    from nexusai.modules.mail import accounts

    config = ctx.config
    account = account or accounts.current_account(config)
    # Fed by its file alone (IL-33): an agent the person made reads its template's file.
    own = cards.engine(ctx.bus.db, agent)
    context = recall.context_of(own)
    found = recall.recall(
        ctx, own, task_text, account=account, senders=senders, exclude=exclude_memory
    )
    instructions, known = memory_rows.parts(found.instructions, found.facts, recall.header(found))
    if not found.pushed and not found.cut:
        known = ""
    layers = prompts_builder.build_layers(
        config,
        agent,
        memory=known,
        instructions=instructions,
        capabilities=capabilities,
        about=about_person(ctx),
        corrections=feedback.layer(ctx.bus.db, account) if "corrections" in context else "",
        mailbox=signals.mailbox_layer(ctx, account) if "top-contacts" in context else "",
        brief_now=briefs.current_layer(ctx) if "brief-now" in context else "",
        know=prompts_builder.know_how() if "know-how" in context else "",
        context=context,
        db=ctx.bus.db,
        skills=skills.index(ctx, agent, task_text),
        tools=tools,
        waiting=_waiting(ctx, agent),
        **values,
    )
    record = recall.record(found)
    if recorded is not None:
        recorded.update(record)
    # The run's record keeps which rows it was pushed and which were cut (IL-7).
    if layers:
        layers[0] = Layer(layers[0].name, layers[0].text, record)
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
