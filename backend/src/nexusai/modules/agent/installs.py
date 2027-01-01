"""Installing plugins: skills and the MCP servers they need, from one folder, reviewed as one.

A plugin is read in Claude Code's layout (`plugin.json` at the root, in `.claude-plugin/` or in
`.codex-plugin/`; `skills/<name>/SKILL.md`; `.mcp.json` or `mcp.json`, or `mcpServers` in the
manifest). Nothing in it runs. Each skill becomes a skill proposal the person reads in full on the
Skills page; each remote MCP server is added as a connector when the person says so, with its tool
list checked as any connector's is. What would run code on this computer (local servers, hooks,
commands, binaries) is listed as not used here. Secrets never live in a plugin: a header written
out in it is refused, and `${user_config.KEY}` asks for the value when its servers are added.
See docs/PLUGINS_PLAN.md and docs/PLUGIN_FORMAT_PLAN.md.
"""

import hashlib
import io
import json
import re
import shlex
import shutil
import zipfile
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any, cast
from urllib.parse import urlparse

import httpx
import structlog
import yaml

from nexusai.contracts.agent import (
    BuiltInPlugin,
    BuiltInPlugins,
    InstalledPlugin,
    InstallResult,
    MarketplacePlugin,
    PluginAgent,
    PluginFile,
    PluginFiles,
    PluginList,
    PluginPart,
    PluginServer,
)
from nexusai.contracts.connectors import (
    AddConnector,
    ConnectorAction,
    Connectors,
    GetConnectors,
    SetConnectorEnabled,
)
from nexusai.kernel.database import Migration
from nexusai.kernel.module import CommandError, Context
from nexusai.modules.agent import plugins, skills
from nexusai.modules.connectors import module as connectors

MIGRATION = Migration(
    "agent_plugin_installs_001",
    """
CREATE TABLE plugin_installs (
  name TEXT PRIMARY KEY, display_name TEXT NOT NULL, version TEXT NOT NULL, description TEXT NOT NULL,
  source TEXT NOT NULL, skills TEXT NOT NULL, proposals TEXT NOT NULL, servers TEXT NOT NULL,
  connectors TEXT NOT NULL DEFAULT '[]', skipped TEXT NOT NULL, created TEXT NOT NULL);
""",
)
# Whether a plugin is on: its skills and servers go off and on together (2026-12-02).
ENABLED_MIGRATION = Migration(
    "agent_plugin_installs_003",
    "ALTER TABLE plugin_installs ADD COLUMN enabled INTEGER NOT NULL DEFAULT 1;",
)
# Everything a plugin brings, used or not, for its page (2026-12-02).
PARTS_MIGRATION = Migration(
    "agent_plugin_installs_002",
    "ALTER TABLE plugin_installs ADD COLUMN parts TEXT NOT NULL DEFAULT '[]';"
    "ALTER TABLE plugin_installs ADD COLUMN homepage TEXT NOT NULL DEFAULT '';",
)
log = structlog.get_logger()
MANIFESTS = ("plugin.json", ".claude-plugin/plugin.json", ".codex-plugin/plugin.json")
MCP_FILES = (".mcp.json", "mcp.json")
NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
# A value the plugin asks for, as Claude Code writes it: ${KEY}, ${user_config.KEY}, or with a
# default after ":-" (${KEY:-}), which makes it optional. It may sit inside a value ("Bearer ${KEY}").
SETTING = re.compile(r"\$\{(?:user_config\.)?([A-Za-z_][A-Za-z0-9_]*)(:-[^}]*)?\}")


def _filled(value: str, values: dict[str, str]) -> str:
    """A header value with what the person gave put in, and an optional value's default where they
    gave nothing."""
    return SETTING.sub(lambda m: values.get(m.group(1)) or (m.group(2) or ":-")[2:], value).strip()


# The transports in standard MCP settings, as NexusAI reaches them.
TRANSPORTS = {"http": "http", "streamable-http": "http", "streamablehttp": "http", "sse": "sse"}
MOST_TIMEOUT_SECONDS = 600
# Parts other tools' plugins carry that NexusAI doesn't run, by the folder or file they live in.
NOT_USED = {
    "commands": "Commands",
    "hooks": "Hooks",
    "bin": "Programs",
    "monitors": "Monitors",
    "output-styles": "Output styles",
    ".lsp.json": "Language servers",
}
MOST_FILES = 300
# A plugin's own files, all together. A bundled MCP server can be one large script (Glean's is
# 1.6 MB), so this is the plugin's total, never a per-file skill limit (2026-12-01).
MOST_BYTES = 3_000_000
# A GitHub repository comes down as one zip, holding every plugin of a marketplace.
MOST_ZIP_BYTES = 40_000_000
MARKETPLACE = ".claude-plugin/marketplace.json"
FETCH_SECONDS = 20


def _now() -> str:
    return datetime.now(UTC).isoformat()


# A plugin's own scripts can be any text: .mjs, .cjs, .ts, .toml (Glean's server starts from
# mcp/start.mjs, which wasn't kept, so it couldn't start; 2026-12-02). Every file that reads as text
# is kept; these, never text, aren't read at all.
BINARY_SUFFIXES = frozenset(
    {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".icns", ".bmp", ".pdf", ".zip", ".gz",
     ".tgz", ".tar", ".7z", ".woff", ".woff2", ".ttf", ".otf", ".eot", ".mp3", ".mp4", ".mov",
     ".wav", ".exe", ".dll", ".so", ".dylib", ".node", ".wasm", ".pyc", ".class", ".jar"}
)  # fmt: skip


def _text(path: str) -> bool:
    name = PurePosixPath(path)
    return name.suffix.lower() not in BINARY_SUFFIXES or name.name in MCP_FILES


def _from_zip(data: bytes, inside: str = "") -> dict[str, str]:
    """A zip's text files; with `inside`, only those under that folder, relative to it."""
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        names = [n for n in archive.namelist() if not n.endswith("/")]
        # A zip of a folder has the folder's name in front of everything.
        roots = {PurePosixPath(n).parts[0] for n in names if len(PurePosixPath(n).parts) > 1}
        strip = next(iter(roots)) if len(roots) == 1 and all("/" in n for n in names) else None
        prefix = f"{inside.strip('/')}/" if inside.strip("/") else ""
        found: dict[str, str] = {}
        total = 0
        for name in names:
            relative = name.split("/", 1)[1] if strip else name
            if prefix:
                if not relative.startswith(prefix):
                    continue
                relative = relative[len(prefix) :]
            if ".." in PurePosixPath(relative).parts or not _text(relative):
                continue
            size = archive.getinfo(name).file_size
            total += size
            if total > MOST_BYTES:
                raise CommandError(
                    "plugin.fetch", "That's larger than a plugin should be (3 MB of files).", 422
                )
            try:
                found[relative] = archive.read(name).decode("utf-8")
            except UnicodeDecodeError:
                continue
            if len(found) >= MOST_FILES:
                break
        return found


