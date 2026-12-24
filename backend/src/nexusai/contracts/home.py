from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

HomeState = Literal["ready", "unset", "missing", "locked", "damaged", "no_space", "update_failed"]


class HomeStatus(BaseModel):
    state: HomeState
    path: str | None = None
    default_path: str
    message: str | None = None
    # The default agent's name, from its card, so setup can greet the person before a Home exists.
    lead_name: str = ""


class CheckHome(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str = Field(min_length=1, max_length=4096)


class HomeCheck(BaseModel):
    """Problems block the choice. Warnings only inform it."""

    path: str
    ok: bool
    problems: list[str]
    warnings: list[str]
    free_bytes: int | None = None
    is_existing_home: bool = False


class ChooseHome(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str = Field(min_length=1, max_length=4096)
    must_exist: bool = False


class BrowseFolders(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str | None = Field(default=None, max_length=4096)
    extension: str | None = Field(default=None, pattern=r"^[a-z0-9]+$", max_length=16)


class FolderListing(BaseModel):
    path: str
    parent: str | None
    folders: list[str]
    files: list[str] = Field(default_factory=list)
    # Other drives to go to, on Windows.
    drives: list[str] = Field(default_factory=list)
    # Why this folder couldn't be read. It still lists, so there's always a way back out.
    problem: str | None = None


class CreateFolder(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str = Field(min_length=1, max_length=4096)
    name: str = Field(min_length=1, max_length=255)


class UnlockHome(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recovery_key: str = Field(min_length=1, max_length=200)


class RecoveryKeyView(BaseModel):
    """Only a key the person hasn't confirmed saving. Afterwards it can't be shown again."""

    pending: str | None = None


class ResetHome(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Typed by the person. It can't be undone, so nothing else starts it.
    confirm: str = Field(max_length=16)
    keep_models: bool = True


class BackupRow(BaseModel):
    name: str
    reason: str
    time: str
    size: int


class BackupList(BaseModel):
    backups: list[BackupRow]


class RestoreBackup(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)
