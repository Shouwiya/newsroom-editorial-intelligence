"""Offline Geo description + cached-playlist enrichment, no API or ML calls.

Builds a NEW marked beta run after validating source observations and memberships.
Never modifies the live DB, source intake, old runs, frozen predictions or labels.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from app.services.beta_classifier_review import load_results
from app.services.research_geo_programs import (
    VERSION,
    description_prefix,
    geo_metadata,
    khanzada_long_form_source,
    link_geo_programmes,
)
from app.services.research_program_identity import (
    RESEARCH_CHANNEL_IDS,
    research_playlist_kind,
)

from tools.dunya_nuqta_research import load_descriptions
from tools.private_classifier_demo import group_items, write_report
from tools.program_playlist_research import merge_program_evidence

ROOT = Path(__file__).resolve().parents[1]


def enrich_geo(
    report: dict[str, Any],
    descriptions: dict[str, str],
    sources: list[dict[str, Any]],
    *,
    report_card_sequence: bool = False,
    all_geo_sequences: bool = False,
) -> dict[str, Any]:
    if (
        report.get("format") != "private-classifier-research-v1"
        or report.get("synthetic") is not False
    ):
        raise ValueError("Real research baseline required")
    if any(row.get("geo_metadata_version") for row in report["items"]):
        raise ValueError("Rebuild from the original pre-Geo-description baseline")
    if not sources or any(source["channel"] != "Geo" for source in sources):
        raise ValueError("Geo-owned complete playlist evidence required")
    # The existing verifier checks ownership, completeness, retention and duplicate
    # member publication/owner conflicts. Preserve every original observed_at.
    merged = {
        program: merge_program_evidence([s for s in sources if s["program"] == program])
        for program in {s["program"] for s in sources}
    }
    source_by_id = {source["playlist_id"]: source for source in sources}
    summaries = [p for p in report["playlist_research"] if p["channel"] == "Geo"]
    known = {
        p["playlist_id"]: summary["program"]
        for summary in summaries
        for p in summary.get("playlists", [summary])
    }
    if {s["program"] for s in sources} != {p["program"] for p in summaries}:
        raise ValueError("Preserve every configured Geo reference programme source")
    unmodified = {
        p
        for p, program in known.items()
        if not all_geo_sequences
        and (not report_card_sequence or program != "Report Card")
    }
    current_unmodified = {
        p
        for p, source in source_by_id.items()
        if not all_geo_sequences
        and (not report_card_sequence or source["program"] != "Report Card")
    }
    if unmodified != current_unmodified or any(
        source["program"] != known[identifier]
        for identifier, source in source_by_id.items()
        if identifier in known
    ):
        raise ValueError(
            "Descriptions must reuse this report's exact saved Geo sources"
        )
    memberships: dict[str, list[dict[str, Any]]] = {}
    for source in sources:
        for member in source["members"]:
            if not member["video_id"]:
                continue
            # Unknown ownership does not create a new type/show validator.
            if member["video_owner_channel_id"] != RESEARCH_CHANNEL_IDS["Geo"]:
                continue
            memberships.setdefault(member["video_id"], []).append(source)
    result = copy.deepcopy(report)
    for row in result["items"]:
        if row["channel"] != "Geo":
            continue
        if (
            row["channel_id"] != RESEARCH_CHANNEL_IDS["Geo"]
            or row["video_id"] not in descriptions
        ):
            raise ValueError("Missing original Geo description or wrong channel")
        description = descriptions[row["video_id"]]
        prefix = description_prefix(description)
        matched = list(
            {s["playlist_id"]: s for s in memberships.get(row["video_id"], [])}.values()
        )
        decision = geo_metadata(row, prefix, matched)
        sequence = report_card_sequence and decision["program"] == "Report Card"
        geo_sequence = all_geo_sequences and decision["program"] in merged
        if sequence or geo_sequence:
            decision = geo_metadata(
                row,
                prefix,
                matched,
                report_card_sequence=sequence,
                programme_sequence=geo_sequence,
            )
        row.update(decision)
        if sequence:
            row["geo_report_card_sequence"] = True
        if geo_sequence:
            row["geo_sequence"] = True
        row.update(
            geo_metadata_version=VERSION,
            geo_description_prefix=prefix,
            geo_playlist_ids=sorted(s["playlist_id"] for s in matched),
            description_sha256=hashlib.sha256(description.encode()).hexdigest(),
            anchor_video_id=None,
            next_anchor_video_id=None,
            episode_check=None,
        )
        selected = [s for s in matched if s["program"] == row["program"]]
        row["playlist_ids"] = sorted(s["playlist_id"] for s in selected)
        row["playlist_id"] = row["playlist_ids"][0] if selected else None
        row["playlist_kinds"] = sorted(
            {research_playlist_kind(s["title"]) for s in selected}
        )
    if report_card_sequence or all_geo_sequences:
        result["items"] = link_geo_programmes(result["items"])
    for summary in result["playlist_research"]:
        if summary["channel"] != "Geo":
            continue
        rows = [
            r
            for r in result["items"]
            if r["channel"] == "Geo" and r["program"] == summary["program"]
        ]
        summary["geo_metadata_enabled"] = True
        summary["matched_uploads"] = sum(bool(r["playlist_ids"]) for r in rows)
        if (
            all_geo_sequences
            or report_card_sequence
            and summary["program"] == "Report Card"
        ):
            factual = merged[summary["program"]]
            summary.update(
                {
                    key: factual[key]
                    for key in (
                        "playlist_id",
                        "channel",
                        "channel_id",
                        "program",
                        "title",
                        "item_count",
                        "pages",
                        "api_requests",
                        "observed_at",
                        "scan_complete",
                        "playlists",
                    )
                }
            )
            summary.update(
                geo_sequence_enabled=True,
                geo_sequence_proposals=sum(
                    r["episode_method"] == "geo_upload_sequence" for r in rows
                ),
                geo_sequence_pending=sum(
                    r.get("geo_evidence", {}).get("publisher_type") == "clip"
                    and not r["episode_date"]
                    for r in rows
                ),
            )
        summary["geo_header_dates"] = sum(
            r["episode_method"] == "geo_description_header" for r in rows
        )
        summary["geo_missing_playlist"] = sum(not r["playlist_ids"] for r in rows)
        summary["geo_excluded_formats"] = sum(
            bool(r["description_scope_exclusion"]) for r in rows
        )
    result.update(
        groups=group_items(result["items"]), generated_at=datetime.now(UTC).isoformat()
    )
    result.setdefault("limitations", []).append(
        "Geo title > explicit show-description header > supported-full publication fallback. "
        "Clip/full remains a separate frozen ML prediction or labelled publisher-playlist rule. "
        "Approved Khanzada long-form sources may enter Chunks with explicit show dates, "
        "labelled as YouTube formats, not TV excerpts. Other vlogs/reels, conflicting "
        "shows/types and undated clips are not forced into episodes. "
        "Copied descriptions can be wrong; no measured real-data accuracy or content proof."
    )
    assert [r["classification"] for r in result["items"]] == [
        r["classification"] for r in report["items"]
    ]
    assert [r for r in result["items"] if r["channel"] != "Geo"] == [
        r for r in report["items"] if r["channel"] != "Geo"
    ]
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--intake", type=Path, required=True)
    parser.add_argument("--playlists", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--report-card-sequence", action="store_true")
    parser.add_argument("--all-geo-sequences", action="store_true")
    parser.add_argument("--khanzada-long-form", type=Path, action="append", default=[])
    parser.add_argument("--report-card-playlists", type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    parent = ROOT / "data/private-classifier-demo"
    if (
        output.parent != parent.resolve()
        or output.exists()
        or args.baseline.is_symlink()
    ):
        raise ValueError(
            "Choose a NEW isolated beta run; existing files are never replaced"
        )
    report = json.loads(
        (args.baseline / "predictions.json").read_text(encoding="utf-8")
    )
    manifest = json.loads(
        (args.playlists / "manifest.json").read_text(encoding="utf-8")
    )
    if (
        manifest.get("format") != "geo-playlist-collection-v1"
        or manifest.get("channel") != "Geo"
    ):
        raise ValueError("Existing complete Geo playlist collection required")
    sources = []
    for source in manifest["sources"]:
        directory = source["directory"]
        path = args.playlists / directory / "evidence.json"
        if (
            Path(directory).name != directory
            or path.is_symlink()
            or path.parent.is_symlink()
        ):
            raise ValueError("Evidence must stay inside its collection")
        sources.append(json.loads(path.read_text(encoding="utf-8")))
    if args.report_card_playlists:
        from tools.program_playlist_research import load_evidence_collection

        refreshed, _ = load_evidence_collection(args.report_card_playlists)
        if not refreshed or any(
            s["channel"] != "Geo" or s["program"] != "Report Card" for s in refreshed
        ):
            raise ValueError(
                "Only a complete Report Card source collection may be replaced"
            )
        if not (args.report_card_sequence or args.all_geo_sequences):
            raise ValueError(
                "Report Card sequence convention must be explicitly enabled"
            )
        sources = [s for s in sources if s["program"] != "Report Card"] + refreshed
    for directory in args.khanzada_long_form:
        path = directory / "evidence.json"
        if path.is_symlink() or directory.is_symlink() or not args.all_geo_sequences:
            raise ValueError(
                "Explicit isolated Geo enrichment required for long-form sources"
            )
        source = json.loads(path.read_text(encoding="utf-8"))
        if source.get("channel") != "Geo" or not khanzada_long_form_source(source):
            raise ValueError(
                "Only the user-approved official Khanzada long-form sources are allowed"
            )
        sources.append(source)
    result = enrich_geo(
        report,
        load_descriptions(args.intake, report, channel="Geo"),
        sources,
        report_card_sequence=args.report_card_sequence,
        all_geo_sequences=args.all_geo_sequences,
    )
    # Validate outside the watched run directory, then atomically publish it.
    staging = ROOT / "data/geo-research-staging" / uuid4().hex
    staged_run = staging / output.name
    write_report(result, staged_run)
    validated = load_results(staging)
    staged_run.rename(output)
    geo = [r for r in validated["items"] if r["channel"] == "Geo"]
    print(
        json.dumps(
            {
                "run": str(output),
                "videos": len(validated["items"]),
                "api_requests": 0,
                "geo_show_counts": dict(
                    Counter(r["program"] for r in geo if r["program"])
                ),
                "geo_date_methods": dict(
                    Counter(r["episode_method"] for r in geo if r["program"])
                ),
                "geo_excluded_formats": sum(
                    bool(r["description_scope_exclusion"]) for r in geo
                ),
                "frozen_predictions": "unchanged",
                "other_channels": "unchanged",
            }
        )
    )


if __name__ == "__main__":
    main()
