"""Secure demo MCP server for Module 06.

Capabilities:
  * Tools     : list_workspace_files, read_file, create_file, update_file,
                delete_file
  * Resources : workspace://info, workspace://files, workspace://files/{path}
  * Prompts   : security_review, safe_delete_checklist
  * Elicitation: update_file asks for missing content; delete_file asks for
                explicit confirmation.

Security:
  * All file access is confined to one workspace root.
  * Absolute paths, '..', null bytes, and symlink escapes are rejected.
  * File size is limited.
  * No shell execution and no arbitrary filesystem access.

Run over STDIO:
    python module_06_mcp_security\\servers\\secure_demo_server.py
Run over Streamable HTTP:
    python module_06_mcp_security\\servers\\secure_demo_server.py --transport streamable-http --port 8040
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from mcp.server.mcpserver import MCPServer  # noqa: E402
from mcp.server.mcpserver.context import Context  # noqa: E402
from mcp.server.mcpserver.exceptions import ToolError  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

DEFAULT_WORKSPACE = Path(__file__).resolve().parent / "workspace"
MAX_FILE_BYTES = 100_000

mcp = MCPServer(
    "Secure Demo MCP Server",
    version="1.0.0",
    instructions=(
        "Sandboxed demo server for learning MCP security. File access is "
        "limited to one workspace; sensitive operations use Elicitation."
    ),
)


class UpdateContentRequest(BaseModel):
    """Elicitation schema used when update_file has no content."""

    content: str = Field(description="New file content")
    reason: str = Field(default="", description="Why is this change needed?")


class DeleteConfirmation(BaseModel):
    """Elicitation schema used before deleting a file."""

    confirm: bool = Field(description="Really delete this file?")
    reason: str = Field(default="", description="Why should it be deleted?")


def workspace_root() -> Path:
    return Path(os.getenv("MCP_SECURE_WORKSPACE", str(DEFAULT_WORKSPACE))).resolve()


class Workspace:
    """Server-side path validation (defense in depth)."""

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def resolve(self, relative_path: str) -> Path:
        cleaned = (relative_path or "").strip()
        if not cleaned:
            raise PermissionError("A relative path is required.")
        if "\x00" in cleaned:
            raise PermissionError("Null bytes are not allowed.")
        candidate_input = Path(cleaned)
        if candidate_input.is_absolute():
            raise PermissionError("Absolute paths are not allowed.")
        if ".." in candidate_input.parts:
            raise PermissionError("'..' is not allowed in paths.")
        candidate = (self.root / candidate_input).resolve()
        if not candidate.is_relative_to(self.root):
            raise PermissionError("Path escapes the workspace.")
        return candidate

    def list_files(self, relative_path: str = ".") -> list[str]:
        base = self.resolve(relative_path)
        if not base.is_dir():
            raise NotADirectoryError(f"Not a directory: {relative_path}")
        return sorted(
            path.relative_to(self.root).as_posix()
            for path in base.rglob("*")
            if path.is_file()
        )

    def read(self, relative_path: str) -> str:
        path = self.resolve(relative_path)
        if not path.is_file():
            raise FileNotFoundError(f"Not a file: {relative_path}")
        data = path.read_bytes()
        if len(data) > MAX_FILE_BYTES:
            raise ValueError("File is too large.")
        return data.decode("utf-8", errors="replace")

    def create(self, relative_path: str, content: str) -> Path:
        path = self.resolve(relative_path)
        if path.exists():
            raise FileExistsError(f"File already exists: {relative_path}")
        self._write(path, content)
        return path

    def update(self, relative_path: str, content: str) -> Path:
        path = self.resolve(relative_path)
        if not path.is_file():
            raise FileNotFoundError(f"Not a file: {relative_path}")
        self._write(path, content)
        return path

    def delete(self, relative_path: str) -> Path:
        path = self.resolve(relative_path)
        if not path.is_file():
            raise FileNotFoundError(f"Not a file: {relative_path}")
        path.unlink()
        return path

    @staticmethod
    def _write(path: Path, content: str) -> None:
        encoded = content.encode("utf-8")
        if len(encoded) > MAX_FILE_BYTES:
            raise ValueError("Content is too large.")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


def get_workspace() -> Workspace:
    return Workspace(workspace_root())


# --------------------------------------------------------------------------- tools
@mcp.tool()
def list_workspace_files(relative_path: str = ".") -> list[str]:
    """List files inside the secure workspace.

    Args:
        relative_path: Directory relative to the workspace root.
    """
    try:
        return get_workspace().list_files(relative_path)
    except Exception as exc:  # noqa: BLE001
        raise ToolError(str(exc)) from exc


@mcp.tool()
def read_file(path: str) -> str:
    """Read a text file inside the secure workspace.

    Args:
        path: File path relative to the workspace root.
    """
    try:
        return get_workspace().read(path)
    except Exception as exc:  # noqa: BLE001
        raise ToolError(str(exc)) from exc


@mcp.tool()
def create_file(path: str, content: str) -> str:
    """Create a new file inside the workspace.

    Args:
        path: New file path relative to the workspace root.
        content: UTF-8 text content.
    """
    try:
        created = get_workspace().create(path, content)
        return f"Created {created.relative_to(workspace_root()).as_posix()}"
    except Exception as exc:  # noqa: BLE001
        raise ToolError(str(exc)) from exc


@mcp.tool()
async def update_file(path: str, content: str | None, ctx: Context) -> str:
    """Update a file. If content is missing, ask the user via Elicitation.

    Args:
        path: Existing file path relative to the workspace root.
        content: New content, or None to request it through Elicitation.
    """
    try:
        new_content = content
        if new_content is None:
            result = await ctx.elicit(
                message=f"Provide the new content for '{path}'.",
                schema=UpdateContentRequest,
            )
            if result.action != "accept":
                raise ToolError(f"Update cancelled (action={result.action}).")
            new_content = result.data.content

        updated = get_workspace().update(path, new_content)
        return f"Updated {updated.relative_to(workspace_root()).as_posix()}"
    except ToolError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise ToolError(str(exc)) from exc


@mcp.tool()
async def delete_file(path: str, ctx: Context) -> str:
    """Delete a file after an explicit Elicitation confirmation.

    Args:
        path: File path relative to the workspace root.
    """
    try:
        result = await ctx.elicit(
            message=f"Confirm deletion of '{path}'.",
            schema=DeleteConfirmation,
        )
        if result.action != "accept":
            raise ToolError(f"Deletion cancelled (action={result.action}).")
        if not result.data.confirm:
            raise ToolError("Deletion was not confirmed.")
        deleted = get_workspace().delete(path)
        return f"Deleted {deleted.relative_to(workspace_root()).as_posix()}"
    except ToolError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise ToolError(str(exc)) from exc


# ----------------------------------------------------------------------- resources
@mcp.resource("workspace://info")
def workspace_info() -> str:
    """Information about the secure workspace."""
    return json.dumps(
        {"root": str(workspace_root()), "max_file_bytes": MAX_FILE_BYTES},
        ensure_ascii=False,
        indent=2,
    )


@mcp.resource("workspace://files")
def workspace_file_list() -> str:
    """List workspace files as JSON."""
    return json.dumps(get_workspace().list_files("."), ensure_ascii=False, indent=2)


@mcp.resource("workspace://files/{path}")
def workspace_file(path: str) -> str:
    """Read one workspace file as an MCP Resource."""
    return get_workspace().read(path)


# ------------------------------------------------------------------------- prompts
@mcp.prompt()
def security_review(path: str) -> str:
    """Create a security-review prompt for a workspace file."""
    return (
        f"Perform a security review of '{path}'.\n"
        "1. Read it with read_file.\n"
        "2. Identify secrets, unsafe paths, injection risks, and missing validation.\n"
        "3. Rank findings by severity.\n"
        "4. Propose concrete fixes."
    )


@mcp.prompt()
def safe_delete_checklist(path: str) -> str:
    """Create a checklist before deleting a file."""
    return (
        f"Before deleting '{path}':\n"
        "1. Read the file and summarize what would be lost.\n"
        "2. Check whether other files reference it.\n"
        "3. Confirm the path is inside the workspace.\n"
        "4. Ask the user for explicit approval.\n"
        "5. Delete only after approval."
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Secure demo MCP server")
    parser.add_argument(
        "--transport", choices=("stdio", "streamable-http"), default="stdio"
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8040)
    args = parser.parse_args()

    if args.transport == "stdio":
        print(
            "Secure Demo MCP Server running on stdio (logs go to stderr)",
            file=sys.stderr,
        )
        mcp.run(transport="stdio")
        return

    if args.host not in {"127.0.0.1", "localhost", "::1"}:
        raise SystemExit("Refusing to bind outside localhost.")
    print(f"Secure Demo MCP Server on http://{args.host}:{args.port}/mcp")
    print("Press Ctrl+C to stop.")
    mcp.run(transport="streamable-http", host=args.host, port=args.port)


if __name__ == "__main__":
    main()
