"""Offline tests: Module 04 custom MCP client."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from module_04_custom_mcp_client.client import MCPLabClient
from module_04_custom_mcp_client.config import ClientConfig
from shared.logging_config import setup_logging

ROOT = Path(__file__).resolve().parents[1]


async def test_custom_client_full_flow() -> None:
    setup_logging("CRITICAL")
    client = MCPLabClient()
    try:
        init = await client.connect()
        assert init.server_info.name == "Enhanced MCP Server"
        assert client.tools is not None
        assert client.resources is not None
        assert client.prompts is not None

        tools = await client.tools.list_tools()
        assert len(tools) >= 3

        resources = await client.resources.list_resources()
        assert len(resources) >= 2

        prompts = await client.prompts.list_prompts()
        assert len(prompts) >= 2

        result = await client.tools.call_tool("read_file", {"path": "README.md"})
        assert not result.is_error

        with pytest.raises(ValueError):
            await client.tools.call_tool("read_file", {})  # missing required path

        with pytest.raises(KeyError):
            await client.tools.call_tool("missing_tool", {})

        resource = await client.resources.read_resource("workspace://info")
        assert resource.contents

        prompt = await client.prompts.get_prompt("review_file", {"path": "README.md"})
        assert prompt.messages

        with pytest.raises(ValueError):
            await client.prompts.get_prompt("review_file", {})
    finally:
        await client.close()

    assert not client.connected


async def test_failed_connection_is_clean(tmp_path: Path) -> None:
    setup_logging("CRITICAL")
    config = ClientConfig(server_script=tmp_path / "missing_server.py", workspace=tmp_path)
    client = MCPLabClient(config)

    with pytest.raises(FileNotFoundError):
        await client.connect()

    assert not client.connected


def test_cli_smoke() -> None:
    result = subprocess.run(
        [sys.executable, str(ROOT / "module_04_custom_mcp_client" / "cli.py")],
        input="1\n2\n0\n",
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=str(ROOT),
        timeout=180,
    )
    assert result.returncode == 0, result.stderr
    assert "Discovered" in result.stdout
    assert "Goodbye." in result.stdout
