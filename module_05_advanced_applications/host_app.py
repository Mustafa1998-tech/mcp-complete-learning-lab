"""AI-powered MCP Host over Streamable HTTP.

Responsibilities:
  * Connect to an MCP server and discover its tools.
  * Let a configurable LLM drive those tools through the LangGraph agent.
  * Route server-initiated Sampling requests to the host LLM, but only
    after a host policy check / user approval.
  * Never give MCP servers direct access to LLM credentials.

Run:
    python module_05_advanced_applications\\host_app.py --request "..."

The server must be running, for example:
    $env:MCP_ALLOW_WRITES = "1"
    python module_04_enhanced_server\\enhanced_server.py --transport streamable-http --port 8020
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from langchain_core.messages import HumanMessage, SystemMessage  # noqa: E402
from mcp.types import (  # noqa: E402
    CreateMessageResult,
    ElicitResult,
    ErrorData,
    TextContent,
)

from module_02_mcp_application.agent import run_react_agent  # noqa: E402
from module_02_mcp_application.config import LLMSettings  # noqa: E402
from module_02_mcp_application.tool_adapter import build_structured_tool  # noqa: E402
from module_03_integration.tracing import print_agent_trace  # noqa: E402
from module_05_advanced_applications.config import HostSettings  # noqa: E402
from module_05_advanced_applications.http_client import (  # noqa: E402
    HttpConfig,
    MCPHttpClient,
)
from shared.helpers import (  # noqa: E402
    configure_console,
    describe_exception,
    load_environment,
    print_header,
    print_tools,
    tool_result_text,
    truncate,
)
from shared.logging_config import setup_logging  # noqa: E402


async def _approve(question: str, auto_approve: bool) -> bool:
    if auto_approve:
        print(f"{question} -> auto-approved")
        return True
    answer = await asyncio.to_thread(input, f"{question} [y/N]: ")
    return answer.strip().lower() in {"y", "yes"}


def _sampling_prompt(params: Any) -> str:
    parts: list[str] = []
    for message in getattr(params, "messages", []):
        content = getattr(message, "content", "")
        text = getattr(content, "text", None)
        if text:
            parts.append(text)
    return "\n".join(parts)


def _make_sampling_handler(auto_approve: bool):
    async def sampling_handler(context: Any, params: Any):
        print_header("Sampling request from MCP server")
        prompt = _sampling_prompt(params)
        print(truncate(prompt, 700))

        if not await _approve("Allow this server to use the host LLM?", auto_approve):
            return ErrorData(code=-32001, message="Sampling rejected by the host")

        settings = LLMSettings.from_env()
        model = settings.create_model()
        if model is None:
            return ErrorData(
                code=-32002,
                message="No LLM configured in the host (set LLM_MODEL and LLM_API_KEY or LLM_BASE_URL)",
            )

        system_prompt = getattr(params, "system_prompt", None) or (
            "You are a concise, accurate assistant."
        )
        try:
            response = await model.ainvoke(
                [SystemMessage(content=system_prompt), HumanMessage(content=prompt)]
            )
        except Exception as exc:  # noqa: BLE001 - report provider failure to server
            return ErrorData(
                code=-32003, message=f"LLM provider error: {describe_exception(exc)}"
            )

        return CreateMessageResult(
            role="assistant",
            content=TextContent(type="text", text=str(response.content)),
            model=settings.model,
        )

    return sampling_handler


def _make_elicitation_handler(auto_approve: bool):
    async def elicitation_handler(context: Any, params: Any):
        print_header("Elicitation request from MCP server")
        message = getattr(params, "message", str(params))
        print(message)
        approved = await _approve("Approve this operation?", auto_approve)

        schema = getattr(params, "requested_schema", {}) or {}
        properties = schema.get("properties", {}) if isinstance(schema, dict) else {}
        content: dict[str, Any] = {}
        if "approve" in properties:
            content["approve"] = approved
        if "reason" in properties:
            content["reason"] = "host policy decision"
        return ElicitResult(action="accept", content=content)

    return elicitation_handler


def _tool_coroutine(client: MCPHttpClient, tool_name: str):
    async def call_tool(**kwargs: Any) -> str:
        result = await client.call_tool(tool_name, kwargs)
        return tool_result_text(result)

    return call_tool


async def run_host(settings: HostSettings) -> int:
    sampling_handler = _make_sampling_handler(settings.auto_approve)
    elicitation_handler = _make_elicitation_handler(settings.auto_approve)

    client = MCPHttpClient(
        HttpConfig(
            url=settings.url,
            roots=settings.roots,
            sampling_handler=sampling_handler,  # type: ignore[arg-type]
            elicitation_handler=elicitation_handler,  # type: ignore[arg-type]
        )
    )

    async with client:
        init = client.init_result
        assert init is not None
        print_header("Connected MCP Server")
        print(f"Name: {init.server_info.name} {init.server_info.version}")
        print(f"Protocol: {init.protocol_version}")
        print(f"Capabilities: {init.capabilities.model_dump(exclude_none=True)}")
        print(f"Roots exposed to server: {[str(path) for path in settings.roots]}")

        tools = await client.list_tools()
        print_tools(tools)

        model = LLMSettings.from_env().create_model()
        if model is None:
            print(
                "\nNo LLM configured. The HTTP MCP connection and tool discovery "
                "succeeded, but agent reasoning is skipped.\n"
                "Set LLM_MODEL and LLM_API_KEY, or LLM_BASE_URL for a local model."
            )
            return 0

        langchain_tools = [
            build_structured_tool(
                name=tool.name,
                description=f"[{init.server_info.name}] {tool.description or ''}",
                input_schema=tool.input_schema or {"type": "object"},
                coroutine=_tool_coroutine(client, tool.name),
            )
            for tool in tools
        ]

        request = settings.request
        if not request:
            request = await asyncio.to_thread(input, "Your request: ")
        if not request.strip():
            print("Empty request.")
            return 1

        run = await run_react_agent(
            model,
            langchain_tools,
            request,
            recursion_limit=settings.recursion_limit,
        )
        print_agent_trace(run)
        print("\nFINAL ANSWER:")
        print(run.answer or "(no final answer)")
    return 0


async def main(settings: HostSettings) -> int:
    try:
        return await run_host(settings)
    except KeyboardInterrupt:
        return 130
    except Exception as exc:  # noqa: BLE001 - top-level host guard
        print(f"\nHost failed: {describe_exception(exc)}", file=sys.stderr)
        print(
            "Tip: is the advanced MCP server running on the configured URL?",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    configure_console()
    load_environment()
    setup_logging("WARNING")

    defaults = HostSettings.from_env()
    parser = argparse.ArgumentParser(description="AI-powered MCP host")
    parser.add_argument("--url", default=defaults.url)
    parser.add_argument("--request", default=None)
    parser.add_argument(
        "--root",
        action="append",
        default=None,
        help="Approved workspace root (repeatable)",
    )
    parser.add_argument(
        "--auto-approve",
        action="store_true",
        default=defaults.auto_approve,
        help="Approve Sampling/Elicitation without prompting",
    )
    parser.add_argument("--recursion-limit", type=int, default=16)
    args = parser.parse_args()

    roots = tuple(Path(root).resolve() for root in args.root) if args.root else defaults.roots
    raise SystemExit(
        asyncio.run(
            main(
                HostSettings(
                    url=args.url,
                    roots=roots,
                    request=args.request,
                    auto_approve=args.auto_approve,
                    recursion_limit=args.recursion_limit,
                )
            )
        )
    )
