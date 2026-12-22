"""Deterministic, explainable risk assessment.

This assessor is rule-based on purpose: risk for security decisions must
not depend on an LLM. The AI host may show an additional LLM opinion, but
that opinion is advisory only.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from module_06_mcp_security.base_client.policy_engine import RiskLevel, max_risk


@dataclass(frozen=True)
class RiskAssessment:
    level: RiskLevel
    reasons: tuple[str, ...]
    factors: dict[str, str]


class RiskAssessor:
    """Classify a tool call using tool identity, arguments, and workspace."""

    TOOL_BASELINE: dict[str, RiskLevel] = {
        "list_workspace_files": RiskLevel.LOW,
        "read_file": RiskLevel.LOW,
        "create_file": RiskLevel.MEDIUM,
        "update_file": RiskLevel.HIGH,
        "delete_file": RiskLevel.CRITICAL,
    }

    SENSITIVE_NAMES = (
        "config",
        "secret",
        ".env",
        "key",
        "password",
        "credential",
        "token",
    )

    def assess(
        self,
        tool_name: str,
        arguments: dict[str, Any] | None,
        workspace_roots: list[Path] | tuple[Path, ...] = (),
    ) -> RiskAssessment:
        args = arguments or {}
        level = self.TOOL_BASELINE.get(tool_name, RiskLevel.CRITICAL)
        reasons = [f"Tool '{tool_name}' baseline risk is {level.value}."]
        factors: dict[str, str] = {"tool": tool_name}

        path_value = args.get("path") or args.get("relative_path")
        if isinstance(path_value, str) and path_value:
            factors["target"] = path_value
            candidate_input = Path(path_value)

            if candidate_input.is_absolute():
                level = RiskLevel.CRITICAL
                reasons.append("Absolute path targets the host filesystem.")
                factors["path"] = "absolute"
            elif ".." in candidate_input.parts:
                level = RiskLevel.CRITICAL
                reasons.append("Path traversal ('..') detected.")
                factors["path"] = "traversal"
            else:
                inside = False
                for root in workspace_roots:
                    resolved = (Path(root).resolve() / candidate_input).resolve()
                    if resolved.is_relative_to(Path(root).resolve()):
                        inside = True
                        break
                if workspace_roots and not inside:
                    level = RiskLevel.CRITICAL
                    reasons.append("Target is outside every approved workspace root.")
                    factors["path"] = "outside_workspace"
                elif any(part in path_value.lower() for part in self.SENSITIVE_NAMES):
                    level = max_risk(level, RiskLevel.HIGH)
                    reasons.append("Target name looks sensitive (config/secret/key/...).")
                    factors["path"] = "sensitive_name"

        if isinstance(args.get("content"), str) and len(args["content"]) > 10_000:
            level = max_risk(level, RiskLevel.HIGH)
            reasons.append("Very large content payload.")

        factors["risk"] = level.value
        return RiskAssessment(level=level, reasons=tuple(reasons), factors=factors)
