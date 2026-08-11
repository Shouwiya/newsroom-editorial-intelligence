from __future__ import annotations

from typing import TYPE_CHECKING, Any

from sqlalchemy import select

from app.enums import Provenance
from app.errors import AppError

if TYPE_CHECKING:
    from sqlalchemy.orm import Session


def youtube_derived_analytics_approved(settings: Any) -> bool:
    """Fail-closed deployment predicate for externally approved YouTube derivation."""

    return bool(
        getattr(settings, "youtube_derived_analytics_external_approval", False)
        and getattr(settings, "advanced_derived_metrics", False)
        and getattr(settings, "policy_amendment_accepted_at", None) is not None
    )


def organization_youtube_derivation_allowed(
    session: Session,
    *,
    organization_id: str,
    provenance: Provenance,
    settings: Any,
) -> bool:
    del provenance
    if not youtube_derived_analytics_approved(settings):
        return False

    # Lazy import avoids a Settings -> policy -> model -> Settings cycle.
    from app.models import AppSetting

    acceptance = session.scalar(
        select(AppSetting).where(
            AppSetting.organization_id == organization_id,
            AppSetting.key == "policy_amendment_accepted_at",
        )
    )
    return bool(acceptance and acceptance.value)


def require_youtube_derivation_approval(
    session: Session,
    *,
    organization_id: str,
    provenance: Provenance,
    settings: Any,
) -> None:
    if organization_youtube_derivation_allowed(
        session,
        organization_id=organization_id,
        provenance=provenance,
        settings=settings,
    ):
        return
    raise AppError(
        "youtube_derived_analytics_not_approved",
        "This YouTube-derived analytics feature is unavailable before external approval.",
        status_code=409,
    )
