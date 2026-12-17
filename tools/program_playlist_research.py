"""Bounded official playlist collection and provisional publication-sequence grouping.

No training, class overrides, transcripts, live database writes or production gates.
Existing source metadata and clip/full predictions are preserved.
"""

from __future__ import annotations

import argparse
import copy
import json
import re
from bisect import bisect_right
from collections import Counter
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
from app.config import get_settings
from app.metadata_pilot import aware
from app.services.research_dunya_programs import (
    DUNYA_PROGRAMS,
    FRONT_CLIPS_PLAYLIST,
    FRONT_FULL_PLAYLIST,
)
from app.services.research_geo_programs import khanzada_long_form_source
from app.services.research_program_identity import (
    RESEARCH_CHANNEL_IDS,
    RESEARCH_SHOW_ALIASES,
    research_playlist_kind,
    research_playlist_month,
    research_show_matches,
)
from app.services.research_programme_sources import (
    Reader,
    full_playlist_candidate,
    monthly_playlist_candidate,
    playlist_month,
    show_candidates,
)
from app.upload_ml.features import normalize

from tools.collect_research_week import CollectionError, OfficialReader
from tools.private_classifier_demo import (
    episode_candidate,
    group_items,
    refresh_title_proposals,
    write_report,
)

FORMAT = "program-playlist-research-v1"
PLAYLIST = "PLNSD0EXJ-HpIpegrHsSBKLgCSym6cZflp"
CHANNEL = "UC35KuZBNIj4S5Ls0yjY-UHQ"
PROGRAM = "Khabar Hai"
SHOW_ALIASES = RESEARCH_SHOW_ALIASES["GNN"]


def show_matches(
    program: str, title: str, *, anchor: bool = False, channel: str = "GNN"
) -> bool:
    return research_show_matches(channel, program, title, anchor=anchor)


def playlist_show_matches(program: str, title: str, channel: str) -> bool:
    if show_matches(program, title, channel=channel):
        return True
    # The approved monthly Khanzada long-form family is distinct from TV lists.
    month = playlist_month(title)
    candidate = monthly_playlist_candidate(title, channel, {month} if month else set())
    if candidate and candidate["kind"] == "long_form":
        return bool(candidate["program"] == program)
    # Candidate-only typo handling for explicit Geo full/clip lists, never video
    # titles, episode dates or unrelated host collections.
    return (
        channel == "Geo"
        and research_playlist_kind(title) in {"full", "clips"}
        and show_candidates(title, channel, fuzzy=True) == [program]
    )


def verified_playlist(
    reader: OfficialReader, playlist: str, channel: str, program: str
) -> dict[str, Any]:
    channel_name = next(
        (
            name
            for name, identifier in RESEARCH_CHANNEL_IDS.items()
            if identifier == channel
        ),
        "",
    )
    values = reader.get("playlists", id=playlist, part="snippet,contentDetails,status")[
        "items"
    ]
    if len(values) != 1:
        raise CollectionError("Playlist unavailable; no substitute data used")
    result = values[0]
    if (
        result["id"] != playlist
        or result["snippet"]["channelId"] != channel
        or program not in RESEARCH_SHOW_ALIASES.get(channel_name, {})
        or not playlist_show_matches(
            program,
            result["snippet"]["title"],
            channel_name,
        )
        and not (
            channel_name == "Geo"
            and khanzada_long_form_source(
                {
                    "program": program,
                    "playlist_id": playlist,
                    "title": result["snippet"]["title"],
                }
            )
        )
    ):
        raise CollectionError(
            "Playlist ownership or configured program identity does not match"
        )
    return dict(result)


