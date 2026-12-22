"""Shared Context7 logic for the STDIO and HTTP clients."""

from __future__ import annotations

import os
import re

from mcp import ClientSession

from shared.helpers import (
    describe_exception,
    print_step,
    print_tools,
    tool_result_text,
    truncate,
)

CONTEXT7_HTTP_URL = "https://mcp.context7.com/mcp"
CONTEXT7_STDIO_PACKAGE = "@upstash/context7-mcp"

LIBRARY_REQUESTS: tuple[tuple[str, str], ...] = (
    ("Angular", "How do I create a standalone component with signals?"),
    ("ASP.NET Core", "How do I add custom middleware to the request pipeline?"),
    ("FastMCP", "How do I define a tool with type hints?"),
)

_LIBRARY_ID_RE = re.compile(r"Context7-compatible library ID:\s*(\S+)")
_FALLBACK_ID_RE = re.compile(r"^\s*-\s*(/[\w.-]+/[\w.-]+)\s*$", re.MULTILINE)


def get_context7_api_key() -> str | None:
    """Read the API key from the environment (loaded from .env)."""
    key = os.getenv("CONTEXT7_API_KEY", "").strip()
    return key or None


def extract_library_id(text: str) -> str | None:
    """Extract the first library ID from resolve-library-id output."""
    match = _LIBRARY_ID_RE.search(text)
    if match:
        return match.group(1)
    fallback = _FALLBACK_ID_RE.search(text)
    return fallback.group(1) if fallback else None


def explain_context7_error(exc: BaseException) -> str:
    """Add a useful hint to transport and authentication errors."""
    text = describe_exception(exc)
    lowered = text.lower()
    if "401" in text or "unauthorized" in lowered or "authentication" in lowered:
        return (
            f"{text}\nHint: set CONTEXT7_API_KEY in .env "
            "(create a free key at https://context7.com/dashboard)."
        )
    if "timeout" in lowered or "timed out" in lowered:
        return f"{text}\nHint: check your internet connection and try again."
    if "429" in text or "rate limit" in lowered:
        return f"{text}\nHint: wait a minute or add CONTEXT7_API_KEY for higher limits."
    return text


def _report_tool_error(text: str) -> None:
    print(f"Context7 returned an error:\n{text}")
    lowered = text.lower()
    if "401" in text or "unauthorized" in lowered or "api key" in lowered:
        print("Hint: check CONTEXT7_API_KEY in .env.")
    elif "429" in text or "rate limit" in lowered:
        print("Hint: rate limited. Wait a minute or add an API key.")


async def run_context7_lab(session: ClientSession, max_chars: int) -> int:
    """Discover Context7 tools and fetch docs for every requested library.

    Returns 0 when all lookups succeed, 1 otherwise.
    """
    print_step("1) list_tools()")
    tools_result = await session.list_tools()
    print_tools(tools_result.tools)

    available = {tool.name for tool in tools_result.tools}
    missing = {"resolve-library-id", "query-docs"} - available
    if missing:
        print(f"Cannot continue: missing Context7 tools: {sorted(missing)}")
        return 1

    failures = 0
    for library_name, query in LIBRARY_REQUESTS:
        print()
        print("=" * 72)
        print(f"Library: {library_name}")
        print(f"Question: {query}")
        print("=" * 72)
        try:
            resolved = await session.call_tool(
                "resolve-library-id", {"libraryName": library_name, "query": query}
            )
            resolved_text = tool_result_text(resolved)
            if resolved.is_error:
                _report_tool_error(resolved_text)
                failures += 1
                continue

            library_id = extract_library_id(resolved_text)
            if library_id is None:
                print(f"No Context7 library ID found for '{library_name}'.")
                failures += 1
                continue

            print(f"Resolved library ID: {library_id}")
            docs = await session.call_tool(
                "query-docs", {"libraryId": library_id, "query": query}
            )
            docs_text = tool_result_text(docs)
            if docs.is_error:
                _report_tool_error(docs_text)
                failures += 1
                continue

            print("\nDocumentation excerpt:")
            print(truncate(docs_text, max_chars))
        except Exception as exc:  # noqa: BLE001 - continue with the other libraries
            failures += 1
            print(f"Lookup failed for {library_name}: {explain_context7_error(exc)}")

    print()
    if failures:
        print(f"Finished with {failures} failed lookup(s).")
        return 1
    print("All documentation lookups succeeded.")
    return 0