def _download(client: httpx.Client, url: str, most: int) -> bytes:
    response = client.get(url)
    if response.status_code != 200:
        raise CommandError(
            "plugin.fetch", f"{url} answered {response.status_code}, so nothing was fetched.", 422
        )
    if len(response.content) > most:
        raise CommandError("plugin.fetch", "That download is larger than a plugin should be.", 422)
    return response.content


def _from_github(
    client: httpx.Client, owner: str, repo: str, ref: str, path: str
) -> dict[str, str]:
    """The folder's files, from the repository as one zip: one request rather than one a file,
    which ran into GitHub's 60 an hour for a plugin like Glean's (2026-12-01)."""
    data = _download(
        client, f"https://api.github.com/repos/{owner}/{repo}/zipball/{ref}", MOST_ZIP_BYTES
    )
    try:
        return _from_zip(data, path)
    except CommandError:
        if path:
            raise
        # Too large as a whole: a marketplace lists its plugins, and each is read on its own.
        listed = _from_zip_file(data, MARKETPLACE)
        if listed is None:
            raise
        return {MARKETPLACE: listed}


def _from_zip_file(data: bytes, wanted: str) -> str | None:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for name in archive.namelist():
            if name.split("/", 1)[-1] == wanted:
                return archive.read(name).decode("utf-8", "replace")
    return None


def _from_folder(folder: Path) -> dict[str, str]:
    found: dict[str, str] = {}
    for path in sorted(folder.rglob("*")):
        if len(found) >= MOST_FILES:
            break
        relative = path.relative_to(folder).as_posix()
        if not path.is_file() or path.is_symlink() or not _text(relative):
            continue
        try:
            found[relative] = path.read_text("utf-8")
        except UnicodeDecodeError, OSError:
            continue
    return found


def fetch(source: str) -> dict[str, str]:
    """A plugin's text files from a GitHub folder, a zip address, a folder on this computer, or a
    single MCP settings file (.mcp.json or mcp.json, as other apps write them)."""
    text = source.strip()
    local = Path(text).expanduser()
    if text.startswith(("/", "~")) or (len(text) > 2 and text[1] == ":"):
        if local.is_file() and local.suffix.lower() == ".json":
            try:
                return {MCP_FILES[0]: local.read_text("utf-8")}
            except (UnicodeDecodeError, OSError) as error:
                raise CommandError("plugin.fetch", f"{text} can't be read.", 422) from error
        if not local.is_dir():
            raise CommandError(
                "plugin.fetch", f"There's no folder or settings file at {text}.", 422
            )
        return _from_folder(local)
    parsed = urlparse(text)
    if parsed.scheme != "https":
        raise CommandError(
            "plugin.fetch", "Give an https link (a GitHub folder or a zip) or a folder path.", 422
        )
    with httpx.Client(timeout=FETCH_SECONDS, follow_redirects=True) as client:
        parts = [part for part in parsed.path.split("/") if part]
        if parsed.netloc == "github.com" and len(parts) >= 2:
            owner, repo, *rest = parts
            ref, path = ("HEAD", "")
            if len(rest) >= 2 and rest[0] == "tree":
                ref, path = rest[1], "/".join(rest[2:])
            return _from_github(client, owner, repo, ref, path)
        response = skills._get(client, text)
        if len(response.content) > MOST_BYTES:
            raise CommandError("plugin.fetch", "That's larger than a plugin should be (3 MB).", 422)
        if response.content[:2] != b"PK":
            raise CommandError("plugin.fetch", "That link isn't a zip or a GitHub folder.", 422)
        return _from_zip(response.content)


def _slug(text: str) -> str:
    words = re.sub(r"[^a-z0-9]+", "-", text.casefold()).strip("-")
    return words[:64].strip("-") or "plugin"


def _manifest(files: dict[str, str], fallback: str = "") -> dict[str, Any]:
    for path in MANIFESTS:
        if path in files:
            try:
                found = json.loads(files[path])
            except json.JSONDecodeError as error:
                raise CommandError("plugin.invalid", f"{path} isn't valid JSON.", 422) from error
            if not isinstance(found, dict):
                raise CommandError("plugin.invalid", f"{path} isn't a JSON object.", 422)
            return found
    has_servers = any(path in files for path in MCP_FILES)
    has_skills = any(PurePosixPath(p).parts[:1] == ("skills",) for p in files)
    if (has_servers or has_skills) and fallback:
        # MCP settings or skills without a manifest, as many folders are: named after the folder.
        return {"name": _slug(fallback), "displayName": fallback}
    raise CommandError(
        "plugin.invalid",
        "It has no plugin.json, MCP settings (.mcp.json) or skills folder, so there's nothing to"
        " install. A skill alone is added as a skill.",
        422,
    )


def _servers(files: dict[str, str], manifest: dict[str, Any]) -> dict[str, Any]:
    found: dict[str, Any] = {}
    for path in MCP_FILES:
        if path in files:
            try:
                parsed = json.loads(files[path])
            except json.JSONDecodeError as error:
                raise CommandError("plugin.invalid", f"{path} isn't valid JSON.", 422) from error
            servers = parsed.get("mcpServers", parsed) if isinstance(parsed, dict) else {}
            found.update(servers if isinstance(servers, dict) else {})
    inline = manifest.get("mcpServers")
    if isinstance(inline, dict):
        found.update(inline)
    return found


def standard_server(
    name: str, raw: Any, *, secrets_allowed: bool
) -> tuple[PluginServer | None, str | None]:
    """One server from standard MCP settings (type, url, headers, timeout), or why it isn't used.

    From a plugin, a header must ask for its value (${user_config.KEY}); from the person, the
    values they gave are used as they are. A server that runs a program on this computer (stdio:
    command, args, env) is run by NexusAI itself (2026-12-01). WebSocket isn't used here yet."""
    if not isinstance(raw, dict):
        return None, f"MCP server {name}: not a server description"
    kind = str(raw.get("type") or ("stdio" if raw.get("command") else "http")).casefold()
    if kind == "stdio" or raw.get("command"):
        return _program_server(name, raw, secrets_allowed=secrets_allowed)
    if kind not in TRANSPORTS:
        return None, f"MCP server {name}: its {kind} transport isn't supported here"
    url = str(raw.get("url") or "")
    if not url.startswith(("https://", "http://")):
        return None, f"MCP server {name}: it has no web address"
    needs: list[str] = []
    given = raw.get("headers")
    headers: dict[str, str] = {
        str(k): str(v) for k, v in (given if isinstance(given, dict) else {}).items()
    }
    for header, value in headers.items():
        asked = list(SETTING.finditer(value))
        # Only a value with no default has to be given before the server is added.
        needs.extend(m.group(1) for m in asked if m.group(2) is None)
        if not asked and not secrets_allowed:
            raise CommandError(
                "plugin.secret",
                f"MCP server {name} has a value written into its {header} header. A plugin must"
                " ask for secrets instead, so it isn't installed.",
                422,
            )
    timeout = raw.get("timeout")
    seconds = (
        max(1, min(MOST_TIMEOUT_SECONDS, round(timeout / 1000)))
        if isinstance(timeout, int | float) and timeout > 0
        else None
    )
    return (
        PluginServer(
            name=name,
            url=url,
            headers=headers,
            needs=needs,
            transport="sse" if TRANSPORTS[kind] == "sse" else "http",
            timeout_seconds=seconds,
        ),
        None,
    )


