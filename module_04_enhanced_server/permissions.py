"""Workspace sandbox and permission policy for the enhanced MCP server.

Rules:
  * Every path is resolved inside one workspace root.
  * Absolute paths and ``..`` are rejected.
  * Symlinks are resolved first, so a link cannot escape the root.
  * Writes/deletes are disabled unless MCP_ALLOW_WRITES=1.
  * Writes/deletes also need client approval via MCP Elicitation unless
    MCP_REQUIRE_APPROVAL=0.
"""

from __future__ import annotations

import os
from pathlib import Path

DEFAULT_WORKSPACE = Path(__file__).resolve().parent / "workspace"
MAX_FILE_BYTES = 200_000
MAX_LISTED_FILES = 500


class WorkspaceSandbox:
    """A small, safe filesystem view rooted at one directory."""

    def __init__(self, root: Path | str) -> None:
        self.root = Path(root).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def resolve(self, relative_path: str) -> Path:
        """Resolve a user path and prove it stays inside the workspace."""
        cleaned = (relative_path or "").strip()
        if not cleaned:
            raise PermissionError("A relative path is required.")
        if "\x00" in cleaned:
            raise PermissionError("Null bytes are not allowed in paths.")

        candidate_input = Path(cleaned)
        if candidate_input.is_absolute():
            raise PermissionError("Absolute paths are not allowed.")
        if ".." in candidate_input.parts:
            raise PermissionError("'..' is not allowed in paths.")

        candidate = (self.root / candidate_input).resolve()
        if not candidate.is_relative_to(self.root):
            raise PermissionError(
                f"Path escapes the workspace: {relative_path!r}"
            )
        return candidate

    def relative(self, path: Path) -> str:
        return path.resolve().relative_to(self.root).as_posix()

    def read_text(self, relative_path: str) -> str:
        path = self.resolve(relative_path)
        if not path.is_file():
            raise FileNotFoundError(f"Not a file: {relative_path}")
        data = path.read_bytes()
        if len(data) > MAX_FILE_BYTES:
            raise ValueError(
                f"File is too large ({len(data)} bytes, max {MAX_FILE_BYTES})."
            )
        return data.decode("utf-8", errors="replace")

    def write_text(self, relative_path: str, content: str) -> Path:
        path = self.resolve(relative_path)
        encoded = content.encode("utf-8")
        if len(encoded) > MAX_FILE_BYTES:
            raise ValueError(
                f"Content is too large ({len(encoded)} bytes, max {MAX_FILE_BYTES})."
            )
        if path.is_dir():
            raise IsADirectoryError(f"Is a directory: {relative_path}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def delete_file(self, relative_path: str) -> Path:
        path = self.resolve(relative_path)
        if not path.is_file():
            raise FileNotFoundError(f"Not a file: {relative_path}")
        path.unlink()
        return path

    def list_files(self, relative_path: str = ".") -> list[str]:
        base = self.resolve(relative_path)
        if not base.is_dir():
            raise NotADirectoryError(f"Not a directory: {relative_path}")
        files = sorted(
            path.relative_to(self.root).as_posix()
            for path in base.rglob("*")
            if path.is_file()
        )
        if len(files) > MAX_LISTED_FILES:
            raise ValueError(f"Too many files (max {MAX_LISTED_FILES}).")
        return files


def workspace_root() -> Path:
    """The single allowed root, configurable with MCP_WORKSPACE."""
    return Path(os.getenv("MCP_WORKSPACE", str(DEFAULT_WORKSPACE))).resolve()


def get_sandbox() -> WorkspaceSandbox:
    return WorkspaceSandbox(workspace_root())


def writes_enabled() -> bool:
    return os.getenv("MCP_ALLOW_WRITES", "0") == "1"


def approval_required() -> bool:
    return os.getenv("MCP_REQUIRE_APPROVAL", "1") == "1"
