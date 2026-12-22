"""Minimal logging setup that never prints secrets."""

from __future__ import annotations

import logging
import os
import sys


class SecretFilter(logging.Filter):
    """Replace known secret values with ``***`` in log records."""

    _SECRET_ENV_VARS = ("CONTEXT7_API_KEY", "LLM_API_KEY", "OPENAI_API_KEY")

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        for name in self._SECRET_ENV_VARS:
            secret = os.getenv(name)
            if secret and secret in message:
                message = message.replace(secret, "***")
        record.msg = message
        record.args = ()
        return True


def setup_logging(level: str | None = None) -> None:
    """Configure one clean stderr handler for the whole lab."""
    level_name = (level or os.getenv("LOG_LEVEL", "INFO")).upper()
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(
        logging.Formatter(
            fmt="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
            datefmt="%H:%M:%S",
        )
    )
    handler.addFilter(SecretFilter())

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(getattr(logging, level_name, logging.INFO))


def get_logger(name: str) -> logging.Logger:
    """Return a named logger (setup_logging configures the root logger)."""
    return logging.getLogger(name)
