"""ReAct agent built on top of MCP tools and the LangGraph workflow."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Sequence

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langchain_core.tools import BaseTool

from module_02_mcp_application.graph import build_react_graph
from module_02_mcp_application.mcp_manager import MCPManager
from module_02_mcp_application.tool_adapter import mcp_tools_to_langchain

DEFAULT_SYSTEM_PROMPT = """You are a careful educational MCP agent.
You can call tools that come from several MCP servers. Tool names use the
form 'server__tool'. Always mention the server and tool you used, and base
your final answer only on the observations returned by the tools.
If a tool fails, explain the failure instead of inventing a result."""


@dataclass
class AgentRun:
    """Everything the agent produced during one request."""

    answer: str
    messages: list[BaseMessage]
    tool_calls: list[dict[str, Any]]
    observations: list[str]


async def run_react_agent(
    model: BaseChatModel,
    tools: Sequence[BaseTool],
    request: str,
    *,
    system_prompt: str = DEFAULT_SYSTEM_PROMPT,
    recursion_limit: int = 16,
) -> AgentRun:
    """Run the ReAct graph for an already-built tool list."""
    if not tools:
        raise ValueError("The agent needs at least one tool.")

    graph = build_react_graph(model, tools)
    result = await graph.ainvoke(
        {
            "messages": [
                SystemMessage(content=system_prompt),
                HumanMessage(content=request),
            ]
        },
        config={"recursion_limit": recursion_limit},
    )
    messages: list[BaseMessage] = result["messages"]

    tool_calls: list[dict[str, Any]] = []
    observations: list[str] = []
    for message in messages:
        if isinstance(message, AIMessage):
            for call in message.tool_calls:
                tool_calls.append({"name": call["name"], "args": call.get("args", {})})
        elif isinstance(message, ToolMessage):
            observations.append(str(message.content))

    answer = ""
    for message in reversed(messages):
        if (
            isinstance(message, AIMessage)
            and not message.tool_calls
            and isinstance(message.content, str)
            and message.content.strip()
        ):
            answer = message.content.strip()
            break

    return AgentRun(
        answer=answer,
        messages=messages,
        tool_calls=tool_calls,
        observations=observations,
    )


class MCPAgent:
    """Connect a chat model, MCP tools and the ReAct graph."""

    def __init__(
        self,
        manager: MCPManager,
        model: BaseChatModel,
        system_prompt: str = DEFAULT_SYSTEM_PROMPT,
        recursion_limit: int = 16,
    ) -> None:
        self.manager = manager
        self.model = model
        self.system_prompt = system_prompt
        self.recursion_limit = recursion_limit

    async def run(self, request: str) -> AgentRun:
        """Reason, select tools, observe results, and answer the request."""
        managed_tools = self.manager.tools
        if not managed_tools:
            raise RuntimeError(
                "No MCP tools are available. Connect at least one server first."
            )
        langchain_tools = mcp_tools_to_langchain(managed_tools, self.manager)
        return await run_react_agent(
            self.model,
            langchain_tools,
            request,
            system_prompt=self.system_prompt,
            recursion_limit=self.recursion_limit,
        )
