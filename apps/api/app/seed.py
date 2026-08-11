from __future__ import annotations

from datetime import timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, selectinload

from app.config import Settings
from app.enums import ChannelKind, PriorityTier, Provenance, Role
from app.models import (
    Channel,
    DerivedVideoMetric,
    Organization,
    User,
    Video,
    VideoStatisticSnapshot,
)
from app.providers.demo import DemoProvider
from app.security import hash_password
from app.services.collection import _store_metric, collect_channel, floor_collection_window
from app.services.recommendations import generate_recommendation
from app.services.reports import generate_report
from app.youtube_policy import organization_youtube_derivation_allowed

DEMO_ORG_SLUG = "gnn-demo"
DEMO_ADMIN_EMAIL = "admin@demo.gnn.local"
DEMO_ADMIN_PASSWORD = "DemoPassword!123"


def _organization(session: Session, settings: Settings) -> Organization:
    slug = DEMO_ORG_SLUG if settings.demo_mode else "gourmet-news-network"
    organization = session.scalar(select(Organization).where(Organization.slug == slug))
    if organization is None:
        organization = Organization(
            name=("GNN Synthetic Demo Workspace" if settings.demo_mode else "Gourmet News Network"),
            slug=slug,
            timezone=settings.timezone,
            reporting_schedule={
                "daily_hour": settings.daily_report_hour,
                "daily_minute": settings.daily_report_minute,
            },
            branding={"name": "GNN", "synthetic_demo": settings.demo_mode},
        )
        session.add(organization)
        session.flush()
    return organization


def _create_user(
    session: Session,
    organization: Organization,
    *,
    name: str,
    email: str,
    password: str,
    role: Role,
) -> User:
    user = session.scalar(select(User).where(User.email == email))
    if user is not None and user.organization_id != organization.id:
        raise RuntimeError("Bootstrap sign-in email already belongs to a different organization.")
    if user is None:
        user = User(
            organization_id=organization.id,
            name=name,
            email=email,
            password_hash=hash_password(password),
            role=role,
        )
        session.add(user)
        session.flush()
    return user


async def seed_database(session: Session, settings: Settings) -> None:
    """Seed only explicitly authorized bootstrap data; synthetic data requires DEMO_MODE."""
    if not settings.demo_mode:
        if settings.bootstrap_admin_email and settings.bootstrap_admin_password:
            organization = _organization(session, settings)
            _create_user(
                session,
                organization,
                name="GNN Administrator",
                email=settings.bootstrap_admin_email.lower(),
                password=settings.bootstrap_admin_password,
                role=Role.ADMINISTRATOR,
            )
            session.commit()
        return

    organization = _organization(session, settings)
    existing_channels = int(
        session.scalar(
            select(func.count(Channel.id)).where(Channel.organization_id == organization.id)
        )
        or 0
    )
    demo_admin_email = (
        settings.bootstrap_admin_email
        if settings.bootstrap_admin_email and settings.bootstrap_admin_password
        else DEMO_ADMIN_EMAIL
    )
    demo_admin_password = (
        settings.bootstrap_admin_password
        if settings.bootstrap_admin_email and settings.bootstrap_admin_password
        else DEMO_ADMIN_PASSWORD
    )
    _create_user(
        session,
        organization,
        name="Demo Administrator",
        email=demo_admin_email.lower(),
        password=demo_admin_password,
        role=Role.ADMINISTRATOR,
    )
    _create_user(
        session,
        organization,
        name="Demo Editor",
        email="editor@demo.gnn.local",
        password=DEMO_ADMIN_PASSWORD,
        role=Role.EDITOR,
    )
    _create_user(
        session,
        organization,
        name="Demo Executive",
        email="executive@demo.gnn.local",
        password=DEMO_ADMIN_PASSWORD,
        role=Role.EXECUTIVE,
    )
    session.commit()
    if existing_channels:
        return

    provider = DemoProvider(enabled=True)
    for index in range(1, 5):
        channel = Channel(
            organization_id=organization.id,
            youtube_channel_id=f"DEMO_CHANNEL_{index:02d}",
            name=f"Synthetic competitor {index}",
            kind=ChannelKind.COMPETITOR,
            priority=PriorityTier.HIGH if index <= 2 else PriorityTier.STANDARD,
            synthetic=True,
            provenance=Provenance.DEMO,
        )
        session.add(channel)
        session.flush()
        await collect_channel(
            session,
            settings=settings,
            channel=channel,
            provider=provider,
            idempotency_key=f"demo-initial-collection-{index}",
            correlation_id=f"00000000-0000-0000-0000-{index:012d}",
        )

    videos = (
        session.scalars(
            select(Video)
            .join(Channel)
            .where(Channel.organization_id == organization.id)
            .options(selectinload(Video.snapshots))
        )
        .unique()
        .all()
    )
    for video in videos:
        if not video.snapshots:
            continue
        latest = max(video.snapshots, key=lambda item: item.observed_at)
        earlier_time = latest.observed_at - timedelta(hours=1)
        earlier = VideoStatisticSnapshot(
            video_id=video.id,
            observed_at=earlier_time,
            observation_window_start=floor_collection_window(earlier_time),
            view_count=max(0, int((latest.view_count or 0) * 0.68)),
            like_count=(
                max(0, int(latest.like_count * 0.70)) if latest.like_count is not None else None
            ),
            comment_count=(
                max(0, int(latest.comment_count * 0.72))
                if latest.comment_count is not None
                else None
            ),
            source=Provenance.DEMO,
            validity_status="valid",
            estimated=False,
        )
        session.add(earlier)
    derivation_allowed = organization_youtube_derivation_allowed(
        session,
        organization_id=organization.id,
        provenance=Provenance.DEMO,
        settings=settings,
    )
    if derivation_allowed:
        session.execute(
            delete(DerivedVideoMetric).where(
                DerivedVideoMetric.video_id.in_([video.id for video in videos])
            )
        )
    session.commit()

    videos = (
        session.scalars(
            select(Video)
            .join(Channel)
            .where(Channel.organization_id == organization.id)
            .options(selectinload(Video.snapshots))
        )
        .unique()
        .all()
    )
    if derivation_allowed:
        for video in videos:
            _store_metric(session, video=video, source=Provenance.DEMO)
        session.commit()
        generate_recommendation(
            session,
            settings=settings,
            organization_id=organization.id,
            topic_id=None,
            target_channel_id=None,
            verified_facts=[
                "This is an explicitly synthetic onboarding scenario, not a real news event."
            ],
            editorial_angle="Demonstrate the evidence and decision workflow.",
        )
    generate_report(
        session,
        settings=settings,
        organization_id=organization.id,
        report_type="daily",
    )
    session.commit()
