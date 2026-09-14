"""Original fictional news corpus. No network, transcript scraping, or live DB input."""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import Database
from app.enums import ChannelKind, Provenance
from app.models import Channel, Organization, Video
from app.services.transcripts import SegmentInput, TranscriptInput, ingest_synthetic_transcript

# Independently authored scenario briefs, not imported titles, descriptions or transcripts.
STORIES = [
    ("fuel vouchers", "Mereford", "households", 1200, 900, "identity checks", "travel costs"),
    (
        "electric bus trial",
        "Larkhaven",
        "buses",
        18,
        12,
        "charging inspections",
        "accessible transport",
    ),
    ("flood shelters", "Cedar Vale", "shelters", 14, 11, "water testing", "safe accommodation"),
    ("school meal pilot", "Brindle", "schools", 40, 28, "kitchen certification", "child nutrition"),
    (
        "clinic evening hours",
        "Juniper Bay",
        "clinics",
        9,
        6,
        "staff recruitment",
        "access after work",
    ),
    (
        "canal repairs",
        "Stonewick",
        "canal sections",
        22,
        16,
        "engineering surveys",
        "farm irrigation",
    ),
    ("library broadband", "Elm Reach", "libraries", 16, 10, "network testing", "digital access"),
    (
        "market relocation",
        "Maple Quay",
        "stalls",
        300,
        240,
        "lease verification",
        "trader livelihoods",
    ),
    (
        "rail crossing upgrades",
        "Wrenfield",
        "crossings",
        13,
        8,
        "safety assessments",
        "pedestrian safety",
    ),
    (
        "heat relief stations",
        "Amber Hollow",
        "stations",
        32,
        24,
        "electricity connections",
        "outdoor workers",
    ),
    (
        "water meter trial",
        "Orchard End",
        "meters",
        800,
        600,
        "calibration checks",
        "billing accuracy",
    ),
    (
        "apprenticeship places",
        "Birchpoint",
        "places",
        150,
        100,
        "employer agreements",
        "youth employment",
    ),
    (
        "food safety inspections",
        "Alder Gate",
        "markets",
        25,
        19,
        "inspector training",
        "consumer protection",
    ),
    (
        "waste sorting pilot",
        "Pine Crossing",
        "streets",
        60,
        45,
        "container deliveries",
        "cleaner public spaces",
    ),
    (
        "sports ground repairs",
        "Reedminster",
        "grounds",
        12,
        7,
        "drainage work",
        "community recreation",
    ),
    (
        "river ferry service",
        "Willow Port",
        "sailings",
        20,
        14,
        "vessel certification",
        "commuter connections",
    ),
    ("rental advice desks", "Foxmere", "desks", 15, 9, "adviser accreditation", "tenant support"),
    ("tree planting programme", "Hawthorn", "trees", 5000, 3600, "soil surveys", "urban shade"),
    (
        "mobile health visits",
        "Clover Ridge",
        "villages",
        35,
        26,
        "vehicle servicing",
        "rural healthcare",
    ),
    (
        "exam transport support",
        "Finchborough",
        "routes",
        27,
        21,
        "school timetables",
        "exam attendance",
    ),
]
CHANNELS = [
    "Harbour Bulletin",
    "Civic Ledger",
    "Neighbourhood Desk",
    "Public Forum",
    "Evidence Review",
]


