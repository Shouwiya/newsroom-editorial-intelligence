from __future__ import annotations

import base64
import binascii
from datetime import date, datetime, time, timedelta
from typing import Annotated, Any, Generic, Literal, TypeVar
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.enums import (
    AlertSeverity,
    AvailabilityStatus,
    ChannelKind,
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


class StrictModel(BaseModel):
    # HTTP JSON represents enums and datetimes as strings. Unknown fields remain
    # forbidden while Pydantic performs its documented JSON decoding.
    model_config = ConfigDict(extra="forbid")


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")


ItemT = TypeVar("ItemT")


class Page(BaseModel, Generic[ItemT]):
    items: list[ItemT]
    next_cursor: str | None
    limit: int


class LoginRequest(StrictModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=1024)
    privacy_policy_accepted: bool = False

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        normalized = value.strip().lower()
        if "@" not in normalized:
            raise ValueError("Enter a valid email address.")
        return normalized


class UserPublic(ORMModel):
    id: str
    organization_id: str
    name: str
    email: str
    role: Role
    is_active: bool
    privacy_policy_accepted_at: datetime | None
    privacy_policy_version: str | None
    terms_accepted_at: datetime | None
    terms_version: str | None
    access_expires_at: datetime | None
    last_login_at: datetime | None


class LoginResponse(BaseModel):
    user: UserPublic
    csrf_token: str
    expires_in_seconds: int


class PasswordChange(StrictModel):
    current_password: str = Field(min_length=1, max_length=1024)
    new_password: str = Field(min_length=12, max_length=1024)


class PasswordReset(StrictModel):
    new_password: str = Field(min_length=12, max_length=1024)


class UserCreate(StrictModel):
    name: str = Field(min_length=1, max_length=160)
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=12, max_length=1024)
    role: Role

    @field_validator("name")
    @classmethod
    def normalize_user_name(cls, value: str) -> str:
        normalized = " ".join(value.split())
        if not normalized:
            raise ValueError("Enter a name.")
        return normalized

    @field_validator("email")
    @classmethod
    def normalize_user_email(cls, value: str) -> str:
        normalized = value.strip().lower()
        if "@" not in normalized:
            raise ValueError("Enter a valid email address.")
        return normalized


class UserRoleUpdate(StrictModel):
    role: Role | None = None
    is_active: bool | None = None


class TeamMemberPublic(ORMModel):
    id: str
    name: str
    email: str
    role: Role
    is_active: bool
    last_login_at: datetime | None
    created_at: datetime


class TeamMemberPage(StrictModel):
    items: list[TeamMemberPublic]
    next_cursor: str | None
    limit: int
    total: int


class InvitationCreate(StrictModel):
    name: str = Field(min_length=1, max_length=160)
    email: str = Field(min_length=3, max_length=320)
    role: Role

    @field_validator("name")
    @classmethod
    def normalize_invited_name(cls, value: str) -> str:
        normalized = " ".join(value.split())
        if not normalized:
            raise ValueError("Enter a name.")
        return normalized

    @field_validator("email")
    @classmethod
    def normalize_invited_email(cls, value: str) -> str:
        normalized = value.strip().lower()
        if "@" not in normalized:
            raise ValueError("Enter a valid email address.")
        return normalized


class InvitationTokenRequest(StrictModel):
    token: str = Field(min_length=32, max_length=512)


class InvitationAccept(InvitationTokenRequest):
    password: str = Field(min_length=12, max_length=1024)


class InvitationPublic(StrictModel):
    id: str
    name: str
    email: str
    role: Role
    status: Literal["pending", "expired", "revoked", "accepted"]
    expires_at: datetime
    created_at: datetime


class InvitationPage(StrictModel):
    items: list[InvitationPublic]
    total: int


class InvitationCreated(InvitationPublic):
    token: str


class InvitationInspection(StrictModel):
    status: Literal["valid", "expired", "revoked", "accepted"]
    organization_name: str | None = None
    name: str | None = None
    email: str | None = None
    role: Role | None = None
    expires_at: datetime | None = None


class InvitationAccepted(StrictModel):
    status: Literal["accepted"]
    email: str


