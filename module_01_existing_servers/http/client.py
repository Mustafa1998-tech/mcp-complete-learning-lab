"""Module 1 - MCP client over Streamable HTTP.

Start the server first in another terminal:
    python module_01_existing_servers\\http\\server.py
Then run:
    python module_01_existing_servers\\http\\client.py
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from mcp import ClientSession  # noqa: E402
from mcp.client.streamable_http import streamable_http_client  # noqa: E402

from shared.helpers import (  # noqa: E402
    configure_console,
    describe_exception,
    load_environment,
    print_header,
    print_step,
    print_tools,
    tool_result_text,
)

DEFAULT_URL = "http://127.0.0.1:8000/mcp"


async def run_http_lab(url: str) -> None:
    print(f"Endpoint: {url}")
    print("Transport: Streamable HTTP (single /mcp endpoint)")

    async with streamable_http_client(url) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            print_step("1) initialize()")
            init_result = await session.initialize()
            info = init_result.server_info
            print(f"Server: {info.name} {info.version}")
            print(f"Protocol version: {init_result.protocol_version}")

            print_step("2) list_tools()")
            tools_result = await session.list_tools()
            print_tools(tools_result.tools)

            print_step("3) call every demonstrated tool")
            calls = [
                ("get_server_info", {}),
                ("get_current_datetime", {}),
                ("calculate_sum", {"a": 12.5, "b": 7.5}),
                ("get_learning_message", {"topic": "Streamable HTTP"}),
            ]
            for name, arguments in calls:
                result = await session.call_tool(name, arguments)
                print(f"\n[{name}]")
                print(tool_result_text(result))

            print_step("4) unknown tool (expected error)")
            try:
                unknown = await session.call_tool("does_not_exist", {})
                print(tool_result_text(unknown))
                if unknown.is_error:
                    print("Handled as expected: tool error returned.")
            except Exception as exc:  # noqa: BLE001 - intentional error demo
                print(f"Handled as expected -> {describe_exception(exc)}")

    print("\nSession closed.")


async def main(url: str) -> int:
    try:
        await run_http_lab(url)
    except KeyboardInterrupt:
        return 130
    except Exception as exc:  # noqa: BLE001 - top-level connection guard
        print(f"\nHTTP connection failed: {describe_exception(exc)}", file=sys.stderr)
        print(
            "Tip: start the server first: "
            "python module_01_existing_servers\\http\\server.py",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    configure_console()
    load_environment()
    parser = argparse.ArgumentParser(description="MCP Streamable HTTP client")
    parser.add_argument(
        "--url", default=os.getenv("MCP_HTTP_URL", DEFAULT_URL), help="MCP endpoint"
    )
    args = parser.parse_args()
    print_header("Module 1 - Streamable HTTP Transport")
    raise SystemExit(asyncio.run(main(args.url)))
