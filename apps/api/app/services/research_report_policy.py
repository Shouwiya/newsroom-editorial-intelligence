"""Explicit beta reporting conventions, never model labels or production rules."""

from __future__ import annotations

from typing import Any
from zoneinfo import ZoneInfo

from app.metadata_pilot import aware
from app.services.research_dunya_programs import (
    FRONT_CLIPS_PLAYLIST,
    FRONT_FULL_PLAYLIST,
)
from app.services.research_dunya_programs import (
    NUQTA_FULL_PLAYLIST as NUQTA_FULL_PLAYLIST,
)
from app.services.research_geo_programs import geo_report_policy
from app.services.research_off_record import report_policy as off_record_policy
from app.services.research_reporters import report_policy as reporters_policy

STRAIGHT_TALK_FULL_PLAYLIST = "PLlnT0gly5Xc7Xi7NZLFH2jAs6giXV_vCh"


def _front_policy(row: dict[str, Any], basis: str) -> dict[str, Any] | None:
    sources, kinds = set(row.get("playlist_ids", [])), set(row.get("playlist_kinds", []))
    full = FRONT_FULL_PLAYLIST in sources and "full" in kinds
    clip = FRONT_CLIPS_PLAYLIST in sources and "clips" in kinds
    if (
        full == clip
        or "shorts" in kinds
        or kinds >= {"full", "clips"}
        or row.get("description_show_conflict")
        or row.get("description_scope_exclusion")
    ):
        return None
    classification, playlist = (
        ("full_program", FRONT_FULL_PLAYLIST) if full else ("clip", FRONT_CLIPS_PLAYLIST)
    )
    day = aware(row["published_at"]).astimezone(ZoneInfo("Asia/Karachi")).date().isoformat()
    method = "upload_date_pkt"
    if basis == "episode":
        allowed = (
            {"explicit_title", "explicit_description"}
            if full
            else {"explicit_title", "description_match", "dunya_upload_sequence"}
        )
        if not row.get("episode_date") or row.get("episode_method") not in allowed:
            return None
        day, method = str(row["episode_date"]), row["episode_method"]
    elif basis != "publication":
        return None
    date_basis = (
        "PKT upload date" if basis == "publication" else "a provisional metadata episode link"
    )
    return {
        "classification": classification,
        "method": "publisher_playlist_rule",
        "playlist_id": playlist,
        "report_date": day,
        "date_method": method,
        "reason": (
            f"User-approved Dunya On the Front {'full-programme' if full else 'Chunks/clip'} "
            f"playlist convention; report date {day} uses "
            f"{date_basis}. "
            "Not verified content membership. Original ML prediction unchanged; duration is "
            "supporting evidence only, never an automatic type decision."
        ),
    }


def publisher_report_policy(
    row: dict[str, Any], *, basis: str = "publication"
) -> dict[str, Any] | None:
    """Exact user-approved publisher type conventions, not learned model labels.

    Call only on the existing verified/fresh research intake. The policy does
    not change the frozen prediction or claim a broadcast/clip-to-episode date.
    Conflicting publisher type evidence still requires review.
    """
    if row.get("reporters_evidence"):
        return reporters_policy(row, basis)
    if row.get("off_record_evidence"):
        return off_record_policy(row, basis)
    if row.get("channel") == "Geo":
        return geo_report_policy(row, basis)
    if row.get("channel") == "Dunya" and row.get("program") == "On the Front":
        return _front_policy(row, basis)
    kinds = set(row.get("playlist_kinds", []))
    if kinds & {"clips", "shorts"}:
        return None
    if (
        row.get("channel") == "Samaa"
        and row.get("program") == "Straight Talk"
        and STRAIGHT_TALK_FULL_PLAYLIST in row.get("playlist_ids", [])
        and "full" in kinds
    ):
        playlist, name = STRAIGHT_TALK_FULL_PLAYLIST, "SAMAA Straight Talk Full Programs"
    elif (
        row.get("channel") == "Dunya"
        and row.get("program") == "Nuqta e Nazar"
        and NUQTA_FULL_PLAYLIST in row.get("playlist_ids", [])
        and kinds & {"mixed", "full"}
    ):
        # The playlist is titled 'Nuqta e Nazar', without the word 'full'.
        # This is the user's explicit source convention, not a title heuristic.
        playlist, name = NUQTA_FULL_PLAYLIST, "Dunya Nuqta e Nazar full-programme"
    else:
        return None
    day = aware(row["published_at"]).astimezone(ZoneInfo("Asia/Karachi")).date().isoformat()
    date_method = "upload_date_pkt"
    date_reason = f"report date {day} uses the upload date in PKT, not verified broadcast date. "
    if basis == "episode":
        # Existing SAMAA convention is publication-only. For Nuqta, a full upload
        # with an explicit show-header date can also appear in the episode proposal.
        if (
            playlist != NUQTA_FULL_PLAYLIST
            or not row.get("episode_date")
            or row.get("episode_method") not in {"explicit_title", "explicit_description"}
        ):
            return None
        day = str(row["episode_date"])
        date_method = row["episode_method"]
        date_reason = (
            f"episode proposal {day} uses an explicit show date in metadata, "
            "not verified broadcast membership. "
        )
    elif basis != "publication":
        return None
    return {
        "classification": "full_program",
        "method": "publisher_playlist_rule",
        "playlist_id": playlist,
        "report_date": day,
        "date_method": date_method,
        "reason": (
            f"User-approved {name} playlist rule; "
            + date_reason
            + "The original ML prediction is unchanged. No clip-to-episode link is established."
        ),
    }
