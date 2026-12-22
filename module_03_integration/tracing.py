"""Readable terminal tracing for MCP connections and ReAct steps."""

from __future__ import annotations

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, ToolMessage

from module_02_mcp_application.agent import AgentRun, MCPAgent
from module_02_mcp_application.mcp_manager import MCPManager
from shared.helpers import print_header, truncate


def print_servers(manager: MCPManager) -> None:
    """Show connected servers, their info, and any connection errors."""
    print_header("MCP Servers")
    if not manager.connected_servers:
        print("No servers connected.")
    for name in manager.connected_servers:
        info = manager.server_info.get(name, "unknown")
        print(f"  ✅ {name}: {info}")
    for name, error in manager.connection_errors.items():
        print(f"  ❌ {name}: {error}")


def print_tools_by_server(manager: MCPManager) -> None:
    """Group discovered tools by their original MCP server."""
    print_header("MCP Tools (namespaced)")
    for server in manager.connected_servers:
        print(f"[{server}]")
        for tool in manager.find_tools(server):
            print(f"  - {tool.namespaced_name}")
            print(f"      original: {tool.original_name}")


def print_agent_trace(run: AgentRun) -> None:
    """Print the ReAct loop: tool selection, observations, final answer."""
    print_header("ReAct Trace")
    step = 0
    for message in run.messages:
        if isinstance(message, AIMessage):
            for call in message.tool_calls:
                step += 1
                print(f"{step}. 🤔 Agent selects tool: {call['name']}")
                print(f"      arguments: {call.get('args', {})}")
            if message.content and not message.tool_calls:
                step += 1
                print(f"{step}. ✅ Final answer:")
                print(f"      {message.content}")
        elif isinstance(message, ToolMessage):
            step += 1
            print(f"{step}. 🔧 Observation from {message.name}:")
            print(f"      {truncate(str(message.content), 700)}")


async def run_agent_and_trace(
    manager: MCPManager, model: BaseChatModel, request: str
) -> AgentRun:
    """Run the MCP agent and print its trace."""
    agent = MCPAgent(manager, model)
    run = await agent.run(request)
    print_agent_trace(run)
    return run
