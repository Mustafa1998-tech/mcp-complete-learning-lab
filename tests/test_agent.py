"""Offline tests: LangGraph ReAct agent with a scripted (fake) chat model."""

from __future__ import annotations

from typing import Any

import pytest
from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import PrivateAttr

from module_02_mcp_application.agent import MCPAgent
from module_02_mcp_application.config import LLMSettings, local_stdio_server
from module_02_mcp_application.graph import build_react_graph
from module_02_mcp_application.mcp_manager import MCPManager
from shared.logging_config import setup_logging


class ScriptedChatModel(BaseChatModel):
    """A deterministic model for tests: returns the scripted responses."""

    responses: list[AIMessage]
    _index: int = PrivateAttr(default=0)

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        index = min(self._index, len(self.responses) - 1)
        self._index += 1
        return ChatResult(generations=[ChatGeneration(message=self.responses[index])])

    def bind_tools(self, tools: object, **kwargs: Any) -> "ScriptedChatModel":
        return self


def test_graph_requires_at_least_one_tool() -> None:
    model = ScriptedChatModel(responses=[AIMessage(content="hello")])
    with pytest.raises(ValueError):
        build_react_graph(model, [])


def test_llm_settings_without_credentials() -> None:
    assert LLMSettings(provider="none", model="anything").create_model() is None
    assert LLMSettings(model="anything").create_model() is None


def test_llm_settings_local_openai_compatible_endpoint() -> None:
    settings = LLMSettings(model="local-model", base_url="http://127.0.0.1:11434/v1")
    assert settings.is_configured
    assert settings.create_model() is not None


async def test_agent_selects_tool_and_returns_final_answer() -> None:
    setup_logging("WARNING")
    async with MCPManager([local_stdio_server("local")]) as manager:
        sum_tool = next(t for t in manager.tools if t.original_name == "calculate_sum")

        model = ScriptedChatModel(
            responses=[
                AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": sum_tool.namespaced_name,
                            "args": {"a": 2, "b": 3},
                            "id": "call_1",
                        }
                    ],
                ),
                AIMessage(content="The sum is 5."),
            ]
        )

        agent = MCPAgent(manager, model)
        run = await agent.run("What is 2 + 3?")

        assert len(run.tool_calls) == 1
        assert run.tool_calls[0]["name"] == sum_tool.namespaced_name
        assert run.observations and "5.0" in run.observations[0]
        assert run.answer == "The sum is 5."
