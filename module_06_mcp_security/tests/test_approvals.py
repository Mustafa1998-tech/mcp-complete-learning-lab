"""Approval lifecycle: single use, digest binding, rejection, expiry, redaction."""

from __future__ import annotations

import json

import pytest

from module_06_mcp_security.base_client.approval_manager import (
    ApprovalError,
    ApprovalManager,
    ApprovalStatus,
    redact_arguments,
)
from module_06_mcp_security.base_client.policy_engine import RiskLevel


def test_approve_then_consume_once() -> None:
    manager = ApprovalManager(ttl_seconds=60)
    request = manager.create(
        "delete_file", {"path": "a.txt"}, RiskLevel.CRITICAL, "delete"
    )
    assert manager.pending() == [request]

    manager.approve(request.id)
    manager.consume(request.id, "delete_file", {"path": "a.txt"})
    assert request.status is ApprovalStatus.CONSUMED

    with pytest.raises(ApprovalError):
        manager.consume(request.id, "delete_file", {"path": "a.txt"})


def test_arguments_cannot_change_after_approval() -> None:
    manager = ApprovalManager(ttl_seconds=60)
    request = manager.create(
        "update_file", {"path": "a.txt", "content": "one"}, RiskLevel.HIGH, "edit"
    )
    manager.approve(request.id)

    with pytest.raises(ApprovalError):
        manager.consume(
            request.id, "update_file", {"path": "a.txt", "content": "two"}
        )


def test_reject_and_cancel() -> None:
    manager = ApprovalManager(ttl_seconds=60)
    first = manager.create("delete_file", {"path": "a"}, RiskLevel.CRITICAL, "x")
    manager.reject(first.id, "no")
    assert first.status is ApprovalStatus.REJECTED
    with pytest.raises(ApprovalError):
        manager.consume(first.id, "delete_file", {"path": "a"})

    second = manager.create("delete_file", {"path": "b"}, RiskLevel.CRITICAL, "x")
    manager.cancel(second.id)
    assert second.status is ApprovalStatus.CANCELLED


def test_approval_expires() -> None:
    now = [1000.0]
    manager = ApprovalManager(ttl_seconds=10, clock=lambda: now[0])
    request = manager.create("delete_file", {"path": "a"}, RiskLevel.CRITICAL, "x")
    now[0] = 2000.0
    assert manager.pending() == []
    assert request.status is ApprovalStatus.EXPIRED


def test_redaction_hides_secrets_and_content() -> None:
    summary = redact_arguments(
        {
            "path": "a.txt",
            "content": "a very secret body",
            "password": "hunter2",
            "api_key": "abc123",
        }
    )
    dumped = json.dumps(summary)
    assert "hunter2" not in dumped
    assert "abc123" not in dumped
    assert "very secret body" not in dumped
    assert summary["password"] == "***"
    assert summary["content"].startswith("<content:")
