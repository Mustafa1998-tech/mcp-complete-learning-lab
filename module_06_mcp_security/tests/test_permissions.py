"""Permission enforcement: allow, deny, approval, replay, fail-closed."""

from __future__ import annotations

from typing import Any

import pytest

from module_06_mcp_security.base_client.approval_manager import (
    ApprovalError,
    ApprovalManager,
)
from module_06_mcp_security.base_client.permission_manager import (
    ApprovalRequired,
    AuditLog,
    PermissionDenied,
    PermissionManager,
)
from module_06_mcp_security.base_client.policy_engine import (
    Decision,
    PolicyEngine,
    RiskLevel,
)
from module_06_mcp_security.base_client.risk_assessor import RiskAssessment


def make_manager() -> PermissionManager:
    return PermissionManager(
        PolicyEngine.from_file(),
        approvals=ApprovalManager(ttl_seconds=60),
        audit=AuditLog(),
    )


async def test_allowed_tool_executes() -> None:
    manager = make_manager()

    async def executor() -> str:
        return "executed"

    result = await manager.authorize_and_execute(
        "read_file", {"path": "README.md"}, executor
    )
    assert result == "executed"


async def test_denied_tool_never_executes() -> None:
    manager = make_manager()
    executed = False

    async def executor() -> str:
        nonlocal executed
        executed = True
        return "should not run"

    with pytest.raises(PermissionDenied):
        await manager.authorize_and_execute(
            "run_shell", {"command": "dir"}, executor
        )
    assert executed is False


async def test_approval_accepted_executes_once() -> None:
    manager = make_manager()

    async def approve(request: Any) -> bool:
        return True

    async def executor() -> str:
        return "updated"

    result = await manager.authorize_and_execute(
        "update_file", {"path": "notes.txt", "content": "new"}, executor, approve
    )
    assert result == "updated"
    assert all(
        request.status.value == "CONSUMED" for request in manager.approvals.all_requests()
    )


async def test_approval_rejected_blocks_execution() -> None:
    manager = make_manager()

    async def reject(request: Any) -> bool:
        return False

    async def executor() -> str:
        raise AssertionError("must not run")

    with pytest.raises(PermissionDenied):
        await manager.authorize_and_execute(
            "delete_file", {"path": "notes.txt"}, executor, reject
        )


async def test_approval_required_without_callback() -> None:
    manager = make_manager()

    async def executor() -> str:
        return "nope"

    with pytest.raises(ApprovalRequired) as info:
        await manager.authorize_and_execute(
            "delete_file", {"path": "notes.txt"}, executor
        )
    assert info.value.request.tool_name == "delete_file"
    assert manager.approvals.pending()


async def test_approval_replay_is_prevented() -> None:
    manager = make_manager()

    async def approve(request: Any) -> bool:
        return True

    async def executor() -> str:
        return "ok"

    await manager.authorize_and_execute(
        "update_file", {"path": "notes.txt", "content": "x"}, executor, approve
    )
    request = manager.approvals.all_requests()[0]
    with pytest.raises(ApprovalError):
        manager.approvals.consume(
            request.id, "update_file", {"path": "notes.txt", "content": "x"}
        )


async def test_policy_deny_beats_low_risk(monkeypatch: pytest.MonkeyPatch) -> None:
    manager = make_manager()

    def fake_assess(*args: Any, **kwargs: Any) -> RiskAssessment:
        return RiskAssessment(RiskLevel.LOW, ("looks safe",), {})

    monkeypatch.setattr(manager.risk_assessor, "assess", fake_assess)
    authorization = manager.evaluate("run_shell", {"command": "dir"})
    assert authorization.decision is Decision.DENY


async def test_broken_policy_fails_closed() -> None:
    class BrokenPolicy:
        workspace_roots = []

        def evaluate(self, tool: str, args: dict) -> Any:
            raise RuntimeError("policy crashed")

    manager = PermissionManager(BrokenPolicy())  # type: ignore[arg-type]
    authorization = manager.evaluate("read_file", {"path": "README.md"})
    assert authorization.decision is Decision.DENY
    assert "fail-closed" in authorization.reason.lower()
