"""Stage 3 - Custom MCP client for the Enhanced MCP Server.

Demonstrates all three server capabilities over STDIO:
  * Tools     : list_tools() + call_tool()
  * Resources : list_resources() + read_resource()
  * Prompts   : list_prompts() + get_prompt()

Run:
    python module_04_enhanced_server\\client.py
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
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

SERVER = PROJECT_ROOT / "module_04_enhanced_server" / "enhanced_server.py"
WORKSPACE = PROJECT_ROOT / "module_04_enhanced_server" / "workspace"


def print_resource(result: object) -> None:
    contents = getattr(result, "contents", [])
    for item in contents:
        text = getattr(item, "text", None)
        if text is not None:
            print(text)
        else:
            print(f"[non-text resource: {getattr(item, 'uri', '?')}]")


def print_prompt(result: object) -> None:
    print(f"Prompt: {getattr(result, 'description', '') or '(no description)'}")
    for message in getattr(result, "messages", []):
        content = getattr(message, "content", "")
        text = getattr(content, "text", content)
        print(f"[{message.role}] {text}")


async def run_client() -> None:
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(SERVER), "--transport", "stdio"],
        cwd=str(PROJECT_ROOT),
        env={
            **os.environ,
            "PYTHONUTF8": "1",
            "MCP_WORKSPACE": str(WORKSPACE),
            "MCP_ALLOW_WRITES": "0",
        },
    )

    async with stdio_client(params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            print_step("1) initialize()")
            init = await session.initialize()
            print(f"Server: {init.server_info.name} {init.server_info.version}")

            print_step("2) Tools")
            tools = await session.list_tools()
            print_tools(tools.tools)

            print_step("3) Resources")
            resources = await session.list_resources()
            for resource in resources.resources:
                print(f"  - {resource.uri}: {resource.name or ''}")
            templates = await session.list_resource_templates()
            for template in templates.resource_templates:
                print(f"  - template {template.uri_template}: {template.name or ''}")

            print_step("4) Prompts")
            prompts = await session.list_prompts()
            for prompt in prompts.prompts:
                print(f"  - {prompt.name}: {prompt.description or ''}")

            print_step("5) read_resource(workspace://info)")
            print_resource(await session.read_resource("workspace://info"))

            print_step("6) read_resource(workspace://files/README.md)")
            print_resource(await session.read_resource("workspace://files/README.md"))

            print_step("7) get_prompt(review_file)")
            prompt = await session.get_prompt(
                "review_file", {"path": "README.md"}
            )
            print_prompt(prompt)

            print_step("8) call_tool(read_file)")
            result = await session.call_tool("read_file", {"path": "README.md"})
            print(tool_result_text(result)[:800])

            print_step("9) call_tool(list_files)")
            result = await session.call_tool("list_files", {"relative_path": "."})
            print(tool_result_text(result))

            print_step("10) write_file without permission (expected error)")
            try:
                result = await session.call_tool(
                    "write_file",
                    {"path": "should_not_exist.txt", "content": "nope"},
                )
                print(tool_result_text(result))
            except Exception as exc:  # noqa: BLE001 - intentional error demo
                print(f"Handled as expected -> {describe_exception(exc)}")

            print_step("11) path outside the workspace (expected error)")
            try:
                result = await session.call_tool("read_file", {"path": "../client.py"})
                print(tool_result_text(result))
            except Exception as exc:  # noqa: BLE001 - intentional error demo
                print(f"Handled as expected -> {describe_exception(exc)}")

    print("\nSession closed.")


async def main() -> int:
    try:
        await run_client()
    except KeyboardInterrupt:
        return 130
    except Exception as exc:  # noqa: BLE001 - top-level connection guard
        print(f"\nConnection failed: {describe_exception(exc)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    configure_console()
    load_environment()
    print_header("Stage 3 - Custom MCP Client")
    raise SystemExit(asyncio.run(main()))
