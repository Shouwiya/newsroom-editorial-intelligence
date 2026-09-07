from __future__ import annotations

import hmac
import re
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any
from urllib.parse import urlencode
from uuid import uuid4

import jwt
from fastapi import APIRouter, Cookie, Depends, Query, Request, Response
from sqlalchemy import func, select

from app.api.dependencies import (
    DbSession,
    RequestSettings,
    record_audit,
    require_approved_youtube_derivation,
)
from app.enums import Role
from app.errors import AppError, CredentialRequiredError, NotFoundError
from app.models import (
    AppSetting,
    Channel,
    DerivedVideoMetric,
    ModelVersion,
    Organization,
    Report,
    ServiceHeartbeat,
    User,
    Video,
)
from app.schemas import ModelTrainRequest, SettingsUpdate
from app.security import (
    ORGANIZATION_ADMIN_ROLES,
    CurrentUser,
    require_any_role,
    require_csrf,
    require_minimum_role,
)
from app.services.oauth import (
    exchange_authorization_code,
    find_youtube_credential,
    revoke_youtube_credential,
    store_authorization_grant,
    youtube_authorization_status,
)
from app.services.quota import QuotaService
from app.services.retention import purge_authorized_youtube_data, resolve_retention_policy
from app.services.scheduler import (
    AUTOMATIC_REFRESH_INTERVAL_MINUTES,
    AUTOMATIC_REFRESH_TIMEZONE,
)
from app.services.system import (
    collection_status,
    compliance_status,
    database_ready,
    redis_ready,
    system_status,
)

router = APIRouter(tags=["system"])
system_router = APIRouter(prefix="/system", tags=["system"])
settings_router = APIRouter(prefix="/settings", tags=["settings"])
models_router = APIRouter(
    prefix="/models",
    tags=["model registry"],
    dependencies=[Depends(require_approved_youtube_derivation)],
)
oauth_router = APIRouter(prefix="/oauth/youtube", tags=["owned YouTube analytics"])


@router.get("/health")
def health() -> dict[str, str]:
    """Process liveness only; probes must not mutate state or require dependencies."""
    return {
        "status": "alive",
        "service": "newsroom-editorial-intelligence-api",
        "observed_at": datetime.now(UTC).isoformat(),
    }


@router.get("/ready")
def ready(response: Response, db: DbSession, settings: RequestSettings) -> dict[str, Any]:
    database_state = database_ready(db)
    queue_state = None if settings.database_worker_mode else redis_ready(settings.redis_url)
    now = datetime.now(UTC)
    worker = db.get(ServiceHeartbeat, "worker")
    database_worker_ready = bool(
        worker is not None
        and worker.status == "healthy"
        and worker.details.get("mode") == "database-local-worker"
        and now - worker.observed_at.replace(tzinfo=worker.observed_at.tzinfo or UTC)
        <= timedelta(seconds=180)
    )
    ready_state = database_state and (
        database_worker_ready
        if settings.database_worker_mode
        else (queue_state is not False or database_worker_ready)
    )
    if not ready_state:
        response.status_code = 503
    return {
        "status": "ready" if ready_state else "not_ready",
        "checks": {
            "database": "ready" if database_state else "unavailable",
            "redis": (
                "not_used"
                if settings.database_worker_mode
                else "ready"
                if queue_state is True
                else "not_configured"
                if queue_state is None
                else "unavailable"
            ),
            **(
                {"database_worker": "ready" if database_worker_ready else "unavailable"}
                if settings.database_worker_mode or queue_state is False
                else {}
            ),
        },
        "note": (
            "The durable database worker is active; Redis is not used by this "
            "explicit process topology."
            if settings.database_worker_mode and database_worker_ready
            else "The durable database worker is active while Redis is unavailable."
            if queue_state is False and database_worker_ready
            else "Redis may be intentionally disabled only for zero-service development; "
            "worker heartbeats are reported by /api/system/status."
        ),
    }


