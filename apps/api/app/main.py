from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api.router import api_router
from app.config import Settings, get_settings
from app.db import Database
from app.errors import install_error_handlers
from app.models import ServiceHeartbeat
from app.observability import configure_logging, install_observability_middleware
from app.rate_limits import ApplicationRateLimitMiddleware
from app.request_limits import RequestBodyLimitMiddleware
from app.security import LoginRateLimiter
from app.seed import seed_database


def create_app(
    settings: Settings | None = None,
    database: Database | None = None,
) -> FastAPI:
    runtime_settings = settings or get_settings()
    runtime_database = database or Database(runtime_settings.database_url)
    logger = configure_logging(runtime_settings.log_level)

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        if runtime_settings.auto_create_schema:
            runtime_database.create_schema()
        with runtime_database.session() as session:
            await seed_database(session, runtime_settings)
            heartbeat = session.get(ServiceHeartbeat, "api")
            if heartbeat is None:
                heartbeat = ServiceHeartbeat(
                    service_name="api",
                    observed_at=datetime.now(UTC),
                    status="healthy",
                    details={"version": "0.1.0"},
                )
                session.add(heartbeat)
            else:
                heartbeat.observed_at = datetime.now(UTC)
                heartbeat.status = "healthy"
            session.commit()
        logger.info(
            "application_started",
            extra={
                "environment": runtime_settings.environment,
                "demo_mode": runtime_settings.demo_mode,
                "live_youtube_derivation_permitted": (
                    runtime_settings.live_youtube_derivation_permitted
                ),
            },
        )
        yield
        runtime_database.engine.dispose()

    application = FastAPI(
        title="Newsroom Editorial Intelligence API",
        version="0.1.0",
        description=(
            "Evidence-first competitive video intelligence with explicit source "
            "provenance and policy-gated YouTube calculations."
        ),
        docs_url=None if runtime_settings.environment == "production" else "/api/docs",
        redoc_url=None if runtime_settings.environment == "production" else "/api/redoc",
        openapi_url=(None if runtime_settings.environment == "production" else "/api/openapi.json"),
        lifespan=lifespan,
    )
    application.state.settings = runtime_settings
    application.state.database = runtime_database
    application.state.logger = logger
    application.state.login_rate_limiter = LoginRateLimiter(
        account_limit=runtime_settings.login_rate_limit_attempts,
        ip_limit=runtime_settings.login_rate_limit_ip_attempts,
        window_seconds=runtime_settings.login_rate_limit_window_seconds,
        lockout_seconds=runtime_settings.login_rate_limit_lockout_seconds,
    )
    application.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=runtime_settings.trusted_hosts,
    )
    application.add_middleware(
        ApplicationRateLimitMiddleware,
        settings=runtime_settings,
    )
    application.add_middleware(
        RequestBodyLimitMiddleware,
        max_bytes=runtime_settings.request_body_max_bytes,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=runtime_settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Accept",
            "Content-Type",
            "X-CSRF-Token",
            "X-Correlation-ID",
            "X-Request-ID",
        ],
    )
    install_observability_middleware(application, runtime_settings)
    install_error_handlers(application)
    application.include_router(api_router)
    return application


app = create_app()
