"""Stage 2 - Enhanced MCP server: Tools + Resources + Prompts.

Capabilities demonstrated:
  * Tools     : list_files, read_file, write_file, delete_file,
                client_roots (Roots), summarize_file (Sampling)
  * Resources : workspace://info, workspace://files/{path}
  * Prompts   : review_file

Safety:
  * File access is restricted to one workspace root (see permissions.py).
  * Writes/deletes are off by default and require approval via Elicitation.

Run over STDIO:
    python module_04_enhanced_server\\enhanced_server.py

Run over Streamable HTTP:
    python module_04_enhanced_server\\enhanced_server.py --transport streamable-http --port 8000
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import unquote, urlparse
from urllib.request import url2pathname

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from mcp.server.mcpserver import MCPServer  # noqa: E402
from mcp.server.mcpserver.context import Context  # noqa: E402
from mcp.server.mcpserver.exceptions import ToolError  # noqa: E402
from mcp.types import SamplingMessage, TextContent  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

from module_04_enhanced_server.permissions import (  # noqa: E402
    approval_required,
    get_sandbox,
    workspace_root,
    writes_enabled,
)

mcp = MCPServer(
    "Enhanced MCP Server",
    version="1.0.0",
    instructions=(
        "Educational MCP server with sandboxed file tools, resources and prompts. "
        "All file access is restricted to one workspace directory."
    ),
)


class ApprovalRequest(BaseModel):
    """Schema sent to the client during Elicitation."""

    approve: bool = Field(description="Approve this file operation?")
    reason: str = Field(default="", description="Optional reason for the decision")


# --------------------------------------------------------------------------- tools
@contextmanager
def _tool_errors() -> Iterator[None]:
    """Turn sandbox errors into readable MCP tool errors.

    The SDK shows ToolError text to the client but masks unexpected
    exceptions, so anticipated failures are wrapped deliberately.
    """
    try:
        yield
    except ToolError:
        raise
    except Exception as exc:  # noqa: BLE001 - reported to the MCP client
        raise ToolError(str(exc)) from exc


@mcp.tool()
def list_files(relative_path: str = ".") -> list[str]:
    """List files inside the workspace.

    Args:
        relative_path: Directory relative to the workspace root (default ".").
    """
    with _tool_errors():
        return get_sandbox().list_files(relative_path)


@mcp.tool()
def read_file(path: str) -> str:
    """Read a UTF-8 text file inside the workspace.

    Args:
        path: File path relative to the workspace root.
    """
    with _tool_errors():
        return get_sandbox().read_text(path)


async def _require_approval(ctx: Context, action: str, relative_path: str) -> None:
    if not writes_enabled():
        raise ToolError(
            "Writes are disabled. Start the server with MCP_ALLOW_WRITES=1 to enable them."
        )
    if not approval_required():
        return
    try:
        result = await ctx.elicit(
            message=f"Approve {action} of '{relative_path}'?",
            schema=ApprovalRequest,
        )
    except Exception as exc:  # noqa: BLE001 - surface a clear permission error
        raise ToolError(
            f"Approval could not be requested from the client: {exc}"
        ) from exc

    if result.action != "accept":
        raise ToolError(f"{action} was not approved (action={result.action}).")
    if not result.data.approve:
        reason = result.data.reason or "no reason given"
        raise ToolError(f"{action} was declined by the user ({reason}).")


@mcp.tool()
async def write_file(path: str, content: str, ctx: Context) -> str:
    """Write a text file inside the workspace (requires approval).

    Args:
        path: File path relative to the workspace root.
        content: UTF-8 text to write.
    """
    with _tool_errors():
        await _require_approval(ctx, "write", path)
        written = get_sandbox().write_text(path, content)
        return f"Wrote {len(content)} characters to {get_sandbox().relative(written)}"


@mcp.tool()
async def delete_file(path: str, ctx: Context) -> str:
    """Delete a file inside the workspace (requires approval).

    Args:
        path: File path relative to the workspace root.
    """
    with _tool_errors():
        await _require_approval(ctx, "delete", path)
        deleted = get_sandbox().delete_file(path)
        return f"Deleted {get_sandbox().relative(deleted)}"


@mcp.tool()
async def client_roots(ctx: Context) -> list[str]:
    """Ask the MCP client which roots it exposes (MCP Roots)."""
    try:
        result = await ctx.session.list_roots()
    except Exception as exc:  # noqa: BLE001 - roots are optional
        return [f"Roots unavailable: {exc}"]
    return [f"{root.name or 'root'}: {root.uri}" for root in result.roots]


@mcp.tool()
async def read_root_file(path: str, ctx: Context) -> str:
    """Read a file only if it is inside a root approved by the client.

    Args:
        path: File path relative to one of the client's declared roots.
    """
    with _tool_errors():
        relative = Path(path)
        if relative.is_absolute():
            raise ToolError("Absolute paths are not allowed.")
        if ".." in relative.parts:
            raise ToolError("'..' is not allowed in paths.")

        try:
            roots_result = await ctx.session.list_roots()
        except Exception as exc:  # noqa: BLE001 - roots are optional
            raise ToolError(f"Roots are unavailable: {exc}") from exc

        for root in roots_result.roots:
            parsed = urlparse(str(root.uri))
            if parsed.scheme != "file":
                continue
            root_path = Path(url2pathname(unquote(parsed.path))).resolve()
            candidate = (root_path / relative).resolve()
            if candidate.is_relative_to(root_path) and candidate.is_file():
                return candidate.read_text(encoding="utf-8", errors="replace")

        raise ToolError("File not found inside the client's approved roots.")


@mcp.tool()
async def summarize_file(path: str, ctx: Context) -> str:
    """Summarize a file using the client's LLM via MCP Sampling.

    Args:
        path: File path relative to the workspace root.
    """
    text = get_sandbox().read_text(path)
    prompt = (
        "Summarize the following file in at most 3 bullet points:\n\n"
        f"{text[:6000]}"
    )
    try:
        result = await ctx.session.create_message(
            messages=[
                SamplingMessage(
                    role="user", content=TextContent(type="text", text=prompt)
                )
            ],
            max_tokens=300,
            system_prompt="You summarize files concisely and accurately.",
        )
    except Exception as exc:  # noqa: BLE001 - sampling is optional
        return f"Sampling failed: {exc}"

    content = result.content
    if getattr(content, "type", None) == "text":
        return content.text
    return f"Sampling returned non-text content: {content}"


# ----------------------------------------------------------------------- resources
@mcp.resource("workspace://info")
def workspace_info() -> str:
    """Information about the workspace and its permission policy."""
    return json.dumps(
        {
            "root": str(workspace_root()),
            "writes_enabled": writes_enabled(),
            "approval_required": approval_required(),
        },
        ensure_ascii=False,
        indent=2,
    )


@mcp.resource("workspace://files/{path}")
def workspace_file(path: str) -> str:
    """Read a file from the workspace as an MCP Resource."""
    return get_sandbox().read_text(path)


@mcp.resource("workspace://files")
def workspace_file_list() -> str:
    """List every file in the workspace as JSON."""
    return json.dumps(get_sandbox().list_files("."), ensure_ascii=False, indent=2)


# ------------------------------------------------------------------------- prompts
@mcp.prompt()
def review_file(path: str) -> str:
    """Create a code-review prompt for a workspace file."""
    return (
        f"Please review the file '{path}' from the workspace.\n"
        "1. Read it first with the read_file tool.\n"
        "2. Summarize its purpose.\n"
        "3. Point out bugs, risks, or unclear parts.\n"
        "4. Suggest concrete improvements."
    )


@mcp.prompt()
def summarize_file_prompt(path: str, style: str = "concise") -> str:
    """Create a summarization prompt for a workspace file."""
    return (
        f"Summarize the workspace file '{path}' in a {style} style.\n"
        "Use the read_file tool to get its content first, then summarize it."
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Enhanced educational MCP server")
    parser.add_argument(
        "--transport", choices=("stdio", "streamable-http"), default="stdio"
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    if args.transport == "stdio":
        print(
            "Enhanced MCP Server running on stdio (logs go to stderr)",
            file=sys.stderr,
        )
        mcp.run(transport="stdio")
        return

    if args.host not in {"127.0.0.1", "localhost", "::1"}:
        raise SystemExit("Refusing to bind outside localhost.")
    print(f"Enhanced MCP Server on http://{args.host}:{args.port}/mcp")
    print("Press Ctrl+C to stop.")
    mcp.run(transport="streamable-http", host=args.host, port=args.port)


if __name__ == "__main__":
    main()
