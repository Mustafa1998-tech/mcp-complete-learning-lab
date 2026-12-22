"""Reusable MCP client layer over Streamable HTTP.

This layer is shared by the GUI and the AI-powered Host. It owns the
transport/session lifecycle, advertises Roots, and forwards server-initiated
Sampling/Elicitation requests to handlers supplied by the application.
"""

from __future__ import annotations

from contextlib import AsyncExitStack
from dataclasses import dataclass, field
from pathlib import Path
from typing import Sequence

from mcp import ClientSession
from mcp.client.session import (
    ClientRequestContext,
    ElicitationFnT,
    SamplingFnT,
)
from mcp.client.streamable_http import (
    create_mcp_http_client,
    streamable_http_client,
)
from mcp.types import (
    CallToolResult,
    GetPromptResult,
    InitializeResult,
    ListRootsResult,
    ReadResourceResult,
    Resource,
    ResourceTemplate,
    Root,
    Tool,
    Prompt,
)

from module_04_custom_mcp_client.prompt_manager import PromptManager
from module_04_custom_mcp_client.resource_manager import ResourceManager
from module_04_custom_mcp_client.tool_manager import ToolManager
from shared.logging_config import get_logger


@dataclass(frozen=True)
class HttpConfig:
    """Settings for one Streamable HTTP connection."""

    url: str
    roots: tuple[Path, ...] = ()
    sampling_handler: SamplingFnT | None = field(default=None, repr=False)
    elicitation_handler: ElicitationFnT | None = field(default=None, repr=False)
    read_timeout_seconds: float = 120.0


class MCPHttpClient:
    """Own one MCP session over Streamable HTTP."""

    def __init__(self, config: HttpConfig) -> None:
        self.config = config
        self._stack: AsyncExitStack | None = None
        self._roots: list[Path] = [path.resolve() for path in config.roots]
        self.session: ClientSession | None = None
        self.init_result: InitializeResult | None = None
        self.tools: ToolManager | None = None
        self.resources: ResourceManager | None = None
        self.prompts: PromptManager | None = None
        self._log = get_logger("advanced.http_client")

    @property
    def connected(self) -> bool:
        return self.session is not None

    async def _list_roots_callback(
        self, context: ClientRequestContext
    ) -> ListRootsResult:
        return ListRootsResult(
            roots=[
                Root(uri=path.as_uri(), name=path.name or str(path))
                for path in self._roots
            ]
        )

    async def set_roots(self, roots: Sequence[Path]) -> None:
        """Replace approved roots and notify the server if connected."""
        self._roots = [path.resolve() for path in roots]
        if self.session is not None:
            await self.session.send_roots_list_changed()

    async def connect(self) -> InitializeResult:
        """Open the HTTP transport, create the session, and initialize MCP."""
        if self._stack is not None:
            raise RuntimeError("This HTTP client is already connected.")

        stack = AsyncExitStack()
        try:
            http_client = await stack.enter_async_context(create_mcp_http_client())
            read_stream, write_stream = await stack.enter_async_context(
                streamable_http_client(self.config.url, http_client=http_client)
            )

            session_kwargs: dict[str, object] = {
                "read_timeout_seconds": self.config.read_timeout_seconds,
            }
            if self._roots:
                session_kwargs["list_roots_callback"] = self._list_roots_callback
            if self.config.sampling_handler is not None:
                session_kwargs["sampling_callback"] = self.config.sampling_handler
            if self.config.elicitation_handler is not None:
                session_kwargs["elicitation_callback"] = (
                    self.config.elicitation_handler
                )

            session = await stack.enter_async_context(
                ClientSession(read_stream, write_stream, **session_kwargs)  # type: ignore[arg-type]
            )
            init_result = await session.initialize()
        except BaseException:
            await stack.aclose()
            raise

        self._stack = stack
        self.session = session
        self.init_result = init_result
        self.tools = ToolManager(session)
        self.resources = ResourceManager(session)
        self.prompts = PromptManager(session)
        self._log.info(
            "Connected to %s %s over Streamable HTTP",
            init_result.server_info.name,
            init_result.server_info.version,
        )
        return init_result

    async def close(self) -> None:
        stack, self._stack = self._stack, None
        self.session = None
        self.init_result = None
        self.tools = None
        self.resources = None
        self.prompts = None
        if stack is not None:
            await stack.aclose()

    async def list_tools(self) -> list[Tool]:
        assert self.tools is not None, "Not connected"
        return await self.tools.list_tools()

    async def call_tool(self, name: str, arguments: dict | None = None) -> CallToolResult:
        assert self.tools is not None, "Not connected"
        return await self.tools.call_tool(name, arguments)

    async def list_resources(self) -> list[Resource]:
        assert self.resources is not None, "Not connected"
        return await self.resources.list_resources()

    async def list_resource_templates(self) -> list[ResourceTemplate]:
        assert self.resources is not None, "Not connected"
        return await self.resources.list_templates()

    async def read_resource(self, uri: str) -> ReadResourceResult:
        assert self.resources is not None, "Not connected"
        return await self.resources.read_resource(uri)

    async def list_prompts(self) -> list[Prompt]:
        assert self.prompts is not None, "Not connected"
        return await self.prompts.list_prompts()

    async def get_prompt(
        self, name: str, arguments: dict[str, str] | None = None
    ) -> GetPromptResult:
        assert self.prompts is not None, "Not connected"
        return await self.prompts.get_prompt(name, arguments)

    async def __aenter__(self) -> "MCPHttpClient":
        await self.connect()
        return self

    async def __aexit__(self, exc_type: object, exc: object, tb: object) -> None:
        await self.close()