# Where Claude Code puts a plugin's own files, and a folder it may keep data in. A plugin's files are
# kept in the Home's system folder, which agents can't write to, so a script can't be changed
# between the review and the run (2026-12-01).
PLUGIN_VARS = ("CLAUDE_PLUGIN_ROOT", "CLAUDE_PLUGIN_DATA", "CLAUDE_PROJECT_DIR")
PLUGIN_FILES = ("system", "plugin-files")
PLUGIN_DATA = ("system", "plugin-data")
# A variable whose name says it holds a secret. From a plugin it must ask for its value.
SECRET_NAME = re.compile(r"KEY|TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL|AUTH|PAT\b", re.IGNORECASE)


def _program_server(
    name: str, raw: dict[str, Any], *, secrets_allowed: bool
) -> tuple[PluginServer | None, str | None]:
    """A server that is a program: its command, arguments and environment."""
    command = str(raw.get("command") or "").strip()
    if not command:
        return None, f"MCP server {name}: it names no command to run"
    given_args = raw.get("args")
    args = [str(arg) for arg in given_args] if isinstance(given_args, list) else []
    uses_plugin = any(
        f"${{{var}}}" in part
        for part in (command, *args, *raw_env_values(raw))
        for var in PLUGIN_VARS
    )
    if uses_plugin and secrets_allowed:
        # Pasted on its own, there's no plugin whose files it could run.
        return None, f"MCP server {name}: it runs a script from a plugin that isn't here"
    given_env = raw.get("env")
    env = {str(k): str(v) for k, v in (given_env if isinstance(given_env, dict) else {}).items()}
    needs: list[str] = []
    for variable, value in env.items():
        asked = list(SETTING.finditer(value))
        needs.extend(m.group(1) for m in asked if m.group(2) is None)
        if not asked and not secrets_allowed and SECRET_NAME.search(variable) and value:
            raise CommandError(
                "plugin.secret",
                f"MCP server {name} has a value written into {variable}. A plugin must ask for"
                " secrets instead, so it isn't installed.",
                422,
            )
    for part in (command, *args):
        needs.extend(m.group(1) for m in SETTING.finditer(part) if m.group(2) is None)
    # The plugin's own folders are filled in when its servers are added, never asked for.
    needs = [need for need in needs if need not in PLUGIN_VARS]
    timeout = raw.get("timeout")
    seconds = (
        max(1, min(MOST_TIMEOUT_SECONDS, round(timeout / 1000)))
        if isinstance(timeout, int | float) and timeout > 0
        else None
    )
    return (
        PluginServer(
            name=name,
            transport="stdio",
            command=command,
            args=args,
            env=env,
            needs=sorted(set(needs)),
            timeout_seconds=seconds,
        ),
        None,
    )


def raw_env_values(raw: dict[str, Any]) -> list[str]:
    given = raw.get("env")
    return [str(v) for v in given.values()] if isinstance(given, dict) else []


def plugin_files(ctx: Context, name: str) -> Path:
    return ctx.config.home.joinpath(*PLUGIN_FILES, name)


def _keep_files(ctx: Context, name: str, files: dict[str, str]) -> None:
    """A plugin's files, kept so a server it brings can run its own scripts."""
    folder = plugin_files(ctx, name)
    if folder.exists():
        shutil.rmtree(folder)
    for path, text in files.items():
        parts = PurePosixPath(path).parts
        if not parts or PurePosixPath(path).is_absolute() or ".." in parts:
            continue
        target = folder.joinpath(*parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, "utf-8")


def _server(name: str, raw: Any) -> tuple[PluginServer | None, str | None]:
    return standard_server(name, raw, secrets_allowed=False)


def servers_in(text: str) -> dict[str, Any]:
    """The servers in pasted MCP settings: an mcpServers block, servers by name, or one server."""
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as error:
        raise CommandError("mcp.settings", "Those settings aren't valid JSON.", 422) from error
    if not isinstance(parsed, dict):
        raise CommandError("mcp.settings", "Those settings aren't a JSON object.", 422)
    if isinstance(parsed.get("mcpServers"), dict):
        return dict(parsed["mcpServers"])
    if "url" in parsed or "command" in parsed or "type" in parsed:
        return {"server": parsed}
    return parsed


def connector_for(server: PluginServer, values: dict[str, str]) -> AddConnector:
    """What adds a server as a connector: its headers with their values, a bearer token as the
    token, and how it's reached. A program gets its command, arguments and environment."""
    if server.transport == "stdio":
        return AddConnector(
            name=server.name[:60],
            audience="internal",
            transport="stdio",
            command=_filled(server.command, values),
            args=[_filled(arg, values) for arg in server.args],
            env={k: v for k, v in ((k, _filled(v, values)) for k, v in server.env.items()) if v},
            timeout_seconds=server.timeout_seconds,
        )
    headers: dict[str, str] = {}
    token = None
    for header, value in server.headers.items():
        actual = _filled(value, values)
        # An optional value left out leaves nothing worth sending.
        if not actual or actual == "Bearer":
            continue
        if header.casefold() == "authorization" and actual.startswith("Bearer "):
            token = actual.removeprefix("Bearer ").strip()
        else:
            headers[header] = actual
    return AddConnector(
        name=server.name[:60],
        url=server.url,
        audience="internal",
        token=token,
        headers=headers,
        transport=server.transport,
        timeout_seconds=server.timeout_seconds,
    )


