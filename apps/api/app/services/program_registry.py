from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from datetime import date, time
from urllib.parse import parse_qs, urlparse

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models import Channel, Program, ProgramAlias, ProgramHost, ProgramSchedule, User
from app.schemas import (
    ProgramAliasInput,
    ProgramCreate,
    ProgramHostInput,
    ProgramScheduleInput,
    ProgramUpdate,
    Weekday,
)

PLAYLIST_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{10,128}$")
YOUTUBE_PLAYLIST_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com"}
KNOWN_BROADCAST_DAYS: list[Weekday] = [
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
]
KNOWN_PROGRAMS: dict[str, dict[str, list[str]]] = {
    "19:00": {
        "gnn": ["Khabar Hai"],
        "geo": ["Report Card"],
        "ary": ["The Reporters"],
        "samaa": ["Straight Talk"],
        "dunya": ["Nuqta e Nazar"],
    },
    "20:00": {
        "gnn": ["Live with Dr. Shahid Masood"],
        "geo": ["Capital Talk"],
        "ary": ["Off the Record"],
        "samaa": ["Nadeem Malik Live"],
        "dunya": ["On the Front"],
    },
    "22:00": {
        "gnn": ["News Edge"],
        "geo": ["Aaj Shahzeb Khanzada Kay Sath"],
        "ary": ["Khabar"],
        "samaa": ["Red Line"],
        "dunya": ["Dunya Kamran Khan Kay Sath"],
    },
}
CHANNEL_NAME_MARKERS = {
    "gnn": ("gnn", "gnn news"),
    "geo": ("geo", "geo news"),
    "ary": ("ary", "ary news"),
    "samaa": ("samaa", "samaa tv"),
    "dunya": ("dunya", "dunya news"),
}


def normalize_registry_text(value: str) -> str:
    """Normalize for exact registry equality without altering stored display text."""
    normalized = unicodedata.normalize("NFKC", value)
    return " ".join(normalized.casefold().split())


def _clean_text(value: str, *, field: str) -> str:
    cleaned = " ".join(unicodedata.normalize("NFKC", value).split())
    if not cleaned:
        raise AppError("invalid_program", f"{field} cannot be blank.", status_code=422)
    return cleaned


def _playlist_values(
    playlist_id: str | None, playlist_url: str | None
) -> tuple[str | None, str | None]:
    cleaned_id = playlist_id.strip() if playlist_id else None
    cleaned_url = playlist_url.strip() if playlist_url else None
    url_id: str | None = None
    if cleaned_url:
        parsed = urlparse(cleaned_url)
        if (
            parsed.scheme != "https"
            or (parsed.hostname or "").lower() not in YOUTUBE_PLAYLIST_HOSTS
        ):
            raise AppError(
                "invalid_playlist_url",
                "Official playlist URLs must be HTTPS YouTube playlist URLs.",
                status_code=422,
            )
        values = parse_qs(parsed.query).get("list", [])
        url_id = values[0].strip() if values else None
        if not url_id:
            raise AppError(
                "invalid_playlist_url",
                "The YouTube playlist URL must include a list parameter.",
                status_code=422,
            )
    effective_id = cleaned_id or url_id
    if effective_id and not PLAYLIST_ID_PATTERN.fullmatch(effective_id):
        raise AppError(
            "invalid_playlist_id",
            "The official YouTube playlist ID is invalid.",
            status_code=422,
        )
    if cleaned_id and url_id and cleaned_id != url_id:
        raise AppError(
            "playlist_mismatch",
            "The playlist ID and URL refer to different playlists.",
            status_code=422,
        )
    return effective_id, cleaned_url


def _dates_overlap(first: ProgramScheduleInput, second: ProgramScheduleInput) -> bool:
    first_start = first.effective_start or date.min
    first_end = first.effective_end or date.max
    second_start = second.effective_start or date.min
    second_end = second.effective_end or date.max
    return first_start <= second_end and second_start <= first_end


def _validate_schedules(schedules: list[ProgramScheduleInput]) -> None:
    for index, first in enumerate(schedules):
        for second in schedules[index + 1 :]:
            same_days = set(first.broadcast_days).intersection(second.broadcast_days)
            if same_days and _dates_overlap(first, second):
                formatted = ", ".join(sorted(same_days))
                raise AppError(
                    "overlapping_program_schedule",
                    f"Program schedules overlap for: {formatted}.",
                    status_code=409,
                )


def _normalized_aliases(
    canonical_name: str, aliases: Sequence[ProgramAliasInput | ProgramAlias]
) -> list[tuple[str, str | None]]:
    values: list[tuple[str, str | None]] = [(canonical_name, None)]
    values.extend((item.alias, item.language) for item in aliases)
    deduplicated: dict[str, tuple[str, str | None]] = {}
    for value, language in values:
        cleaned = _clean_text(value, field="Program alias")
        normalized = normalize_registry_text(cleaned)
        if normalized in deduplicated:
            existing_language = deduplicated[normalized][1]
            if existing_language is None and language is not None:
                deduplicated[normalized] = (cleaned, language)
            continue
        deduplicated[normalized] = (cleaned, language)
    return list(deduplicated.values())


