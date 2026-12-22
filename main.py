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
from shared.helpers import (  # noqa: E402
    configure_console,
    load_environment,
    print_header,
    print_tools,
    tool_result_text,
)
from shared.logging_config import setup_logging  # noqa: E402

MENU = """
[1] Module 1 - STDIO demo
[2] Module 1 - Streamable HTTP demo (starts the server automatically)
[3] Module 1 - Context7 demo (STDIO or HTTP)
[4] Module 2 - Connect local server and list servers/tools
[5] Module 2 - Send a request to the ReAct agent
[6] Module 3 - Run a multi-server scenario
[7] Show configuration
[8] Module 4 - Hello World server ("hello from mcp")
[9] Module 4 - Enhanced client (Tools/Resources/Prompts)
[10] Module 4 - Advanced client (HTTP + Roots/Sampling/Elicitation)
[11] Module 04b - Custom MCP Client (interactive CLI)
[12] Module 05 - AI Host over HTTP (local LLM)
[13] Module 05 - GUI Client (Tkinter)
[14] Module 06 - Security GUI Client (permissions/approvals/audit)
[15] Module 06 - AI Security Host (HTTP + local LLM)
[0] Exit
"""


def _run_script(
    relative_path: str,
    env: dict[str, str] | None = None,
    args: list[str] | None = None,
) -> int:
    script = ROOT / relative_path
    return subprocess.run(
        [sys.executable, str(script), *(args or [])],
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


async def _hello_world_demo() -> None:
    from mcp import ClientSession
    from mcp.client.stdio import StdioServerParameters, stdio_client

    server = ROOT / "module_04_enhanced_server" / "hello_server.py"
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(server)],
        cwd=str(ROOT),
        env={**os.environ, "PYTHONUTF8": "1"},
    )
    async with stdio_client(params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            init = await session.initialize()
            print(f"Server: {init.server_info.name} {init.server_info.version}")
            print_tools((await session.list_tools()).tools)
            result = await session.call_tool("hello", {})
            print(f"Tool result: {tool_result_text(result)}")


def _run_advanced_demo() -> None:
    port = 8021
    workspace = ROOT / "module_04_enhanced_server" / "workspace"
    env = {
        "MCP_ALLOW_WRITES": "1",
        "MCP_WORKSPACE": str(workspace),
        "PYTHONUTF8": "1",
    }
    server = subprocess.Popen(
        [
            sys.executable,
            str(ROOT / "module_04_enhanced_server/enhanced_server.py"),
            "--transport",
            "streamable-http",
            "--port",
            str(port),
        ],
        cwd=str(ROOT),
        env={**os.environ, **env},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        _wait_for_port(port)
        print(f"Enhanced MCP server started on http://127.0.0.1:{port}/mcp")
        _run_script(
            "module_04_enhanced_server/client_advanced.py",
            {"MCP_AUTO_APPROVE": os.getenv("MCP_AUTO_APPROVE", "0")},
            ["--url", f"http://127.0.0.1:{port}/mcp"],
        )
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()


def _start_demo_server(port: int) -> subprocess.Popen:
    workspace = ROOT / "module_04_enhanced_server" / "workspace"
    server = subprocess.Popen(
        [
            sys.executable,
            str(ROOT / "module_04_enhanced_server/enhanced_server.py"),
            "--transport",
            "streamable-http",
            "--port",
            str(port),
        ],
        cwd=str(ROOT),
        env={
            **os.environ,
            "MCP_ALLOW_WRITES": "1",
            "MCP_WORKSPACE": str(workspace),
            "PYTHONUTF8": "1",
        },
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        _wait_for_port(port)
    except Exception:
        server.terminate()
        raise
    return server


def _stop_server(server: subprocess.Popen) -> None:
    server.terminate()
    try:
        server.wait(timeout=10)
    except subprocess.TimeoutExpired:
        server.kill()


def _run_host_demo() -> None:
    request = input("Request for the AI host: ").strip()
    if not request:
        print("Cancelled.")
        return
    port = 8022
    server = _start_demo_server(port)
    try:
        _run_script(
            "module_05_advanced_applications/host_app.py",
            args=[
                "--url",
                f"http://127.0.0.1:{port}/mcp",
                "--request",
                request,
            ],
        )
    finally:
        _stop_server(server)


def _run_gui_demo() -> None:
    port = 8023
    server = _start_demo_server(port)
    try:
        _run_script(
            "module_05_advanced_applications/gui_app.py",
            args=["--url", f"http://127.0.0.1:{port}/mcp"],
        )
    finally:
        _stop_server(server)


def _run_security_host() -> None:
    request = input("Request for the security host: ").strip()
    if not request:
        print("Cancelled.")
        return
    port = 8040
    workspace = ROOT / "module_06_mcp_security" / "servers" / "workspace"
    server = subprocess.Popen(
        [
            sys.executable,
            str(ROOT / "module_06_mcp_security/servers/secure_demo_server.py"),
            "--transport",
            "streamable-http",
            "--port",
            str(port),
        ],
        cwd=str(ROOT),
        env={
            **os.environ,
            "MCP_SECURE_WORKSPACE": str(workspace),
            "PYTHONUTF8": "1",
        },
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        _wait_for_port(port)
        _run_script(
            "module_06_mcp_security/ai_host/host.py",
            args=["--url", f"http://127.0.0.1:{port}/mcp", "--request", request],
        )
    finally:
        _stop_server(server)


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
        "8": lambda: asyncio.run(_hello_world_demo()),
        "9": lambda: _run_script("module_04_enhanced_server/client.py"),
        "10": _run_advanced_demo,
        "11": lambda: _run_script("module_04_custom_mcp_client/cli.py"),
        "12": _run_host_demo,
        "13": _run_gui_demo,
        "14": lambda: _run_script("module_06_mcp_security/gui_client/app.py"),
        "15": _run_security_host,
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