def story_content(story_index: int, channel_index: int) -> tuple[TranscriptInput, dict[str, Any]]:
    topic, place, unit, early, confirmed, condition, focus = STORIES[story_index]
    deadline = f"{story_index + 1} November 2025"
    claims = [
        (
            f"At this early briefing the announced proposal covers {early} {unit}. This "
            f"is the draft number, not a verified operational total. The council has "
            f"not yet released its signed schedule."
        ),
        (
            f"Correction: our earlier bulletin repeated a draft figure of {early} "
            f"{unit}. The signed schedule confirms {confirmed} {unit}, not {early}. The "
            f"earlier figure should not be used as the approved total."
        ),
        (
            f"The approved schedule lists {confirmed} {unit}. Residents say that a "
            f"number on paper does not establish whether the service reaches people who "
            f"need it. Their account concerns access, not a competing count."
        ),
        (
            f"A campaign leaflet still claims {early} {unit}, while the council's "
            f"signed schedule lists {confirmed}. We are reporting the disagreement "
            f"explicitly: the leaflet is a claim, and the schedule is the document "
            f"supporting the approved figure."
        ),
        (
            f"Our document review finds an approved total of {confirmed} {unit}. The "
            f"earlier {early} figure belongs to an unsigned proposal. Neither document "
            f"proves that all approved work has already been completed."
        ),
    ]
    angles = [
        (
            f"The announcement is framed as a quick response to {focus}. This bulletin "
            f"describes the promise without independently verifying its delivery. The "
            f"word proposed matters because approval can still change its scope."
        ),
        (
            f"Our emphasis is accountability. The change from {early} to {confirmed} "
            f"concerns scope, not a measured fall in demand. No budget calculation "
            f"follows from those two counts alone, and we have not inferred one."
        ),
        (
            "A fictional resident, Iona Brook, says applications should be available "
            "away from the town centre. Another, Tariq Moss, asks for clear opening "
            "hours. These two interviews illustrate concerns; they are not a "
            "representative survey."
        ),
        (
            f"Forum participants disagree about whether a smaller first phase is "
            f"prudent or inadequate. One speaker favours testing before expansion; "
            f"another argues that waiting worsens {focus}. These are attributed "
            f"opinions, not established outcomes."
        ),
        (
            "We separate three questions: what was proposed, what was approved, and "
            "what is operational. Only the first two have documentary figures here. "
            "Treating approval as delivery would erase the central uncertainty in this "
            "story."
        ),
    ]
    paragraphs = [
        (
            f"SYNTHETIC TRANSCRIPT. This is an original fictional newsroom exercise, "
            f"not captions from a real video. All channels, people, places and events "
            f"in this report are fictional. Today {CHANNELS[channel_index]} examines "
            f"{topic} in {place}."
        ),
        (
            f"The {place} council describes its {topic} initiative as a limited pilot "
            f"rather than a permanent entitlement. The background issue is {focus}. Our "
            f"source in this exercise is a fictional council briefing and its "
            f"subsequent paperwork, not material retrieved from YouTube."
        ),
        claims[channel_index],
        angles[channel_index],
        (
            f"The announced application deadline is {deadline}. That date is a deadline "
            f"for requests, not the first day of service. Applicants are told to keep "
            f"an acknowledgement. We cannot infer how many people applied from the "
            f"number of {unit} in the proposal."
        ),
        (
            f"Delivery remains conditional on {condition}. A council spokesperson says "
            f"the condition must be satisfied before the affected phase opens. There is "
            f"no independently verified completion date in the material available for "
            f"this report. A deadline for applications does not remove that uncertainty."
        ),
        (
            f"This story also raises a distinction between access and uptake. "
            f"Eligibility does not demonstrate participation, and participation would "
            f"not on its own establish an improvement in {focus}. We have no "
            f"before-and-after outcome study and make no claim that the pilot has "
            f"already succeeded."
        ),
        (
            f"A separate item on the bulletin concerns a proposed weekend street "
            f"festival in {place}. It has a different approval process and is not part "
            f"of the {topic} allocation. Shared geography should not be mistaken for "
            f"evidence that the two announcements share funding or deadlines."
        ),
        (
            "The material does not name a successful contractor, give an exact total "
            "budget, or report a verified number of beneficiaries already served. "
            "Questions asking for those facts cannot be answered from this transcript. "
            "The absence is deliberate in this synthetic exercise; we will not fill it "
            "with a guess."
        ),
        (
            f"To close, our {topic} coverage distinguishes a policy announcement from "
            f"evidence of delivery. Readers should retain the date and source of each "
            f"claim and watch for corrections. This transcript uses illustrative "
            f"timestamps only; there is no underlying broadcast recording or real "
            f"YouTube citation."
        ),
    ]
    content = TranscriptInput(
        segments=[
            SegmentInput(start_ms=i * 40_000, end_ms=(i + 1) * 40_000, text=paragraph)
            for i, paragraph in enumerate(paragraphs)
        ]
    )
    manifest = {
        "story_id": f"story-{story_index:02d}",
        "topic": topic,
        "place": place,
        "scenario_approved_total": confirmed,
        "draft_total": early,
        "unit": unit,
        "contains_approved_total": channel_index != 0,
        "correction_segment": 2 if channel_index == 1 else None,
        "questions": [
            {
                "question": f"What application deadline is stated for {topic} in {place}?",
                "answer": deadline,
                "segment_sequence": 4,
            },
            {
                "question": f"Which contractor won the {topic} contract in {place}?",
                "answer": None,
                "reason": "Not supplied; do not infer from another story.",
            },
        ],
        "annotation_status": "authored_fixture_expectations_not_measured_AI_results",
    }
    return content, manifest


