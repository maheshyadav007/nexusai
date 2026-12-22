"""Finds, checks and creates the NexusAI Home, and keeps file access inside its rules."""

import json
import os
import shutil
import sys
import tempfile
import uuid
from pathlib import Path

import psutil

from nexusai.contracts.home import FolderListing, HomeCheck
from nexusai.kernel.files import remove_tree, replace_file

FORMAT_VERSION = 1
# messages: what messenger plugins hand in (inbox/) and what goes out to them (outbox/).
SUBFOLDERS = (
    "system",
    "prompts",
    "memory",
    "documents",
    "artifacts",
    "scratch",
    "skills",
    "messages",
    "messengers",
)
NETWORK_FILESYSTEMS = {"nfs", "nfs4", "smbfs", "smb", "cifs", "afpfs", "webdav", "fuse.sshfs"}
CLOUD_MARKERS = (
    "Mobile Documents",
    "CloudStorage",
    "OneDrive",
    "Dropbox",
    "Google Drive",
    "iCloud",
)
# Folders iCloud and OneDrive often sync without the path saying so.
OFTEN_SYNCED = ("Desktop", "Documents")
# The agent's file tools reach only these. system/ goes through app tools alone.
AGENT_WRITABLE = ("scratch", "memory", "documents", "artifacts")
# Skills are read by agents and changed only by the person approving them.
AGENT_READABLE = (*AGENT_WRITABLE, "prompts", "skills")


class HomeError(Exception):
    """The message is shown to the user."""


class PathNotAllowed(Exception):
    pass


# The port the running app answers on.
PORT_FILE = "backend-port"


def app_data_dir() -> Path:
    if override := os.environ.get("NEXUSAI_APP_DATA"):
        return Path(override)
    if sys.platform == "win32":
        return Path(os.environ["APPDATA"]) / "NexusAI"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "NexusAI"
    return Path.home() / ".config" / "nexusai"


def default_home() -> Path:
    return Path.home() / "NexusAI"


def read_pointer(data_dir: Path) -> Path | None:
    try:
        return Path(
            json.loads((data_dir / "home-pointer.json").read_text(encoding="utf-8"))["path"]
        )
    except OSError, ValueError, KeyError, TypeError:
        return None


def write_pointer(data_dir: Path, home: Path) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    temporary = data_dir / "home-pointer.json.tmp"
    temporary.write_text(json.dumps({"path": str(home)}), encoding="utf-8")
    replace_file(temporary, data_dir / "home-pointer.json")


def remove_pointer(data_dir: Path) -> None:
    (data_dir / "home-pointer.json").unlink(missing_ok=True)


def wipe(home: Path, *, keep_models: bool) -> None:
    """Only what NexusAI made. Anything else someone keeps in this folder stays where it is.

    Links are removed rather than followed, so nothing outside Home can be touched.
    """
    for name in SUBFOLDERS:
        folder = home / name
        if folder.is_symlink():
            folder.unlink()
        elif folder.is_dir():
            if name == "system" and keep_models:
                _wipe_except(folder, "models")
            else:
                remove_tree(folder)
    (home / "home.json").unlink(missing_ok=True)


def _wipe_except(folder: Path, kept: str) -> None:
    for path in folder.iterdir():
        if path.name == kept and not path.is_symlink():
            continue
        if path.is_dir() and not path.is_symlink():
            remove_tree(path)
        else:
            path.unlink()


def is_home(path: Path) -> bool:
    try:
        return (
            int(json.loads((path / "home.json").read_text(encoding="utf-8"))["format_version"]) >= 1
        )
    except OSError, ValueError, KeyError, TypeError:
        return False


def too_new(path: Path) -> bool:
    try:
        return (
            int(json.loads((path / "home.json").read_text(encoding="utf-8"))["format_version"])
            > FORMAT_VERSION
        )
    except OSError, ValueError, KeyError, TypeError:
        return False


def normalize(path: str) -> Path:
    try:
        return Path(path).expanduser().resolve()
    except (OSError, RuntimeError, ValueError) as error:
        raise HomeError("That isn't a folder path.") from error


def _is_dir(path: Path) -> bool:
    """Looking inside a locked folder raises an error, rather than saying it isn't there."""
    try:
        return path.is_dir()
    except OSError:
        return False


def _exists(path: Path) -> bool:
    try:
        return path.exists()
    except OSError:
        return False


def _nearest_existing(path: Path) -> Path:
    current = path
    while not _exists(current) and current != current.parent:
        current = current.parent
    return current


def _sendable(name: str) -> bool:
    """Linux allows names that aren't valid text, and those can't reach the browser."""
    try:
        name.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _is_network_path(path: Path) -> bool:
    if str(path).startswith("\\\\"):
        return True
    best, kind = "", ""
    for partition in psutil.disk_partitions(all=True):
        mount = partition.mountpoint
        if str(path).lower().startswith(mount.lower()) and len(mount) > len(best):
            # A mapped drive on Windows reports its real filesystem, and "remote" among its options.
            remote = "remote" in partition.opts.lower()
            best, kind = mount, "smb" if remote else partition.fstype.lower()
    return kind in NETWORK_FILESYSTEMS


def _can_write(folder: Path) -> bool:
    try:
        with tempfile.TemporaryFile(dir=folder):
            return True
    except OSError:
        return False


