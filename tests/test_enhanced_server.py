"""Offline tests: sandboxed enhanced MCP server, Roots, Sampling, Elicitation."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

import pytest
from mcp import ClientSession
from mcp.client.session import ClientRequestContext
from mcp.client.stdio import StdioServerParameters, stdio_client
from mcp.types import (
    CreateMessageResult,
    ElicitResult,
    ListRootsResult,
    Root,
    TextContent,
)

from module_04_enhanced_server.permissions import WorkspaceSandbox
from shared.logging_config import setup_logging

ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT / "module_04_enhanced_server" / "enhanced_server.py"


def _params(workspace: Path, extra_env: dict[str, str] | None = None) -> StdioServerParameters:
    return StdioServerParameters(
        command=sys.executable,
        args=[str(SERVER), "--transport", "stdio"],
        cwd=str(ROOT),
        env={
            **os.environ,
            "PYTHONUTF8": "1",
            "MCP_WORKSPACE": str(workspace),
            **(extra_env or {}),
        },
    )


def _text_of(result: Any) -> str:
    return "\n".join(
        block.text for block in result.content if getattr(block, "type", None) == "text"
    )


def test_sandbox_blocks_paths_outside_workspace(tmp_path: Path) -> None:
    sandbox = WorkspaceSandbox(tmp_path)
    (tmp_path / "inside.txt").write_text("inside", encoding="utf-8")

    assert sandbox.read_text("inside.txt") == "inside"

    with pytest.raises(PermissionError):
        sandbox.resolve("../outside.txt")
    with pytest.raises(PermissionError):
        sandbox.resolve(str(tmp_path / "inside.txt"))  # absolute path


async def test_server_capabilities_and_permission_errors(tmp_path: Path) -> None:
    setup_logging("CRITICAL")
    (tmp_path / "sample.txt").write_text("sample content", encoding="utf-8")

    async with stdio_client(_params(tmp_path)) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            init = await session.initialize()
            assert init.server_info.name == "Enhanced MCP Server"

            tools = {tool.name for tool in (await session.list_tools()).tools}
            assert {
                "list_files",
                "read_file",
                "write_file",
                "client_roots",
                "read_root_file",
                "summarize_file",
            } <= tools

            resources = {str(r.uri) for r in (await session.list_resources()).resources}
            assert {"workspace://info", "workspace://files"} <= resources

            templates = {
                template.uri_template
                for template in (await session.list_resource_templates()).resource_templates
            }
            assert "workspace://files/{path}" in templates

            prompts = {prompt.name for prompt in (await session.list_prompts()).prompts}
            assert {"review_file", "summarize_file_prompt"} <= prompts

            resource = await session.read_resource("workspace://files/sample.txt")
            assert "sample content" in resource.contents[0].text  # type: ignore[union-attr]

            prompt = await session.get_prompt("review_file", {"path": "sample.txt"})
            assert prompt.messages

            read = await session.call_tool("read_file", {"path": "sample.txt"})
            assert not read.is_error
            assert "sample content" in _text_of(read)

            denied = await session.call_tool(
                "write_file", {"path": "new.txt", "content": "x"}
            )
            assert denied.is_error
            assert "Writes are disabled" in _text_of(denied)

            escaped = await session.call_tool("read_file", {"path": "../escape.txt"})
            assert escaped.is_error
            assert "not allowed" in _text_of(escaped)


async def test_roots_sampling_and_approved_write(tmp_path: Path) -> None:
    setup_logging("CRITICAL")
    (tmp_path / "sample.txt").write_text("content to summarize", encoding="utf-8")

    async def roots_callback(
        context: ClientRequestContext,
    ) -> ListRootsResult:
        return ListRootsResult(
            roots=[Root(uri=tmp_path.resolve().as_uri(), name="test-root")]
        )

    async def sampling_callback(
        context: ClientRequestContext, params: Any
    ) -> CreateMessageResult:
        return CreateMessageResult(
            role="assistant",
            content=TextContent(type="text", text="SAMPLED SUMMARY"),
            model="test-model",
        )

    async def elicitation_callback(
        context: ClientRequestContext, params: Any
    ) -> ElicitResult:
        return ElicitResult(
            action="accept", content={"approve": True, "reason": "test approval"}
        )

    params = _params(
        tmp_path, {"MCP_ALLOW_WRITES": "1", "MCP_REQUIRE_APPROVAL": "1"}
    )
    async with stdio_client(params) as (read_stream, write_stream):
        async with ClientSession(
            read_stream,
            write_stream,
            list_roots_callback=roots_callback,
            sampling_callback=sampling_callback,
            elicitation_callback=elicitation_callback,
        ) as session:
            await session.initialize()

            roots = await session.call_tool("client_roots", {})
            assert "test-root" in _text_of(roots)

            root_read = await session.call_tool(
                "read_root_file", {"path": "sample.txt"}
            )
            assert not root_read.is_error
            assert "content to summarize" in _text_of(root_read)

            root_escape = await session.call_tool(
                "read_root_file", {"path": "../escape.txt"}
            )
            assert root_escape.is_error

            summary = await session.call_tool(
                "summarize_file", {"path": "sample.txt"}
            )
            assert "SAMPLED SUMMARY" in _text_of(summary)

            written = await session.call_tool(
                "write_file", {"path": "approved.txt", "content": "approved!"}
            )
            assert not written.is_error
            assert (tmp_path / "approved.txt").read_text(encoding="utf-8") == "approved!"

            deleted = await session.call_tool(
                "delete_file", {"path": "approved.txt"}
            )
            assert not deleted.is_error
            assert not (tmp_path / "approved.txt").exists()