def seed_corpus(session: Session, settings: Settings) -> list[dict[str, Any]]:
    if not settings.demo_mode or settings.environment == "production":
        raise ValueError("Corpus requires a non-production synthetic instance")
    if session.scalar(select(func.count(Organization.id))):
        raise ValueError("Corpus loader requires an empty database")
    org = Organization(
        name="SYNTHETIC Transcript Laboratory",
        slug="synthetic-transcript-lab",
        timezone="UTC",
        branding={"name": "SYNTHETIC LAB", "synthetic_demo": True},
    )
    session.add(org)
    session.flush()
    manifest = []
    for channel_index, name in enumerate(CHANNELS):
        channel = Channel(
            organization_id=org.id,
            name=f"SYNTHETIC {name}",
            youtube_channel_id=f"SYNTHETIC_CORPUS_CHANNEL_{channel_index}",
            synthetic=True,
            provenance=Provenance.DEMO,
            is_active=False,
            kind=ChannelKind.COMPETITOR,
        )
        session.add(channel)
        session.flush()
        for story_index, story in enumerate(STORIES):
            content, annotation = story_content(story_index, channel_index)
            video = Video(
                channel_id=channel.id,
                youtube_video_id=f"SYNTHETIC_CORPUS_{channel_index}_{story_index}",
                title=f"[SYNTHETIC] {story[0]} in {story[1]} — {name}",
                published_at=datetime(2025, 10, 1, tzinfo=UTC)
                + timedelta(days=story_index, hours=channel_index),
                duration_seconds=400,
                synthetic=True,
                provenance=Provenance.DEMO,
                metadata_hash=content.digest(),
                thumbnails={},
            )
            session.add(video)
            session.flush()
            transcript, _ = ingest_synthetic_transcript(
                session,
                settings=settings,
                organization_id=org.id,
                video_id=video.id,
                content=content,
            )
            manifest.append(
                {
                    **annotation,
                    "video_id": video.id,
                    "transcript_id": transcript.id,
                    "organization_id": org.id,
                    "channel": channel.name,
                    "synthetic": True,
                    "content_hash": transcript.content_hash,
                }
            )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="New directory; must not exist")
    args = parser.parse_args()
    directory = args.output.resolve()
    directory.mkdir(parents=False, exist_ok=False)
    path = directory / "synthetic-transcripts.sqlite3"
    settings = Settings(
        _env_file=None,
        environment="test",
        demo_mode=True,
        database_url=f"sqlite:///{path.as_posix()}",
        redis_url="",
    )
    database = Database(settings.database_url)
    try:
        database.create_schema()
        with database.session() as session, session.begin():
            manifest = seed_corpus(session, settings)
        with (directory / "reference-manifest.json").open("x", encoding="utf-8") as output:
            json.dump(manifest, output, ensure_ascii=False, indent=2)
        # Portable inspection/input artifact; annotations stay out of transcript text.
        corpus = []
        for channel_index in range(len(CHANNELS)):
            for story_index in range(len(STORIES)):
                content, _ = story_content(story_index, channel_index)
                entry = manifest[channel_index * len(STORIES) + story_index]
                corpus.append(
                    {
                        "video_id": entry["video_id"],
                        "channel": entry["channel"],
                        "source_type": "synthetic",
                        "indexing_status": "not_indexed",
                        "raw_text": "\n".join(segment.text for segment in content.segments),
                        "content_hash": content.digest(),
                        **content.model_dump(),
                    }
                )
        with (directory / "corpus.json").open("x", encoding="utf-8") as output:
            json.dump(corpus, output, ensure_ascii=False, indent=2)
    finally:
        database.engine.dispose()
    print(f"Created 100 synthetic transcripts and reference manifest in {directory}")


if __name__ == "__main__":
    main()
