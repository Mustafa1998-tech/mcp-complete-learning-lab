"""Prompt discovery and retrieval."""

from __future__ import annotations

from mcp import ClientSession
from mcp.types import GetPromptResult, Prompt


class PromptManager:
    """A thin layer over MCP prompt methods."""

    def __init__(self, session: ClientSession) -> None:
        self._session = session
        self._prompts: dict[str, Prompt] = {}

    async def list_prompts(self) -> list[Prompt]:
        result = await self._session.list_prompts()
        self._prompts = {prompt.name: prompt for prompt in result.prompts}
        return list(result.prompts)

    def get_prompt_definition(self, name: str) -> Prompt:
        prompt = self._prompts.get(name)
        if prompt is None:
            available = ", ".join(sorted(self._prompts)) or "(none)"
            raise KeyError(f"Unknown prompt '{name}'. Available: {available}")
        return prompt

    async def get_prompt(
        self, name: str, arguments: dict[str, str] | None = None
    ) -> GetPromptResult:
        if not self._prompts:
            await self.list_prompts()
        prompt = self.get_prompt_definition(name)
        provided = arguments or {}
        required = {
            argument.name
            for argument in (prompt.arguments or [])
            if argument.required
        }
        missing = required - set(provided)
        if missing:
            raise ValueError(f"Missing required prompt arguments: {sorted(missing)}")
        return await self._session.get_prompt(name, provided)