@system_router.get("/status")
def get_system_status(
    db: DbSession,
    settings: RequestSettings,
    administrator: Annotated[User, Depends(require_minimum_role(Role.ADMINISTRATOR))],
) -> dict[str, Any]:
    result = system_status(
        db,
        settings,
        organization_id=administrator.organization_id,
    )
    if administrator.role != Role.PLATFORM_ADMIN:
        result.pop("quota", None)
    result["collection"] = collection_status(
        db,
        settings,
        actor=administrator,
        include_admin_details=True,
    )
    return result


@system_router.get("/collection-status")
def get_collection_status(
    db: DbSession,
    settings: RequestSettings,
    user: CurrentUser,
) -> dict[str, Any]:
    return collection_status(
        db,
        settings,
        actor=user,
        include_admin_details=user.role in ORGANIZATION_ADMIN_ROLES,
    )


@system_router.get("/quota")
def get_quota(
    db: DbSession,
    settings: RequestSettings,
    platform_administrator: Annotated[
        User,
        Depends(require_any_role(Role.PLATFORM_ADMIN)),
    ],
) -> dict[str, Any]:
    del platform_administrator
    status = QuotaService(db, settings).status()
    return {
        "date": status.usage_date.isoformat(),
        "used": status.used_units,
        "limit": status.daily_budget,
        "remaining": status.remaining_units,
        "usable_remaining": status.usable_remaining_units,
        "reserve_percent": round(status.reserve_ratio * 100, 2),
        "percent_used": round(status.usage_ratio * 100, 2),
        "status": status.level,
        "degraded": status.degraded,
        "projected_exhaustion_at": (
            status.projected_exhaustion_at.isoformat()
            if status.projected_exhaustion_at is not None
            else None
        ),
        "reset_at": status.reset_at.isoformat(),
        "warning_thresholds": [
            round(threshold * 100, 2) for threshold in status.warning_thresholds
        ],
        "emergency_stop_percent": round(
            status.emergency_stop_ratio * 100,
            2,
        ),
        "protection_active": status.protection_active,
        "circuit_breaker": [
            {
                "key": breaker.key,
                "active": breaker.active,
                "state": breaker.state,
                "reason": breaker.reason,
                "retry_at": (
                    breaker.retry_at.isoformat() if breaker.retry_at is not None else None
                ),
                "consecutive_failures": breaker.consecutive_failures,
            }
            for breaker in status.circuit_breakers
        ],
        "deferred_jobs": status.deferred_jobs,
        "search_calls_remaining": status.search_calls_remaining,
        "hourly_usage": [
            {
                "hour_start": row.hour_start.isoformat(),
                "endpoint": row.endpoint,
                "requests": row.requests,
                "units": row.units,
            }
            for row in status.hourly_usage
        ],
        "endpoint_usage": [
            {
                "endpoint": endpoint,
                "units": values["units"],
                "requests": values["request_count"],
            }
            for endpoint, values in status.per_endpoint.items()
        ],
    }


@system_router.get("/costs")
def get_costs(
    db: DbSession,
    settings: RequestSettings,
    platform_administrator: Annotated[
        User,
        Depends(require_any_role(Role.PLATFORM_ADMIN)),
    ],
) -> dict[str, Any]:
    quota = QuotaService(db, settings).status()
    report_count = int(
        db.scalar(
            select(func.count(Report.id)).where(
                Report.organization_id == platform_administrator.organization_id
            )
        )
        or 0
    )
    return {
        "currency": "USD",
        "period": datetime.now(UTC).strftime("%Y-%m"),
        "estimated_monthly_total": None,
        "monthly_budget": settings.monthly_operating_budget_usd,
        "generated_at": datetime.now(UTC).isoformat(),
        "items": [
            {
                "category": "YouTube API quota",
                "current_usage": quota.used_units,
                "unit": "quota units",
                "estimated_cost": None,
                "budget": quota.daily_budget,
                "status": "quota_only_not_monetary",
            },
            {
                "category": "Hosted language model",
                "current_usage": 0,
                "unit": "tokens",
                "estimated_cost": None,
                "budget": settings.monthly_model_budget_usd,
                "status": "disabled",
            },
            {
                "category": "Report generation",
                "current_usage": report_count,
                "unit": "reports",
                "estimated_cost": None,
                "budget": None,
                "status": "usage_tracked_cost_unknown",
            },
            {
                "category": "Worker CPU",
                "current_usage": None,
                "unit": "cpu seconds",
                "estimated_cost": None,
                "budget": None,
                "status": "not_instrumented",
            },
        ],
        "limitation": ("No monetary total is inferred where provider billing data is unavailable."),
    }


