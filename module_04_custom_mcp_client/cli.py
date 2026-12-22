"""Interactive terminal menu for the custom MCP client."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from module_04_custom_mcp_client.client import MCPLabClient  # noqa: E402
from shared.helpers import (  # noqa: E402
    configure_console,
    describe_exception,
    load_environment,
    print_header,
    print_tools,
    tool_result_text,
)
from shared.logging_config import setup_logging  # noqa: E402

MENU = """
[1] Connect to MCP Server
[2] List Tools
[3] Call Tool
[4] List Resources
[5] Read Resource
[6] List Prompts
[7] Get Prompt
[8] Server Information
[0] Exit
"""


class _ExitCLI(Exception):
    """Raised when stdin closes."""


async def _ask(message: str) -> str:
    try:
        return await asyncio.to_thread(input, message)
    except EOFError as exc:
        raise _ExitCLI from exc


def _parse_value(raw: str, schema_type: str | None) -> Any:
    if schema_type in {"number", "integer", "boolean", "array", "object"}:
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return raw
    return raw


async def _list_tools(client: MCPLabClient) -> None:
    assert client.tools is not None
    print_tools(await client.tools.list_tools())


async def _call_tool(client: MCPLabClient) -> None:
    assert client.tools is not None
    tools = await client.tools.list_tools()
    for index, tool in enumerate(tools, start=1):
        print(f"  {index}. {tool.name}")
    raw = (await _ask("Tool number: ")).strip()
    if not raw.isdigit() or not 1 <= int(raw) <= len(tools):
        print("Invalid tool number.")
        return
    tool = tools[int(raw) - 1]
    schema = tool.input_schema or {}
    properties: dict[str, Any] = schema.get("properties", {})
    required = set(schema.get("required", []))

    arguments: dict[str, Any] = {}
    for name, spec in properties.items():
        suffix = " (required)" if name in required else " (optional)"
        value = await _ask(f"  {name} [{spec.get('type', 'any')}]{suffix}: ")
        if value == "" and name not in required:
            continue
        arguments[name] = _parse_value(value, spec.get("type"))

    result = await client.tools.call_tool(tool.name, arguments)
    print(tool_result_text(result))


def _resource_text(result: Any) -> str:
    parts: list[str] = []
    for item in result.contents:
        text = getattr(item, "text", None)
        parts.append(text if text is not None else f"[non-text: {getattr(item, 'uri', '?')}]")
    return "\n".join(parts)


async def _list_resources(client: MCPLabClient) -> None:
    assert client.resources is not None
    resources = await client.resources.list_resources()
    for resource in resources:
        print(f"  - {resource.uri} | {resource.name or ''} | {resource.description or ''}")
    templates = await client.resources.list_templates()
    for template in templates:
        print(f"  - template {template.uri_template} | {template.description or ''}")


async def _read_resource(client: MCPLabClient) -> None:
    assert client.resources is not None
    await _list_resources(client)
    uri = (await _ask("Resource URI: ")).strip()
    result = await client.resources.read_resource(uri)
    print(_resource_text(result))


async def _list_prompts(client: MCPLabClient) -> None:
    assert client.prompts is not None
    prompts = await client.prompts.list_prompts()
    for prompt in prompts:
        args = ", ".join(a.name for a in (prompt.arguments or []))
        print(f"  - {prompt.name}: {prompt.description or ''} (args: {args or 'none'})")


async def _get_prompt(client: MCPLabClient) -> None:
    assert client.prompts is not None
    prompts = await client.prompts.list_prompts()
    for index, prompt in enumerate(prompts, start=1):
        print(f"  {index}. {prompt.name}")
    raw = (await _ask("Prompt number: ")).strip()
    if not raw.isdigit() or not 1 <= int(raw) <= len(prompts):
        print("Invalid prompt number.")
        return
    prompt = prompts[int(raw) - 1]
    arguments: dict[str, str] = {}
    for argument in prompt.arguments or []:
        value = await _ask(
            f"  {argument.name}{' (required)' if argument.required else ''}: "
        )
        if value or argument.required:
            arguments[argument.name] = value
    result = await client.prompts.get_prompt(prompt.name, arguments)
    print(f"Prompt: {result.description or ''}")
    for message in result.messages:
        content = message.content
        text = getattr(content, "text", content)
        print(f"[{message.role}] {text}")


def _show_server_info(client: MCPLabClient) -> None:
    init = client.init_result
    if init is None:
        print("Not connected.")
        return
    info = init.server_info
    print(f"Name:        {info.name}")
    print(f"Version:     {info.version}")
    print(f"Protocol:    {init.protocol_version}")
    print(f"Instructions:{init.instructions or ' (none)'}")
    print(f"Capabilities:{init.capabilities.model_dump(exclude_none=True)}")


async def run_cli() -> int:
    client = MCPLabClient()
    try:
        while True:
            print(MENU)
            choice = (await _ask("Select an option: ")).strip()

            if choice == "0":
                print("Goodbye.")
                return 0
            if choice == "1":
                if client.connected:
                    print("Already connected.")
                else:
                    init = await client.connect()
                    print(f"Connected to {init.server_info.name} {init.server_info.version}")
                continue
            if choice in {"2", "3", "4", "5", "6", "7", "8"} and not client.connected:
                print("Not connected. Use option 1 first.")
                continue

            try:
                if choice == "2":
                    await _list_tools(client)
                elif choice == "3":
                    await _call_tool(client)
                elif choice == "4":
                    await _list_resources(client)
                elif choice == "5":
                    await _read_resource(client)
                elif choice == "6":
                    await _list_prompts(client)
                elif choice == "7":
                    await _get_prompt(client)
                elif choice == "8":
                    _show_server_info(client)
                else:
                    print("Unknown option.")
            except Exception as exc:  # noqa: BLE001 - the menu must keep running
                print(f"Error: {describe_exception(exc)}")
    except _ExitCLI:
        print("\nInput closed - exiting.")
        return 0
    finally:
        await client.close()


if __name__ == "__main__":
    configure_console()
    load_environment()
    setup_logging("WARNING")
    print_header("Module 04 - Custom MCP Client")
    raise SystemExit(asyncio.run(run_cli()))
