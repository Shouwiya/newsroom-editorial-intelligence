"""Offline research only: frozen-model proposals, never application records or approvals.

Run with PYTHONPATH=apps/api from the repository root. No collector, API key,
production database, synthetic importer, label reader, or external LLM is used.
"""

from __future__ import annotations

import argparse
import copy
import csv
import hashlib
import json
import os
import re
import shutil
import unicodedata
from collections import Counter
from datetime import UTC, date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import StringIO
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from app.metadata_pilot import (
    MAX_INPUT_BYTES,
    MAX_RESEARCH_VIDEOS,
    aware,
    csv_safe,
    normalize_items,
    reference_programs,
)
from app.services.beta_program_report import CHANNELS
from app.services.research_program_identity import (
    RESEARCH_SHOW_ALIASES,
    research_show_matches,
)
from app.upload_ml.features import Metadata, ProgramContext, normalize

ROOT = Path(__file__).resolve().parents[1]
ASSETS = Path(__file__).with_name("private_classifier_ui")
MARKER = "Private offline classifier research v1\n"
PKT = ZoneInfo("Asia/Karachi")


def load_intake(intake: Path, now: datetime) -> list[dict[str, Any]]:
    """Allowlisted observations only; no labels, title rewrites, or synthetic remapping."""
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    channel_ids: set[str] = set()
    manifest_path = intake / "manifest.json"
    manifest = (
        json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest_path.exists()
        else {}
    )
    paginated = manifest.get("format") == "real-report-intake-v2"
    if paginated and (
        manifest.get("synthetic") is not False
        or manifest.get("source") != "youtube_api"
    ):
        raise ValueError("Real official-API research manifest required")
    scope_channels = (
        {c["channel"]: c for c in manifest.get("channels", [])} if paginated else {}
    )
    if paginated and set(scope_channels) != set(CHANNELS):
        raise ValueError("All reference channels must have a coverage entry")
    for channel in CHANNELS:
        files = scope_channels[channel]["files"] if paginated else [f"{channel}.json"]
        if len(files) != len(set(files)) or len(files) > MAX_RESEARCH_VIDEOS // 500 + 1:
            raise ValueError("Duplicate or excessive intake chunks")
        for filename in files:
            if (
                not isinstance(filename, str)
                or Path(filename).name != filename
                or not filename.endswith(".json")
            ):
                raise ValueError("Intake chunks must stay in the intake directory")
            path = intake / filename
            if path.is_symlink() or path.resolve().parent != intake.resolve():
                raise ValueError("Intake chunks must stay in the intake directory")
            clean = load_chunk(
                path, channel, now, scope_channels.get(channel, {}).get("channel_id")
            )
            if not clean:
                continue
            channel_id = clean[0]["channel_id"]
            if channel_id in channel_ids and any(
                r["channel_id"] == channel_id and r["channel"] != channel for r in rows
            ):
                raise ValueError("Duplicate channel identity")
            channel_ids.add(channel_id)
            for row in clean:
                if row["video_id"] in seen:
                    raise ValueError("Duplicate video across intake chunks")
                if paginated and not aware(manifest["window_start"]) <= aware(
                    row["published_at"]
                ) < aware(manifest["window_end"]):
                    raise ValueError("Video outside the declared collection window")
                seen.add(row["video_id"])
                rows.append(row)
                if len(rows) > MAX_RESEARCH_VIDEOS:
                    raise ValueError(
                        "Research corpus exceeds the bounded 10,000-record limit"
                    )
    if paginated and (
        len(rows) != manifest["total"]
        or any(
            sum(r["channel"] == c for r in rows) != scope_channels[c]["collected"]
            for c in CHANNELS
        )
    ):
        raise ValueError("Intake count does not reconcile with its manifest")
    return sorted(rows, key=lambda r: (r["published_at"], r["video_id"]), reverse=True)


