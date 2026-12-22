"""Tool Adapter: MCP tool definitions -> LangChain StructuredTool."""

from __future__ import annotations

from typing import Any

from langchain_core.tools import StructuredTool

from module_02_mcp_application.mcp_manager import ManagedTool, MCPManager
from shared.helpers import tool_result_text


def mcp_tool_to_langchain(
    managed: ManagedTool, manager: MCPManager
) -> StructuredTool:
    """Wrap one MCP tool as a LangChain tool the agent can call.

    The namespaced name (``server__tool``) is preserved, and the original
    server name is included in the description so the model knows where
    the tool comes from.
    """

    async def call_mcp_tool(**kwargs: Any) -> str:
        result = await manager.call_tool(managed.namespaced_name, kwargs)
        return tool_result_text(result)

    call_mcp_tool.__name__ = managed.namespaced_name
    call_mcp_tool.__doc__ = managed.description

    return StructuredTool(
        name=managed.namespaced_name,
        description=f"[server: {managed.server_name}] {managed.description}",
        args_schema=managed.input_schema,
        coroutine=call_mcp_tool,
    )


def mcp_tools_to_langchain(
    tools: list[ManagedTool], manager: MCPManager
) -> list[StructuredTool]:
    """Convert every discovered MCP tool."""
    return [mcp_tool_to_langchain(tool, manager) for tool in tools]
