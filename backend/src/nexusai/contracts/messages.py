"""Messages from any messenger (SUBAGENTS_RESEARCH_MESSAGES_PLAN Part C). Each messenger is a
source plugin that meets NexusAI only here: `messages.ingest` in, `messages.send` out. Every id is
namespaced by its source, and every record keeps `meta` for whatever a source has that isn't
modelled, so nothing a source sends is dropped."""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from nexusai.contracts.agent import SessionStatus

Transport = Literal["inbox", "push", "mcp"]
Capability = Literal[
    "threads",
    "replies",
    "edits",
    "deletes",
    "reactions",
    "read_receipts",
    "mentions",
    "polls",
    "attachments",
    "send",
]
RoomKind = Literal["direct", "group", "channel", "notice", "bot"]
MessageKind = Literal[
    "text",
    "file",
    "image",
    "video",
    "audio",
    "voice",
    "sticker",
    "poll",
    "call",
    "location",
    "contact",
    "system",
]
MessageFormat = Literal["plain", "html", "markdown"]
# Who may read a room: nobody but the person (off), an agent when the person asks there, or
# Posty working for them when they're tagged (later, C7).
# What Posty does when something wakes it in a chat: nothing, prepare and wait, or send.
Reply = Literal["off", "ask", "auto"]
ReplyWhere = Literal["nexusai", "source"]
Install = Literal["company", "personal"]
# to_me: a one-to-one message to the person that doesn't name them.
Tag = Literal[
    "from_me", "mentions_posty", "mentions_me", "to_me", "mentions_my_team", "mentions_all"
]
# Why a message only gets its tags, starting nothing and notifying nobody: it came with its
# source's first import, or it was sent too long ago.
Held = Literal["first_import", "old"]
ID = Field(min_length=1, max_length=300)


class SourceIdentity(BaseModel):
    """How the person is known in this source. The core re-checks `from_me` against this,
    whatever a plugin says."""

    model_config = ConfigDict(extra="forbid")

    person_id: str = Field(default="", max_length=300)
    display_name: str = Field(default="", max_length=200)
    handles: list[str] = Field(default_factory=list, max_length=20)
    email: str = Field(default="", max_length=300)
    phone: str = Field(default="", max_length=40)