@system_router.get("/compliance")
def get_compliance(
    db: DbSession,
    settings: RequestSettings,
    administrator: Annotated[User, Depends(require_minimum_role(Role.ADMINISTRATOR))],
) -> dict[str, Any]:
    result = compliance_status(settings)
    stored = db.scalars(
        select(AppSetting).where(
            AppSetting.organization_id == administrator.organization_id,
            AppSetting.key.in_(
                [
                    "compliance_review_reference",
                    "compliance_review_recorded_at",
                    "policy_amendment_accepted_at",
                    "policy_amendment_accepted_by",
                ]
            ),
        )
    ).all()
    values = {item.key: item.value for item in stored}
    result["organization_review"] = {
        "reference": values.get("compliance_review_reference"),
        "recorded_at": values.get("compliance_review_recorded_at"),
        "accepted_at": values.get("policy_amendment_accepted_at"),
        "accepted_by": values.get("policy_amendment_accepted_by"),
    }
    result["organization_gate_satisfied"] = bool(
        settings.live_youtube_derivation_permitted and values.get("policy_amendment_accepted_at")
    )
    return result


@settings_router.get("")
def get_app_settings(
    db: DbSession,
    settings: RequestSettings,
    user: CurrentUser,
) -> dict[str, Any]:
    organization = db.get(Organization, user.organization_id)
    branding = organization.branding if organization else {}
    stored_default_appearance = branding.get("default_appearance")
    stored_accent = branding.get("accent_color")
    stored_logo = branding.get("logo_data_url")
    stored = db.scalars(
        select(AppSetting).where(
            AppSetting.organization_id == user.organization_id,
            AppSetting.is_sensitive.is_(False),
        )
    ).all()
    values = {item.key: item.value for item in stored}
    retention_policy = resolve_retention_policy(values, settings)
    organization_acceptance_at = values.get("policy_amendment_accepted_at")
    organization_acceptance_recorded = bool(organization_acceptance_at)
    oauth_connection = youtube_authorization_status(
        db,
        settings,
        organization_id=user.organization_id,
    )
    return {
        "organization_name": organization.name if organization else None,
        "timezone": organization.timezone if organization else settings.timezone,
        "reporting_time": values.get(
            "reporting_time",
            (
                f"{values.get('daily_report_hour', settings.daily_report_hour):02d}:"
                f"{values.get('daily_report_minute', settings.daily_report_minute):02d}"
            ),
        ),
        "report_frequency": values.get("report_frequency", "daily"),
        "alert_sensitivity": values.get("alert_sensitivity", "standard"),
        "automatic_channel_refresh_enabled": values.get(
            "automatic_channel_refresh_enabled",
            True,
        )
        is not False,
        "automatic_channel_refresh_interval_minutes": (AUTOMATIC_REFRESH_INTERVAL_MINUTES),
        "automatic_channel_refresh_timezone": AUTOMATIC_REFRESH_TIMEZONE,
        "owned_channel_connected": oauth_connection["usable"],
        "ml_provider": values.get("ml_provider", "deterministic_local"),
        "email_configured": settings.smtp_configured,
        "branding_name": (branding.get("name") if organization else "Newsroom workspace"),
        "default_appearance": (
            stored_default_appearance if stored_default_appearance in {"light", "dark"} else "dark"
        ),
        "branding_accent": (
            stored_accent
            if isinstance(stored_accent, str) and re.fullmatch(r"#[0-9A-Fa-f]{6}", stored_accent)
            else None
        ),
        "branding_logo_data_url": (
            stored_logo
            if isinstance(stored_logo, str)
            and stored_logo.lower().startswith(
                ("data:image/png;base64,", "data:image/jpeg;base64,", "data:image/webp;base64,")
            )
            else None
        ),
        "user_role": user.role.value,
        "credential_status": {
            "youtube_api_key": bool(settings.youtube_api_key),
            "youtube_oauth": settings.youtube_oauth_configured,
            "youtube_oauth_connected": oauth_connection["connected"],
            "smtp": settings.smtp_configured,
        },
        "compliance": {
            "accepted": organization_acceptance_recorded,
            "accepted_at": organization_acceptance_at,
            "accepted_by": values.get("policy_amendment_accepted_by"),
            "review_reference": values.get("compliance_review_reference"),
            "review_recorded_at": values.get("compliance_review_recorded_at"),
            "runtime_policy_authorized": settings.live_youtube_derivation_permitted,
            "advanced_derived_metrics_enabled": (
                settings.live_youtube_derivation_permitted and organization_acceptance_recorded
            ),
            "retention_days": retention_policy.public_statistics_days,
            "public_statistics_retention_days": (retention_policy.public_statistics_days),
            "owned_statistics_retention_days": retention_policy.owned_statistics_days,
            "metadata_retention_days": retention_policy.metadata_days,
            "metadata_refresh_days": settings.metadata_refresh_days,
            "checklist": [
                {
                    "label": "Official YouTube API only",
                    "complete": True,
                    "detail": "No browser scraping collector exists.",
                },
                {
                    "label": "Derived API Data policy review",
                    "complete": (
                        settings.live_youtube_derivation_permitted
                        and organization_acceptance_recorded
                    ),
                    "detail": ("Required before calculations over any live YouTube API Data."),
                },
            ],
        },
    }