def load_chunk(
    path: Path, channel: str, now: datetime, expected_channel_id: str | None = None
) -> list[dict[str, Any]]:
    with path.open("rb") as stream:
        raw = stream.read(MAX_INPUT_BYTES + 1)
    if len(raw) > MAX_INPUT_BYTES:
        raise ValueError("Intake exceeds bounded file size")
    payload = json.loads(raw)
    collection = payload["collection"]
    channel_id = payload["channel"]["id"]
    if expected_channel_id and channel_id != expected_channel_id:
        raise ValueError("Channel identity conflicts with its manifest")
    clean = normalize_items(
        payload,
        channel=channel,
        channel_id=channel_id,
        observed_at=aware(collection["completed_at"]),
        source=collection["source"],
        now=now,
    )
    for row in clean:
        identifier = row["video_id"]
        actual = aware(collection["observed_at_by_video"][identifier])
        if not now - timedelta(days=30) < actual <= now:
            raise ValueError("Expired or future observation")
        if not row["published_at"] or aware(row["published_at"]) > actual:
            raise ValueError("Missing or inconsistent publication timestamp")
        row["observed_at"] = actual.isoformat()
        # Recompute after replacing the file-level time with the actual batch time.
        row["record_hash"] = hashlib.sha256(
            json.dumps(
                {k: v for k, v in row.items() if k != "record_hash"},
                sort_keys=True,
                ensure_ascii=False,
            ).encode()
        ).hexdigest()
    return clean


def feature_records(rows: list[dict[str, Any]]) -> list[Metadata]:
    return [
        Metadata(
            title=r["title"],
            duration_seconds=r["duration_seconds"],
            published_at=aware(r["published_at"]),
            observed_at=aware(r["observed_at"]),
            channel=r["channel_id"],
            programs=[
                ProgramContext(name=p["name"]) for p in reference_programs(r["channel"])
            ],
            # Actual playlists and current schedules were NOT collected. Do not invent them.
            playlist="missing",
        )
        for r in rows
    ]


def program_candidate(title: str, channel: str) -> tuple[str | None, str]:
    if channel in RESEARCH_SHOW_ALIASES:
        matches = [
            name
            for name in RESEARCH_SHOW_ALIASES[channel]
            if research_show_matches(channel, name, title, anchor=channel == "GNN")
        ]
        if len(matches) == 1:
            return matches[
                0
            ], "Channel-scoped show-name/alias phrase; proposed, not verified"
        if len(matches) > 1:
            return None, "Multiple program names in title"
        return None, "No explicit reference-name phrase"
    title = f" {normalize(title)} "
    names = [p["name"] for p in reference_programs(channel)]
    aliases = {
        name: values[:1] if channel == "GNN" else values
        for name, values in RESEARCH_SHOW_ALIASES.get(channel, {}).items()
    }
    matches = [
        name
        for name in names
        if any(
            f" {normalize(alias)} " in title
            for alias in (
                aliases.get(name, ())
                if channel == "Geo" and name == "Shahzaib Khanzada"
                else [name, *aliases.get(name, ())]
            )
        )
    ]
    # One generic word ('Khabar') does not reliably establish show membership.
    strong = [
        name for name in matches if len(normalize(name).split()) > 1 or name == "LWDSM"
    ]
    if len(strong) == 1:
        return strong[0], "Exact reference-name phrase; proposed, not verified"
    if len(strong) > 1:
        return None, "Multiple program names in title"
    return (
        None,
        "Generic name needs review" if matches else "No explicit reference-name phrase",
    )


