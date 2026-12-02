from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

from coffe_expo_apk_builder import __version__

SECRET_PATTERNS = (
    re.compile(r"(?i)(password|passwd|token|secret|api[_-]?key|storePassword|keyPassword)(\s*[=:]\s*)([^\s,;]+)"),
    re.compile(r"(?i)(authorization:\s*(?:bearer|basic)\s+)[^\s]+"),
)
USER_PATH_PATTERNS = (
    re.compile(r"(?i)([A-Z]:\\\\Users\\\\)([^\\/\s\"']+)"),
    re.compile(r"(?i)([A-Z]:\\Users\\)([^\\/\s\"']+)"),
    re.compile(r"(?i)([A-Z]:/Users/)([^/\s\"']+)"),
    re.compile(r"(?i)(/Users/|/home/)([^/\s\"']+)"),
)
ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b")


def strip_ansi(value: str) -> str:
    """Remove ANSI escape sequences and stray ESC bytes from subprocess output."""
    return ANSI_ESCAPE_RE.sub("", value)


def sanitize(value: str) -> str:
    """Mask secrets, tokens, and local user profile names from text before logging or exporting."""
    clean = value
    for pattern in SECRET_PATTERNS:
        if "authorization" in pattern.pattern.lower():
            clean = pattern.sub(r"\1[redigido]", clean)
        else:
            clean = pattern.sub(r"\1\2[redigido]", clean)
    for pattern in USER_PATH_PATTERNS:
        clean = pattern.sub(r"\1[usuario]", clean)
    return clean


class JsonFormatter(logging.Formatter):
    """Structured JSON formatter with correlation, operation, status, and duration metadata."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "application": "Coffe Expo Apk Builder",
            "version": __version__,
            "module": record.name,
            "event": sanitize(record.getMessage()),
        }
        for key in ("operation", "status", "duration_ms", "correlation_id"):
            val = getattr(record, key, None)
            if val not in (None, ""):
                payload[key] = sanitize(str(val)) if isinstance(val, str) else val
        details = getattr(record, "details", None)
        if isinstance(details, dict) and details:
            payload["details"] = {
                str(k): sanitize(str(v)) if isinstance(v, str) else v
                for k, v in details.items()
            }
        if record.exc_info:
            payload["exception"] = sanitize(self.formatException(record.exc_info))
        return json.dumps(payload, ensure_ascii=False)


def log_event(
    logger: logging.Logger,
    level: int,
    event: str,
    *,
    operation: str = "",
    status: str = "",
    duration_ms: int | float | None = None,
    correlation_id: str = "",
    exc_info: Any = None,
    **details: Any,
) -> None:
    """Emit a structured log record with optional operation metadata and correlation id."""
    extra: dict[str, Any] = {
        "operation": operation,
        "status": status,
        "correlation_id": correlation_id,
        "details": details,
    }
    if duration_ms is not None:
        extra["duration_ms"] = round(float(duration_ms), 2)
    logger.log(level, event, extra=extra, exc_info=exc_info)


def configure_logging(directory: Path, level: int = logging.INFO) -> logging.Logger:
    """Configure the centralized rotating JSONL logger without blocking the UI."""
    directory.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("coffe_expo_apk_builder")
    logger.setLevel(level)
    for existing in list(logger.handlers):
        existing.flush()
        existing.close()
    logger.handlers.clear()
    handler = RotatingFileHandler(
        directory / "application.jsonl",
        maxBytes=5_000_000,
        backupCount=5,
        encoding="utf-8",
    )
    handler.setFormatter(JsonFormatter())
    logger.addHandler(handler)
    logger.propagate = False
    return logger
