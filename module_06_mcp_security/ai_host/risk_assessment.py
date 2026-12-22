"""Risk assessment for the AI host.

The deterministic assessor is authoritative. The LLM opinion is shown to
the user as extra context and is NEVER passed to the policy engine.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage

from module_06_mcp_security.base_client.policy_engine import RiskLevel
from module_06_mcp_security.base_client.risk_assessor import RiskAssessment

_RISK_ORDER = ("LOW", "MEDIUM", "HIGH", "CRITICAL")


@dataclass(frozen=True)
class RiskOpinion:
    risk: RiskLevel
    explanation: str
    source: str  # "llm" or "fallback"


def parse_risk(text: str, fallback: RiskLevel) -> RiskLevel:
    upper = text.upper()
    for level in reversed(_RISK_ORDER):
        if level in upper:
            return RiskLevel(level)
    return fallback


async def llm_risk_opinion(
    model: BaseChatModel | None,
    tool_name: str,
    arguments: dict[str, Any],
    deterministic: RiskAssessment,
) -> RiskOpinion:
    """Ask the LLM for a *recommendation* only (advisory)."""
    if model is None:
        return RiskOpinion(
            deterministic.level,
            "No LLM configured; deterministic assessment only.",
            "fallback",
        )

    prompt = (
        f"Tool: {tool_name}\n"
        f"Arguments (redacted): {list(arguments)}\n"
        f"Deterministic risk: {deterministic.level.value}\n"
        f"Reasons: {'; '.join(deterministic.reasons)}\n\n"
        "Recommend a risk level (LOW/MEDIUM/HIGH/CRITICAL) and explain briefly. "
        "You are advisory only; you cannot grant permission."
    )
    try:
        response = await model.ainvoke(
            [
                SystemMessage(
                    content="You are a security reviewer. Recommendations are advisory only."
                ),
                HumanMessage(content=prompt),
            ]
        )
        text = str(response.content)
        return RiskOpinion(parse_risk(text, deterministic.level), text[:600], "llm")
    except Exception as exc:  # noqa: BLE001 - advisory feature must not break the flow
        return RiskOpinion(
            deterministic.level, f"LLM risk opinion failed: {exc}", "fallback"
        )
