"""The Front desk, NexusAI's own MCP server: other agents read through it, each by its own key
and limits (docs/NEXUSAI_MCP_PLAN.md, MOD-5).

`call` is the one door. Whatever tool is asked for, it checks the key and the switch, keeps the
pace, works out what the connection may read, masks what goes out, marks it as data and records
the call. A tool only says what it found. More tools are another file like `mail_tools.py`, a
line in GROUPS and a switch of the same name on the connection.
"""

import hashlib
import json
import secrets
import sqlite3
import threading
import time
from collections import deque
from datetime import UTC, datetime, timedelta
from itertools import count
from typing import Any

import structlog
from pydantic import ValidationError

from nexusai.contracts.mcp import (
    AddMcpConnection,
    CallMcpTool,
    ConnectMcpConnection,
    GetMcpSetup,
    ListMcpCalls,
    ListMcpConnections,
    McpAnswer,
    McpCall,
    McpCalls,
    McpConnection,
    McpConnectionAdded,
    McpConnections,
    McpPicture,
    McpSetup,
    McpTool,
    McpTools,
    Place,
    PrepareMcpConnection,
    RemoveMcpConnection,
    UpdateMcpConnection,
)
from nexusai.kernel.database import Migration
from nexusai.kernel.module import CommandError, Context, Module
from nexusai.modules.agent import paging
from nexusai.modules.agent.guard import DataGuard, GuardBlocked, load_rules
from nexusai.modules.agent.prompt_data import untrusted
from nexusai.modules.mail import accounts, folders, scope
from nexusai.modules.mcp_server import document_tools, mail_tools, network, task_tools
from nexusai.modules.mcp_server.http import Door
from nexusai.modules.mcp_server.mail_tools import Answer, Refused, Tool
from nexusai.modules.mcp_server.setup import http_setup, setup

log = structlog.get_logger()
mcp_server_module = Module(
    name="mcp_server",
    migrations=[
        Migration(
            "mcp_server_001",
            # A shared folder follows its folder in the same step: renamed with it, gone with it.
            # So a new folder that takes an old one's name is never shared by that.
            """
CREATE TABLE mcp_connections (
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE COLLATE NOCASE,
  key_hash TEXT NOT NULL UNIQUE, enabled INTEGER NOT NULL DEFAULT 1,
  mail INTEGER NOT NULL, tasks INTEGER NOT NULL, all_read INTEGER NOT NULL,
  all_kept INTEGER NOT NULL, places TEXT NOT NULL, days INTEGER,
  attachments INTEGER NOT NULL DEFAULT 0,
  created TEXT NOT NULL);
CREATE TABLE mcp_connection_folders (
  connection INTEGER NOT NULL REFERENCES mcp_connections (id) ON DELETE CASCADE,
  folder TEXT NOT NULL REFERENCES mail_categories (name) ON UPDATE CASCADE ON DELETE CASCADE,
  kept INTEGER NOT NULL, PRIMARY KEY (connection, folder));
CREATE INDEX mcp_connection_folders_folder ON mcp_connection_folders (folder);
CREATE TABLE mcp_calls (
  id INTEGER PRIMARY KEY AUTOINCREMENT, connection INTEGER NOT NULL, name TEXT NOT NULL,
  time TEXT NOT NULL, tool TEXT NOT NULL, asked TEXT NOT NULL, results INTEGER NOT NULL,
  opened TEXT NOT NULL, error TEXT);
CREATE INDEX mcp_calls_connection ON mcp_calls (connection, time);
CREATE INDEX mcp_calls_time ON mcp_calls (time);
""",
        ),
        Migration(
            "mcp_server_002",
            # One is there from the start, to connect in one step. Its key comes with its setup.
            """
INSERT INTO mcp_connections (name, key_hash, mail, tasks, all_read, all_kept, places, created)
  SELECT 'My agent', 'none:first', 1, 1, 1, 0, '[]', strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
  WHERE NOT EXISTS (SELECT 1 FROM mcp_connections);
""",
        ),
        # So a setup can be copied again. The database is encrypted, and the hash still decides.
        Migration("mcp_server_003", "ALTER TABLE mcp_connections ADD COLUMN key TEXT;"),
        Migration(
            "mcp_server_004",
            "ALTER TABLE mcp_connections ADD COLUMN network INTEGER NOT NULL DEFAULT 0;",
        ),
    ],
)