@settings_router.patch("", dependencies=[Depends(require_csrf)])
def update_settings(
    payload: SettingsUpdate,
    request: Request,
    db: DbSession,
    administrator: Annotated[User, Depends(require_minimum_role(Role.ADMINISTRATOR))],
) -> dict[str, Any]:
    changes = payload.model_dump(exclude_none=True)
    response_fields = set(changes)
    response_fields.discard("remove_branding_logo")
    if payload.remove_branding_logo:
        response_fields.add("branding_logo_data_url")
    nested_compliance = changes.pop("compliance", {})
    accepted: bool | None = None
    if isinstance(nested_compliance, dict):
        accepted_value = nested_compliance.pop("accepted", None)
        if isinstance(accepted_value, bool):
            accepted = accepted_value
        changes.update({key: value for key, value in nested_compliance.items()})
    organization = db.get(Organization, administrator.organization_id)
    if organization is None:
        raise NotFoundError("Organization", administrator.organization_id)
    if "timezone" in changes:
        organization.timezone = str(changes.pop("timezone"))
    if "organization_name" in changes:
        organization.name = str(changes.pop("organization_name"))
    if "branding_name" in changes:
        branding = dict(organization.branding)
        branding["name"] = str(changes.pop("branding_name"))
        organization.branding = branding
    if "default_appearance" in changes:
        branding = dict(organization.branding)
        branding["default_appearance"] = str(changes.pop("default_appearance"))
        organization.branding = branding
    if "branding_accent" in changes:
        branding = dict(organization.branding)
        branding["accent_color"] = str(changes.pop("branding_accent"))
        organization.branding = branding
    if "branding_logo_data_url" in changes:
        branding = dict(organization.branding)
        branding["logo_data_url"] = str(changes.pop("branding_logo_data_url"))
        organization.branding = branding
    remove_branding_logo = changes.pop("remove_branding_logo", False)
    if remove_branding_logo:
        branding = dict(organization.branding)
        branding.pop("logo_data_url", None)
        organization.branding = branding
    if "reporting_time" in changes:
        hour, minute = str(changes.pop("reporting_time")).split(":", 1)
        changes["daily_report_hour"] = int(hour)
        changes["daily_report_minute"] = int(minute)
    existing_review = db.scalar(
        select(AppSetting).where(
            AppSetting.organization_id == administrator.organization_id,
            AppSetting.key == "compliance_review_reference",
        )
    )
    review_reference = changes.get("compliance_review_reference")
    if review_reference is None and existing_review is not None:
        review_reference = existing_review.value
    if "compliance_review_reference" in changes and review_reference:
        changes["compliance_review_recorded_at"] = datetime.now(UTC).isoformat()
        changes["compliance_review_recorded_by"] = administrator.id
    if accepted is True:
        if not isinstance(review_reference, str) or not review_reference.strip():
            raise AppError(
                "compliance_review_reference_required",
                "Record the reviewed policy reference before accepting the amendment.",
                status_code=409,
            )
        changes["policy_amendment_accepted_at"] = datetime.now(UTC).isoformat()
        changes["policy_amendment_accepted_by"] = administrator.id
    elif accepted is False:
        changes["policy_amendment_accepted_at"] = None
        changes["policy_amendment_accepted_by"] = None
    for key, value in changes.items():
        row = db.scalar(
            select(AppSetting).where(
                AppSetting.organization_id == administrator.organization_id,
                AppSetting.key == key,
            )
        )
        if row is None:
            row = AppSetting(
                organization_id=administrator.organization_id,
                key=key,
                value=value,
                updated_by_id=administrator.id,
            )
            db.add(row)
        else:
            row.value = value
            row.updated_by_id = administrator.id
    record_audit(
        db,
        actor=administrator,
        correlation_id=request.state.correlation_id,
        action="settings.update",
        object_type="organization",
        object_id=administrator.organization_id,
        details={"fields": sorted(response_fields)},
    )
    db.commit()
    return {"status": "updated", "fields": sorted(response_fields)}


