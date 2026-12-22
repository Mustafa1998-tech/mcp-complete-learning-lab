"""Connect several MCP servers and optionally drive them with the ReAct agent."""

from __future__ import annotations

from typing import Sequence

from langchain_core.language_models import BaseChatModel

from module_02_mcp_application.agent import AgentRun
from module_02_mcp_application.config import MCPServerConfig
from module_02_mcp_application.mcp_manager import MCPManager
from module_03_integration.tracing import (
    print_servers,
    print_tools_by_server,
    run_agent_and_trace,
)


async def run_agent_with_servers(
    servers: Sequence[MCPServerConfig],
    request: str,
    model: BaseChatModel | None = None,
) -> AgentRun | None:
    """Open all servers, print them, then run the agent if a model exists."""
    async with MCPManager(servers) as manager:
        print_servers(manager)
        print_tools_by_server(manager)

        if model is None:
            print(
                "\nNo LLM configured. The MCP servers/tools above are still "
                "fully connected and usable; agent reasoning is skipped."
            )
            return None

        return await run_agent_and_trace(manager, model, request)