def episode_candidate(title: str, published: datetime) -> tuple[str | None, str]:
    """Explicit title dates only. Ambiguous numeric dates and conflicts stay unresolved."""
    months = {
        "january": 1,
        "february": 2,
        "march": 3,
        "april": 4,
        "may": 5,
        "june": 6,
        "july": 7,
        "august": 8,
        "september": 9,
        "october": 10,
        "november": 11,
        "december": 12,
        "jan": 1,
        "feb": 2,
        "mar": 3,
        "apr": 4,
        "jun": 6,
        "jul": 7,
        "aug": 8,
        "sep": 9,
        "sept": 9,
        "oct": 10,
        "nov": 11,
        "dec": 12,
        "جنوری": 1,
        "فروری": 2,
        "مارچ": 3,
        "اپریل": 4,
        "مئی": 5,
        "جون": 6,
        "جولائی": 7,
        "اگست": 8,
        "ستمبر": 9,
        "اکتوبر": 10,
        "نومبر": 11,
        "دسمبر": 12,
    }
    month = "|".join(sorted(months, key=len, reverse=True))
    # Normalize typography/digits for parsing only. Never rewrite stored source titles.
    normalized = unicodedata.normalize("NFKC", title).casefold()
    normalized = "".join(
        str(unicodedata.decimal(c)) if c.isdecimal() else c for c in normalized
    )
    normalized = re.sub(r"[\u200b-\u200f\ufeff]", "", normalized)
    normalized = re.sub(r"[\u2010-\u2015\u2212]", "-", normalized)
    normalized = re.sub(r"(?<=\d)(st|nd|rd|th)\b", "", normalized)
    if re.search(
        rf"(?<!\w)\d{{1,2}}\s*(?:-|to|and|&|اور)\s*\d{{1,2}}\s*(?:{month})\b"
        rf"|\b(?:{month})\s*\d{{1,2}}\s*(?:-|to|and|&)\s*\d{{1,2}}\b",
        normalized,
    ):
        return None, "Title contains a date range, not one explicit episode date"
    year = r"(?:\d{4}|\d{2})"
    patterns = [
        ("ymd", r"(?<!\w)(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?!\w)"),
        ("dmy", rf"(?<!\w)(\d{{1,2}})[ ,/.-]*({month})[ ,/.-]*({year})(?!\w)"),
        ("mdy", rf"(?<!\w)({month})[ ,/.-]*(\d{{1,2}})[ ,/.-]+({year})(?!\w)"),
        ("numeric", rf"(?<!\w)(\d{{1,2}})[/.-](\d{{1,2}})[/.-]({year})(?!\w)"),
    ]
    dates: set[date] = set()
    remainder = normalized
    for kind, pattern in patterns:
        for match in re.finditer(pattern, remainder):
            first, second, third = match.groups()
            if kind == "ymd":
                y, m, d = int(first), int(second), int(third)
            else:
                y = int(third)
                if kind == "numeric":
                    a, b = int(first), int(second)
                    if a <= 12 and b <= 12 and a != b:
                        return None, "Ambiguous numeric title date"
                    d, m = (b, a) if a <= 12 < b else (a, b)
                elif kind == "dmy":
                    d, m = int(first), months[second]
                else:
                    m, d = months[first], int(second)
            if kind != "ymd" and len(third) == 2:
                publication_year = published.astimezone(PKT).year
                candidates = [
                    candidate
                    for candidate in range(publication_year - 1, publication_year + 2)
                    if candidate % 100 == y
                ]
                if len(candidates) != 1:
                    return (
                        None,
                        "Short title year cannot be resolved near publication year",
                    )
                y = candidates[0]
            try:
                dates.add(date(y, m, d))
            except ValueError:
                return None, "Invalid title date"
        remainder = re.sub(pattern, " ", remainder)
    # An unsupported/partial second date blocks any otherwise valid date, and
    # cannot later be treated as a completely undated clip by the sequence join.
    if re.search(
        rf"(?<!\w)\d{{1,2}}[ ,/.-]*(?:{month})|(?:{month})[ ,/.-]*\d{{1,2}}(?!\d)\b"
        r"|(?<!\w)\d{1,4}[/.-]\d{1,2}[/.-]\d+(?!\w)"
        r"|(?<!\w)\d{4}[/.-]\d{1,2}(?!\w)|(?<!\w)\d{1,2}/\d{1,2}(?!\w)",
        remainder,
    ):
        return None, "Incomplete or unsupported title date"
    if len(dates) > 1:
        return None, "Conflicting explicit title dates"
    if not dates:
        return None, "No unique explicit title date; publication is not episode date"
    value = dates.pop()
    if value > published.astimezone(PKT).date():
        return None, "Title refers to a future date / possible teaser"
    return value.isoformat(), "Explicit title date; broadcast date still unverified"