@models_router.get("")
def list_models(db: DbSession, user: CurrentUser) -> dict[str, Any]:
    rows = db.scalars(
        select(ModelVersion)
        .where(ModelVersion.organization_id == user.organization_id)
        .order_by(ModelVersion.created_at.desc())
    ).all()
    return {
        "items": [
            {
                "id": row.id,
                "name": row.name,
                "version": row.version,
                "model_type": row.model_type,
                "feature_version": row.feature_version,
                "evaluation_metrics": row.evaluation_metrics,
                "status": row.status,
                "active": row.is_active,
                "created_at": row.created_at.isoformat(),
            }
            for row in rows
        ],
        "baseline": {
            "name": "deterministic transparent baseline",
            "version": "baseline-v1",
            "status": "active_without_training",
        },
    }


@models_router.post("/train", dependencies=[Depends(require_csrf)])
def train_model(
    payload: ModelTrainRequest,
    db: DbSession,
    analyst: Annotated[User, Depends(require_minimum_role(Role.ANALYST))],
) -> dict[str, Any]:
    sample_size = int(
        db.scalar(
            select(func.count(DerivedVideoMetric.id))
            .join(Video, Video.id == DerivedVideoMetric.video_id)
            .join(Channel, Channel.id == Video.channel_id)
            .where(Channel.organization_id == analyst.organization_id)
        )
        or 0
    )
    raise AppError(
        "model_training_not_ready",
        "Predictive training is not started because a validated time-split dataset is unavailable.",
        status_code=409,
        details={
            "requested_target": payload.target,
            "available_metric_rows": sample_size,
            "minimum_recommended_rows": 500,
            "organization_id": analyst.organization_id,
        },
    )


