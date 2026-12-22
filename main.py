"""Terminal menu for the MCP Complete Learning Lab."""

from __future__ import annotations

import asyncio
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from module_02_mcp_application.config import (  # noqa: E402
    LLMSettings,
    context7_http_server,
    local_stdio_server,
)
from module_02_mcp_application.mcp_manager import MCPManager  # noqa: E402
from module_03_integration.scenarios import (  # noqa: E402
    SCENARIOS,
    list_scenarios,
    run_scenario,
)
from module_03_integration.tracing import (  # noqa: E402
    print_servers,
    print_tools_by_server,
    run_agent_and_trace,
)
from shared.helpers import configure_console, load_environment, print_header  # noqa: E402
from shared.logging_config import setup_logging  # noqa: E402

MENU = """
[1] Module 1 - STDIO demo
[2] Module 1 - Streamable HTTP demo (starts the server automatically)
[3] Module 1 - Context7 demo (STDIO or HTTP)
[4] Module 2 - Connect local server and list servers/tools
[5] Module 2 - Send a request to the ReAct agent
[6] Module 3 - Run a multi-server scenario
[7] Show configuration
[0] Exit
"""


def _run_script(relative_path: str, env: dict[str, str] | None = None) -> int:
    script = ROOT / relative_path
    return subprocess.run(
        [sys.executable, str(script)],
        cwd=str(ROOT),
        env={**os.environ, "PYTHONUTF8": "1", **(env or {})},
        check=False,
    ).returncode


def _wait_for_port(port: int, timeout: float = 20.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                return
        except OSError:
            time.sleep(0.2)
    raise TimeoutError(f"HTTP server did not start on port {port}")


def _run_http_demo() -> None:
    port = int(os.getenv("MCP_HTTP_PORT", "8000"))
    env = {
        "MCP_HTTP_PORT": str(port),
        "MCP_HTTP_URL": f"http://127.0.0.1:{port}/mcp",
        "PYTHONUTF8": "1",
    }
    server = subprocess.Popen(
        [sys.executable, str(ROOT / "module_01_existing_servers/http/server.py")],
        cwd=str(ROOT),
        env={**os.environ, **env},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        _wait_for_port(port)
        _run_script("module_01_existing_servers/http/client.py", env)
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()


def _run_context7_demo() -> None:
    choice = input("Choose transport: [1] STDIO  [2] Streamable HTTP: ").strip()
    if choice == "1":
        _run_script("module_01_existing_servers/context7/client_stdio.py")
    elif choice == "2":
        _run_script("module_01_existing_servers/context7/client_http.py")
    else:
        print("No demo selected.")


async def _list_local_servers_and_tools() -> None:
    async with MCPManager([local_stdio_server("local-demo")]) as manager:
        print_servers(manager)
        print_tools_by_server(manager)


def _agent_chat() -> None:
    settings = LLMSettings.from_env()
    model = settings.create_model()
    print(settings.describe())
    request = input("Your request: ").strip()
    if not request:
        print("Empty request - cancelled.")
        return

    async def flow() -> None:
        servers = [local_stdio_server("local-demo"), context7_http_server("context7")]
        async with MCPManager(servers) as manager:
            print_servers(manager)
            if model is None:
                print(
                    "\nNo LLM credentials configured, so agent reasoning is disabled.\n"
                    "Set LLM_MODEL and LLM_API_KEY (or LLM_BASE_URL for a local model) in .env.\n"
                    "Running a direct MCP tool call instead:"
                )
                tool = next(
                    (t for t in manager.tools if t.original_name == "calculate_sum"),
                    None,
                )
                if tool is None:
                    print("The local calculate_sum tool is not available.")
                    return
                text = await manager.call_tool_text(
                    tool.namespaced_name, {"a": 2, "b": 3}
                )
                print(text)
                return

            run = await run_agent_and_trace(manager, model, request)
            print("\nFINAL ANSWER:")
            print(run.answer or "(no final answer)")

    asyncio.run(flow())


def _run_scenario_menu() -> None:
    list_scenarios()
    raw = input("Scenario number (1-4): ").strip()
    if not raw.isdigit() or int(raw) not in SCENARIOS:
        print("Invalid scenario.")
        return
    settings = LLMSettings.from_env()
    asyncio.run(run_scenario(int(raw), settings.create_model()))


def _show_configuration() -> None:
    settings = LLMSettings.from_env()
    print_header("Configuration")
    print(settings.describe())
    print("Project root:", ROOT)
    print("Python:", sys.executable)
    print("Context7 key:", "set (hidden)" if os.getenv("CONTEXT7_API_KEY") else "not set")
    print("HTTP URL:", os.getenv("MCP_HTTP_URL", "http://127.0.0.1:8000/mcp"))
    print("GitMCP URL:", os.getenv("GITMCP_URL", "https://gitmcp.io/langchain-ai/langgraph"))


def main() -> int:
    configure_console()
    load_environment()
    setup_logging("WARNING")
    print_header("MCP Complete Learning Lab")

    actions = {
        "1": lambda: _run_script("module_01_existing_servers/stdio/client.py"),
        "2": _run_http_demo,
        "3": _run_context7_demo,
        "4": lambda: asyncio.run(_list_local_servers_and_tools()),
        "5": _agent_chat,
        "6": _run_scenario_menu,
        "7": _show_configuration,
    }

    while True:
        print(MENU)
        try:
            choice = input("Select an option: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye.")
            return 0

        if choice == "0":
            print("Goodbye.")
            return 0
        action = actions.get(choice)
        if action is None:
            print("Unknown option. Try again.")
            continue

        try:
            action()
        except KeyboardInterrupt:
            print("\nCancelled.")
        except Exception as exc:  # noqa: BLE001 - menu must keep running
            print(f"Action failed: {type(exc).__name__}: {exc}")


if __name__ == "__main__":
    raise SystemExit(main())
