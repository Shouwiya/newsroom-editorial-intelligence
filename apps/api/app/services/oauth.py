from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.errors import AppError, CredentialRequiredError
from app.metrics import ensure_utc
from app.models import OAuthCredential
from app.services.retention import purge_authorized_youtube_data

YOUTUBE_OAUTH_PROVIDER = "youtube_owned_analytics"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_REVOKE_URL = "https://oauth2.googleapis.com/revoke"
HTTP_TIMEOUT = httpx.Timeout(10.0, connect=5.0)


@dataclass(frozen=True, slots=True)
class TokenGrant:
    access_token: str
    refresh_token: str | None
    token_type: str
    scopes: list[str]
    expires_in: int


def _require_oauth_settings(settings: Settings) -> tuple[str, str, str]:
    missing = [
        name
        for name, value in {
            "YOUTUBE_OAUTH_CLIENT_ID": settings.google_client_id,
            "YOUTUBE_OAUTH_CLIENT_SECRET": settings.google_client_secret,
            "TOKEN_ENCRYPTION_KEY": settings.oauth_token_encryption_key,
        }.items()
        if not value
    ]
    if missing:
        raise CredentialRequiredError("workspace authorized YouTube Analytics", missing)
    assert settings.google_client_id is not None
    assert settings.google_client_secret is not None
    assert settings.oauth_token_encryption_key is not None
    return (
        settings.google_client_id,
        settings.google_client_secret,
        settings.oauth_token_encryption_key,
    )


def _cipher(settings: Settings) -> Fernet:
    encryption_key = settings.oauth_token_encryption_key
    if not encryption_key:
        raise CredentialRequiredError(
            "workspace authorized YouTube Analytics",
            ["TOKEN_ENCRYPTION_KEY"],
        )
    try:
        return Fernet(encryption_key.encode("ascii"))
    except (UnicodeEncodeError, ValueError) as exc:
        raise AppError(
            "oauth_encryption_unavailable",
            "The OAuth credential encryption key is invalid.",
            status_code=500,
        ) from exc


def _post_form(url: str, data: dict[str, str]) -> httpx.Response:
    try:
        with httpx.Client(
            timeout=HTTP_TIMEOUT,
            follow_redirects=False,
            headers={"Accept": "application/json"},
        ) as client:
            return client.post(url, data=data)
    except httpx.HTTPError as exc:
        raise AppError(
            "oauth_provider_unavailable",
            "Google OAuth could not be reached. Try again later.",
            status_code=502,
        ) from exc


def _safe_provider_error(response: httpx.Response) -> str | None:
    try:
        payload: Any = response.json()
    except ValueError:
        return None
    if not isinstance(payload, dict):
        return None
    value = payload.get("error")
    if not isinstance(value, str):
        return None
    return value[:120]


def _parse_scopes(value: object, fallback: list[str]) -> list[str]:
    if isinstance(value, str):
        return [scope for scope in value.split() if scope]
    if isinstance(value, list):
        return [str(scope) for scope in value if str(scope)]
    return list(fallback)


