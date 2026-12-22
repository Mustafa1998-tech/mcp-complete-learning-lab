"""Permission enforcement, approval orchestration, and audit logging.

Order of checks for every tool call:
  1. deterministic policy evaluation
  2. deterministic risk assessment (can escalate, never de-escalate)
  3. approval request when required
  4. immediate revalidation before execution
  5. single-use approval consumption
  6. execution
"""

from __future__ import annotations

import threading
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any, TypeVar

from module_06_mcp_security.base_client.approval_manager import (
    ApprovalManager,
    ApprovalRequest,
    arguments_digest,
    redact_arguments,
)
from module_06_mcp_security.base_client.policy_engine import (
    Decision,
    PolicyEngine,
    RiskLevel,
)
from module_06_mcp_security.base_client.risk_assessor import (
    RiskAssessment,
    RiskAssessor,
)

T = TypeVar("T")


class PermissionDenied(Exception):
    """The policy (or the user) refused the operation."""


class ApprovalRequired(Exception):
    """Approval is needed but no approval callback was provided."""

    def __init__(self, request: ApprovalRequest) -> None:
        self.request = request
        super().__init__(
            f"Approval required for {request.tool_name} ({request.risk.value})."
        )


@dataclass(frozen=True)
class Authorization:
    decision: Decision
    reason: str
    risk: RiskAssessment
    policy_risk: RiskLevel


@dataclass(frozen=True)
class AuditEntry:
    timestamp: str
    event: str
    tool: str
    arguments_digest: str
    arguments_summary: dict[str, Any]
    risk: RiskLevel | None
    decision: Decision | None
    reason: str
    outcome: str


class AuditLog:
    """Bounded in-memory log; only redacted argument summaries are stored."""

    def __init__(self, max_entries: int = 500) -> None:
        self._entries: deque[AuditEntry] = deque(maxlen=max_entries)
        self._lock = threading.Lock()

    def record(
        self,
        event: str,
        tool: str,
        arguments: dict[str, Any],
        *,
        risk: RiskLevel | None,
        decision: Decision | None,
        reason: str,
        outcome: str = "",
    ) -> AuditEntry:
        entry = AuditEntry(
            timestamp=datetime.now().isoformat(timespec="seconds"),
            event=event,
            tool=tool,
            arguments_digest=arguments_digest(arguments),
            arguments_summary=redact_arguments(arguments),
            risk=risk,
            decision=decision,
            reason=reason,
            outcome=outcome,
        )
        with self._lock:
            self._entries.append(entry)
        return entry

    def entries(self) -> list[AuditEntry]:
        with self._lock:
            return list(self._entries)

    def to_text(self) -> str:
        lines = []
        for entry in self.entries():
            lines.append(
                f"{entry.timestamp} | {entry.event} | {entry.tool} | "
                f"risk={entry.risk.value if entry.risk else '-'} | "
                f"decision={entry.decision.value if entry.decision else '-'} | "
                f"{entry.reason} | {entry.outcome}"
            )
        return "\n".join(lines)

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()


