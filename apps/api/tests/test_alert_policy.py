from __future__ import annotations

from app.enums import MomentumStatus
from app.services.alert_policy import editorial_momentum_alert_allowed


def test_alert_sensitivity_changes_editorial_momentum_thresholds() -> None:
    assert editorial_momentum_alert_allowed(
        sensitivity="high",
        momentum=MomentumStatus.ACCELERATING,
        relative_performance=1.4,
        confidence="low",
    )
    assert not editorial_momentum_alert_allowed(
        sensitivity="standard",
        momentum=MomentumStatus.ACCELERATING,
        relative_performance=1.4,
        confidence="low",
    )
    assert editorial_momentum_alert_allowed(
        sensitivity="standard",
        momentum=MomentumStatus.BREAKOUT,
        relative_performance=1.8,
        confidence="low",
    )
    assert not editorial_momentum_alert_allowed(
        sensitivity="low",
        momentum=MomentumStatus.BREAKOUT,
        relative_performance=2.4,
        confidence="high",
    )
    assert editorial_momentum_alert_allowed(
        sensitivity="low",
        momentum=MomentumStatus.BREAKOUT,
        relative_performance=2.5,
        confidence="medium",
    )
