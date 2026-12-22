"""Local educational MCP server used by the whole lab.

It exposes four safe demonstration tools and can run over either transport:

    python local_servers\\demo_server.py --transport stdio
    python local_servers\\demo_server.py --transport streamable-http --port 8000

Important: with STDIO, stdout carries MCP protocol messages, so all
human-readable messages are printed to stderr.
"""

from __future__ import annotations

import argparse
import math
import os
import sys
from datetime import datetime

from mcp.server.mcpserver import MCPServer

SERVER_NAME = "MCP Learning Demo Server"
SERVER_VERSION = "1.0.0"

mcp = MCPServer(
    SERVER_NAME,
    version=SERVER_VERSION,
    instructions=(
        "Educational MCP server. Provides safe local demonstration tools "
        "over STDIO or Streamable HTTP."
    ),
)


@mcp.tool()
def get_server_info() -> dict[str, str]:
    """Return basic information about this MCP server."""
    return {
        "name": SERVER_NAME,
        "version": SERVER_VERSION,
        "transport": os.getenv("DEMO_TRANSPORT", "stdio"),
        "purpose": "education",
    }


@mcp.tool()
def get_current_datetime() -> str:
    """Return the current local date and time in ISO 8601 format."""
    return datetime.now().astimezone().isoformat(timespec="seconds")


@mcp.tool()
def calculate_sum(a: float, b: float) -> float:
    """Add two finite numbers.

    Args:
        a: First number.
        b: Second number.
    """
    if not (math.isfinite(a) and math.isfinite(b)):
        raise ValueError("both numbers must be finite")
    return a + b


@mcp.tool()
def get_learning_message(topic: str = "MCP") -> str:
    """Return a short learning message about a topic.

    Args:
        topic: A short topic name (1-80 characters).
    """
    cleaned = topic.strip()
    if not cleaned:
        raise ValueError("topic must not be empty")
    if len(cleaned) > 80:
        raise ValueError("topic must be at most 80 characters")
    return (
        f"Learning about {cleaned}: an MCP client discovers tools with "
        "list_tools() and executes them with call_tool()."
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Local educational MCP server")
    parser.add_argument(
        "--transport",
        choices=("stdio", "streamable-http"),
        default="stdio",
        help="Transport to use (default: stdio)",
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    os.environ["DEMO_TRANSPORT"] = args.transport

    if args.transport == "stdio":
        print(
            f"{SERVER_NAME} v{SERVER_VERSION} running on stdio (logs go to stderr)",
            file=sys.stderr,
        )
        mcp.run(transport="stdio")
        return

    if args.host not in {"127.0.0.1", "localhost", "::1"}:
        raise SystemExit("Refusing to bind outside localhost.")
    print(f"{SERVER_NAME} v{SERVER_VERSION} on http://{args.host}:{args.port}/mcp")
    print("Press Ctrl+C to stop.")
    mcp.run(transport="streamable-http", host=args.host, port=args.port)


if __name__ == "__main__":
    main()