def collect(
    reader: OfficialReader,
    output: Path,
    playlist: str = PLAYLIST,
    program: str = PROGRAM,
    *,
    channel: str = "GNN",
) -> dict[str, Any]:
    if output.exists():
        raise CollectionError(
            "Evidence already exists; reuse its cache or choose a new directory"
        )
    before = reader.requests
    channel_id = RESEARCH_CHANNEL_IDS[channel]
    first = verified_playlist(reader, playlist, channel_id, program)
    count = first["contentDetails"]["itemCount"]
    estimated = 2 + max(1, (count + 49) // 50)
    if reader.budget - before < estimated:
        raise CollectionError(
            f"Full traversal estimates {estimated} requests; increase the explicit budget. "
            "Only metadata inspection was requested."
        )
    members = []
    token = None
    seen_tokens: set[str] = set()
    pages = 0
    started = datetime.now(UTC).isoformat()
    while True:
        params: dict[str, Any] = {
            "playlistId": playlist,
            "part": "snippet,contentDetails",
            "maxResults": 50,
        }
        if token:
            params["pageToken"] = token
        payload = reader.get("playlistItems", **params)
        pages += 1
        for item in payload["items"]:
            snippet, detail = item.get("snippet", {}), item.get("contentDetails", {})
            identifier = detail.get("videoId") or snippet.get("resourceId", {}).get(
                "videoId"
            )
            if identifier is not None and not re.fullmatch(
                r"[A-Za-z0-9_-]{11}", identifier
            ):
                raise CollectionError("Invalid playlist video identity")
            published = detail.get("videoPublishedAt")
            members.append(
                {
                    "video_id": identifier,
                    "title": snippet.get("title", ""),
                    "video_owner_channel_id": snippet.get("videoOwnerChannelId"),
                    "video_published_at": aware(published).isoformat()
                    if published
                    else None,
                    "playlist_added_at": snippet.get("publishedAt"),
                    "position": snippet.get("position"),
                }
            )
        if pages % 10 == 0:
            print(
                f"Playlist pages {pages}; entries {len(members)}; requests {reader.requests}",
                flush=True,
            )
        token = payload.get("nextPageToken")
        if not token:
            break
        if token in seen_tokens:
            raise CollectionError(
                "Repeated playlist page token; no complete scan published"
            )
        seen_tokens.add(token)
        if len(members) > 100000:
            raise CollectionError("Research playlist bound exceeded")
    last = verified_playlist(reader, playlist, channel_id, program)
    if last["contentDetails"]["itemCount"] != count or len(members) != count:
        raise CollectionError(
            "Playlist changed during traversal or count did not reconcile; "
            "no complete scan published"
        )
    result = {
        "format": FORMAT,
        "source": "youtube_api",
        "playlist_id": playlist,
        "channel_id": channel_id,
        "channel": channel,
        "program": program,
        "title": first["snippet"]["title"],
        "started_at": started,
        "observed_at": datetime.now(UTC).isoformat(),
        "scan_complete": True,
        "item_count": count,
        "pages": pages,
        "api_requests": reader.requests - before,
        "members": members,
        "note": (
            "Full paged membership observation, "
            "not a transactional snapshot or episode ground truth. "
            "Playlist order/addition time are not video publication order."
        ),
    }
    output.mkdir(parents=True, exist_ok=False)
    (output / "evidence.json").write_text(
        json.dumps(result, ensure_ascii=False), encoding="utf-8"
    )
    return result


def enrich(
    report: dict[str, Any],
    evidence: dict[str, Any],
    max_hours: float = 36,
    *,
    channel: str = "GNN",
) -> dict[str, Any]:
    if report.get("playlist_research") or any(
        r.get("episode_method") == "upload_sequence" for r in report.get("items", [])
    ):
        raise ValueError(
            "Rebuild from the original baseline; "
            "prior sequence guesses cannot become explicit-date evidence"
        )
    if not 1 <= max_hours <= 72:
        raise ValueError("Use an explicit 1-72 hour sequence safety bound")
    if (
        report.get("synthetic") is not False
        or report.get("format") != "private-classifier-research-v1"
        or evidence.get("format") != FORMAT
        or evidence.get("source") != "youtube_api"
        or not re.fullmatch(r"PL[A-Za-z0-9_-]+", evidence.get("playlist_id", ""))
        or evidence.get("program") not in RESEARCH_SHOW_ALIASES.get(channel, {})
        or evidence.get("channel_id") != RESEARCH_CHANNEL_IDS.get(channel)
        or evidence.get("channel") != channel
        or evidence.get("scan_complete") is not True
        or evidence.get("item_count") != len(evidence["members"])
    ):
        raise ValueError(
            "Complete verified channel-scoped research evidence and a real report are required"
        )
    program = evidence["program"]
    channel_id = RESEARCH_CHANNEL_IDS[channel]
    now = datetime.now(UTC)
    if not now - timedelta(days=30) < aware(evidence["observed_at"]) <= now:
        raise ValueError("Playlist evidence expired or in the future")
    if any(
        not now - timedelta(days=30) < aware(r["observed_at"]) <= now
        for r in report["items"]
    ):
        raise ValueError(
            "Original video observations expired; enrichment cannot refresh them"
        )
    # A duplicated playlist entry is one upload, not multiple evidence rows.
    members = {m["video_id"]: m for m in evidence["members"] if m["video_id"]}
    anchors = []
    for identifier, member in members.items():
        if (
            member["video_owner_channel_id"] != channel_id
            or not member["video_published_at"]
        ):
            continue
        if not member.get("anchor_eligible", True) or not show_matches(
            program, member["title"], anchor=True, channel=channel
        ):
            continue
        published = aware(member["video_published_at"])
        if published > aware(evidence["observed_at"]):
            continue  # Scheduled/future uploads cannot establish an observed boundary.
        day, _ = episode_candidate(member["title"], published)
        if day:
            anchors.append(
                {"video_id": identifier, "published": published, "episode_date": day}
            )
    anchors.sort(key=lambda a: (a["published"], a["video_id"]))
    dates = Counter(a["episode_date"] for a in anchors)
    anchor_ids = {a["video_id"] for a in anchors}
    times = [a["published"] for a in anchors]
    result = copy.deepcopy(report)
    changed, matched, linked, conflicts = 0, 0, 0, 0
    unresolved: Counter[str] = Counter()
    for row in result["items"]:
        if row["channel"] != channel:
            continue
        row["episode_method"] = (
            "explicit_title" if row["episode_date"] else "unresolved"
        )
        member = members.get(row["video_id"])
        if not member:
            continue
        if row["channel_id"] != channel_id or member["video_owner_channel_id"] not in {
            None,
            channel_id,
        }:
            raise ValueError(
                "Cross-channel membership cannot be used as program evidence"
            )
        matched += 1
        if row["program"] not in {None, program}:
            row.update(
                program=None,
                episode_date=None,
                episode_method="unresolved",
                program_basis="Conflict between title program and official playlist; unresolved",
            )
            conflicts += 1
            continue
        changed += row["program"] is None
        row["program"] = program
        row["playlist_ids"] = member.get("playlist_ids", [evidence["playlist_id"]])
        row["playlist_id"] = row["playlist_ids"][0]
        row["dated_anchor_candidate"] = row["video_id"] in anchor_ids
        row["program_basis"] = (
            f"Verified official playlist membership ({', '.join(row['playlist_ids'])}); "
            "show association proposed"
        )
        kinds = sorted(set(member.get("playlist_kinds", [])))
        row["playlist_kinds"] = kinds
        typed = set(kinds) & {"full", "clips"}
        prediction = row["classification"]["prediction"]
        # This turn audits ARY/SAMAA. Do not retroactively change GNN/Geo's
        # existing worksheet inclusion from their unaudited playlist labels.
        row["playlist_type_conflict"] = (
            channel in {"ARY", "Samaa"}
            or channel == "Dunya"
            and program == "On the Front"
        ) and (
            len(typed) > 1
            or typed == {"full"}
            and prediction == "clip"
            or typed == {"clips"}
            and prediction == "full_program"
        )
        if row["episode_date"]:
            continue  # Explicit title dates are never overwritten by an upload-time guess.
        if channel != "GNN":
            # Geo's monthly/person-specific lists establish show context only.
            # GNN's observed upload sequence is NOT a universal broadcaster rule.
            unresolved["episode_requires_explicit_evidence"] += 1
            continue
        if row["classification"]["prediction"] != "clip":
            unresolved["not_a_predicted_clip"] += 1
            continue
        # Keep invalid/conflicting title dates unresolved, rather than masking them with sequence.
        if row[
            "date_basis"
        ] != "No unique explicit title date; publication is not episode date" or (
            re.search(
                r"\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2}[/-]\d{1,2}[/-]\d{4}\b", row["title"]
            )
            or re.search(
                r"\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\b.*\b\d{4}\b",
                row["title"],
                re.IGNORECASE,
            )
        ):
            unresolved["title_date_conflict"] += 1
            continue
        published = aware(row["published_at"])
        index = bisect_right(times, published) - 1
        if index < 0 or index + 1 >= len(anchors):
            unresolved["open_boundary"] += 1
            continue
        previous, following = anchors[index : index + 2]
        span = following["published"] - previous["published"]
        if (
            dates[previous["episode_date"]] != 1
            or dates[following["episode_date"]] != 1
            or previous["episode_date"] >= following["episode_date"]
            or span > timedelta(hours=max_hours)
            or published == previous["published"]
        ):
            unresolved["ambiguous_or_wide_interval"] += 1
            continue
        row.update(
            episode_date=previous["episode_date"],
            episode_method="upload_sequence",
            anchor_video_id=previous["video_id"],
            next_anchor_video_id=following["video_id"],
            date_basis=(
                "Tentative upload-sequence association: published between dated/named uploads "
                f"{previous['video_id']} and {following['video_id']} within {max_hours:g}h; "
                "not verified episode membership"
            ),
        )
        linked += 1
    result["groups"] = group_items(result["items"])
    result["generated_at"] = now.isoformat()
    result["playlist_research"] = {
        k: evidence[k]
        for k in (
            "playlist_id",
            "title",
            "channel_id",
            "channel",
            "program",
            "item_count",
            "pages",
            "api_requests",
            "observed_at",
            "scan_complete",
        )
    }
    result["playlist_research"].update(
        matched_uploads=matched,
        new_program_matches=changed,
        sequence_proposals=linked,
        conflicts=conflicts,
        dated_anchor_candidates=len(anchors),
        max_interval_hours=max_hours,
        unresolved_reasons=dict(unresolved),
        classifications_changed=0,
        sequence_enabled=channel == "GNN",
        anchor_type_disagreements=sum(
            r.get("dated_anchor_candidate", False)
            and r["classification"]["prediction"] != "full_program"
            for r in result["items"]
        ),
        playlist_type_conflicts=sum(
            r.get("playlist_type_conflict", False)
            for r in result["items"]
            if r["channel"] == channel and r["program"] == program
        ),
        playlists=evidence.get("playlists", []),
    )
    result["limitations"] = [
        s
        for s in report.get("limitations", [])
        if "no current schedule, playlists" not in s
    ]
    result["limitations"].append(
        f"{channel} {program} membership observed. Episode links remain unverified; "
        "monthly playlist names and publication dates are not broadcast dates. "
        "No class predictions were changed."
    )
    assert [r["classification"] for r in result["items"]] == [
        r["classification"] for r in report["items"]
    ]
    return result


def discover(
    reader: Reader,
    *,
    channel: str = "GNN",
    months: set[tuple[int, int]] | None = None,
    full_only: bool = False,
    monthly_formats: bool = False,
) -> dict[str, Any]:
    if full_only and monthly_formats:
        raise ValueError("Choose full-only or format-aware monthly discovery, not both")
    start = reader.requests
    candidates = []
    excluded = []
    token = None
    seen = set()
    total = 0
    while True:
        params = {
            "channelId": RESEARCH_CHANNEL_IDS[channel],
            "part": "snippet,contentDetails",
            "maxResults": 50,
        }
        if token:
            params["pageToken"] = token
        payload = reader.get("playlists", **params)
        for item in payload["items"]:
            if item["snippet"]["channelId"] != RESEARCH_CHANNEL_IDS[channel]:
                raise CollectionError("Unexpected discovery owner")
            total += 1
            if full_only or monthly_formats:
                matcher = (
                    monthly_playlist_candidate
                    if monthly_formats
                    else full_playlist_candidate
                )
                full = matcher(item["snippet"]["title"], channel, months or set())
                if full:
                    candidates.append(
                        {
                            **full,
                            "playlist_id": item["id"],
                            "title": item["snippet"]["title"],
                            "item_count": item["contentDetails"]["itemCount"],
                        }
                    )
                continue
            matches = [
                p
                for p in RESEARCH_SHOW_ALIASES[channel]
                if playlist_show_matches(p, item["snippet"]["title"], channel)
            ]
            if len(matches) > 1:
                raise CollectionError(
                    "A playlist names multiple target shows; mapping needs review"
                )
            if matches:
                candidate = {
                    "program": matches[0],
                    "playlist_id": item["id"],
                    "title": item["snippet"]["title"],
                    "item_count": item["contentDetails"]["itemCount"],
                    "kind": research_playlist_kind(item["snippet"]["title"]),
                }
                bucket = (
                    playlist_month(candidate["title"])
                    if channel == "Geo"
                    else research_playlist_month(candidate["title"])
                )
                if channel == "Geo" and (
                    candidate["kind"] == "shorts"
                    or months is not None
                    and bucket not in months
                ):
                    excluded.append(
                        {
                            **candidate,
                            "reason": "Outside monthly show scope or a separate Shorts collection",
                        }
                    )
                else:
                    candidates.append(candidate)
        token = payload.get("nextPageToken")
        if not token:
            break
        if token in seen:
            raise CollectionError("Repeated discovery token")
        seen.add(token)
    return {
        "observed_at": datetime.now(UTC).isoformat(),
        "public_playlists": total,
        "api_requests": reader.requests - start,
        "candidates": candidates,
        "missing_programs": sorted(
            set(RESEARCH_SHOW_ALIASES[channel]) - {p["program"] for p in candidates}
        ),
        "excluded": excluded,
    }


def geo_month_scope(
    start: date, end: date, *, adjacent: bool = True
) -> set[tuple[int, int]]:
    if (end - start).days != 6:
        raise CollectionError(
            "Choose the same seven inclusive dates as the research intake"
        )
    months: set[tuple[int, int]] = set()
    # Include adjacent monthly buckets, but never infer an episode date from one.
    for day in (start, end):
        index = day.year * 12 + day.month - 1
        months.update(
            divmod(index + offset, 12) for offset in ((-1, 0, 1) if adjacent else (0,))
        )
    return {(year, month + 1) for year, month in months}


def collect_geo(
    reader: OfficialReader,
    output: Path,
    start: date,
    end: date,
    cached_geo: Path | None = None,
    *,
    include_adjacent_months: bool = False,
    programs: set[str] | None = None,
    discovery_cache: Path | None = None,
) -> dict[str, Any]:
    if output.exists():
        raise CollectionError(
            "Choose a new Geo evidence directory; no existing data overwritten"
        )
    before = reader.requests
    selected = programs if programs is not None else set(RESEARCH_SHOW_ALIASES["Geo"])
    if not selected or not selected.issubset(RESEARCH_SHOW_ALIASES["Geo"]):
        raise CollectionError("Choose configured Geo reference shows")
    months = geo_month_scope(start, end, adjacent=include_adjacent_months)
    if discovery_cache is None:
        discovery = discover(reader, channel="Geo", months=months)
    else:
        # Reuse only a recent, same-scope inventory. Each selected playlist still
        # gets its own live ownership/title/count verification during collection.
        saved = json.loads(
            (discovery_cache / "manifest.json").read_text(encoding="utf-8")
        )
        discovery = saved["discovery"]
        if (
            saved.get("format") != "geo-playlist-collection-v1"
            or saved.get("channel_id") != RESEARCH_CHANNEL_IDS["Geo"]
            or saved.get("channel") != "Geo"
            or saved.get("month_scope") != sorted([list(value) for value in months])
            or not datetime.now(UTC) - timedelta(days=1)
            < aware(discovery["observed_at"])
            <= datetime.now(UTC)
        ):
            raise CollectionError(
                "Cached Geo discovery must be recent and match the month scope"
            )
    if set(discovery["missing_programs"]) & selected:
        raise CollectionError(
            f"Missing official Geo playlists: {discovery['missing_programs']}"
        )
    candidates = [p for p in discovery["candidates"] if p["program"] in selected]
    if len({p["playlist_id"] for p in candidates}) != len(candidates):
        raise CollectionError("Duplicate discovery playlist IDs")
    cache = {}
    if cached_geo:
        if (cached_geo / "manifest.json").is_file():
            cached_sources, _ = load_evidence_collection(cached_geo)
        else:
            # A stopped scan has no collection manifest. Reuse only individually
            # complete observations, never the failed/missing playlist.
            cached_sources = []
            for directory in sorted(cached_geo.iterdir()):
                if not re.fullmatch(r"playlist-\d{2,3}", directory.name):
                    continue
                path = directory / "evidence.json"
                if directory.is_symlink() or path.is_symlink():
                    raise CollectionError(
                        "Cached sources must stay inside the collection"
                    )
                if path.is_file():
                    cached_sources.append(json.loads(path.read_text(encoding="utf-8")))
        for source in cached_sources:
            if source["channel"] != "Geo":
                raise CollectionError("A Geo collection is required for cache reuse")
            merge_program_evidence(
                [source]
            )  # Fresh complete cache, original observation time.
            if source["playlist_id"] in cache:
                raise CollectionError("Duplicate cached playlist IDs")
            cache[source["playlist_id"]] = source
    reusable = {
        p["playlist_id"]
        for p in candidates
        if p["playlist_id"] in cache
        and all(
            cache[p["playlist_id"]][key] == p[key]
            for key in ("title", "program", "item_count")
        )
    }
    needed = sum(
        2 + max(1, (p["item_count"] + 49) // 50)
        for p in candidates
        if p["playlist_id"] not in reusable
    )
    if needed > reader.budget - reader.requests:
        raise CollectionError(
            f"Scoped Geo scans require about {needed} further requests; "
            "explicit budget insufficient"
        )
    output.mkdir(parents=True, exist_ok=False)
    sources = []
    for index, candidate in enumerate(candidates):
        directory = output / f"playlist-{index:02d}"
        reused = candidate["playlist_id"] in reusable
        if reused:
            directory.mkdir()
            (directory / "evidence.json").write_text(
                json.dumps(cache[candidate["playlist_id"]], ensure_ascii=False),
                encoding="utf-8",
            )
        else:
            print(
                f"Collecting Geo {candidate['program']}: {candidate['title']}",
                flush=True,
            )
            collect(
                reader,
                directory,
                candidate["playlist_id"],
                candidate["program"],
                channel="Geo",
            )
        sources.append(
            {**candidate, "directory": directory.name, "reused_cache": reused}
        )
    manifest = {
        "format": "geo-playlist-collection-v1",
        "channel": "Geo",
        "channel_id": RESEARCH_CHANNEL_IDS["Geo"],
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "month_scope": sorted([list(value) for value in months]),
        "program_scope": sorted(selected),
        "discovery": discovery,
        "discovery_reused": discovery_cache is not None,
        "sources": sources,
        "api_requests_used_now": reader.requests - before,
    }
    (output / "manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    return manifest


def collect_reference(
    reader: OfficialReader,
    output: Path,
    channel: str,
    start: date,
    end: date,
    playlists: list[str],
    cached_sources: list[Path] | None = None,
) -> dict[str, Any]:
    """Collect explicitly audited sources, not every historical playlist.

    A fresh complete cache can be reused offline with its ORIGINAL observation
    time. A playlist label supplies show context, never class or episode truth.
    """
    if output.exists():
        raise CollectionError("Choose a new evidence directory; no data overwritten")
    if channel not in {"ARY", "Samaa", "Dunya"} or (end - start).days != 6:
        raise CollectionError(
            "Choose an audited reference channel and seven inclusive dates"
        )
    if not 1 <= len(playlists) <= 24 or len(set(playlists)) != len(playlists):
        raise CollectionError("Choose 1-24 distinct audited playlist IDs")
    if any(not re.fullmatch(r"PL[A-Za-z0-9_-]+", p) for p in playlists):
        raise CollectionError("Invalid audited playlist identity")
    before = reader.requests
    cache = {}
    for directory in cached_sources or []:
        path = directory / "evidence.json"
        if directory.is_symlink() or path.is_symlink():
            raise CollectionError("Cached evidence must not be a symlink")
        source = json.loads(path.read_text(encoding="utf-8"))
        merge_program_evidence([source])
        if source["channel"] != channel or source["playlist_id"] in cache:
            raise CollectionError("Wrong channel or duplicate cached source")
        cache[source["playlist_id"]] = source
    if set(cache) - set(playlists):
        raise CollectionError("A cache was not in the explicit audited selection")
    missing = [p for p in playlists if p not in cache]
    inspected = {}
    if missing:
        payload = reader.get(
            "playlists", id=",".join(missing), part="snippet,contentDetails"
        )
        for item in payload["items"]:
            identifier = item["id"]
            if identifier not in missing or identifier in inspected:
                raise CollectionError("Unexpected/duplicate inspected playlist")
            matches = [
                p
                for p in RESEARCH_SHOW_ALIASES[channel]
                if show_matches(p, item["snippet"]["title"], channel=channel)
            ]
            if (
                item["snippet"]["channelId"] != RESEARCH_CHANNEL_IDS[channel]
                or len(matches) != 1
            ):
                raise CollectionError("Audited playlist owner/show needs review")
            inspected[identifier] = {
                "program": matches[0],
                "title": item["snippet"]["title"],
                "item_count": item["contentDetails"]["itemCount"],
            }
        if set(inspected) != set(missing):
            raise CollectionError("Audited playlist unavailable; no substitute used")
    candidates = [
        {
            "playlist_id": p,
            **{
                k: (cache.get(p) or inspected[p])[k]
                for k in ("program", "title", "item_count")
            },
        }
        for p in playlists
    ]
    selected_programs = {p["program"] for p in candidates}
    if (
        channel == "Dunya"
        and not selected_programs.issubset(DUNYA_PROGRAMS)
        or channel != "Dunya"
        and selected_programs != set(RESEARCH_SHOW_ALIASES[channel])
    ):
        raise CollectionError("Each reference show needs its own audited source")
    needed = sum(
        2 + max(1, (p["item_count"] + 49) // 50)
        for p in candidates
        if p["playlist_id"] not in cache
    )
    if needed > reader.budget - reader.requests:
        raise CollectionError("Complete audited scans exceed remaining explicit budget")
    inspection_requests = reader.requests - before
    output.mkdir(parents=True, exist_ok=False)
    sources = []
    for index, candidate in enumerate(candidates):
        directory = output / f"playlist-{index:02d}"
        identifier = candidate["playlist_id"]
        if identifier in cache:
            directory.mkdir()
            (directory / "evidence.json").write_text(
                json.dumps(cache[identifier], ensure_ascii=False), encoding="utf-8"
            )
        else:
            collect(
                reader, directory, identifier, candidate["program"], channel=channel
            )
        sources.append(
            {
                **candidate,
                "directory": directory.name,
                "reused_cache": identifier in cache,
            }
        )
    manifest = {
        "format": "reference-playlist-collection-v1",
        "channel": channel,
        "channel_id": RESEARCH_CHANNEL_IDS[channel],
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "discovery": {
            "selection": "Explicit playlist IDs after channel/title audit",
            "api_requests": inspection_requests,
            "candidates": candidates,
        },
        "sources": sources,
        "api_requests_used_now": reader.requests - before,
    }
    (output / "manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    return manifest


def collect_gnn(
    reader: OfficialReader, output: Path, cached_khabar: Path | None = None
) -> dict[str, Any]:
    if output.exists():
        raise CollectionError(
            "Choose a new GNN collection directory; no existing data overwritten"
        )
    start = reader.requests
    discovery = discover(reader)
    if discovery["missing_programs"]:
        raise CollectionError(
            f"Missing official playlists: {discovery['missing_programs']}"
        )
    cached = (
        json.loads((cached_khabar / "evidence.json").read_text(encoding="utf-8"))
        if cached_khabar
        else None
    )
    if cached and (
        cached.get("playlist_id") != PLAYLIST
        or cached.get("program") != PROGRAM
        or cached.get("format") != FORMAT
        or cached.get("source") != "youtube_api"
        or cached.get("channel_id") != CHANNEL
        or cached.get("scan_complete") is not True
        or cached.get("item_count") != len(cached.get("members", []))
        or not show_matches(PROGRAM, cached.get("title", ""))
        or not datetime.now(UTC) - timedelta(days=30)
        < aware(cached["observed_at"])
        <= datetime.now(UTC)
    ):
        raise CollectionError("The existing Khabar cache is not valid/fresh")
    needed = sum(
        2 + max(1, (p["item_count"] + 49) // 50)
        for p in discovery["candidates"]
        if not cached or p["playlist_id"] != PLAYLIST
    )
    if needed > reader.budget - reader.requests:
        raise CollectionError(
            f"All discovered playlists require about {needed} further requests; "
            "explicit remaining budget is insufficient"
        )
    output.mkdir(parents=True, exist_ok=False)
    sources = []
    for index, candidate in enumerate(discovery["candidates"]):
        directory = output / f"playlist-{index:02d}"
        if cached and candidate["playlist_id"] == PLAYLIST:
            directory.mkdir()
            (directory / "evidence.json").write_text(
                json.dumps(cached, ensure_ascii=False), encoding="utf-8"
            )
            reused = True
        else:
            print(
                f"Collecting {candidate['program']}: {candidate['title']}", flush=True
            )
            collect(reader, directory, candidate["playlist_id"], candidate["program"])
            reused = False
        sources.append(
            {**candidate, "directory": directory.name, "reused_cache": reused}
        )
    manifest = {
        "format": "gnn-playlist-collection-v1",
        "discovery": discovery,
        "api_requests_used_now": reader.requests - start,
        "sources": sources,
    }
    (output / "manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    return manifest


def merge_program_evidence(sources: list[dict[str, Any]]) -> dict[str, Any]:
    if not sources:
        raise ValueError("At least one complete program cache is required")
    program = sources[0]["program"]
    channel = sources[0]["channel"]
    members: dict[str, dict[str, Any]] = {}
    now = datetime.now(UTC)
    seen_playlists: set[str] = set()
    for source in sources:
        if (
            source["program"] != program
            or program not in RESEARCH_SHOW_ALIASES.get(channel, {})
            or source.get("format") != FORMAT
            or source.get("source") != "youtube_api"
            or source.get("channel") != channel
            or source["channel_id"] != RESEARCH_CHANNEL_IDS.get(channel)
            or source["scan_complete"] is not True
            or source["item_count"] != len(source["members"])
            or not re.fullmatch(r"PL[A-Za-z0-9_-]+", source["playlist_id"])
            or source["playlist_id"] in seen_playlists
            or not playlist_show_matches(program, source["title"], channel)
            and not (channel == "Geo" and khanzada_long_form_source(source))
        ):
            raise ValueError("Program caches must have consistent verified identities")
        if not now - timedelta(days=30) < aware(source["observed_at"]) <= now:
            raise ValueError("Playlist evidence expired or in the future")
        seen_playlists.add(source["playlist_id"])
        anchor_eligible = not set(normalize(source["title"]).split()) & {
            "clip",
            "clips",
            "short",
            "shorts",
            "reel",
            "reels",
        }
        if channel == "Geo":
            anchor_eligible = research_playlist_kind(source["title"]) == "full"
        if channel == "Dunya" and program == "On the Front":
            anchor_eligible = source["playlist_id"] == FRONT_FULL_PLAYLIST
        for original in source["members"]:
            if not original["video_id"]:
                continue
            key = original["video_id"]
            if key not in members:
                members[key] = {
                    **original,
                    "playlist_ids": [],
                    "playlist_kinds": [],
                    "anchor_eligible": False,
                }
            member = members[key]
            if (
                member["video_owner_channel_id"] != original["video_owner_channel_id"]
                or member["video_published_at"] != original["video_published_at"]
            ):
                raise ValueError(
                    "Duplicate membership has conflicting video identity/publication evidence"
                )
            if source["playlist_id"] not in member["playlist_ids"]:
                member["playlist_ids"].append(source["playlist_id"])
            kind = research_playlist_kind(source["title"])
            if channel == "Dunya" and program == "On the Front":
                if source["playlist_id"] == FRONT_CLIPS_PLAYLIST:
                    kind = "clips"  # User-designated Chunks list, not a universal title rule.
                elif source["playlist_id"] == FRONT_FULL_PLAYLIST:
                    kind = "full"
            if kind not in member["playlist_kinds"]:
                member["playlist_kinds"].append(kind)
            member["anchor_eligible"] |= anchor_eligible
    return {
        **sources[0],
        "item_count": len(members),
        "members": list(members.values()),
        "pages": sum(s["pages"] for s in sources),
        "api_requests": sum(s["api_requests"] for s in sources),
        "observed_at": min(aware(s["observed_at"]) for s in sources).isoformat(),
        "playlists": [
            {
                k: s[k]
                for k in (
                    "playlist_id",
                    "title",
                    "item_count",
                    "api_requests",
                    "observed_at",
                )
            }
            for s in sources
        ],
    }


def enrich_channel(
    report: dict[str, Any],
    sources: list[dict[str, Any]],
    channel: str,
) -> dict[str, Any]:
    # A fixed parser must also repair saved title-only proposals. Reading an old
    # cache cannot leave explicit dates blank just because no playlist matched.
    if channel not in RESEARCH_SHOW_ALIASES or any(
        s.get("channel") != channel for s in sources
    ):
        raise ValueError("Evidence must stay inside its configured channel")
    report = refresh_title_proposals(report, channel=channel)
    merged_by_program = {}
    memberships: dict[str, set[str]] = {}
    for program in RESEARCH_SHOW_ALIASES[channel]:
        selected = [s for s in sources if s["program"] == program]
        if not selected:
            if channel == "Dunya":
                continue  # One show at a time; do not invent sources for the other two.
            raise ValueError(f"No verified evidence for {program}")
        merged = merge_program_evidence(selected)
        merged_by_program[program] = merged
        for m in merged["members"]:
            memberships.setdefault(m["video_id"], set()).add(program)
    # Ambiguous show membership cannot establish a boundary for any other clip.
    for merged in merged_by_program.values():
        for member in merged["members"]:
            if len(memberships[member["video_id"]]) > 1:
                member["anchor_eligible"] = False
    proposed = {
        p: enrich(report, merged, channel=channel)
        for p, merged in merged_by_program.items()
    }
    result = copy.deepcopy(report)
    by_program = {
        p: {r["video_id"]: r for r in output["items"]} for p, output in proposed.items()
    }
    for i, row in enumerate(result["items"]):
        matches = (
            memberships.get(row["video_id"], set())
            if row["channel"] == channel
            else set()
        )
        if len(matches) == 1:
            result["items"][i] = by_program[next(iter(matches))][row["video_id"]]
        elif len(matches) > 1:
            row.update(
                program=None,
                episode_date=None,
                episode_method="unresolved",
                program_basis=(
                    f"Conflicting official playlists name multiple {channel} shows; unresolved"
                ),
            )
    summaries = []
    original = {r["video_id"]: r for r in report["items"]}
    for program, output in proposed.items():
        summary = output["playlist_research"]
        actual = [
            r
            for r in result["items"]
            if r["channel"] == channel and r["program"] == program
        ]
        summary["sequence_proposals"] = sum(
            r.get("episode_method") == "upload_sequence" for r in actual
        )
        summary["new_program_matches"] = sum(
            original[r["video_id"]]["program"] is None for r in actual
        )
        summary["anchor_type_disagreements"] = sum(
            r.get("dated_anchor_candidate", False)
            and r["classification"]["prediction"] != "full_program"
            for r in actual
        )
        summary["playlist_type_conflicts"] = sum(
            r.get("playlist_type_conflict", False) for r in actual
        )
        summary["conflicts"] += sum(
            r["channel"] == channel
            and program in memberships.get(r["video_id"], set())
            and len(memberships.get(r["video_id"], set())) > 1
            for r in report["items"]
        )
        summaries.append(summary)
    result.update(
        groups=group_items(result["items"]),
        playlist_research=summaries,
        generated_at=datetime.now(UTC).isoformat(),
    )
    result["limitations"] = [
        (
            f"Reference {channel} shows have playlist-assisted proposals. "
            "Episode links remain unverified hypotheses; "
            "no class predictions were changed or real labels manufactured."
        ),
        *report.get("limitations", []),
    ]
    assert [r["classification"] for r in result["items"]] == [
        r["classification"] for r in report["items"]
    ]
    return result


def enrich_gnn(report: dict[str, Any], sources: list[dict[str, Any]]) -> dict[str, Any]:
    return enrich_channel(report, sources, "GNN")


def enrich_reference_channels(
    report: dict[str, Any],
    sources: list[dict[str, Any]],
) -> dict[str, Any]:
    """Rebuild each channel from the ORIGINAL baseline, never chain previous guesses."""
    if not sources or any(
        s.get("channel") not in RESEARCH_SHOW_ALIASES for s in sources
    ):
        raise ValueError("Configured official reference-channel evidence required")
    result = copy.deepcopy(report)
    summaries = []
    for channel in RESEARCH_SHOW_ALIASES:
        selected = [s for s in sources if s["channel"] == channel]
        if not selected:
            continue
        proposed = enrich_channel(report, selected, channel)
        by_id = {r["video_id"]: r for r in proposed["items"] if r["channel"] == channel}
        for index, row in enumerate(result["items"]):
            if row["channel"] == channel:
                result["items"][index] = by_id[row["video_id"]]
        summaries.extend(proposed["playlist_research"])
    result.update(
        groups=group_items(result["items"]),
        playlist_research=summaries,
        generated_at=datetime.now(UTC).isoformat(),
        limitations=[
            (
                "Official playlist membership proposes show identity, "
                "not clip/full type or exact episode. "
                "Only GNN has provisional upload-sequence inference; other channels do not. "
                "Playlist/model type conflicts require review. "
                "Predictions and source observations are unchanged."
            ),
            *report.get("limitations", []),
        ],
    )
    assert [r["classification"] for r in result["items"]] == [
        r["classification"] for r in report["items"]
    ]
    return result


def load_evidence_collection(
    directory: Path,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("format") not in {
        "gnn-playlist-collection-v1",
        "geo-playlist-collection-v1",
        "reference-playlist-collection-v1",
    }:
        raise ValueError("Unsupported playlist collection")
    sources = []
    for entry in manifest["sources"]:
        if not re.fullmatch(r"playlist-\d{2,3}", entry["directory"]):
            raise ValueError("Invalid evidence directory")
        path = directory / entry["directory"] / "evidence.json"
        if path.is_symlink() or path.parent.is_symlink():
            raise ValueError("Evidence must stay inside its collection")
        source = json.loads(path.read_text(encoding="utf-8"))
        expected = (
            manifest.get("channel")
            if manifest["format"] == "reference-playlist-collection-v1"
            else "Geo"
            if manifest["format"] == "geo-playlist-collection-v1"
            else "GNN"
        )
        if expected not in RESEARCH_CHANNEL_IDS:
            raise ValueError("Unconfigured evidence channel")
        if (
            source.get("channel") != expected
            or source.get("playlist_id") != entry["playlist_id"]
        ):
            raise ValueError("Collection/source identity mismatch")
        sources.append(source)
    return sources, manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    fetch = sub.add_parser("collect")
    fetch.add_argument("--output", type=Path, required=True)
    fetch.add_argument("--budget", type=int, default=120)
    all_fetch = sub.add_parser("collect-gnn")
    all_fetch.add_argument("--output", type=Path, required=True)
    all_fetch.add_argument("--cached-khabar", type=Path)
    all_fetch.add_argument("--budget", type=int, default=400)
    geo_fetch = sub.add_parser("collect-geo")
    geo_fetch.add_argument("--output", type=Path, required=True)
    geo_fetch.add_argument("--start-date", type=date.fromisoformat, required=True)
    geo_fetch.add_argument("--end-date", type=date.fromisoformat, required=True)
    geo_fetch.add_argument("--budget", type=int, default=200)
    geo_fetch.add_argument("--cached-geo", type=Path)
    geo_fetch.add_argument("--discovery-cache", type=Path)
    geo_fetch.add_argument(
        "--program", action="append", choices=sorted(RESEARCH_SHOW_ALIASES["Geo"])
    )
    geo_fetch.add_argument("--include-adjacent-months", action="store_true")
    reference_fetch = sub.add_parser("collect-reference")
    reference_fetch.add_argument(
        "--channel", choices=["ARY", "Samaa", "Dunya"], required=True
    )
    reference_fetch.add_argument("--output", type=Path, required=True)
    reference_fetch.add_argument("--start-date", type=date.fromisoformat, required=True)
    reference_fetch.add_argument("--end-date", type=date.fromisoformat, required=True)
    reference_fetch.add_argument("--playlist", action="append", required=True)
    reference_fetch.add_argument(
        "--cached-source", type=Path, action="append", default=[]
    )
    reference_fetch.add_argument("--budget", type=int, default=320)
    apply = sub.add_parser("apply")
    apply.add_argument("--source", type=Path, required=True)
    apply.add_argument("--evidence", type=Path, required=True)
    apply.add_argument("--output", type=Path, required=True)
    apply.add_argument("--max-hours", type=float, default=36)
    all_apply = sub.add_parser("apply-gnn")
    all_apply.add_argument("--source", type=Path, required=True)
    all_apply.add_argument("--evidence", type=Path, required=True)
    all_apply.add_argument("--output", type=Path, required=True)
    reference_apply = sub.add_parser("apply-reference")
    reference_apply.add_argument("--source", type=Path, required=True)
    reference_apply.add_argument(
        "--evidence", type=Path, required=True, action="append"
    )
    reference_apply.add_argument("--output", type=Path, required=True)
    reference_apply.add_argument("--dunya-intake", type=Path)
    args = parser.parse_args()
    try:
        if args.command in {
            "collect",
            "collect-gnn",
            "collect-geo",
            "collect-reference",
        }:
            with httpx.Client(timeout=25, follow_redirects=False) as client:
                reader = OfficialReader(
                    client, get_settings().youtube_api_key or "", args.budget
                )
                if args.command == "collect-reference":
                    result = collect_reference(
                        reader,
                        args.output,
                        args.channel,
                        args.start_date,
                        args.end_date,
                        args.playlist,
                        args.cached_source,
                    )
                elif args.command == "collect-geo":
                    result = collect_geo(
                        reader,
                        args.output,
                        args.start_date,
                        args.end_date,
                        args.cached_geo,
                        include_adjacent_months=args.include_adjacent_months,
                        programs=set(args.program) if args.program else None,
                        discovery_cache=args.discovery_cache,
                    )
                elif args.command == "collect-gnn":
                    result = collect_gnn(reader, args.output, args.cached_khabar)
                else:
                    result = collect(reader, args.output)
            summary = {
                k: v
                for k, v in result.items()
                if k not in {"members", "discovery", "sources"}
            }
            if "discovery" in result:
                summary["discovery_requests"] = result["discovery"]["api_requests"]
                summary["source_playlists"] = len(result["sources"])
                summary["reused_caches"] = sum(
                    s["reused_cache"] for s in result["sources"]
                )
            print(json.dumps(summary), flush=True)
        else:
            source = json.loads(
                (args.source / "predictions.json").read_text(encoding="utf-8")
            )
            if args.command in {"apply-gnn", "apply-reference"}:
                sources = []
                manifests = []
                for directory in (
                    args.evidence
                    if args.command == "apply-reference"
                    else [args.evidence]
                ):
                    loaded, manifest = load_evidence_collection(directory)
                    sources.extend(loaded)
                    manifests.append(manifest)
                result = (
                    enrich_reference_channels(source, sources)
                    if args.command == "apply-reference"
                    else enrich_gnn(source, sources)
                )
                if args.command == "apply-reference" and args.dunya_intake:
                    from tools.dunya_nuqta_research import enrich_descriptions

                    for show in DUNYA_PROGRAMS:
                        if any(
                            s["channel"] == "Dunya" and s["program"] == show
                            for s in sources
                        ):
                            result = enrich_descriptions(
                                result, args.dunya_intake, sources=sources, program=show
                            )
                result["playlist_collection"] = {
                    "api_requests_used_now": sum(
                        m["api_requests_used_now"] for m in manifests
                    ),
                    "discovery_requests": sum(
                        m["discovery"]["api_requests"] for m in manifests
                    ),
                }
            else:
                evidence = json.loads(
                    (args.evidence / "evidence.json").read_text(encoding="utf-8")
                )
                result = enrich(source, evidence, args.max_hours)
            write_report(result, args.output)
            print(json.dumps(result["playlist_research"]), flush=True)
    except (CollectionError, ValueError) as error:
        parser.exit(2, f"{error}\n")
    except (OSError, KeyError, TypeError):
        parser.exit(
            2,
            "Research stopped; no completed output substituted. Inspect source/config privately.\n",
        )


if __name__ == "__main__":
    main()