KEY_PREFIX = "nxa_"
HIDDEN_KEY = KEY_PREFIX + "•" * 8
# In place of a key's hash until there's a key. No hash looks like it, so no key can match.
NO_KEY = "none:"
WINDOW_SECONDS = 60.0
ASKED_CHARS = 1000
WITHHELD = "[Not shared: it matches a rule in NexusAI that blocks it from leaving.]"
GROUPS: dict[str, dict[str, Tool]] = {"mail": mail_tools.TOOLS, "tasks": task_tools.TOOLS}

_recent: dict[str, deque[float]] = {}
_recent_lock = threading.Lock()


def _new_key() -> str:
    return KEY_PREFIX + secrets.token_urlsafe(32)


def _hash(key: str) -> str:
    # The key is 256 random bits, so there's nothing to guess and a plain hash is enough.
    return hashlib.sha256(key.encode()).hexdigest()


# Connections


def _views(ctx: Context) -> list[McpConnection]:
    db = ctx.bus.db
    shared: dict[tuple[int, int], list[str]] = {}
    for row in db.fetch_all("SELECT * FROM mcp_connection_folders ORDER BY folder"):
        shared.setdefault((row["connection"], row["kept"]), []).append(row["folder"])
    return [
        McpConnection(
            id=row["id"],
            name=row["name"],
            connected=not row["key_hash"].startswith(NO_KEY),
            on=bool(row["enabled"]),
            mail=bool(row["mail"]),
            tasks=bool(row["tasks"]),
            all_read=bool(row["all_read"]),
            folders=shared.get((row["id"], 0), []),
            all_kept=bool(row["all_kept"]),
            kept_folders=shared.get((row["id"], 1), []),
            places=json.loads(row["places"]),
            days=row["days"],
            attachments=bool(row["attachments"]),
            network=bool(row["network"]),
            created=row["created"],
            last_used=row["last_used"],
            problem=_problem(ctx, row),
        )
        for row in db.fetch_all(
            "SELECT c.*, (SELECT MAX(time) FROM mcp_calls l WHERE l.connection = c.id) AS last_used"
            " FROM mcp_connections c ORDER BY c.name"
        )
    ]


def _view(ctx: Context, identifier: int) -> McpConnection:
    found = next((view for view in _views(ctx) if view.id == identifier), None)
    if found is None:
        raise CommandError("mcp.not_found", "That connection no longer exists.", 404)
    return found


def _name(tx: sqlite3.Connection, name: str, own: int | None = None) -> str:
    clean = " ".join(name.split())
    if not clean:
        raise CommandError("mcp.name", "A connection needs a name.", 422)
    taken = tx.execute(
        "SELECT id FROM mcp_connections WHERE name = ? COLLATE NOCASE", (clean,)
    ).fetchone()
    if taken and taken["id"] != own:
        raise CommandError("mcp.exists", f"There's already a connection called {clean}.", 409)
    return clean


def _share(tx: sqlite3.Connection, connection: int, names: list[str], kept: bool) -> None:
    """Replaces the folders shared from one side. A folder has to be named from the side it's on,
    so a private one is never shared by mistake."""
    tx.execute(
        "DELETE FROM mcp_connection_folders WHERE connection = ? AND kept = ?",
        (connection, int(kept)),
    )
    for name in names:
        row = folders.find(tx, name)
        if row is None:
            raise CommandError("category.not_found", f"There's no folder called {name}.", 404)
        private = not row["ai_reads"] or row["name"] in folders.KEPT_WHOLE
        if private != kept:
            raise CommandError(
                "mcp.folder_side",
                f"{row['name']} is in Kept private. Share it as a Kept private folder."
                if private
                else f"{row['name']} isn't in Kept private. Share it as an ordinary folder.",
                422,
            )
        tx.execute(
            "INSERT OR REPLACE INTO mcp_connection_folders (connection, folder, kept)"
            " VALUES (?, ?, ?)",
            (connection, row["name"], int(kept)),
        )


def _places(chosen: list[Place]) -> str:
    return json.dumps([place for place in scope.PLACES if place in chosen])


@mcp_server_module.query("mcp.connections")
def list_connections(_: ListMcpConnections, ctx: Context) -> McpConnections:
    return McpConnections(connections=_views(ctx))


@mcp_server_module.command("mcp.add")
def add_connection(command: AddMcpConnection, ctx: Context) -> McpConnectionAdded:
    key = _new_key()
    if command.network:
        _open_to_network(ctx)
    try:
        added = _insert(command, _hash(key), ctx, key)
    finally:
        _follow(ctx)
    return McpConnectionAdded(connection=_view(ctx, added), key=key, setup=setup(key))


