"""MCP Manager: connect to many MCP servers and keep their sessions alive.

Both transports are supported:
  * stdio             -> a child process (stdin/stdout)
  * streamable_http   -> an HTTP endpoint (/mcp)

Tools from different servers are exposed with a server namespace
(``server__tool``) so identical tool names never collide.
"""

from __future__ import annotations

import os
import re
from contextlib import AsyncExitStack
from dataclasses import dataclass
from typing import Any, Sequence

import jsonschema
from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client
from mcp.client.streamable_http import (
    create_mcp_http_client,
    streamable_http_client,
)
from mcp.types import CallToolResult, Tool

from module_02_mcp_application.config import MCPServerConfig, PROJECT_ROOT
from shared.helpers import describe_exception, tool_result_text
from shared.logging_config import get_logger


@dataclass(frozen=True)
class ManagedTool:
    """An MCP tool plus the identity of the server that owns it."""

    server_name: str
    original_name: str
    namespaced_name: str
    description: str
    input_schema: dict[str, Any]


def _sanitize(name: str) -> str:
    """Keep only characters that are safe in LangChain tool names."""
    cleaned = re.sub(r"[^A-Za-z0-9_-]", "_", name).strip("_")
    return cleaned or "tool"


class MCPManager:
    """Own the lifetime of several MCP client sessions."""

    def __init__(self, servers: Sequence[MCPServerConfig]) -> None:
        server_list = list(servers)
        names = [server.name for server in server_list]
        if len(names) != len(set(names)):
            raise ValueError("MCP server names must be unique.")

        self._servers = server_list
        self._stack = AsyncExitStack()
        self._sessions: dict[str, ClientSession] = {}
        self._server_info: dict[str, str] = {}
        self._errors: dict[str, str] = {}
        self._tools: list[ManagedTool] = []
        self._tool_index: dict[str, ManagedTool] = {}
        self._started = False
        self._closed = False
        self._log = get_logger("mcp.manager")

    # ------------------------------------------------------------------ lifecycle
    async def __aenter__(self) -> "MCPManager":
        await self.connect_all()
        return self

    async def __aexit__(self, exc_type: object, exc: object, tb: object) -> None:
        await self.close()

    async def connect_all(self, *, strict: bool = False) -> dict[str, str]:
        """Connect every configured server; return ``{server: error}``."""
        if self._started:
            raise RuntimeError("connect_all() can only be called once.")
        self._started = True

        for server in self._servers:
            try:
                await self._connect(server)
            except Exception as exc:  # noqa: BLE001 - one bad server must not stop the rest
                message = describe_exception(exc)
                self._errors[server.name] = message
                self._log.warning("Could not connect to %s: %s", server.name, message)

        await self.refresh_tools()

        if strict and self._errors:
            raise RuntimeError(f"Some MCP servers failed: {self._errors}")
        return dict(self._errors)

    async def _connect(self, server: MCPServerConfig) -> None:
        self._log.info("Connecting to MCP server '%s' (%s)", server.name, server.transport)

        if server.transport == "stdio":
            if not server.command:
                raise ValueError(f"stdio server '{server.name}' needs a command")
            env = {**os.environ, **server.env} if server.env else None
            params = StdioServerParameters(
                command=server.command,
                args=list(server.args),
                env=env,
                cwd=str(PROJECT_ROOT),
            )
            read_stream, write_stream = await self._stack.enter_async_context(
                stdio_client(params)
            )
        elif server.transport == "streamable_http":
            if not server.url:
                raise ValueError(f"HTTP server '{server.name}' needs a url")
            http_client = await self._stack.enter_async_context(
                create_mcp_http_client(headers=server.headers or None)
            )
            read_stream, write_stream = await self._stack.enter_async_context(
                streamable_http_client(server.url, http_client=http_client)
            )
        else:  # pragma: no cover - Literal is checked by type checkers
            raise ValueError(f"Unsupported transport: {server.transport}")

        session = await self._stack.enter_async_context(
            ClientSession(read_stream, write_stream)
        )
        init_result = await session.initialize()
        self._sessions[server.name] = session
        info = init_result.server_info
        self._server_info[server.name] = f"{info.name} {info.version}".strip()
        self._log.info("Connected to %s (%s)", server.name, self._server_info[server.name])

    async def close(self) -> None:
        """Close sessions and transports in reverse order."""
        if self._closed:
            return
        self._closed = True
        try:
            await self._stack.aclose()
        except Exception as exc:  # noqa: BLE001 - cleanup should not crash the lab
            self._log.warning("Error while closing MCP sessions: %s", describe_exception(exc))
        finally:
            self._sessions.clear()
            self._log.info("All MCP sessions closed.")

    # ------------------------------------------------------------------ tools
    async def refresh_tools(self) -> list[ManagedTool]:
        """Discover tools from every connected server and namespace them."""
        self._tools.clear()
        self._tool_index.clear()
        used_names: set[str] = set()

        for server in self._servers:
            session = self._sessions.get(server.name)
            if session is None:
                continue
            result = await session.list_tools()
            for tool in result.tools:
                base = f"{_sanitize(server.name)}__{_sanitize(tool.name)}"
                candidate = base
                suffix = 2
                while candidate in used_names:
                    candidate = f"{base}_{suffix}"
                    suffix += 1
                used_names.add(candidate)

                managed = ManagedTool(
                    server_name=server.name,
                    original_name=tool.name,
                    namespaced_name=candidate,
                    description=(tool.description or "").strip(),
                    input_schema=tool.input_schema or {"type": "object"},
                )
                self._tools.append(managed)
                self._tool_index[candidate] = managed

        self._log.info("Discovered %d MCP tool(s).", len(self._tools))
        return list(self._tools)

    @property
    def tools(self) -> list[ManagedTool]:
        return list(self._tools)

    @property
    def connected_servers(self) -> list[str]:
        return list(self._sessions)

    @property
    def connection_errors(self) -> dict[str, str]:
        return dict(self._errors)

    @property
    def server_info(self) -> dict[str, str]:
        return dict(self._server_info)

    def find_tools(self, server_name: str) -> list[ManagedTool]:
        return [tool for tool in self._tools if tool.server_name == server_name]

    async def call_tool(
        self, namespaced_name: str, arguments: dict[str, Any] | None = None
    ) -> CallToolResult:
        """Validate arguments, then execute the tool on its original server."""
        managed = self._tool_index.get(namespaced_name)
        if managed is None:
            available = ", ".join(sorted(self._tool_index)) or "(none)"
            raise KeyError(f"Unknown tool '{namespaced_name}'. Available: {available}")

        session = self._sessions.get(managed.server_name)
        if session is None:
            raise RuntimeError(f"Server '{managed.server_name}' is not connected.")

        payload = arguments or {}
        if not isinstance(payload, dict):
            raise TypeError("Tool arguments must be a dictionary.")
        try:
            jsonschema.validate(instance=payload, schema=managed.input_schema)
        except jsonschema.ValidationError as exc:
            raise ValueError(
                f"Invalid arguments for '{namespaced_name}': {exc.message}"
            ) from exc

        self._log.info(
            "Calling %s.%s as %s", managed.server_name, managed.original_name, namespaced_name
        )
        return await session.call_tool(managed.original_name, payload)

    async def call_tool_text(
        self, namespaced_name: str, arguments: dict[str, Any] | None = None
    ) -> str:
        result = await self.call_tool(namespaced_name, arguments)
        return tool_result_text(result)
