"""Approval requests bound to exact tool arguments.

An approval is single-use: it is consumed right before execution and
cannot be replayed, even for the same tool, and cannot be reused when the
arguments change.
"""

from __future__ import annotations

import hashlib
import json
import threading
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable

from module_06_mcp_security.base_client.policy_engine import RiskLevel


class ApprovalStatus(str, Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"
    CONSUMED = "CONSUMED"
    EXPIRED = "EXPIRED"


class ApprovalError(Exception):
    """Raised when an approval is missing, expired, or replayed."""


def arguments_digest(arguments: dict[str, Any]) -> str:
    canonical = json.dumps(
        arguments, sort_keys=True, ensure_ascii=False, default=str
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


_SENSITIVE_KEYS = ("password", "secret", "token", "key", "credential", "api_key")


def redact_arguments(arguments: dict[str, Any]) -> dict[str, Any]:
    """Safe summary for logs and UIs: never log raw secrets."""
    redacted: dict[str, Any] = {}
    for name, value in arguments.items():
        lowered = name.lower()
        if any(marker in lowered for marker in _SENSITIVE_KEYS):
            redacted[name] = "***"
        elif lowered == "content" and isinstance(value, str):
            redacted[name] = f"<content: {len(value)} chars>"
        elif isinstance(value, str) and len(value) > 200:
            redacted[name] = f"{value[:200]}... <{len(value)} chars>"
        else:
            redacted[name] = value
    return redacted


@dataclass
class ApprovalRequest:
    id: str
    tool_name: str
    arguments: dict[str, Any] = field(repr=False)
    arguments_digest: str
    risk: RiskLevel
    reason: str
    status: ApprovalStatus = ApprovalStatus.PENDING
    created_at: float = 0.0
    expires_at: float = 0.0
    decided_at: float | None = None
    note: str = ""

    def preview(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "tool": self.tool_name,
            "arguments": redact_arguments(self.arguments),
            "digest": self.arguments_digest,
            "risk": self.risk.value,
            "reason": self.reason,
            "status": self.status.value,
        }


class ApprovalManager:
    """Thread-safe registry of pending/decided approvals."""

    def __init__(
        self, ttl_seconds: float = 300.0, clock: Callable[[], float] = time.time
    ) -> None:
        self._ttl = ttl_seconds
        self._clock = clock
        self._requests: dict[str, ApprovalRequest] = {}
        self._lock = threading.Lock()

    def create(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        risk: RiskLevel,
        reason: str,
    ) -> ApprovalRequest:
        with self._lock:
            self._expire_locked()
            now = self._clock()
            request = ApprovalRequest(
                id=uuid.uuid4().hex,
                tool_name=tool_name,
                arguments=dict(arguments),
                arguments_digest=arguments_digest(arguments),
                risk=risk,
                reason=reason,
                created_at=now,
                expires_at=now + self._ttl,
            )
            self._requests[request.id] = request
            return request

    def get(self, request_id: str) -> ApprovalRequest:
        with self._lock:
            request = self._requests.get(request_id)
            if request is None:
                raise ApprovalError(f"Unknown approval id: {request_id}")
            return request

    def pending(self) -> list[ApprovalRequest]:
        with self._lock:
            self._expire_locked()
            return [
                request
                for request in self._requests.values()
                if request.status is ApprovalStatus.PENDING
            ]

    def all_requests(self) -> list[ApprovalRequest]:
        with self._lock:
            self._expire_locked()
            return list(self._requests.values())

    def approve(self, request_id: str, note: str = "") -> ApprovalRequest:
        return self._decide(request_id, ApprovalStatus.APPROVED, note)

    def reject(self, request_id: str, note: str = "") -> ApprovalRequest:
        return self._decide(request_id, ApprovalStatus.REJECTED, note)

    def cancel(self, request_id: str, note: str = "") -> ApprovalRequest:
        return self._decide(request_id, ApprovalStatus.CANCELLED, note)

    def _decide(
        self, request_id: str, status: ApprovalStatus, note: str
    ) -> ApprovalRequest:
        with self._lock:
            self._expire_locked()
            request = self._requests.get(request_id)
            if request is None:
                raise ApprovalError(f"Unknown approval id: {request_id}")
            if request.status is not ApprovalStatus.PENDING:
                raise ApprovalError(
                    f"Approval {request_id} is {request.status.value}, not PENDING."
                )
            request.status = status
            request.decided_at = self._clock()
            request.note = note
            return request

    def consume(
        self, request_id: str, tool_name: str, arguments: dict[str, Any]
    ) -> ApprovalRequest:
        """Mark an approval as used, verifying tool and exact arguments."""
        with self._lock:
            self._expire_locked()
            request = self._requests.get(request_id)
            if request is None:
                raise ApprovalError(f"Unknown approval id: {request_id}")
            if request.status is not ApprovalStatus.APPROVED:
                raise ApprovalError(
                    f"Approval {request_id} is {request.status.value}; cannot execute."
                )
            if request.tool_name != tool_name:
                raise ApprovalError("Approval was issued for a different tool.")
            if request.arguments_digest != arguments_digest(arguments):
                raise ApprovalError("Arguments changed after approval.")
            request.status = ApprovalStatus.CONSUMED
            request.decided_at = self._clock()
            return request

    def _expire_locked(self) -> None:
        now = self._clock()
        for request in self._requests.values():
            if (
                request.status in {ApprovalStatus.PENDING, ApprovalStatus.APPROVED}
                and now > request.expires_at
            ):
                request.status = ApprovalStatus.EXPIRED

    def clear(self) -> None:
        with self._lock:
            self._requests.clear()
