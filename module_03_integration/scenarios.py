"""Four practical multi-server scenarios.

Every scenario runs real MCP calls. If an LLM is configured, the ReAct
agent chooses the tools. If not, the same tools are called directly so the
MCP integration can still be observed and verified.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from langchain_core.language_models import BaseChatModel  # noqa: E402

from module_01_existing_servers.context7.common import (  # noqa: E402
    extract_library_id,
)
from module_02_mcp_application.config import (  # noqa: E402
    LLMSettings,
    context7_http_server,
    gitmcp_server,
    local_stdio_server,
)
from module_02_mcp_application.mcp_manager import MCPManager, ManagedTool  # noqa: E402
from module_03_integration.tracing import (  # noqa: E402
    print_servers,
    print_tools_by_server,
    run_agent_and_trace,
)
from shared.helpers import (  # noqa: E402
    configure_console,
    describe_exception,
    load_environment,
    print_header,
    truncate,
    tool_result_text,
)
from shared.logging_config import setup_logging  # noqa: E402

SCENARIOS: dict[int, str] = {
    1: "Context7: retrieve library documentation",
    2: "GitMCP: inspect a public GitHub repository",
    3: "Context7 + GitMCP: compare docs with repository examples",
    4: "Local demo server + Context7 in one session",
}


async def _call_and_print(
    manager: MCPManager, tool: ManagedTool, arguments: dict, max_chars: int = 1800
) -> None:
    print(f"\n>>> {tool.namespaced_name}({arguments})")
    try:
        result = await manager.call_tool(tool.namespaced_name, arguments)
        print(truncate(tool_result_text(result), max_chars))
        if result.is_error:
            print("(the tool returned an error result)")
    except Exception as exc:  # noqa: BLE001 - scenario keeps going
        print(f"Tool call failed: {describe_exception(exc)}")


async def _direct_context7(
    manager: MCPManager,
    server: str,
    library: str,
    query: str,
    max_chars: int = 1800,
) -> None:
    """Resolve a library ID then fetch docs, without an LLM."""
    tools = manager.find_tools(server)
    resolve = next((t for t in tools if t.original_name == "resolve-library-id"), None)
    query_tool = next((t for t in tools if t.original_name == "query-docs"), None)
    if resolve is None or query_tool is None:
        print(f"Context7 tools are not available on '{server}'.")
        return

    print(f"\n>>> {resolve.namespaced_name}(libraryName={library!r})")
    try:
        resolved = await manager.call_tool(
            resolve.namespaced_name, {"libraryName": library, "query": query}
        )
    except Exception as exc:  # noqa: BLE001
        print(f"resolve-library-id failed: {describe_exception(exc)}")
        return

    resolved_text = tool_result_text(resolved)
    library_id = extract_library_id(resolved_text)
    if library_id is None:
        print("No library ID found. Server response:")
        print(truncate(resolved_text, 800))
        return
    print(f"Resolved library ID: {library_id}")

    await _call_and_print(
        manager, query_tool, {"libraryId": library_id, "query": query}, max_chars
    )


def _find_tool(
    manager: MCPManager, server: str, prefix: str, suffix: str
) -> ManagedTool | None:
    for tool in manager.find_tools(server):
        if tool.original_name.startswith(prefix) and tool.original_name.endswith(suffix):
            return tool
    return None


async def _scenario_1(model: BaseChatModel | None) -> None:
    print_header("Scenario 1 - Context7 documentation")
    request = (
        "Use Context7 to retrieve current Angular documentation about "
        "standalone components with signals, and summarize it."
    )
    async with MCPManager([context7_http_server()]) as manager:
        print_servers(manager)
        print_tools_by_server(manager)
        if model is not None:
            await run_agent_and_trace(manager, model, request)
        else:
            print("\nNo LLM configured: calling Context7 tools directly.")
            await _direct_context7(
                manager, "context7", "Angular", "standalone component with signals"
            )


async def _scenario_2(model: BaseChatModel | None) -> None:
    print_header("Scenario 2 - GitMCP public repository inspection")
    request = (
        "Use GitMCP to fetch the LangGraph documentation and summarize "
        "what LangGraph is."
    )
    async with MCPManager([gitmcp_server()]) as manager:
        print_servers(manager)
        print_tools_by_server(manager)
        if model is not None:
            await run_agent_and_trace(manager, model, request)
            return

        print("\nNo LLM configured: calling GitMCP tools directly.")
        fetch = _find_tool(manager, "gitmcp", "fetch_", "_documentation")
        if fetch is not None:
            await _call_and_print(manager, fetch, {}, max_chars=2500)
        search = _find_tool(manager, "gitmcp", "search_", "_documentation")
        if search is not None:
            await _call_and_print(
                manager, search, {"query": "create_react_agent"}, max_chars=1800
            )


async def _scenario_3(model: BaseChatModel | None) -> None:
    print_header("Scenario 3 - Context7 + GitMCP in one request")
    servers = [
        context7_http_server(),
        gitmcp_server("gitmcp-fastmcp", repo="prefecthq/fastmcp"),
    ]
    request = (
        "Get FastMCP documentation about defining tools with type hints from "
        "Context7, then search the FastMCP GitHub repository with GitMCP for "
        "real @mcp.tool examples, and compare documentation with code."
    )
    async with MCPManager(servers) as manager:
        print_servers(manager)
        print_tools_by_server(manager)
        if model is not None:
            await run_agent_and_trace(manager, model, request)
            return

        print("\nNo LLM configured: calling both servers directly.")
        await _direct_context7(
            manager, "context7", "FastMCP", "define a tool with type hints"
        )
        code_search = _find_tool(manager, "gitmcp-fastmcp", "search_", "_code")
        if code_search is not None:
            await _call_and_print(
                manager, code_search, {"query": "mcp.tool"}, max_chars=1800
            )
        print("\nCompare the documentation excerpt with the repository results above.")


async def _scenario_4(model: BaseChatModel | None) -> None:
    print_header("Scenario 4 - Local demo tools + Context7 in one session")
    servers = [local_stdio_server("local-demo"), context7_http_server("context7")]
    request = (
        "Use the local demo server to calculate 21 + 21, then use Context7 "
        "to get FastMCP documentation about defining tools."
    )
    async with MCPManager(servers) as manager:
        print_servers(manager)
        print_tools_by_server(manager)
        if model is not None:
            await run_agent_and_trace(manager, model, request)
            return

        print("\nNo LLM configured: calling both servers directly.")
        local_sum = next(
            (
                t
                for t in manager.find_tools("local-demo")
                if t.original_name == "calculate_sum"
            ),
            None,
        )
        if local_sum is not None:
            await _call_and_print(
                manager, local_sum, {"a": 21, "b": 21}, max_chars=500
            )
        await _direct_context7(
            manager, "context7", "FastMCP", "define a tool with type hints"
        )


_RUNNERS = {
    1: _scenario_1,
    2: _scenario_2,
    3: _scenario_3,
    4: _scenario_4,
}


async def run_scenario(number: int, model: BaseChatModel | None = None) -> None:
    """Run one scenario by number (1-4)."""
    runner = _RUNNERS.get(number)
    if runner is None:
        raise ValueError(f"Unknown scenario {number}. Choose 1-4.")
    await runner(model)


def list_scenarios() -> None:
    print_header("Scenarios")
    for number, title in SCENARIOS.items():
        print(f"  {number}. {title}")


async def _main(number: int | None) -> int:
    load_environment()
    setup_logging("WARNING")
    settings = LLMSettings.from_env()
    model = settings.create_model()
    print(settings.describe())

    if number is None:
        list_scenarios()
        return 0

    try:
        await run_scenario(number, model)
    except KeyboardInterrupt:
        return 130
    except Exception as exc:  # noqa: BLE001 - top-level scenario guard
        print(f"\nScenario {number} failed: {describe_exception(exc)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    configure_console()
    parser = argparse.ArgumentParser(description="Run a multi-server MCP scenario")
    parser.add_argument("--scenario", type=int, choices=sorted(SCENARIOS))
    args = parser.parse_args()
    raise SystemExit(asyncio.run(_main(args.scenario)))
