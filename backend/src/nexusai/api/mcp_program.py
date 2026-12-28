"""`nexusai-mcp`: what another agent starts to read through NexusAI, and the terminal command that
makes and changes connections, as Integrations does (docs/NEXUSAI_MCP_PLAN.md).

It holds no logic and never opens the database: it passes each call to the running app, which
decides. As an MCP server it has only its connection's key. The terminal commands are the person's
own, so they use the app's install token, as the app's window does.
"""

import argparse
import asyncio
import os
import sys
from typing import Any, get_args

import httpx
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server

from nexusai.api.security import MCP_PATH, TOKEN_FILE, TOKEN_HEADER
from nexusai.contracts.mcp import CallMcpTool, McpAnswer, McpTools, Place
from nexusai.kernel.config import load_config
from nexusai.kernel.home import PORT_FILE, app_data_dir
from nexusai.modules.mcp_server.protocol import Failed, server
from nexusai.modules.mcp_server.setup import KEY_NAME

CALL_SECONDS = 60.0
GROUPS = ("mail", "tasks")
NOT_RUNNING = "NexusAI isn't running. Open it, then try again."


def _address() -> str:
    port = os.environ.get("NEXUSAI_PORT")
    if not port:
        try:
            port = (app_data_dir() / PORT_FILE).read_text(encoding="utf-8").strip()
        except OSError:
            port = str(load_config().port)
    return f"http://127.0.0.1:{port}"


async def _ask(method: str, path: str, headers: dict[str, str], body: Any = None) -> Any:
    try:
        # Never through a company proxy: this stays on the computer. The address is looked up each
        # time, since the app may have been started again since.
        async with httpx.AsyncClient(
            base_url=_address(), timeout=CALL_SECONDS, trust_env=False
        ) as client:
            response = await client.request(method, path, headers=headers, json=body)
            answer = response.json()
    except httpx.ConnectError as error:
        raise Failed(NOT_RUNNING) from error
    except httpx.TimeoutException as error:
        raise Failed("NexusAI took too long to answer. Try again.") from error
    except (httpx.HTTPError, ValueError) as error:
        raise Failed("NexusAI didn't answer as expected. Check it's running and up to date.") from (
            error
        )
    if response.status_code != 200:
        raise Failed(str(answer.get("message") or "NexusAI refused that."))
    return answer


# The MCP server


def _server(key: str) -> Server[Any]:
    headers = {"authorization": f"Bearer {key}"}

    async def tools(_: Any) -> McpTools:
        return McpTools.model_validate(await _ask("GET", MCP_PATH, headers))

    async def call(_: Any, asked: CallMcpTool) -> McpAnswer:
        return McpAnswer.model_validate(
            await _ask("POST", MCP_PATH, headers, asked.model_dump(mode="json"))
        )

    return server(tools, call)


async def _serve(key: str) -> None:
    desk = _server(key)
    async with stdio_server() as (read, write):
        await desk.run(read, write, desk.create_initialization_options())


# The terminal commands


def _app(kind: str, name: str, body: dict[str, Any]) -> Any:
    try:
        token = (app_data_dir() / TOKEN_FILE).read_text(encoding="utf-8").strip()
    except OSError as error:
        raise Failed("NexusAI hasn't been opened on this computer yet.") from error
    return asyncio.run(_ask("POST", f"/api/{kind}/{name}", {TOKEN_HEADER: token}, body))


def _find(name: str) -> dict[str, Any]:
    found: list[dict[str, Any]] = _app("queries", "mcp.connections", {})["connections"]
    for connection in found:
        if connection["name"].casefold() == name.casefold():
            return connection
    raise Failed(f"There's no connection called {name}.")


def _reads(connection: dict[str, Any]) -> str:
    folders = [
        *(["everything the AI reads"] if connection["all_read"] else []),
        *connection["folders"],
        *(["all of Kept private"] if connection["all_kept"] else []),
        *(f"{name} (Kept private)" for name in connection["kept_folders"]),
        *(place.capitalize() for place in connection["places"]),
    ]
    days = connection["days"]
    groups = [group for group in GROUPS if connection[group]]
    return ", ".join(
        [
            f"{' and '.join(groups) or 'nothing'} from {' + '.join(folders) or 'no folders'}",
            f"last {days} days" if days else "all dates",
            "attachments and documents"
            if connection["attachments"]
            else "no attachments or documents",
            *(["open to other machines"] if connection["network"] else []),
        ]
    )


def _show(connection: dict[str, Any]) -> None:
    state = "on" if connection["on"] else "off"
    if not connection["connected"]:
        state = "not connected"
    used = (connection["last_used"] or "never")[:16].replace("T", " ")
    print(f"{connection['name']} ({state}): {_reads(connection)}. Last used: {used}")


def _limits(args: argparse.Namespace) -> dict[str, Any]:
    """Only what was typed, so a change leaves the rest as it is."""
    body: dict[str, Any] = {}
    if args.folder:
        body |= {"all_read": False, "folders": args.folder}
    if args.all_folders or args.no_folders:
        body |= {"all_read": args.all_folders, "folders": []}
    if args.kept:
        body |= {"all_kept": False, "kept_folders": args.kept}
    if args.all_kept or args.no_kept:
        body |= {"all_kept": args.all_kept, "kept_folders": []}
    if args.place or args.no_places:
        body["places"] = args.place or []
    for group in GROUPS:
        if getattr(args, group):
            body[group] = getattr(args, group) == "on"
    if args.days:
        body["days"] = None if args.days == "all" else int(args.days)
    if args.attachments:
        body["attachments"] = args.attachments == "on"
    if args.machines:
        body["network"] = args.machines == "any"
    return body