@models_router.post("/{model_id}/activate", dependencies=[Depends(require_csrf)])
def activate_model(
    model_id: str,
    request: Request,
    db: DbSession,
    administrator: Annotated[User, Depends(require_minimum_role(Role.ADMINISTRATOR))],
) -> dict[str, Any]:
    model = db.scalar(
        select(ModelVersion).where(
            ModelVersion.id == model_id,
            ModelVersion.organization_id == administrator.organization_id,
        )
    )
    if model is None:
        raise NotFoundError("Model", model_id)
    if model.status != "validated":
        raise AppError(
            "model_not_validated",
            "Only a time-split validated model can be activated.",
            status_code=409,
        )
    for active_model in db.scalars(
        select(ModelVersion).where(
            ModelVersion.organization_id == administrator.organization_id,
            ModelVersion.is_active.is_(True),
        )
    ):
        active_model.is_active = False
    model.is_active = True
    record_audit(
        db,
        actor=administrator,
        correlation_id=request.state.correlation_id,
        action="model.activate",
        object_type="model_version",
        object_id=model.id,
        details={"version": model.version, "name": model.name},
    )
    db.commit()
    return {"id": model.id, "status": "active"}


@oauth_router.get("/status")
def oauth_status(
    db: DbSession,
    settings: RequestSettings,
    administrator: Annotated[User, Depends(require_minimum_role(Role.ADMINISTRATOR))],
) -> dict[str, Any]:
    return youtube_authorization_status(
        db,
        settings,
        organization_id=administrator.organization_id,
    )


@oauth_router.get("/start")
def oauth_start(
    request: Request,
    response: Response,
    settings: RequestSettings,
    administrator: Annotated[User, Depends(require_minimum_role(Role.ADMINISTRATOR))],
) -> dict[str, Any]:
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
    state_payload = {
        "sub": administrator.id,
        "org": administrator.organization_id,
        "type": "youtube_oauth_state",
        "iat": datetime.now(UTC).timestamp(),
        "exp": datetime.now(UTC).timestamp() + 600,
        "jti": str(uuid4()),
    }
    state = jwt.encode(state_payload, settings.secret_key, algorithm="HS256")
    response.set_cookie(
        "gnn_oauth_state",
        state,
        max_age=600,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/api/oauth/youtube",
    )
    query = urlencode(
        {
            "client_id": settings.google_client_id,
            "redirect_uri": settings.google_redirect_uri,
            "response_type": "code",
            "scope": " ".join(settings.youtube_oauth_scopes),
            "access_type": "offline",
            "prompt": "consent",
            "include_granted_scopes": "true",
            "state": state,
        }
    )
    return {
        "authorization_url": f"https://accounts.google.com/o/oauth2/v2/auth?{query}",
        "expires_in_seconds": 600,
        "data_scope": "authorized_first_party_only",
    }


