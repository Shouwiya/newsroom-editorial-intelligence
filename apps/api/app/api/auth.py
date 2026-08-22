from __future__ import annotations

import secrets
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Cookie, Depends, Query, Request, Response
from sqlalchemy import func, or_, select

from app.api.dependencies import DbSession, record_audit
from app.enums import Role
from app.errors import AppError, NotFoundError
from app.legal import (
    PRIVACY_NOTICE_VERSION,
    TERMS_OF_USE_VERSION,
    has_current_legal_acceptance,
)
from app.models import Organization, User
from app.pagination import decode_offset_cursor, encode_offset_cursor
from app.schemas import (
    LoginRequest,
    LoginResponse,
    PasswordChange,
    PasswordReset,
    TeamMemberPage,
    TeamMemberPublic,
    UserCreate,
    UserPublic,
    UserRoleUpdate,
)
from app.security import (
    ACCESS_COOKIE_NAME,
    CSRF_COOKIE_NAME,
    ORGANIZATION_ADMIN_ROLES,
    CurrentUser,
    account_access_is_current,
    create_access_token,
    decode_access_token,
    ensure_utc,
    hash_password,
    require_csrf,
    require_minimum_role,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["authentication"])
users_router = APIRouter(prefix="/users", tags=["users"])

_DUMMY_PASSWORD_HASH = (
    "pbkdf2_sha256$600000$AAAAAAAAAAAAAAAAAAAAAA==$AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="
)


def _ensure_active_administrator_remains(
    db: DbSession,
    *,
    target: User,
    requested_role: Role | None,
    requested_active: bool | None,
) -> None:
    """Serialize administrator removal and keep every organization recoverable."""
    remains_administrator = (
        requested_role if requested_role is not None else target.role
    ) in ORGANIZATION_ADMIN_ROLES and (
        requested_active if requested_active is not None else target.is_active
    )
    if target.role not in ORGANIZATION_ADMIN_ROLES or not target.is_active or remains_administrator:
        return
    db.scalar(
        select(Organization.id).where(Organization.id == target.organization_id).with_for_update()
    )
    active_administrators = int(
        db.scalar(
            select(func.count(User.id)).where(
                User.organization_id == target.organization_id,
                User.role.in_(ORGANIZATION_ADMIN_ROLES),
                User.is_active.is_(True),
            )
        )
        or 0
    )
    if active_administrators <= 1:
        raise AppError(
            "last_administrator_required",
            "Assign another active administrator before removing this account's "
            "administrator access.",
            status_code=409,
        )


@router.post("/login", response_model=LoginResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: DbSession,
) -> LoginResponse:
    client_host = request.client.host if request.client else "unknown"
    client_key, account_key = request.app.state.login_rate_limiter.keys(
        client_host,
        payload.email,
    )
    limiter_keys = (client_key, account_key)
    request.app.state.login_rate_limiter.check(limiter_keys)
    candidates = list(db.scalars(select(User).where(User.email == payload.email)).all())
    matching_users = [
        candidate
        for candidate in candidates
        if account_access_is_current(candidate)
        and verify_password(payload.password, candidate.password_hash)
    ]
    if not candidates:
        verify_password(payload.password, _DUMMY_PASSWORD_HASH)
    if len(matching_users) != 1:
        request.app.state.login_rate_limiter.record_failure(limiter_keys)
        raise AppError(
            "invalid_credentials",
            "The email or password is incorrect.",
            status_code=401,
        )
    user = matching_users[0]
    request.app.state.login_rate_limiter.clear(account_key)
    accepted_at = datetime.now(UTC)
    if not has_current_legal_acceptance(user):
        if not payload.privacy_policy_accepted:
            raise AppError(
                "privacy_acknowledgement_required",
                "Read and accept the current Privacy Notice and Terms of Use before signing in.",
                status_code=403,
            )
        user.privacy_policy_accepted_at = accepted_at
        user.privacy_policy_version = PRIVACY_NOTICE_VERSION
        user.terms_accepted_at = accepted_at
        user.terms_version = TERMS_OF_USE_VERSION
        record_audit(
            db,
            actor=user,
            correlation_id=request.state.correlation_id,
            action="legal.privacy_terms.accept",
            object_type="user",
            object_id=user.id,
            details={
                "privacy_notice_version": PRIVACY_NOTICE_VERSION,
                "terms_of_use_version": TERMS_OF_USE_VERSION,
                "surface": "login",
            },
        )
    settings = request.app.state.settings
    token = create_access_token(user, settings)
    csrf_token = secrets.token_urlsafe(32)
    max_age = settings.access_token_minutes * 60
    if user.access_expires_at is not None:
        max_age = min(
            max_age,
            max(1, int((ensure_utc(user.access_expires_at) - accepted_at).total_seconds())),
        )
    response.set_cookie(
        ACCESS_COOKIE_NAME,
        token,
        max_age=max_age,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )
    response.set_cookie(
        CSRF_COOKIE_NAME,
        csrf_token,
        max_age=max_age,
        httponly=False,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )
    user.last_login_at = accepted_at
    db.commit()
    db.refresh(user)
    return LoginResponse(
        user=UserPublic.model_validate(user),
        csrf_token=csrf_token,
        expires_in_seconds=max_age,
    )


