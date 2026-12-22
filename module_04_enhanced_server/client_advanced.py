"""Stages 4-5 - Advanced MCP client over Streamable HTTP.

Demonstrates client-side MCP features:
  * Roots       : tells the server which filesystem roots the client allows.
  * Sampling    : the server asks the client's LLM to generate a summary.
  * Elicitation : the server asks the user to approve a write/delete.

Start the enhanced server first (writes enabled):

    $env:MCP_ALLOW_WRITES = "1"
    python module_04_enhanced_server\\enhanced_server.py --transport streamable-http --port 8000

Then run this client:

    python module_04_enhanced_server\\client_advanced.py

Non-interactive approval for demos/tests:
    $env:MCP_AUTO_APPROVE = "1"
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from mcp import ClientSession  # noqa: E402
from mcp.client.session import ClientRequestContext  # noqa: E402
from mcp.client.streamable_http import (  # noqa: E402
    create_mcp_http_client,
    streamable_http_client,
)
from mcp.types import (  # noqa: E402
    CreateMessageResult,
    ElicitResult,
    ErrorData,
    ListRootsResult,
    Root,
    TextContent,
)

from module_02_mcp_application.config import LLMSettings  # noqa: E402
from shared.helpers import (  # noqa: E402
    configure_console,
    describe_exception,
    load_environment,
    print_header,
    print_step,
    print_tools,
    tool_result_text,
)

WORKSPACE = PROJECT_ROOT / "module_04_enhanced_server" / "workspace"
DEFAULT_URL = "http://127.0.0.1:8000/mcp"


def _sampling_prompt(params: Any) -> str:
    parts: list[str] = []
    for message in getattr(params, "messages", []):
        content = getattr(message, "content", "")
        text = getattr(content, "text", None)
        if text:
            parts.append(text)
    return "\n".join(parts)


def _extractive_summary(prompt: str, max_lines: int = 6) -> str:
    lines = [line.strip() for line in prompt.splitlines() if line.strip()]
    selected = lines[:max_lines]
    return (
        "[No LLM configured: this is a simple extractive summary, not a model.]\n"
        + "\n".join(f"- {line}" for line in selected)
    )


async def list_roots_callback(
    context: ClientRequestContext,
) -> ListRootsResult | ErrorData:
    """Answer the server's Roots request with our workspace folder."""
    return ListRootsResult(
        roots=[Root(uri=WORKSPACE.resolve().as_uri(), name="workspace")]
    )


async def sampling_callback(
    context: ClientRequestContext, params: Any
) -> CreateMessageResult | ErrorData:
    """Generate text for the server using a local/hosted LLM if configured."""
    prompt = _sampling_prompt(params)
    settings = LLMSettings.from_env()
    model = settings.create_model()

    if model is None:
        text = _extractive_summary(prompt)
        model_name = "local-extractive-summary"
    else:
        system_prompt = getattr(params, "system_prompt", None) or (
            "You are a helpful assistant."
        )
        from langchain_core.messages import HumanMessage, SystemMessage

        response = await model.ainvoke(
            [SystemMessage(content=system_prompt), HumanMessage(content=prompt)]
        )
        text = str(response.content)
        model_name = settings.model

    return CreateMessageResult(
        role="assistant",
        content=TextContent(type="text", text=text),
        model=model_name,
    )


async def elicitation_callback(
    context: ClientRequestContext, params: Any
) -> ElicitResult | ErrorData:
    """Ask the terminal user to approve the server's write/delete request."""
    message = getattr(params, "message", str(params))
    schema = getattr(params, "requested_schema", {}) or {}
    print(f"\n[Elicitation] {message}")
    print(f"[Requested schema] {json.dumps(schema, ensure_ascii=False)}")

    if os.getenv("MCP_AUTO_APPROVE") == "1":
        answer = "y"
        print("[MCP_AUTO_APPROVE=1] approving automatically.")
    else:
        answer = await asyncio.to_thread(input, "Approve? [y/N]: ")

    approved = answer.strip().lower() in {"y", "yes"}
    content: dict[str, Any] = {}
    properties = schema.get("properties", {}) if isinstance(schema, dict) else {}
    if "approve" in properties:
        content["approve"] = approved
    if "reason" in properties:
        content["reason"] = "approved in terminal" if approved else "declined in terminal"
    return ElicitResult(action="accept", content=content)


async def run(url: str) -> None:
    async with create_mcp_http_client() as http_client:
        async with streamable_http_client(url, http_client=http_client) as (
            read_stream,
            write_stream,
        ):
            async with ClientSession(
                read_stream,
                write_stream,
                list_roots_callback=list_roots_callback,
                sampling_callback=sampling_callback,
                elicitation_callback=elicitation_callback,
            ) as session:
                print_step("1) initialize()")
                init = await session.initialize()
                print(f"Server: {init.server_info.name} {init.server_info.version}")
                print(f"Protocol: {init.protocol_version}")

                print_step("2) list_tools()")
                tools = await session.list_tools()
                print_tools(tools.tools)

                print_step("3) Roots - server asks which roots we expose")
                result = await session.call_tool("client_roots", {})
                print(tool_result_text(result))

                print_step("4) Sampling - server asks our LLM for a summary")
                result = await session.call_tool(
                    "summarize_file", {"path": "README.md"}
                )
                print(tool_result_text(result))

                print_step("5) Elicitation - write a file after approval")
                result = await session.call_tool(
                    "write_file",
                    {
                        "path": "approved_by_client.txt",
                        "content": "This file was written after client approval.\n",
                    },
                )
                print(tool_result_text(result))

                print_step("6) Read the file back")
                result = await session.call_tool(
                    "read_file", {"path": "approved_by_client.txt"}
                )
                print(tool_result_text(result))

                print_step("7) Elicitation - delete the file after approval")
                result = await session.call_tool(
                    "delete_file", {"path": "approved_by_client.txt"}
                )
                print(tool_result_text(result))

    print("\nSession closed.")


async def main(url: str) -> int:
    try:
        await run(url)
    except KeyboardInterrupt:
        return 130
    except Exception as exc:  # noqa: BLE001 - top-level connection guard
        print(f"\nAdvanced client failed: {describe_exception(exc)}", file=sys.stderr)
        print(
            "Tip: start the server with MCP_ALLOW_WRITES=1 and "
            "--transport streamable-http first.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    configure_console()
    load_environment()
    parser = argparse.ArgumentParser(description="Advanced MCP client")
    parser.add_argument("--url", default=DEFAULT_URL)
    args = parser.parse_args()
    print_header("Stages 4-5 - Roots, Sampling, Elicitation over HTTP")
    raise SystemExit(asyncio.run(main(args.url)))