def read(
    files: dict[str, str], fallback: str = ""
) -> tuple[dict[str, Any], dict[str, dict[str, str]], list[PluginServer], list[str]]:
    """What's in a plugin: its manifest, its skills' files, its remote servers, and what isn't used."""
    manifest = _manifest(files, fallback)
    given = str(manifest.get("name") or fallback).strip()
    name = given if NAME.match(given) else _slug(given)
    if not given or not NAME.match(name):
        raise CommandError("plugin.invalid", "It has no name that can be used.", 422)
    if name != given:
        # "Sensing Agent" or "sensing_agent" becomes sensing-agent, the shape plugin names take,
        # and keeps the name it was given to show.
        manifest = {**manifest, "name": name, "displayName": manifest.get("displayName") or given}
    found_skills: dict[str, dict[str, str]] = {}
    for path, text in files.items():
        parts = PurePosixPath(path).parts
        if len(parts) >= 3 and parts[0] == "skills":
            found_skills.setdefault(parts[1], {})["/".join(parts[2:])] = text
    found_skills = {k: v for k, v in found_skills.items() if skills.ENTRY in v}
    servers, skipped = [], []
    for server_name, raw in _servers(files, manifest).items():
        server, why = _server(str(server_name), raw)
        if server:
            servers.append(server)
        if why:
            skipped.append(why)
    tops = {PurePosixPath(path).parts[0] for path in files}
    skipped += [label for part, label in NOT_USED.items() if part in tops]
    agents = [
        path
        for path in files
        if PurePosixPath(path).parts[:1] == ("agents",) and path.endswith(".md")
    ]
    ours = manifest.get("nexusai")
    # A messenger's plugin may bring only its message source (C1).
    brings_source = isinstance(ours, dict) and isinstance(ours.get("messageSource"), dict)
    if not found_skills and not servers and not agents and not brings_source:
        raise CommandError("plugin.empty", "It has no skills, agents or MCP servers to add.", 422)
    return manifest, found_skills, servers, skipped


# What Claude Code ignores in a plugin's agent, for security; so does NexusAI.
AGENT_FIELDS_IGNORED = ("hooks", "mcpServers", "permissionMode")
WHY = {
    "agent": "An agent needs a name and a description in its file.",
    "command": "Commands aren't used here yet.",
    "hook": "Hooks run scripts on Claude Code's own events, which NexusAI doesn't have.",
    "other": "Not something NexusAI uses.",
}


def _front(text: str) -> dict[str, Any]:
    match = skills.FRONT.match(text.lstrip("\ufeff"))
    if not match:
        return {}
    try:
        found = yaml.safe_load(match.group(1)) or {}
    except yaml.YAMLError:
        return {}
    return found if isinstance(found, dict) else {}


def _one_line(text: Any) -> str:
    return " ".join(str(text or "").split())[:300]


def parts_of(
    files: dict[str, str],
    manifest: dict[str, Any],
    found_skills: list[skills.Skill],
    servers: list[PluginServer],
    skipped: list[str],
) -> list[PluginPart]:
    """What a plugin brings, for its page: skills and servers used; agents, commands, hooks and the
    rest listed with why they aren't."""
    parts: list[PluginPart] = []
    for parsed in found_skills:
        parts.append(
            PluginPart(kind="skill", name=parsed.name, description=parsed.description, used=True)
        )
    for server in servers:
        where = (
            f"Runs on this computer: {shlex.join([server.command, *server.args])}"
            if server.transport == "stdio"
            else f"At {server.url}"
        )
        parts.append(PluginPart(kind="server", name=server.name, description=where, used=True))
    for why in skipped:
        if why.startswith("MCP server "):
            name, _, reason = why.removeprefix("MCP server ").partition(": ")
            parts.append(PluginPart(kind="server", name=name, used=False, why=reason))
    for path, text in sorted(files.items()):
        bits = PurePosixPath(path).parts
        if bits[:1] == ("agents",) and path.endswith(".md"):
            front = _front(text)
            # Used since 2026-12-02 (PLUGIN_AGENTS_HOOKS_PLAN): a team member Posty can hand
            # work to. What Claude Code ignores in a plugin's agent is ignored here too.
            ignored = [field for field in AGENT_FIELDS_IGNORED if field in front]
            parts.append(
                PluginPart(
                    kind="agent",
                    name=str(front.get("name") or PurePosixPath(bits[-1]).stem),
                    description=_one_line(front.get("description")),
                    used=bool(front.get("name") and front.get("description")),
                    why=(
                        f"Its {', '.join(ignored)} aren't used, as in Claude Code."
                        if ignored and front.get("name") and front.get("description")
                        else WHY["agent"]
                        if not (front.get("name") and front.get("description"))
                        else ""
                    ),
                )
            )
        elif len(bits) == 2 and bits[0] == "commands" and bits[1].endswith(".md"):
            front = _front(text)
            parts.append(
                PluginPart(
                    kind="command",
                    name=str(front.get("name") or PurePosixPath(bits[1]).stem),
                    description=_one_line(front.get("description")),
                    used=False,
                    why=WHY["command"],
                )
            )
    hooks_text = files.get("hooks/hooks.json")
    hooks = manifest.get("hooks") if isinstance(manifest.get("hooks"), dict) else None
    if hooks is None and hooks_text:
        try:
            loaded = json.loads(hooks_text)
            hooks = loaded.get("hooks", loaded) if isinstance(loaded, dict) else None
        except json.JSONDecodeError:
            hooks = None
    for event, entries in (hooks or {}).items():
        for entry in entries if isinstance(entries, list) else []:
            for hook in (entry.get("hooks") or []) if isinstance(entry, dict) else []:
                if not isinstance(hook, dict):
                    continue
                matcher = entry.get("matcher")
                said = _one_line(hook.get("command") or hook.get("prompt") or hook.get("type"))
                parts.append(
                    PluginPart(
                        kind="hook",
                        name=str(event) + (f" ({matcher})" if matcher else ""),
                        description=said,
                        used=False,
                        why=WHY["hook"],
                    )
                )
    tops = {PurePosixPath(path).parts[0] for path in files}
    for top, label in NOT_USED.items():
        if top in tops and top not in {"agents", "commands", "hooks"}:
            parts.append(PluginPart(kind="other", name=label, used=False, why=WHY["other"]))
    return parts


def _name_of(source: str) -> str:
    """What to call a plugin with no manifest: its folder, or the folder its settings file is in."""
    text = source.strip().rstrip("/")
    path = PurePosixPath(urlparse(text).path if "://" in text else text)
    if path.suffix.lower() == ".json":
        path = path.parent
    elif path.suffix.lower() == ".zip":
        path = path.with_suffix("")
    return path.name


def _row(row: Any) -> InstalledPlugin:
    return InstalledPlugin(
        name=row["name"],
        display_name=row["display_name"],
        version=row["version"],
        description=row["description"],
        source=row["source"],
        skills=json.loads(row["skills"]),
        servers=[PluginServer(**s) for s in json.loads(row["servers"])],
        connector_ids=json.loads(row["connectors"]),
        skipped=json.loads(row["skipped"]),
        parts=[PluginPart(**part) for part in json.loads(row["parts"] or "[]")],
        homepage=row["homepage"] or "",
        created=row["created"],
        enabled=bool(row["enabled"]),
    )