class ChannelCreate(StrictModel):
    youtube_channel_id: str | None = Field(default=None, min_length=3, max_length=128)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    handle: str | None = Field(default=None, max_length=120)
    kind: ChannelKind = ChannelKind.COMPETITOR
    priority: PriorityTier = PriorityTier.STANDARD
    collection_frequency_minutes: int = Field(default=15, ge=15, le=1440)
    is_active: bool = True
    channel_reference: str | None = Field(default=None, min_length=2, max_length=500)
    competitor: bool | None = None
    priority_tier: str | None = Field(
        default=None, pattern="^(tier_1|tier_2|tier_3|high|standard|low)$"
    )
    active_monitoring: bool | None = None

    @model_validator(mode="after")
    def normalize_onboarding_contract(self) -> ChannelCreate:
        reference = (self.youtube_channel_id or self.channel_reference or "").strip()
        if not reference:
            raise ValueError("youtube_channel_id or channel_reference is required")
        if "youtube.com/" in reference:
            reference = reference.rstrip("/").rsplit("/", 1)[-1]
        self.youtube_channel_id = reference
        if self.name is None:
            self.name = reference.lstrip("@")
        if self.handle is None and reference.startswith("@"):
            self.handle = reference
        if self.competitor is not None:
            self.kind = ChannelKind.COMPETITOR if self.competitor else ChannelKind.OWNED
        if self.priority_tier:
            self.priority = {
                "tier_1": PriorityTier.HIGH,
                "tier_2": PriorityTier.STANDARD,
                "tier_3": PriorityTier.LOW,
                "high": PriorityTier.HIGH,
                "standard": PriorityTier.STANDARD,
                "low": PriorityTier.LOW,
            }[self.priority_tier]
        if self.active_monitoring is not None:
            self.is_active = self.active_monitoring
        return self


