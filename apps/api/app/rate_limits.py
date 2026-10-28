from __future__ import annotations

import hashlib
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from threading import Lock
from urllib.parse import parse_qs

from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.config import Settings


@dataclass(frozen=True, slots=True)
class RateLimitPolicy:
    name: str
    limit: int
    window_seconds: int


class FixedWindowRateLimiter:
    """Small per-process limiter; the deployment edge remains the abuse perimeter."""

    def __init__(self) -> None:
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def consume(self, key: str, policy: RateLimitPolicy) -> tuple[bool, int, int]:
        now = time.monotonic()
        with self._lock:
            events = self._events[key]
            cutoff = now - policy.window_seconds
            while events and events[0] <= cutoff:
                events.popleft()
            if len(events) >= policy.limit:
                retry_after = max(1, int(policy.window_seconds - (now - events[0])) + 1)
                return False, 0, retry_after
            events.append(now)
            return True, max(0, policy.limit - len(events)), policy.window_seconds


def _client_fingerprint(scope: Scope) -> str:
    client = scope.get("client")
    host = str(client[0]) if client else "unknown"
    return hashlib.sha256(host.encode("utf-8")).hexdigest()[:24]


def _policy_for(scope: Scope, settings: Settings) -> RateLimitPolicy | None:
    method = str(scope.get("method", "GET")).upper()
    path = str(scope.get("path", ""))
    query = parse_qs(bytes(scope.get("query_string", b"")).decode("latin-1"))

    if method == "POST" and path.rstrip("/") in {
        "/api/invitation-access/inspect",
        "/api/invitation-access/accept",
    }:
        return RateLimitPolicy("invitation-access", settings.invitation_rate_limit_per_minute, 60)
    if method == "GET" and path == "/api/videos" and query.get("q"):
        return RateLimitPolicy("video-search", settings.search_rate_limit_per_minute, 60)
    if path.startswith("/api/reports") and (
        method == "POST" or path.endswith(("/export.csv", "/export.xlsx", "/print"))
    ):
        return RateLimitPolicy("reports", settings.report_rate_limit_per_hour, 3_600)
    if method == "POST" and (
        (path.startswith("/api/channels/") and path.endswith("/refresh"))
        or path.startswith("/api/jobs/")
        or path.startswith("/api/owned-analytics/")
    ):
        return RateLimitPolicy(
            "provider-trigger",
            settings.provider_trigger_rate_limit_per_hour,
            3_600,
        )
    if method in {"POST", "PATCH", "DELETE"} and path.startswith(
        (
            "/api/settings",
            "/api/users",
            "/api/invitations",
            "/api/system",
            "/api/models",
            "/api/programs",
            "/api/review-items",
        )
    ):
        return RateLimitPolicy(
            "administrative-write",
            settings.admin_write_rate_limit_per_minute,
            60,
        )
    return None


class ApplicationRateLimitMiddleware:
    def __init__(self, app: ASGIApp, *, settings: Settings) -> None:
        self.app = app
        self.settings = settings
        self.limiter = FixedWindowRateLimiter()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        policy = _policy_for(scope, self.settings)
        if policy is None:
            await self.app(scope, receive, send)
            return
        key = f"{policy.name}:{_client_fingerprint(scope)}"
        allowed, remaining, retry_after = self.limiter.consume(key, policy)
        if not allowed:
            response = JSONResponse(
                status_code=429,
                headers={
                    "Retry-After": str(retry_after),
                    "X-RateLimit-Limit": str(policy.limit),
                    "X-RateLimit-Remaining": "0",
                },
                content={
                    "error": {
                        "code": "rate_limited",
                        "message": "This operation is temporarily rate limited. Try again later.",
                        "correlation_id": "unavailable",
                        "field_errors": [],
                        "details": {"scope": policy.name},
                    }
                },
            )
            await response(scope, receive, send)
            return

        async def send_with_limits(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message["headers"])
                headers.extend(
                    [
                        (b"x-ratelimit-limit", str(policy.limit).encode()),
                        (b"x-ratelimit-remaining", str(remaining).encode()),
                    ]
                )
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, send_with_limits)
