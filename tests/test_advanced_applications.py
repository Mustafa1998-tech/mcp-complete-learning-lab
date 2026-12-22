"""Offline tests: Module 05 HTTP client, Roots, Sampling, Elicitation, GUI."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from mcp.types import (
    CreateMessageResult,
    ElicitResult,
    ErrorData,
    TextContent,
)

from module_05_advanced_applications.http_client import HttpConfig, MCPHttpClient
from shared.logging_config import setup_logging

ROOT = Path(__file__).resolve().parents[1]
ENHANCED_SERVER = ROOT / "module_04_enhanced_server" / "enhanced_server.py"


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_for_port(port: int, timeout: float = 20.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                return
        except OSError:
            time.sleep(0.2)
    raise TimeoutError(f"Server did not start on port {port}")


@pytest.fixture()
def advanced_server(tmp_path: Path) -> Iterator[tuple[str, Path]]:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    (workspace / "hello.txt").write_text("hello from workspace", encoding="utf-8")

    port = _free_port()
    env = {
        **os.environ,
        "MCP_WORKSPACE": str(workspace),
        "MCP_ALLOW_WRITES": "1",
        "MCP_REQUIRE_APPROVAL": "1",
        "PYTHONUTF8": "1",
    }
    proc = subprocess.Popen(
        [
            sys.executable,
            str(ENHANCED_SERVER),
            "--transport",
            "streamable-http",
            "--port",
            str(port),
        ],
        cwd=str(ROOT),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        _wait_for_port(port)
        yield f"http://127.0.0.1:{port}/mcp", workspace
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()


async def _no_sampling(context: Any, params: Any) -> ErrorData:
    return ErrorData(code=-1, message="no sampling in this test")


async def _sampling_ok(context: Any, params: Any) -> CreateMessageResult:
    return CreateMessageResult(
        role="assistant",
        content=TextContent(type="text", text="CANNED SUMMARY"),
        model="test-model",
    )


async def _sampling_rejected(context: Any, params: Any) -> ErrorData:
    return ErrorData(code=-32001, message="Sampling rejected by the host")


async def _sampling_provider_error(context: Any, params: Any) -> ErrorData:
    return ErrorData(code=-32003, message="LLM provider down")


async def _elicitation_accept(context: Any, params: Any) -> ElicitResult:
    return ElicitResult(
        action="accept", content={"approve": True, "reason": "test"}
    )


async def _elicitation_decline(context: Any, params: Any) -> ElicitResult:
    return ElicitResult(
        action="accept", content={"approve": False, "reason": "test decline"}
    )


async def test_http_client_lifecycle_and_capabilities(
    advanced_server: tuple[str, Path],
) -> None:
    setup_logging("CRITICAL")
    url, workspace = advanced_server
    client = MCPHttpClient(HttpConfig(url=url, roots=(workspace,)))
    try:
        init = await client.connect()
        assert init.server_info.name == "Enhanced MCP Server"
        dumped = init.capabilities.model_dump(exclude_none=True)
        assert {"tools", "resources", "prompts"} <= set(dumped)

        tools = await client.list_tools()
        assert len(tools) >= 3
        resources = await client.list_resources()
        assert len(resources) >= 2
        templates = await client.list_resource_templates()
        assert templates
        prompts = await client.list_prompts()
        assert len(prompts) >= 2

        result = await client.call_tool("read_root_file", {"path": "hello.txt"})
        assert not result.is_error

        resource = await client.read_resource("workspace://info")
        assert resource.contents

        prompt = await client.get_prompt("review_file", {"path": "hello.txt"})
        assert prompt.messages
    finally:
        await client.close()
    assert not client.connected


async def test_roots_update(advanced_server: tuple[str, Path], tmp_path: Path) -> None:
    setup_logging("CRITICAL")
    url, workspace = advanced_server
    second_root = tmp_path / "second_root"
    second_root.mkdir()

    async with MCPHttpClient(HttpConfig(url=url, roots=(workspace,))) as client:
        first = await client.call_tool("client_roots", {})
        assert str(workspace).split("\\")[-1] in str(first.content)

        await client.set_roots([second_root])
        second = await client.call_tool("client_roots", {})
        assert "second_root" in str(second.content)


async def test_sampling_accepted(advanced_server: tuple[str, Path]) -> None:
    setup_logging("CRITICAL")
    url, workspace = advanced_server
    async with MCPHttpClient(
        HttpConfig(url=url, roots=(workspace,), sampling_handler=_sampling_ok)
    ) as client:
        result = await client.call_tool("summarize_file", {"path": "hello.txt"})
        assert "CANNED SUMMARY" in str(result.content)


@pytest.mark.parametrize(
    ("handler", "expected"),
    [
        (_sampling_rejected, "Sampling rejected by the host"),
        (_sampling_provider_error, "LLM provider down"),
    ],
)
async def test_sampling_rejected_or_provider_failure(
    advanced_server: tuple[str, Path], handler: Any, expected: str
) -> None:
    setup_logging("CRITICAL")
    url, workspace = advanced_server
    async with MCPHttpClient(
        HttpConfig(url=url, roots=(workspace,), sampling_handler=handler)
    ) as client:
        result = await client.call_tool("summarize_file", {"path": "hello.txt"})
        assert "Sampling failed" in str(result.content)
        assert expected in str(result.content)


async def test_elicitation_approves_write_then_delete(
    advanced_server: tuple[str, Path],
) -> None:
    setup_logging("CRITICAL")
    url, workspace = advanced_server
    async with MCPHttpClient(
        HttpConfig(
            url=url, roots=(workspace,), elicitation_handler=_elicitation_accept
        )
    ) as client:
        written = await client.call_tool(
            "write_file", {"path": "approved.txt", "content": "approved"}
        )
        assert not written.is_error
        assert (workspace / "approved.txt").read_text(encoding="utf-8") == "approved"

        deleted = await client.call_tool("delete_file", {"path": "approved.txt"})
        assert not deleted.is_error
        assert not (workspace / "approved.txt").exists()


async def test_elicitation_declined(advanced_server: tuple[str, Path]) -> None:
    setup_logging("CRITICAL")
    url, workspace = advanced_server
    async with MCPHttpClient(
        HttpConfig(
            url=url, roots=(workspace,), elicitation_handler=_elicitation_decline
        )
    ) as client:
        result = await client.call_tool(
            "write_file", {"path": "denied.txt", "content": "no"}
        )
        assert result.is_error
        assert not (workspace / "denied.txt").exists()


async def test_http_connection_failure() -> None:
    setup_logging("CRITICAL")
    client = MCPHttpClient(HttpConfig(url="http://127.0.0.1:1/mcp"))
    with pytest.raises(Exception):
        await client.connect()
    assert not client.connected


def test_gui_smoke() -> None:
    tkinter = pytest.importorskip("tkinter")
    from module_05_advanced_applications.gui_app import MCPGuiApp

    root = tkinter.Tk()
    root.withdraw()
    app = MCPGuiApp(root)
    root.update()
    app.shutdown()
    root.destroy()
