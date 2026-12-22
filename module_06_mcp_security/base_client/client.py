"""Permission-aware MCP client over STDIO.

Every tool call goes through PermissionManager. The raw MCP tool layer is
private; the only public way to execute a tool is ``call_tool()``, which
applies policy, risk, approval, revalidation, and audit.

Note: Python cannot stop a determined programmer from touching private
attributes. The guarantee here is architectural: no public API bypasses
the policy gate.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from mcp.types import (
    CallToolResult,
    GetPromptResult,
    InitializeResult,
    Prompt,
    ReadResourceResult,
    Resource,
    ResourceTemplate,
    Tool,
)

from module_04_custom_mcp_client.config import ClientConfig
from module_04_custom_mcp_client.connection_manager import MCPConnectionManager
from module_04_custom_mcp_client.prompt_manager import PromptManager
from module_04_custom_mcp_client.resource_manager import ResourceManager
from module_04_custom_mcp_client.tool_manager import ToolManager
from module_06_mcp_security.base_client.approval_manager import (
    ApprovalManager,
    ApprovalRequest,
)
from module_06_mcp_security.base_client.permission_manager import (
    AuditLog,
    PermissionManager,
)
from module_06_mcp_security.base_client.policy_engine import PolicyEngine

ApprovalCallback = Callable[[ApprovalRequest], Awaitable[bool]]


class PermissionAwareClient:
    """One STDIO MCP session guarded by a deterministic policy layer."""

    def __init__(
        self,
        config: ClientConfig | None = None,
        policy_path: Path | None = None,
        approval_callback: ApprovalCallback | None = None,
        elicitation_handler: Any | None = None,
        approvals: ApprovalManager | None = None,
        audit: AuditLog | None = None,
    ) -> None:
        session_kwargs: dict[str, Any] = {}
        if elicitation_handler is not None:
            session_kwargs["elicitation_callback"] = elicitation_handler

        self._connection = MCPConnectionManager(config, session_kwargs)
        self.policy = PolicyEngine.from_file(policy_path)
        self.permissions = PermissionManager(
            self.policy, approvals=approvals, audit=audit
        )
        self.approval_callback = approval_callback

        self._tools: ToolManager | None = None
        self._resources: ResourceManager | None = None
        self._prompts: PromptManager | None = None

    @property
    def connected(self) -> bool:
        return self._connection.connected

    @property
    def init_result(self) -> InitializeResult | None:
        return self._connection.init_result

    async def connect(self) -> InitializeResult:
        init = await self._connection.connect()
        session = self._connection.session
        if session is None:  # pragma: no cover - defensive
            raise RuntimeError("Connection succeeded without a session.")
        self._tools = ToolManager(session)
        self._resources = ResourceManager(session)
        self._prompts = PromptManager(session)
        return init

    async def close(self) -> None:
        await self._connection.close()
        self._tools = None
        self._resources = None
        self._prompts = None

    # ------------------------------------------------------ read-only helpers
    async def list_tools(self) -> list[Tool]:
        assert self._tools is not None, "Not connected"
        return await self._tools.list_tools()

    async def list_resources(self) -> list[Resource]:
        assert self._resources is not None, "Not connected"
        return await self._resources.list_resources()

    async def list_resource_templates(self) -> list[ResourceTemplate]:
        assert self._resources is not None, "Not connected"
        return await self._resources.list_templates()

    async def read_resource(self, uri: str) -> ReadResourceResult:
        assert self._resources is not None, "Not connected"
        return await self._resources.read_resource(uri)

    async def list_prompts(self) -> list[Prompt]:
        assert self._prompts is not None, "Not connected"
        return await self._prompts.list_prompts()

    async def get_prompt(
        self, name: str, arguments: dict[str, str] | None = None
    ) -> GetPromptResult:
        assert self._prompts is not None, "Not connected"
        return await self._prompts.get_prompt(name, arguments)

    # ---------------------------------------------------- guarded execution
    async def call_tool(
        self,
        name: str,
        arguments: dict[str, Any] | None = None,
        approval_callback: ApprovalCallback | None = None,
    ) -> CallToolResult:
        """The only public tool-execution path: always policy-checked."""
        if self._tools is None:
            raise RuntimeError("Not connected")
        args = arguments or {}
        callback = approval_callback or self.approval_callback

        async def execute() -> CallToolResult:
            assert self._tools is not None
            return await self._tools.call_tool(name, args)

        return await self.permissions.authorize_and_execute(
            name, args, execute, callback
        )

    async def __aenter__(self) -> "PermissionAwareClient":
        await self.connect()
        return self

    async def __aexit__(self, exc_type: object, exc: object, tb: object) -> None:
        await self.close()
