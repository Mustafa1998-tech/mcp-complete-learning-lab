"""Module 1 - MCP client over the STDIO transport.

The client launches local_servers/demo_server.py as a child process and
speaks MCP over its stdin/stdout. It then initializes the session,
discovers tools, calls them, and closes everything cleanly.
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from mcp import ClientSession  # noqa: E402
from mcp.client.stdio import StdioServerParameters, stdio_client  # noqa: E402

from shared.helpers import (  # noqa: E402
    configure_console,
    describe_exception,
    load_environment,
    print_header,
    print_step,
    print_tools,
    tool_result_text,
)

DEMO_SERVER = PROJECT_ROOT / "local_servers" / "demo_server.py"


async def run_stdio_lab() -> None:
    """Connect to the local demo server over STDIO and exercise it."""
    server_params = StdioServerParameters(
        command=sys.executable,
        args=[str(DEMO_SERVER), "--transport", "stdio"],
        cwd=str(PROJECT_ROOT),
        env={**os.environ, "PYTHONUTF8": "1"},
    )

    print(f"Server subprocess: {sys.executable} {DEMO_SERVER} --transport stdio")
    print("Transport: STDIO (stdin/stdout of a child process)")

    async with stdio_client(server_params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            print_step("1) initialize()")
            init_result = await session.initialize()
            info = init_result.server_info
            print(f"Server: {info.name} {info.version}")
            print(f"Protocol version: {init_result.protocol_version}")

            print_step("2) list_tools()")
            tools_result = await session.list_tools()
            print_tools(tools_result.tools)

            print_step("3) call_tool(calculate_sum)")
            result = await session.call_tool("calculate_sum", {"a": 10, "b": 5})
            print(tool_result_text(result))

            print_step("4) call_tool(get_learning_message)")
            result = await session.call_tool(
                "get_learning_message", {"topic": "STDIO transport"}
            )
            print(tool_result_text(result))

            print_step("5) unknown tool (expected error)")
            try:
                unknown = await session.call_tool("does_not_exist", {})
                print(tool_result_text(unknown))
                if unknown.is_error:
                    print("Handled as expected: tool error returned.")
            except Exception as exc:  # noqa: BLE001 - intentional error demo
                print(f"Handled as expected -> {describe_exception(exc)}")

            print_step("6) invalid arguments (expected error)")
            try:
                bad = await session.call_tool("calculate_sum", {"a": 1})
                print(tool_result_text(bad))
                if bad.is_error:
                    print("Handled as expected: validation rejected the call.")
            except Exception as exc:  # noqa: BLE001 - intentional error demo
                print(f"Handled as expected -> {describe_exception(exc)}")

    print("\nSession closed and subprocess stopped.")


async def main() -> int:
    try:
        await run_stdio_lab()
    except KeyboardInterrupt:
        return 130
    except Exception as exc:  # noqa: BLE001 - top-level connection guard
        print(f"\nSTDIO connection failed: {describe_exception(exc)}", file=sys.stderr)
        print("Tip: activate .venv and check local_servers/demo_server.py.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    configure_console()
    load_environment()
    print_header("Module 1 - STDIO Transport")
    raise SystemExit(asyncio.run(main()))
