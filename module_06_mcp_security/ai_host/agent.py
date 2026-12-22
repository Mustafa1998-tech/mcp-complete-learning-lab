"""Turn MCP tools into LangChain tools that always pass the permission gate."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Sequence
from typing import Any, TypeVar

from langchain_core.tools import StructuredTool
from mcp.types import CallToolResult, Tool

from module_02_mcp_application.tool_adapter import build_structured_tool
from module_05_advanced_applications.http_client import MCPHttpClient
from module_06_mcp_security.base_client.approval_manager import ApprovalRequest
from module_06_mcp_security.base_client.permission_manager import (
    ApprovalRequired,
    PermissionDenied,
    PermissionManager,
)
from shared.helpers import tool_result_text

T = TypeVar("T")
ApprovalCallback = Callable[[ApprovalRequest], Awaitable[bool]]


def build_agent_tools(
    mcp_tools: Sequence[Tool],
    client: MCPHttpClient,
    permissions: PermissionManager,
    approval_callback: ApprovalCallback | None,
) -> list[StructuredTool]:
    """Wrap every MCP tool with policy, approval, and audit enforcement."""
    tools: list[StructuredTool] = []

    for definition in mcp_tools:

        async def call_tool(
            _tool_name: str = definition.name, **kwargs: Any
        ) -> str:
            async def execute() -> CallToolResult:
                return await client.call_tool(_tool_name, kwargs)

            try:
                result = await permissions.authorize_and_execute(
                    _tool_name, kwargs, execute, approval_callback
                )
            except PermissionDenied as exc:
                return f"PERMISSION DENIED: {exc}"
            except ApprovalRequired as exc:
                return f"APPROVAL REQUIRED: {exc.request.preview()}"
            return tool_result_text(result)

        tools.append(
            build_structured_tool(
                name=definition.name,
                description=(
                    f"[MCP tool] {definition.description or ''} "
                    "(all calls are policy-checked)"
                ),
                input_schema=definition.input_schema or {"type": "object"},
                coroutine=call_tool,
            )
        )
    return tools
