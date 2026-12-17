"""Once-per-PKT-day monthly source discovery. Isolated beta cache; no ORM writes."""

from __future__ import annotations

import asyncio
import json
import os
import sys
from collections.abc import Callable, Iterator
from contextlib import asynccontextmanager, contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Event, Thread
from typing import Annotated, Any, Literal
from zoneinfo import ZoneInfo

import httpx
from fastapi import FastAPI, HTTPException, Response
from pydantic import AwareDatetime, BaseModel, Field

from app.config import get_settings
from app.security import CurrentUser
from app.services.research_program_identity import RESEARCH_SHOW_ALIASES
from app.services.research_programme_sources import Reader, inspect_candidate

FORMAT = "beta-full-programme-sources-v1"
SCOPE = "geo_monthly_playlists"
BUDGET = 150
PKT = ZoneInfo("Asia/Karachi")


class SourceSample(BaseModel):
    video_id: str = Field(pattern=r"^[A-Za-z0-9_-]{11}$")
    title: str = Field(min_length=1, max_length=500)
    channel_matches: bool
    show_matches: bool
    conflicting_shows: bool
    duration_seconds: int | None = Field(ge=0)
    description_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


class CheckedSource(BaseModel):
    playlist_id: str = Field(pattern=r"^PL[A-Za-z0-9_-]+$")
    program: Literal["Report Card", "Capital Talk", "Shahzaib Khanzada"]
    kind: Literal["full", "clips", "long_form"]
    year: int = Field(ge=2000, le=2100)
    month: int = Field(ge=1, le=12)
    match_method: Literal["exact_alias", "typo_tolerant_candidate"]
    title: str = Field(min_length=1, max_length=500)
    item_count: int = Field(ge=0, le=100000)
    member_count: int = Field(ge=0, le=5000)
    state: Literal["supporting", "needs_review", "empty", "not_seen"]
    reason: str = Field(max_length=500)
    samples: Annotated[list[SourceSample], Field(max_length=5)]
    observed_at: AwareDatetime
    expires_at: AwareDatetime


def months_for(now: datetime) -> set[tuple[int, int]]:
    today = now.astimezone(PKT).date()
    previous = today.replace(day=1) - timedelta(days=1)
    return {(today.year, today.month), (previous.year, previous.month)}


def _directory(root: Path) -> Path:
    if not (root / "BETA_ONLY").is_file():
        raise ValueError("Explicit beta root required")
    directory = root / "programme-playlists"
    if directory.is_symlink():
        raise ValueError("Cache must stay inside the beta root")
    directory.mkdir(exist_ok=True)
    return directory


@contextmanager
def _locked(directory: Path) -> Iterator[bool]:
    path = directory / "Geo.lock"
    if path.is_symlink():
        raise ValueError("Unexpected lock link")
    with path.open("a+b") as stream:
        if path.stat().st_size == 0:
            stream.write(b"0")
            stream.flush()
        stream.seek(0)
        try:
            if sys.platform == "win32":
                import msvcrt

                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            yield False
            return
        try:
            yield True
        finally:
            stream.seek(0)
            if sys.platform == "win32":
                import msvcrt

                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(stream, fcntl.LOCK_UN)


def _read(directory: Path) -> dict[str, Any]:
    path = directory / "Geo.json"
    if not path.exists():
        return {"format": FORMAT, "channel": "Geo", "status": "not_checked", "sources": []}
    if path.is_symlink() or path.stat().st_size > 2_000_000:
        raise ValueError("Invalid cache file")
    result: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    if (
        result.get("format") != FORMAT
        or result.get("channel") != "Geo"
        or not isinstance(result.get("sources"), list)
    ):
        raise ValueError("Invalid discovery cache")
    for stamp in (result.get("last_attempt_at"), result.get("last_success_at")):
        if stamp and datetime.fromisoformat(stamp).tzinfo is None:
            raise ValueError("Timezone required for discovery state")
    result["sources"] = [
        CheckedSource.model_validate(source).model_dump(mode="json") for source in result["sources"]
    ]
    return result


