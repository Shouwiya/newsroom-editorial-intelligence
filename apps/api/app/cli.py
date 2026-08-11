from __future__ import annotations

import argparse
import asyncio
import getpass
import json
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.dependencies import provider_for
from app.config import get_settings
from app.db import Database
from app.enums import PriorityTier, Provenance, Role
from app.errors import AppError
from app.models import AuditLog, Channel, Organization, User
from app.security import hash_password, verify_password
from app.seed import seed_database
from app.services.collection import collect_channel
from app.services.collection_reset import (
    RESET_CONFIRMATION,
    build_collection_reset_plan,
    execute_collection_reset,
)
from app.services.reports import generate_report
from app.services.retention import (
    RETENTION_CONFIRMATION,
    enforce_youtube_retention,
)


def _future_expiry(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            "expiry must be an ISO 8601 timestamp, for example 2026-08-15T12:00:00Z"
        ) from exc
    if parsed.tzinfo is None:
        raise argparse.ArgumentTypeError("expiry must include a timezone")
    expires_at = parsed.astimezone(UTC)
    if expires_at <= datetime.now(UTC):
        raise argparse.ArgumentTypeError("expiry must be in the future")
    return expires_at


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser(
        "seed",
        help="Apply configured bootstrap or explicitly enabled synthetic demo seed.",
    )
    commands.add_parser("bootstrap", help="Alias for seed; used by the container startup.")
    commands.add_parser(
        "seed-demo",
        help="Seed synthetic fixtures; requires DEMO_MODE=true.",
    )
    admin = commands.add_parser(
        "create-admin",
        help="Create a local administrator without putting its password on the command line.",
    )
    admin.add_argument("--email", required=True)
    admin.add_argument("--name", default="Workspace Administrator")
    admin.add_argument("--organization-slug", default="gourmet-news-network")
    admin.add_argument(
        "--role",
        choices=[Role.ADMINISTRATOR.value, Role.PLATFORM_ADMIN.value],
        default=Role.ADMINISTRATOR.value,
        help="Create an organization administrator or explicit platform owner.",
    )
    reviewer = commands.add_parser(
        "create-reviewer",
        help="Create a time-limited full-access compliance reviewer account.",
    )
    reviewer.add_argument("--email", required=True)
    reviewer.add_argument("--name", default="Compliance Reviewer")
    reviewer.add_argument("--organization-slug", default="gourmet-news-network")
    reviewer.add_argument(
        "--expires-at",
        required=True,
        type=_future_expiry,
        help="Required timezone-aware ISO 8601 expiry for automatic access denial.",
    )
    deactivate_reviewer = commands.add_parser(
        "deactivate-reviewer",
        help="Backward-compatible alias for revoke-reviewer.",
    )
    deactivate_reviewer.add_argument("--email", required=True)
    revoke_reviewer = commands.add_parser(
        "revoke-reviewer",
        help="Deactivate a CLI-provisioned reviewer and revoke all sessions.",
    )
    revoke_reviewer.add_argument("--email", required=True)
    expire_reviewer = commands.add_parser(
        "expire-reviewer",
        help="Expire a CLI-provisioned reviewer immediately and revoke all sessions.",
    )
    expire_reviewer.add_argument("--email", required=True)
    reset_reviewer_password = commands.add_parser(
        "reset-reviewer-password",
        help="Reset a CLI-provisioned reviewer's password and revoke all sessions.",
    )
    reset_reviewer_password.add_argument("--email", required=True)
    reset_password = commands.add_parser(
        "reset-password",
        help="Reset a local user's password interactively and revoke existing sessions.",
    )
    reset_password.add_argument("--email", required=True)
    report = commands.add_parser("generate-report")
    report.add_argument("--organization-slug", default="gourmet-news-network")
    report.add_argument("--type", choices=["daily", "48_hour", "weekly"], default="daily")
    collect = commands.add_parser("collect")
    collect.add_argument(
        "--priority",
        choices=[tier.value for tier in PriorityTier],
        help="Optionally collect only channels in one priority tier.",
    )
    reset_collection = commands.add_parser(
        "reset-collection-data",
        help="Dry-run or execute the guarded public YouTube collection-data reset.",
    )
    reset_mode = reset_collection.add_mutually_exclusive_group(required=True)
    reset_mode.add_argument("--dry-run", action="store_true")
    reset_mode.add_argument("--execute", action="store_true")
    reset_collection.add_argument("--expected-database-path", required=True)
    reset_collection.add_argument("--confirm")
    retention = commands.add_parser(
        "enforce-youtube-retention",
        help="Dry-run or enforce central YouTube data retention with affected-row counts.",
    )
    retention_mode = retention.add_mutually_exclusive_group(required=True)
    retention_mode.add_argument("--dry-run", action="store_true")
    retention_mode.add_argument("--execute", action="store_true")
    retention.add_argument("--organization-slug")
    retention.add_argument("--confirm")
    return parser