@mcp_server_module.command("mcp.prepare")
def prepare_connection(_: PrepareMcpConnection, ctx: Context) -> McpConnection:
    taken = {view.name.casefold() for view in _views(ctx)}
    name = next(name for n in count(2) if (name := f"Agent {n}").casefold() not in taken)
    return _view(ctx, _insert(AddMcpConnection(name=name), NO_KEY + secrets.token_urlsafe(8), ctx))


@mcp_server_module.command("mcp.connect")
def connect_connection(command: ConnectMcpConnection, ctx: Context) -> McpConnectionAdded:
    _view(ctx, command.id)
    key = _new_key()
    with ctx.bus.unit_of_work() as work:
        # Only one with no key, unless asked, so a second click never breaks a setup in use.
        if not work.tx.execute(
            "UPDATE mcp_connections SET key_hash = ?, key = ?"
            " WHERE id = ? AND (? OR key_hash LIKE ?)",
            (_hash(key), key, command.id, command.replace, f"{NO_KEY}%"),
        ).rowcount:
            raise CommandError("mcp.connected", "This agent is already connected.", 409)
        work.emit("mcp.changed", {"id": command.id}, source="mcp_server", trace_id=ctx.trace_id)
    _follow(ctx)
    return McpConnectionAdded(connection=_view(ctx, command.id), key=key, setup=setup(key))


@mcp_server_module.query("mcp.setup")
def get_setup(query: GetMcpSetup, ctx: Context) -> McpSetup:
    connection = _view(ctx, query.id)
    [row] = ctx.bus.db.fetch_all("SELECT key FROM mcp_connections WHERE id = ?", (query.id,))
    shown = row["key"] or HIDDEN_KEY
    return McpSetup(
        key=row["key"],
        stdio=setup(shown),
        http=http_setup(
            shown,
            ctx.config.front_desk_port,
            network.address() if connection.network else network.THIS_COMPUTER,
        ),
    )


def _problem(ctx: Context, row: sqlite3.Row) -> str | None:
    if not row["enabled"] or row["key_hash"].startswith(NO_KEY) or network.is_open():
        return None
    return _port_taken(ctx)


def _port_taken(ctx: Context) -> str:
    return (
        f"HTTP port {ctx.config.front_desk_port} is taken by another program."
        " Close it, then switch off and on."
    )


def _open_to_network(ctx: Context) -> None:
    try:
        network.open_up(ctx, DOOR, network.ANY_MACHINE)
    except OSError as error:
        raise CommandError("mcp.port_taken", _port_taken(ctx), 409) from error


def _follow(ctx: Context, wait: float = 0) -> None:
    """Listens while an agent that's on has a key, to other machines only while one allows it."""
    [found] = ctx.bus.db.fetch_all(
        "SELECT MAX(network) AS any FROM mcp_connections WHERE enabled = 1 AND key_hash NOT LIKE ?",
        (f"{NO_KEY}%",),
    )
    if found["any"] is None:
        network.close()
        return
    try:
        host = network.ANY_MACHINE if found["any"] else network.THIS_COMPUTER
        network.open_up(ctx, DOOR, host, wait)
    except OSError as error:
        log.warning("front_desk_port_taken", error=str(error))  # Its agents say so.


def _start(ctx: Context) -> None:
    # An app that's just closing can still have the port.
    _follow(ctx, wait=3)


def _insert(command: AddMcpConnection, key_hash: str, ctx: Context, key: str | None = None) -> int:
    with ctx.bus.unit_of_work() as work:
        identifier = int(
            work.tx.execute(
                "INSERT INTO mcp_connections (name, key_hash, mail, tasks, all_read, all_kept,"
                " places, days, attachments, created, key, network)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    _name(work.tx, command.name),
                    key_hash,
                    int(command.mail),
                    int(command.tasks),
                    int(not command.folders if command.all_read is None else command.all_read),
                    int(command.all_kept),
                    _places(command.places),
                    command.days,
                    int(command.attachments),
                    datetime.now(UTC).isoformat(),
                    key,
                    int(command.network),
                ),
            ).lastrowid
            or 0
        )
        _share(work.tx, identifier, [] if command.all_read else command.folders, False)
        _share(work.tx, identifier, [] if command.all_kept else command.kept_folders, True)
        work.emit("mcp.changed", {"id": identifier}, source="mcp_server", trace_id=ctx.trace_id)
    return identifier