def _write(directory: Path, state: dict[str, Any]) -> None:
    state["sources"] = [
        CheckedSource.model_validate(source).model_dump(mode="json") for source in state["sources"]
    ]
    temporary = directory / "Geo.pending.json"
    if temporary.is_symlink() or (directory / "Geo.json").is_symlink():
        raise ValueError("Unexpected cache link")
    temporary.write_text(json.dumps(state, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    temporary.replace(directory / "Geo.json")


def refresh(
    root: Path,
    reader_factory: Callable[[], Reader | None],
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Persistent daily attempt guard also survives failures, restarts and multiple workers."""
    from tools.program_playlist_research import discover

    now = now or datetime.now(UTC)
    directory = _directory(root)
    with _locked(directory) as acquired:
        if not acquired:
            return {"status": "already_running"}
        state = _read(directory)  # Corrupt state fails closed before any network call.
        if (
            state.get("last_attempt_at")
            and state.get("status") != "unconfigured"
            and datetime.fromisoformat(state["last_attempt_at"]).astimezone(PKT).date()
            >= now.astimezone(PKT).date()
        ):
            return state
        retained = [
            s
            for s in state["sources"]
            if now - timedelta(days=30) < datetime.fromisoformat(s["observed_at"]) <= now
        ]
        state.update(
            status="checking",
            last_attempt_at=now.isoformat(),
            requests_used=0,
            request_budget=BUDGET,
            sources=retained,
        )
        # Reserve the day's attempt durably BEFORE acquiring credentials/network.
        _write(directory, state)
        reader: Reader | None = None
        try:
            reader = reader_factory()
            if reader is None:
                state.update(
                    status="unconfigured", message="YouTube API key unavailable; no requests made"
                )
            else:
                if reader.budget > BUDGET:
                    raise ValueError("Discovery reader exceeds the daily research budget")
                periods = months_for(now)
                result = discover(reader, channel="Geo", months=periods, monthly_formats=True)
                candidates = result["candidates"]
                if len({c["playlist_id"] for c in candidates}) != len(candidates):
                    raise ValueError("Duplicate discovery IDs")
                # Prioritize the current month's new families within the same quota.
                candidates.sort(
                    key=lambda c: (
                        -c["year"],
                        -c["month"],
                        {"long_form": 0, "full": 1, "clips": 2}[c["kind"]],
                        c["playlist_id"],
                    )
                )
                previous = {s["playlist_id"]: s for s in retained}
                sources = []
                for candidate in candidates:
                    saved = previous.get(candidate["playlist_id"])
                    if (
                        saved
                        and saved["state"] == "supporting"
                        and now - timedelta(days=7)
                        < datetime.fromisoformat(saved["observed_at"])
                        <= now
                        and all(
                            saved[key] == candidate[key]
                            for key in ("program", "kind", "year", "month", "title", "item_count")
                        )
                    ):
                        # Inventory owner/title/count were just checked. Reuse recent
                        # membership/sample evidence WITHOUT refreshing its timestamp.
                        sources.append(saved)
                        continue
                    source = inspect_candidate(reader, candidate, "Geo", periods)
                    source["observed_at"] = now.isoformat()
                    source["expires_at"] = (now + timedelta(days=30)).isoformat()
                    sources.append(source)
                ids = {s["playlist_id"] for s in sources}
                old = [
                    {
                        **s,
                        "state": "not_seen",
                        "reason": (
                            "Not found in the latest completed discovery; not an active source"
                        ),
                    }
                    for s in retained
                    if s["playlist_id"] not in ids
                ]
                state.update(
                    status="checked",
                    discovery_scope=SCOPE,
                    last_success_at=now.isoformat(),
                    sources=sources + old,
                    public_playlists=result["public_playlists"],
                    missing_programs=[
                        p
                        for p in RESEARCH_SHOW_ALIASES["Geo"]
                        if not any(s["program"] == p and s["kind"] == "full" for s in sources)
                    ],
                    missing_by_month={
                        f"{year}-{month:02d}": [
                            program
                            for program in RESEARCH_SHOW_ALIASES["Geo"]
                            if not any(
                                s["program"] == program
                                and s["kind"] == "full"
                                and s["year"] == year
                                and s["month"] == month
                                for s in sources
                            )
                        ]
                        for year, month in sorted(periods)
                    },
                    missing_by_kind={
                        f"{year}-{month:02d}": {
                            kind: [
                                program
                                for program in RESEARCH_SHOW_ALIASES["Geo"]
                                if (kind != "long_form" or program == "Shahzaib Khanzada")
                                and not any(
                                    s["program"] == program
                                    and s["kind"] == kind
                                    and s["year"] == year
                                    and s["month"] == month
                                    for s in sources
                                )
                            ]
                            for kind in ("full", "clips", "long_form")
                        }
                        for year, month in sorted(periods)
                    },
                    message=(
                        "Monthly full-programme, clips and Khanzada vlog/long-form source checks. "
                        "Sources needing review are not verified. Saved report videos, "
                        "classification and episode dates are unchanged; collection is separate."
                    ),
                )
        except Exception:
            # Never persist upstream URLs, credentials, raw exceptions or partial scans.
            state.update(
                status="degraded",
                message=(
                    "Discovery failed or reached its request budget. "
                    "Previous dated evidence retained; no retry today."
                ),
            )
        finally:
            state["requests_used"] = reader.requests if reader else 0
            _write(directory, state)
        return state


def status(root: Path, *, enabled: bool) -> dict[str, Any]:
    now = datetime.now(UTC)
    try:
        state = _read(_directory(root))
        # Expired evidence is never exposed as current, even while offline.
        state["sources"] = [
            s
            for s in state["sources"]
            if now - timedelta(days=30) < datetime.fromisoformat(s["observed_at"]) <= now
        ]
        if state.get("last_success_at") and datetime.fromisoformat(
            state["last_success_at"]
        ) <= now - timedelta(days=30):
            state.update(
                status="stale",
                message="Previous discovery evidence expired; no expired sources are active.",
            )
        if state.get("last_attempt_at"):
            latest = datetime.fromisoformat(state["last_attempt_at"])
            if latest > now:
                raise ValueError("Future discovery state")
            if state["status"] == "checking" and now - latest > timedelta(minutes=30):
                state.update(
                    status="degraded",
                    message=(
                        "The previous discovery was interrupted; the next daily attempt will retry."
                    ),
                )
        return {
            **state,
            "enabled": enabled,
            "programs": list(RESEARCH_SHOW_ALIASES["Geo"]),
            "scope": SCOPE,
            "last_completed_scope": state.get("discovery_scope", "full_programme_playlists_only")
            if state.get("last_success_at")
            else None,
            "clips_changed": False,
            "report_ingestion_automatic": False,
            "schedule": "Once per PKT day while the AI beta backend is running",
            "request_budget": BUDGET,
        }
    except (OSError, ValueError, KeyError, TypeError):
        return {
            "status": "unavailable",
            "enabled": enabled,
            "sources": [],
            "programs": list(RESEARCH_SHOW_ALIASES["Geo"]),
            "message": "Discovery cache unavailable; video-based reporting remains separate",
            "scope": SCOPE,
            "last_completed_scope": None,
            "clips_changed": False,
            "report_ingestion_automatic": False,
        }


def mount_programme_discovery(application: FastAPI, organization: str, root: Path) -> None:
    enabled = os.environ.get("NEI_PROGRAMME_PLAYLIST_REFRESH", "false").lower() == "true"
    stop = Event()

    def loop() -> None:
        while not stop.is_set():
            try:
                with httpx.Client(timeout=15, follow_redirects=False) as client:

                    def reader() -> Reader | None:
                        from tools.collect_research_week import OfficialReader

                        key = get_settings().youtube_api_key
                        return OfficialReader(client, key, BUDGET) if key else None

                    refresh(root, reader)
            except Exception:
                pass  # Status/cache errors must not take down the independent report application.
            stop.wait(3600)

    original = application.router.lifespan_context

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> Any:
        async with original(app):
            worker = Thread(target=loop, name="beta-programme-playlists", daemon=True)
            if enabled:
                worker.start()
            try:
                yield
            finally:
                stop.set()
                if enabled:
                    await asyncio.to_thread(worker.join, 20)

    application.router.lifespan_context = lifespan

    @application.get("/api/ai-beta/programme-playlists")
    def programme_playlists(user: CurrentUser, response: Response) -> dict[str, Any]:
        if user.organization_id != organization:
            raise HTTPException(404, "Beta programme sources unavailable")
        response.headers["Cache-Control"] = "private, no-store"
        return status(root, enabled=enabled)