class MessageSource(BaseModel):
    """A source plugin's manifest: the `nexusai.messageSource` section of its plugin.json."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[a-z][a-z0-9-]{1,39}$")
    name: str = Field(min_length=1, max_length=100)
    transport: Transport
    capabilities: list[Capability] = Field(default_factory=list)
    identity: SourceIdentity = Field(default_factory=SourceIdentity)
    # How mentions are written there, for its mapper; shown on its page.
    mention_style: str = Field(default="@name", max_length=100)
    installs: list[Install] = Field(default_factory=lambda: list[Install](["personal"]))
    # Where Posty answers by default: in NexusAI, or sent into the room (only with `send`).
    reply_where: ReplyWhere = "nexusai"
    # Titled so the generated TypeScript name doesn't shadow the app's own Settings.
    settings: dict[str, Any] = Field(default_factory=dict, title="SourceSettings")


class PersonRef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_person_id: str = ID
    display_name: str = Field(default="", max_length=200)
    handle: str = Field(default="", max_length=200)


class MessagePerson(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_person_id: str = ID
    display_name: str = Field(default="", max_length=200)
    handle: str = Field(default="", max_length=200)
    email: str = Field(default="", max_length=300)
    phone: str = Field(default="", max_length=40)
    department: str = Field(default="", max_length=200)
    title: str = Field(default="", max_length=200)
    # What the plugin believes; the core decides from the source's identity.
    is_me: bool = False
    is_bot: bool = False
    meta: dict[str, Any] = Field(default_factory=dict)


class MessageRoom(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_room_id: str = ID
    name: str = Field(default="", max_length=300)
    kind: RoomKind = "group"
    members: list[PersonRef] = Field(default_factory=list, max_length=5000)
    topic: str = Field(default="", max_length=2000)
    created: str | None = None
    muted: bool = False
    archived: bool = False
    meta: dict[str, Any] = Field(default_factory=dict)


class Quoted(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_message_id: str = ID
    snippet: str = Field(default="", max_length=2000)


class Forwarded(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sender: PersonRef | None = None
    source_room_id: str | None = None
    sent_at: str | None = None


class Attachment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(default="", max_length=500)
    mime: str = Field(default="", max_length=200)
    size: int | None = Field(default=None, ge=0)
    url: str = Field(default="", max_length=4000)
    local_path: str = Field(default="", max_length=4000)
    thumbnail: str = Field(default="", max_length=4000)
    duration: float | None = Field(default=None, ge=0)


class Reaction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    emoji: str = Field(min_length=1, max_length=64)
    by: PersonRef


class LinkPreview(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: str = Field(max_length=4000)
    title: str = Field(default="", max_length=500)


class Poll(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(max_length=1000)
    options: list[str] = Field(default_factory=list, max_length=50)
    votes: dict[str, int] = Field(default_factory=dict)


class IngestMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Identity
    source_message_id: str = ID
    source_room_id: str = ID
    # Set by the sender for a message NexusAI sent, so the outbox knows it arrived.
    client_id: str | None = Field(default=None, max_length=300)
    # An edit counter or a hash: a new version updates the message and keeps the old text.
    version: str = Field(default="1", max_length=100)
    # Who and when
    sender: PersonRef
    sent_at: str = Field(min_length=1, max_length=64)
    edited_at: str | None = None
    deleted_at: str | None = None
    received_at: str | None = None
    # Content
    text: str = Field(default="", max_length=100_000)
    raw: str = Field(default="", max_length=200_000)
    format: MessageFormat = "plain"
    language: str = Field(default="", max_length=20)
    kind: MessageKind = "text"
    system_event: str | None = Field(default=None, max_length=100)
    # Structure
    reply_to: str | None = Field(default=None, max_length=300)
    thread_root: str | None = Field(default=None, max_length=300)
    quoted: Quoted | None = None
    forwarded_from: Forwarded | None = None
    pinned: bool = False
    # Mentions, already resolved by the mapper
    mentions: list[PersonRef] = Field(default_factory=list, max_length=500)
    mentions_all: bool = False
    mentioned_groups: list[str] = Field(default_factory=list, max_length=50)
    attachments: list[Attachment] = Field(default_factory=list, max_length=100)
    reactions: list[Reaction] = Field(default_factory=list, max_length=500)
    read_by_count: int | None = Field(default=None, ge=0)
    read_by_me: bool | None = None
    links: list[LinkPreview] = Field(default_factory=list, max_length=50)
    poll: Poll | None = None
    meta: dict[str, Any] = Field(default_factory=dict)


class IngestBatch(BaseModel):
    """What a source plugin hands NexusAI: as one inbox file (JSON), or one push call."""

    model_config = ConfigDict(extra="forbid")

    source: str = Field(pattern=r"^[a-z][a-z0-9-]{1,39}$")
    batch_id: str = Field(default="", max_length=200)
    # Part of the source's first import (its history): stored and tagged, and nothing more. What
    # was sent before the source was connected is treated so anyway.
    first_import: bool = False
    rooms: list[MessageRoom] = Field(default_factory=list, max_length=5000)
    people: list[MessagePerson] = Field(default_factory=list, max_length=20000)
    messages: list[IngestMessage] = Field(default_factory=list, max_length=20000)


class IngestResult(BaseModel):
    batch_id: str
    added: int
    updated: int
    unchanged: int
    deleted: int
    tagged: int
    mentions_me: int = 0
    mentions_posty: int = 0


class SaveMessageSource(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: MessageSource


class ForgetMessageSource(BaseModel):
    """Takes a source away with everything that came from it: its rooms, messages, people and
    outbox. For a messenger the person no longer uses, and for loading test data afresh."""

    model_config = ConfigDict(extra="forbid")

    source: str = Field(pattern=r"^[a-z][a-z0-9-]{1,39}$")


class MessageSourceList(BaseModel):
    sources: list[MessageSource]


class ListMessageSources(BaseModel):
    pass


class RoomPostyRules(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # In a one-to-one chat: when the other person writes.
    messaged: Reply = "off"
    # In a group: when someone mentions the person, or replies to them.
    tagged: Reply = "ask"
    # Anywhere: when the person calls Posty, or replies to what it sent for them.
    posty: Reply = "auto"


class RoomRow(BaseModel):
    id: int
    source: str
    source_name: str
    source_room_id: str
    name: str
    kind: RoomKind
    messages: int
    unread: int
    # Tags for the person or an agent not yet seen.
    tagged: int
    mentions_me: int = 0
    mentions_posty: int = 0
    last_at: str | None
    last_text: str | None
    pinned: bool
    # What starts Posty here: the room's own choice, else its messenger's defaults.
    posty: RoomPostyRules
    posty_custom: bool = False
    reply_where: ReplyWhere
    # The room set where answers go itself, instead of following its messenger.
    reply_custom: bool = False
    can_send: bool
    # The person can edit and delete what they wrote here (Matrix).
    can_change: bool = False
    # The messenger can send but this room won't let the person post (Matrix power levels).
    read_only: bool = False
    # A DM: the other person's id, so their card can open this room.
    person: str | None = None
    # What others' messages since the person last wrote in the room were about them: shown on its
    # row until they write there again, read or not.
    marks: list[Tag] = Field(default_factory=list)


class RoomList(BaseModel):
    rooms: list[RoomRow]


class ListRooms(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Pinned rooms plus this many of the most active.
    active: int = Field(default=10, ge=0, le=200)


class ShownMessage(BaseModel):
    id: int
    # Its place in the room by (sent_at, source id): late arrivals land in place.
    number: int
    source_message_id: str
    sender: str
    sender_id: str
    from_me: bool
    sent_at: str
    edited_at: str | None
    deleted: bool
    text: str
    kind: MessageKind
    reply_to: str | None
    thread_root: str | None
    tags: list[Tag]
    reactions: list[Reaction]
    attachments: list[Attachment]
    versions: int
    meta: dict[str, Any]
    # Read in NexusAI: the first one that isn't is where "New" goes when the room opens.
    seen: bool = True
    mentions: list[PersonRef] = Field(default_factory=list)


class RoomView(BaseModel):
    room: RoomRow
    members: list[PersonRef] = Field(default_factory=list)
    # What the source knows about each member (email, department, time zone...), for their card.
    people: list[MessagePerson] = Field(default_factory=list)
    topic: str = ""
    messages: list[ShownMessage]
    total: int
    # The number of the first message shown.
    first: int


class GetRoom(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int
    # The newest `limit` messages before this number, or the newest of all.
    before: int | None = Field(default=None, ge=1)
    limit: int = Field(default=200, ge=1, le=1000)
    # Also as far back as this message (its id), within the 1,000 newest: a to-do opens the one
    # that asked.
    reach: int | None = None


class MarkRoomRead(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int


class SetRoom(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int
    pinned: bool | None = None
    posty: RoomPostyRules | None = None
    reply_where: ReplyWhere | None = None
    # Back to following the messenger's defaults.
    reset: list[Literal["posty", "reply_where"]] = Field(default_factory=list)


class SendToRoom(BaseModel):
    """The person's own words into a chat, typed by them: no approval, they are theirs."""

    model_config = ConfigDict(extra="forbid")

    room: int
    text: str = Field(min_length=1, max_length=4000)
    # The message this answers.
    reply_to: int | None = None


class ForwardMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: int
    room: int
    line: str = Field(default="", max_length=2000)


class EditMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: int
    text: str = Field(min_length=1, max_length=4000)


class DeleteMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: int


class MessageDone(BaseModel):
    ok: bool = True


class SearchMessages(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=200)
    room: int | None = None
    limit: int = Field(default=50, ge=1, le=200)


class FoundMessage(BaseModel):
    room: int
    room_name: str
    message: ShownMessage


class FoundMessages(BaseModel):
    items: list[FoundMessage]


class OutgoingMessage(BaseModel):
    """A message NexusAI asks a source to send. Its plugin sends it, then ingests it back with
    `client_id` set to this id, which marks it sent."""

    id: str
    source: str
    source_room_id: str
    text: str
    reply_to: str | None = None
    # Who first wrote it, when the person forwarded a message.
    forwarded_from: str | None = None
    created: str
    status: Literal["waiting", "sent", "failed"] = "waiting"


class SendRoomMessage(BaseModel):
    """Only reached through an approved agent tool or the person's own action."""

    model_config = ConfigDict(extra="forbid")

    id: int
    text: str = Field(min_length=1, max_length=4000)
    reply_to: str | None = Field(default=None, max_length=300)


class OutboxList(BaseModel):
    items: list[OutgoingMessage]


class ListOutbox(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: str


class RoomSession(BaseModel):
    room: int
    session: str
    # An agent is working in the room's chat right now.
    running: bool = False
    status: SessionStatus | None = None
    # "Always allow" was chosen here: Posty sends into this chat without asking.
    always: bool = False


class AskBeforeSending(BaseModel):
    """Takes "Always allow" back for one chat."""

    model_config = ConfigDict(extra="forbid")

    id: int


class ListRoomSessions(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RoomSessionList(BaseModel):
    items: list[RoomSession]


class OpenRoomSession(BaseModel):
    """The room's chat with Posty, made the first time it's needed."""

    model_config = ConfigDict(extra="forbid")

    id: int


class MessageTagged(BaseModel):
    """Event payload: one tag on one message, decided at ingest without a model."""

    room: int
    message: int
    tag: Tag
    room_kind: RoomKind
    source: str
    sender: str
    text: str
    sent_at: str = ""
    held: Held | None = None
    # Others of the same room came with it and follow: they start together, with the last one.
    more: bool = False


class MessageSummary(BaseModel):
    mentions: int
    mentions_me: int
    mentions_posty: int


class GetMessageSummary(BaseModel):
    pass


class CustomRoom(BaseModel):
    id: int
    name: str


class FailedSend(BaseModel):
    id: str
    room: int
    room_name: str
    text: str
    created: str
    # The messenger took it but never showed it back in time, rather than refusing it.
    unconfirmed: bool = False


class Messenger(BaseModel):
    """Settings › Messenger: the Matrix source, its sending switches and its rooms' defaults."""

    source: str
    name: str
    person_id: str
    state: str
    error: str | None = None
    rooms: int
    send: bool
    posty_tag: bool
    # Words at the start of the person's own message that call their Posty.
    posty_words: list[str]
    defaults: RoomPostyRules
    custom_rooms: list[CustomRoom]
    failed: list[FailedSend]


class MessengerPage(BaseModel):
    messenger: Messenger | None = None


class GetMessenger(BaseModel):
    pass


class SetMessenger(BaseModel):
    """Only the fields present change."""

    model_config = ConfigDict(extra="forbid")

    source: str
    send: bool | None = None
    posty_tag: bool | None = None
    posty_words: list[Annotated[str, Field(min_length=2, max_length=40)]] | None = Field(
        default=None, max_length=10
    )
    defaults: RoomPostyRules | None = None


class RetrySend(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=64)