@mcp_server_module.command("mcp.update")
def update_connection(command: UpdateMcpConnection, ctx: Context) -> McpConnection:
    _view(ctx, command.id)
    given = command.model_fields_set
    changes: dict[str, object] = {}
    # Folders given take the place of the whole of their side, and the other way round.
    all_read = False if command.all_read is None and command.folders else command.all_read
    all_kept = False if command.all_kept is None and command.kept_folders else command.all_kept
    switches = {
        "enabled": command.on,
        "mail": command.mail,
        "tasks": command.tasks,
        "attachments": command.attachments,
        "network": command.network,
        "all_read": all_read,
        "all_kept": all_kept,
    }
    changes |= {column: int(value) for column, value in switches.items() if value is not None}
    if command.places is not None:
        changes["places"] = _places(command.places)
    # Here None is a choice: everything.
    if "days" in given:
        changes["days"] = command.days
    if command.network:
        _open_to_network(ctx)
    try:
        _change(command, changes, all_read, all_kept, ctx)
    finally:
        _follow(ctx)
    return _view(ctx, command.id)


def _change(
    command: UpdateMcpConnection,
    changes: dict[str, object],
    all_read: bool | None,
    all_kept: bool | None,
    ctx: Context,
) -> None:
    with ctx.bus.unit_of_work() as work:
        if command.name is not None:
            changes["name"] = _name(work.tx, command.name, command.id)
        for column, value in changes.items():
            work.tx.execute(
                f"UPDATE mcp_connections SET {column} = ? WHERE id = ?",  # noqa: S608
                (value, command.id),
            )
        if all_read or command.folders is not None:
            _share(work.tx, command.id, [] if all_read else command.folders or [], False)
        if all_kept or command.kept_folders is not None:
            _share(work.tx, command.id, [] if all_kept else command.kept_folders or [], True)
        work.emit("mcp.changed", {"id": command.id}, source="mcp_server", trace_id=ctx.trace_id)


@mcp_server_module.command("mcp.remove")
def remove_connection(command: RemoveMcpConnection, ctx: Context) -> McpConnections:
    """Its key stops working at once. What it read stays in the log."""
    _view(ctx, command.id)
    with ctx.bus.unit_of_work() as work:
        work.tx.execute("DELETE FROM mcp_connections WHERE id = ?", (command.id,))
        work.emit("mcp.changed", {"id": command.id}, source="mcp_server", trace_id=ctx.trace_id)
    _follow(ctx)
    return McpConnections(connections=_views(ctx))


@mcp_server_module.query("mcp.calls")
def list_calls(query: ListMcpCalls, ctx: Context) -> McpCalls:
    rows = ctx.bus.db.fetch_all(
        "SELECT * FROM mcp_calls WHERE ? IS NULL OR connection = ? ORDER BY id DESC LIMIT ?",
        (query.connection, query.connection, query.limit),
    )
    opened = {row["id"]: json.loads(row["opened"]) for row in rows}
    subjects = scope.subjects(ctx.bus.db, {ids[0] for ids in opened.values() if ids})
    return McpCalls(
        calls=[
            McpCall(
                **{**dict(row), "opened": opened[row["id"]]},
                subject=subjects.get(opened[row["id"]][0]) if opened[row["id"]] else None,
            )
            for row in rows
        ]
    )


# The door


def connected(ctx: Context, key: str) -> McpConnection:
    """Whose key this is. The only way in, for every request."""
    rows = ctx.bus.db.fetch_all(
        "SELECT id, key FROM mcp_connections WHERE key_hash = ?", (_hash(key),)
    )
    if not rows:
        raise CommandError("mcp.key", "NexusAI doesn't accept this key.", 401)
    connection = _view(ctx, rows[0]["id"])
    if rows[0]["key"] is None:
        # Given out while only its hash was kept. Now it can be copied again too.
        with ctx.bus.unit_of_work() as work:
            work.tx.execute(
                "UPDATE mcp_connections SET key = ? WHERE key_hash = ?", (key, _hash(key))
            )
            work.emit(
                "mcp.changed", {"id": connection.id}, source="mcp_server", trace_id=ctx.trace_id
            )
    if not connection.on:
        raise CommandError("mcp.off", "This connection is switched off in NexusAI.", 403)
    return connection


def _keep_pace(key: str, per_minute: int) -> None:
    now = time.monotonic()
    with _recent_lock:
        recent = _recent.setdefault(_hash(key), deque())
        while recent and now - recent[0] >= WINDOW_SECONDS:
            recent.popleft()
        if len(recent) >= per_minute:
            wait = int(recent[0] + WINDOW_SECONDS - now) + 1
            raise CommandError("mcp.too_fast", f"Too many calls. Try again in {wait} seconds.", 429)
        recent.append(now)