def refresh_title_proposals(
    report: dict[str, Any], channel: str = "GNN"
) -> dict[str, Any]:
    """Reparse original metadata without reclassifying or feeding guesses back in."""
    if report.get("playlist_research") or any(
        r.get("episode_method") == "upload_sequence" for r in report.get("items", [])
    ):
        raise ValueError(
            "Rebuild from the original baseline, not previous sequence guesses"
        )
    if (
        report.get("format") != "private-classifier-research-v1"
        or report.get("synthetic") is not False
    ):
        raise ValueError("Real research baseline required")
    result = copy.deepcopy(report)
    for row in result["items"]:
        if row["channel"] != channel:
            continue
        program, basis = program_candidate(row["title"], channel)
        episode, date_basis = episode_candidate(
            row["title"], aware(row["published_at"])
        )
        row.update(
            program=program,
            program_basis=basis,
            episode_date=episode,
            date_basis=date_basis,
            episode_method="explicit_title" if episode else "unresolved",
        )
    result["groups"] = group_items(result["items"])
    assert [r["classification"] for r in result["items"]] == [
        r["classification"] for r in report["items"]
    ]
    return result


def group_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[tuple[str, str, str | None], dict[str, Any]] = {}
    for row in items:
        if row["program"]:
            key = (row["channel"], row["program"], row["episode_date"])
            group = groups.setdefault(
                key,
                {
                    "channel": key[0],
                    "program": key[1],
                    "episode_date": key[2],
                    "videos": [],
                },
            )
            group["videos"].append(row["video_id"])
    by_id = {r["video_id"]: r for r in items}
    for group in groups.values():
        counts = Counter(
            by_id[i]["classification"]["prediction"] for i in group["videos"]
        )
        group["counts"] = dict(counts)
        group["state"] = (
            "Program inbox; episode unresolved"
            if group["episode_date"] is None
            else "Multiple full candidates; review duplicates"
            if counts["full_program"] > 1
            else "Clips only; full upload not identified"
            if counts["full_program"] == 0
            else "Proposed full + related uploads"
        )
    return sorted(
        groups.values(),
        key=lambda g: (g["episode_date"] or "", g["channel"], g["program"]),
        reverse=True,
    )


def build_report(rows: list[dict[str, Any]], classifier: Any) -> dict[str, Any]:
    records = feature_records(rows)
    # A bounded one-off collection is not a historical upload-pattern time series.
    predictions = classifier.predict(records, history=[])
    if len(predictions) != len(rows):
        raise ValueError("Model returned inconsistent result count")
    items = []
    for row, result in zip(rows, predictions, strict=True):
        program, basis = program_candidate(row["title"], row["channel"])
        episode, date_basis = episode_candidate(
            row["title"], aware(row["published_at"])
        )
        items.append(
            {
                **row,
                "classification": result,
                "program": program,
                "program_basis": basis,
                "episode_date": episode,
                "date_basis": date_basis,
                "source_url": f"https://www.youtube.com/watch?v={row['video_id']}",
            }
        )
    return {
        "format": "private-classifier-research-v1",
        "synthetic": False,
        "generated_at": datetime.now(UTC).isoformat(),
        "expires_at": (
            min(aware(r["observed_at"]) for r in rows) + timedelta(days=30)
        ).isoformat(),
        "accuracy": None,
        "ground_truth_count": 0,
        "model": {
            k: classifier.manifest[k]
            for k in (
                "family",
                "model_sha256",
                "encoder",
                "threshold",
                "feature_version",
            )
        },
        "limitations": [
            "Frozen BGE + LightGBM model trained/calibrated on synthetic metadata, not real labels.",
            "Model scores are not measured real-world accuracy or verified confidence.",
            "Reference programs are historical; no current schedule, playlists or prior history assumed.",
            "Program and episode grouping are metadata proposals, not ML-validated relationships.",
            "No video/audio/transcript analysis. No confirmed report totals or production writes.",
        ],
        "counts": dict(Counter(r["classification"]["prediction"] for r in items)),
        "items": items,
        "groups": group_items(items),
    }


def prediction_csv(report: dict[str, Any]) -> str:
    stream = StringIO(newline="")
    writer = csv.writer(stream)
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
        ]
    )
    for row in report["items"]:
        writer.writerow(
            [
                csv_safe(v)
                for v in [
                    row["video_id"],
                    row["channel"],
                    row["title"],
                    row["duration_seconds"],
                    row["published_at"],
                    row["observed_at"],
                    row["classification"]["prediction"],
                    row["classification"]["confidence"],
                    row["program"],
                    row["episode_date"],
                    row["source_url"],
                    "",
                    "",
                    "",
                    "",
                ]
            ]
        )
    return stream.getvalue()