def _parse_token_response(
    response: httpx.Response,
    *,
    operation: str,
    fallback_scopes: list[str],
) -> TokenGrant:
    if not 200 <= response.status_code < 300:
        provider_error = _safe_provider_error(response)
        if operation == "refresh" and provider_error in {"invalid_grant", "invalid_token"}:
            raise AppError(
                "oauth_reauthorization_required",
                "The YouTube authorization is no longer valid. Reconnect the account.",
                status_code=409,
                details={"provider_error": provider_error},
            )
        raise AppError(
            f"oauth_{operation}_failed",
            f"Google OAuth rejected the {operation} request.",
            status_code=400 if response.status_code == 400 else 502,
            details={
                "provider_error": provider_error,
                "provider_status": response.status_code,
            },
        )
    try:
        payload: Any = response.json()
    except ValueError as exc:
        raise AppError(
            f"oauth_{operation}_failed",
            "Google OAuth returned an invalid token response.",
            status_code=502,
        ) from exc
    if not isinstance(payload, dict):
        raise AppError(
            f"oauth_{operation}_failed",
            "Google OAuth returned an invalid token response.",
            status_code=502,
        )
    access_token = payload.get("access_token")
    if not isinstance(access_token, str) or not access_token:
        raise AppError(
            f"oauth_{operation}_failed",
            "Google OAuth did not return an access token.",
            status_code=502,
        )
    refresh_value = payload.get("refresh_token")
    refresh_token = refresh_value if isinstance(refresh_value, str) and refresh_value else None
    token_type_value = payload.get("token_type")
    token_type = (
        token_type_value if isinstance(token_type_value, str) and token_type_value else "Bearer"
    )
    expires_value = payload.get("expires_in", 3600)
    try:
        expires_in = int(expires_value)
    except (TypeError, ValueError) as exc:
        raise AppError(
            f"oauth_{operation}_failed",
            "Google OAuth returned an invalid token expiry.",
            status_code=502,
        ) from exc
    if expires_in <= 0:
        raise AppError(
            f"oauth_{operation}_failed",
            "Google OAuth returned an invalid token expiry.",
            status_code=502,
        )
    return TokenGrant(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type=token_type,
        scopes=_parse_scopes(payload.get("scope"), fallback_scopes),
        expires_in=expires_in,
    )


def exchange_authorization_code(settings: Settings, code: str) -> TokenGrant:
    client_id, client_secret, _ = _require_oauth_settings(settings)
    response = _post_form(
        GOOGLE_TOKEN_URL,
        {
            "code": code,
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": settings.google_redirect_uri,
            "grant_type": "authorization_code",
        },
    )
    return _parse_token_response(
        response,
        operation="exchange",
        fallback_scopes=settings.youtube_oauth_scopes,
    )


def _encrypt_payload(settings: Settings, payload: dict[str, object]) -> str:
    serialized = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return _cipher(settings).encrypt(serialized).decode("ascii")


def _decrypt_payload(settings: Settings, encrypted_payload: str) -> dict[str, object]:
    try:
        decrypted = _cipher(settings).decrypt(encrypted_payload.encode("ascii"))
        payload: Any = json.loads(decrypted)
    except (InvalidToken, UnicodeEncodeError, UnicodeDecodeError, ValueError) as exc:
        raise AppError(
            "oauth_credential_unreadable",
            "The stored YouTube authorization cannot be decrypted. Reconnect the account.",
            status_code=500,
        ) from exc
    if not isinstance(payload, dict):
        raise AppError(
            "oauth_credential_unreadable",
            "The stored YouTube authorization cannot be decrypted. Reconnect the account.",
            status_code=500,
        )
    return dict(payload)


def _credential_query(
    organization_id: str,
) -> Select[tuple[OAuthCredential]]:
    return select(OAuthCredential).where(
        OAuthCredential.organization_id == organization_id,
        OAuthCredential.provider == YOUTUBE_OAUTH_PROVIDER,
    )


def find_youtube_credential(session: Session, organization_id: str) -> OAuthCredential | None:
    return session.scalar(_credential_query(organization_id))


