"""Resource discovery and reading."""

from __future__ import annotations

from mcp import ClientSession
from mcp.types import ReadResourceResult, Resource, ResourceTemplate


class ResourceManager:
    """A thin layer over MCP resource methods."""

    def __init__(self, session: ClientSession) -> None:
        self._session = session

    async def list_resources(self) -> list[Resource]:
        result = await self._session.list_resources()
        return list(result.resources)

    async def list_templates(self) -> list[ResourceTemplate]:
        result = await self._session.list_resource_templates()
        return list(result.resource_templates)

    async def read_resource(self, uri: str) -> ReadResourceResult:
        if not uri.strip():
            raise ValueError("A resource URI is required.")
        return await self._session.read_resource(uri)