def load_agents(ctx: Context) -> None:
    """The agents of installed plugins that are on, from their kept files, as team members
    (PLUGIN_AGENTS_HOOKS_PLAN step 3). Run at start and whenever plugins change. A file without a
    name and a description, or whose name has a colon, is skipped, as Claude Code skips it."""
    found: dict[str, plugins.AgentFile] = {}
    for row in ctx.bus.db.fetch_all("SELECT name FROM plugin_installs WHERE enabled = 1"):
        folder = plugin_files(ctx, row["name"]) / "agents"
        if not folder.is_dir():
            continue
        for path in sorted(folder.rglob("*.md")):
            text = path.read_text("utf-8", errors="replace")
            try:
                front, body = plugins.split(text)
            except ValueError:
                continue
            name = str(front.get("name", "")).strip()
            description = " ".join(str(front.get("description", "")).split())
            if not name or not description or ":" in name or name.startswith("-"):
                continue
            identifier = f"{row['name']}:{name}"
            found[identifier] = plugins.AgentFile(
                plugin=row["name"],
                name=identifier,
                description=description,
                front={k: v for k, v in front.items() if k not in AGENT_FIELDS_IGNORED},
                body=body,
                hash=hashlib.sha256(text.encode()).hexdigest()[:12],
            )
    plugins.set_installed_agents(found)
    load_message_sources(ctx)


def load_message_sources(ctx: Context) -> None:
    """A plugin that brings a messenger (Knox, Telegram, …) says so in its manifest's
    `nexusai.messageSource` (SUBAGENTS_RESEARCH_MESSAGES_PLAN C1); it's registered with the
    messages core whenever plugins load. One that doesn't validate is logged and skipped."""
    from pydantic import ValidationError

    from nexusai.contracts.messages import MessageSource
    from nexusai.modules.messages import store as messages_store

    for row in ctx.bus.db.fetch_all("SELECT name FROM plugin_installs WHERE enabled = 0"):
        # A plugin that's off brings no messages in and sends none.
        if messages_store.source_of(ctx.bus.db, row["name"]) is not None:
            messages_store.remove_source(ctx, row["name"])
    for row in ctx.bus.db.fetch_all("SELECT name FROM plugin_installs WHERE enabled = 1"):
        folder = plugin_files(ctx, row["name"])
        for manifest in MANIFESTS:
            path = folder / manifest
            if not path.is_file():
                continue
            try:
                raw = json.loads(path.read_text("utf-8"))
                ours = raw.get("nexusai") if isinstance(raw, dict) else None
                declared = ours.get("messageSource") if isinstance(ours, dict) else None
                if not isinstance(declared, dict):
                    break
                source = MessageSource.model_validate({**declared, "id": row["name"]})
            except ValueError, ValidationError:
                log.warning("message_source_invalid", plugin=row["name"])
                break
            if messages_store.source_of(ctx.bus.db, source.id) != source:
                messages_store.save_source(ctx, source)
            break


def set_enabled(ctx: Context, name: str, enabled: bool) -> PluginList:
    """A plugin's switch: all its skills and servers off, or on, together."""
    rows = ctx.bus.db.fetch_all("SELECT * FROM plugin_installs WHERE name = ?", (name,))
    if not rows:
        raise CommandError("plugin.not_found", f"No plugin called {name} is installed.", 404)
    plugin = _row(rows[0])
    installed = skills.all_skills(ctx)
    skills.set_many(ctx, [skill for skill in plugin.skills if skill in installed], enabled)
    for connector in plugin.connector_ids:
        try:
            connectors.set_enabled(SetConnectorEnabled(id=connector, enabled=enabled), ctx)
        except CommandError:
            continue
    with ctx.bus.unit_of_work() as work:
        work.tx.execute(
            "UPDATE plugin_installs SET enabled = ? WHERE name = ?", (int(enabled), name)
        )
        work.emit("plugins.changed", {"name": name}, source="person", trace_id=ctx.trace_id)
    load_message_sources(ctx)
    return listing(ctx)


def _built_in_folder(name: str) -> Path | None:
    """A built-in integration plugin's own folder, read-only, for its Files tab."""
    found = next((p for p in plugins.built_in() if p.name == name and p.integration), None)
    return Path(str(found.root)) if found is not None else None


def files_of(ctx: Context, name: str) -> PluginFiles:
    """A plugin's kept files, or a built-in integration plugin's own, for its Files tab."""
    folder = _built_in_folder(name) or plugin_files(ctx, name)
    if not folder.is_dir():
        return PluginFiles(paths=[])
    paths = sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file())
    return PluginFiles(paths=paths)


def file_of(ctx: Context, name: str, path: str) -> PluginFile:
    """One kept file's text. Only files inside the plugin's own folder."""
    folder = (_built_in_folder(name) or plugin_files(ctx, name)).resolve()
    target = (folder / path).resolve()
    if folder not in target.parents or not target.is_file():
        raise CommandError("plugin.file", "That file isn't part of the plugin.", 404)
    text = target.read_text("utf-8", errors="replace")
    return PluginFile(path=path, text=text[:200_000])


def listing(ctx: Context) -> PluginList:
    rows = ctx.bus.db.fetch_all("SELECT * FROM plugin_installs ORDER BY created")
    found = []
    for row in rows:
        plugin = _row(row)
        named = [part for part in plugin.parts if part.kind == "agent" and part.used]
        plugin.agents = [
            agent_view(ctx, f"{plugin.name}:{part.name}", part.name, part.description or "")
            for part in named
        ]
        found.append(plugin)
    return PluginList(plugins=found)


def agent_view(
    ctx: Context, agent: str, name: str, description: str, switchable: bool = True
) -> PluginAgent:
    """An agent as its plugin's page shows it: its switch, why it can't work now, and tools its
    file asks for that aren't here (PLUGIN_AGENTS_HOOKS_PLAN step 4)."""
    from nexusai.modules.agent import cards, tools

    found = cards.card(ctx.bus.db, agent)
    switch = ctx.bus.db.fetch_all("SELECT enabled FROM agent_switches WHERE agent = ?", (agent,))
    enabled = bool(switch[0]["enabled"]) if switch else True
    spec = tools.file_tools(agent)
    return PluginAgent(
        id=agent,
        name=found.name if found else name,
        handle=found.handle if found else "",
        # Its role, written for people; the description is for Posty choosing who gets work.
        description=" ".join((found.role if found and found.role else description).split()),
        enabled=enabled,
        # Off, or its plugin off: nothing to explain beyond the switch.
        waiting=tools.waiting_reason(ctx, agent) if found and enabled else None,
        unknown_tools=list(spec.unknown) if spec else [],
        switchable=switchable,
    )


def built_in_plugins(ctx: Context) -> BuiltInPlugins:
    """The plugins that come with the app and bring an integration or an agent, each with its
    server, skills and agents (BUILTIN_PLUGINS_SKILLS_PLAN step 6)."""
    from nexusai.modules.connectors import local

    found = []
    for plugin in plugins.built_in():
        if not plugin.integration:
            continue
        server = None
        pointer = plugin.root.joinpath("mcp.json")
        if pointer.is_file():
            entries = json.loads(pointer.read_text("utf-8")).get("mcpServers", {})
            server = next(
                (
                    str(entry["nexusai"]["builtIn"])
                    for entry in entries.values()
                    if "nexusai" in entry
                ),
                None,
            )
        skill_names = sorted(
            entry.name
            for entry in (
                plugin.root.joinpath("skills").iterdir()
                if plugin.root.joinpath("skills").is_dir()
                else []
            )
            if entry.is_dir()
        )
        agents = [
            agent_view(ctx, file.name, file.name, file.description)
            for file in plugins.built_in_agent_files().values()
            if file.plugin == plugin.name
        ]
        found.append(
            BuiltInPlugin(
                name=plugin.name,
                display_name=plugin.display_name,
                description=plugin.description,
                by=local.BY_ID[server].by if server in local.BY_ID else "NexusAI",
                server=server,
                skills=skill_names,
                agents=agents,
            )
        )
    return BuiltInPlugins(plugins=found)


