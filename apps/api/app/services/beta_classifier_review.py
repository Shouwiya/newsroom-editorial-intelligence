"""Beta-only, read-only presentation of offline real-metadata research results.

No inference, ORM writes, ground-truth labels or production gate changes.
"""

from __future__ import annotations

import csv
import json
from collections import Counter
from datetime import UTC, date, datetime, timedelta
from io import BytesIO, StringIO
from pathlib import Path
from typing import Annotated, Any, Literal
from zipfile import ZIP_DEFLATED, ZipFile
from zoneinfo import ZoneInfo

from fastapi import FastAPI, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator

from app.metadata_pilot import MAX_RESEARCH_VIDEOS, csv_safe
from app.security import CurrentUser
from app.services.research_dunya_programs import DUNYA_PROGRAMS, front_type_checks
from app.services.research_geo_programs import VERSION as GEO_METADATA_VERSION
from app.services.research_geo_programs import geo_metadata, link_geo_programmes
from app.services.research_nuqta_sequence import sequence_window
from app.services.research_off_record import OffRecordSources
from app.services.research_off_record import revalidate as revalidate_off_record
from app.services.research_off_record import sample_summary as off_record_summary
from app.services.research_program_identity import RESEARCH_CHANNEL_IDS, RESEARCH_SHOW_ALIASES
from app.services.research_report_policy import NUQTA_FULL_PLAYLIST, publisher_report_policy
from app.services.research_reporters import ReportersSources
from app.services.research_reporters import derive as derive_reporters

UploadClass = Literal["clip", "full_program", "unknown"]


class Prediction(BaseModel):
    prediction: UploadClass
    confidence: float = Field(ge=0, le=1)
    probabilities: dict[UploadClass, Annotated[float, Field(ge=0, le=1)]]
    decision_type: Literal["predicted", "abstained"]
    model_version: str

    @field_validator("probabilities")
    @classmethod
    def complete_probabilities(cls, value: dict[UploadClass, float]) -> dict[UploadClass, float]:
        if set(value) != {"clip", "full_program", "unknown"} or abs(sum(value.values()) - 1) > 1e-5:
            raise ValueError("Expected all three class probabilities summing to one")
        return value


