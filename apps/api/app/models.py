from __future__ import annotations

from datetime import UTC, date, datetime, time
from typing import Any
from uuid import uuid4

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Time,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from app.db import Base
from app.enums import (
    AlertSeverity,
    AvailabilityStatus,
    ChannelKind,
    DeliveryStatus,
    EventState,
    EventTypeSource,
    FreshnessStatus,
    JobStatus,
    MomentumStatus,
    PriorityTier,
    Provenance,
    RecommendationStatus,
    ReportStatus,
    Role,
    VideoType,
)
from app.search import normalize_search_text


def new_id() -> str:
    return str(uuid4())


def utcnow() -> datetime:
    return datetime.now(UTC)


def enum_type(enum_class: type[Any], name: str) -> Enum:
    return Enum(
        enum_class,
        name=name,
        native_enum=False,
        values_callable=lambda values: [member.value for member in values],
        validate_strings=True,
    )


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class Organization(TimestampMixin, Base):
    __tablename__ = "organizations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    slug: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Karachi", nullable=False)
    reporting_schedule: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    branding: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)

    users: Mapped[list[User]] = relationship(back_populates="organization")
    channels: Mapped[list[Channel]] = relationship(back_populates="organization")
    programs: Mapped[list[Program]] = relationship(
        back_populates="organization", cascade="all, delete-orphan"
    )