def store_authorization_grant(
    session: Session,
    settings: Settings,
    *,
    organization_id: str,
    grant: TokenGrant,
    now: datetime | None = None,
    record_authorization: bool = True,
) -> OAuthCredential:
    observed_at = now or datetime.now(UTC)
    credential = session.scalar(_credential_query(organization_id).with_for_update())
    existing_refresh_token: str | None = None
    if credential is not None and grant.refresh_token is None:
        existing = _decrypt_payload(settings, credential.encrypted_token_payload)
        refresh_value = existing.get("refresh_token")
        if isinstance(refresh_value, str) and refresh_value:
            existing_refresh_token = refresh_value
    refresh_token = grant.refresh_token or existing_refresh_token
    encrypted_payload = _encrypt_payload(
        settings,
        {
            "version": 1,
            "access_token": grant.access_token,
            "refresh_token": refresh_token,
            "token_type": grant.token_type,
            "issued_at": observed_at.isoformat(),
        },
    )
    if credential is None:
        credential = OAuthCredential(
            organization_id=organization_id,
            provider=YOUTUBE_OAUTH_PROVIDER,
            encrypted_token_payload=encrypted_payload,
            scopes=grant.scopes,
            expires_at=observed_at + timedelta(seconds=grant.expires_in),
            last_refreshed_at=observed_at,
            authorized_at=observed_at,
        )
        session.add(credential)
    else:
        credential.encrypted_token_payload = encrypted_payload
        credential.scopes = grant.scopes or credential.scopes
        credential.expires_at = observed_at + timedelta(seconds=grant.expires_in)
        credential.last_refreshed_at = observed_at
        if record_authorization:
            credential.authorized_at = observed_at
    session.flush()
    return credential


def _access_and_refresh_tokens(
    settings: Settings, credential: OAuthCredential
) -> tuple[str, str | None]:
    payload = _decrypt_payload(settings, credential.encrypted_token_payload)
    access_value = payload.get("access_token")
    if not isinstance(access_value, str) or not access_value:
        raise AppError(
            "oauth_credential_unreadable",
            "The stored YouTube authorization has no usable access token.",
            status_code=500,
        )
    refresh_value = payload.get("refresh_token")
    refresh_token = refresh_value if isinstance(refresh_value, str) and refresh_value else None
    return access_value, refresh_token


def get_valid_youtube_access_token(
    session: Session,
    settings: Settings,
    *,
    organization_id: str,
    minimum_validity_seconds: int = 60,
    now: datetime | None = None,
) -> str:
    _require_oauth_settings(settings)
    observed_at = now or datetime.now(UTC)
    credential = session.scalar(_credential_query(organization_id).with_for_update())
    if credential is None:
        raise AppError(
            "owned_analytics_not_connected",
            "No YouTube authorization is stored for this organization.",
            status_code=409,
        )
    missing_scopes = sorted(set(settings.youtube_oauth_scopes) - set(credential.scopes))
    if missing_scopes:
        raise AppError(
            "oauth_scope_incomplete",
            "The stored YouTube authorization is missing required scopes. Reconnect the account.",
            status_code=409,
            details={"missing_scopes": missing_scopes},
        )
    review_due_at = ensure_utc(credential.authorized_at) + timedelta(
        days=settings.oauth_authorization_recheck_days
    )
    if review_due_at <= observed_at:
        raise AppError(
            "oauth_authorization_review_required",
            "The organization must reconnect YouTube because its authorization "
            "review interval has elapsed.",
            status_code=409,
            details={"authorization_review_due_at": review_due_at.isoformat()},
        )
    access_token, refresh_token = _access_and_refresh_tokens(settings, credential)
    if credential.expires_at is not None and ensure_utc(
        credential.expires_at
    ) > observed_at + timedelta(seconds=minimum_validity_seconds):
        return access_token
    if refresh_token is None:
        raise AppError(
            "oauth_reauthorization_required",
            "The YouTube access token expired and no refresh token is available.",
            status_code=409,
        )
    client_id, client_secret, _ = _require_oauth_settings(settings)
    response = _post_form(
        GOOGLE_TOKEN_URL,
        {
            "client_id": client_id,
            "client_secret": client_secret,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        },
    )
    try:
        grant = _parse_token_response(
            response,
            operation="refresh",
            fallback_scopes=credential.scopes,
        )
    except AppError as exc:
        if exc.code == "oauth_reauthorization_required":
            purge_authorized_youtube_data(
                session,
                settings,
                organization_id=organization_id,
                authorization_started_at=credential.authorized_at,
                redact_ambiguous_reports=True,
                now=observed_at,
            )
            session.commit()
        raise
    if grant.refresh_token is None:
        grant = TokenGrant(
            access_token=grant.access_token,
            refresh_token=refresh_token,
            token_type=grant.token_type,
            scopes=grant.scopes,
            expires_in=grant.expires_in,
        )
    store_authorization_grant(
        session,
        settings,
        organization_id=organization_id,
        grant=grant,
        now=observed_at,
        record_authorization=False,
    )
    return grant.access_token


