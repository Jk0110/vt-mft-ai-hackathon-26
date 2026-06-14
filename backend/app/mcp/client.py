"""Thin async wrapper around the python ``mcp`` SDK.

Supports both stdio servers (e.g. ``npx -y @azure-devops/mcp``) and remote
HTTP/SSE servers (e.g. Microsoft Learn MCP, Work IQ MCP).
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any, AsyncIterator

from mcp import ClientSession, StdioServerParameters
from mcp.client.sse import sse_client
from mcp.client.stdio import stdio_client

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class StdioMCP:
    command: str
    args: list[str]
    env: dict[str, str] | None = None


@dataclass(frozen=True, slots=True)
class SseMCP:
    url: str
    headers: dict[str, str] | None = None


MCPTarget = StdioMCP | SseMCP


class MCPClient:
    """Per-call MCP session helper.

    MCP sessions are intentionally short-lived: each call opens a session,
    invokes the tool, and closes the transport. This keeps the request
    lifecycle simple and avoids long-running stdio subprocesses.
    """

    def __init__(self, target: MCPTarget) -> None:
        self._target = target

    @asynccontextmanager
    async def _session(self) -> AsyncIterator[ClientSession]:
        if isinstance(self._target, StdioMCP):
            params = StdioServerParameters(
                command=self._target.command,
                args=self._target.args,
                env=self._target.env,
            )
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    yield session
        else:
            async with sse_client(self._target.url, headers=self._target.headers) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    yield session

    async def list_tools(self) -> list[dict[str, Any]]:
        async with self._session() as s:
            res = await s.list_tools()
            return [t.model_dump() for t in res.tools]

    async def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> Any:
        async with self._session() as s:
            res = await s.call_tool(name, arguments or {})
            # The MCP SDK returns a CallToolResult whose ``content`` is a list of
            # text/image/resource blocks. Surface text content as a list of strings.
            return [block.model_dump() for block in res.content]
