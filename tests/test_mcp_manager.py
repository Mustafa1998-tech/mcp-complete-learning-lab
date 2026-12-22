"""Offline tests: multiple MCP sessions, namespacing, and error handling."""

from __future__ import annotations

import sys

import pytest

from module_02_mcp_application.config import MCPServerConfig, local_stdio_server
from module_02_mcp_application.mcp_manager import MCPManager
from module_02_mcp_application.tool_adapter import mcp_tools_to_langchain
from shared.helpers import tool_result_text
from shared.logging_config import setup_logging


async def test_multiple_sessions_and_tool_name_collisions() -> None:
    setup_logging("WARNING")
    servers = [local_stdio_server("alpha"), local_stdio_server("beta")]

    async with MCPManager(servers) as manager:
        assert set(manager.connected_servers) == {"alpha", "beta"}

        tools = manager.tools
        assert len(tools) == 8  # 4 tools x 2 servers
        names = [tool.namespaced_name for tool in tools]
        assert len(names) == len(set(names)), "namespaced tool names must be unique"

        alpha_sum = next(
            t for t in tools if t.server_name == "alpha" and t.original_name == "calculate_sum"
        )
        beta_sum = next(
            t for t in tools if t.server_name == "beta" and t.original_name == "calculate_sum"
        )
        # Same original MCP tool name on two different servers...
        assert alpha_sum.original_name == beta_sum.original_name
        # ...but distinct names for the agent.
        assert alpha_sum.namespaced_name != beta_sum.namespaced_name

        result = await manager.call_tool(alpha_sum.namespaced_name, {"a": 1, "b": 2})
        assert "3.0" in tool_result_text(result)

        result = await manager.call_tool(beta_sum.namespaced_name, {"a": 10, "b": 20})
        assert "30.0" in tool_result_text(result)


async def test_tool_adapter_invokes_mcp_tool() -> None:
    setup_logging("WARNING")
    async with MCPManager([local_stdio_server("local")]) as manager:
        adapter_tools = mcp_tools_to_langchain(manager.tools, manager)
        sum_tool = next(t for t in adapter_tools if t.name.endswith("calculate_sum"))
        output = await sum_tool.ainvoke({"a": 2, "b": 5})
        assert "7.0" in output


async def test_invalid_arguments_and_unknown_tool() -> None:
    setup_logging("WARNING")
    async with MCPManager([local_stdio_server("local")]) as manager:
        sum_tool = next(t for t in manager.tools if t.original_name == "calculate_sum")

        with pytest.raises(ValueError):
            await manager.call_tool(sum_tool.namespaced_name, {"a": 1})

        with pytest.raises(KeyError):
            await manager.call_tool("missing__tool", {})


async def test_broken_server_does_not_stop_others() -> None:
    setup_logging("CRITICAL")
    broken = MCPServerConfig(
        name="broken",
        transport="stdio",
        command=sys.executable,
        args=("this_server_does_not_exist.py",),
    )

    async with MCPManager([broken, local_stdio_server("good")]) as manager:
        assert "broken" in manager.connection_errors
        assert "good" in manager.connected_servers
        assert manager.tools
