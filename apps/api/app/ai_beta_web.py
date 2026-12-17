"""Explicit, loopback-only beta application; never mounted in the production API."""

from __future__ import annotations

import argparse
import os
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from threading import Lock
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.ai_beta import corpus_organization
from app.api.dependencies import DbSession, record_audit
from app.config import Settings
from app.db import Database
from app.enums import ChannelKind, Provenance
from app.models import Channel, Organization, Video, VideoStatisticSnapshot
from app.security import ORGANIZATION_ADMIN_ROLES, CurrentUser, require_csrf
from app.services.beta_classifier_review import mount_review
from app.services.beta_ml_classification import import_metadata, refresh_predictions
from app.services.beta_program_dataset import stored_program_report
from app.services.beta_programme_discovery import mount_programme_discovery
from app.services.beta_report_slots import SlotCreate, create_slot
from app.services.synthetic_reranker import MiniLMScorer, rerank
from app.services.synthetic_retrieval import LocalBGE, Retriever, build_index
from app.synthetic_transcripts import seed_corpus
from app.upload_ml.inference import Classifier


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str = Field(min_length=3, max_length=500)


def beta_settings(root: Path) -> Settings:
    return Settings(
        _env_file=None,
        environment="test",
        demo_mode=True,
        database_url=f"sqlite:///{(root / 'synthetic.sqlite3').as_posix()}",
        redis_url="",
        secret_key=os.environ.get("NEI_AI_BETA_SECRET", "local-beta-only-" * 4),
        auto_create_schema=False,
        youtube_api_key="",
        bootstrap_admin_email="admin@demo.gnn.local",
        bootstrap_admin_password="DemoPassword!123",
        trusted_hosts=["127.0.0.1", "127.0.0.3", "testserver"],
        cors_origins=["http://127.0.0.3:4421"],
        public_app_url="http://127.0.0.3:4421",
    )


def prepare(root: Path) -> None:
    root.mkdir(parents=False, exist_ok=False)
    settings = beta_settings(root)
    database = Database(settings.database_url)
    try:
        database.create_schema()
        with database.session() as session, session.begin():
            seed_corpus(session, settings)
            organization = session.scalars(select(Organization)).one()
            organization.slug = (
                "gnn-demo"  # Reuse existing demo authentication, not another tenant.
            )
            organization.name = "SYNTHETIC AI BETA - fictional newsroom"
            now = datetime.now(UTC).replace(second=0, microsecond=0)
            for i, channel in enumerate(session.scalars(select(Channel).order_by(Channel.name))):
                channel.is_active = True
                channel.kind = ChannelKind.OWNED if i == 0 else ChannelKind.COMPETITOR
                channel.last_successfully_refreshed_at = now
            for i, video in enumerate(
                session.scalars(select(Video).order_by(Video.youtube_video_id))
            ):
                published = now - timedelta(minutes=20 + i * 12)
                video.published_at = published
                video.first_discovered_at = published
                video.last_metadata_refresh_at = now
                if i % 13 == 0:  # Deliberately missing evidence, never silently backfilled.
                    continue
                for step in range(4):
                    observed = published + (now - published) * ((step + 1) / 4)
                    views = (i + 1) * 137 * (step + 1)
                    session.add(
                        VideoStatisticSnapshot(
                            video_id=video.id,
                            observed_at=observed,
                            observation_window_start=observed,
                            view_count=views,
                            like_count=views // 50,
                            comment_count=views // 200,
                            source=Provenance.DEMO,
                            validity_status="valid",
                        )
                    )
        (root / "BETA_ONLY").write_text("Fictional fixture; no live collection.\n")
    finally:
        database.engine.dispose()