@router.get("/me", response_model=UserPublic)
def me(user: CurrentUser) -> User:
    return user


@router.post("/change-password", dependencies=[Depends(require_csrf)])
def change_password(
    payload: PasswordChange,
    request: Request,
    response: Response,
    db: DbSession,
    user: CurrentUser,
) -> dict[str, str | bool]:
    if user.authentication_provider != "local":
        raise AppError(
            "password_change_not_available",
            "Password changes are managed by the configured identity provider.",
            status_code=409,
        )
    if not verify_password(payload.current_password, user.password_hash):
        raise AppError(
            "invalid_current_password",
            "The current password is incorrect.",
            status_code=400,
        )
    if verify_password(payload.new_password, user.password_hash):
        raise AppError(
            "password_reuse_not_allowed",
            "Choose a new password that differs from the current password.",
            status_code=409,
        )
    user.password_hash = hash_password(payload.new_password)
    user.session_version += 1
    record_audit(
        db,
        actor=user,
        correlation_id=request.state.correlation_id,
        action="auth.password_change",
        object_type="user",
        object_id=user.id,
        details={"sessions_revoked": True},
    )
    db.commit()
    response.delete_cookie(ACCESS_COOKIE_NAME, path="/")
    response.delete_cookie(CSRF_COOKIE_NAME, path="/")
    return {
        "status": "password_changed",
        "reauthentication_required": True,
    }


@router.post("/logout", dependencies=[Depends(require_csrf)])
def logout(
    request: Request,
    response: Response,
    db: DbSession,
    access_token: Annotated[str | None, Cookie(alias=ACCESS_COOKIE_NAME)] = None,
) -> dict[str, str | bool]:
    session_revoked = False
    if access_token:
        try:
            payload = decode_access_token(access_token, request.app.state.settings)
            user = db.scalar(
                select(User).where(
                    User.id == payload.get("sub"),
                    User.organization_id == payload.get("org"),
                    User.is_active.is_(True),
                )
            )
            if user is not None and user.session_version == payload.get("ver"):
                user.session_version += 1
                session_revoked = True
                record_audit(
                    db,
                    actor=user,
                    correlation_id=request.state.correlation_id,
                    action="auth.logout",
                    object_type="user",
                    object_id=user.id,
                    details={"sessions_revoked": True},
                )
                db.commit()
        except AppError:
            db.rollback()
    response.delete_cookie(ACCESS_COOKIE_NAME, path="/")
    response.delete_cookie(CSRF_COOKIE_NAME, path="/")
    return {"status": "signed_out", "sessions_revoked": session_revoked}


@users_router.get("", response_model=TeamMemberPage)
def list_users(
    db: DbSession,
    user: Annotated[User, Depends(require_minimum_role(Role.EXECUTIVE))],
    search: str | None = Query(default=None, max_length=200),
    role: Role | None = None,
    status: Literal["active", "inactive"] | None = None,
    cursor: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
) -> TeamMemberPage:
    offset = decode_offset_cursor(cursor) if cursor else 0
    statement = select(User).where(User.organization_id == user.organization_id)
    if user.role != Role.PLATFORM_ADMIN:
        statement = statement.where(User.role != Role.PLATFORM_ADMIN)
    if search and (normalized := " ".join(search.split())):
        pattern = f"%{normalized.lower()}%"
        statement = statement.where(
            or_(func.lower(User.name).like(pattern), func.lower(User.email).like(pattern))
        )
    if role is not None:
        if role == Role.PLATFORM_ADMIN and user.role != Role.PLATFORM_ADMIN:
            return TeamMemberPage(items=[], next_cursor=None, limit=limit, total=0)
        statement = statement.where(User.role == role)
    if status is not None:
        statement = statement.where(User.is_active.is_(status == "active"))
    total = int(db.scalar(select(func.count()).select_from(statement.subquery())) or 0)
    rows = list(
        db.scalars(
            statement.order_by(func.lower(User.name), User.id).offset(offset).limit(limit + 1)
        ).all()
    )
    has_more = len(rows) > limit
    page = rows[:limit]
    return TeamMemberPage(
        items=[TeamMemberPublic.model_validate(item) for item in page],
        next_cursor=encode_offset_cursor(offset + len(page)) if has_more else None,
        limit=limit,
        total=total,
    )


