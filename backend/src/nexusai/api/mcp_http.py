"""The Front desk over Streamable HTTP, for this computer only (docs/NEXUSAI_MCP_PLAN.md).

The tools, limits, masking and log are the same door `nexusai-mcp` goes through. Each request
stands alone, with its connection's key, so switching one off holds from the next one."""

import asyncio
import ipaddress
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Any

from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.server.transport_security import TransportSecuritySettings
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import Receive, Scope, Send

from nexusai.contracts.errors import ApiError
from nexusai.contracts.mcp import CallMcpTool, McpAnswer, McpTools
from nexusai.kernel.module import CommandError, Context
from nexusai.modules.mcp_server import module as mcp_server
from nexusai.modules.mcp_server.protocol import Failed, server

# Stops a web page elsewhere from reaching it by a name that points here (DNS rebinding).
THIS_COMPUTER = TransportSecuritySettings(
    enable_dns_rebinding_protection=True,
    allowed_hosts=["127.0.0.1:*", "localhost:*", "[::1]:*"],
    allowed_origins=["http://127.0.0.1:*", "http://localhost:*", "http://[::1]:*"],
)


def bearer(request: Request) -> str:
    scheme, _, key = request.headers.get("authorization", "").partition(" ")
    return key if scheme.lower() == "bearer" else ""


def _here(request: Request) -> bool:
    try:
        return ipaddress.ip_address(request.client.host if request.client else "").is_loopback
    except ValueError:
        return False


class McpOverHttp:
    def __init__(self, context: Callable[[], Context | None], most_bytes: int) -> None:
        self._context = context
        self._most_bytes = most_bytes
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
        return await self._ask(mcp_server.tools, request)

    async def _call(self, request: Any, asked: CallMcpTool) -> McpAnswer:
        return await self._ask(mcp_server.call, request, asked)

    @asynccontextmanager
    async def running(self) -> AsyncIterator[None]:
        # A manager runs once, so each start of the app has its own.
        self._manager = StreamableHTTPSessionManager(
            server(self._tools, self._call),
            json_response=True,
            stateless=True,
            security_settings=THIS_COMPUTER,
            max_request_body_size=self._most_bytes,
        )
        async with self._manager.run():
            yield

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        request = Request(scope)
        refused = None
        ctx = self._context()
        if not _here(request):
            refused = 403, "mcp.elsewhere", "Only agents on the same computer can connect."
        elif ctx is None or self._manager is None:
            refused = 409, "home.not_ready", "NexusAI isn't set up or unlocked yet."
        else:
            try:
                # Before the body is read, so only a key that's accepted gets that far.
                await asyncio.to_thread(mcp_server.connected, ctx, bearer(request))
            except CommandError as error:
                refused = error.status, error.code, error.message
        if refused:
            status, code, message = refused
            body = ApiError(code=code, message=message).model_dump(mode="json")
            await JSONResponse(body, status_code=status)(scope, receive, send)
            return
        assert self._manager is not None
        await self._manager.handle_request(scope, receive, send)
