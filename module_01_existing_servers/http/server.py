"""Module 1 - run the local demo MCP server over Streamable HTTP.

Usage:
    python module_01_existing_servers\\http\\server.py
Endpoint:
    http://127.0.0.1:8000/mcp
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from local_servers.demo_server import mcp  # noqa: E402


def main() -> None:
    host = os.getenv("MCP_HTTP_HOST", "127.0.0.1")
    port = int(os.getenv("MCP_HTTP_PORT", "8000"))
    os.environ["DEMO_TRANSPORT"] = "streamable-http"
    if host not in {"127.0.0.1", "localhost", "::1"}:
        raise SystemExit("Refusing to bind outside localhost.")

    print(f"Starting MCP Streamable HTTP server on http://{host}:{port}/mcp")
    print("Press Ctrl+C to stop.")
    mcp.run(transport="streamable-http", host=host, port=port)


if __name__ == "__main__":
    main()