def set_agent_enabled(ctx: Context, agent: str, enabled: bool) -> None:
    """An agent's own switch. Only agents of plugins the person may turn off: never one the app
    can't do without (the lead, the Mail agent)."""
    from nexusai.modules.agent import cards

    found = cards.card(ctx.bus.db, agent)
    file = plugins.agent_files().get(agent)
    plugin = next((p for p in plugins.built_in() if file and p.name == file.plugin), None)
    known = found is not None or any(
        f"{row['name']}:" in agent
        for row in ctx.bus.db.fetch_all("SELECT name FROM plugin_installs")
    )
    if (
        not known
        or (found is not None and found.default)
        or (plugin is not None and plugin.required)
    ):
        raise CommandError("agent.not_switchable", "That agent can't be switched off.", 422)
    with ctx.bus.unit_of_work() as work:
        work.tx.execute(
            "INSERT INTO agent_switches (agent, enabled) VALUES (?, ?)"
            " ON CONFLICT (agent) DO UPDATE SET enabled = excluded.enabled",
            (agent, int(enabled)),
        )
        work.emit("plugins.changed", {"agent": agent}, source="person", trace_id=ctx.trace_id)


def propose(ctx: Context, source: str, by: str) -> InstalledPlugin:
    """Reads a plugin and proposes each of its skills for the person to review. Nothing is used
    until they approve each one; its servers wait until they're added."""
    return propose_files(ctx, fetch(source), source, by)


def _usable_skills(
    ctx: Context, plugin: str, found: dict[str, dict[str, str]]
) -> tuple[list[tuple[dict[str, str], skills.Skill]], list[str]]:
    """The plugin's skills that can be added, each with its files and what it parsed to, and why
    any can't. One sharing a name with a skill already here (or with another of the plugin's) is
    renamed with the plugin's name in front (glean-meeting-prep). If that name is taken too, the
    skill is listed as not used rather than failing the install half way (review 2026-12-02: the
    renamed name wasn't checked). Each skill is parsed once here and that's what the install uses;
    it was parsed three times."""
    taken = set(skills.all_skills(ctx))
    usable: list[tuple[dict[str, str], skills.Skill]] = []
    unusable: list[str] = []
    for folder, skill_files in found.items():
        try:
            parsed = skills.parse(skill_files, "yours")
            if not parsed.body:
                unusable.append(f"Skill {folder}: it has no instructions")
                continue
            if parsed.name in taken:
                name = f"{plugin}-{parsed.name}"[:64].strip("-")
                if name in taken:
                    unusable.append(
                        f"Skill {folder}: skills called {parsed.name} and {name} are already here"
                    )
                    continue
                skill_files = skills.renamed(skill_files, name)
                parsed = skills.parse(skill_files, "yours")
        except ValueError as error:
            unusable.append(f"Skill {folder}: {error}")
            continue
        taken.add(parsed.name)
        usable.append((skill_files, parsed))
    return usable, unusable


def propose_files(ctx: Context, files: dict[str, str], source: str, by: str) -> InstalledPlugin:
    """Installs a plugin from files already fetched, with all its skills on: whoever reaches
    here, the person asked for it or approved it, and nothing the person adds waits for review
    (2026-12-02). Each skill keeps its own switch.

    All or nothing (review 2026-12-02): if any step fails, the skills already added are let go and
    its kept files removed, so no install is ever left half done for a later step to clean up."""
    manifest, found_skills, servers, skipped = read(files, _name_of(source))
    name = str(manifest["name"])
    if ctx.bus.db.fetch_all("SELECT 1 FROM plugin_installs WHERE name = ?", (name,)):
        raise CommandError(
            "plugin.exists", f"The plugin {name} is already installed. Remove it first.", 409
        )
    # Every skill is checked before any is added (Glean's meeting-prep shares a built-in's name).
    usable, unusable = _usable_skills(ctx, name, found_skills)
    skipped = [*skipped, *unusable]
    parts = parts_of(files, manifest, [parsed for _, parsed in usable], servers, skipped)
    proposals: list[int] = []
    # Kept for its Files tab, and so a server it brings can run its own scripts.
    _keep_files(ctx, name, files)
    try:
        for skill_files, _ in usable:
            proposals.append(skills.propose(ctx, skill_files, f"{source} (plugin {name})", by).id)
        with ctx.bus.unit_of_work() as work:
            work.tx.execute(
                "INSERT INTO plugin_installs (name, display_name, version, description, source,"
                " skills, proposals, servers, skipped, created, parts, homepage)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    name,
                    str(manifest.get("displayName") or name),
                    str(manifest.get("version", "")),
                    str(manifest.get("description", "")),
                    source.strip(),
                    json.dumps([parsed.name for _, parsed in usable]),
                    json.dumps(proposals),
                    json.dumps([s.model_dump() for s in servers]),
                    json.dumps(skipped),
                    _now(),
                    json.dumps([part.model_dump() for part in parts]),
                    str(manifest.get("homepage") or manifest.get("repository") or ""),
                ),
            )
            work.emit("plugins.changed", {"name": name}, source="agent", trace_id=ctx.trace_id)
    except BaseException:
        for identifier in proposals:
            try:
                skills.decide(ctx, identifier, False)
            except CommandError:
                continue
        shutil.rmtree(plugin_files(ctx, name), ignore_errors=True)
        raise
    try:
        _switch_on(ctx, proposals)
    except BaseException:
        remove(ctx, name)
        raise
    # Its message source is there as soon as it's installed, not only once the listener runs.
    load_message_sources(ctx)
    return _row(ctx.bus.db.fetch_all("SELECT * FROM plugin_installs WHERE name = ?", (name,))[0])


def _connector_ids(ctx: Context) -> set[str]:
    found = cast(Connectors, connectors.list_connectors(GetConnectors(), ctx))
    return {connector.id for connector in found.connectors}


def _switch_on(ctx: Context, proposals: list[int]) -> None:
    """Turns on a plugin's skills as it's installed: installing is the person's yes, and each skill
    has its own switch after (2026-12-02; a review of each first left Glean's 19 skills waiting)."""
    for identifier in proposals:
        if skills.proposal(ctx.bus.db, identifier).status == "waiting":
            skills.decide(ctx, identifier, True)