class User(TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("email", name="uq_users_email"),
        Index("ix_users_email", "email"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(512), nullable=False)
    role: Mapped[Role] = mapped_column(
        enum_type(Role, "user_role"), default=Role.VIEWER, nullable=False
    )
    authentication_provider: Mapped[str] = mapped_column(
        String(40), default="local", nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    session_version: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default="0",
        nullable=False,
    )
    privacy_policy_accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    privacy_policy_version: Mapped[str | None] = mapped_column(String(32))
    terms_accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    terms_version: Mapped[str | None] = mapped_column(String(32))
    access_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    organization: Mapped[Organization] = relationship(back_populates="users")


class UserInvitation(TimestampMixin, Base):
    __tablename__ = "user_invitations"
    __table_args__ = (
        UniqueConstraint("token_digest", name="uq_user_invitations_token_digest"),
        UniqueConstraint("accepted_user_id", name="uq_user_invitations_accepted_user"),
        Index("ix_user_invitations_org_created", "organization_id", "created_at"),
        Index("ix_user_invitations_org_email", "organization_id", "email"),
        Index(
            "uq_user_invitations_org_pending_email",
            "organization_id",
            "email",
            unique=True,
            sqlite_where=text("accepted_at IS NULL AND revoked_at IS NULL"),
            postgresql_where=text("accepted_at IS NULL AND revoked_at IS NULL"),
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    role: Mapped[Role] = mapped_column(enum_type(Role, "user_role"), nullable=False)
    token_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    invited_by_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    accepted_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )


class Channel(TimestampMixin, Base):
    __tablename__ = "channels"
    __table_args__ = (
        UniqueConstraint("organization_id", "youtube_channel_id", name="uq_channel_org_youtube"),
        Index("ix_channels_org_kind_active", "organization_id", "kind", "is_active"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    youtube_channel_id: Mapped[str] = mapped_column(String(128), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    search_name_normalized: Mapped[str] = mapped_column(Text, nullable=False)
    handle: Mapped[str | None] = mapped_column(String(120))
    thumbnail_url: Mapped[str | None] = mapped_column(String(2048))
    description: Mapped[str | None] = mapped_column(Text)
    uploads_playlist_id: Mapped[str | None] = mapped_column(String(128))
    country: Mapped[str | None] = mapped_column(String(8))
    default_language: Mapped[str | None] = mapped_column(String(24))
    kind: Mapped[ChannelKind] = mapped_column(
        enum_type(ChannelKind, "channel_kind"),
        default=ChannelKind.COMPETITOR,
        nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    priority: Mapped[PriorityTier] = mapped_column(
        enum_type(PriorityTier, "priority_tier"),
        default=PriorityTier.STANDARD,
        nullable=False,
    )
    collection_frequency_minutes: Mapped[int] = mapped_column(Integer, default=15, nullable=False)
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    last_successfully_refreshed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_uploads_discovered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), index=True
    )
    last_channel_statistics_refreshed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), index=True
    )
    freshness_status: Mapped[FreshnessStatus] = mapped_column(
        enum_type(FreshnessStatus, "freshness_status"),
        default=FreshnessStatus.NEVER_COLLECTED,
        nullable=False,
    )
    collector_cursor: Mapped[str | None] = mapped_column(String(512))
    synthetic: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    provenance: Mapped[Provenance] = mapped_column(
        enum_type(Provenance, "provenance"),
        default=Provenance.YOUTUBE_PUBLIC,
        nullable=False,
    )

    organization: Mapped[Organization] = relationship(back_populates="channels")
    videos: Mapped[list[Video]] = relationship(
        back_populates="channel", cascade="all, delete-orphan"
    )
    snapshots: Mapped[list[ChannelStatisticSnapshot]] = relationship(
        back_populates="channel", cascade="all, delete-orphan"
    )

    @validates("name")
    def normalize_search_name(self, key: str, value: str) -> str:
        del key
        self.search_name_normalized = normalize_search_text(value)
        return value

    programs: Mapped[list[Program]] = relationship(
        back_populates="channel", cascade="all, delete-orphan"
    )


class ChannelStatisticSnapshot(Base):
    __tablename__ = "channel_statistic_snapshots"
    __table_args__ = (
        UniqueConstraint(
            "channel_id",
            "observation_window_start",
            "source",
            name="uq_channel_snapshot_window_source",
        ),
        Index("ix_channel_snapshots_channel_observed", "channel_id", "observed_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    channel_id: Mapped[str] = mapped_column(
        ForeignKey("channels.id", ondelete="CASCADE"), nullable=False
    )
    observed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    observation_window_start: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    subscriber_count: Mapped[int | None] = mapped_column(BigInteger)
    total_view_count: Mapped[int | None] = mapped_column(BigInteger)
    total_video_count: Mapped[int | None] = mapped_column(BigInteger)
    source: Mapped[Provenance] = mapped_column(
        enum_type(Provenance, "channel_snapshot_provenance"), nullable=False
    )
    is_derived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    collector_version: Mapped[str] = mapped_column(String(32), default="1.0", nullable=False)

    channel: Mapped[Channel] = relationship(back_populates="snapshots")


class Program(TimestampMixin, Base):
    __tablename__ = "programs"
    __table_args__ = (
        UniqueConstraint(
            "channel_id", "normalized_name", name="uq_program_channel_normalized_name"
        ),
        Index("ix_programs_org_active_name", "organization_id", "is_active", "canonical_name"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    channel_id: Mapped[str] = mapped_column(
        ForeignKey("channels.id", ondelete="CASCADE"), nullable=False, index=True
    )
    canonical_name: Mapped[str] = mapped_column(String(240), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(240), nullable=False)
    search_name_normalized: Mapped[str] = mapped_column(Text, nullable=False)
    official_youtube_playlist_id: Mapped[str | None] = mapped_column(String(128))
    official_youtube_playlist_url: Mapped[str | None] = mapped_column(String(2048))
    typical_duration_min_minutes: Mapped[int | None] = mapped_column(Integer)
    typical_duration_max_minutes: Mapped[int | None] = mapped_column(Integer)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    notes: Mapped[str | None] = mapped_column(Text)
    created_by_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    updated_by_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )

    organization: Mapped[Organization] = relationship(back_populates="programs")
    channel: Mapped[Channel] = relationship(back_populates="programs")
    aliases: Mapped[list[ProgramAlias]] = relationship(
        back_populates="program", cascade="all, delete-orphan", order_by="ProgramAlias.alias"
    )
    hosts: Mapped[list[ProgramHost]] = relationship(
        back_populates="program", cascade="all, delete-orphan", order_by="ProgramHost.name"
    )
    schedules: Mapped[list[ProgramSchedule]] = relationship(
        back_populates="program",
        cascade="all, delete-orphan",
        order_by="ProgramSchedule.effective_start",
    )
    match_rules: Mapped[list[ProgramMatchRule]] = relationship(
        back_populates="program", cascade="all, delete-orphan"
    )

    @validates("canonical_name")
    def normalize_search_name(self, key: str, value: str) -> str:
        del key
        self.search_name_normalized = normalize_search_text(value)
        return value


class ProgramAlias(TimestampMixin, Base):
    __tablename__ = "program_aliases"
    __table_args__ = (
        UniqueConstraint("program_id", "normalized_alias", name="uq_program_alias_normalized"),
        Index("ix_program_aliases_normalized", "normalized_alias"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    program_id: Mapped[str] = mapped_column(
        ForeignKey("programs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    alias: Mapped[str] = mapped_column(String(240), nullable=False)
    normalized_alias: Mapped[str] = mapped_column(String(240), nullable=False)
    search_alias_normalized: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str | None] = mapped_column(String(24))

    program: Mapped[Program] = relationship(back_populates="aliases")

    @validates("alias")
    def normalize_search_alias(self, key: str, value: str) -> str:
        del key
        self.search_alias_normalized = normalize_search_text(value)
        return value


class ProgramHost(TimestampMixin, Base):
    __tablename__ = "program_hosts"
    __table_args__ = (
        UniqueConstraint("program_id", "normalized_name", name="uq_program_host_normalized"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    program_id: Mapped[str] = mapped_column(
        ForeignKey("programs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(200), nullable=False)

    program: Mapped[Program] = relationship(back_populates="hosts")


class ProgramSchedule(TimestampMixin, Base):
    __tablename__ = "program_schedules"
    __table_args__ = (
        Index("ix_program_schedules_program_dates", "program_id", "effective_start"),
        Index("ix_program_schedules_time", "broadcast_time"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    program_id: Mapped[str] = mapped_column(
        ForeignKey("programs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    broadcast_time: Mapped[time] = mapped_column(Time(), nullable=False)
    broadcast_days: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    effective_start: Mapped[date | None] = mapped_column(Date)
    effective_end: Mapped[date | None] = mapped_column(Date)
    expected_upload_start: Mapped[time | None] = mapped_column(Time())
    expected_upload_end: Mapped[time | None] = mapped_column(Time())
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Karachi", nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)

    program: Mapped[Program] = relationship(back_populates="schedules")


class ProgramMatchRule(TimestampMixin, Base):
    __tablename__ = "program_match_rules"
    __table_args__ = (
        UniqueConstraint(
            "program_id", "rule_type", "normalized_pattern", name="uq_program_match_rule"
        ),
        Index("ix_program_match_rules_program_active", "program_id", "is_active"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    program_id: Mapped[str] = mapped_column(
        ForeignKey("programs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    rule_type: Mapped[str] = mapped_column(String(24), nullable=False)
    pattern: Mapped[str] = mapped_column(String(500), nullable=False)
    normalized_pattern: Mapped[str] = mapped_column(String(500), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_by_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )

    program: Mapped[Program] = relationship(back_populates="match_rules")


class VideoPlaylistMembership(TimestampMixin, Base):
    __tablename__ = "video_playlist_memberships"
    __table_args__ = (
        UniqueConstraint("video_id", "playlist_id", name="uq_video_playlist_membership"),
        Index("ix_video_playlist_memberships_playlist_active", "playlist_id", "is_active"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    video_id: Mapped[str] = mapped_column(
        ForeignKey("videos.id", ondelete="CASCADE"), nullable=False, index=True
    )
    playlist_id: Mapped[str] = mapped_column(String(128), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    source: Mapped[str] = mapped_column(String(32), nullable=False)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    recorded_by_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )


class VideoProgramMatch(TimestampMixin, Base):
    __tablename__ = "video_program_matches"
    __table_args__ = (
        UniqueConstraint("video_id", name="uq_video_program_match_video"),
        Index("ix_video_program_matches_review", "review_status", "updated_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    video_id: Mapped[str] = mapped_column(
        ForeignKey("videos.id", ondelete="CASCADE"), nullable=False, index=True
    )
    program_id: Mapped[str | None] = mapped_column(
        ForeignKey("programs.id", ondelete="SET NULL"), index=True
    )
    method: Mapped[str] = mapped_column(String(40), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    review_status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    matched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reviewed_by_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reviewer_note: Mapped[str | None] = mapped_column(Text)

    program: Mapped[Program | None] = relationship()


class VideoProgramMatchHistory(Base):
    __tablename__ = "video_program_match_history"
    __table_args__ = (Index("ix_video_program_match_history_video_time", "video_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    video_id: Mapped[str] = mapped_column(
        ForeignKey("videos.id", ondelete="CASCADE"), nullable=False, index=True
    )
    from_program_id: Mapped[str | None] = mapped_column(
        ForeignKey("programs.id", ondelete="SET NULL")
    )
    to_program_id: Mapped[str | None] = mapped_column(
        ForeignKey("programs.id", ondelete="SET NULL")
    )
    method: Mapped[str] = mapped_column(String(40), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    actor_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class ReviewItem(TimestampMixin, Base):
    __tablename__ = "review_items"
    __table_args__ = (
        UniqueConstraint(
            "organization_id", "item_type", "source_key", name="uq_review_item_source"
        ),
        Index("ix_review_items_org_status_time", "organization_id", "status", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    item_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    source_key: Mapped[str] = mapped_column(String(200), nullable=False)
    source: Mapped[str] = mapped_column(String(32), nullable=False)
    channel_id: Mapped[str | None] = mapped_column(
        ForeignKey("channels.id", ondelete="SET NULL"), index=True
    )
    video_id: Mapped[str | None] = mapped_column(
        ForeignKey("videos.id", ondelete="SET NULL"), index=True
    )
    program_id: Mapped[str | None] = mapped_column(
        ForeignKey("programs.id", ondelete="SET NULL"), index=True
    )
    evidence: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    confidence: Mapped[float | None] = mapped_column(Float)
    suggested_action: Mapped[str] = mapped_column(Text, nullable=False)
    proposed_changes: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False, index=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reviewer_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    reviewer_note: Mapped[str | None] = mapped_column(Text)


class ReviewItemHistory(Base):
    __tablename__ = "review_item_history"
    __table_args__ = (Index("ix_review_item_history_item_time", "review_item_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    review_item_id: Mapped[str] = mapped_column(
        ForeignKey("review_items.id", ondelete="CASCADE"), nullable=False, index=True
    )
    from_status: Mapped[str | None] = mapped_column(String(24))
    to_status: Mapped[str] = mapped_column(String(24), nullable=False)
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    note: Mapped[str | None] = mapped_column(Text)
    edited_proposal: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )


class UploadClassificationRule(TimestampMixin, Base):
    __tablename__ = "upload_classification_rules"
    __table_args__ = (
        UniqueConstraint(
            "program_id",
            "classification",
            "evidence_type",
            "normalized_pattern",
            name="uq_upload_classification_rule",
        ),
        Index("ix_upload_classification_rules_program_active", "program_id", "is_active"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    program_id: Mapped[str] = mapped_column(
        ForeignKey("programs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    classification: Mapped[str] = mapped_column(String(24), nullable=False)
    evidence_type: Mapped[str] = mapped_column(String(24), nullable=False)
    pattern: Mapped[str] = mapped_column(String(500), nullable=False)
    normalized_pattern: Mapped[str] = mapped_column(String(500), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_by_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )


class VideoUploadClassification(TimestampMixin, Base):
    __tablename__ = "video_upload_classifications"
    __table_args__ = (
        UniqueConstraint("video_id", name="uq_video_upload_classification_video"),
        Index("ix_video_upload_classifications_review", "review_status", "updated_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    video_id: Mapped[str] = mapped_column(
        ForeignKey("videos.id", ondelete="CASCADE"), nullable=False, index=True
    )
    program_id: Mapped[str | None] = mapped_column(
        ForeignKey("programs.id", ondelete="SET NULL"), index=True
    )
    classification: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    method: Mapped[str] = mapped_column(String(40), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    review_status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    classified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reviewed_by_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reviewer_note: Mapped[str | None] = mapped_column(Text)


class VideoUploadClassificationHistory(Base):
    __tablename__ = "video_upload_classification_history"
    __table_args__ = (
        Index("ix_video_upload_classification_history_video_time", "video_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    video_id: Mapped[str] = mapped_column(
        ForeignKey("videos.id", ondelete="CASCADE"), nullable=False, index=True
    )
    from_classification: Mapped[str | None] = mapped_column(String(24))
    to_classification: Mapped[str] = mapped_column(String(24), nullable=False)
    method: Mapped[str] = mapped_column(String(40), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    actor_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )


class Video(TimestampMixin, Base):
    __tablename__ = "videos"
    __table_args__ = (
        UniqueConstraint("channel_id", "youtube_video_id", name="uq_video_channel_youtube"),
        Index("ix_videos_channel_published", "channel_id", "published_at"),
        Index("ix_videos_availability_published", "availability_status", "published_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    channel_id: Mapped[str] = mapped_column(
        ForeignKey("channels.id", ondelete="CASCADE"), nullable=False, index=True
    )
    youtube_video_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    search_title_normalized: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    tags: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    category_id: Mapped[str | None] = mapped_column(String(32))
    category_label: Mapped[str | None] = mapped_column(String(120))
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    duration_seconds: Mapped[int | None] = mapped_column(Integer)
    thumbnails: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    video_type: Mapped[VideoType] = mapped_column(
        enum_type(VideoType, "video_type"), default=VideoType.STANDARD, nullable=False
    )
    live_status: Mapped[str | None] = mapped_column(String(32))
    event_state: Mapped[EventState] = mapped_column(
        enum_type(EventState, "event_state"),
        default=EventState.NOT_APPLICABLE,
        nullable=False,
        index=True,
    )
    event_type_source: Mapped[EventTypeSource] = mapped_column(
        enum_type(EventTypeSource, "event_type_source"),
        default=EventTypeSource.UNCONFIRMED,
        nullable=False,
        index=True,
    )
    event_type_review_required: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
        index=True,
    )
    event_type_established_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    event_type_confirmed_by_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        index=True,
    )
    event_type_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    event_type_confirmation_note: Mapped[str | None] = mapped_column(Text)
    language: Mapped[str | None] = mapped_column(String(24))
    availability_status: Mapped[AvailabilityStatus] = mapped_column(
        enum_type(AvailabilityStatus, "availability_status"),
        default=AvailabilityStatus.AVAILABLE,
        nullable=False,
    )
    first_discovered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    last_metadata_refresh_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    metadata_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    source_audit: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    compliance_refresh_due_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), index=True
    )
    synthetic: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    provenance: Mapped[Provenance] = mapped_column(
        enum_type(Provenance, "video_provenance"), nullable=False
    )

    channel: Mapped[Channel] = relationship(back_populates="videos")
    snapshots: Mapped[list[VideoStatisticSnapshot]] = relationship(
        back_populates="video",
        cascade="all, delete-orphan",
        order_by="VideoStatisticSnapshot.observed_at",
    )
    derived_metrics: Mapped[list[DerivedVideoMetric]] = relationship(
        back_populates="video", cascade="all, delete-orphan"
    )
    topics: Mapped[list[VideoTopic]] = relationship(
        back_populates="video", cascade="all, delete-orphan"
    )

    @validates("title")
    def normalize_search_title(self, key: str, value: str) -> str:
        del key
        self.search_title_normalized = normalize_search_text(value)
        return value


class Transcript(TimestampMixin, Base):
    __tablename__ = "transcripts"
    __table_args__ = (
        UniqueConstraint("video_id", name="uq_transcript_video"),
        CheckConstraint("source_type = 'synthetic'", name="ck_transcript_source"),
        CheckConstraint("indexing_status = 'not_indexed'", name="ck_transcript_indexing"),
        CheckConstraint("revision >= 1", name="ck_transcript_revision"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    video_id: Mapped[str] = mapped_column(
        ForeignKey("videos.id", ondelete="CASCADE"), nullable=False
    )
    source_type: Mapped[str] = mapped_column(String(32), nullable=False, default="synthetic")
    language: Mapped[str] = mapped_column(String(24), nullable=False)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    indexing_status: Mapped[str] = mapped_column(String(32), nullable=False, default="not_indexed")


class TranscriptSegment(Base):
    __tablename__ = "transcript_segments"
    __table_args__ = (
        UniqueConstraint("transcript_id", "sequence", name="uq_transcript_segment_sequence"),
        CheckConstraint("sequence >= 0", name="ck_transcript_segment_sequence"),
        CheckConstraint("start_ms >= 0 AND end_ms > start_ms", name="ck_transcript_segment_time"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    transcript_id: Mapped[str] = mapped_column(
        ForeignKey("transcripts.id", ondelete="CASCADE"), nullable=False
    )
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    start_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    end_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)


class CollectionJob(TimestampMixin, Base):
    __tablename__ = "collection_jobs"
    __table_args__ = (
        UniqueConstraint("organization_id", "idempotency_key", name="uq_job_org_idempotency"),
        Index("ix_jobs_org_started", "organization_id", "started_at"),
        Index("ix_jobs_status_created", "status", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    channel_id: Mapped[str | None] = mapped_column(ForeignKey("channels.id", ondelete="SET NULL"))
    requested_by_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    request_origin: Mapped[str] = mapped_column(
        String(32), default="system", nullable=False, index=True
    )
    job_type: Mapped[str] = mapped_column(String(80), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[JobStatus] = mapped_column(
        enum_type(JobStatus, "job_status"), default=JobStatus.PENDING, nullable=False
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    estimated_quota_cost: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    endpoint_usage: Mapped[dict[str, int]] = mapped_column(JSON, default=dict, nullable=False)
    quota_consumed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    records_created: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    records_updated: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_summary: Mapped[str | None] = mapped_column(Text)
    worker: Mapped[str | None] = mapped_column(String(160))
    correlation_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    result: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)


class VideoStatisticSnapshot(Base):
    __tablename__ = "video_statistic_snapshots"
    __table_args__ = (
        UniqueConstraint(
            "video_id",
            "observation_window_start",
            "source",
            name="uq_video_snapshot_window_source",
        ),
        Index("ix_video_snapshots_video_observed", "video_id", "observed_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    video_id: Mapped[str] = mapped_column(
        ForeignKey("videos.id", ondelete="CASCADE"), nullable=False
    )
    observed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    observation_window_start: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    view_count: Mapped[int | None] = mapped_column(BigInteger)
    like_count: Mapped[int | None] = mapped_column(BigInteger)
    comment_count: Mapped[int | None] = mapped_column(BigInteger)
    concurrent_viewer_count: Mapped[int | None] = mapped_column(BigInteger)
    source: Mapped[Provenance] = mapped_column(
        enum_type(Provenance, "video_snapshot_provenance"), nullable=False
    )
    collection_job_id: Mapped[str | None] = mapped_column(
        ForeignKey("collection_jobs.id", ondelete="SET NULL"), index=True
    )
    validity_status: Mapped[str] = mapped_column(String(32), default="valid", nullable=False)
    estimated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    video: Mapped[Video] = relationship(back_populates="snapshots")


class DerivedVideoMetric(Base):
    __tablename__ = "derived_video_metrics"
    __table_args__ = (
        UniqueConstraint(
            "video_id", "calculated_at", "model_version", name="uq_metric_video_version_time"
        ),
        Index("ix_derived_metrics_video_calculated", "video_id", "calculated_at"),
        Index("ix_derived_metrics_momentum", "momentum_status", "calculated_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    video_id: Mapped[str] = mapped_column(
        ForeignKey("videos.id", ondelete="CASCADE"), nullable=False
    )
    calculated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    video_age_hours: Mapped[float] = mapped_column(Float, nullable=False)
    lifetime_views_per_hour: Mapped[float] = mapped_column(Float, nullable=False)
    recent_view_velocity: Mapped[float | None] = mapped_column(Float)
    view_acceleration: Mapped[float | None] = mapped_column(Float)
    public_engagement_rate: Mapped[float | None] = mapped_column(Float)
    performance_percentile: Mapped[float | None] = mapped_column(Float)
    expected_views: Mapped[float | None] = mapped_column(Float)
    actual_vs_expected_ratio: Mapped[float | None] = mapped_column(Float)
    outlier_score: Mapped[float | None] = mapped_column(Float)
    momentum_status: Mapped[MomentumStatus] = mapped_column(
        enum_type(MomentumStatus, "momentum_status"), nullable=False
    )
    confidence: Mapped[str] = mapped_column(String(16), nullable=False)
    model_version: Mapped[str] = mapped_column(String(40), default="baseline-v1", nullable=False)
    feature_version: Mapped[str] = mapped_column(String(40), default="public-v1", nullable=False)
    explanation: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    compliance_classification: Mapped[str] = mapped_column(
        String(80), default="transparent_calculation", nullable=False
    )

    video: Mapped[Video] = relationship(back_populates="derived_metrics")


class Topic(TimestampMixin, Base):
    __tablename__ = "topics"
    __table_args__ = (
        UniqueConstraint("organization_id", "canonical_label", name="uq_topic_org_label"),
        Index("ix_topics_org_active", "organization_id", "active_from", "active_until"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    canonical_label: Mapped[str] = mapped_column(String(240), nullable=False)
    alternate_labels: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    parent_topic_id: Mapped[str | None] = mapped_column(
        ForeignKey("topics.id", ondelete="SET NULL")
    )
    named_entities: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    language: Mapped[str] = mapped_column(String(24), default="und", nullable=False)
    active_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    active_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    videos: Mapped[list[VideoTopic]] = relationship(
        back_populates="topic", cascade="all, delete-orphan"
    )


class VideoTopic(Base):
    __tablename__ = "video_topics"
    __table_args__ = (
        UniqueConstraint("video_id", "topic_id", name="uq_video_topic"),
        Index("ix_video_topics_topic_confidence", "topic_id", "confidence"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    video_id: Mapped[str] = mapped_column(
        ForeignKey("videos.id", ondelete="CASCADE"), nullable=False
    )
    topic_id: Mapped[str] = mapped_column(
        ForeignKey("topics.id", ondelete="CASCADE"), nullable=False
    )
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    detection_method: Mapped[str] = mapped_column(
        String(80), default="deterministic_keyword", nullable=False
    )
    editorially_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    tag_origin: Mapped[str] = mapped_column(String(32), default="gnn_derived", nullable=False)

    video: Mapped[Video] = relationship(back_populates="topics")
    topic: Mapped[Topic] = relationship(back_populates="videos")


class ThumbnailAnalysis(Base):
    __tablename__ = "thumbnail_analyses"
    __table_args__ = (
        UniqueConstraint(
            "video_id", "image_hash", "model_version", name="uq_thumbnail_image_model"
        ),
        Index("ix_thumbnail_analyses_video_processed", "video_id", "processed_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    video_id: Mapped[str] = mapped_column(
        ForeignKey("videos.id", ondelete="CASCADE"), nullable=False
    )
    image_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    ocr_text: Mapped[str | None] = mapped_column(Text)
    ocr_confidence: Mapped[float | None] = mapped_column(Float)
    word_count: Mapped[int | None] = mapped_column(Integer)
    layout_features: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    face_count: Mapped[int | None] = mapped_column(Integer)
    visual_embedding: Mapped[list[float] | None] = mapped_column(JSON)
    composition_measurements: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict, nullable=False
    )
    model_version: Mapped[str] = mapped_column(String(80), nullable=False)
    processed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    raw_image_retention_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    provenance: Mapped[Provenance] = mapped_column(
        enum_type(Provenance, "thumbnail_analysis_provenance"),
        default=Provenance.DERIVED,
        nullable=False,
    )


class OwnedAnalyticsSnapshot(Base):
    """Authorized GNN metrics, intentionally separate from public snapshots."""

    __tablename__ = "owned_analytics_snapshots"
    __table_args__ = (
        UniqueConstraint(
            "video_id",
            "observed_at",
            "metric_scope",
            name="uq_owned_analytics_video_observed_scope",
        ),
        Index("ix_owned_analytics_video_observed", "video_id", "observed_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    video_id: Mapped[str] = mapped_column(
        ForeignKey("videos.id", ondelete="CASCADE"), nullable=False
    )
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    metric_scope: Mapped[str] = mapped_column(String(120), nullable=False)
    impressions: Mapped[int | None] = mapped_column(BigInteger)
    impression_click_through_rate: Mapped[float | None] = mapped_column(Float)
    watch_time_minutes: Mapped[float | None] = mapped_column(Float)
    average_view_duration_seconds: Mapped[float | None] = mapped_column(Float)
    average_percentage_viewed: Mapped[float | None] = mapped_column(Float)
    subscribers_gained: Mapped[int | None] = mapped_column(BigInteger)
    subscribers_lost: Mapped[int | None] = mapped_column(BigInteger)
    dimensions: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    source: Mapped[Provenance] = mapped_column(
        enum_type(Provenance, "owned_analytics_provenance"),
        default=Provenance.GNN_AUTHORIZED,
        nullable=False,
    )


class ModelVersion(TimestampMixin, Base):
    __tablename__ = "model_versions"
    __table_args__ = (
        UniqueConstraint("organization_id", "name", "version", name="uq_model_name_version"),
        Index("ix_model_versions_org_active", "organization_id", "is_active"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    version: Mapped[str] = mapped_column(String(80), nullable=False)
    model_type: Mapped[str] = mapped_column(String(80), nullable=False)
    training_period_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    training_period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    feature_version: Mapped[str] = mapped_column(String(80), nullable=False)
    parameters: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    evaluation_metrics: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    dataset_hash: Mapped[str | None] = mapped_column(String(64))
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="insufficient_data", nullable=False)
    rollback_model_id: Mapped[str | None] = mapped_column(
        ForeignKey("model_versions.id", ondelete="SET NULL")
    )


class Recommendation(TimestampMixin, Base):
    __tablename__ = "recommendations"
    __table_args__ = (
        Index(
            "ix_recommendations_org_status_generated",
            "organization_id",
            "status",
            "generated_at",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    target_channel_id: Mapped[str | None] = mapped_column(
        ForeignKey("channels.id", ondelete="SET NULL")
    )
    topic_id: Mapped[str | None] = mapped_column(ForeignKey("topics.id", ondelete="SET NULL"))
    recommendation_type: Mapped[str] = mapped_column(String(80), nullable=False)
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    valid_until: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    suggested_action: Mapped[str] = mapped_column(Text, nullable=False)
    suggested_titles: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, default=list, nullable=False
    )
    thumbnail_direction: Mapped[str] = mapped_column(Text, nullable=False)
    format_recommendation: Mapped[str] = mapped_column(String(80), nullable=False)
    suggested_publication_window: Mapped[str] = mapped_column(String(200), nullable=False)
    confidence: Mapped[str] = mapped_column(String(16), nullable=False)
    expected_range: Mapped[str] = mapped_column(String(200), nullable=False)
    model_version: Mapped[str] = mapped_column(
        String(40), default="deterministic-v1", nullable=False
    )
    status: Mapped[RecommendationStatus] = mapped_column(
        enum_type(RecommendationStatus, "recommendation_status"),
        default=RecommendationStatus.RECOMMENDED,
        nullable=False,
    )
    assigned_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    linked_video_id: Mapped[str | None] = mapped_column(
        ForeignKey("videos.id", ondelete="SET NULL")
    )
    human_notes: Mapped[str | None] = mapped_column(Text)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rejected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RecommendationOutcome(TimestampMixin, Base):
    __tablename__ = "recommendation_outcomes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    recommendation_id: Mapped[str] = mapped_column(
        ForeignKey("recommendations.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    published_video_id: Mapped[str | None] = mapped_column(
        ForeignKey("videos.id", ondelete="SET NULL")
    )
    adopted_elements: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    outcomes_by_window: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    expected_vs_actual: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    human_assessment: Mapped[str | None] = mapped_column(Text)
    learning_notes: Mapped[str | None] = mapped_column(Text)


class Report(TimestampMixin, Base):
    __tablename__ = "reports"
    __table_args__ = (
        Index("ix_reports_org_window", "organization_id", "coverage_start", "coverage_end"),
        Index("ix_reports_org_generated", "organization_id", "generated_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    report_type: Mapped[str] = mapped_column(String(40), nullable=False)
    coverage_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    coverage_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    html_location: Mapped[str | None] = mapped_column(String(1024))
    pdf_location: Mapped[str | None] = mapped_column(String(1024))
    html_content: Mapped[str] = mapped_column(Text, default="", nullable=False)
    content: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    data_freshness: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    status: Mapped[ReportStatus] = mapped_column(
        enum_type(ReportStatus, "report_status"),
        default=ReportStatus.GENERATING,
        nullable=False,
    )
    recipients: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    delivery_status: Mapped[DeliveryStatus] = mapped_column(
        enum_type(DeliveryStatus, "delivery_status"),
        default=DeliveryStatus.NOT_REQUESTED,
        nullable=False,
    )
    version: Mapped[str] = mapped_column(String(40), default="report-v1", nullable=False)
    configuration: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    snapshot_schema_version: Mapped[str] = mapped_column(
        String(40), default="legacy-v1", nullable=False
    )
    source_report_id: Mapped[str | None] = mapped_column(
        ForeignKey("reports.id", ondelete="SET NULL"), index=True
    )
    approval_status: Mapped[str] = mapped_column(
        String(24), default="draft", nullable=False, index=True
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_by_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )


class Alert(TimestampMixin, Base):
    __tablename__ = "alerts"
    __table_args__ = (
        Index(
            "ix_alerts_org_fingerprint_created",
            "organization_id",
            "fingerprint",
            "created_at",
        ),
        Index("ix_alerts_org_resolved_created", "organization_id", "resolved_at", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    alert_type: Mapped[str] = mapped_column(String(80), nullable=False)
    severity: Mapped[AlertSeverity] = mapped_column(
        enum_type(AlertSeverity, "alert_severity"), nullable=False
    )
    channel_id: Mapped[str | None] = mapped_column(ForeignKey("channels.id", ondelete="SET NULL"))
    video_id: Mapped[str | None] = mapped_column(ForeignKey("videos.id", ondelete="SET NULL"))
    trigger_value: Mapped[str] = mapped_column(String(200), nullable=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    recommended_action: Mapped[str] = mapped_column(Text, nullable=False)
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    assigned_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AppSetting(TimestampMixin, Base):
    __tablename__ = "app_settings"
    __table_args__ = (UniqueConstraint("organization_id", "key", name="uq_setting_org_key"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    key: Mapped[str] = mapped_column(String(120), nullable=False)
    value: Mapped[Any] = mapped_column(JSON, nullable=False)
    is_sensitive: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    updated_by_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class QuotaUsage(TimestampMixin, Base):
    __tablename__ = "quota_usage"
    __table_args__ = (
        UniqueConstraint("usage_date", "endpoint", name="uq_quota_date_endpoint"),
        Index("ix_quota_usage_date", "usage_date"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    usage_date: Mapped[date] = mapped_column(Date, nullable=False)
    endpoint: Mapped[str] = mapped_column(String(120), nullable=False)
    units: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    request_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class YouTubeQuotaRequest(Base):
    """One official API request reservation and its eventual outcome."""

    __tablename__ = "youtube_quota_requests"
    __table_args__ = (
        Index("ix_youtube_quota_requests_usage_time", "usage_date", "requested_at"),
        Index("ix_youtube_quota_requests_job", "collection_job_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    usage_date: Mapped[date] = mapped_column(Date, nullable=False)
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    endpoint: Mapped[str] = mapped_column(String(120), nullable=False)
    units: Mapped[int] = mapped_column(Integer, nullable=False)
    channel_id: Mapped[str | None] = mapped_column(
        ForeignKey("channels.id", ondelete="SET NULL"), index=True
    )
    collection_job_id: Mapped[str | None] = mapped_column(
        ForeignKey("collection_jobs.id", ondelete="SET NULL")
    )
    requesting_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    request_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    success: Mapped[bool | None] = mapped_column(Boolean)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    response_status: Mapped[int | None] = mapped_column(Integer)
    failure_code: Mapped[str | None] = mapped_column(String(120))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OperationalLease(Base):
    """Recoverable database lease used for scheduler and collection ownership."""

    __tablename__ = "operational_leases"
    __table_args__ = (Index("ix_operational_leases_expires", "expires_at"),)

    lock_key: Mapped[str] = mapped_column(String(240), primary_key=True)
    owner_token: Mapped[str] = mapped_column(String(160), nullable=False)
    acquired_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    heartbeat_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)


class CircuitBreakerState(Base):
    """Persistent provider protection shared by every API and worker process."""

    __tablename__ = "circuit_breaker_states"

    breaker_key: Mapped[str] = mapped_column(String(120), primary_key=True)
    state: Mapped[str] = mapped_column(String(24), default="closed", nullable=False)
    reason: Mapped[str | None] = mapped_column(String(240))
    consecutive_failures: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    last_failure_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class OAuthCredential(TimestampMixin, Base):
    __tablename__ = "oauth_credentials"
    __table_args__ = (
        UniqueConstraint("organization_id", "provider", name="uq_oauth_org_provider"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    provider: Mapped[str] = mapped_column(String(80), nullable=False)
    encrypted_token_payload: Mapped[str] = mapped_column(Text, nullable=False)
    scopes: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_refreshed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    authorized_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        nullable=False,
    )


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_logs_org_created", "organization_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    actor_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    action: Mapped[str] = mapped_column(String(160), nullable=False)
    object_type: Mapped[str] = mapped_column(String(80), nullable=False)
    object_id: Mapped[str | None] = mapped_column(String(80))
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    correlation_id: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class EditorialNote(TimestampMixin, Base):
    __tablename__ = "editorial_notes"
    __table_args__ = (Index("ix_editorial_notes_object", "object_type", "object_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    object_type: Mapped[str] = mapped_column(String(80), nullable=False)
    object_id: Mapped[str] = mapped_column(String(80), nullable=False)
    author_user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    note: Mapped[str] = mapped_column(Text, nullable=False)
    mentioned_user_ids: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    action_owner_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ServiceHeartbeat(Base):
    __tablename__ = "service_heartbeats"

    service_name: Mapped[str] = mapped_column(String(80), primary_key=True)
    observed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
