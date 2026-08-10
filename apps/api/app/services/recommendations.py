from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.enums import ChannelKind, Provenance, RecommendationStatus
from app.errors import AppError, NotFoundError
from app.models import (
    Channel,
    DerivedVideoMetric,
    Recommendation,
    RecommendationOutcome,
    Topic,
    User,
    Video,
    VideoTopic,
)
from app.services.collection import organization_live_derivation_allowed


def _metric_provenance(metric: DerivedVideoMetric, video: Video) -> Provenance:
    source = metric.explanation.get("source")
    try:
        return Provenance(source) if isinstance(source, str) else video.provenance
    except (TypeError, ValueError):
        return video.provenance


def _recommendation_candidates(
    session: Session,
    *,
    settings: Settings,
    organization_id: str,
    topic_id: str | None,
) -> list[tuple[Video, DerivedVideoMetric, Channel]]:
    statement = (
        select(Video, DerivedVideoMetric, Channel)
        .join(Channel, Channel.id == Video.channel_id)
        .join(DerivedVideoMetric, DerivedVideoMetric.video_id == Video.id)
        .where(Channel.organization_id == organization_id)
        .order_by(
            DerivedVideoMetric.calculated_at.desc(),
            DerivedVideoMetric.recent_view_velocity.desc(),
            Video.id,
        )
    )
    if topic_id is not None:
        statement = statement.join(VideoTopic, VideoTopic.video_id == Video.id).where(
            VideoTopic.topic_id == topic_id
        )
    rows = session.execute(statement.limit(250)).all()
    latest_by_video: dict[str, tuple[Video, DerivedVideoMetric, Channel]] = {}
    for video, metric, channel in rows:
        if not organization_live_derivation_allowed(
            session,
            organization_id=organization_id,
            provenance=_metric_provenance(metric, video),
            settings=settings,
        ):
            continue
        latest_by_video.setdefault(video.id, (video, metric, channel))
    return list(latest_by_video.values())


