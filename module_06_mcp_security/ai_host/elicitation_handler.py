"""Client-side MCP Elicitation handler for the AI host.

Supports form mode and URL mode. Never collects passwords or tokens in an
ordinary form; sensitive field names are refused.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from typing import Any

from mcp.types import ElicitResult

AskFn = Callable[[str], Awaitable[str]]

_SENSITIVE_FIELDS = ("password", "passwd", "token", "secret", "api_key", "apikey", "credential")


async def _default_ask(prompt: str) -> str:
    return await asyncio.to_thread(input, prompt)


class ElicitationHandler:
    """Handle server-initiated Elicitation requests."""

    def __init__(
        self,
        ask: AskFn | None = None,
        auto: bool = False,
        auto_values: dict[str, Any] | None = None,
    ) -> None:
        self._ask = ask or _default_ask
        self._auto = auto
        self._auto_values = auto_values or {}

    async def __call__(self, context: Any, params: Any) -> ElicitResult:
        mode = getattr(params, "mode", "form")
        if mode == "url":
            return await self._handle_url(params)
        return await self._handle_form(params)

    # ---------------------------------------------------------------- form
    async def _handle_form(self, params: Any) -> ElicitResult:
        message = getattr(params, "message", "Input requested")
        schema: dict[str, Any] = getattr(params, "requested_schema", {}) or {}
        properties: dict[str, Any] = schema.get("properties", {})
        required: set[str] = set(schema.get("required", []))

        print(f"\n[Elicitation] {message}")
        content: dict[str, Any] = {}
        for name, spec in properties.items():
            if any(marker in name.lower() for marker in _SENSITIVE_FIELDS):
                print(
                    f"Refusing to collect sensitive field '{name}' via a normal form."
                )
                return ElicitResult(action="decline")

            if self._auto:
                if name in self._auto_values:
                    raw = str(self._auto_values[name])
                elif name in required:
                    raw = str(_auto_default(spec))
                else:
                    continue
            else:
                suffix = " (required)" if name in required else " (optional)"
                raw = await self._ask(
                    f"  {name} [{spec.get('type', 'string')}]{suffix} "
                    "(r=reject, c=cancel): "
                )

            if raw.strip().lower() in {"r", "reject"}:
                return ElicitResult(action="decline")
            if raw.strip().lower() in {"c", "cancel"}:
                return ElicitResult(action="cancel")
            if raw == "" and name not in required:
                continue

            value, ok = _coerce(raw, spec.get("type"))
            if not ok:
                print(f"Invalid value for '{name}': expected {spec.get('type')}.")
                return ElicitResult(action="decline")
            content[name] = value

        missing = required - set(content)
        if missing:
            print(f"Missing required fields: {sorted(missing)}")
            return ElicitResult(action="decline")

        return ElicitResult(action="accept", content=content)

    # ----------------------------------------------------------------- url
    async def _handle_url(self, params: Any) -> ElicitResult:
        message = getattr(params, "message", "Complete this flow in your browser")
        url = getattr(params, "url", "")
        print(f"\n[Elicitation / URL mode] {message}")
        print(f"Open this URL yourself: {url}")
        print("This lab never types credentials for you.")

        if self._auto:
            return ElicitResult(action="accept")
        answer = await self._ask("Did you complete it? [y/N]: ")
        return (
            ElicitResult(action="accept")
            if answer.strip().lower() in {"y", "yes"}
            else ElicitResult(action="decline")
        )


def _auto_default(spec: dict[str, Any]) -> Any:
    kind = spec.get("type", "string")
    if kind == "boolean":
        return True
    if kind in {"number", "integer"}:
        return 0
    return "auto-value"


def _coerce(raw: str, kind: str | None) -> tuple[Any, bool]:
    try:
        if kind == "boolean":
            lowered = raw.strip().lower()
            if lowered in {"true", "1", "yes", "y"}:
                return True, True
            if lowered in {"false", "0", "no", "n"}:
                return False, True
            return None, False
        if kind == "integer":
            return int(raw), True
        if kind == "number":
            return float(raw), True
        if kind in {"array", "object"}:
            return json.loads(raw), True
        return raw, True
    except (ValueError, json.JSONDecodeError):
        return None, False
