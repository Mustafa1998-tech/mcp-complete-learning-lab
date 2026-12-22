"""Small helpers reused by every module of the lab."""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path
from typing import Sequence

from dotenv import load_dotenv
from mcp.types import CallToolResult, TextContent, Tool

PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent


def load_environment() -> None:
    """Load ``.env`` from the project root without overriding real env vars."""
    load_dotenv(PROJECT_ROOT / ".env", override=False)


def configure_console() -> None:
    """Force UTF-8 output so Arabic and emoji print correctly on Windows."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass


def print_header(title: str) -> None:
    print()
    print("=" * 72)
    print(title)
    print("=" * 72)


def print_step(step: str) -> None:
    print(f"\n--- {step} ---")


def print_tools(tools: Sequence[Tool]) -> None:
    """Print name + description for tools returned by list_tools()."""
    if not tools:
        print("No tools were returned by the server.")
        return
    print(f"Discovered {len(tools)} tool(s):")
    for index, tool in enumerate(tools, start=1):
        description = (tool.description or "(no description)").strip()
        print(f"  {index}. {tool.name}")
        print(f"     {description}")


def tool_result_text(result: CallToolResult) -> str:
    """Flatten an MCP CallToolResult into readable text."""
    parts: list[str] = []
    for block in result.content:
        if isinstance(block, TextContent):
            parts.append(block.text)
        else:
            parts.append(f"[{block.type} content]")

    if result.structured_content is not None:
        structured = json.dumps(result.structured_content, ensure_ascii=False, indent=2)
        parts.append(f"structured_content:\n{structured}")

    text = "\n".join(parts) if parts else "(the tool returned no content)"
    return f"[TOOL ERROR]\n{text}" if result.is_error else text


def truncate(text: str, max_chars: int) -> str:
    """Cut long output while making the cut obvious."""
    if max_chars <= 0 or len(text) <= max_chars:
        return text
    remaining = len(text) - max_chars
    return f"{text[:max_chars]}\n... [{remaining} more characters truncated]"


def describe_exception(exc: BaseException) -> str:
    """Flatten ExceptionGroup (anyio task groups) into one readable line."""
    if isinstance(exc, BaseExceptionGroup):
        inner = "; ".join(describe_exception(child) for child in exc.exceptions)
        return f"{exc.__class__.__name__}({inner})"
    return f"{exc.__class__.__name__}: {exc}"


def npx_command(package: str, extra_args: Sequence[str] = ()) -> tuple[str, list[str]]:
    """Return (command, args) to run an npm package with npx.

    On Windows ``npx`` is a ``.cmd`` script, so it is started through
    ``cmd /c`` (the same approach Context7's docs recommend).
    """
    if shutil.which("npx") is None and shutil.which("npx.cmd") is None:
        raise RuntimeError("npx was not found. Install Node.js (it includes npx) first.")
    if os.name == "nt":
        return "cmd", ["/c", "npx", "-y", package, *extra_args]
    return "npx", ["-y", package, *extra_args]