class ChannelUpdate(StrictModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    handle: str | None = Field(default=None, max_length=120)
    priority: PriorityTier | None = None
    collection_frequency_minutes: int | None = Field(default=None, ge=15, le=1440)
    is_active: bool | None = None


class ChannelRefreshRequest(StrictModel):
    provider: str = Field(default="auto", pattern="^(auto|demo|youtube_official)$")
    priority: str = Field(default="standard", pattern="^(low|standard|high)$")
    idempotency_key: str | None = Field(default=None, min_length=8, max_length=200)
    historical_lookback_hours: int | None = Field(default=None, ge=25, le=24 * 30)


class ChannelPublic(ORMModel):
    id: str
    organization_id: str
    youtube_channel_id: str
    name: str
    handle: str | None
    uploads_playlist_id: str | None
    kind: ChannelKind
    priority: PriorityTier
    collection_frequency_minutes: int
    is_active: bool
    last_successfully_refreshed_at: datetime | None
    freshness_status: FreshnessStatus
    synthetic: bool
    provenance: Provenance
    created_at: datetime
    updated_at: datetime


ProgramLanguage = Literal["en", "ur", "mixed", "other"]
Weekday = Literal[
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
]


class ProgramAliasInput(StrictModel):
    alias: str = Field(min_length=1, max_length=240)
    language: ProgramLanguage | None = None


class ProgramHostInput(StrictModel):
    name: str = Field(min_length=1, max_length=200)


class ProgramScheduleInput(StrictModel):
    broadcast_time: time
    broadcast_days: list[Weekday] = Field(min_length=1, max_length=7)
    effective_start: date | None = None
    effective_end: date | None = None
    expected_upload_start: time | None = None
    expected_upload_end: time | None = None
    timezone: str = Field(default="Asia/Karachi", min_length=1, max_length=64)
    notes: str | None = Field(default=None, max_length=2_000)

    @model_validator(mode="after")
    def validate_schedule(self) -> ProgramScheduleInput:
        if (
            self.effective_start
            and self.effective_end
            and self.effective_end < self.effective_start
        ):
            raise ValueError("effective_end cannot be before effective_start")
        if len(set(self.broadcast_days)) != len(self.broadcast_days):
            raise ValueError("broadcast_days cannot contain duplicates")
        try:
            ZoneInfo(self.timezone)
        except ZoneInfoNotFoundError as error:
            raise ValueError("timezone must be a valid IANA timezone") from error
        return self


class ProgramDurationInput(StrictModel):
    typical_duration_min_minutes: int | None = Field(default=None, ge=1, le=1440, strict=True)
    typical_duration_max_minutes: int | None = Field(default=None, ge=1, le=1440, strict=True)

    @model_validator(mode="after")
    def validate_duration_range(self) -> ProgramDurationInput:
        lower, upper = self.typical_duration_min_minutes, self.typical_duration_max_minutes
        if lower is not None and upper is not None and lower > upper:
            raise ValueError("Typical duration minimum cannot exceed maximum")
        return self


class ProgramCreate(ProgramDurationInput):
    channel_id: str = Field(min_length=1, max_length=36)
    canonical_name: str = Field(min_length=1, max_length=240)
    aliases: list[ProgramAliasInput] = Field(default_factory=list, max_length=100)
    hosts: list[ProgramHostInput] = Field(default_factory=list, max_length=50)
    schedules: list[ProgramScheduleInput] = Field(default_factory=list, max_length=50)
    official_youtube_playlist_id: str | None = Field(default=None, max_length=128)
    official_youtube_playlist_url: str | None = Field(default=None, max_length=2_048)
    is_active: bool = True
    notes: str | None = Field(default=None, max_length=10_000)


class ProgramUpdate(ProgramDurationInput):
    canonical_name: str | None = Field(default=None, min_length=1, max_length=240)
    aliases: list[ProgramAliasInput] | None = Field(default=None, max_length=100)
    hosts: list[ProgramHostInput] | None = Field(default=None, max_length=50)
    schedules: list[ProgramScheduleInput] | None = Field(default=None, max_length=50)
    official_youtube_playlist_id: str | None = Field(default=None, max_length=128)
    official_youtube_playlist_url: str | None = Field(default=None, max_length=2_048)
    is_active: bool | None = None
    notes: str | None = Field(default=None, max_length=10_000)


class ProgramAliasPublic(ORMModel):
    id: str
    alias: str
    language: str | None


class ProgramHostPublic(ORMModel):
    id: str
    name: str


class ProgramSchedulePublic(ORMModel):
    id: str
    broadcast_time: time
    broadcast_days: list[str]
    effective_start: date | None
    effective_end: date | None
    expected_upload_start: time | None
    expected_upload_end: time | None
    timezone: str
    notes: str | None


class ProgramPublic(ORMModel):
    id: str
    organization_id: str
    channel_id: str
    channel_name: str
    canonical_name: str
    official_youtube_playlist_id: str | None
    official_youtube_playlist_url: str | None
    typical_duration_min_minutes: int | None
    typical_duration_max_minutes: int | None
    is_active: bool
    notes: str | None
    created_by_id: str | None
    updated_by_id: str | None
    created_at: datetime
    updated_at: datetime
    aliases: list[ProgramAliasPublic]
    hosts: list[ProgramHostPublic]
    schedules: list[ProgramSchedulePublic]


class KnownProgramImportResult(StrictModel):
    created: list[ProgramPublic]
    skipped_existing: list[str]
    missing_channels: list[str]


class ProgramCandidateSample(StrictModel):
    video_id: str
    youtube_video_id: str
    title: str
    published_at: datetime
    source_url: str


class ProgramCandidatePublic(StrictModel):
    id: str
    channel_id: str
    channel_name: str
    likely_name: str
    likely_slot: time | None
    occurrence_count: int
    distinct_days: int
    first_seen_at: datetime
    last_seen_at: datetime
    method: Literal["repeated_exact_title_segment_v1"]
    sample_videos: list[ProgramCandidateSample]


class ProgramCandidateApproval(ProgramDurationInput):
    canonical_name: str | None = Field(default=None, min_length=1, max_length=240)
    aliases: list[ProgramAliasInput] = Field(default_factory=list, max_length=100)
    hosts: list[ProgramHostInput] = Field(default_factory=list, max_length=50)
    schedules: list[ProgramScheduleInput] | None = Field(default=None, max_length=50)
    official_youtube_playlist_id: str | None = Field(default=None, max_length=128)
    official_youtube_playlist_url: str | None = Field(default=None, max_length=2_048)
    is_active: bool = True
    notes: str | None = Field(default=None, max_length=10_000)


class ProgramMatchRuleCreate(StrictModel):
    rule_type: Literal["contains", "regex"]
    pattern: str = Field(min_length=2, max_length=500)
    is_active: bool = True


class ProgramMatchRulePublic(ORMModel):
    id: str
    program_id: str
    rule_type: str
    pattern: str
    is_active: bool
    created_by_id: str | None
    created_at: datetime


class PlaylistMembershipRecord(StrictModel):
    playlist_id: str = Field(min_length=10, max_length=128, pattern=r"^[A-Za-z0-9_-]+$")
    is_active: bool = True
    observed_at: datetime | None = None


class ManualProgramMatch(StrictModel):
    program_id: str | None = Field(default=None, max_length=36)
    note: str = Field(min_length=3, max_length=2_000)


class VideoProgramMatchPublic(StrictModel):
    id: str
    video_id: str
    program_id: str | None
    program_name: str | None
    method: str
    confidence: float
    evidence: dict[str, Any]
    review_status: str
    matched_at: datetime
    reviewed_by_id: str | None
    reviewed_at: datetime | None
    reviewer_note: str | None
    history: list[dict[str, Any]] = Field(default_factory=list)


class ProgramMatchingRunResult(StrictModel):
    evaluated: int
    changed: int
    matched: int
    unresolved: int


ReviewItemType = Literal[
    "unresolved_program_match",
    "ambiguous_live_event",
    "proposed_alias",
    "possible_program_name",
    "possible_host_change",
    "possible_slot_change",
    "outside_upload_window",
    "duplicate_full_program_candidate",
    "uncertain_upload_classification",
]


class ReviewItemCreate(StrictModel):
    item_type: ReviewItemType
    channel_id: str | None = Field(default=None, max_length=36)
    video_id: str | None = Field(default=None, max_length=36)
    program_id: str | None = Field(default=None, max_length=36)
    evidence: dict[str, Any] = Field(default_factory=dict)
    confidence: float | None = Field(default=None, ge=0, le=1)
    suggested_action: str = Field(min_length=3, max_length=2_000)
    proposed_changes: dict[str, Any] = Field(default_factory=dict)


class ReviewItemAction(StrictModel):
    action: Literal["approve", "reject", "edit_and_approve", "defer", "reopen"]
    note: str = Field(min_length=3, max_length=2_000)
    edited_proposal: dict[str, Any] = Field(default_factory=dict)


class ReviewItemHistoryPublic(StrictModel):
    id: str
    from_status: str | None
    to_status: str
    action: str
    actor_user_id: str | None
    note: str | None
    edited_proposal: dict[str, Any]
    created_at: datetime


class ReviewItemPublic(StrictModel):
    id: str
    item_type: str
    source: str
    channel_id: str | None
    channel_name: str | None
    video_id: str | None
    video_title: str | None
    program_id: str | None
    program_name: str | None
    evidence: dict[str, Any]
    confidence: float | None
    suggested_action: str
    proposed_changes: dict[str, Any]
    status: str
    reviewed_at: datetime | None
    reviewer_id: str | None
    reviewer_note: str | None
    created_at: datetime
    updated_at: datetime
    history: list[ReviewItemHistoryPublic]


class ReviewQueueSyncResult(StrictModel):
    evaluated_videos: int
    created: int
    updated: int
    resolved: int


class UploadClassificationRuleCreate(StrictModel):
    classification: Literal["clip", "full_program", "excluded"]
    evidence_type: Literal["title_contains", "title_regex", "playlist"]
    pattern: str = Field(min_length=2, max_length=500)
    is_active: bool = True


class UploadClassificationRulePublic(ORMModel):
    id: str
    program_id: str
    classification: str
    evidence_type: str
    pattern: str
    is_active: bool
    created_by_id: str | None
    created_at: datetime


class ManualUploadClassification(StrictModel):
    classification: Literal["clip", "full_program", "unknown", "excluded"]
    note: str = Field(min_length=3, max_length=2_000)


class VideoUploadClassificationPublic(StrictModel):
    id: str
    video_id: str
    program_id: str | None
    program_name: str | None
    classification: str
    method: str
    confidence: float
    evidence: dict[str, Any]
    review_status: str
    classified_at: datetime
    reviewed_by_id: str | None
    reviewed_at: datetime | None
    reviewer_note: str | None
    history: list[dict[str, Any]] = Field(default_factory=list)


class SnapshotPublic(ORMModel):
    id: str
    observed_at: datetime
    view_count: int | None
    like_count: int | None
    comment_count: int | None
    concurrent_viewer_count: int | None
    source: Provenance
    validity_status: str
    estimated: bool


class MetricPublic(ORMModel):
    calculated_at: datetime
    video_age_hours: float
    lifetime_views_per_hour: float
    recent_view_velocity: float | None
    view_acceleration: float | None
    public_engagement_rate: float | None
    performance_percentile: float | None
    expected_views: float | None
    actual_vs_expected_ratio: float | None
    outlier_score: float | None
    momentum_status: MomentumStatus
    confidence: str
    model_version: str
    explanation: dict[str, Any]


class VideoPublic(ORMModel):
    id: str
    channel_id: str
    youtube_video_id: str
    title: str
    description: str
    tags: list[str]
    category_id: str | None
    category_label: str | None
    published_at: datetime
    duration_seconds: int | None
    thumbnails: dict[str, Any]
    video_type: VideoType
    live_status: str | None
    event_state: EventState
    event_type_source: EventTypeSource
    event_type_review_required: bool
    event_type_established_at: datetime | None
    event_type_confirmed_by_id: str | None
    event_type_confirmed_at: datetime | None
    event_type_confirmation_note: str | None
    language: str | None
    availability_status: AvailabilityStatus
    last_metadata_refresh_at: datetime | None
    synthetic: bool
    provenance: Provenance
    created_at: datetime
    updated_at: datetime


class EventClassificationUpdate(StrictModel):
    video_type: VideoType
    note: str | None = Field(default=None, max_length=2_000)

    @model_validator(mode="after")
    def validate_event_type(self) -> EventClassificationUpdate:
        if self.video_type not in {
            VideoType.LIVESTREAM,
            VideoType.PREMIERE,
            VideoType.LIVE_EVENT_UNCONFIRMED,
        }:
            raise ValueError(
                "Event confirmation accepts livestream, premiere, or live_event_unconfirmed."
            )
        if self.note is not None:
            self.note = self.note.strip() or None
        return self


class EditorialNoteCreate(StrictModel):
    note: str = Field(min_length=1, max_length=10_000)
    mentioned_user_ids: list[str] = Field(default_factory=list, max_length=50)
    action_owner_id: str | None = Field(default=None, min_length=1, max_length=36)
    deadline: datetime | None = None

    @field_validator("note")
    @classmethod
    def normalize_note(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Note text cannot be empty.")
        return normalized

    @field_validator("mentioned_user_ids")
    @classmethod
    def normalize_mentioned_users(cls, values: list[str]) -> list[str]:
        return list(dict.fromkeys(value.strip() for value in values if value.strip()))

    @field_validator("deadline")
    @classmethod
    def require_aware_deadline(cls, value: datetime | None) -> datetime | None:
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("Deadline must include a timezone.")
        return value


class EditorialNoteUpdate(StrictModel):
    completed: bool | None = None
    action_owner_id: str | None = Field(default=None, min_length=1, max_length=36)
    deadline: datetime | None = None

    @field_validator("deadline")
    @classmethod
    def require_aware_deadline(cls, value: datetime | None) -> datetime | None:
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("Deadline must include a timezone.")
        return value

    @model_validator(mode="after")
    def require_change(self) -> EditorialNoteUpdate:
        if not self.model_fields_set:
            raise ValueError("At least one note field must be supplied.")
        if "completed" in self.model_fields_set and self.completed is None:
            raise ValueError("completed must be true or false.")
        return self


class EditorialNoteUserPublic(BaseModel):
    id: str
    name: str


class EditorialNotePublic(BaseModel):
    id: str
    video_id: str
    author: EditorialNoteUserPublic
    note: str
    mentioned_user_ids: list[str]
    action_owner: EditorialNoteUserPublic | None
    deadline: datetime | None
    completed_at: datetime | None
    completion_state: Literal["open", "completed"]
    created_at: datetime
    updated_at: datetime


class TopicCreate(StrictModel):
    canonical_label: str = Field(min_length=2, max_length=240)
    alternate_labels: list[str] = Field(default_factory=list, max_length=50)
    named_entities: list[str] = Field(default_factory=list, max_length=50)
    language: str = Field(default="und", min_length=2, max_length=24)


class TopicPublic(ORMModel):
    id: str
    organization_id: str
    canonical_label: str
    alternate_labels: list[str]
    named_entities: list[str]
    language: str
    active_from: datetime | None
    active_until: datetime | None
    created_at: datetime
    updated_at: datetime


class CollectRequest(StrictModel):
    channel_id: str
    provider: str = Field(default="auto", pattern="^(auto|demo|youtube_official)$")
    priority: str = Field(default="standard", pattern="^(low|standard|high)$")
    idempotency_key: str | None = Field(default=None, min_length=8, max_length=200)


class ManualImportRow(StrictModel):
    youtube_video_id: str = Field(min_length=3, max_length=64)
    channel_youtube_id: str = Field(min_length=3, max_length=128)
    channel_name: str = Field(min_length=1, max_length=200)
    title: str = Field(min_length=1, max_length=500)
    published_at: datetime
    view_count: int = Field(ge=0)
    like_count: int | None = Field(default=None, ge=0)
    comment_count: int | None = Field(default=None, ge=0)
    description: str = Field(default="", max_length=100_000)
    duration_seconds: int | None = Field(default=None, ge=0)
    tags: list[
        Annotated[
            str,
            StringConstraints(strip_whitespace=True, min_length=1, max_length=100),
        ]
    ] = Field(default_factory=list, max_length=100)


class ManualImportRequest(StrictModel):
    rows: list[ManualImportRow] = Field(min_length=1, max_length=10_000)
    idempotency_key: str = Field(min_length=8, max_length=200)


class JobPublic(ORMModel):
    id: str
    organization_id: str
    channel_id: str | None
    job_type: str
    idempotency_key: str
    status: JobStatus
    started_at: datetime | None
    finished_at: datetime | None
    attempts: int
    endpoint_usage: dict[str, int]
    quota_consumed: int
    records_created: int
    records_updated: int
    error_summary: str | None
    correlation_id: str
    result: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class RecommendationGenerate(StrictModel):
    topic_id: str | None = None
    topic: str | None = Field(default=None, min_length=2, max_length=240)
    target_channel_id: str | None = None
    verified_facts: list[str] | str
    editorial_angle: str | None = Field(default=None, max_length=500)
    preferred_format: str | None = Field(default=None, max_length=80)
    requested_outputs: list[str] = Field(
        default_factory=lambda: [
            "title_directions",
            "thumbnail_brief",
            "publication_window",
        ],
        max_length=20,
    )

    @field_validator("verified_facts", mode="before")
    @classmethod
    def non_empty_facts(cls, values: object) -> list[str]:
        if isinstance(values, str):
            values = values.splitlines()
        if not isinstance(values, list):
            raise ValueError("verified_facts must be a list or newline-delimited text")
        cleaned = [value.strip() for value in values if value.strip()]
        if not cleaned:
            raise ValueError("At least one non-empty verified fact is required.")
        return cleaned

    @field_validator("requested_outputs")
    @classmethod
    def supported_outputs(cls, values: list[str]) -> list[str]:
        supported = {
            "title_directions",
            "thumbnail_brief",
            "publication_window",
        }
        normalized = list(dict.fromkeys(value.strip() for value in values if value.strip()))
        unsupported = sorted(set(normalized) - supported)
        if unsupported:
            raise ValueError("Unsupported requested output: " + ", ".join(unsupported))
        return normalized


class RecommendationAssign(StrictModel):
    user_id: str
    note: str | None = Field(default=None, max_length=2_000)


class RecommendationLinkVideo(StrictModel):
    video_id: str
    adopted_elements: list[str] = Field(default_factory=list, max_length=20)


class RecommendationDecision(StrictModel):
    note: str | None = Field(default=None, max_length=2_000)


class RecommendationPublic(ORMModel):
    id: str
    organization_id: str
    target_channel_id: str | None
    topic_id: str | None
    recommendation_type: str
    generated_at: datetime
    valid_until: datetime
    evidence: dict[str, Any]
    suggested_action: str
    suggested_titles: list[dict[str, Any]]
    thumbnail_direction: str
    format_recommendation: str
    suggested_publication_window: str
    confidence: str
    expected_range: str
    model_version: str
    status: RecommendationStatus
    assigned_user_id: str | None
    linked_video_id: str | None
    human_notes: str | None
    accepted_at: datetime | None
    rejected_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ReportGenerate(StrictModel):
    report_type: str = Field(pattern="^(daily|48_hour|weekly|custom|slot)$")
    coverage_start: datetime | None = None
    coverage_end: datetime | None = None
    report_date: date | None = None
    broadcast_slot: time | None = None
    channel_ids: list[str] = Field(default_factory=list, max_length=100)
    checkpoint: str = Field(default="current", pattern="^(current|6h|12h|24h|48h)$")

    @model_validator(mode="after")
    def validate_report_window(self) -> ReportGenerate:
        if len(set(self.channel_ids)) != len(self.channel_ids):
            raise ValueError("channel_ids cannot contain duplicates")
        if self.report_type == "custom":
            if self.coverage_start is None or self.coverage_end is None:
                raise ValueError("custom reports require coverage_start and coverage_end")
            if self.coverage_start >= self.coverage_end:
                raise ValueError("coverage_start must be before coverage_end")
            if self.coverage_end - self.coverage_start > timedelta(days=31):
                raise ValueError("custom report windows cannot exceed 31 days")
        elif self.coverage_start is not None:
            raise ValueError("coverage_start is only valid for custom reports")
        if self.report_type == "slot":
            if self.report_date is None or self.broadcast_slot is None:
                raise ValueError("slot reports require report_date and broadcast_slot")
        elif self.report_date is not None or self.broadcast_slot is not None:
            raise ValueError("report_date and broadcast_slot are only valid for slot reports")
        return self


class ReportApproval(StrictModel):
    action: str = Field(pattern="^(approve|reopen)$")
    note: str | None = Field(default=None, max_length=2_000)


class ReportDeliver(StrictModel):
    recipients: list[str] = Field(min_length=1, max_length=50)

    @field_validator("recipients")
    @classmethod
    def validate_recipients(cls, values: list[str]) -> list[str]:
        normalized = sorted({value.strip().lower() for value in values if value.strip()})
        invalid = any(
            len(value) > 320
            or value.count("@") != 1
            or any(character.isspace() or ord(character) < 32 for character in value)
            or not all(value.split("@", 1))
            for value in normalized
        )
        if not normalized or invalid:
            raise ValueError("Every recipient must be a valid email address.")
        return normalized


class ReportPublic(ORMModel):
    id: str
    organization_id: str
    report_type: str
    coverage_start: datetime
    coverage_end: datetime
    generated_at: datetime
    html_location: str | None
    pdf_location: str | None
    content: dict[str, Any]
    data_freshness: dict[str, Any]
    status: ReportStatus
    recipients: list[str]
    delivery_status: str
    version: str
    configuration: dict[str, Any]
    snapshot_schema_version: str
    source_report_id: str | None
    approval_status: str
    approved_at: datetime | None
    approved_by_id: str | None
    created_at: datetime
    updated_at: datetime


class AlertCreate(StrictModel):
    alert_type: str = Field(min_length=2, max_length=80)
    severity: AlertSeverity
    channel_id: str | None = None
    video_id: str | None = None
    trigger_value: str = Field(min_length=1, max_length=200)
    evidence: dict[str, Any]
    recommended_action: str = Field(min_length=1, max_length=2_000)


class AlertAction(StrictModel):
    assigned_user_id: str | None = None


class AlertPublic(ORMModel):
    id: str
    organization_id: str
    alert_type: str
    severity: AlertSeverity
    channel_id: str | None
    video_id: str | None
    trigger_value: str
    evidence: dict[str, Any]
    recommended_action: str
    acknowledged_at: datetime | None
    assigned_user_id: str | None
    resolved_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ComplianceSettingsUpdate(StrictModel):
    accepted: bool | None = None
    compliance_review_reference: str | None = Field(default=None, max_length=500)
    metadata_refresh_days: int | None = Field(default=None, ge=1, le=30)
    public_statistics_retention_days: int | None = Field(default=None, ge=1, le=30)
    owned_statistics_retention_days: int | None = Field(default=None, ge=30, le=3650)


class SettingsUpdate(StrictModel):
    organization_name: str | None = Field(default=None, min_length=1, max_length=160)
    default_appearance: Literal["light", "dark"] | None = None
    branding_accent: str | None = Field(
        default=None,
        pattern=r"^#[0-9A-Fa-f]{6}$",
    )
    branding_logo_data_url: str | None = Field(default=None, max_length=350_000)
    remove_branding_logo: bool | None = None
    automatic_channel_refresh_enabled: bool | None = None
    timezone: str | None = Field(default=None, min_length=2, max_length=64)
    daily_report_hour: int | None = Field(default=None, ge=0, le=23)
    daily_report_minute: int | None = Field(default=None, ge=0, le=59)
    reporting_time: str | None = Field(default=None, pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    report_frequency: str | None = Field(
        default=None, pattern="^(daily|48_hour|daily_and_48_hour)$"
    )
    alert_sensitivity: str | None = Field(default=None, pattern="^(low|standard|high)$")
    ml_provider: str | None = Field(default=None, pattern="^(deterministic_local|disabled|hosted)$")
    branding_name: str | None = Field(default=None, min_length=1, max_length=80)
    compliance_review_reference: str | None = Field(default=None, max_length=500)
    metadata_retention_days: int | None = Field(default=None, ge=1, le=30)
    public_statistics_retention_days: int | None = Field(default=None, ge=1, le=30)
    owned_statistics_retention_days: int | None = Field(default=None, ge=30, le=3650)
    compliance: ComplianceSettingsUpdate | None = None

    @field_validator("organization_name", "branding_name", mode="before")
    @classmethod
    def normalize_organization_identity(cls, value: Any) -> Any:
        if value is None or not isinstance(value, str):
            return value
        normalized = " ".join(value.split())
        if not normalized:
            raise ValueError("organization identity fields must not be blank")
        return normalized

    @field_validator("branding_accent", mode="before")
    @classmethod
    def normalize_branding_accent(cls, value: Any) -> Any:
        if value is None or not isinstance(value, str):
            return value
        return value.strip().upper()

    @field_validator("branding_logo_data_url")
    @classmethod
    def validate_branding_logo_data_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        prefix, separator, payload = value.partition(",")
        supported_prefixes = {
            "data:image/png;base64": "image/png",
            "data:image/jpeg;base64": "image/jpeg",
            "data:image/webp;base64": "image/webp",
        }
        media_type = supported_prefixes.get(prefix.lower())
        if not separator or media_type is None or not payload:
            raise ValueError("organization logo must be a PNG, JPEG, or WebP data URL")
        try:
            decoded = base64.b64decode(payload, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ValueError("organization logo contains invalid base64 data") from exc
        if not decoded or len(decoded) > 256 * 1024:
            raise ValueError("organization logo must be no larger than 256 KiB")
        valid_signature = (
            (media_type == "image/png" and decoded.startswith(b"\x89PNG\r\n\x1a\n"))
            or (media_type == "image/jpeg" and decoded.startswith(b"\xff\xd8\xff"))
            or (
                media_type == "image/webp"
                and decoded.startswith(b"RIFF")
                and decoded[8:12] == b"WEBP"
            )
        )
        if not valid_signature:
            raise ValueError("organization logo content does not match its declared image type")
        canonical_payload = base64.b64encode(decoded).decode("ascii")
        return f"data:{media_type};base64,{canonical_payload}"

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        try:
            ZoneInfo(normalized)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("timezone must be a valid IANA timezone") from exc
        return normalized


class ModelTrainRequest(StrictModel):
    target: str = Field(pattern="^(views_6h|views_24h|views_48h|views_7d)$")