class SavedUpload(BaseModel):
    # An allowlist deliberately drops any unrelated / evaluation-only JSON keys.
    video_id: str = Field(pattern=r"^[A-Za-z0-9_-]{11}$")
    channel: Literal["GNN", "Geo", "ARY", "Samaa", "Dunya"]
    title: str = Field(min_length=1, max_length=500)
    duration_seconds: int | None = Field(ge=0)
    published_at: datetime
    observed_at: datetime
    source: Literal["youtube_api"]
    view_count: int | None = Field(ge=0)
    classification: Prediction
    program: str | None
    program_basis: str
    episode_date: date | None
    date_basis: str
    episode_method: (
        Literal[
            "explicit_title",
            "upload_sequence",
            "explicit_description",
            "description_match",
            "nuqta_upload_sequence",
            "dunya_upload_sequence",
            "geo_description_header",
            "geo_publication_fallback",
            "geo_upload_sequence",
            "reporters_description_header",
            "reporters_crosschannel_window",
            "off_record_description_header",
            "off_record_crosschannel_window",
            "unresolved",
        ]
        | None
    ) = None
    description_sha256: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    synopsis_sha256: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    description_scope_exclusion: Literal["short_form", "non_programme"] | None = None
    description_show_conflict: bool = False
    episode_check: (
        Literal["supported", "unavailable", "different", "ambiguous", "conflict"] | None
    ) = None
    playlist_id: str | None = Field(default=None, pattern=r"^PL[A-Za-z0-9_-]+$")
    anchor_video_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{11}$")
    next_anchor_video_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{11}$")
    dated_anchor_candidate: bool = False
    playlist_kinds: list[Literal["full", "clips", "mixed", "shorts"]] = []
    playlist_type_conflict: bool = False
    playlist_ids: list[Annotated[str, Field(pattern=r"^PL[A-Za-z0-9_-]+$")]] = []
    geo_metadata_version: Literal["geo-show-header-v1"] | None = None
    geo_report_card_sequence: bool = False
    geo_sequence: bool = False
    geo_description_prefix: str | None = Field(default=None, max_length=5000)
    reporters_version: Literal["reporters-crosschannel-v1"] | None = None
    off_record_version: Literal["off-record-crosschannel-v1"] | None = None
    source_channel_id: str | None = Field(default=None, pattern=r"^UC[A-Za-z0-9_-]{22}$")
    source_channel_name: (
        Literal["ARY News", "The Reporters", "OFF THE RECORD - Kashif Abbasi"] | None
    ) = None
    geo_playlist_ids: list[Annotated[str, Field(pattern=r"^PL[A-Za-z0-9_-]+$")]] = Field(
        default=[], max_length=64
    )

    @field_validator("published_at", "observed_at")
    @classmethod
    def timezone_required(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("Timezone required")
        return value.astimezone(UTC)


class PlaylistObservation(BaseModel):
    playlist_id: str = Field(pattern=r"^PL[A-Za-z0-9_-]+$")
    title: str = Field(max_length=500)
    item_count: int = Field(ge=0, le=100000)
    api_requests: int = Field(ge=1, le=400)
    observed_at: datetime

    @field_validator("observed_at")
    @classmethod
    def timezone_required(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("Timezone required")
        return value.astimezone(UTC)


class PublicationSequenceAnchor(BaseModel):
    video_id: str = Field(pattern=r"^[A-Za-z0-9_-]{11}$")
    published_at: datetime
    report_date: date

    @model_validator(mode="after")
    def publication_day(self) -> PublicationSequenceAnchor:
        if (
            self.published_at.tzinfo is None
            or self.report_date != self.published_at.astimezone(ZoneInfo("Asia/Karachi")).date()
        ):
            raise ValueError("Full boundary requires its actual PKT publication day")
        return self


class PlaylistResearch(BaseModel):
    playlist_id: str = Field(pattern=r"^PL[A-Za-z0-9_-]+$")
    channel_id: str
    channel: Literal["GNN", "Geo", "ARY", "Samaa", "Dunya"]
    program: str
    title: str = Field(max_length=500)
    item_count: int = Field(ge=0, le=100000)
    pages: int = Field(ge=1, le=400)
    api_requests: int = Field(ge=1, le=400)
    observed_at: datetime
    scan_complete: Literal[True]
    matched_uploads: int = Field(ge=0, le=MAX_RESEARCH_VIDEOS)
    new_program_matches: int = Field(ge=0, le=MAX_RESEARCH_VIDEOS)
    sequence_proposals: int = Field(ge=0, le=MAX_RESEARCH_VIDEOS)
    conflicts: int = Field(ge=0, le=MAX_RESEARCH_VIDEOS)
    dated_anchor_candidates: int = Field(ge=0, le=100000)
    max_interval_hours: float = Field(ge=1, le=72)
    classifications_changed: Literal[0]
    sequence_enabled: bool = True  # Existing GNN-only caches predate this explicit field.
    anchor_type_disagreements: int = Field(default=0, ge=0, le=MAX_RESEARCH_VIDEOS)
    playlist_type_conflicts: int = Field(default=0, ge=0, le=MAX_RESEARCH_VIDEOS)
    description_show_matches: int = Field(default=0, ge=0, le=MAX_RESEARCH_VIDEOS)
    description_dates: int = Field(default=0, ge=0, le=MAX_RESEARCH_VIDEOS)
    description_episode_proposals: int = Field(default=0, ge=0, le=MAX_RESEARCH_VIDEOS)
    description_unresolved: int = Field(default=0, ge=0, le=MAX_RESEARCH_VIDEOS)
    geo_metadata_enabled: bool = False
    geo_header_dates: int = Field(default=0, ge=0, le=MAX_RESEARCH_VIDEOS)
    geo_missing_playlist: int = Field(default=0, ge=0, le=MAX_RESEARCH_VIDEOS)
    geo_excluded_formats: int = Field(default=0, ge=0, le=MAX_RESEARCH_VIDEOS)
    geo_sequence_enabled: bool = False
    geo_sequence_proposals: int = Field(default=0, ge=0, le=MAX_RESEARCH_VIDEOS)
    geo_sequence_pending: int = Field(default=0, ge=0, le=MAX_RESEARCH_VIDEOS)
    nuqta_sequence_enabled: bool = False
    nuqta_sequence_anchors: list[PublicationSequenceAnchor] = Field(default=[], max_length=64)
    nuqta_sequence_proposals: int = Field(default=0, ge=0, le=MAX_RESEARCH_VIDEOS)
    nuqta_sequence_supported: int = Field(default=0, ge=0, le=MAX_RESEARCH_VIDEOS)
    nuqta_sequence_conflicts: int = Field(default=0, ge=0, le=MAX_RESEARCH_VIDEOS)
    dunya_sequence_enabled: bool = False
    dunya_sequence_anchors: list[PublicationSequenceAnchor] = Field(default=[], max_length=64)
    dunya_sequence_proposals: int = Field(default=0, ge=0, le=MAX_RESEARCH_VIDEOS)
    dunya_sequence_supported: int = Field(default=0, ge=0, le=MAX_RESEARCH_VIDEOS)
    dunya_sequence_conflicts: int = Field(default=0, ge=0, le=MAX_RESEARCH_VIDEOS)
    unresolved_reasons: dict[str, int]
    playlists: list[PlaylistObservation] = []

    @model_validator(mode="after")
    def configured_identity(self) -> PlaylistResearch:
        if (
            self.channel_id != RESEARCH_CHANNEL_IDS[self.channel]
            or self.program not in RESEARCH_SHOW_ALIASES[self.channel]
            or self.channel != "GNN"
            and (self.sequence_enabled or self.sequence_proposals)
        ):
            raise ValueError("Research playlist channel/program/sequence identity mismatch")
        if (
            self.geo_sequence_enabled or self.geo_sequence_proposals or self.geo_sequence_pending
        ) and (self.channel != "Geo" or not self.geo_sequence_enabled):
            raise ValueError("Geo sequence summary must be explicitly enabled for a Geo show")
        if (
            self.nuqta_sequence_enabled
            or self.nuqta_sequence_anchors
            or self.nuqta_sequence_proposals
            or self.nuqta_sequence_supported
            or self.nuqta_sequence_conflicts
        ):
            if (
                self.channel != "Dunya"
                or self.program != "Nuqta e Nazar"
                or not self.nuqta_sequence_enabled
                or not self.nuqta_sequence_anchors
                or NUQTA_FULL_PLAYLIST
                not in {self.playlist_id, *(p.playlist_id for p in self.playlists)}
                or len({a.video_id for a in self.nuqta_sequence_anchors})
                != len(self.nuqta_sequence_anchors)
                or any(a.published_at > self.observed_at for a in self.nuqta_sequence_anchors)
            ):
                raise ValueError("Nuqta sequence evidence cannot cross show/source boundaries")
        if (
            self.dunya_sequence_enabled
            or self.dunya_sequence_anchors
            or self.dunya_sequence_proposals
            or self.dunya_sequence_supported
            or self.dunya_sequence_conflicts
        ):
            config = DUNYA_PROGRAMS["On the Front"]
            if (
                self.channel != "Dunya"
                or self.program != config.name
                or not self.dunya_sequence_enabled
                or not self.dunya_sequence_anchors
                or config.full_playlist
                not in {self.playlist_id, *(p.playlist_id for p in self.playlists)}
                or len({a.video_id for a in self.dunya_sequence_anchors})
                != len(self.dunya_sequence_anchors)
                or any(a.published_at > self.observed_at for a in self.dunya_sequence_anchors)
            ):
                raise ValueError("Dunya sequence evidence cannot cross show/source boundaries")
        return self

    @field_validator("observed_at")
    @classmethod
    def timezone_required(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("Timezone required")
        return value.astimezone(UTC)


def load_results(parent: Path) -> dict[str, Any]:
    """Read the newest marked run, rejecting stale/corrupt data without a fallback."""
    try:
        candidates = sorted(
            (
                p
                for p in parent.iterdir()
                if p.is_dir() and not p.is_symlink() and (p / "PRIVATE_RESEARCH_ONLY").is_file()
            ),
            key=lambda p: p.stat().st_ctime_ns,
            reverse=True,
        )
        if not candidates:
            raise FileNotFoundError
        root = candidates[0]
        if (
            root / "PRIVATE_RESEARCH_ONLY"
        ).read_text() != "Private offline classifier research v1\n":
            raise ValueError("Unexpected marker")
        source = root / "predictions.json"
        if source.is_symlink():
            raise ValueError("Result file must stay in its run directory")
        with source.open("rb") as stream:
            raw = stream.read(20 * 1024 * 1024 + 1)
        if len(raw) > 20 * 1024 * 1024:
            raise ValueError("Oversized results")
        report = json.loads(raw)
        if (
            report["format"] != "private-classifier-research-v1"
            or report["synthetic"] is not False
            or not 1 <= len(report["items"]) <= MAX_RESEARCH_VIDEOS
        ):
            raise ValueError("Wrong research dataset")
        uploads = [SavedUpload.model_validate(row) for row in report["items"]]
        now = datetime.now(UTC)
        if any(r.observed_at > now or r.published_at > r.observed_at for r in uploads):
            raise ValueError("Inconsistent observation times")
        expires = min(r.observed_at for r in uploads) + timedelta(days=30)
        raw_playlists = report.get("playlist_research") or []
        raw_playlists = (
            [raw_playlists] if isinstance(raw_playlists, dict) else raw_playlists
        )  # Existing single-show caches remain readable.
        if not isinstance(raw_playlists, list) or len(raw_playlists) > sum(
            len(shows) for shows in RESEARCH_SHOW_ALIASES.values()
        ):
            raise ValueError("Expected only configured reference shows")
        playlists = [PlaylistResearch.model_validate(p) for p in raw_playlists]
        if len({(p.channel, p.program) for p in playlists}) != len(playlists):
            raise ValueError("Duplicate program summaries")
        for playlist in playlists:
            if playlist.playlists and (
                len({p.playlist_id for p in playlist.playlists}) != len(playlist.playlists)
                or playlist.playlist_id not in {p.playlist_id for p in playlist.playlists}
            ):
                raise ValueError("Invalid source playlist identities")
            observations = [playlist.observed_at, *(p.observed_at for p in playlist.playlists)]
            if any(o > now for o in observations):
                raise ValueError("Future playlist observation")
            expires = min(expires, *(o + timedelta(days=30) for o in observations))
        for upload in uploads:
            upload_playlist = next(
                (
                    p
                    for p in playlists
                    if p.channel == upload.channel and p.program == upload.program
                ),
                None,
            )
            if upload.playlist_ids and (
                not upload_playlist
                or upload.channel != upload_playlist.channel
                or upload.playlist_id not in upload.playlist_ids
                or not set(upload.playlist_ids).issubset(
                    {
                        upload_playlist.playlist_id,
                        *(p.playlist_id for p in upload_playlist.playlists),
                    }
                )
            ):
                raise ValueError("Upload provenance belongs to a different program")
            if upload.episode_method == "upload_sequence" and (
                not upload_playlist
                or not upload_playlist.sequence_enabled
                or upload.channel != upload_playlist.channel
                or upload.program != upload_playlist.program
                or upload.playlist_id
                not in {
                    upload_playlist.playlist_id,
                    *(p.playlist_id for p in upload_playlist.playlists),
                }
                or upload.episode_date is None
                or upload.anchor_video_id is None
                or upload.next_anchor_video_id is None
            ):
                raise ValueError("Sequence proposal lacks matching playlist/anchor evidence")
        if expires <= now:
            raise HTTPException(410, "Research observations expired; use fresh source metadata")
        items = [row.model_dump(mode="json") for row in uploads]
        geo_sources = {
            source.playlist_id: {
                "playlist_id": source.playlist_id,
                "program": p.program,
                "title": source.title,
            }
            for p in playlists
            if p.channel == "Geo"
            for source in p.playlists
        }
        expected_geo = {}
        geo_sequence_programs = {
            p.program for p in playlists if p.channel == "Geo" and p.geo_sequence_enabled
        }
        for item in items:
            if item["geo_metadata_version"] is not None:
                if (
                    item["channel"] != "Geo"
                    or item["geo_metadata_version"] != GEO_METADATA_VERSION
                    or item["geo_description_prefix"] is None
                    or not item["description_sha256"]
                    or len(set(item["geo_playlist_ids"])) != len(item["geo_playlist_ids"])
                    or not set(item["geo_playlist_ids"]).issubset(geo_sources)
                ):
                    raise ValueError("Geo metadata evidence cannot cross source/channel boundaries")
                if (item["geo_sequence"] or item["geo_report_card_sequence"]) and (
                    item["program"] not in geo_sequence_programs
                ):
                    raise ValueError("Geo sequence proposal lacks an enabled show summary")
                sources = [geo_sources[p] for p in item["geo_playlist_ids"]]
                decision = geo_metadata(
                    item,
                    item["geo_description_prefix"],
                    sources,
                    report_card_sequence=item["geo_report_card_sequence"],
                    programme_sequence=item["geo_sequence"],
                )
                expected_geo[item["video_id"]] = {
                    **item,
                    **decision,
                    "anchor_video_id": None,
                    "next_anchor_video_id": None,
                }
                expected_ids = sorted(
                    s["playlist_id"] for s in sources if s["program"] == item["program"]
                )
                if sorted(item["playlist_ids"]) != expected_ids:
                    raise ValueError("Geo membership cross-check differs from source IDs")
                item["geo_evidence"] = decision["geo_evidence"]
            elif (
                item["geo_description_prefix"] is not None
                or item["geo_playlist_ids"]
                or item["geo_report_card_sequence"]
                or item["geo_sequence"]
                or item["episode_method"]
                in {"geo_description_header", "geo_publication_fallback", "geo_upload_sequence"}
            ):
                raise ValueError("Geo proposals require their original source evidence")
            item.pop("geo_description_prefix")  # Show only extracted headers, not all source prose.
        geo_by_id = {r["video_id"]: r for r in items}
        for expected_geo_row in link_geo_programmes(list(expected_geo.values())):
            item = geo_by_id[expected_geo_row["video_id"]]
            for key in (
                "program",
                "program_basis",
                "episode_date",
                "episode_method",
                "date_basis",
                "description_show_conflict",
                "description_scope_exclusion",
                "playlist_type_conflict",
                "anchor_video_id",
                "next_anchor_video_id",
            ):
                if item.get(key) != expected_geo_row.get(key):
                    raise ValueError("Geo show/date/type proposal differs from its source evidence")
            item["geo_evidence"] = expected_geo_row["geo_evidence"]
        reporters = (
            ReportersSources.model_validate(report["reporters_sources"])
            if report.get("reporters_sources")
            else None
        )
        if reporters:
            expected_reporters = derive_reporters(items, reporters)
            for item, expected_reporters_row in zip(items, expected_reporters, strict=True):
                if "reporters_evidence" not in expected_reporters_row:
                    if (
                        not item["off_record_version"]
                        and (item["source_channel_id"] or item["source_channel_name"])
                        or item["episode_method"]
                        in {"reporters_description_header", "reporters_crosschannel_window"}
                    ):
                        raise ValueError("Source-uploader metadata lacks Reporters evidence")
                    continue
                for key in (
                    "reporters_version",
                    "source_channel_id",
                    "source_channel_name",
                    "program",
                    "program_basis",
                    "episode_date",
                    "episode_method",
                    "date_basis",
                    "anchor_video_id",
                    "next_anchor_video_id",
                ):
                    if item.get(key) != expected_reporters_row.get(key):
                        raise ValueError("Reporters proposal differs from original source evidence")
                item["reporters_evidence"] = expected_reporters_row["reporters_evidence"]
        elif any(
            item["reporters_version"]
            or not item["off_record_version"]
            and (item["source_channel_id"] or item["source_channel_name"])
            or item["episode_method"]
            in {"reporters_description_header", "reporters_crosschannel_window"}
            for item in items
        ):
            raise ValueError("Reporters proposals require original source observations")
        off_record = None
        if report.get("off_record_sources"):
            off_sources = OffRecordSources.model_validate(report["off_record_sources"])
            items = revalidate_off_record(items, off_sources)
            sample = [
                SavedUpload.model_validate(r).model_dump(mode="json")
                for r in report["off_record_sample_items"]
            ]
            if {r["video_id"] for r in sample} != {v.video_id for v in off_sources.videos} or (
                len(sample) != len(off_sources.videos)
            ):
                raise ValueError("Off the Record sample/source IDs differ")
            sample = revalidate_off_record(sample, off_sources)
            for sample_row in sample:
                sample_policy = publisher_report_policy(sample_row, basis="episode")
                if sample_policy:
                    sample_row["report_policy"] = sample_policy
            off_record = off_record_summary(sample, off_sources)
        elif report.get("off_record_sample_items") or any(
            r["off_record_version"]
            or r["episode_method"]
            in {"off_record_description_header", "off_record_crosschannel_window"}
            or r["source_channel_id"] == "UCo9zKsIzs0C1ewWnFaYl9hA"
            for r in items
        ):
            raise ValueError("Off the Record proposals require original source observations")
        for item in items:
            policy = publisher_report_policy(item)
            if policy:
                item["report_policy"] = policy
            if item["channel"] == "Dunya" and item["program"] == "On the Front":
                item["type_checks"] = front_type_checks(item)
        by_id = {r["video_id"]: r for r in items}
        if len(by_id) != len(items):
            raise ValueError("Duplicate source IDs")
        for row in items:
            if row["episode_method"] in {"nuqta_upload_sequence", "dunya_upload_sequence"}:
                config = DUNYA_PROGRAMS.get(row["program"])
                nuqta_summary = next(
                    (
                        p
                        for p in playlists
                        if p.channel == row["channel"] and p.program == row["program"]
                    ),
                    None,
                )
                if (
                    row["channel"] != "Dunya"
                    or not config
                    or row["episode_method"] != config.sequence_method
                    or not nuqta_summary
                    or not getattr(nuqta_summary, f"{config.sequence_prefix}_sequence_enabled")
                    or (row.get("report_policy") or row["classification"])[
                        "classification" if row.get("report_policy") else "prediction"
                    ]
                    != "clip"
                    or row["description_scope_exclusion"]
                    or row["description_show_conflict"]
                    or not row["description_sha256"]
                    or config.full_playlist in row["playlist_ids"]
                    or set(row["playlist_kinds"]) >= {"full", "clips"}
                ):
                    raise ValueError("Invalid Dunya show sequence proposal scope/type")
                previous, following, _ = sequence_window(
                    row["published_at"],
                    [
                        a.model_dump(mode="json")
                        for a in getattr(
                            nuqta_summary, f"{config.sequence_prefix}_sequence_anchors"
                        )
                    ],
                )
                if (
                    not previous
                    or not following
                    or row["anchor_video_id"] != previous["video_id"]
                    or row["next_anchor_video_id"] != following["video_id"]
                    or row["episode_date"] != previous["report_date"]
                ):
                    raise ValueError("Dunya sequence must use its actual adjacent full boundaries")
                if any(
                    r["video_id"] in {previous["video_id"], following["video_id"]}
                    and (
                        r["program"] != row["program"]
                        or r["description_show_conflict"]
                        or set(r["playlist_kinds"]) >= {"full", "clips"}
                        or r["description_scope_exclusion"]
                    )
                    for r in items
                ):
                    raise ValueError("Conflicting full-programme boundary cannot link a clip")
                matches = [
                    r
                    for r in items
                    if r["channel"] == "Dunya"
                    and r["program"] == row["program"]
                    and (r.get("report_policy") or {}).get("classification") == "full_program"
                    and row["synopsis_sha256"]
                    and r["synopsis_sha256"] == row["synopsis_sha256"]
                ]
                expected = (
                    "supported"
                    if len(matches) == 1 and matches[0]["video_id"] == previous["video_id"]
                    else "conflict"
                    if len(matches) == 1
                    else "ambiguous"
                    if matches
                    else "different"
                    if row["synopsis_sha256"]
                    else "unavailable"
                )
                original_anchor = by_id.get(previous["video_id"])
                if (
                    expected == "conflict"
                    or row["episode_check"] != expected
                    or original_anchor
                    and (
                        original_anchor["channel"] != "Dunya"
                        or original_anchor["program"] != row["program"]
                        or original_anchor["episode_date"]
                        and original_anchor["episode_date"] != row["episode_date"]
                    )
                ):
                    raise ValueError("Dunya sequence contradicts description/date evidence")
                continue
            if row["episode_method"] not in {"explicit_description", "description_match"}:
                continue
            config = DUNYA_PROGRAMS.get(row["program"])
            if (
                row["channel"] != "Dunya"
                or not config
                or not row["description_sha256"]
                or not row["episode_date"]
                or row["description_show_conflict"]
            ):
                raise ValueError("Description evidence must stay inside audited Dunya research")
            if row["episode_method"] == "explicit_description":
                if (row.get("report_policy") or {}).get("classification") != "full_program":
                    raise ValueError("Description date requires its full-programme source")
                continue
            anchor = by_id.get(row["anchor_video_id"])
            if (
                not anchor
                or anchor is row
                or anchor["channel"] != row["channel"]
                or anchor["program"] != row["program"]
                or (anchor.get("report_policy") or {}).get("classification") != "full_program"
                or not anchor["description_sha256"]
                or anchor["episode_method"] not in {"explicit_title", "explicit_description"}
                or anchor["episode_date"] != row["episode_date"]
                or not row["synopsis_sha256"]
                or anchor["synopsis_sha256"] != row["synopsis_sha256"]
                or (row.get("report_policy") or row["classification"])[
                    "classification" if row.get("report_policy") else "prediction"
                ]
                != "clip"
                or config.full_playlist in row["playlist_ids"]
                or row["description_scope_exclusion"]
                or not -timedelta(hours=6)
                <= (
                    datetime.fromisoformat(row["published_at"])
                    - datetime.fromisoformat(anchor["published_at"])
                )
                <= timedelta(hours=36)
                or sum(
                    r["channel"] == "Dunya"
                    and r["program"] == row["program"]
                    and config.full_playlist in r["playlist_ids"]
                    and r["synopsis_sha256"] == row["synopsis_sha256"]
                    for r in items
                )
                != 1
            ):
                raise ValueError("Synopsis proposal lacks unique matching full-programme evidence")
        groups = []
        grouped_ids: set[str] = set()
        for group in report["groups"]:
            identifiers = group["videos"]
            if not identifiers or len(set(identifiers)) != len(identifiers):
                raise ValueError("Invalid group")
            for identifier in identifiers:
                row = by_id[identifier]
                if (
                    identifier in grouped_ids
                    or not row["program"]
                    or row["channel"] != group["channel"]
                    or row["program"] != group["program"]
                    or row["episode_date"] != group["episode_date"]
                ):
                    raise ValueError("Conflicting group / channel identity")
                grouped_ids.add(identifier)
            groups.append({k: group[k] for k in ("channel", "program", "episode_date", "videos")})
        summaries = [p.model_dump(mode="json") for p in playlists]
        for summary in summaries:
            summary["publisher_rule_uploads"] = sum(
                bool(row.get("report_policy"))
                for row in items
                if row["channel"] == summary["channel"] and row["program"] == summary["program"]
            )
            summary["publisher_rule_conflicts"] = sum(
                bool(row.get("report_policy")) and row["playlist_type_conflict"]
                for row in items
                if row["channel"] == summary["channel"] and row["program"] == summary["program"]
            )
            for kind in ("clip", "full_program"):
                summary[f"publisher_{kind}_rule_uploads"] = sum(
                    (row.get("report_policy") or {}).get("classification") == kind
                    for row in items
                    if row["channel"] == summary["channel"] and row["program"] == summary["program"]
                )
        return {
            "synthetic": False,
            "research_only": True,
            "accuracy": None,
            "generated_at": report["generated_at"],
            "expires_at": expires.isoformat(),
            "model": {k: report["model"][k] for k in ("family", "model_sha256", "threshold")},
            "items": items,
            "groups": groups,
            "playlist_research": summaries[0] if summaries else None,
            "playlist_programs": summaries,
            "off_record_research": off_record,
            "collection_scope": {
                k: report["collection_scope"][k] for k in ("start_date", "end_date", "api_requests")
            }
            if report.get("collection_scope", {}).get("format") == "real-report-intake-v2"
            else None,
            "reporters_research": {
                "scope": (
                    "ARY programme group across two approved uploaders; "
                    "not ARY-main-only channel performance"
                ),
                "api_requests": reporters.api_requests,
                "supplemental_uploads": sum(
                    r["source_channel_id"] == "UC35hopk2N0bfT5e6yr9Em3g" for r in items
                ),
                "sequence_proposals": sum(
                    r["episode_method"] == "reporters_crosschannel_window" for r in items
                ),
                "retention": "Original per-video observation timestamps retained",
            }
            if reporters
            else None,
        }
    except HTTPException:
        raise
    except (OSError, ValueError, KeyError, TypeError, ValidationError) as exc:
        raise HTTPException(
            409,
            "Offline classifier results unavailable. Run Launch Private AI Demo.cmd first; "
            "no synthetic fallback was substituted.",
        ) from exc


def matches(row: dict[str, Any], channel: str, program: str, prediction: str, q: str) -> bool:
    return (
        (not channel or row["channel"] == channel)
        and (not program or row["program"] == program)
        and (not prediction or row["classification"]["prediction"] == prediction)
        and (not q or q.casefold() in row["title"].casefold())
    )


def review_page(
    report: dict[str, Any],
    *,
    view: str,
    channel: str,
    program: str,
    prediction: str,
    q: str,
    offset: int,
    limit: int,
) -> dict[str, Any]:
    all_rows = report["items"]
    rows = [r for r in all_rows if matches(r, channel, program, prediction, q)]
    by_id = {r["video_id"]: r for r in all_rows}
    ids = {r["video_id"] for r in rows}
    groups = [g for g in report["groups"] if any(i in ids for i in g["videos"])]
    result_groups = []
    if view == "groups":
        total = len(groups)
        for group in groups[offset : offset + limit]:
            selected = [by_id[i] for i in group["videos"] if i in ids]
            selected.sort(
                key=lambda r: (
                    r["classification"]["prediction"] != "full_program",
                    r["published_at"],
                ),
                reverse=False,
            )
            result_groups.append(
                {
                    **group,
                    "videos": [r["video_id"] for r in selected[:5]],
                    "matching_uploads": len(selected),
                    "counts": dict(
                        Counter(by_id[i]["classification"]["prediction"] for i in group["videos"])
                    ),
                }
            )
        selected_ids = {i for g in result_groups for i in g["videos"]}
        visible_rows = [r for r in rows if r["video_id"] in selected_ids]
    else:
        if view == "unassigned":
            rows = [r for r in rows if not r["program"] or not r["episode_date"]]
        total = len(rows)
        visible_rows = rows[offset : offset + limit]
    return {k: v for k, v in report.items() if k not in {"items", "groups"}} | {
        "channels": sorted({r["channel"] for r in all_rows}),
        "programs": sorted({r["program"] for r in all_rows if r["program"]}),
        "totals": {
            "videos": len(all_rows),
            "counts": dict(Counter(r["classification"]["prediction"] for r in all_rows)),
            "episode_candidates": sum(bool(g["episode_date"]) for g in report["groups"]),
            "program_inboxes": sum(not g["episode_date"] for g in report["groups"]),
        },
        "view": view,
        "total": total,
        "offset": offset,
        "limit": limit,
        "items": visible_rows,
        "groups": result_groups,
    }


def review_csv(rows: list[dict[str, Any]]) -> str:
    output = StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(
        [
            "video_id",
            "channel",
            "title",
            "duration_seconds",
            "published_at",
            "observed_at",
            "predicted_class",
            "model_score",
            "proposed_program",
            "proposed_episode_date",
            "source_url",
            "confirmed_class",
            "confirmed_program",
            "confirmed_episode_date",
            "review_notes",
            "source_channel_id",
            "source_channel_name",
        ]
    )
    for r in rows:
        writer.writerow(
            [
                csv_safe(v)
                for v in [
                    r["video_id"],
                    r["channel"],
                    r["title"],
                    r["duration_seconds"],
                    r["published_at"],
                    r["observed_at"],
                    r["classification"]["prediction"],
                    r["classification"]["confidence"],
                    r["program"],
                    r["episode_date"],
                    f"https://www.youtube.com/watch?v={r['video_id']}",
                    "",
                    "",
                    "",
                    "",
                    r.get("source_channel_id") or RESEARCH_CHANNEL_IDS[r["channel"]],
                    r.get("source_channel_name") or r["channel"],
                ]
            ]
        )
    return output.getvalue()


def mount_review(application: FastAPI, organization: str, parent: Path) -> None:
    def source(user: CurrentUser, request: Request, *, csv_export: bool = False) -> dict[str, Any]:
        if user.organization_id != organization:
            raise HTTPException(404, "Research workspace unavailable")
        allowed = {"channel", "program", "prediction", "q"}
        if not csv_export:
            allowed |= {"view", "offset", "limit"}
        if set(request.query_params) - allowed:
            raise HTTPException(422, "Unsupported research selector")
        return load_results(parent)

    @application.get("/api/ai-beta/classifier-review")
    def get_review(
        user: CurrentUser,
        request: Request,
        response: Response,
        view: Literal["groups", "uploads", "unassigned"] = "groups",
        channel: str = "",
        program: str = "",
        prediction: Literal["", "clip", "full_program", "unknown"] = "",
        q: str = Query(default="", max_length=200),
        offset: int = Query(default=0, ge=0),
        limit: int = Query(default=20, ge=1, le=50),
    ) -> dict[str, Any]:
        report = source(user, request)
        response.headers["Cache-Control"] = "private, no-store"
        return review_page(
            report,
            view=view,
            channel=channel,
            program=program,
            prediction=prediction,
            q=q.strip(),
            offset=offset,
            limit=limit,
        )

    @application.get("/api/ai-beta/classifier-review/export.csv")
    def export_review(
        user: CurrentUser,
        request: Request,
        channel: str = "",
        program: str = "",
        prediction: Literal["", "clip", "full_program", "unknown"] = "",
        q: str = Query(default="", max_length=200),
    ) -> Response:
        report = source(user, request, csv_export=True)
        rows = [r for r in report["items"] if matches(r, channel, program, prediction, q.strip())]
        return Response(
            "\ufeff" + review_csv(rows),
            media_type="text/csv",
            headers={
                "Cache-Control": "private, no-store",
                "Content-Disposition": 'attachment; filename="real-metadata-classifier-review.csv"',
            },
        )

    def daily_source(user: CurrentUser, request: Request) -> dict[str, Any]:
        if user.organization_id != organization:
            raise HTTPException(404, "Research workspace unavailable")
        if set(request.query_params) - {"report_date", "basis"}:
            raise HTTPException(422, "Unsupported research selector")
        return load_results(parent)

    @application.get("/api/ai-beta/classifier-review/daily-report")
    def daily(
        user: CurrentUser,
        request: Request,
        response: Response,
        report_date: date | None = None,
        basis: Literal["episode", "publication"] = "episode",
    ) -> dict[str, Any]:
        from app.services.research_daily_report import daily_report

        response.headers["Cache-Control"] = "private, no-store"
        return daily_report(daily_source(user, request), report_date, basis=basis)

    @application.get("/api/ai-beta/classifier-review/daily-report.xlsx")
    def daily_xlsx(
        user: CurrentUser,
        request: Request,
        report_date: date | None = None,
        basis: Literal["episode", "publication"] = "episode",
    ) -> Response:
        from app.services.beta_report_export import export_research_workbook
        from app.services.research_daily_report import daily_report

        report = daily_report(daily_source(user, request), report_date, basis=basis)
        prefix = (
            "research-published-uploads" if basis == "publication" else "research-program-report"
        )
        return Response(
            export_research_workbook(report),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={
                "Cache-Control": "private, no-store",
                "Content-Disposition": (
                    f'attachment; filename="{prefix}-{report["report_date"]}.xlsx"'
                ),
            },
        )

    @application.get("/api/ai-beta/classifier-review/week.zip")
    def week_zip(
        user: CurrentUser,
        request: Request,
        basis: Literal["episode", "publication"] = "episode",
    ) -> Response:
        from app.services.beta_report_export import export_research_workbook
        from app.services.research_daily_report import available_days, daily_report

        report = daily_source(user, request)
        prefix = (
            "research-published-uploads" if basis == "publication" else "research-program-report"
        )
        buffer = BytesIO()
        with ZipFile(buffer, "w", ZIP_DEFLATED) as archive:
            for day in available_days(report):
                archive.writestr(
                    f"{prefix}-{day}.xlsx",
                    export_research_workbook(
                        daily_report(report, date.fromisoformat(day), basis=basis)
                    ),
                )
        return Response(
            buffer.getvalue(),
            media_type="application/zip",
            headers={
                "Cache-Control": "private, no-store",
                "Content-Disposition": (
                    'attachment; filename="research-published-uploads.zip"'
                    if basis == "publication"
                    else 'attachment; filename="research-daily-program-reports.zip"'
                ),
            },
        )
