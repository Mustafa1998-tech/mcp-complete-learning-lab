"""Stage 1 - Hello World MCP server.

Run over STDIO:
    python module_04_enhanced_server\\hello_server.py

The only tool returns the classic message: "hello from mcp".
"""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer

mcp = MCPServer(
    "Hello MCP Server",
    version="1.0.0",
    instructions="The smallest useful MCP server: one greeting tool.",
)


@mcp.tool()
def hello() -> str:
    """Return a friendly greeting from the MCP server."""
    return "hello from mcp"


if __name__ == "__main__":
    mcp.run(transport="stdio")
