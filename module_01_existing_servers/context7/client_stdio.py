"""Module 1 - Context7 MCP client over STDIO.

Runs the official Context7 npm MCP server as a child process:
    npx -y @upstash/context7-mcp

Requires Node.js/npx. CONTEXT7_API_KEY is optional but recommended.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from mcp import ClientSession  # noqa: E402
from mcp.client.stdio import StdioServerParameters, stdio_client  # noqa: E402

from module_01_existing_servers.context7.common import (  # noqa: E402
    CONTEXT7_STDIO_PACKAGE,
    explain_context7_error,
    get_context7_api_key,
    run_context7_lab,
)
from shared.helpers import (  # noqa: E402
    configure_console,
    load_environment,
    npx_command,
    print_header,
)


async def run(max_chars: int) -> int:
    api_key = get_context7_api_key()
    if api_key is None:
        print("CONTEXT7_API_KEY is not set: trying anonymous access (lower limits).")
    else:
        print("Using CONTEXT7_API_KEY from the environment (value hidden).")

    command, args = npx_command(CONTEXT7_STDIO_PACKAGE)
    env = {**os.environ}
    if api_key is not None:
        env["CONTEXT7_API_KEY"] = api_key

    server_params = StdioServerParameters(
        command=command, args=args, env=env, cwd=str(PROJECT_ROOT)
    )
    print(f"Server subprocess: {command} {' '.join(args)}")
    print("Transport: STDIO")

    async with stdio_client(server_params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            init_result = await session.initialize()
            info = init_result.server_info
            print(f"Connected to Context7: {info.name} {info.version}")
            return await run_context7_lab(session, max_chars)


async def main(max_chars: int) -> int:
    try:
        return await run(max_chars)
    except KeyboardInterrupt:
        return 130
    except Exception as exc:  # noqa: BLE001 - top-level connection guard
        print("\nContext7 STDIO connection failed:", file=sys.stderr)
        print(explain_context7_error(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    configure_console()
    load_environment()
    parser = argparse.ArgumentParser(description="Context7 MCP client (STDIO)")
    parser.add_argument(
        "--max-chars",
        type=int,
        default=int(os.getenv("CONTEXT7_MAX_CHARS", "3500")),
        help="Maximum characters of documentation printed per library",
    )
    args = parser.parse_args()
    print_header("Module 1 - Context7 over STDIO")
    raise SystemExit(asyncio.run(main(args.max_chars)))
