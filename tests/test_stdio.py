"""Offline test: MCP connection over STDIO."""

from __future__ import annotations

import os
import sys

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

from shared.helpers import tool_result_text
from shared.logging_config import setup_logging

DEMO_SERVER = "local_servers/demo_server.py"


async def test_stdio_connection_discovery_and_call() -> None:
    setup_logging("WARNING")
    params = StdioServerParameters(
        command=sys.executable,
        args=[DEMO_SERVER, "--transport", "stdio"],
        env={**os.environ, "PYTHONUTF8": "1"},
    )

    async with stdio_client(params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            init = await session.initialize()
            assert init.server_info.name == "MCP Learning Demo Server"

            tools = await session.list_tools()
            names = {tool.name for tool in tools.tools}
            assert {"get_server_info", "get_current_datetime", "calculate_sum", "get_learning_message"} <= names

            result = await session.call_tool("calculate_sum", {"a": 4, "b": 6})
            assert not result.is_error
            assert "10.0" in tool_result_text(result)