def _validate_channel_alias_ambiguity(
    db: Session,
    *,
    channel_id: str,
    aliases: list[tuple[str, str | None]],
    program_id: str | None = None,
) -> None:
    normalized = {normalize_registry_text(alias) for alias, _language in aliases}
    statement = (
        select(Program.canonical_name, ProgramAlias.alias)
        .join(ProgramAlias, ProgramAlias.program_id == Program.id, isouter=True)
        .where(
            Program.channel_id == channel_id,
            or_(
                Program.normalized_name.in_(normalized),
                ProgramAlias.normalized_alias.in_(normalized),
            ),
        )
    )
    if program_id:
        statement = statement.where(Program.id != program_id)
    conflict = db.execute(statement.limit(1)).first()
    if conflict:
        raise AppError(
            "ambiguous_program_alias",
            "A canonical name or alias is already assigned to another program on this channel.",
            status_code=409,
        )


def get_program_for_org(db: Session, organization_id: str, program_id: str) -> Program:
    program = db.scalar(
        select(Program).where(
            Program.id == program_id,
            Program.organization_id == organization_id,
        )
    )
    if program is None:
        raise AppError("program_not_found", "Program not found.", status_code=404)
    return program


def _replace_aliases(program: Program, aliases: list[tuple[str, str | None]]) -> None:
    # Retain matching rows: insert-before-delete flush ordering otherwise violates
    # the (program_id, normalized_alias) unique key on an ordinary form save.
    existing = {item.normalized_alias: item for item in program.aliases}
    updated = []
    for alias, language in aliases:
        normalized = normalize_registry_text(alias)
        item = existing.get(normalized) or ProgramAlias(normalized_alias=normalized)
        item.alias = alias
        item.language = language
        updated.append(item)
    program.aliases = updated


def _replace_hosts(program: Program, hosts: Sequence[ProgramHostInput | ProgramHost]) -> None:
    deduplicated: dict[str, str] = {}
    for item in hosts:
        name = _clean_text(item.name, field="Host name")
        deduplicated.setdefault(normalize_registry_text(name), name)
    existing = {item.normalized_name: item for item in program.hosts}
    updated = []
    for normalized, name in deduplicated.items():
        item = existing.get(normalized) or ProgramHost(normalized_name=normalized)
        item.name = name
        updated.append(item)
    program.hosts = updated


def _replace_schedules(program: Program, schedules: list[ProgramScheduleInput]) -> None:
    _validate_schedules(schedules)
    program.schedules.clear()
    program.schedules.extend(
        ProgramSchedule(
            broadcast_time=item.broadcast_time,
            broadcast_days=list(item.broadcast_days),
            effective_start=item.effective_start,
            effective_end=item.effective_end,
            expected_upload_start=item.expected_upload_start,
            expected_upload_end=item.expected_upload_end,
            timezone=item.timezone,
            notes=item.notes,
        )
        for item in schedules
    )


def create_program(db: Session, *, actor: User, payload: ProgramCreate) -> Program:
    channel = db.scalar(
        select(Channel).where(
            Channel.id == payload.channel_id,
            Channel.organization_id == actor.organization_id,
        )
    )
    if channel is None:
        raise AppError("channel_not_found", "Configured channel not found.", status_code=404)
    canonical_name = _clean_text(payload.canonical_name, field="Canonical program name")
    aliases = _normalized_aliases(canonical_name, payload.aliases)
    _validate_channel_alias_ambiguity(db, channel_id=channel.id, aliases=aliases)
    _validate_schedules(payload.schedules)
    playlist_id, playlist_url = _playlist_values(
        payload.official_youtube_playlist_id,
        payload.official_youtube_playlist_url,
    )
    program = Program(
        organization_id=actor.organization_id,
        channel_id=channel.id,
        canonical_name=canonical_name,
        normalized_name=normalize_registry_text(canonical_name),
        official_youtube_playlist_id=playlist_id,
        official_youtube_playlist_url=playlist_url,
        typical_duration_min_minutes=payload.typical_duration_min_minutes,
        typical_duration_max_minutes=payload.typical_duration_max_minutes,
        is_active=payload.is_active,
        notes=payload.notes,
        created_by_id=actor.id,
        updated_by_id=actor.id,
    )
    _replace_aliases(program, aliases)
    _replace_hosts(program, payload.hosts)
    _replace_schedules(program, payload.schedules)
    db.add(program)
    db.flush()
    return program


