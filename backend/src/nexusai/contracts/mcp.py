"""The Front desk, NexusAI's own MCP server: which agents may connect, and what each reads."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

DaysBack = Literal[30, 90, 365]
FolderNames = list[str]
Place = Literal["sent", "archive", "drafts", "spam", "trash"]
MOST_FOLDERS = 200


class McpConnection(BaseModel):
    """Never carries its key: only `McpSetup` does."""

    id: int
    name: str
    # Whether its setup was ever given out. Before that it has no key, so nothing can use it.
    connected: bool
    on: bool
    # What it may use. With mail off, the limits below still decide which tasks it sees.
    mail: bool
    tasks: bool
    # Everything Posty reads, new folders included. Off, only `folders`.
    all_read: bool
    folders: FolderNames
    # The same for Kept private.
    all_kept: bool
    kept_folders: FolderNames
    places: list[Place]
    # None is everything.
    days: DaysBack | None
    attachments: bool
    # Whether other machines may use it, over HTTP. Off, only this computer.
    network: bool
    created: str
    last_used: str | None
    # Why it can't connect, and what to do.
    problem: str | None = None


class McpConnections(BaseModel):
    connections: list[McpConnection]


class ListMcpConnections(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AddMcpConnection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=64)
    mail: bool = True
    tasks: bool = True
    # Everything Posty reads, unless folders are given instead.
    all_read: bool | None = None
    folders: FolderNames = Field(default_factory=list, max_length=MOST_FOLDERS)
    all_kept: bool = False
    kept_folders: FolderNames = Field(default_factory=list, max_length=MOST_FOLDERS)
    places: list[Place] = Field(default_factory=list)
    days: DaysBack | None = None
    attachments: bool = False
    network: bool = False


class McpConnectionAdded(BaseModel):
    connection: McpConnection
    key: str
    # What to paste into the other agent for stdio, the key in it.
    setup: str


class GetMcpSetup(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int


class McpSetup(BaseModel):
    """What to paste into the other agent, by how it connects."""

    # None when it has none yet, or got it before keys were kept and hasn't been used since. The
    # lines then have dots in its place.
    key: str | None
    stdio: str
    http: str


class PrepareMcpConnection(BaseModel):
    """One more to set up, with the usual limits and a name of its own to change."""

    model_config = ConfigDict(extra="forbid")


class ConnectMcpConnection(BaseModel):
    """Gives one that has no key its key."""

    model_config = ConfigDict(extra="forbid")

    id: int
    # A new key for one that has a key. The setup it was given stops working.
    replace: bool = False


class UpdateMcpConnection(BaseModel):
    """Changes only what's given. Folders and the whole of their side replace each other."""

    model_config = ConfigDict(extra="forbid")

    id: int
    name: str | None = Field(default=None, min_length=1, max_length=64)
    on: bool | None = None
    mail: bool | None = None
    tasks: bool | None = None
    all_read: bool | None = None
    folders: FolderNames | None = Field(default=None, max_length=MOST_FOLDERS)
    all_kept: bool | None = None
    kept_folders: FolderNames | None = Field(default=None, max_length=MOST_FOLDERS)
    places: list[Place] | None = None
    days: DaysBack | None = None
    attachments: bool | None = None
    network: bool | None = None


class RemoveMcpConnection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int


class ListMcpCalls(BaseModel):
    model_config = ConfigDict(extra="forbid")

    connection: int | None = None
    limit: int = Field(default=50, ge=1, le=500)


class McpCall(BaseModel):
    """One call, and never the text of any mail or task."""

    id: int
    connection: int
    # As it was then, so it still reads right once the connection is gone.
    name: str
    time: str
    tool: str
    asked: str
    results: int
    # The conversations it opened.
    opened: list[int]
    # The first one's subject as it is now, for the person's own screen. It isn't in the log.
    subject: str | None = None
    error: str | None


class McpCalls(BaseModel):
    calls: list[McpCall]


class McpTool(BaseModel):
    name: str
    description: str
    parameters: dict[str, Any]


class McpTools(BaseModel):
    tools: list[McpTool]


class CallMcpTool(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(max_length=64)
    arguments: dict[str, Any] = Field(default_factory=dict)


class McpPicture(BaseModel):
    mime: str
    # Base64.
    data: str


class McpAnswer(BaseModel):
    text: str
    is_error: bool = False
    # Pages and pictures the answer shows.
    pictures: list[McpPicture] = Field(default_factory=list)
