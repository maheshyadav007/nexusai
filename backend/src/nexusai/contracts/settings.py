from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Density = Literal["compact", "comfortable", "spacious"]
TextSize = Literal["small", "medium", "large"]
Tone = Literal["formal", "friendly", "brief"]
# A colour from the theme files' accent list. The frontend owns the list, so any id is
# accepted here.
Accent = Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]+$", max_length=32)]
# A heading and reading font pair; the fonts themselves are in the frontend's font catalog.
Font = Literal["soft", "bookish", "crisp", "plain", "reading", "warm", "one"]
# The font Posty's brief is written in, like a letter; the fonts are in the frontend's catalog.
LetterFont = Literal["playpen", "kalam", "book", "shantell", "merienda", "cormorant", "fraunces"]
DefaultScreen = Literal["today", "inbox"]
DateFormat = Literal["system", "day-month", "month-day", "iso"]
RemoteImages = Literal["load", "block"]
TimeFormat = Literal["system", "12", "24"]
# What the Priority view brings in. Mail in a closed matter stays out whatever is chosen.
# The default is in defaults.toml; this copy is what SQL falls back on before anything is saved.
PriorityShow = Literal["waiting_on_you", "waiting_on_others", "important", "folders", "unfiled"]
PRIORITY_SHOWS_DEFAULT: tuple[PriorityShow, ...] = (
    "waiting_on_you",
    "waiting_on_others",
    "important",
)
THEME_ID_PATTERN = r"^[a-z0-9-]+$"


class Settings(BaseModel):
    theme: str = Field(pattern=THEME_ID_PATTERN, max_length=64)
    density: Density
    text_size: TextSize
    accent: Accent
    font: Font
    letter_font: LetterFont
    default_screen: DefaultScreen
    date_format: DateFormat
    time_format: TimeFormat
    remote_images: RemoteImages
    sound_muted: bool
    # Kinds of notification that make no sound.
    sound_off: list[str]
    priority_shows: list[PriorityShow]
    # Off, what's for building and checking the app is hidden (logs, the agent map, /prompt).
    developer_options: bool = False
    # When nothing runs, the island types what Posty is up to ("Posty is doodling"). Off, it says
    # "All quiet" and stays still (2026-12-01).
    island_words: bool = True


class GetSettings(BaseModel):
    pass


class UpdateSettings(BaseModel):
    """Only the fields present are changed."""

    model_config = ConfigDict(extra="forbid")

    theme: str | None = Field(default=None, pattern=THEME_ID_PATTERN, max_length=64)
    density: Density | None = None
    text_size: TextSize | None = None
    accent: Accent | None = None
    font: Font | None = None
    letter_font: LetterFont | None = None
    default_screen: DefaultScreen | None = None
    date_format: DateFormat | None = None
    time_format: TimeFormat | None = None
    remote_images: RemoteImages | None = None
    sound_muted: bool | None = None
    developer_options: bool | None = None
    island_words: bool | None = None
    sound_off: list[str] | None = None
    priority_shows: list[PriorityShow] | None = None


class Profile(BaseModel):
    name: str = Field(default="", max_length=200)
    role: str = Field(default="", max_length=200)
    signature: str = Field(default="", max_length=2000)
    tone: Tone = "friendly"
    vips: str = Field(default="", max_length=4000)
    about: str = Field(default="", max_length=8000)


class GetProfile(BaseModel):
    pass


class ProfileChanged(BaseModel):
    """Which fields changed, not what they now say."""

    fields: list[str]


class GetSidebar(BaseModel):
    pass


class ResetSidebar(BaseModel):
    pass


class SidebarLayout(BaseModel):
    """Order and visibility only. Unknown or missing IDs are ignored, so updates add new items."""

    model_config = ConfigDict(extra="forbid")

    sections: list[str] = Field(default_factory=list, max_length=64)
    items: dict[str, list[str]] = Field(default_factory=dict)
    hidden: list[str] = Field(default_factory=list, max_length=256)


class SidebarChanged(BaseModel):
    reset: bool


class SettingsChanged(BaseModel):
    changed: dict[str, str | bool | list[str]]