def create_beta_app() -> FastAPI:
    from app.main import create_app

    root = Path(os.environ["NEI_AI_BETA_ROOT"]).resolve()
    if not (root / "BETA_ONLY").is_file():
        raise ValueError("Only an explicitly prepared beta directory is accepted")
    settings = beta_settings(root)
    source = root / "synthetic.sqlite3"
    organization = corpus_organization(source)
    encoder = LocalBGE(Path("data/synthetic-retrieval-model"))
    classifier = Classifier(root / "ml" / "artifact", encoder)
    fixture_database = Database(settings.database_url)
    try:
        with fixture_database.session() as session, session.begin():
            import_metadata(session, organization, root / "ml" / "metadata.json")
            refresh_predictions(session, organization, classifier)
    finally:
        fixture_database.engine.dispose()
    index = root / "index"
    if not (index / "index.json").exists():
        build_index(source, organization, index, encoder)
    retriever = Retriever(source, organization, index, encoder)
    scorer = MiniLMScorer(Path("data/synthetic-reranker-model"))
    application = create_app(settings=settings)
    mount_review(application, organization, root.parent / "private-classifier-demo")
    mount_programme_discovery(application, organization, root)
    busy = Lock()

    @application.get("/api/ai-beta/program-report")
    def program_report(
        user: CurrentUser, db: DbSession, report_date: date | None = None
    ) -> dict[str, Any]:
        if user.organization_id != organization:
            raise HTTPException(404, "Synthetic workspace unavailable")
        refresh_predictions(db, user.organization_id, classifier)
        db.commit()
        report = stored_program_report(db, user.organization_id, report_date, ml_only=True)
        report["can_manage_slots"] = user.role in ORGANIZATION_ADMIN_ROLES
        return report

    @application.post(
        "/api/ai-beta/program-report/slots", dependencies=[Depends(require_csrf)], status_code=201
    )
    def add_program_slot(
        payload: SlotCreate,
        request: Request,
        user: CurrentUser,
        db: DbSession,
        report_date: date | None = None,
    ) -> dict[str, Any]:
        if user.organization_id != organization:
            raise HTTPException(404, "Synthetic workspace unavailable")
        if user.role not in ORGANIZATION_ADMIN_ROLES:
            raise HTTPException(403, "An administrator must configure report slots")
        label = create_slot(db, user.organization_id, payload)
        record_audit(
            db,
            actor=user,
            correlation_id=request.state.correlation_id,
            action="beta.report_slot.create",
            object_type="organization",
            object_id=user.organization_id,
            details={"label": label},
        )
        db.commit()
        return program_report(user, db, report_date)

    @application.get("/api/ai-beta/program-report/export.xlsx")
    def program_export(
        user: CurrentUser, db: DbSession, report_date: date | None = None
    ) -> Response:
        from app.services.beta_report_export import export_program_workbook

        if user.organization_id != organization:
            raise HTTPException(404, "Synthetic workspace unavailable")
        report = program_report(user, db, report_date)
        content = export_program_workbook(report)
        return Response(
            content=content,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={
                "Content-Disposition": (
                    f'attachment; filename="synthetic-program-report-{report["report_date"]}.xlsx"'
                ),
                "Cache-Control": "private, no-store",
            },
        )

    @application.post("/api/ai-beta/search", dependencies=[Depends(require_csrf)])
    def search(payload: SearchRequest, user: CurrentUser) -> dict[str, Any]:
        if user.organization_id != organization:
            raise HTTPException(404, "Synthetic workspace unavailable")
        question = " ".join(payload.question.split())
        if len(question) < 3:
            raise HTTPException(422, "Enter a question of at least three characters")
        if not busy.acquire(blocking=False):
            raise HTTPException(429, "Another beta search is running; please try again shortly")
        try:
            result = rerank(retriever, question, scorer, root / "results")
            return {
                "synthetic": True,
                "hits": result["reranked"][:5],
                "cache_hit": result["cache_hit"],
                "elapsed_ms": result["retrieval_ms"] + result["reranking_ms"],
            }
        except ValueError as exc:
            raise HTTPException(
                409, "Beta index unavailable or query too long; check beta logs"
            ) from exc
        finally:
            busy.release()

    return application


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--prepare", type=Path, required=True)
    prepare(parser.parse_args().prepare.resolve())