def add_servers(ctx: Context, name: str, values: dict[str, str]) -> InstalledPlugin:
    """Adds the plugin's remote servers as connectors, with the secrets they ask for. Each one's
    tools are listed and checked as any connector's are."""
    rows = ctx.bus.db.fetch_all("SELECT * FROM plugin_installs WHERE name = ?", (name,))
    if not rows:
        raise CommandError("plugin.not_found", f"No plugin called {name} is installed.", 404)
    plugin = _row(rows[0])
    missing = sorted({key for s in plugin.servers for key in s.needs if not values.get(key)})
    if missing:
        raise CommandError(
            "plugin.needs", f"Its servers need {', '.join(missing)}. Ask the person for them.", 422
        )
    data = ctx.config.home.joinpath(*PLUGIN_DATA, name)
    data.mkdir(parents=True, exist_ok=True)
    root = str(plugin_files(ctx, name))
    values = {
        **values,
        "CLAUDE_PLUGIN_ROOT": root,
        # Claude Code's project folder is where a plugin may write. Its own files must stay as
        # reviewed (review 2026-12-02: this was the plugin's own folder), so it's the data folder.
        "CLAUDE_PROJECT_DIR": str(data),
        "CLAUDE_PLUGIN_DATA": str(data),
    }
    added = list(plugin.connector_ids)
    for server in plugin.servers:
        before = _connector_ids(ctx)
        connectors.add_connector(connector_for(server, values), ctx)
        after = _connector_ids(ctx)
        added += sorted(after - before)
    with ctx.bus.unit_of_work() as work:
        work.tx.execute(
            "UPDATE plugin_installs SET connectors = ? WHERE name = ?", (json.dumps(added), name)
        )
        work.emit("plugins.changed", {"name": name}, source="agent", trace_id=ctx.trace_id)
    return _row(ctx.bus.db.fetch_all("SELECT * FROM plugin_installs WHERE name = ?", (name,))[0])


def remove(ctx: Context, name: str) -> PluginList:
    """Takes out everything it brought: its skills, waiting or approved, and its connectors."""
    rows = ctx.bus.db.fetch_all("SELECT * FROM plugin_installs WHERE name = ?", (name,))
    if not rows:
        raise CommandError("plugin.not_found", f"No plugin called {name} is installed.", 404)
    plugin = _row(rows[0])
    for proposal in json.loads(rows[0]["proposals"]):
        found = ctx.bus.db.fetch_all("SELECT status FROM skill_proposals WHERE id = ?", (proposal,))
        if found and found[0]["status"] == "waiting":
            skills.decide(ctx, proposal, False)
    installed = skills.all_skills(ctx)
    for skill in plugin.skills:
        if skill in installed and installed[skill].origin == "yours":
            skills.remove(ctx, skill)
    for connector in plugin.connector_ids:
        try:
            connectors.remove_connector(ConnectorAction(id=connector), ctx)
        except CommandError:
            continue
    for folder in (plugin_files(ctx, name), ctx.config.home.joinpath(*PLUGIN_DATA, name)):
        shutil.rmtree(folder, ignore_errors=True)
    from nexusai.modules.messages import store as messages_store

    if messages_store.source_of(ctx.bus.db, name) is not None:
        messages_store.remove_source(ctx, name)
    with ctx.bus.unit_of_work() as work:
        work.tx.execute("DELETE FROM plugin_installs WHERE name = ?", (name,))
        work.emit("plugins.changed", {"name": name}, source="agent", trace_id=ctx.trace_id)
    return listing(ctx)


# The person's own plugins, as folders in Home they can open, change and share.
OWN_FOLDER = "plugins"


def create(
    ctx: Context,
    name: str,
    description: str,
    new_skills: list[dict[str, str]],
    settings: str | None,
    new_agents: list[dict[str, Any]] | None = None,
) -> tuple[Path, dict[str, str]]:
    """Writes a plugin folder in the person's Home from what they described: its agents, its
    skills and its MCP settings. An agent is a file Claude Code reads too (name, description, the
    prompt), with its display name and @handle under nexusai. A key given for a server is never written: its header becomes a placeholder and
    the value comes back to be kept as a secret when the servers are added."""
    slug = _slug(name)
    if not NAME.match(slug):
        raise CommandError("plugin.invalid", "Give the plugin a name.", 422)
    folder = ctx.config.home / OWN_FOLDER / slug
    if folder.exists():
        raise CommandError(
            "plugin.exists",
            f"You already have a plugin folder called {slug}. Pick another name.",
            409,
        )
    files: dict[str, str] = {
        "plugin.json": json.dumps(
            {
                "name": slug,
                "displayName": name.strip(),
                "version": "1.0.0",
                "description": description.strip(),
            },
            indent=2,
        )
        + "\n"
    }
    for skill in new_skills:
        skill_name = _slug(skill.get("name", ""))
        body = skill.get("instructions", "").strip()
        about = " ".join(skill.get("description", "").split())
        if not body or not about:
            raise CommandError(
                "plugin.skill", f"The skill {skill_name} needs a description and instructions.", 422
            )
        files[f"skills/{skill_name}/SKILL.md"] = (
            f"---\nname: {skill_name}\ndescription: {json.dumps(about)}\n---\n{body}\n"
        )
    names = {_slug(" ".join(str(agent.get("name", "")).split())) for agent in new_agents or []}
    for agent in new_agents or []:
        unknown = [m for m in agent.get("leads") or [] if _slug(str(m)) not in names]
        if unknown:
            raise CommandError(
                "plugin.agent",
                f"An agent can lead only agents in this plugin; not here: {', '.join(map(str, unknown))}.",
                422,
            )
        shown = " ".join(str(agent.get("name", "")).split())
        agent_name = _slug(shown)
        body = agent.get("instructions", "").strip()
        about = " ".join(agent.get("description", "").split())
        if not agent_name or not body or not about:
            raise CommandError(
                "plugin.agent",
                f"The agent {shown or '?'} needs a name, a description and instructions.",
                422,
            )
        # Its team: other agents of this plugin, by name.
        leads = [_slug(str(member)) for member in agent.get("leads") or []]
        team = f"  mayAssignTo: {json.dumps(leads)}\n" if leads else ""
        files[f"agents/{agent_name}.md"] = (
            f"---\nname: {agent_name}\ndescription: {json.dumps(about)}\nnexusai:\n"
            f"  displayName: {json.dumps(shown)}\n  handle: {agent_name}\n{team}---\n{body}\n"
        )
    values: dict[str, str] = {}
    if settings:
        servers: dict[str, Any] = {}
        for server_name, raw in servers_in(settings).items():
            if not isinstance(raw, dict):
                continue
            clean = dict(raw)
            found_headers = clean.get("headers")
            given: dict[str, Any] = found_headers if isinstance(found_headers, dict) else {}
            kept: dict[str, str] = {}
            for header, value in given.items():
                text = str(value).strip()
                if SETTING.search(text):
                    kept[header] = text
                    continue
                key = re.sub(r"[^A-Z0-9]+", "_", f"{server_name}_{header}".upper()).strip("_")
                kept[header] = f"${{user_config.{key}}}"
                values[key] = text
            clean["headers"] = kept
            servers[str(server_name)] = clean
        files[".mcp.json"] = json.dumps({"mcpServers": servers}, indent=2) + "\n"
    if len(files) == 1:
        raise CommandError(
            "plugin.empty", "A plugin needs at least one agent, skill or server.", 422
        )
    for path, text in files.items():
        target = folder / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, "utf-8")
    return folder, values