def _add(args: argparse.Namespace) -> None:
    added = _app("commands", "mcp.add", {"name": args.name, **_limits(args)})
    _show(added["connection"])
    print("\nPaste these lines into the other agent's MCP settings:\n")
    _print_setup(added["connection"], args.http)


def _print_setup(connection: dict[str, Any], http: bool) -> None:
    found = _app("queries", "mcp.setup", {"id": connection["id"]})
    if not found["key"]:
        raise Failed(f"{connection['name']} has no saved key. See its page in Integrations.")
    print(found["http" if http else "stdio"])


def _setup(args: argparse.Namespace) -> None:
    _print_setup(_find(args.name), args.http)


def _change(args: argparse.Namespace) -> None:
    body = {"id": _find(args.name)["id"], **_limits(args)}
    if args.rename:
        body["name"] = args.rename
    if args.switch:
        body["on"] = args.switch == "on"
    if len(body) == 1:
        raise Failed("Say what to change. See nexusai-mcp change --help.")
    _show(_app("commands", "mcp.update", body))


def _list(_: argparse.Namespace) -> None:
    found = _app("queries", "mcp.connections", {})["connections"]
    for connection in found:
        _show(connection)
    if not found:
        print("No connections yet. Make one with: nexusai-mcp add NAME")


def _remove(args: argparse.Namespace) -> None:
    connection = _find(args.name)
    _app("commands", "mcp.remove", {"id": connection["id"]})
    print(f"Removed {connection['name']}. Its key no longer works.")


def _log(args: argparse.Namespace) -> None:
    query = {"connection": _find(args.name)["id"]} if args.name else {}
    for call in reversed(_app("queries", "mcp.calls", query)["calls"]):
        opened = f", opened {', '.join(map(str, call['opened']))}" if call["opened"] else ""
        outcome = call["error"] or f"{call['results']} results{opened}"
        time = call["time"][:19].replace("T", " ")
        print(f"{time} UTC | {call['name']} | {call['tool']} {call['asked']} | {outcome}")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="nexusai-mcp",
        description="Lets other agents read your mail and tasks through NexusAI, within limits you"
        " set."
        f" With no command it's the MCP server they start, with their key in {KEY_NAME}.",
    )
    commands = parser.add_subparsers(title="commands")
    limits = argparse.ArgumentParser(add_help=False)
    which = limits.add_mutually_exclusive_group()
    which.add_argument(
        "--folder", action="append", help="only this folder and those in it (repeat for more)"
    )
    which.add_argument(
        "--all-folders", action="store_true", help="everything the AI reads, as when it's made"
    )
    which.add_argument("--no-folders", action="store_true", help="nothing the AI reads")
    private = limits.add_mutually_exclusive_group()
    private.add_argument(
        "--kept", action="append", metavar="FOLDER", help="also this Kept private folder"
    )
    private.add_argument("--all-kept", action="store_true", help="also all of Kept private")
    private.add_argument("--no-kept", action="store_true", help="no Kept private folders")
    places = limits.add_mutually_exclusive_group()
    places.add_argument(
        "--place", action="append", choices=get_args(Place), help="also this (repeat for more)"
    )
    places.add_argument("--no-places", action="store_true", help="none of those")
    for group in GROUPS:
        limits.add_argument(f"--{group}", choices=["on", "off"], help=f"let it read {group}")
    limits.add_argument("--days", choices=["30", "90", "365", "all"], help="how far back")
    limits.add_argument(
        "--attachments",
        choices=["on", "off"],
        help="let it list and read attachments and documents",
    )
    limits.add_argument(
        "--machines",
        choices=["this", "any"],
        help="over HTTP, this computer only or any machine (not encrypted: a trusted network only)",
    )

    way = argparse.ArgumentParser(add_help=False)
    way.add_argument("--http", action="store_true", help="for Streamable HTTP instead of stdio")
    add = commands.add_parser("add", parents=[limits, way], help="connect another agent")
    add.add_argument("name")
    add.set_defaults(run=_add)
    lines = commands.add_parser("setup", parents=[way], help="the lines to paste, again")
    lines.add_argument("name")
    lines.set_defaults(run=_setup)
    commands.add_parser("list", help="the connections and what each reads").set_defaults(run=_list)
    change = commands.add_parser("change", parents=[limits], help="change only what you give")
    change.add_argument("name")
    change.add_argument("--rename", metavar="NAME")
    change.add_argument("--switch", choices=["on", "off"])
    change.set_defaults(run=_change)
    remove = commands.add_parser("remove", help="stop its key for good")
    remove.add_argument("name")
    remove.set_defaults(run=_remove)
    seen = commands.add_parser("log", help="what the agents asked for")
    seen.add_argument("name", nargs="?")
    seen.set_defaults(run=_log)
    return parser


def run() -> None:
    parser = _parser()
    args = parser.parse_args()
    if hasattr(args, "run"):
        try:
            args.run(args)
        except Failed as error:
            sys.exit(str(error))
        return
    key = os.environ.get(KEY_NAME, "").strip()
    if not key:
        parser.print_usage(sys.stderr)
        sys.exit(f"{KEY_NAME} isn't set. nexusai-mcp add NAME makes a key.")
    asyncio.run(_serve(key))


if __name__ == "__main__":
    run()
