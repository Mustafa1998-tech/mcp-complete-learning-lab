"""AI-powered MCP Host with permissions, risk assessment, and Elicitation.

The LLM can choose tools and recommend risk levels, but the deterministic
policy engine alone decides what may execute.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from langchain_core.language_models import BaseChatModel  # noqa: E402

from module_02_mcp_application.agent import run_react_agent  # noqa: E402
from module_02_mcp_application.config import LLMSettings  # noqa: E402
from module_03_integration.tracing import print_agent_trace  # noqa: E402
from module_05_advanced_applications.http_client import (  # noqa: E402
    HttpConfig,
    MCPHttpClient,
)
from module_06_mcp_security.ai_host.agent import build_agent_tools  # noqa: E402
from module_06_mcp_security.ai_host.elicitation_handler import (  # noqa: E402
    ElicitationHandler,
)
from module_06_mcp_security.ai_host.risk_assessment import (  # noqa: E402
    llm_risk_opinion,
)
from module_06_mcp_security.base_client.approval_manager import (  # noqa: E402
    ApprovalRequest,
)
from module_06_mcp_security.base_client.permission_manager import (  # noqa: E402
    PermissionManager,
)
from module_06_mcp_security.base_client.policy_engine import PolicyEngine  # noqa: E402
from module_06_mcp_security.base_client.risk_assessor import RiskAssessor  # noqa: E402
from shared.helpers import (  # noqa: E402
    configure_console,
    describe_exception,
    load_environment,
    print_header,
    print_tools,
)
from shared.logging_config import setup_logging  # noqa: E402

DEFAULT_URL = "http://127.0.0.1:8040/mcp"
WORKSPACE = PROJECT_ROOT / "module_06_mcp_security" / "servers" / "workspace"


def make_approval_callback(
    model: BaseChatModel | None,
    auto_approve: bool,
):
    assessor = RiskAssessor()

    async def approve(request: ApprovalRequest) -> bool:
        print_header("Approval required before execution")
        preview = request.preview()
        print(f"Tool:   {request.tool_name}")
        print(f"Risk:   {request.risk.value} (deterministic, authoritative)")
        print(f"Reason: {request.reason}")
        print(f"Args:   {json.dumps(preview['arguments'], ensure_ascii=False)}")
        print(f"Digest: {request.arguments_digest[:16]}...")

        assessment = assessor.assess(
            request.tool_name, request.arguments, [WORKSPACE]
        )
        for reason in assessment.reasons:
            print(f"  - {reason}")

        opinion = await llm_risk_opinion(
            model, request.tool_name, request.arguments, assessment
        )
        print(
            f"LLM opinion (advisory only): {opinion.risk.value} "
            f"[{opinion.source}] {opinion.explanation[:300]}"
        )

        if auto_approve:
            print("Auto-approved (--auto-approve).")
            return True
        answer = await asyncio.to_thread(input, "Approve? [y/N]: ")
        return answer.strip().lower() in {"y", "yes"}

    return approve


async def run(args: argparse.Namespace) -> int:
    policy = PolicyEngine.from_file(args.policy)
    permissions = PermissionManager(policy)
    elicitation = ElicitationHandler(auto=args.auto_approve)
    roots = tuple(Path(root).resolve() for root in args.root) if args.root else (WORKSPACE,)

    client = MCPHttpClient(
        HttpConfig(
            url=args.url,
            roots=roots,
            elicitation_handler=elicitation,  # type: ignore[arg-type]
        )
    )

    async with client:
        init = client.init_result
        assert init is not None
        print_header("Connected MCP Server")
        print(f"Name: {init.server_info.name} {init.server_info.version}")
        print(f"Protocol: {init.protocol_version}")
        print(f"Roots: {[str(root) for root in roots]}")

        mcp_tools = await client.list_tools()
        print_tools(mcp_tools)

        model = LLMSettings.from_env().create_model()
        if model is None:
            print(
                "\nNo LLM configured: connection and tool discovery succeeded, "
                "but agent reasoning is skipped.\n"
                "Set LLM_MODEL and LLM_API_KEY, or LLM_BASE_URL for a local model."
            )
            return 0

        approval_callback = make_approval_callback(model, args.auto_approve)
        agent_tools = build_agent_tools(
            mcp_tools, client, permissions, approval_callback
        )

        request = args.request
        if not request:
            request = await asyncio.to_thread(input, "Your request: ")
        if not request.strip():
            print("Empty request.")
            return 1

        run_result = await run_react_agent(
            model,
            agent_tools,
            request,
            system_prompt=(
                "You are a security-conscious MCP host. Use tools only when needed. "
                "Every tool call is checked by a deterministic permission system; "
                "if a call is denied, explain that you cannot bypass the policy. "
                "Never claim an operation succeeded unless a tool returned success."
            ),
            recursion_limit=args.recursion_limit,
        )
        print_agent_trace(run_result)
        print("\nFINAL ANSWER:")
        print(run_result.answer or "(no final answer)")
    return 0


async def main(args: argparse.Namespace) -> int:
    try:
        return await run(args)
    except KeyboardInterrupt:
        return 130
    except Exception as exc:  # noqa: BLE001 - top-level host guard
        print(f"\nSecurity host failed: {describe_exception(exc)}", file=sys.stderr)
        print("Tip: is the secure MCP server running?", file=sys.stderr)
        return 1


if __name__ == "__main__":
    configure_console()
    load_environment()
    setup_logging("WARNING")

    parser = argparse.ArgumentParser(description="AI-powered secure MCP host")
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--request", default=None)
    parser.add_argument("--policy", type=Path, default=None)
    parser.add_argument("--root", action="append", default=None)
    parser.add_argument("--auto-approve", action="store_true")
    parser.add_argument("--recursion-limit", type=int, default=16)
    parsed = parser.parse_args()
    raise SystemExit(asyncio.run(main(parsed)))
