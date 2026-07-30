from __future__ import annotations

from typing import Literal, cast

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.enums import MomentumStatus
from app.models import AppSetting

AlertSensitivity = Literal["low", "standard", "high"]


def organization_alert_sensitivity(
    session: Session,
    *,
    organization_id: str,
) -> AlertSensitivity:
    row = session.scalar(
        select(AppSetting).where(
            AppSetting.organization_id == organization_id,
            AppSetting.key == "alert_sensitivity",
        )
    )
    value = row.value if row is not None else "standard"
    if value not in {"low", "standard", "high"}:
        return "standard"
    return cast(AlertSensitivity, value)


def editorial_momentum_alert_allowed(
    *,
    sensitivity: AlertSensitivity,
    momentum: MomentumStatus,
    relative_performance: float | None,
    confidence: str,
) -> bool:
    if sensitivity == "high":
        return momentum in {MomentumStatus.ACCELERATING, MomentumStatus.BREAKOUT}
    if momentum != MomentumStatus.BREAKOUT:
        return False
    if sensitivity == "standard":
        return True
    return (
        relative_performance is not None
        and relative_performance >= 2.5
        and confidence in {"medium", "high"}
    )
