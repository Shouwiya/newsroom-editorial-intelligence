"""Reference-shaped DAILY research proposals, not confirmed production reports."""

from __future__ import annotations

from datetime import UTC, date, timedelta
from typing import Any, Literal
from zoneinfo import ZoneInfo

from fastapi import HTTPException

from app.metadata_pilot import aware
from app.services.beta_program_report import CHANNELS, PROGRAMS
from app.services.research_program_identity import RESEARCH_PROGRAM_STATUS
from app.services.research_report_policy import publisher_report_policy

PKT = ZoneInfo("Asia/Karachi")
ReportBasis = Literal["episode", "publication"]


def available_days(report: dict[str, Any]) -> list[str]:
    scope = report.get("collection_scope")
    if scope:
        start, end = date.fromisoformat(scope["start_date"]), date.fromisoformat(scope["end_date"])
        if (end - start).days != 6:
            raise HTTPException(409, "Research intake must declare seven inclusive calendar days")
    else:
        last = max(aware(r["observed_at"]) for r in report["items"]).astimezone(PKT).date()
        start, end = last - timedelta(days=7), last - timedelta(days=1)
    return [str(start + timedelta(days=i)) for i in range((end - start).days + 1)]


def daily_report(
    report: dict[str, Any], report_date: date | None = None, *, basis: ReportBasis = "episode"
) -> dict[str, Any]:
    if basis not in {"episode", "publication"}:
        raise HTTPException(422, "Choose episode or publication report basis")
    days = available_days(report)
    selected = str(report_date) if report_date else days[-1]
    if selected not in days:
        raise HTTPException(422, "Choose a date inside the collected research week")
    slots: list[dict[str, Any]] = []
    for label, programs in PROGRAMS:
        columns = []
        for channel, program in zip(CHANNELS, programs, strict=True):
            program_rows = [
                r for r in report["items"] if r["channel"] == channel and r["program"] == program
            ]
            published_rows = [
                r
                for r in program_rows
                if str(aware(r["published_at"]).astimezone(PKT).date()) == selected
            ]
            candidates = (
                published_rows
                if basis == "publication"
                else [r for r in program_rows if r["episode_date"] == selected]
            )
            policies = {r["video_id"]: publisher_report_policy(r, basis=basis) for r in candidates}
            report_types = {}
            for candidate in candidates:
                decision = policies[candidate["video_id"]]
                report_types[candidate["video_id"]] = (
                    decision["classification"]
                    if decision
                    else candidate["classification"]["prediction"]
                )
                geo = candidate.get("geo_evidence")
                if (candidate.get("reporters_evidence") or {}).get("exclude_reason"):
                    report_types[candidate["video_id"]] = "unknown"
                if candidate.get("off_record_evidence") and not decision:
                    report_types[candidate["video_id"]] = "unknown"
                if geo and (
                    not geo.get("report_show_supported", geo["own_show_supported"])
                    or candidate.get("description_scope_exclusion")
                    or candidate.get("description_show_conflict")
                ):
                    report_types[candidate["video_id"]] = "unknown"
            full_count = sum(value == "full_program" for value in report_types.values())
            evidence = []
            for row in candidates:
                policy = policies[row["video_id"]]
                predicted = report_types[row["video_id"]]
                included = predicted in {"clip", "full_program"} and row["view_count"] is not None
                reason = (
                    f"Unverified ML type; {row.get('program_basis', 'stored program proposal')}; "
                    f"{row.get('date_basis', 'explicit title-date proposal')}; "
                    "current observed views"
                )
                if basis == "publication":
                    reason = (
                        f"Published on {selected} PKT; not a clip-to-episode assignment. " + reason
                    )
                if policy:
                    reason = (
                        policy["reason"] + f" ML predicted {row['classification']['prediction']}; "
                        "publisher rule supplies the report type, not a model confidence score."
                    )
                    if row["channel"] == "Dunya" and row["program"] == "On the Front":
                        # Keep the separate show/episode reasoning in evidence exports too.
                        reason += (
                            f" Show evidence: {row.get('program_basis', 'stored proposal')}. "
                            f"Episode evidence: {row.get('date_basis', 'unresolved')}."
                        )
                if row.get("description_show_conflict"):
                    included, reason = False, "Conflicting show evidence; review required"
                elif row.get("geo_evidence") and not row["geo_evidence"].get(
                    "report_show_supported", row["geo_evidence"]["own_show_supported"]
                ):
                    included, reason = (
                        False,
                        "Playlist-only show proposal; own-video show evidence missing",
                    )
                elif row.get("description_scope_exclusion") == "non_programme":
                    included, reason = (
                        False,
                        "Explicit vlog / non-TV programme format; "
                        "copied show header does not make it a programme clip",
                    )
                elif (row.get("reporters_evidence") or {}).get("exclude_reason"):
                    included, reason = False, row["reporters_evidence"]["exclude_reason"]
                elif row.get("off_record_evidence") and not policy:
                    included, reason = (
                        False,
                        (
                            row["off_record_evidence"]["exclude_reason"]
                            or "Off the Record episode/type proposal is unresolved"
                        ),
                    )
                elif row.get("description_scope_exclusion") == "short_form":
                    included, reason = (
                        False,
                        "Explicit short-form upload; outside normal programme clip/full "
                        "report scope",
                    )
                elif predicted == "full_program" and full_count > 1:
                    included, reason = False, "Multiple full candidates; no canonical full chosen"
                elif predicted == "unknown":
                    included, reason = False, "Model unknown / abstention"
                elif row["view_count"] is None:
                    included, reason = False, "View observation unavailable"
                elif row.get("playlist_type_conflict") and not policy:
                    included, reason = (
                        False,
                        (
                            "Publisher playlist type conflicts with the model or another playlist; "
                            "review required. Prediction unchanged; "
                            "not counted as a clip/full episode."
                        ),
                    )
                evidence.append(
                    {
                        "id": row["video_id"],
                        "title": row["title"],
                        "synthetic": False,
                        "published_at": row["published_at"],
                        "duration_seconds": row["duration_seconds"],
                        "observed_at": row["observed_at"],
                        "views": row["view_count"],
                        "source_channel_id": row.get("source_channel_id"),
                        "source_channel_name": row.get("source_channel_name"),
                        "reporters_evidence": row.get("reporters_evidence"),
                        "off_record_evidence": row.get("off_record_evidence"),
                        "classification": predicted,
                        "confidence": None if policy else row["classification"]["confidence"],
                        "method": policy["method"] if policy else "research_frozen_ml",
                        **(
                            {
                                "model_prediction": row["classification"]["prediction"],
                                "report_policy": policy,
                            }
                            if policy
                            else {}
                        ),
                        "included": included,
                        "reason": reason,
                        "episode_date": row["episode_date"],
                        "episode_method": row.get("episode_method")
                        or ("explicit_title" if row["episode_date"] else "unresolved"),
                        "content_format": (row.get("geo_evidence") or {}).get("content_format"),
                        "episode_check": row.get("episode_check"),
                        "anchor_video_id": row.get("anchor_video_id"),
                        "next_anchor_video_id": row.get("next_anchor_video_id"),
                        "report_date": selected,
                        "report_basis": basis,
                        **({"type_checks": row["type_checks"]} if row.get("type_checks") else {}),
                    }
                )
            evidence.sort(key=lambda r: (r["published_at"], r["id"]))
            clips = [r for r in evidence if r["included"] and r["classification"] == "clip"]
            full = [r for r in evidence if r["included"] and r["classification"] == "full_program"]
            columns.append(
                {
                    "channel": channel,
                    "program": program,
                    "program_status": dict(RESEARCH_PROGRAM_STATUS[channel, program])
                    if (channel, program) in RESEARCH_PROGRAM_STATUS
                    else None,
                    "clips": clips,
                    "full": full,
                    "review": [r for r in evidence if not r["included"]],
                    "clip_views": sum(r["views"] for r in clips) if clips else None,
                    "full_views": full[0]["views"] if full else None,
                    "total_views": sum(r["views"] for r in clips + full) if clips or full else None,
                    "state": "Multiple full candidates; review required"
                    if full_count > 1
                    else "Full + clip candidates"
                    if full and clips
                    else "Full candidate only"
                    if full
                    else "Clip candidates; full not identified"
                    if clips
                    else "Conflicting evidence; review required"
                    if any(r.get("playlist_type_conflict") for r in candidates)
                    else "No linked observations",
                    "coverage": {
                        "saved_for_program": len(program_rows),
                        "published_on_date": len(published_rows),
                        "missing_episode_date": sum(not r["episode_date"] for r in published_rows),
                        "episode_dates": sorted(
                            {r["episode_date"] for r in program_rows if r["episode_date"] in days}
                        ),
                    },
                }
            )
        slots.append({"label": label, "columns": columns})
    published = [
        r
        for r in report["items"]
        if str(aware(r["published_at"]).astimezone(PKT).date()) == selected
    ]
    return {
        "synthetic": False,
        "research_only": True,
        "report_date": selected,
        "report_basis": basis,
        "available_dates": days,
        "timezone": "Asia/Karachi",
        "slots": slots,
        "observation_cutoff": max(aware(r["observed_at"]) for r in report["items"])
        .astimezone(UTC)
        .isoformat(),
        "published_on_date": len(published),
        "unresolved_on_date": sum(not r["program"] or not r["episode_date"] for r in published),
        "unassigned_program_on_date": sum(not r["program"] for r in published),
        "dataset_total": len(report["items"]),
        "collection_scope": report.get("collection_scope"),
        "model": report["model"],
        "classification_source": "publisher_rules_and_unverified_ml"
        if any(
            r.get("report_policy")
            for s in slots
            for c in s["columns"]
            for r in c["full"] + c["clips"]
        )
        else "unverified_real_metadata_ml",
        "sequence_proposals": sum(
            r.get("episode_method")
            in {
                "upload_sequence",
                "nuqta_upload_sequence",
                "dunya_upload_sequence",
                "geo_upload_sequence",
                "reporters_crosschannel_window",
                "off_record_crosschannel_window",
            }
            for s in slots
            for c in s["columns"]
            for r in c["clips"] + c["full"]
        ),
        "description_proposals": sum(
            r.get("episode_method") == "description_match"
            for s in slots
            for c in s["columns"]
            for r in c["clips"] + c["full"]
        ),
        "reporters_research": report.get("reporters_research"),
        "off_record_sample_date": (report.get("off_record_research") or {}).get("sample_date"),
    }
