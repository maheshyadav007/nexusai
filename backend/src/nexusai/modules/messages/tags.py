"""Tags decided at ingest, without a model (SUBAGENTS_RESEARCH_MESSAGES_PLAN C4).

- from_me: the sender is the person, by the source's identity, whatever the plugin said. What
  NexusAI sent for them is theirs too, and gets no other tag, whoever its sender seems to be.
- mentions_posty: the person wrote an agent's @handle at the start; in a `bot` room, everything
  the person writes. With exact identities (Matrix): a structured mention of an agent id, or one
  of the source's trigger words ("@posty", "posty") at the start. Only the person's own messages:
  someone else's "@posty" is for their own Posty, never this one.
- mentions_me: someone else names the person: a resolved mention of their id, or one of their
  names, handles or addresses in the text. With exact identities only the id counts, except in
  a DM: there "@" and one of their names or ids from the mention list (not "Not you") is them,
  as only two people are in it. A plain name ("thanks Mahesh") isn't.
- mentions_my_team: someone else names one of their teams (a name on the Reach list that isn't
  the person's own).
- mentions_all: @all, @here, @everyone.
"""

import re
from dataclasses import dataclass

from nexusai.contracts.mail import MailMe
from nexusai.contracts.messages import IngestMessage, MessageSource, RoomKind, Tag
from nexusai.modules.mail import mentions

# "@posty", "@research" at the very start, as the chat's router reads it.
AT_START = re.compile(r"^\s*@([a-z][a-z0-9-]{1,40})\b", re.IGNORECASE)
# The source's trigger words when the person hasn't set any (Settings › Messenger).
POSTY_WORDS = ("@posty", "posty")
EVERYONE = re.compile(r"(?<![\w.])@(all|here|everyone|channel)\b", re.IGNORECASE)


@dataclass(frozen=True)
class Who:
    """Who the person is in one source: their ids and the words that name them or their teams."""

    ids: frozenset[str]
    own_words: tuple[str, ...]
    team_words: tuple[str, ...]
    me: MailMe | None
    exact: bool = False
    agent_ids: frozenset[str] = frozenset()
    agent_words: tuple[str, ...] = ()
    # Exact identities, in a DM: "@" + a name or id from the mention list.
    dm_words: tuple[str, ...] = ()


def says_first(text: str, words: tuple[str, ...]) -> bool:
    """One of the words starts the text as a word of its own ("posty," yes, "postyard" no)."""
    return any(
        re.match(rf"\s*{re.escape(word)}(?![\w-])", text, re.IGNORECASE) for word in words if word
    )


def who(source: MessageSource, me: MailMe | None) -> Who:
    identity = source.identity
    if source.settings.get("identity_mode") == "exact":
        local = identity.person_id.split(":", 1)[0].lstrip("@")
        named = {identity.display_name, local}
        first = identity.display_name.split()[0] if identity.display_name.split() else ""
        named.add(first)
        if me is not None:
            named |= set(me.ids)
            shown = identity.display_name.casefold()
            # Team names on the Reach list aren't the person.
            named |= {
                name
                for name in me.names
                if not shown or name.casefold() in shown or shown in name.casefold()
            }
        return Who(
            frozenset({identity.person_id}),
            (),
            (),
            me,
            True,
            frozenset(source.settings.get("agent_user_ids", [])),
            tuple(source.settings.get("posty_words", POSTY_WORDS)),
            tuple(sorted(f"@{word.lstrip('@')}" for word in named if word.strip())),
        )
    ids = {identity.person_id, identity.email, identity.phone, *identity.handles} - {""}
    own: set[str] = {identity.display_name, *identity.handles, identity.email} - {""}
    own |= {f"@{handle.lstrip('@')}" for handle in identity.handles if handle}
    first = identity.display_name.split()[0] if identity.display_name.split() else ""
    if first:
        own.add(first)
    team: set[str] = set()
    if me is not None:
        own |= {*me.addresses, *me.ids} - {""}
        shown = identity.display_name.casefold()
        for name in me.names:
            # The person's own names are in their display name ("Mahesh", "Mahesh Yadav"); the
            # rest of the Reach list is their teams' names ("PLM team").
            if not shown or name.casefold() in shown or shown in name.casefold():
                own.add(name)
            else:
                team.add(name)
    return Who(frozenset(ids), tuple(sorted(own - {""})), tuple(sorted(team - {""})), me)


def from_person(message: IngestMessage, person: Who) -> bool:
    """Whether its sender is the person, by the source's identity."""
    handle = message.sender.handle
    return message.sender.source_person_id in person.ids or (
        not person.exact and handle != "" and handle in person.ids
    )


def tags_for(
    message: IngestMessage,
    room_kind: RoomKind,
    person: Who,
    agent_handles: set[str],
    own_send: bool = False,
    answers: str | None = None,
) -> list[Tag]:
    """`own_send`: NexusAI sent it (echoes.py). It's a reply of its own, never an ask or a
    mention: in a bot room it would otherwise answer itself forever.

    `answers`: what this message replies to, when it's the person's: "posty" (Posty sent it for
    them) or "me". A reply to Posty's message calls Posty; a reply to the person's mentions them."""
    if own_send:
        return ["from_me"]
    found: list[Tag] = []
    from_me = from_person(message, person)
    if message.kind == "system" or message.deleted_at:
        return ["from_me"] if from_me else []
    text = message.text or ""
    if from_me:
        found.append("from_me")
        start = AT_START.match(text)
        named_agent = (
            bool({ref.source_person_id for ref in message.mentions} & person.agent_ids)
            or says_first(text, person.agent_words)
            if person.exact
            else bool(start and start.group(1).casefold() in agent_handles)
        )
        if room_kind == "bot" or named_agent or answers == "posty":
            found.append("mentions_posty")
        return found
    resolved = {ref.source_person_id for ref in message.mentions} | {
        ref.handle for ref in message.mentions if ref.handle and not person.exact
    }
    if (
        resolved & person.ids
        or answers is not None
        or (not person.exact and mentions.words_named(text, list(person.own_words), person.me))
        or (
            person.exact
            and room_kind == "direct"
            and mentions.words_named(text, list(person.dm_words), person.me)
        )
    ):
        found.append("mentions_me")
    elif room_kind == "direct" and not says_first(text, person.agent_words or POSTY_WORDS):
        # "@posty" from the other person is for their own, not a message to this one.
        found.append("to_me")
    groups = {group.casefold().lstrip("@") for group in message.mentioned_groups}
    if person.team_words and (
        groups & {word.casefold() for word in person.team_words}
        or mentions.words_named(text, list(person.team_words), person.me)
    ):
        found.append("mentions_my_team")
    if message.mentions_all or (not person.exact and EVERYONE.search(text)):
        found.append("mentions_all")
    return found