def generate_recommendation(
    session: Session,
    *,
    settings: Settings,
    organization_id: str,
    topic_id: str | None,
    target_channel_id: str | None,
    verified_facts: list[str],
    editorial_angle: str | None,
    preferred_format: str | None = None,
    requested_outputs: list[str] | None = None,
    commit: bool = True,
) -> Recommendation:
    topic: Topic | None = None
    if topic_id:
        topic = session.scalar(
            select(Topic).where(Topic.id == topic_id, Topic.organization_id == organization_id)
        )
        if topic is None:
            raise NotFoundError("Topic", topic_id)
    if target_channel_id:
        target = session.scalar(
            select(Channel).where(
                Channel.id == target_channel_id,
                Channel.organization_id == organization_id,
            )
        )
        if target is None:
            raise NotFoundError("Channel", target_channel_id)
        if target.kind != ChannelKind.OWNED:
            raise AppError(
                "target_channel_not_owned",
                "Recommendations can target only an owned newsroom channel.",
                status_code=409,
            )

    candidates = _recommendation_candidates(
        session,
        settings=settings,
        organization_id=organization_id,
        topic_id=topic_id,
    )
    if not candidates:
        raise AppError(
            "insufficient_evidence",
            "No policy-permitted calculated evidence is available for this recommendation.",
            status_code=409,
            details={
                "live_youtube_derivation_permitted": (settings.live_youtube_derivation_permitted),
                "accepted_sources": [
                    Provenance.DEMO.value,
                    Provenance.MANUAL.value,
                ],
                "youtube_api_data_requires_review_acceptance": True,
            },
        )

    ranked = sorted(
        candidates,
        key=lambda row: (
            row[1].recent_view_velocity
            if row[1].recent_view_velocity is not None
            else row[1].lifetime_views_per_hour,
            row[0].id,
        ),
        reverse=True,
    )
    examples = ranked[:5]
    channel_count = len({channel.id for _, _, channel in candidates})
    high_momentum_count = sum(
        metric.momentum_status.value in {"accelerating", "breakout", "emerging"}
        for _, metric, _ in candidates
    )
    velocities = [
        metric.recent_view_velocity
        for _, metric, _ in candidates
        if metric.recent_view_velocity is not None
    ]
    median_velocity = sorted(velocities)[len(velocities) // 2] if velocities else None
    topic_label = topic.canonical_label if topic else "the verified development"
    normalized_angle = editorial_angle.strip() if editorial_angle else None
    requested = set(
        requested_outputs
        if requested_outputs is not None
        else ["title_directions", "thumbnail_brief", "publication_window"]
    )
    primary_fact = verified_facts[0].strip().rstrip(".")
    title_fact = primary_fact[:110].rstrip()
    if len(primary_fact) > len(title_fact):
        title_fact += "…"

    if channel_count >= 5:
        recommendation_type = "differentiation"
        action = (
            f"Coverage of {topic_label} is saturated across the monitored set. "
            "Publish only with a verified consequence-led explainer or a clearly "
            "distinct service angle."
        )
        format_recommendation = "concise explainer"
        timing = "Within 90 minutes if the distinct angle is reportable; otherwise hold."
    else:
        recommendation_type = "editorial_opportunity"
        action = (
            f"Prepare a verified explainer on {topic_label}, using the supplied facts "
            "and avoiding unsupported urgency."
        )
        format_recommendation = "breaking update followed by explainer"
        timing = "Review for publication within the next 90 minutes."
    if normalized_angle:
        action += f" Use the editor-supplied angle: {normalized_angle}."
    if preferred_format:
        format_recommendation = preferred_format.strip()

    confidence = (
        "high"
        if len(candidates) >= 10 and channel_count >= 4
        else "medium"
        if len(candidates) >= 3
        else "low"
    )
    evidence_examples: list[dict[str, Any]] = [
        {
            "video_id": video.id,
            "youtube_video_id": video.youtube_video_id,
            "title": video.title,
            "channel_id": channel.id,
            "channel_name": channel.name,
            "provenance": _metric_provenance(metric, video).value,
            "observed_at": metric.calculated_at.isoformat(),
            "recent_view_velocity": metric.recent_view_velocity,
            "channel_relative_ratio": metric.actual_vs_expected_ratio,
            "momentum": metric.momentum_status.value,
            "confidence": metric.confidence,
        }
        for video, metric, channel in examples
    ]
    evidence = {
        "what_is_happening": (
            f"{high_momentum_count} of {len(candidates)} evidence videos are in an "
            "emerging, accelerating, or breakout state."
        ),
        "why_it_matters": (
            "The monitored evidence indicates active audience attention, but it does "
            "not reveal competitor CTR, retention, watch time, or causality."
        ),
        "verified_facts": verified_facts,
        "editorial_angle": editorial_angle,
        "preferred_format": preferred_format,
        "requested_outputs": sorted(requested),
        "sample": {
            "video_count": len(candidates),
            "channel_count": channel_count,
            "median_recent_views_per_hour": median_velocity,
        },
        "examples": evidence_examples,
        "calculation": "deterministic-v1; no language model used",
        "risks_and_limitations": [
            "Public engagement and view snapshots do not measure viewer satisfaction.",
            "Correlations in title, timing, or format are not proof of causation.",
            "All factual claims must be independently verified by newsroom editors.",
            "Competitor impressions, CTR, retention, and watch time are unavailable.",
        ],
        "success_measurement": (
            "Evaluate the linked owned-channel upload at 6, 24, and 48 hours using "
            "channel-relative performance; add authorized CTR only when connected."
        ),
    }
    suggested_titles = (
        [
            {
                "title": (
                    f"{topic_label}: {normalized_angle}"[:160]
                    if normalized_angle
                    else f"What {topic_label} changes: {title_fact}"[:160]
                ),
                "pattern": (
                    "editor-supplied angle grounded in a verified fact"
                    if normalized_angle
                    else "consequence-led explainer grounded in a verified fact"
                ),
                "evidence_video_ids": [example["video_id"] for example in evidence_examples],
                "risk": "Review for ambiguity and ensure every implication is supported.",
            },
            {
                "title": f"{topic_label}: the verified facts and what happens next"[:160],
                "pattern": "fact-first service headline",
                "evidence_video_ids": [example["video_id"] for example in evidence_examples],
                "risk": "Use only if 'what happens next' is supported by reporting.",
            },
        ]
        if "title_directions" in requested
        else []
    )
    thumbnail_direction = (
        "Use one attributable subject or scene, minimal factual text, and a layout "
        "distinct from the cited competitors. Do not alter competitor thumbnails."
        if "thumbnail_brief" in requested
        else "Not requested."
    )
    publication_window = timing if "publication_window" in requested else "Not requested."
    recommendation = Recommendation(
        organization_id=organization_id,
        target_channel_id=target_channel_id,
        topic_id=topic_id,
        recommendation_type=recommendation_type,
        valid_until=datetime.now(UTC) + timedelta(minutes=90),
        evidence=evidence,
        suggested_action=action,
        suggested_titles=suggested_titles,
        thumbnail_direction=thumbnail_direction,
        format_recommendation=format_recommendation,
        suggested_publication_window=publication_window,
        confidence=confidence,
        expected_range=(
            "Directionally positive versus the channel baseline; quantify a percentile "
            "range only after at least five comparable owned-channel videos exist."
        ),
        model_version="deterministic-v1",
    )
    session.add(recommendation)
    session.flush()
    if commit:
        session.commit()
    session.refresh(recommendation)
    return recommendation


def get_recommendation(
    session: Session, organization_id: str, recommendation_id: str
) -> Recommendation:
    recommendation = session.scalar(
        select(Recommendation).where(
            Recommendation.id == recommendation_id,
            Recommendation.organization_id == organization_id,
        )
    )
    if recommendation is None:
        raise NotFoundError("Recommendation", recommendation_id)
    return recommendation


def decide_recommendation(
    session: Session,
    *,
    recommendation: Recommendation,
    decision: str,
    note: str | None,
    commit: bool = True,
) -> Recommendation:
    now = datetime.now(UTC)
    if recommendation.status not in {
        RecommendationStatus.RECOMMENDED,
        RecommendationStatus.ACCEPTED,
    }:
        raise AppError(
            "invalid_recommendation_transition",
            f"Cannot {decision} a recommendation in '{recommendation.status.value}' state.",
            status_code=409,
        )
    if decision == "accept":
        recommendation.status = RecommendationStatus.ACCEPTED
        recommendation.accepted_at = now
    elif decision == "reject":
        recommendation.status = RecommendationStatus.REJECTED
        recommendation.rejected_at = now
    else:
        raise ValueError("decision must be accept or reject")
    if note:
        recommendation.human_notes = note
    session.flush()
    if commit:
        session.commit()
    session.refresh(recommendation)
    return recommendation


def assign_recommendation(
    session: Session,
    *,
    recommendation: Recommendation,
    organization_id: str,
    user_id: str,
    note: str | None,
    commit: bool = True,
) -> Recommendation:
    assignee = session.scalar(
        select(User).where(
            User.id == user_id,
            User.organization_id == organization_id,
            User.is_active.is_(True),
        )
    )
    if assignee is None:
        raise NotFoundError("User", user_id)
    recommendation.assigned_user_id = assignee.id
    if note:
        recommendation.human_notes = note
    session.flush()
    if commit:
        session.commit()
    session.refresh(recommendation)
    return recommendation


def link_recommendation_video(
    session: Session,
    *,
    recommendation: Recommendation,
    organization_id: str,
    video_id: str,
    adopted_elements: list[str],
    commit: bool = True,
) -> Recommendation:
    row = session.execute(
        select(Video, Channel)
        .join(Channel, Channel.id == Video.channel_id)
        .where(Video.id == video_id, Channel.organization_id == organization_id)
    ).one_or_none()
    if row is None:
        raise NotFoundError("Video", video_id)
    video, channel = row
    if channel.kind != ChannelKind.OWNED:
        raise AppError(
            "published_video_not_owned",
            "Recommendation outcomes can link only an owned newsroom video.",
            status_code=409,
        )
    if recommendation.status not in {
        RecommendationStatus.ACCEPTED,
        RecommendationStatus.IN_PRODUCTION,
    }:
        raise AppError(
            "invalid_recommendation_transition",
            "Accept the recommendation before linking a published video.",
            status_code=409,
        )
    recommendation.linked_video_id = video.id
    recommendation.status = RecommendationStatus.PUBLISHED
    outcome = session.scalar(
        select(RecommendationOutcome).where(
            RecommendationOutcome.recommendation_id == recommendation.id
        )
    )
    if outcome is None:
        session.add(
            RecommendationOutcome(
                recommendation_id=recommendation.id,
                published_video_id=video.id,
                adopted_elements=adopted_elements,
            )
        )
    else:
        outcome.published_video_id = video.id
        outcome.adopted_elements = adopted_elements
    session.flush()
    if commit:
        session.commit()
    session.refresh(recommendation)
    return recommendation