@oauth_router.get("/callback")
def oauth_callback(
    request: Request,
    response: Response,
    db: DbSession,
    settings: RequestSettings,
    administrator: Annotated[User, Depends(require_minimum_role(Role.ADMINISTRATOR))],
    state: str = Query(min_length=1),
    code: str | None = Query(default=None, min_length=1),
    provider_error: str | None = Query(
        default=None,
        alias="error",
        min_length=1,
        max_length=120,
    ),
    oauth_state: Annotated[str | None, Cookie(alias="gnn_oauth_state")] = None,
) -> dict[str, Any]:
    if not oauth_state or not hmac.compare_digest(oauth_state, state):
        raise AppError(
            "invalid_oauth_state",
            "The OAuth state cookie does not match the callback.",
            status_code=403,
        )
    try:
        payload = jwt.decode(state, settings.secret_key, algorithms=["HS256"])
    except jwt.InvalidTokenError as exc:
        raise AppError(
            "invalid_oauth_state", "The OAuth state is invalid.", status_code=403
        ) from exc
    if payload.get("type") != "youtube_oauth_state":
        raise AppError(
            "invalid_oauth_state",
            "The OAuth state is invalid.",
            status_code=403,
        )
    if (
        payload.get("sub") != administrator.id
        or payload.get("org") != administrator.organization_id
    ):
        raise AppError(
            "invalid_oauth_state",
            "The OAuth state does not belong to the active session.",
            status_code=403,
        )
    response.delete_cookie(
        "gnn_oauth_state",
        path="/api/oauth/youtube",
        secure=settings.cookie_secure,
        httponly=True,
        samesite="lax",
    )
    if provider_error is not None:
        raise AppError(
            "oauth_authorization_denied",
            "Google did not authorize access to the YouTube account.",
            status_code=400,
            details={"provider_error": provider_error},
        )
    if code is None:
        raise AppError(
            "oauth_code_missing",
            "Google did not return an OAuth authorization code.",
            status_code=400,
        )
    grant = exchange_authorization_code(settings, code)
    credential = store_authorization_grant(
        db,
        settings,
        organization_id=administrator.organization_id,
        grant=grant,
    )
    record_audit(
        db,
        actor=administrator,
        correlation_id=request.state.correlation_id,
        action="oauth.youtube.connect",
        object_type="oauth_credential",
        object_id=credential.id,
        details={
            "provider": credential.provider,
            "scopes": list(credential.scopes),
            "refresh_token_issued": grant.refresh_token is not None,
            "data_scope": "authorized_first_party_only",
        },
    )
    db.commit()
    return youtube_authorization_status(
        db,
        settings,
        organization_id=administrator.organization_id,
    )


@oauth_router.delete("/disconnect", dependencies=[Depends(require_csrf)])
def oauth_disconnect(
    request: Request,
    db: DbSession,
    settings: RequestSettings,
    administrator: Annotated[User, Depends(require_minimum_role(Role.ADMINISTRATOR))],
) -> dict[str, Any]:
    credential = find_youtube_credential(db, administrator.organization_id)
    if credential is None:
        purge_result = purge_authorized_youtube_data(
            db,
            settings,
            organization_id=administrator.organization_id,
        )
        record_audit(
            db,
            actor=administrator,
            correlation_id=request.state.correlation_id,
            action="oauth.youtube.disconnect_noop",
            object_type="oauth_credential",
            object_id=None,
            details={
                "provider": "youtube_owned_analytics",
                "authorized_data_cleanup": purge_result.affected_counts,
            },
        )
        db.commit()
        return youtube_authorization_status(
            db,
            settings,
            organization_id=administrator.organization_id,
        )
    credential_id = credential.id
    provider = credential.provider
    scopes = list(credential.scopes)
    authorized_at = credential.authorized_at
    try:
        revoke_youtube_credential(settings, credential)
    except AppError as exc:
        record_audit(
            db,
            actor=administrator,
            correlation_id=request.state.correlation_id,
            action="oauth.youtube.disconnect_failed",
            object_type="oauth_credential",
            object_id=credential_id,
            details={
                "provider": credential.provider,
                "error_code": exc.code,
            },
        )
        db.commit()
        raise
    purge_result = purge_authorized_youtube_data(
        db,
        settings,
        organization_id=administrator.organization_id,
        authorization_started_at=authorized_at,
        redact_ambiguous_reports=True,
    )
    record_audit(
        db,
        actor=administrator,
        correlation_id=request.state.correlation_id,
        action="oauth.youtube.disconnect",
        object_type="oauth_credential",
        object_id=credential_id,
        details={
            "provider": provider,
            "scopes": scopes,
            "provider_revoked": True,
            "data_scope": "authorized_first_party_only",
            "authorized_data_cleanup": purge_result.affected_counts,
        },
    )
    db.commit()
    return youtube_authorization_status(
        db,
        settings,
        organization_id=administrator.organization_id,
    )
