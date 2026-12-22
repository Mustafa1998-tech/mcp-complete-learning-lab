"""Security: traversal, symlink escape, audit redaction, policy-aware client."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

import pytest
from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client
from mcp.types import ElicitResult

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from mcp.types import ElicitRequestFormParams, ElicitRequestURLParams

from module_04_custom_mcp_client.config import ClientConfig
from module_06_mcp_security.ai_host.elicitation_handler import ElicitationHandler
from module_06_mcp_security.ai_host.risk_assessment import (
    llm_risk_opinion,
    parse_risk,
)
from module_06_mcp_security.base_client.approval_manager import ApprovalManager
from module_06_mcp_security.base_client.client import PermissionAwareClient
from module_06_mcp_security.base_client.permission_manager import (
    AuditLog,
    PermissionDenied,
    PermissionManager,
)
from module_06_mcp_security.base_client.policy_engine import PolicyEngine, RiskLevel
from module_06_mcp_security.base_client.risk_assessor import RiskAssessment
from shared.logging_config import setup_logging

ROOT = Path(__file__).resolve().parents[2]
SECURE_SERVER = ROOT / "module_06_mcp_security" / "servers" / "secure_demo_server.py"
DEFAULT_POLICY = ROOT / "module_06_mcp_security" / "policies" / "default_policy.json"


def params(workspace: Path) -> StdioServerParameters:
    return StdioServerParameters(
        command=sys.executable,
        args=[str(SECURE_SERVER)],
        cwd=str(ROOT),
        env={
            **os.environ,
            "MCP_SECURE_WORKSPACE": str(workspace),
            "PYTHONUTF8": "1",
        },
    )


def policy_for(tmp_path: Path, workspace: Path) -> Path:
    data = json.loads(DEFAULT_POLICY.read_text(encoding="utf-8"))
    data["workspace_roots"] = [str(workspace)]
    path = tmp_path / "policy.json"
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return path


async def test_unknown_tool_and_invalid_arguments(tmp_path: Path) -> None:
    workspace = tmp_path / "ws"
    workspace.mkdir()
    (workspace / "a.txt").write_text("a", encoding="utf-8")

    async with stdio_client(params(workspace)) as (r, w):
        async with ClientSession(r, w) as session:
            await session.initialize()
            unknown = await session.call_tool("no_such_tool", {})
            assert unknown.is_error

            invalid = await session.call_tool("read_file", {})
            assert invalid.is_error


async def test_path_traversal_and_absolute_paths(tmp_path: Path) -> None:
    workspace = tmp_path / "ws"
    workspace.mkdir()
    (tmp_path / "outside.txt").write_text("outside", encoding="utf-8")

    async with stdio_client(params(workspace)) as (r, w):
        async with ClientSession(r, w) as session:
            await session.initialize()

            traversal = await session.call_tool("read_file", {"path": "../outside.txt"})
            assert traversal.is_error

            absolute = await session.call_tool(
                "read_file", {"path": str(tmp_path / "outside.txt")}
            )
            assert absolute.is_error


async def test_symlink_escape(tmp_path: Path) -> None:
    workspace = tmp_path / "ws"
    workspace.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("secret", encoding="utf-8")

    link = workspace / "link"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("Symlink creation is not permitted on this Windows setup.")

    async with stdio_client(params(workspace)) as (r, w):
        async with ClientSession(r, w) as session:
            await session.initialize()
            result = await session.call_tool(
                "read_file", {"path": "link/secret.txt"}
            )
            assert result.is_error


def test_audit_log_redacts_secrets(tmp_path: Path) -> None:
    policy = PolicyEngine.from_file(policy_for(tmp_path, tmp_path))
    manager = PermissionManager(
        policy, approvals=ApprovalManager(), audit=AuditLog()
    )
    manager.evaluate(
        "update_file",
        {
            "path": "notes.txt",
            "content": "a very secret body",
            "password": "hunter2",
        },
    )
    dumped = manager.audit.to_text()
    assert "hunter2" not in dumped
    assert "a very secret body" not in dumped
    assert "update_file" in dumped


async def test_permission_aware_client_enforces_policy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    setup_logging("CRITICAL")
    workspace = tmp_path / "ws"
    workspace.mkdir()
    (workspace / "notes.txt").write_text("old", encoding="utf-8")
    (workspace / "doomed.txt").write_text("bye", encoding="utf-8")
    monkeypatch.setenv("MCP_SECURE_WORKSPACE", str(workspace))

    async def approve(request: Any) -> bool:
        return True

    async def reject(request: Any) -> bool:
        return False

    async def elicit(context: Any, request: Any) -> ElicitResult:
        properties = request.requested_schema.get("properties", {})
        if "confirm" in properties:
            return ElicitResult(action="accept", content={"confirm": True})
        if "content" in properties:
            return ElicitResult(
                action="accept", content={"content": "updated by client"}
            )
        return ElicitResult(action="accept", content={})

    config = ClientConfig(server_script=SECURE_SERVER, workspace=workspace)
    client = PermissionAwareClient(
        config,
        policy_path=policy_for(tmp_path, workspace),
        approval_callback=approve,
        elicitation_handler=elicit,
        approvals=ApprovalManager(ttl_seconds=60),
    )
    try:
        await client.connect()

        read = await client.call_tool("read_file", {"path": "notes.txt"})
        assert not read.is_error

        updated = await client.call_tool(
            "update_file", {"path": "notes.txt", "content": None}
        )
        assert not updated.is_error
        assert (workspace / "notes.txt").read_text(encoding="utf-8") == "updated by client"

        with pytest.raises(PermissionDenied):
            await client.call_tool(
                "delete_file", {"path": "doomed.txt"}, approval_callback=reject
            )
        assert (workspace / "doomed.txt").exists()

        with pytest.raises(PermissionDenied):
            await client.call_tool("run_shell", {"command": "dir"})

        with pytest.raises(PermissionDenied):
            await client.call_tool("unknown_tool", {})

        deleted = await client.call_tool("delete_file", {"path": "doomed.txt"})
        assert not deleted.is_error
        assert not (workspace / "doomed.txt").exists()
    finally:
        await client.close()

    assert not client.connected


def test_permission_manager_has_no_llm_dependency() -> None:
    import inspect

    parameters = inspect.signature(PermissionManager.__init__).parameters
    assert not any(
        "llm" in name.lower() or "model" in name.lower() for name in parameters
    )


async def test_elicitation_handler_form_accept_and_url() -> None:
    form = ElicitRequestFormParams(
        mode="form",
        message="Provide data",
        requested_schema={
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "reason": {"type": "string"},
            },
            "required": ["content"],
        },
    )
    handler = ElicitationHandler(auto=True, auto_values={"content": "auto content"})
    result = await handler(None, form)
    assert result.action == "accept"
    assert result.content == {"content": "auto content"}

    url = ElicitRequestURLParams(
        mode="url",
        message="Open this",
        url="https://example.com/auth",
        elicitation_id="elicit-1",
    )
    url_result = await handler(None, url)
    assert url_result.action == "accept"


async def test_elicitation_handler_reject_and_cancel() -> None:
    form = ElicitRequestFormParams(
        mode="form",
        message="Provide data",
        requested_schema={
            "type": "object",
            "properties": {"content": {"type": "string"}},
            "required": ["content"],
        },
    )
    answers = iter(["r"])
    handler = ElicitationHandler(ask=lambda prompt: _next(answers))
    rejected = await handler(None, form)
    assert rejected.action == "decline"

    answers = iter(["c"])
    handler = ElicitationHandler(ask=lambda prompt: _next(answers))
    cancelled = await handler(None, form)
    assert cancelled.action == "cancel"


async def _next(values: Any) -> str:
    return next(values)


async def test_elicitation_handler_refuses_sensitive_fields() -> None:
    form = ElicitRequestFormParams(
        mode="form",
        message="Login",
        requested_schema={
            "type": "object",
            "properties": {"password": {"type": "string"}},
            "required": ["password"],
        },
    )
    handler = ElicitationHandler(auto=True)
    result = await handler(None, form)
    assert result.action == "decline"


async def test_llm_risk_opinion_is_advisory() -> None:
    model = GenericFakeChatModel(messages=iter([AIMessage(content="LOW - looks fine")]))
    deterministic = RiskAssessment(
        RiskLevel.CRITICAL, ("destructive delete",), {"tool": "delete_file"}
    )
    opinion = await llm_risk_opinion(model, "delete_file", {}, deterministic)
    assert opinion.source == "llm"
    assert opinion.risk is RiskLevel.LOW
    assert parse_risk("HIGH risk", RiskLevel.LOW) is RiskLevel.HIGH


def test_security_gui_smoke() -> None:
    tkinter = pytest.importorskip("tkinter")
    from module_06_mcp_security.gui_client.app import MCPGuiApp

    root = tkinter.Tk()
    root.withdraw()
    app = MCPGuiApp(root)
    root.update()
    app.shutdown()
    root.destroy()
