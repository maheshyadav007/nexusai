"""The Front desk over Streamable HTTP (docs/NEXUSAI_MCP_PLAN.md): for this computer beside the
app's own routes, and for other machines on a server of its own that has nothing else on it.

The tools, limits, masking and log are the same door `nexusai-mcp` goes through. Each request
stands alone, with its connection's key, so switching one off holds from the next one."""

import asyncio
import ipaddress
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.server.transport_security import TransportSecuritySettings
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import Receive, Scope, Send

from nexusai.contracts.errors import ApiError
from nexusai.contracts.mcp import CallMcpTool, McpAnswer, McpConnection, McpTools
from nexusai.kernel.module import CommandError, Context
from nexusai.modules.mcp_server.protocol import Failed, server

MOST_BYTES = 64 * 1024
# Stops a web page elsewhere from reaching it by a name that points here (DNS rebinding).
THIS_COMPUTER = TransportSecuritySettings(
    enable_dns_rebinding_protection=True,
    allowed_hosts=["127.0.0.1:*", "localhost:*", "[::1]:*"],
    allowed_origins=["http://127.0.0.1:*", "http://localhost:*", "http://[::1]:*"],
)
# Other machines come by whatever name or address this one has. `_refusal` stops web pages there.
ANY_MACHINE = TransportSecuritySettings(enable_dns_rebinding_protection=False)


@dataclass(frozen=True)
class Door:
    """The one way in, which `module.py` keeps."""

    connected: Callable[[Context, str], McpConnection]
    tools: Callable[[Context, str], McpTools]
    call: Callable[[Context, str, CallMcpTool], McpAnswer]


def bearer(request: Request) -> str:
    scheme, _, key = request.headers.get("authorization", "").partition(" ")
    return key if scheme.lower() == "bearer" else ""


def _here(request: Request) -> bool:
    try:
        return ipaddress.ip_address(request.client.host if request.client else "").is_loopback
    except ValueError:
        return False


class McpOverHttp:
    def __init__(
        self, context: Callable[[], Context | None], door: Door, *, network: bool = False
    ) -> None:
        self._context = context
        self._door = door
        self._network = network
        self._manager: StreamableHTTPSessionManager | None = None

    async def _ask[T](self, work: Callable[..., T], request: Any, *asked: Any) -> T:
        ctx = self._context()
        if ctx is None:
            raise Failed("NexusAI isn't set up or unlocked yet.")
        try:
            return await asyncio.to_thread(work, ctx, bearer(request), *asked)
        except CommandError as error:
            raise Failed(error.message) from error

    async def _tools(self, request: Any) -> McpTools:
        return await self._ask(self._door.tools, request)

    async def _call(self, request: Any, asked: CallMcpTool) -> McpAnswer:
        return await self._ask(self._door.call, request, asked)

    @asynccontextmanager
    async def running(self) -> AsyncIterator[None]:
        # A manager runs once, so each start of the app has its own.
        self._manager = StreamableHTTPSessionManager(
            server(self._tools, self._call),
            json_response=True,
            stateless=True,
            security_settings=ANY_MACHINE if self._network else THIS_COMPUTER,
            max_request_body_size=MOST_BYTES,
        )
        async with self._manager.run():
            yield

    async def _refusal(self, request: Request) -> CommandError | None:
        """Before the body is read, so only a key that's accepted gets that far."""
        elsewhere = CommandError("mcp.elsewhere", "This agent is for the same computer only.", 403)
        # Agents aren't web pages, so on the network anything a browser page sends is refused.
        if self._network and "origin" in request.headers:
            return CommandError("request.refused", "Web pages can't connect.", 403)
        if not self._network and not _here(request):
            return elsewhere
        ctx = self._context()
        if ctx is None or self._manager is None:
            return CommandError("home.not_ready", "NexusAI isn't set up or unlocked yet.", 409)
        try:
            connection = await asyncio.to_thread(self._door.connected, ctx, bearer(request))
        except CommandError as error:
            return error
        return elsewhere if self._network and not connection.network else None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if refused := await self._refusal(Request(scope)):
            body = ApiError(code=refused.code, message=refused.message).model_dump(mode="json")
            await JSONResponse(body, status_code=refused.status)(scope, receive, send)
            return
        assert self._manager is not None
        await self._manager.handle_request(scope, receive, send)