class PermissionManager:
    """Authoritative gate between the agent and any MCP tool call."""

    def __init__(
        self,
        policy: PolicyEngine,
        risk_assessor: RiskAssessor | None = None,
        approvals: ApprovalManager | None = None,
        audit: AuditLog | None = None,
    ) -> None:
        self.policy = policy
        self.risk_assessor = risk_assessor or RiskAssessor()
        self.approvals = approvals or ApprovalManager()
        self.audit = audit or AuditLog()

    def evaluate(
        self, tool_name: str, arguments: dict[str, Any] | None = None
    ) -> Authorization:
        args = arguments or {}
        try:
            policy_decision = self.policy.evaluate(tool_name, args)
            risk = self.risk_assessor.assess(
                tool_name, args, self.policy.workspace_roots
            )
        except Exception as exc:  # noqa: BLE001 - security checks fail closed
            risk = RiskAssessment(
                level=RiskLevel.CRITICAL,
                reasons=(f"Security evaluation error: {exc}",),
                factors={"error": type(exc).__name__},
            )
            self.audit.record(
                "POLICY_FAILURE",
                tool_name,
                args,
                risk=RiskLevel.CRITICAL,
                decision=Decision.DENY,
                reason=f"Evaluation failed ({type(exc).__name__}: {exc}); denied.",
            )
            return Authorization(
                decision=Decision.DENY,
                reason="Security evaluation failed; denied by fail-closed policy.",
                risk=risk,
                policy_risk=RiskLevel.CRITICAL,
            )

        decision = policy_decision.decision
        reason = policy_decision.reason
        if (
            decision is Decision.ALLOW
            and risk.level.rank >= RiskLevel.HIGH.rank
            and risk.level.rank > policy_decision.risk.rank
        ):
            decision = Decision.REQUIRE_APPROVAL
            reason += (
                f" Escalated to approval: deterministic risk is {risk.level.value}."
            )

        self.audit.record(
            "POLICY_DECISION",
            tool_name,
            args,
            risk=risk.level,
            decision=decision,
            reason=reason,
        )
        return Authorization(
            decision=decision,
            reason=reason,
            risk=risk,
            policy_risk=policy_decision.risk,
        )

    async def authorize_and_execute(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        executor: Callable[[], Awaitable[T]],
        approval_callback: Callable[[ApprovalRequest], Awaitable[bool]] | None = None,
    ) -> T:
        """Enforce policy, obtain approval if needed, then execute exactly once."""
        authorization = self.evaluate(tool_name, arguments)

        if authorization.decision is Decision.DENY:
            self.audit.record(
                "DENIED",
                tool_name,
                arguments,
                risk=authorization.risk.level,
                decision=Decision.DENY,
                reason=authorization.reason,
            )
            raise PermissionDenied(authorization.reason)

        request: ApprovalRequest | None = None
        if authorization.decision is Decision.REQUIRE_APPROVAL:
            request = self.approvals.create(
                tool_name,
                arguments,
                authorization.risk.level,
                authorization.reason,
            )
            self.audit.record(
                "APPROVAL_REQUESTED",
                tool_name,
                arguments,
                risk=authorization.risk.level,
                decision=Decision.REQUIRE_APPROVAL,
                reason=authorization.reason,
                outcome=request.id,
            )
            if approval_callback is None:
                raise ApprovalRequired(request)

            approved = await approval_callback(request)
            if not approved:
                self.approvals.reject(request.id, "rejected by user")
                self.audit.record(
                    "APPROVAL_REJECTED",
                    tool_name,
                    arguments,
                    risk=authorization.risk.level,
                    decision=Decision.REQUIRE_APPROVAL,
                    reason="User rejected the operation.",
                    outcome=request.id,
                )
                raise PermissionDenied("User rejected the operation.")

            self.approvals.approve(request.id, "approved by user")
            self.audit.record(
                "APPROVAL_GRANTED",
                tool_name,
                arguments,
                risk=authorization.risk.level,
                decision=Decision.REQUIRE_APPROVAL,
                reason="User approved the operation.",
                outcome=request.id,
            )

        # Immediate revalidation: policy or arguments may have changed.
        recheck = self.evaluate(tool_name, arguments)
        if recheck.decision is Decision.DENY:
            raise PermissionDenied(f"Policy changed before execution: {recheck.reason}")

        if request is not None:
            # Single-use, bound to this exact tool + arguments.
            self.approvals.consume(request.id, tool_name, arguments)
        elif recheck.decision is Decision.REQUIRE_APPROVAL:
            raise PermissionDenied(
                "Approval is now required but no approval exists (fail closed)."
            )

        try:
            result = await executor()
        except Exception as exc:
            self.audit.record(
                "EXECUTION_FAILED",
                tool_name,
                arguments,
                risk=authorization.risk.level,
                decision=authorization.decision,
                reason="Tool execution raised an exception.",
                outcome=f"{type(exc).__name__}: {exc}",
            )
            raise

        self.audit.record(
            "EXECUTION_SUCCEEDED",
            tool_name,
            arguments,
            risk=authorization.risk.level,
            decision=authorization.decision,
            reason="Tool executed successfully.",
        )
        return result