@users_router.post(
    "",
    response_model=UserPublic,
    status_code=201,
    dependencies=[Depends(require_csrf)],
)
def create_user(
    payload: UserCreate,
    request: Request,
    db: DbSession,
    administrator: Annotated[User, Depends(require_minimum_role(Role.ADMINISTRATOR))],
) -> User:
    if payload.role == Role.PLATFORM_ADMIN and administrator.role != Role.PLATFORM_ADMIN:
        raise AppError(
            "platform_role_forbidden",
            "Only a platform administrator can create a platform administrator account.",
            status_code=403,
        )
    existing = db.scalar(select(User).where(User.email == payload.email))
    if existing is not None:
        raise AppError(
            "duplicate_user",
            "This sign-in email is already in use.",
            status_code=409,
        )
    user = User(
        organization_id=administrator.organization_id,
        name=payload.name,
        email=payload.email,
        password_hash=hash_password(payload.password),
        role=payload.role,
    )
    db.add(user)
    db.flush()
    record_audit(
        db,
        actor=administrator,
        correlation_id=request.state.correlation_id,
        action="user.create",
        object_type="user",
        object_id=user.id,
        details={"role": user.role.value},
    )
    db.commit()
    db.refresh(user)
    return user


@users_router.patch(
    "/{user_id}",
    response_model=UserPublic,
    dependencies=[Depends(require_csrf)],
)
def update_user(
    user_id: str,
    payload: UserRoleUpdate,
    request: Request,
    db: DbSession,
    administrator: Annotated[User, Depends(require_minimum_role(Role.ADMINISTRATOR))],
) -> User:
    target = db.scalar(
        select(User).where(
            User.id == user_id,
            User.organization_id == administrator.organization_id,
        )
    )
    if target is None:
        raise NotFoundError("User", user_id)
    if administrator.role != Role.PLATFORM_ADMIN and (
        target.role == Role.PLATFORM_ADMIN or payload.role == Role.PLATFORM_ADMIN
    ):
        raise AppError(
            "platform_role_forbidden",
            "Only a platform administrator can manage platform administrator accounts.",
            status_code=403,
        )
    if target.id == administrator.id and payload.is_active is False:
        raise AppError(
            "cannot_disable_self",
            "Administrators cannot disable their own account.",
            status_code=409,
        )
    if target.id == administrator.id and payload.role is not None:
        raise AppError(
            "cannot_change_own_role",
            "Administrators cannot change their own role.",
            status_code=409,
        )
    requested_changes = payload.model_dump(exclude_none=True)
    if not requested_changes:
        raise AppError(
            "no_changes_requested",
            "Provide a role or account status to update.",
            status_code=409,
        )
    _ensure_active_administrator_remains(
        db,
        target=target,
        requested_role=payload.role,
        requested_active=payload.is_active,
    )
    old_role = target.role
    old_active = target.is_active
    session_invalidated = False
    if payload.role is not None:
        session_invalidated = session_invalidated or target.role != payload.role
        target.role = payload.role
    if payload.is_active is not None:
        session_invalidated = session_invalidated or target.is_active != payload.is_active
        target.is_active = payload.is_active
    if session_invalidated:
        target.session_version += 1
    changes: dict[str, object] = {}
    if old_role != target.role:
        changes["role"] = {"old": old_role.value, "new": target.role.value}
    if old_active != target.is_active:
        changes["status"] = {
            "old": "active" if old_active else "inactive",
            "new": "active" if target.is_active else "inactive",
        }
    action = (
        "user.role_change"
        if "role" in changes
        else "user.reactivate"
        if target.is_active
        else "user.deactivate"
    )
    record_audit(
        db,
        actor=administrator,
        correlation_id=request.state.correlation_id,
        action=action,
        object_type="user",
        object_id=target.id,
        details={
            "changes": changes,
            "sessions_revoked": session_invalidated,
        },
    )
    db.commit()
    db.refresh(target)
    return target


@users_router.post(
    "/{user_id}/reset-password",
    dependencies=[Depends(require_csrf)],
)
def reset_user_password(
    user_id: str,
    payload: PasswordReset,
    request: Request,
    db: DbSession,
    administrator: Annotated[User, Depends(require_minimum_role(Role.ADMINISTRATOR))],
) -> dict[str, str | bool]:
    target = db.scalar(
        select(User).where(
            User.id == user_id,
            User.organization_id == administrator.organization_id,
        )
    )
    if target is None:
        raise NotFoundError("User", user_id)
    if target.role == Role.PLATFORM_ADMIN and administrator.role != Role.PLATFORM_ADMIN:
        raise AppError(
            "platform_role_forbidden",
            "Only a platform administrator can reset a platform administrator account.",
            status_code=403,
        )
    if target.id == administrator.id:
        raise AppError(
            "use_change_password",
            "Use the current-password flow to change your own password.",
            status_code=409,
        )
    if target.authentication_provider != "local":
        raise AppError(
            "password_reset_not_available",
            "This account's password is managed by its identity provider.",
            status_code=409,
        )
    if verify_password(payload.new_password, target.password_hash):
        raise AppError(
            "password_reuse_not_allowed",
            "Choose a password that differs from the current password.",
            status_code=409,
        )
    target.password_hash = hash_password(payload.new_password)
    target.session_version += 1
    record_audit(
        db,
        actor=administrator,
        correlation_id=request.state.correlation_id,
        action="user.password_reset",
        object_type="user",
        object_id=target.id,
        details={"sessions_revoked": True},
    )
    db.commit()
    return {
        "status": "password_reset",
        "sessions_revoked": True,
    }