def _verified_sqlite_path(database_url: str, expected_path: str) -> Path:
    if not database_url.startswith("sqlite:///") or ":memory:" in database_url:
        raise SystemExit("Collection reset is available only for a file-backed SQLite database.")
    configured = Path(database_url.removeprefix("sqlite:///"))
    if not configured.is_absolute():
        configured = Path.cwd() / configured
    configured = configured.resolve()
    expected = Path(expected_path).resolve()
    if configured != expected:
        raise SystemExit(
            "Database path mismatch: "
            f"configured '{configured}' does not equal expected '{expected}'."
        )
    if not configured.is_file():
        raise SystemExit(f"Configured database does not exist: '{configured}'.")
    return configured


def _create_admin(
    database: Database,
    *,
    email: str,
    name: str,
    organization_slug: str,
    role: Role,
    access_expires_at: datetime | None = None,
    reviewer_account: bool = False,
) -> None:
    password = getpass.getpass("New administrator password: ")
    confirmation = getpass.getpass("Confirm password: ")
    if password != confirmation:
        raise SystemExit("Passwords do not match.")
    with database.session() as session:
        organization = session.scalar(
            select(Organization).where(Organization.slug == organization_slug)
        )
        if organization is None:
            raise SystemExit(
                f"Organization '{organization_slug}' does not exist; configure bootstrap first."
            )
        normalized_email = email.strip().lower()
        if session.scalar(select(User.id).where(User.email == normalized_email)):
            raise SystemExit("That sign-in email is already in use.")
        user = User(
            organization_id=organization.id,
            name=name.strip(),
            email=normalized_email,
            password_hash=hash_password(password),
            role=role,
            access_expires_at=access_expires_at,
        )
        session.add(user)
        session.flush()
        session.add(
            AuditLog(
                organization_id=organization.id,
                actor_user_id=None,
                action="cli.reviewer.create" if reviewer_account else "cli.user.create",
                object_type="user",
                object_id=user.id,
                details={
                    "role": role.value,
                    "interactive_password": True,
                    "temporary_reviewer": reviewer_account,
                    "access_expires_at": (
                        access_expires_at.isoformat() if access_expires_at else None
                    ),
                },
                correlation_id="cli-account-provisioning",
            )
        )
        session.commit()
    if reviewer_account:
        assert access_expires_at is not None
        print(
            f"Created temporary reviewer {normalized_email} with full review access; "
            f"access expires at {access_expires_at.isoformat()}."
        )
    else:
        print(f"Created {role.value} account {normalized_email}.")


def _require_reviewer_account(session: Session, user: User) -> None:
    reviewer_audit_id = session.scalar(
        select(AuditLog.id).where(
            AuditLog.object_id == user.id,
            AuditLog.action == "cli.reviewer.create",
        )
    )
    if reviewer_audit_id is None:
        raise SystemExit("The target was not provisioned by create-reviewer.")