def write_report(report: dict[str, Any], output: Path) -> None:
    """Generated results only, new directory. No ORM/database dependency or writes."""
    output.mkdir(parents=True, exist_ok=False)
    for name in ("index.html", "demo.js", "demo.css"):
        shutil.copyfile(ASSETS / name, output / name)
    shutil.copyfile(ROOT / "node_modules/daisyui/daisyui.css", output / "daisyui.css")
    (output / "predictions.json").write_text(
        json.dumps(report, ensure_ascii=False, allow_nan=False), encoding="utf-8"
    )
    (output / "predictions.csv").write_text(
        prediction_csv(report), encoding="utf-8-sig"
    )
    (output / "PRIVATE_RESEARCH_ONLY").write_text(MARKER, encoding="utf-8")


def handler_for(output: Path, port: int) -> type[BaseHTTPRequestHandler]:
    if (output / "PRIVATE_RESEARCH_ONLY").read_text(encoding="utf-8") != MARKER:
        raise ValueError("Not a generated private research directory")
    expires = aware(
        json.loads((output / "predictions.json").read_text(encoding="utf-8"))[
            "expires_at"
        ]
    )
    routes = {
        "/": ("index.html", "text/html"),
        "/demo.js": ("demo.js", "text/javascript"),
        "/demo.css": ("demo.css", "text/css"),
        "/daisyui.css": ("daisyui.css", "text/css"),
        "/predictions.json": ("predictions.json", "application/json"),
        "/predictions.csv": ("predictions.csv", "text/csv"),
    }

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            # Host allowlist + no CORS prevent remote origins / DNS-rebinding access.
            if self.headers.get("Host") != f"127.0.0.1:{port}":
                self.send_error(403)
                return
            if datetime.now(UTC) >= expires:
                self.send_error(
                    410, "Observation retention window expired; collect fresh metadata"
                )
                return
            route = routes.get(urlsplit(self.path).path)
            if not route:
                self.send_error(404)
                return
            name, mime = route
            body = (output / name).read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", f"{mime}; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; script-src 'self'; "
                "style-src 'self'; connect-src 'self'; img-src data:; "
                "frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
            )
            if mime == "text/csv":
                self.send_header(
                    "Content-Disposition", 'attachment; filename="predictions.csv"'
                )
            self.end_headers()
            self.wfile.write(body)

    return Handler


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    build = sub.add_parser("build")
    build.add_argument("--intake", type=Path, required=True)
    build.add_argument("--output", type=Path, required=True)
    serve = sub.add_parser("serve")
    serve.add_argument("--output", type=Path, required=True)
    serve.add_argument("--port", type=int, default=4441)
    args = parser.parse_args()
    if args.command == "build":
        # All model artifacts must already be cached; never upload data or call an LLM.
        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["TRANSFORMERS_OFFLINE"] = "1"
        from app.services.synthetic_retrieval import LocalBGE
        from app.upload_ml.inference import Classifier

        rows = load_intake(args.intake, datetime.now(UTC))
        print(
            f"Loaded {len(rows)} real metadata records. Loading frozen local model...",
            flush=True,
        )
        classifier = Classifier(
            ROOT / "data/ai-website-beta/ml/artifact",
            LocalBGE(ROOT / "data/synthetic-retrieval-model"),
        )
        report = build_report(rows, classifier)
        manifest_path = args.intake / "manifest.json"
        if manifest_path.exists():
            source_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            if source_manifest.get("format") == "real-report-intake-v2":
                report["collection_scope"] = source_manifest
        write_report(report, args.output)
        print(
            json.dumps(
                {
                    "output": str(args.output),
                    "predictions": report["counts"],
                    "groups": len(report["groups"]),
                    "accuracy": None,
                }
            ),
            flush=True,
        )
    else:
        server = ThreadingHTTPServer(
            ("127.0.0.1", args.port), handler_for(args.output, args.port)
        )
        print(f"Private research demo: http://127.0.0.1:{args.port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()


if __name__ == "__main__":
    main()
