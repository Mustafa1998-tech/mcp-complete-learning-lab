"""Configuration for MCP servers and the LLM provider.

Everything is read from environment variables (.env). No secret is ever
hardcoded, and secret-bearing fields are hidden from repr().
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from langchain_core.language_models import BaseChatModel

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEMO_SERVER = PROJECT_ROOT / "local_servers" / "demo_server.py"

TransportName = Literal["stdio", "streamable_http"]


@dataclass(frozen=True)
class MCPServerConfig:
    """How to reach one MCP server."""

    name: str
    transport: TransportName
    command: str | None = None
    args: tuple[str, ...] = ()
    env: dict[str, str] = field(default_factory=dict, repr=False)
    url: str | None = None
    headers: dict[str, str] = field(default_factory=dict, repr=False)


@dataclass(frozen=True)
class LLMSettings:
    """Provider-neutral LLM settings.

    ``provider`` is currently ``openai-compatible`` (which also covers
    locally hosted OpenAI-compatible servers such as Ollama, vLLM and
    LM Studio) or ``none``.
    """

    provider: str = "openai-compatible"
    model: str = ""
    api_key: str | None = field(default=None, repr=False)
    base_url: str | None = None
    temperature: float = 0.0

    @classmethod
    def from_env(cls) -> "LLMSettings":
        return cls(
            provider=os.getenv("LLM_PROVIDER", "openai-compatible").strip().lower(),
            model=os.getenv("LLM_MODEL", "").strip(),
            api_key=os.getenv("LLM_API_KEY", "").strip() or None,
            base_url=os.getenv("LLM_BASE_URL", "").strip() or None,
            temperature=float(os.getenv("LLM_TEMPERATURE", "0")),
        )

    @property
    def is_configured(self) -> bool:
        if self.provider == "none" or not self.model:
            return False
        # A local OpenAI-compatible endpoint often needs no real key.
        return bool(self.api_key or self.base_url)

    def describe(self) -> str:
        if not self.is_configured:
            return "LLM: not configured (agent reasoning disabled; MCP tools still work)"
        location = self.base_url or "https://api.openai.com/v1 (default)"
        return f"LLM: {self.model} via {self.provider} at {location}"

    def create_model(self) -> BaseChatModel | None:
        """Return a chat model, or None when no credentials are configured."""
        if not self.is_configured:
            return None
        if self.provider not in {"openai-compatible", "openai", "ollama"}:
            raise ValueError(
                f"Unsupported LLM_PROVIDER={self.provider!r}. "
                "Use 'openai-compatible' or 'none'."
            )

        from langchain_openai import ChatOpenAI

        api_key = self.api_key or ("not-needed" if self.base_url else None)
        if api_key is None:
            return None
        kwargs: dict[str, object] = {
            "model": self.model,
            "temperature": self.temperature,
            "api_key": api_key,
        }
        if self.base_url:
            kwargs["base_url"] = self.base_url
        return ChatOpenAI(**kwargs)


def _local_host(host: str) -> str:
    if host not in {"127.0.0.1", "localhost", "::1"}:
        raise ValueError("Local MCP servers must bind to localhost only.")
    return host


def local_stdio_server(name: str = "local-demo") -> MCPServerConfig:
    """The local demo server launched as a STDIO child process."""
    return MCPServerConfig(
        name=name,
        transport="stdio",
        command=sys.executable,
        args=(str(DEMO_SERVER), "--transport", "stdio"),
        env={"PYTHONUTF8": "1"},
    )


def local_http_server(name: str = "local-http") -> MCPServerConfig:
    """The local demo server reached over Streamable HTTP."""
    host = _local_host(os.getenv("MCP_HTTP_HOST", "127.0.0.1"))
    port = os.getenv("MCP_HTTP_PORT", "8000")
    url = os.getenv("MCP_HTTP_URL", f"http://{host}:{port}/mcp")
    return MCPServerConfig(name=name, transport="streamable_http", url=url)


def context7_http_server(name: str = "context7") -> MCPServerConfig:
    """Official hosted Context7 endpoint (Streamable HTTP)."""
    headers: dict[str, str] = {}
    api_key = os.getenv("CONTEXT7_API_KEY", "").strip()
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    return MCPServerConfig(
        name=name,
        transport="streamable_http",
        url=os.getenv("CONTEXT7_HTTP_URL", "https://mcp.context7.com/mcp"),
        headers=headers,
    )


def context7_stdio_server(name: str = "context7-stdio") -> MCPServerConfig:
    """Official Context7 npm server launched over STDIO (needs npx)."""
    env: dict[str, str] = {}
    api_key = os.getenv("CONTEXT7_API_KEY", "").strip()
    if api_key:
        env["CONTEXT7_API_KEY"] = api_key
    if os.name == "nt":
        command, args = "cmd", ("/c", "npx", "-y", "@upstash/context7-mcp")
    else:
        command, args = "npx", ("-y", "@upstash/context7-mcp")
    return MCPServerConfig(
        name=name, transport="stdio", command=command, args=args, env=env
    )


def gitmcp_server(
    name: str = "gitmcp", repo: str = "langchain-ai/langgraph"
) -> MCPServerConfig:
    """GitMCP: a free MCP server for any public GitHub repository."""
    base = os.getenv("GITMCP_URL", f"https://gitmcp.io/{repo}")
    return MCPServerConfig(name=name, transport="streamable_http", url=base)