def youtube_authorization_status(
    session: Session,
    settings: Settings,
    *,
    organization_id: str,
    now: datetime | None = None,
) -> dict[str, object]:
    credential = find_youtube_credential(session, organization_id)
    base: dict[str, object] = {
        "provider": YOUTUBE_OAUTH_PROVIDER,
        "configured": settings.youtube_oauth_configured,
        "connected": credential is not None,
        "usable": False,
        "data_scope": "authorized_first_party_only",
        "separate_from_public_metrics": True,
        "credential_lifecycle_status": (
            "ready" if settings.youtube_oauth_configured else "credentials_required"
        ),
        "analytics_collection_status": "manual_trigger_available",
    }
    if credential is None:
        base["status"] = (
            "disconnected" if settings.youtube_oauth_configured else "runtime_credentials_required"
        )
        base["scopes"] = []
        return base
    base.update(
        {
            "scopes": list(credential.scopes),
            "expires_at": (
                ensure_utc(credential.expires_at).isoformat() if credential.expires_at else None
            ),
            "last_refreshed_at": (
                ensure_utc(credential.last_refreshed_at).isoformat()
                if credential.last_refreshed_at
                else None
            ),
        }
    )
    if not settings.youtube_oauth_configured:
        base["status"] = "runtime_credentials_required"
        return base
    try:
        _, refresh_token = _access_and_refresh_tokens(settings, credential)
    except AppError:
        base["status"] = "credential_unreadable"
        base["requires_reauthorization"] = True
        return base
    observed_at = now or datetime.now(UTC)
    expired = credential.expires_at is None or ensure_utc(credential.expires_at) <= observed_at
    missing_scopes = sorted(set(settings.youtube_oauth_scopes) - set(credential.scopes))
    review_due_at = ensure_utc(credential.authorized_at) + timedelta(
        days=settings.oauth_authorization_recheck_days
    )
    authorization_review_due = review_due_at <= observed_at
    requires_reauthorization = (
        (expired and refresh_token is None) or bool(missing_scopes) or authorization_review_due
    )
    if missing_scopes:
        connection_status = "scope_incomplete"
    elif authorization_review_due:
        connection_status = "authorization_review_required"
    elif requires_reauthorization:
        connection_status = "reauthorization_required"
    elif expired:
        connection_status = "access_refresh_due"
    else:
        connection_status = "connected"
    base.update(
        {
            "status": connection_status,
            "usable": not requires_reauthorization,
            "refresh_available": refresh_token is not None,
            "requires_reauthorization": requires_reauthorization,
            "missing_scopes": missing_scopes,
            "authorization_review_due": authorization_review_due,
            "authorization_review_due_at": review_due_at.isoformat(),
        }
    )
    return base


def revoke_youtube_credential(settings: Settings, credential: OAuthCredential) -> None:
    access_token, refresh_token = _access_and_refresh_tokens(settings, credential)
    response = _post_form(
        GOOGLE_REVOKE_URL,
        {"token": refresh_token or access_token},
    )
    provider_error = _safe_provider_error(response)
    if response.status_code == 400 and provider_error in {
        "invalid_grant",
        "invalid_token",
    }:
        return
    if not 200 <= response.status_code < 300:
        raise AppError(
            "oauth_revoke_failed",
            "Google OAuth could not revoke the YouTube authorization. Try again later.",
            status_code=502,
            details={
                "provider_error": provider_error,
                "provider_status": response.status_code,
            },
        )