def update_program(
    db: Session, *, actor: User, program: Program, payload: ProgramUpdate
) -> list[str]:
    changes = payload.model_dump(exclude_unset=True)
    # PATCH validation must include the retained endpoint of a partial range edit.
    lower = changes.get("typical_duration_min_minutes", program.typical_duration_min_minutes)
    upper = changes.get("typical_duration_max_minutes", program.typical_duration_max_minutes)
    if lower is not None and upper is not None and lower > upper:
        raise AppError(
            "invalid_program_duration",
            "Typical duration minimum cannot exceed maximum.",
            status_code=422,
        )
    canonical_name = (
        _clean_text(payload.canonical_name, field="Canonical program name")
        if payload.canonical_name is not None
        else program.canonical_name
    )
    alias_inputs = payload.aliases if payload.aliases is not None else program.aliases
    aliases = _normalized_aliases(canonical_name, alias_inputs)
    _validate_channel_alias_ambiguity(
        db,
        channel_id=program.channel_id,
        aliases=aliases,
        program_id=program.id,
    )
    if "canonical_name" in changes or "aliases" in changes:
        program.canonical_name = canonical_name
        program.normalized_name = normalize_registry_text(canonical_name)
        _replace_aliases(program, aliases)
    if payload.hosts is not None:
        _replace_hosts(program, payload.hosts)
    if payload.schedules is not None:
        _replace_schedules(program, payload.schedules)
    if "official_youtube_playlist_id" in changes or "official_youtube_playlist_url" in changes:
        playlist_id, playlist_url = _playlist_values(
            (
                payload.official_youtube_playlist_id
                if "official_youtube_playlist_id" in changes
                else program.official_youtube_playlist_id
            ),
            (
                payload.official_youtube_playlist_url
                if "official_youtube_playlist_url" in changes
                else program.official_youtube_playlist_url
            ),
        )
        program.official_youtube_playlist_id = playlist_id
        program.official_youtube_playlist_url = playlist_url
    if "is_active" in changes:
        program.is_active = bool(payload.is_active)
    if "notes" in changes:
        program.notes = payload.notes
    if "typical_duration_min_minutes" in changes:
        program.typical_duration_min_minutes = payload.typical_duration_min_minutes
    if "typical_duration_max_minutes" in changes:
        program.typical_duration_max_minutes = payload.typical_duration_max_minutes
    program.updated_by_id = actor.id
    db.flush()
    return sorted(changes)


def present_program(program: Program) -> dict[str, object]:
    return {
        "id": program.id,
        "organization_id": program.organization_id,
        "channel_id": program.channel_id,
        "channel_name": program.channel.name,
        "canonical_name": program.canonical_name,
        "official_youtube_playlist_id": program.official_youtube_playlist_id,
        "official_youtube_playlist_url": program.official_youtube_playlist_url,
        "typical_duration_min_minutes": program.typical_duration_min_minutes,
        "typical_duration_max_minutes": program.typical_duration_max_minutes,
        "is_active": program.is_active,
        "notes": program.notes,
        "created_by_id": program.created_by_id,
        "updated_by_id": program.updated_by_id,
        "created_at": program.created_at,
        "updated_at": program.updated_at,
        "aliases": [
            {"id": item.id, "alias": item.alias, "language": item.language}
            for item in program.aliases
        ],
        "hosts": [{"id": item.id, "name": item.name} for item in program.hosts],
        "schedules": [
            {
                "id": item.id,
                "broadcast_time": item.broadcast_time,
                "broadcast_days": item.broadcast_days,
                "effective_start": item.effective_start,
                "effective_end": item.effective_end,
                "expected_upload_start": item.expected_upload_start,
                "expected_upload_end": item.expected_upload_end,
                "timezone": item.timezone,
                "notes": item.notes,
            }
            for item in program.schedules
        ],
    }


def _find_known_channel(channels: list[Channel], key: str) -> Channel | None:
    markers = CHANNEL_NAME_MARKERS[key]
    for channel in channels:
        normalized_candidates = {
            normalize_registry_text(channel.name),
            normalize_registry_text(channel.handle or ""),
        }
        if any(marker in normalized_candidates for marker in markers):
            return channel
    return None


def import_known_programs(
    db: Session, *, actor: User
) -> tuple[list[Program], list[str], list[str]]:
    channels = list(
        db.scalars(
            select(Channel)
            .where(Channel.organization_id == actor.organization_id)
            .order_by(Channel.name)
        ).all()
    )
    created: list[Program] = []
    skipped: list[str] = []
    missing: set[str] = set()
    for slot, groups in KNOWN_PROGRAMS.items():
        hour, minute = (int(part) for part in slot.split(":"))
        for channel_key, names in groups.items():
            channel = _find_known_channel(channels, channel_key)
            if channel is None:
                missing.add(channel_key.upper())
                continue
            for name in names:
                normalized = normalize_registry_text(name)
                existing = db.scalar(
                    select(Program).where(
                        Program.channel_id == channel.id,
                        Program.normalized_name == normalized,
                    )
                )
                if existing is not None:
                    skipped.append(f"{channel.name} — {name}")
                    continue
                created.append(
                    create_program(
                        db,
                        actor=actor,
                        payload=ProgramCreate(
                            channel_id=channel.id,
                            canonical_name=name,
                            schedules=[
                                ProgramScheduleInput(
                                    broadcast_time=time(hour, minute),
                                    broadcast_days=KNOWN_BROADCAST_DAYS,
                                )
                            ],
                        ),
                    )
                )
    return created, sorted(skipped), sorted(missing)