def _record(ctx: Context, connection: McpConnection, asked: CallMcpTool, **outcome: Any) -> None:
    oldest = datetime.now(UTC) - timedelta(days=ctx.config.log_retention_days)
    with ctx.bus.unit_of_work() as work:
        work.tx.execute("DELETE FROM mcp_calls WHERE time < ?", (oldest.isoformat(),))
        work.tx.execute(
            "INSERT INTO mcp_calls (connection, name, time, tool, asked, results, opened, error)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                connection.id,
                connection.name,
                datetime.now(UTC).isoformat(),
                asked.name,
                json.dumps(asked.arguments, ensure_ascii=False)[:ASKED_CHARS],
                outcome.get("results", 0),
                json.dumps(outcome.get("opened", [])),
                outcome.get("error"),
            ),
        )
        work.emit("mcp.called", {"id": connection.id}, source="mcp_server", trace_id=ctx.trace_id)


def _outgoing(guard: DataGuard, answer: Answer) -> str:
    """What leaves: masked as a model call is, since the other agent sends it to its own model."""

    def masked(piece: str) -> str:
        try:
            return guard.mask(piece)
        except GuardBlocked:
            return WITHHELD

    text = answer.separator.join(masked(piece) for piece in answer.pieces)
    if answer.offset is not None:
        text = paging.part(text, answer.offset, answer.tool, answer.again)
    whole = [masked(answer.before), text, answer.note]
    return untrusted("\n".join(part for part in whole if part))


def _offered(connection: McpConnection) -> dict[str, Tool]:
    """The tools of the groups switched on. One that's off is no different from none."""
    offered = {
        name: tool
        for group, found in GROUPS.items()
        if getattr(connection, group)
        for name, tool in found.items()
    }
    files = connection.mail and connection.attachments
    return offered | (document_tools.TOOLS if files else {})


def tools(ctx: Context, key: str) -> McpTools:
    connection = connected(ctx, key)
    return McpTools(
        tools=[
            McpTool(
                name=name,
                description=tool.description,
                parameters=tool.arguments.model_json_schema(),
            )
            for name, tool in _offered(connection).items()
        ]
    )


def call(ctx: Context, key: str, asked: CallMcpTool) -> McpAnswer:
    connection = connected(ctx, key)
    _keep_pace(key, ctx.config.mcp_calls_per_minute)
    guard = DataGuard(ctx.bus.db, load_rules(ctx.config.home))
    try:
        tool = _offered(connection).get(asked.name)
        if tool is None:
            raise Refused(f"There's no tool called {asked.name}.")
        # A masked value the agent copies back, such as <EMAIL_3>, means the real one here.
        arguments = {
            name: guard.restore(value) if isinstance(value, str) else value
            for name, value in asked.arguments.items()
        }
        within = scope.reach(
            ctx.bus.db,
            accounts.current_account(ctx.config),
            all_read=connection.all_read,
            all_kept=connection.all_kept,
            added=[(name, False) for name in connection.folders]
            + [(name, True) for name in connection.kept_folders],
            places=connection.places,
            days=connection.days,
            attachments=connection.attachments,
            opens_mail=connection.mail,
        )
        answer = tool.run(ctx, within, tool.arguments.model_validate(arguments))
        text = _outgoing(guard, answer)
    except ValidationError as error:
        first = error.errors(include_url=False, include_input=False)[0]
        where = ".".join(str(part) for part in first["loc"])
        refused = f"{where}: {first['msg']}" if where else first["msg"]
        _record(ctx, connection, asked, error=refused)
        return McpAnswer(text=refused, is_error=True)
    except Refused as error:
        _record(ctx, connection, asked, error=str(error))
        return McpAnswer(text=str(error), is_error=True)
    except Exception:
        log.exception("mcp_call_failed", tool=asked.name, connection=connection.id)
        _record(ctx, connection, asked, error="Something went wrong in NexusAI.")
        return McpAnswer(text="Something went wrong in NexusAI.", is_error=True)
    _record(ctx, connection, asked, results=answer.results, opened=answer.opened)
    return McpAnswer(
        text=text,
        pictures=[McpPicture(mime=shown.mime, data=shown.data) for shown in answer.pictures],
    )


DOOR = Door(connected=connected, tools=tools, call=call)
mcp_server_module.on_start.append(_start)
mcp_server_module.on_stop.append(network.close)
