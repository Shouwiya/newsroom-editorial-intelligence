from __future__ import annotations

import base64
import hashlib
import hmac
import os
import time
from collections import defaultdict, deque
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from threading import RLock
from typing import Annotated, Any
from uuid import uuid4

import jwt
from fastapi import Cookie, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import get_db
from app.enums import Role
from app.errors import AppError, PermissionDeniedError
from app.legal import has_current_legal_acceptance
from app.models import User

ACCESS_COOKIE_NAME = "gnn_access_token"
CSRF_COOKIE_NAME = "gnn_csrf_token"
JWT_ALGORITHM = "HS256"
PBKDF2_ITERATIONS = 600_000


def ensure_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def account_access_is_current(user: User, *, observed_at: datetime | None = None) -> bool:
    if not user.is_active:
        return False
    if user.access_expires_at is None:
        return True
    return ensure_utc(user.access_expires_at) > (observed_at or datetime.now(UTC))


def hash_password(password: str) -> str:
    if len(password) < 12:
        raise ValueError("Password must contain at least 12 characters.")
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return (
        f"pbkdf2_sha256${PBKDF2_ITERATIONS}$"
        f"{base64.urlsafe_b64encode(salt).decode()}$"
        f"{base64.urlsafe_b64encode(digest).decode()}"
    )


def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, iterations, salt_value, digest_value = encoded.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        salt = base64.urlsafe_b64decode(salt_value.encode())
        expected = base64.urlsafe_b64decode(digest_value.encode())
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, int(iterations))
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def create_access_token(user: User, settings: Settings) -> str:
    now = datetime.now(UTC)
    expires_at = now + timedelta(minutes=settings.access_token_minutes)
    if user.access_expires_at is not None:
        expires_at = min(expires_at, ensure_utc(user.access_expires_at))
    payload = {
        "sub": user.id,
        "org": user.organization_id,
        "role": user.role.value,
        "ver": user.session_version,
        "iat": now,
        "exp": expires_at,
        "jti": str(uuid4()),
    }
    return str(jwt.encode(payload, settings.secret_key, algorithm=JWT_ALGORITHM))


def decode_access_token(token: str, settings: Settings) -> dict[str, Any]:
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[JWT_ALGORITHM])
    except jwt.ExpiredSignatureError as exc:
        raise AppError("session_expired", "Your session has expired.", status_code=401) from exc
    except jwt.InvalidTokenError as exc:
        raise AppError("invalid_session", "Authentication is required.", status_code=401) from exc
    return dict(payload)


def get_current_user(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    access_token: Annotated[str | None, Cookie(alias=ACCESS_COOKIE_NAME)] = None,
) -> User:
    if not access_token:
        raise AppError("authentication_required", "Authentication is required.", status_code=401)
    payload = decode_access_token(access_token, request.app.state.settings)
    user = db.scalar(select(User).where(User.id == payload.get("sub"), User.is_active.is_(True)))
    if (
        user is None
        or user.organization_id != payload.get("org")
        or user.session_version != payload.get("ver")
        or not account_access_is_current(user)
        or not has_current_legal_acceptance(user)
    ):
        raise AppError("invalid_session", "Authentication is required.", status_code=401)
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]

ORGANIZATION_ADMIN_ROLES = frozenset({Role.ADMINISTRATOR, Role.PLATFORM_ADMIN})

ROLE_ACCESS = {
    Role.VIEWER: set(Role),
    Role.ANALYST: {Role.ANALYST, Role.EDITOR, *ORGANIZATION_ADMIN_ROLES},
    Role.EDITOR: {Role.EDITOR, *ORGANIZATION_ADMIN_ROLES},
    Role.EXECUTIVE: {Role.EXECUTIVE, *ORGANIZATION_ADMIN_ROLES},
    Role.ADMINISTRATOR: set(ORGANIZATION_ADMIN_ROLES),
    Role.PLATFORM_ADMIN: {Role.PLATFORM_ADMIN},
}


def require_minimum_role(minimum: Role) -> Callable[[CurrentUser], User]:
    """Require a role family without treating the read-only Executive as an Editor."""

    def dependency(user: CurrentUser) -> User:
        if user.role not in ROLE_ACCESS[minimum]:
            raise PermissionDeniedError()
        return user

    return dependency


def require_any_role(*allowed: Role) -> Callable[[CurrentUser], User]:
    def dependency(user: CurrentUser) -> User:
        platform_admin_allowed = user.role == Role.PLATFORM_ADMIN and Role.ADMINISTRATOR in allowed
        if user.role not in allowed and not platform_admin_allowed:
            raise PermissionDeniedError()
        return user

    return dependency


def require_csrf(
    request: Request,
    csrf_cookie: Annotated[str | None, Cookie(alias=CSRF_COOKIE_NAME)] = None,
) -> None:
    header = request.headers.get("X-CSRF-Token")
    if not csrf_cookie or not header or not hmac.compare_digest(csrf_cookie, header):
        raise AppError(
            "csrf_failed",
            "A valid CSRF token is required for this action.",
            status_code=403,
        )


class LoginRateLimiter:
    def __init__(
        self,
        *,
        account_limit: int = 8,
        ip_limit: int = 32,
        window_seconds: int = 300,
        lockout_seconds: int = 900,
    ) -> None:
        self.account_limit = account_limit
        self.ip_limit = ip_limit
        self.window_seconds = window_seconds
        self.lockout_seconds = lockout_seconds
        self._attempts: dict[str, deque[float]] = defaultdict(deque)
        self._blocked_until: dict[str, float] = {}
        self._lock = RLock()

    @staticmethod
    def keys(client_host: str, email: str) -> tuple[str, str]:
        client_digest = hashlib.sha256(client_host.encode("utf-8")).hexdigest()[:24]
        email_digest = hashlib.sha256(email.casefold().encode("utf-8")).hexdigest()[:24]
        return f"client:{client_digest}", f"account:{email_digest}"

    def _limit_for(self, key: str) -> int:
        return self.ip_limit if key.startswith("client:") else self.account_limit

    def check(self, keys: Sequence[str]) -> None:
        with self._lock:
            now = time.monotonic()
            retry_after = max(
                (int(self._blocked_until.get(key, 0) - now) + 1 for key in keys),
                default=0,
            )
        if retry_after > 0:
            raise AppError(
                "rate_limited",
                "Too many sign-in attempts. Try again later.",
                status_code=429,
                details={"retry_after_seconds": retry_after},
                headers={"Retry-After": str(retry_after)},
            )

    def record_failure(self, keys: Sequence[str]) -> None:
        with self._lock:
            now = time.monotonic()
            for key in keys:
                attempts = self._attempts[key]
                while attempts and attempts[0] < now - self.window_seconds:
                    attempts.popleft()
                attempts.append(now)
                if len(attempts) >= self._limit_for(key):
                    self._blocked_until[key] = now + self.lockout_seconds
        self.check(keys)

    def clear(self, key: str) -> None:
        with self._lock:
            self._attempts.pop(key, None)
            self._blocked_until.pop(key, None)
