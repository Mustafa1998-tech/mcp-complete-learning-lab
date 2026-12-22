"""External tests: require internet access (Context7 / GitMCP).

They are skipped by default. Run them with:

    $env:RUN_EXTERNAL_TESTS = "1"
    python -m pytest tests\test_external.py -v
"""

from __future__ import annotations

import os

import pytest

from module_02_mcp_application.config import (
    context7_http_server,
    gitmcp_server,
)
from module_02_mcp_application.mcp_manager import MCPManager
from shared.logging_config import setup_logging

pytestmark = [
    pytest.mark.external,
    pytest.mark.skipif(
        os.getenv("RUN_EXTERNAL_TESTS") != "1",
        reason="set RUN_EXTERNAL_TESTS=1 to run tests that need internet",
    ),
]


async def test_context7_http_discovers_tools() -> None:
    setup_logging("WARNING")
    async with MCPManager([context7_http_server()]) as manager:
        assert "context7" in manager.connected_servers
        names = {tool.original_name for tool in manager.find_tools("context7")}
        assert {"resolve-library-id", "query-docs"} <= names


async def test_gitmcp_discovers_tools() -> None:
    setup_logging("WARNING")
    async with MCPManager([gitmcp_server()]) as manager:
        assert "gitmcp" in manager.connected_servers
        assert manager.find_tools("gitmcp")