def check_folder(raw: str, min_free_bytes: int) -> HomeCheck:
    try:
        path = normalize(raw)
    except HomeError as error:
        return HomeCheck(path=raw, ok=False, problems=[str(error)], warnings=[], free_bytes=None)
    problems: list[str] = []
    warnings: list[str] = []
    existing = _nearest_existing(path)
    free: int | None = None
    if not _is_dir(existing):
        problems.append("That path is a file, not a folder. Choose a folder.")
    elif _is_network_path(path):
        problems.append("That's a network drive. Choose a folder on this computer.")
    elif not _can_write(existing):
        problems.append("NexusAI can't write to that folder. Choose one you have access to.")
    try:
        free = shutil.disk_usage(existing).free if _is_dir(existing) else None
    except OSError:
        free = None
    if free is not None and free < min_free_bytes:
        gigabytes = min_free_bytes / 1024**3
        warnings.append(f"This drive has less than {gigabytes:.0f} GB free, and mail takes space.")
    if any(marker in path.parts or marker in str(path) for marker in CLOUD_MARKERS) or (
        path.is_relative_to(Path.home())
        and path != Path.home()
        and path.relative_to(Path.home()).parts[0] in OFTEN_SYNCED
    ):
        warnings.append(
            "This folder may sync to the cloud, which copies your mail off this computer"
            " and can damage the database."
        )
    home = is_home(path)
    if home and too_new(path):
        problems.append("That Home was made by a newer NexusAI. Update the app to open it.")
    try:
        has_files = not home and _is_dir(path) and any(path.iterdir())
    except OSError:
        has_files = False
        if not problems:
            problems.append("NexusAI can't read that folder. Choose one you have access to.")
    if has_files:
        warnings.append(
            "This folder already has files in it. NexusAI adds its folders beside them."
        )
    return HomeCheck(
        path=str(path),
        ok=not problems,
        problems=problems,
        warnings=warnings,
        free_bytes=free,
        is_existing_home=home,
    )


def create_home(path: Path) -> None:
    """Creates the layout, and leaves anything already there alone."""
    try:
        path.mkdir(parents=True, exist_ok=True)
        for folder in SUBFOLDERS:
            (path / folder).mkdir(exist_ok=True)
        marker = path / "home.json"
        if not marker.exists():
            marker.write_text(
                json.dumps({"format_version": FORMAT_VERSION, "id": uuid.uuid4().hex}, indent=2),
                encoding="utf-8",
            )
    except OSError as error:
        raise HomeError("Couldn't create the folder there. Choose another one.") from error


def _other_drives(path: Path) -> list[str]:
    """Going up stops at C:\\ on Windows, so the other drives need their own way in."""
    if sys.platform != "win32":
        return []
    mounts = [
        part.mountpoint for part in psutil.disk_partitions(all=False) if "cdrom" not in part.opts
    ]
    return [mount for mount in mounts if mount.lower() != path.anchor.lower()]


def _kind(entry: os.DirEntry[str]) -> str | None:
    """One unreadable entry shouldn't hide everything else in the folder."""
    try:
        return "folder" if entry.is_dir() else "file" if entry.is_file() else None
    except OSError:
        return None


def browse(raw: str | None, extension: str | None = None) -> FolderListing:
    path = normalize(raw) if raw else Path("~").expanduser()
    if not _is_dir(path):
        path = _nearest_existing(path)
    if not _sendable(str(path)):
        path = Path("~").expanduser()
    folders: list[str] = []
    files: list[str] = []
    problem = None
    wanted = f".{extension}" if extension else None
    try:
        with os.scandir(path) as found:
            for entry in found:
                if entry.name.startswith(".") or not _sendable(entry.name):
                    continue
                kind = _kind(entry)
                if kind == "folder":
                    folders.append(entry.name)
                elif kind == "file" and wanted and entry.name.lower().endswith(wanted):
                    files.append(entry.name)
    except OSError:
        problem = "You don't have permission to open this folder. Go up, or choose another one."
    return FolderListing(
        path=str(path),
        parent=None if path.parent == path else str(path.parent),
        folders=sorted(folders, key=str.lower),
        files=sorted(files, key=str.lower),
        drives=_other_drives(path),
        problem=problem,
    )


def create_folder(parent: str, name: str) -> FolderListing:
    """One new folder, directly inside this one. A name can't lead anywhere else."""
    clean = name.strip()
    if clean in {"", ".", ".."} or any(mark in clean for mark in ("/", "\\", "\0")):
        raise HomeError("A folder name can't contain slashes.")
    target = normalize(parent) / clean
    try:
        target.mkdir(exist_ok=True)
    except FileExistsError as error:
        raise HomeError("There's already a file with that name here.") from error
    except PermissionError as error:
        raise HomeError("You don't have permission to create a folder here.") from error
    except OSError as error:
        raise HomeError(f"Couldn't create that folder: {error.strerror}") from error
    return browse(str(target))


def agent_path(home: Path, requested: str, *, write: bool) -> Path:
    """The real path an agent file tool may use, or PathNotAllowed.

    The path is fully resolved first, so `..` and symlinks can't lead out of the allowed folders.
    """
    root = home.resolve()
    candidate = Path(requested)
    target = (candidate if candidate.is_absolute() else root / candidate).resolve()
    allowed = AGENT_WRITABLE if write else AGENT_READABLE
    if any(target.is_relative_to(root / folder) for folder in allowed):
        return target
    action = "write to" if write else "read"
    raise PathNotAllowed(f"The agent isn't allowed to {action} {requested}.")


def scratch_folder(home: Path, task_id: str) -> Path:
    if not task_id.replace("-", "").isalnum():
        raise PathNotAllowed("That isn't a valid task ID.")
    folder = home / "scratch" / task_id
    folder.mkdir(parents=True, exist_ok=True)
    return folder