def _deactivate_reviewer(database: Database, *, email: str) -> None:
    normalized_email = email.strip().lower()
    with database.session() as session:
        user = session.scalar(select(User).where(User.email == normalized_email))
        if user is None:
            raise SystemExit(f"User '{normalized_email}' was not found.")
        _require_reviewer_account(session, user)
        if user.is_active:
            user.is_active = False
            user.session_version += 1
            session.add(
                AuditLog(
                    organization_id=user.organization_id,
                    actor_user_id=None,
                    action="cli.reviewer.revoke",
                    object_type="user",
                    object_id=user.id,
                    details={"sessions_revoked": True},
                    correlation_id="cli-account-provisioning",
                )
            )
            session.commit()
    print(f"Deactivated reviewer {normalized_email}; existing sessions were revoked.")


def _expire_reviewer(database: Database, *, email: str) -> None:
    normalized_email = email.strip().lower()
    with database.session() as session:
        user = session.scalar(select(User).where(User.email == normalized_email))
        if user is None:
            raise SystemExit(f"User '{normalized_email}' was not found.")
        _require_reviewer_account(session, user)
        user.access_expires_at = datetime.now(UTC)
        user.session_version += 1
        session.add(
            AuditLog(
                organization_id=user.organization_id,
                actor_user_id=None,
                action="cli.reviewer.expire",
                object_type="user",
                object_id=user.id,
                details={"sessions_revoked": True},
                correlation_id="cli-account-provisioning",
            )
        )
        session.commit()
    print(f"Expired reviewer {normalized_email}; existing sessions were revoked.")


def _reset_password(
    database: Database,
    *,
    email: str,
    reviewer_only: bool = False,
) -> None:
    normalized_email = email.strip().lower()
    with database.session() as session:
        user = session.scalar(select(User).where(User.email == normalized_email))
        if user is None:
            raise SystemExit(f"User '{normalized_email}' was not found.")
        if reviewer_only:
            _require_reviewer_account(session, user)
        if user.authentication_provider != "local":
            raise SystemExit("That account's password is managed by its identity provider.")
        password = getpass.getpass("New password: ")
        confirmation = getpass.getpass("Confirm password: ")
        if password != confirmation:
            raise SystemExit("Passwords do not match.")
        if len(password) < 12:
            raise SystemExit("Password must contain at least 12 characters.")
        if verify_password(password, user.password_hash):
            raise SystemExit("Choose a password that differs from the current password.")
        user.password_hash = hash_password(password)
        user.session_version += 1
        session.add(
            AuditLog(
                organization_id=user.organization_id,
                actor_user_id=None,
                action=(
                    "cli.reviewer.password_reset" if reviewer_only else "cli.user.password_reset"
                ),
                object_type="user",
                object_id=user.id,
                details={"sessions_revoked": True, "interactive_password": True},
                correlation_id="cli-account-provisioning",
            )
        )
        session.commit()
    print(f"Reset password for {normalized_email}; existing sessions were revoked.")


async def _collect_channels(
    database: Database,
    *,
    priority: str | None,
) -> None:
    settings = get_settings()
    with database.session() as session:
        statement = select(Channel).where(
            Channel.is_active.is_(True),
            or_(
                Channel.synthetic.is_(True),
                Channel.provenance == Provenance.YOUTUBE_PUBLIC,
            ),
        )
        if priority is not None:
            statement = statement.where(Channel.priority == PriorityTier(priority))
        channels = list(session.scalars(statement.order_by(Channel.id)).all())
        if not channels:
            print("No matching active channels.")
            return
        window = datetime.now(UTC).strftime("%Y%m%d%H%M")
        for channel in channels:
            try:
                provider = provider_for(
                    session=session,
                    settings=settings,
                    channel=channel,
                    provider_name="auto",
                )
                job = await collect_channel(
                    session,
                    settings=settings,
                    channel=channel,
                    provider=provider,
                    idempotency_key=f"cli:{channel.id}:{window}",
                    correlation_id=f"cli-{window}",
                    priority=channel.priority.value,
                )
                print(f"{channel.name}: {job.status.value} ({job.id})")
            except Exception as exc:
                message = exc.message if isinstance(exc, AppError) else type(exc).__name__
                print(f"{channel.name}: failed ({message})")


