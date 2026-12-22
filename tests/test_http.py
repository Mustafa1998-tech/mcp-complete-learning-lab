"""Offline test: MCP connection over Streamable HTTP."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from shared.helpers import tool_result_text
from shared.logging_config import setup_logging

ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT / "module_01_existing_servers" / "http" / "server.py"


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
    raise TimeoutError(f"MCP HTTP server did not start on port {port}")


@pytest.fixture()
def http_server() -> Iterator[str]:
    port = _free_port()
    env = {**os.environ, "MCP_HTTP_PORT": str(port), "PYTHONUTF8": "1"}
    proc = subprocess.Popen(
        [sys.executable, str(SERVER)],
        cwd=str(ROOT),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        _wait_for_port(port)
        yield f"http://127.0.0.1:{port}/mcp"
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()


async def test_http_connection_discovery_and_call(http_server: str) -> None:
    setup_logging("WARNING")
    async with streamable_http_client(http_server) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            init = await session.initialize()
            assert init.server_info.name == "MCP Learning Demo Server"

            tools = await session.list_tools()
            assert len(tools.tools) == 4

            result = await session.call_tool("get_learning_message", {"topic": "HTTP"})
            assert not result.is_error
            assert "HTTP" in tool_result_text(result)
