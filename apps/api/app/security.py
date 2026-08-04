from __future__ import annotations

import base64
import hashlib
import hmac
import os
import time
from collections import defaultdict, deque
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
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
from app.models import User

ACCESS_COOKIE_NAME = "gnn_access_token"
CSRF_COOKIE_NAME = "gnn_csrf_token"
JWT_ALGORITHM = "HS256"
PBKDF2_ITERATIONS = 600_000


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
    payload = {
        "sub": user.id,
        "org": user.organization_id,
        "role": user.role.value,
        "ver": user.session_version,
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_minutes),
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
    def __init__(self, limit: int = 8, window_seconds: int = 300) -> None:
        self.limit = limit
        self.window_seconds = window_seconds
        self._attempts: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> None:
        now = time.monotonic()
        attempts = self._attempts[key]
        while attempts and attempts[0] < now - self.window_seconds:
            attempts.popleft()
        if len(attempts) >= self.limit:
            raise AppError(
                "rate_limited",
                "Too many sign-in attempts. Try again later.",
                status_code=429,
            )
        attempts.append(now)

    def clear(self, key: str) -> None:
        self._attempts.pop(key, None)