def main(argv: Sequence[str] | None = None) -> None:
    arguments = _parser().parse_args(argv)
    settings = get_settings()
    database = Database(settings.database_url)
    if arguments.command == "enforce-youtube-retention":
        if arguments.execute and arguments.confirm != RETENTION_CONFIRMATION:
            raise SystemExit(f"Execution requires --confirm {RETENTION_CONFIRMATION}.")
        with database.session() as session:
            organization_id: str | None = None
            if arguments.organization_slug:
                organization = session.scalar(
                    select(Organization).where(Organization.slug == arguments.organization_slug)
                )
                if organization is None:
                    raise SystemExit(f"Organization '{arguments.organization_slug}' was not found.")
                organization_id = organization.id
            result = enforce_youtube_retention(
                session,
                settings,
                dry_run=arguments.dry_run,
                organization_id=organization_id,
            )
            if arguments.execute:
                session.commit()
            else:
                session.rollback()
        print(json.dumps(result.as_dict(), indent=2, sort_keys=True))
        return
    if arguments.command == "reset-collection-data":
        database_path = _verified_sqlite_path(
            settings.database_url,
            arguments.expected_database_path,
        )
        with database.session() as session:
            if arguments.dry_run:
                plan = build_collection_reset_plan(session)
                payload = {
                    "mode": "dry-run",
                    "database_path": str(database_path),
                    **plan.as_dict(),
                }
            else:
                if arguments.confirm != RESET_CONFIRMATION:
                    raise SystemExit(f"Execution requires --confirm {RESET_CONFIRMATION}.")
                plan = execute_collection_reset(
                    session,
                    confirmation=arguments.confirm,
                )
                session.commit()
                payload = {
                    "mode": "executed",
                    "database_path": str(database_path),
                    **plan.as_dict(),
                }
        print(json.dumps(payload, indent=2, sort_keys=True))
        return
    if arguments.command in {"seed", "bootstrap", "seed-demo"}:
        if arguments.command == "seed-demo" and not settings.demo_mode:
            raise SystemExit("seed-demo requires DEMO_MODE=true.")
        with database.session() as session:
            asyncio.run(seed_database(session, settings))
        print("Configured seed completed.")
        return
    if arguments.command == "create-admin":
        _create_admin(
            database,
            email=arguments.email,
            name=arguments.name,
            organization_slug=arguments.organization_slug,
            role=Role(arguments.role),
        )
        return
    if arguments.command == "create-reviewer":
        _create_admin(
            database,
            email=arguments.email,
            name=arguments.name,
            organization_slug=arguments.organization_slug,
            role=Role.PLATFORM_ADMIN,
            access_expires_at=arguments.expires_at,
            reviewer_account=True,
        )
        return
    if arguments.command in {"deactivate-reviewer", "revoke-reviewer"}:
        _deactivate_reviewer(database, email=arguments.email)
        return
    if arguments.command == "expire-reviewer":
        _expire_reviewer(database, email=arguments.email)
        return
    if arguments.command == "reset-reviewer-password":
        _reset_password(database, email=arguments.email, reviewer_only=True)
        return
    if arguments.command == "reset-password":
        _reset_password(database, email=arguments.email)
        return
    if arguments.command == "generate-report":
        with database.session() as session:
            organization = session.scalar(
                select(Organization).where(Organization.slug == arguments.organization_slug)
            )
            if organization is None:
                raise SystemExit(f"Organization '{arguments.organization_slug}' was not found.")
            report = generate_report(
                session,
                settings=settings,
                organization_id=organization.id,
                report_type=arguments.type,
            )
            session.commit()
            print(report.id)
        return
    if arguments.command == "collect":
        asyncio.run(_collect_channels(database, priority=arguments.priority))
        return
    raise AppError("unknown_cli_command", "Unknown command.")


if __name__ == "__main__":
    main()
