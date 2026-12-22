"""Tool discovery, validation, and invocation."""

from __future__ import annotations

from typing import Any

import jsonschema
from mcp import ClientSession
from mcp.types import CallToolResult, Tool


class ToolManager:
    """A thin, validated layer over MCP tool methods."""

    def __init__(self, session: ClientSession) -> None:
        self._session = session
        self._tools: dict[str, Tool] = {}

    async def list_tools(self) -> list[Tool]:
        result = await self._session.list_tools()
        self._tools = {tool.name: tool for tool in result.tools}
        return list(result.tools)

    def get_tool(self, name: str) -> Tool:
        tool = self._tools.get(name)
        if tool is None:
            available = ", ".join(sorted(self._tools)) or "(none)"
            raise KeyError(f"Unknown tool '{name}'. Available: {available}")
        return tool

    async def call_tool(
        self, name: str, arguments: dict[str, Any] | None = None
    ) -> CallToolResult:
        if not self._tools:
            await self.list_tools()
        tool = self.get_tool(name)
        payload = arguments or {}
        if not isinstance(payload, dict):
            raise TypeError("Tool arguments must be a dictionary.")
        try:
            jsonschema.validate(instance=payload, schema=tool.input_schema or {})
        except jsonschema.ValidationError as exc:
            raise ValueError(f"Invalid arguments for '{name}': {exc.message}") from exc
        return await self._session.call_tool(name, payload)
