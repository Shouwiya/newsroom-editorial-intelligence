from __future__ import annotations

from enum import StrEnum


class Role(StrEnum):
    ADMINISTRATOR = "administrator"
    EXECUTIVE = "executive"
    EDITOR = "editor"
    ANALYST = "analyst"
    VIEWER = "viewer"


class ChannelKind(StrEnum):
    COMPETITOR = "competitor"
    OWNED = "owned"


class PriorityTier(StrEnum):
    HIGH = "high"
    STANDARD = "standard"
    LOW = "low"


class FreshnessStatus(StrEnum):
    FRESH = "fresh"
    STALE = "stale"
    NEVER_COLLECTED = "never_collected"
    DEGRADED = "degraded"


class VideoType(StrEnum):
    """Stored broad video type used by the normalized database model."""

    STANDARD = "standard"
    SHORT = "short"
    LIVESTREAM = "livestream"
    PREMIERE = "premiere"


class VideoFormat(StrEnum):
    """Public format filter/display value, including livestream lifecycle state."""

    STANDARD = "standard"
    SHORT = "short"
    LIVESTREAM = "livestream"
    UPCOMING_LIVESTREAM = "upcoming_livestream"
    LIVE_NOW = "live_now"
    COMPLETED_LIVESTREAM = "completed_livestream"
    PREMIERE = "premiere"


class AvailabilityStatus(StrEnum):
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"
    DELETED = "deleted"
    PRIVATE = "private"


class Provenance(StrEnum):
    YOUTUBE_PUBLIC = "YouTube Public Data API"
    GNN_AUTHORIZED = "GNN Authorized YouTube Analytics"
    DERIVED = "GNN Editorial Intelligence Derived Metric"
    MANUAL = "Manual Editorial Input"
    DEMO = "Synthetic Demo Data"
    EXTERNAL = "External Trend Source"


class JobStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    DEFERRED = "deferred"
    DEAD_LETTER = "dead_letter"


class RecommendationStatus(StrEnum):
    RECOMMENDED = "recommended"
    ACCEPTED = "accepted"
    IN_PRODUCTION = "in_production"
    PUBLISHED = "published"
    MEASURING = "measuring"
    COMPLETED = "completed"
    REJECTED = "rejected"
    EXPIRED = "expired"


class ReportStatus(StrEnum):
    GENERATING = "generating"
    READY = "ready"
    FAILED = "failed"


class DeliveryStatus(StrEnum):
    NOT_REQUESTED = "not_requested"
    PENDING = "pending"
    DELIVERED = "delivered"
    FAILED = "failed"


class AlertSeverity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class MomentumStatus(StrEnum):
    EMERGING = "emerging"
    ACCELERATING = "accelerating"
    BREAKOUT = "breakout"
    STABLE = "stable"
    SLOWING = "slowing"
    UNDERPERFORMING = "underperforming"
    INSUFFICIENT_DATA = "insufficient_data"
