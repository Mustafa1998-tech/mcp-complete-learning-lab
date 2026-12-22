"""Policy loading, evaluation, workspace restrictions, fail-closed behavior."""

from __future__ import annotations

from pathlib import Path

import pytest

from module_06_mcp_security.base_client.policy_engine import (
    Decision,
    PolicyEngine,
    PolicyError,
)


@pytest.fixture()
def engine() -> PolicyEngine:
    return PolicyEngine.from_file()


def test_default_policy_loads(engine: PolicyEngine) -> None:
    assert engine.rules
    assert engine.default_decision is Decision.DENY
    assert engine.workspace_roots


def test_allowed_read_and_create(engine: PolicyEngine) -> None:
    read = engine.evaluate("read_file", {"path": "README.md"})
    assert read.decision is Decision.ALLOW

    create = engine.evaluate("create_file", {"path": "new.txt"})
    assert create.decision is Decision.ALLOW


def test_sensitive_operations_require_approval(engine: PolicyEngine) -> None:
    update = engine.evaluate("update_file", {"path": "notes.txt"})
    assert update.decision is Decision.REQUIRE_APPROVAL

    delete = engine.evaluate("delete_file", {"path": "notes.txt"})
    assert delete.decision is Decision.REQUIRE_APPROVAL


def test_unknown_tool_is_denied(engine: PolicyEngine) -> None:
    decision = engine.evaluate("not_a_real_tool", {})
    assert decision.decision is Decision.DENY
    assert "No policy rule" in decision.reason


def test_workspace_escape_is_denied(engine: PolicyEngine) -> None:
    traversal = engine.evaluate("read_file", {"path": "../outside.txt"})
    assert traversal.decision is Decision.DENY

    absolute = engine.evaluate("read_file", {"path": "C:\\Windows\\win.ini"})
    assert absolute.decision is Decision.DENY


def test_invalid_policy_file_raises(tmp_path: Path) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text("{not valid json", encoding="utf-8")
    with pytest.raises(PolicyError):
        PolicyEngine.from_file(bad)

    missing_decision = tmp_path / "bad_rule.json"
    missing_decision.write_text(
        '{"workspace_roots": [], "rules": [{"tool": "x", "operation": "y", "risk": "LOW", "decision": "MAYBE"}]}',
        encoding="utf-8",
    )
    with pytest.raises(PolicyError):
        PolicyEngine.from_file(missing_decision)


def test_evaluation_error_fails_closed(
    engine: PolicyEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(path: str) -> bool:
        raise RuntimeError("broken policy")

    monkeypatch.setattr(engine, "_inside_workspace", boom)
    decision = engine.evaluate("read_file", {"path": "README.md"})
    assert decision.decision is Decision.DENY
    assert "failed" in decision.reason


def test_save_and_reload(tmp_path: Path, engine: PolicyEngine) -> None:
    target = tmp_path / "policy.json"
    engine.save(target)
    assert target.is_file()

    engine.update_rule_decision(0, Decision.DENY)
    assert engine.rules[0].decision is Decision.DENY

    engine.reload()
    assert engine.rules[0].decision is not Decision.DENY