def export(ctx: Context, name: str) -> Path:
    """The person's own plugin as a zip in Home's exports, to share."""
    folder = ctx.config.home / OWN_FOLDER / _slug(name)
    if not folder.is_dir():
        raise CommandError("plugin.not_found", f"You have no plugin folder called {name}.", 404)
    out = ctx.config.home / "exports" / f"{folder.name}.zip"
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(folder.rglob("*")):
            if path.is_file():
                archive.write(path, f"{folder.name}/{path.relative_to(folder).as_posix()}")
    return out


def one_step(
    ctx: Context, found: InstalledPlugin, values: dict[str, str] | None = None
) -> InstallResult:
    """A plugin the person asked for themselves, just installed: its skills are on; servers that
    need nothing more are added (with the values given for them)."""
    given = values or {}
    # Its skills went on as it was installed (propose_files).
    on, waiting = list(found.skills), []
    needs = sorted({k for s in found.servers for k in s.needs if not given.get(k)})
    servers: list[str] = []
    if found.servers and not needs:
        try:
            add_servers(ctx, found.name, given)
            servers = [s.name for s in found.servers]
        except CommandError as error:
            waiting.append(f"its servers ({error.message})")
    return InstallResult(
        kind="plugin",
        name=found.name,
        on=on,
        waiting=waiting,
        servers=servers,
        needs=needs,
        skipped=[*found.skipped, *_unloadable(ctx, found.name)],
    )


def _unloadable(ctx: Context, plugin: str) -> list[str]:
    """Each skill an agent of the plugin names and can't load, so setup never calls it ready."""
    load_agents(ctx)
    there = skills.all_skills(ctx)
    missing = []
    for identifier, file in plugins.installed_agent_files().items():
        if file.plugin != plugin:
            continue
        for name in skills.listed(file.front):
            skill = there.get(skills.named_for(ctx.bus.db, identifier, name))
            if skill is None or not skills.can_load(ctx.bus.db, skill, identifier):
                missing.append(f"Agent {file.name} names the skill {name}, which it can't load")
    return missing


def _servers_from_settings(ctx: Context, text: str) -> InstallResult:
    found, skipped, added = [], [], []
    for server_name, raw in servers_in(text).items():
        server, why = standard_server(str(server_name), raw, secrets_allowed=True)
        if server is not None:
            found.append(server)
        if why:
            skipped.append(why)
    needs = sorted({key for s in found for key in s.needs})
    if needs:
        return InstallResult(
            kind="servers", name=", ".join(s.name for s in found), needs=needs, skipped=skipped
        )
    for server in found:
        connectors.add_connector(connector_for(server, {}), ctx)
        added.append(server.name)
    if not found:
        raise CommandError(
            "mcp.settings", "There's no server in those settings that can be used here.", 422
        )
    return InstallResult(kind="servers", name=", ".join(added), servers=added, skipped=skipped)


def marketplace_choices(files: dict[str, str], source: str) -> InstallResult | None:
    """A repository that lists several plugins (Claude Code's marketplace.json) rather than being
    one: the plugins to pick from, each with the link that installs it."""
    if MARKETPLACE not in files or any(path in files for path in MANIFESTS):
        return None
    try:
        listed = json.loads(files[MARKETPLACE])
    except json.JSONDecodeError as error:
        raise CommandError("plugin.invalid", f"{MARKETPLACE} isn't valid JSON.", 422) from error
    base = source.rstrip("/")
    parsed = urlparse(base)
    parts = [part for part in parsed.path.split("/") if part]
    choices = []
    for entry in listed.get("plugins") or []:
        if not isinstance(entry, dict) or not entry.get("name"):
            continue
        where = entry.get("source")
        if isinstance(where, str) and where.startswith("./"):
            folder = where[2:].strip("/")
            if parsed.netloc == "github.com" and len(parts) >= 2:
                link = f"https://github.com/{parts[0]}/{parts[1]}/tree/HEAD/{folder}"
            else:
                link = f"{base}/{folder}"
        elif isinstance(where, dict) and where.get("source") == "github" and where.get("repo"):
            link = f"https://github.com/{where['repo']}"
        elif isinstance(where, dict) and str(where.get("url", "")).startswith("https://"):
            link = str(where["url"])
        else:
            continue
        choices.append(
            MarketplacePlugin(
                name=str(entry["name"]), description=str(entry.get("description", "")), source=link
            )
        )
    if not choices:
        raise CommandError("plugin.invalid", "That marketplace lists no plugin to install.", 422)
    name = str(listed.get("name") or (parts[-1] if parts else "marketplace"))
    return InstallResult(kind="marketplace", name=name, choices=choices)


def looks_like_one_skill(files: dict[str, str]) -> bool:
    return (
        skills.ENTRY in files
        and not any(path in files for path in (*MANIFESTS, *MCP_FILES))
        and not any(PurePosixPath(p).parts[:1] == ("skills",) for p in files)
    )


def install(ctx: Context, source: str, by: str) -> InstallResult:
    """What the person gave, worked out and installed in one step: pasted MCP settings become
    servers, a single skill becomes a skill, anything else is read as a plugin."""
    text = source.strip()
    if text.startswith("{"):
        return _servers_from_settings(ctx, text)
    if text.lower().endswith(skills.ENTRY.lower()) and "://" in text:
        files = skills.fetch(text)
    else:
        files = fetch(text)
    choices = marketplace_choices(files, text)
    if choices is not None:
        return choices
    if looks_like_one_skill(files):
        proposal = skills.propose(ctx, files, text, by)
        # The person gave it: on at once, whatever it mentions; it has its own switch.
        skills.decide(ctx, proposal.id, True)
        return InstallResult(kind="skill", name=proposal.name, on=[proposal.name])
    return one_step(ctx, propose_files(ctx, files, text, by))


def preview(
    files: dict[str, str], source: str
) -> tuple[str, list[tuple[str, str, list[str]]], list[PluginServer], list[str]]:
    """What a plugin holds, read but not saved, for the approval card: its name, each skill with
    its description and anything worth checking, its servers, and what isn't used here."""
    manifest, found_skills, servers, skipped = read(files, _name_of(source))
    items = []
    for skill_files in found_skills.values():
        parsed = skills.parse(skill_files, "yours")
        items.append((parsed.name, parsed.description, skills.flags(skill_files)))
    return str(manifest["name"]), items, servers, skipped
