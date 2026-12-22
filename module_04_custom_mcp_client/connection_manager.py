"""Connection lifecycle for one STDIO MCP session."""

from __future__ import annotations

import os
import sys
from contextlib import AsyncExitStack
from typing import Any

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client
from mcp.types import InitializeResult

from module_04_custom_mcp_client.config import ClientConfig
from shared.logging_config import get_logger


class MCPConnectionManager:
    """Start a local MCP server and keep its session alive until close()."""

    def __init__(
        self,
        config: ClientConfig | None = None,
        session_kwargs: dict[str, Any] | None = None,
    ) -> None:
        self.config = config or ClientConfig.default()
        self.session_kwargs = dict(session_kwargs or {})
        self._stack: AsyncExitStack | None = None
        self.session: ClientSession | None = None
        self.init_result: InitializeResult | None = None
        self._log = get_logger("custom_client.connection")

    @property
    def connected(self) -> bool:
        return self.session is not None

    async def connect(self) -> InitializeResult:
        """Launch the server, open the session, and initialize MCP."""
        if self._stack is not None:
            raise RuntimeError("This connection manager is already connected.")

        stack = AsyncExitStack()
        try:
            if not self.config.server_script.is_file():
                raise FileNotFoundError(
                    f"MCP server script not found: {self.config.server_script}"
                )

            params = StdioServerParameters(
                command=sys.executable,
                args=[str(self.config.server_script), "--transport", "stdio"],
                cwd=str(self.config.server_script.parents[1]),
                env={
                    **os.environ,
                    "PYTHONUTF8": "1",
                    "MCP_WORKSPACE": str(self.config.workspace),
                    "MCP_ALLOW_WRITES": os.getenv("MCP_ALLOW_WRITES", "0"),
                },
            )
            read_stream, write_stream = await stack.enter_async_context(
                stdio_client(params)
            )
            session_options: dict[str, Any] = {
                "read_timeout_seconds": self.config.read_timeout_seconds,
                **self.session_kwargs,
            }
            session = await stack.enter_async_context(
                ClientSession(read_stream, write_stream, **session_options)
            )
            init_result = await session.initialize()
        except BaseException:
            await stack.aclose()
            raise

        self._stack = stack
        self.session = session
        self.init_result = init_result
        info = init_result.server_info
        self._log.info("Connected to %s %s", info.name, info.version)
        return init_result

    async def close(self) -> None:
        """Close the session and stop the server subprocess."""
        stack, self._stack = self._stack, None
        self.session = None
        self.init_result = None
        if stack is not None:
            await stack.aclose()
            self._log.info("MCP connection closed.")

    async def __aenter__(self) -> "MCPConnectionManager":
        await self.connect()
        return self

    async def __aexit__(self, exc_type: object, exc: object, tb: object) -> None:
        await self.close()
