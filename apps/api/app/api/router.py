from fastapi import APIRouter

from app.api import (
    alerts,
    auth,
    channels,
    dashboard,
    invitations,
    jobs,
    owned_analytics,
    program_matching,
    programs,
    recommendations,
    reports,
    review_items,
    system,
    topics,
    transcripts,
    upload_classification,
    video_observations,
    videos,
)

api_router = APIRouter(prefix="/api")
api_router.include_router(system.router)
api_router.include_router(auth.router)
api_router.include_router(auth.users_router)
api_router.include_router(invitations.router)
api_router.include_router(invitations.public_router)
api_router.include_router(channels.router)
api_router.include_router(videos.router)
api_router.include_router(video_observations.router)
api_router.include_router(transcripts.router)
api_router.include_router(programs.router)
api_router.include_router(program_matching.router)
api_router.include_router(upload_classification.router)
api_router.include_router(topics.router)
api_router.include_router(dashboard.router)
api_router.include_router(recommendations.router)
api_router.include_router(reports.router)
api_router.include_router(review_items.router)
api_router.include_router(alerts.router)
api_router.include_router(jobs.router)
api_router.include_router(owned_analytics.router)
api_router.include_router(system.system_router)
api_router.include_router(system.settings_router)
api_router.include_router(system.models_router)
api_router.include_router(system.oauth_router)
