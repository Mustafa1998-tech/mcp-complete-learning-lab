"""Deterministic JSON policy engine.

The policy engine - not the LLM - decides ALLOW / DENY / REQUIRE_APPROVAL.
Unknown tools are denied. Any evaluation error fails closed with DENY.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_POLICY_PATH = (
    PROJECT_ROOT / "module_06_mcp_security" / "policies" / "default_policy.json"
)


class Decision(str, Enum):
    ALLOW = "ALLOW"
    DENY = "DENY"
    REQUIRE_APPROVAL = "REQUIRE_APPROVAL"


class RiskLevel(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"

    @property
    def rank(self) -> int:
        return ["LOW", "MEDIUM", "HIGH", "CRITICAL"].index(self.value)


def max_risk(a: RiskLevel, b: RiskLevel) -> RiskLevel:
    return a if a.rank >= b.rank else b


@dataclass(frozen=True)
class PolicyRule:
    tool: str
    operation: str
    risk: RiskLevel
    decision: Decision
    workspace_only: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "tool": self.tool,
            "operation": self.operation,
            "risk": self.risk.value,
            "decision": self.decision.value,
            "workspace_only": self.workspace_only,
        }


@dataclass(frozen=True)
class PolicyDecision:
    decision: Decision
    reason: str
    tool: str
    operation: str
    risk: RiskLevel


class PolicyError(Exception):
    """Raised when a policy file is missing or invalid."""


class PolicyEngine:
    """Load, evaluate, edit, and persist a small policy document."""

    def __init__(
        self,
        rules: list[PolicyRule],
        workspace_roots: list[Path],
        default_decision: Decision = Decision.DENY,
        policy_path: Path | None = None,
    ) -> None:
        self.rules = list(rules)
        self.workspace_roots = [root.resolve() for root in workspace_roots]
        self.default_decision = default_decision
        self.policy_path = policy_path

    @classmethod
    def from_file(
        cls, path: Path | None = None, project_root: Path = PROJECT_ROOT
    ) -> "PolicyEngine":
        policy_path = (path or DEFAULT_POLICY_PATH).resolve()
        try:
            data = json.loads(policy_path.read_text(encoding="utf-8"))
        except FileNotFoundError as exc:
            raise PolicyError(f"Policy file not found: {policy_path}") from exc
        except json.JSONDecodeError as exc:
            raise PolicyError(f"Invalid policy JSON: {exc}") from exc
        return cls.from_dict(data, project_root=project_root, policy_path=policy_path)

    @classmethod
    def from_dict(
        cls,
        data: dict[str, Any],
        project_root: Path = PROJECT_ROOT,
        policy_path: Path | None = None,
    ) -> "PolicyEngine":
        if not isinstance(data, dict):
            raise PolicyError("Policy must be a JSON object.")
        raw_rules = data.get("rules")
        if not isinstance(raw_rules, list):
            raise PolicyError("Policy must contain a 'rules' list.")

        try:
            default_decision = Decision(data.get("default_decision", "DENY"))
        except ValueError as exc:
            raise PolicyError(f"Invalid default_decision: {exc}") from exc

        roots = data.get("workspace_roots", [])
        if not isinstance(roots, list):
            raise PolicyError("workspace_roots must be a list.")
        workspace_roots = [
            (Path(root) if Path(root).is_absolute() else project_root / root).resolve()
            for root in roots
        ]

        rules: list[PolicyRule] = []
        for index, raw in enumerate(raw_rules):
            if not isinstance(raw, dict):
                raise PolicyError(f"Rule {index} must be an object.")
            try:
                rules.append(
                    PolicyRule(
                        tool=str(raw["tool"]),
                        operation=str(raw["operation"]),
                        risk=RiskLevel(raw["risk"]),
                        decision=Decision(raw["decision"]),
                        workspace_only=bool(raw.get("workspace_only", False)),
                    )
                )
            except (KeyError, ValueError) as exc:
                raise PolicyError(f"Invalid rule {index}: {exc}") from exc

        return cls(
            rules=rules,
            workspace_roots=workspace_roots,
            default_decision=default_decision,
            policy_path=policy_path,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": 1,
            "default_decision": self.default_decision.value,
            "workspace_roots": [str(root) for root in self.workspace_roots],
            "rules": [rule.to_dict() for rule in self.rules],
        }

    def save(self, path: Path | None = None) -> Path:
        target = (path or self.policy_path)
        if target is None:
            raise PolicyError("No policy path was configured.")
        target.write_text(
            json.dumps(self.to_dict(), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        self.policy_path = target
        return target

    def reload(self) -> None:
        if self.policy_path is None:
            raise PolicyError("No policy path was configured.")
        fresh = PolicyEngine.from_file(self.policy_path)
        self.rules = fresh.rules
        self.workspace_roots = fresh.workspace_roots
        self.default_decision = fresh.default_decision

    def update_rule_decision(self, index: int, decision: Decision) -> PolicyRule:
        old = self.rules[index]
        new = PolicyRule(
            tool=old.tool,
            operation=old.operation,
            risk=old.risk,
            decision=decision,
            workspace_only=old.workspace_only,
        )
        self.rules[index] = new
        return new

    def _path_from_arguments(self, arguments: dict[str, Any]) -> str:
        for key in ("path", "relative_path"):
            value = arguments.get(key)
            if isinstance(value, str) and value:
                return value
        return "."

    def _inside_workspace(self, relative_path: str) -> bool:
        candidate_input = Path(relative_path)
        if candidate_input.is_absolute() or ".." in candidate_input.parts:
            return False
        for root in self.workspace_roots:
            candidate = (root / candidate_input).resolve()
            if candidate.is_relative_to(root):
                return True
        return False

    def evaluate(
        self, tool_name: str, arguments: dict[str, Any] | None = None
    ) -> PolicyDecision:
        """Return a decision. Never raises; errors fail closed as DENY."""
        args = arguments or {}
        try:
            rule = next((r for r in self.rules if r.tool == tool_name), None)
            if rule is None:
                return PolicyDecision(
                    decision=Decision.DENY,
                    reason=f"No policy rule for tool '{tool_name}' (deny by default).",
                    tool=tool_name,
                    operation="unknown",
                    risk=RiskLevel.CRITICAL,
                )

            if rule.workspace_only:
                path = self._path_from_arguments(args)
                if not self._inside_workspace(path):
                    return PolicyDecision(
                        decision=Decision.DENY,
                        reason=f"Path '{path}' is outside the approved workspace.",
                        tool=tool_name,
                        operation=rule.operation,
                        risk=RiskLevel.CRITICAL,
                    )

            return PolicyDecision(
                decision=rule.decision,
                reason=(
                    f"Policy rule for '{tool_name}' ({rule.operation}) says "
                    f"{rule.decision.value}."
                ),
                tool=tool_name,
                operation=rule.operation,
                risk=rule.risk,
            )
        except Exception as exc:  # noqa: BLE001 - fail closed
            return PolicyDecision(
                decision=Decision.DENY,
                reason=f"Policy evaluation failed ({type(exc).__name__}: {exc}); denied.",
                tool=tool_name,
                operation="unknown",
                risk=RiskLevel.CRITICAL,
            )
