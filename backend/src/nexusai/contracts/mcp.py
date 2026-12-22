"""NexusAI as an MCP server: which other agents may connect, and what each may read."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

DaysBack = Literal[30, 90, 365]
FolderNames = list[str]
MOST_FOLDERS = 200


class McpConnection(BaseModel):
    """Never carries its key: only a hash is kept."""

    id: int
    name: str
    on: bool
    # Everything Posty reads, new folders included. Off, only `folders`.
    all_read: bool
    folders: FolderNames
    # Kept private folders shared by name.
    kept_folders: FolderNames
    # None is everything.
    days: DaysBack | None
    attachments: bool
    created: str
    last_used: str | None


class McpConnections(BaseModel):
    connections: list[McpConnection]


class ListMcpConnections(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AddMcpConnection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=64)
    # None is everything Posty reads.
    folders: FolderNames | None = Field(default=None, max_length=MOST_FOLDERS)
    kept_folders: FolderNames = Field(default_factory=list, max_length=MOST_FOLDERS)
    days: DaysBack | None = None
    attachments: bool = False


class McpConnectionAdded(BaseModel):
    connection: McpConnection
    # Shown this once. It can't be read back.
    key: str


class UpdateMcpConnection(BaseModel):
    """Changes only what's given."""

    model_config = ConfigDict(extra="forbid")

    id: int
    name: str | None = Field(default=None, min_length=1, max_length=64)
    on: bool | None = None
    folders: FolderNames | None = Field(default=None, max_length=MOST_FOLDERS)
    kept_folders: FolderNames | None = Field(default=None, max_length=MOST_FOLDERS)
    days: DaysBack | None = None
    attachments: bool | None = None


class RemoveMcpConnection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int


class ListMcpCalls(BaseModel):
    model_config = ConfigDict(extra="forbid")

    connection: int | None = None
    limit: int = Field(default=50, ge=1, le=500)


class McpCall(BaseModel):
    """One call, and never the text of any mail."""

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


class McpAnswer(BaseModel):
    text: str
    is_error: bool = False
