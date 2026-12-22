"""Shared configuration for the Module 05 applications."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = PROJECT_ROOT / "module_04_enhanced_server" / "workspace"
DEFAULT_ADVANCED_URL = os.getenv(
    "MCP_ADVANCED_HTTP_URL", "http://127.0.0.1:8020/mcp"
)


@dataclass(frozen=True)
class HostSettings:
    """Runtime settings for the AI-powered host."""

    url: str = DEFAULT_ADVANCED_URL
    roots: tuple[Path, ...] = field(default_factory=lambda: (WORKSPACE,))
    request: str | None = None
    auto_approve: bool = False
    recursion_limit: int = 16

    @classmethod
    def from_env(cls) -> "HostSettings":
        return cls(
            url=os.getenv("MCP_ADVANCED_HTTP_URL", DEFAULT_ADVANCED_URL),
            auto_approve=os.getenv("MCP_AUTO_APPROVE", "0") == "1",
        )
