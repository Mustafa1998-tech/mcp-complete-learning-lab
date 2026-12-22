"""Configuration for the custom MCP client."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class ClientConfig:
    """Paths and timeouts used by the STDIO client."""

    server_script: Path
    workspace: Path
    read_timeout_seconds: float = 60.0
    connect_timeout_seconds: float = 20.0

    @classmethod
    def default(cls) -> "ClientConfig":
        return cls(
            server_script=PROJECT_ROOT
            / "module_04_enhanced_server"
            / "enhanced_server.py",
            workspace=PROJECT_ROOT / "module_04_enhanced_server" / "workspace",
        )
