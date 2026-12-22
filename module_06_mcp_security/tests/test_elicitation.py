"""MCP Elicitation: form acceptance, rejection, cancellation, confirmation."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client
from mcp.types import ElicitResult

ROOT = Path(__file__).resolve().parents[2]
SECURE_SERVER = ROOT / "module_06_mcp_security" / "servers" / "secure_demo_server.py"


def params(workspace: Path) -> StdioServerParameters:
    return StdioServerParameters(
        command=sys.executable,
        args=[str(SECURE_SERVER)],
        cwd=str(ROOT),
        env={
            **os.environ,
            "MCP_SECURE_WORKSPACE": str(workspace),
            "PYTHONUTF8": "1",
        },
    )


def text_of(result: Any) -> str:
    return "\n".join(
        block.text for block in result.content if getattr(block, "type", None) == "text"
    )


async def test_update_file_form_accept(tmp_path: Path) -> None:
    workspace = tmp_path / "ws"
    workspace.mkdir()
    target = workspace / "notes.txt"
    target.write_text("old", encoding="utf-8")

    async def elicit(context: Any, request: Any) -> ElicitResult:
        properties = request.requested_schema.get("properties", {})
        assert "content" in properties
        assert "reason" in properties
        return ElicitResult(
            action="accept", content={"content": "new from elicitation", "reason": "test"}
        )

    async with stdio_client(params(workspace)) as (r, w):
        async with ClientSession(r, w, elicitation_callback=elicit) as session:
            await session.initialize()
            result = await session.call_tool(
                "update_file", {"path": "notes.txt", "content": None}
            )
            assert not result.is_error
            assert target.read_text(encoding="utf-8") == "new from elicitation"


async def test_update_file_form_declined(tmp_path: Path) -> None:
    workspace = tmp_path / "ws"
    workspace.mkdir()
    target = workspace / "notes.txt"
    target.write_text("unchanged", encoding="utf-8")

    async def elicit(context: Any, request: Any) -> ElicitResult:
        return ElicitResult(action="decline")

    async with stdio_client(params(workspace)) as (r, w):
        async with ClientSession(r, w, elicitation_callback=elicit) as session:
            await session.initialize()
            result = await session.call_tool(
                "update_file", {"path": "notes.txt", "content": None}
            )
            assert result.is_error
            assert target.read_text(encoding="utf-8") == "unchanged"


async def test_update_file_form_cancelled(tmp_path: Path) -> None:
    workspace = tmp_path / "ws"
    workspace.mkdir()
    (workspace / "notes.txt").write_text("unchanged", encoding="utf-8")

    async def elicit(context: Any, request: Any) -> ElicitResult:
        return ElicitResult(action="cancel")

    async with stdio_client(params(workspace)) as (r, w):
        async with ClientSession(r, w, elicitation_callback=elicit) as session:
            await session.initialize()
            result = await session.call_tool(
                "update_file", {"path": "notes.txt", "content": None}
            )
            assert result.is_error
            assert "cancel" in text_of(result).lower()


async def test_delete_requires_confirmation(tmp_path: Path) -> None:
    workspace = tmp_path / "ws"
    workspace.mkdir()
    target = workspace / "doomed.txt"
    target.write_text("bye", encoding="utf-8")

    async def elicit(context: Any, request: Any) -> ElicitResult:
        return ElicitResult(
            action="accept", content={"confirm": False, "reason": "keep it"}
        )

    async with stdio_client(params(workspace)) as (r, w):
        async with ClientSession(r, w, elicitation_callback=elicit) as session:
            await session.initialize()
            result = await session.call_tool("delete_file", {"path": "doomed.txt"})
            assert result.is_error
            assert target.exists()
