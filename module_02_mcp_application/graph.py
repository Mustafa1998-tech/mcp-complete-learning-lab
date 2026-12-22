"""LangGraph ReAct workflow.

The graph is intentionally explicit so the ReAct loop is visible:

    START -> agent -> (tools_condition) -> tools -> agent -> ... -> END

``agent`` asks the chat model what to do. If the model requests tools,
``ToolNode`` executes them and their observations go back to ``agent``.
Otherwise the graph ends with the final answer.
"""

from __future__ import annotations

from typing import Sequence

from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.prebuilt import ToolNode, tools_condition


def build_react_graph(
    model: BaseChatModel, tools: Sequence[BaseTool]
) -> CompiledStateGraph:
    """Compile the ReAct graph for one model/tool-set combination."""
    tool_list = list(tools)
    if not tool_list:
        raise ValueError("The agent needs at least one tool.")

    model_with_tools = model.bind_tools(tool_list)
    tool_node = ToolNode(tool_list)

    async def call_model(state: MessagesState) -> dict:
        response = await model_with_tools.ainvoke(state["messages"])
        return {"messages": [response]}

    builder = StateGraph(MessagesState)
    builder.add_node("agent", call_model)
    builder.add_node("tools", tool_node)
    builder.add_edge(START, "agent")
    builder.add_conditional_edges("agent", tools_condition)
    builder.add_edge("tools", "agent")
    return builder.compile()
