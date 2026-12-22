"""High-level facade that wires the custom client components together."""

from __future__ import annotations

from mcp.types import InitializeResult

from module_04_custom_mcp_client.config import ClientConfig
from module_04_custom_mcp_client.connection_manager import MCPConnectionManager
from module_04_custom_mcp_client.prompt_manager import PromptManager
from module_04_custom_mcp_client.resource_manager import ResourceManager
from module_04_custom_mcp_client.tool_manager import ToolManager


class MCPLabClient:
    """One connection with tool/resource/prompt managers."""

    def __init__(self, config: ClientConfig | None = None) -> None:
        self.connection = MCPConnectionManager(config)
        self.tools: ToolManager | None = None
        self.resources: ResourceManager | None = None
        self.prompts: PromptManager | None = None

    @property
    def connected(self) -> bool:
        return self.connection.connected

    @property
    def init_result(self) -> InitializeResult | None:
        return self.connection.init_result

    async def connect(self) -> InitializeResult:
        init_result = await self.connection.connect()
        session = self.connection.session
        if session is None:  # pragma: no cover - defensive
            raise RuntimeError("Connection succeeded without a session.")
        self.tools = ToolManager(session)
        self.resources = ResourceManager(session)
        self.prompts = PromptManager(session)
        return init_result

    async def close(self) -> None:
        await self.connection.close()
        self.tools = None
        self.resources = None
        self.prompts = None

    async def __aenter__(self) -> "MCPLabClient":
        await self.connect()
        return self

    async def __aexit__(self, exc_type: object, exc: object, tb: object) -> None:
        await self.close()
