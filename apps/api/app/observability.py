from __future__ import annotations

import json
import logging
import re
import time
from datetime import UTC, datetime
from typing import Any, cast
from uuid import UUID, uuid4

from fastapi import FastAPI, Request, Response

from app.config import Settings

_SENSITIVE_KEY_PARTS = frozenset(
    {"authorization", "cookie", "password", "secret", "token", "api_key", "oauth_code"}
)
_SENSITIVE_TEXT = re.compile(
    r"(?i)(api[_-]?key|access[_-]?token|refresh[_-]?token|password|client[_-]?secret|"
    r"(?<=[?&])(?:key|code|token))"
    r"([=:]\s*|%3[dD])([^&\s,}\]]+)"
)
_URL_CREDENTIALS = re.compile(r"(\b[a-z][a-z0-9+.-]*://)[^/\s@]+@", re.IGNORECASE)


def _redact_text(value: str) -> str:
    return _URL_CREDENTIALS.sub(r"\1[REDACTED]@", _SENSITIVE_TEXT.sub(r"\1\2[REDACTED]", value))


def _safe_log_value(key: str, value: Any) -> Any:
    normalized_key = key.casefold()
    if any(part in normalized_key for part in _SENSITIVE_KEY_PARTS):
        return "[REDACTED]"
    if isinstance(value, dict):
        return {
            str(item_key): _safe_log_value(str(item_key), item) for item_key, item in value.items()
        }
    if isinstance(value, list | tuple):
        return [_safe_log_value(key, item) for item in value]
    if isinstance(value, str):
        return _redact_text(value)
    return value


class JsonFormatter(logging.Formatter):
    _standard = set(logging.LogRecord("", 0, "", 0, "", (), None).__dict__)

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "severity": record.levelname,
            "service": "gnn-api",
            "message": _redact_text(record.getMessage()),
        }
        for key, value in record.__dict__.items():
            if key not in self._standard and key not in {"message", "asctime"}:
                payload[key] = _safe_log_value(key, value)
        if record.exc_info:
            payload["exception"] = _redact_text(self.formatException(record.exc_info))
        return json.dumps(payload, default=str, separators=(",", ":"))


def configure_logging(level: str) -> logging.Logger:
    # httpx logs full request URLs at INFO, including the server-side YouTube
    # API key query parameter. Provider failures are logged through our own
    # structured, credential-free error fields instead.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logger = logging.getLogger("gnn.api")
    logger.setLevel(level.upper())
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
    logger.propagate = False
    return logger


def _valid_correlation_id(value: str | None) -> str:
    if not value:
        return str(uuid4())
    try:
        return str(UUID(value))
    except ValueError:
        return str(uuid4())


def install_observability_middleware(app: FastAPI, settings: Settings) -> None:
    @app.middleware("http")
    async def request_context(request: Request, call_next: Any) -> Response:
        correlation_id = _valid_correlation_id(request.headers.get("X-Correlation-ID"))
        request.state.correlation_id = correlation_id
        start = time.perf_counter()
        response = cast(Response, await call_next(request))
        duration_ms = round((time.perf_counter() - start) * 1000, 2)
        response.headers["X-Correlation-ID"] = correlation_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
        response.headers["Cross-Origin-Resource-Policy"] = "same-site"
        if settings.environment == "production":
            response.headers["Content-Security-Policy"] = (
                "default-src 'none'; base-uri 'none'; frame-ancestors 'none'"
            )
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        request.app.state.logger.info(
            "http_request",
            extra={
                "correlation_id": correlation_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": duration_ms,
            },
        )
        return response
