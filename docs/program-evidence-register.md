# Program evidence register

Updated: 8 November 2026 (PKT).

Geo **Report Card only** now has the user's [monthly clip-playlist and bounded
publication-order convention](geo-report-card-sequence.md). It supports the older
headerless clip format without silently generalising to other Geo shows. Six
27 October candidates are included provisionally; source evidence and model scores
remain distinct, and late uploads can still violate the convention.

Geo now has a separately scoped [description-header and playlist cross-check
implementation](geo-description-evidence.md) for all three reference shows.
It supersedes the older "undated Geo descriptions are not inspected" limitation
below, without changing frozen predictions or inheriting GNN's upload-order rule.
The implementation excludes copied-header vlogs and keeps actual source times.

ARY and SAMAA were subsequently audited one at a time. Their actual title and
playlist evidence, spelling rules, missing-show/date cases, publisher/model
disagreements and costs are recorded in [ARY/SAMAA evidence](ary-samaa-program-evidence.md).
Neither inherits GNN's upload-sequence episode assumption. Dunya **Nuqta e Nazar**
now has its own [show-first, upload-order experiment](dunya-nuqta-evidence.md),
with exact description matching as corroboration/fallback, not its primary gate.
Its interval links remain provisional; the convention is not applied to other
Dunya shows or other channels automatically.
On the Front now has its own [two-playlist audit and grouping experiment](dunya-front-evidence.md).
Kamran Khan is **Ended — user-reported on 6 November 2026**, with no end date
supplied. It is no longer a pending programme audit. Retain historical records
and the original reference entry; do not request its playlists or invent uploads.
Do not ask for the Nuqta/On the Front playlists again.

This is the research project's memory of program-identification clues, their
sources, validation status and remaining gaps. It is documentation, not active
classifier configuration, training labels or proof of accuracy. Adding a note here
does not change classifications, reports or production policy gates.

## What identifies what

| Decision | Useful evidence | What it does not establish |
| --- | --- | --- |
| Which show? | Actual membership in a verified official program playlist; channel-scoped program names and aliases | Whether the upload is a clip/full episode, or which episode it belongs to |
| Clip or full program? | ML prediction using title, duration and available context; validated patterns specific to that show | A date alone is not proof of a full episode; an undated title is not proof of a clip |
| Which broadcast episode? | Explicit episode date in the title, supported by other consistent evidence | Publication date, playlist-added date and playlist position are not automatically broadcast dates |
| Which report cell? | Channel + configured program + episode date + proposed upload type | Unresolved relationships must not be silently filled or counted as confirmed |

The report requirement is **daily reports across a selected week**, not views
measured exactly seven days after upload. Current saved view observations must
remain labeled as such.

## First program to investigate: GNN / Khabar Hai

| Field | Recorded information | Status |
| --- | --- | --- |
| Channel / program | GNN / Khabar Hai | Initial research target |
| Program playlist | <https://www.youtube.com/playlist?list=PLNSD0EXJ-HpIpegrHsSBKLgCSym6cZflp> | API-verified GNN ownership and full 4,935-entry membership scan on 29 October; content/episode correctness not independently labeled |
| Example supplied | <https://www.youtube.com/watch?v=vBQ-VvfVT_4> | Reference for inspection, not an independently labeled training example |
| Mixed contents | User reports that the playlist contains both clips and full programs | User observation; not a validated classification rule |
| Full-program title pattern | User checked that full Khabar Hai programs usually have dates in their titles | User observation; date-bearing clips and undated full episodes still need checking |
| Working hypothesis | Playlist membership helps identify the show; title date plus episode-like duration can support a full-program candidate | Membership-assisted show proposals implemented; dates still do not force a full-program classification |
| Biggest unresolved issue | Assigning undated clips to the correct dated broadcast episode | Open; proximity alone is insufficient |
| Upload pattern | User reports full program, its clips, next full program, its clips; playlist order is not publication order | Bounded publication-sequence hypotheses implemented; not independently evaluated |

Do not carry this pattern over to Geo, ARY, Samaa or Dunya without checking their
own conventions. No universal duration threshold or
date-present/date-absent classifier has been agreed.

## All reference GNN shows: collected, not independently labeled

Official API discovery now covers Khabar Hai, LWDSM (Live with Dr. Shahid Masood)
and News Edge. Six GNN-owned lists were scanned/reused: main/Clips for Khabar,
main/Latest/Clips for LWDSM, and News Edge with Fereeha Idrees. Exact IDs, costs,
timestamps and results are in [the experiment record](playlist-grouping-research.md#extension-to-all-three-reference-gnn-shows).

Each show has 28 matching uploads in the saved 22–28 October publication intake.
After fixing explicit two-digit title years, the shared sequence heuristic
produced 16 / 21 / 16 tentative episode links, respectively. Eight News Edge links
fall inside the report week. Its 26 and 27 October named full candidates now enter
the daily preview. The original blank result was a parser bug, not missing dated
evidence. This is implementation coverage, not confirmation that Khabar's observed
upload convention generalizes correctly to the other shows. Independent episode
checks are still missing. Program identity, clip/full type and episode date
remain separate decisions; model predictions were not changed.

## Geo reference shows: monthly membership integrated, episode dates separate

The supplied playlist-title inventory is now implemented in the same isolated
GNN/Geo research path, not the production registry or live collector. Official
API discovery found 2,837 Geo-owned playlists. The completed report-week scope
uses 18 October lists, including panelist-specific Report Card lists and both
Capital Talk full-program lists. Individual video IDs are deduplicated per show.

| Reference show | October source lists | Matched saved week uploads | Newly associated with show |
| --- | --- | --- | --- |
| Report Card | 13 | 41 | 34 |
| Capital Talk | 3 | 21 | 14 |
| Shahzaib Khanzada (worksheet spelling) | 2 | 11 | 9 |

Report Card panelists are not separate programs. A host's name alone is not show
evidence: Khanzada vlogs, HD long-form collections and reels are not silently
conflated with the TV program. Named TV Clips and the complete Aaj Shahzeb
Khanzada show phrase map to the worksheet's existing canonical name. Shorts are
kept outside this collection scope, not relabeled as normal clips.

Geo **does not inherit GNN's publication-sequence heuristic**. A monthly list can
propose the show but never the episode date or clip/full type. Explicit unique
title dates remain metadata proposals; undated clips stay in their program inbox
and outside episode-specific worksheet totals. The real daily website now also
offers a clearly labelled publication-date view, its default, which displays
these actual saved uploads without assigning a broadcast episode. Both daily
and weekly downloads preserve the selected date basis. This is not measured
grouping accuracy; see the blank-worksheet correction in the experiment record.

The shared research date parser now handles English named-month/ordinal forms,
compact day-month forms, two-/four-digit years, unambiguous numeric orders,
year-first dates, Unicode dashes/spacing, and Urdu month/digit forms. Short years
are resolved only near publication year. Conflicting, invalid, future, missing-year
and ambiguous numeric dates remain unresolved. Original titles are never rewritten.
No date parser can establish broadcast membership merely from a date-looking title.

Saved complete cache: `data/program-playlist-evidence/geo-reference-oct-20261029/`.
Current combined run: `data/private-classifier-demo/run-20261029-gnn-geo-playlists-v2/`.
The broader September/October attempt stopped on a repeated September pagination
token; incomplete evidence was not published or used. Complete observations were
reused without resetting retention timestamps. See the experiment record for cost
and reproduction commands.

## Guardrails to retain

- Verify actual playlist-item membership and the video owner channel. A playlist
  URL pasted into a generic video description does not establish membership.
- Keep program identity, upload type and episode assignment as separate decisions.
- Do not attach clips to the nearest full upload solely by time or playlist order.
- Allow clips-only episodes, delayed uploads, duplicate full candidates and missing
  playlists/dates. Keep conflicts visible rather than guessing.
- The original Excel reference is dated 20 June 2024. Its program names and time
  blocks are a starting reference, not a verified current broadcast schedule.
- Predictions must not become their own ground truth. Independent source checks
  are required before reporting real-data classification accuracy.
- Keep new research results separate from synthetic fixtures and the live database.

## Where things live now

| Concern | Existing location | Current behavior |
| --- | --- | --- |
| Saved real metadata | `data/real-report-intake-week-20261022-28/` | Ignored local intake; original metadata and observation times |
| Clip/full model | `apps/api/app/upload_ml/inference.py`; `data/ai-website-beta/ml/artifact/` | Frozen BGE + LightGBM research inference, calibrated on synthetic data |
| Research program matching | `tools/private_classifier_demo.py::program_candidate`; `tools/program_playlist_research.py::enrich_reference_channels`; `apps/api/app/services/research_program_identity.py` | Channel-scoped title aliases and deduplicated official memberships for the reference GNN/Geo shows; no host-only vlog mapping |
| Research episode dates | `tools/private_classifier_demo.py::episode_candidate`; `tools/program_playlist_research.py::enrich` | Explicit title dates preserved; separate tentative closed-interval sequence proposals for otherwise undated clips |
| Research model inputs | `tools/private_classifier_demo.py::feature_records` | Playlist evidence is currently marked missing |
| Saved predictions | `data/private-classifier-demo/` | Ignored local runs; proposed classes and groups, not confirmed labels |
| Daily report construction | `apps/api/app/services/research_daily_report.py::daily_report` | Reads saved predictions and program/date proposals; leaves missing links blank |
| Existing application program configuration | [Program Registry](program-registry.md) and [Program matching](program-matching.md) | Existing architecture has official-playlist/alias concepts; do not create a competing production registry |
| Demo launch and limits | [Private classifier demo](private-classifier-demo.md) | Existing AI beta Reports, real review and daily Excel views |

The [playlist grouping experiment](playlist-grouping-research.md) records the
initial Khabar scan and all-show extension, with actual cached scans, costs,
proposals, exclusions and unchanged model predictions. It is wired into
the same research demo; this does not establish measured grouping accuracy.

## Next agreed direction

### Planned content verification: audio fingerprints

On 6 November the user requested keeping audio fingerprinting as the future
content-level check for clip-to-episode membership. **Planned, not implemented
or evaluated.** Upload order and description matching remain provisional metadata
evidence; audio matching is intended to catch even plausible-looking wrong links,
not only uploads that the existing rules already flag as ambiguous.

- Obtain an explicitly permitted audio source before implementing media intake.
  No audio retrieval/download or change to production policy gates is authorized
  by this planning note.
- Index registered full-programme audio once, then compare candidate clip excerpts
  with likely episodes. Show identity and dates narrow the initial search; expand
  when necessary instead of treating the nearest upload as confirmed truth.
- Evaluate matching at multiple distinctive audio positions/consistent offsets.
  Shared intros, repeated news footage, edits, added music and poor audio must be
  tested; a fingerprint match is not an automatic guarantee of the dated episode.
- Preserve an unresolved result when evidence is insufficient. Independently
  checked real clips, including early/late uploads, missing/duplicate full uploads
  and reused content, are required to measure false links, coverage and cost.

This does not replace the need to evaluate the separate clip/full classifier or
turn predictions into their own training labels.

### Next programme in the reference order

On the Front's **8PM reference worksheet entry** now has two user-supplied,
API-verified sources: Chunks `PLaH3tDQQle4son29_5q4JN5M8niCDct_t` and full
`PLaH3tDQQle4tvfUAWO-JmauO_98HatgaF`. See the linked audit above for actual
metadata patterns, source cost, separate type checks, provisional dates and the
ten-row export capacity limitation. About 25 minutes + show title is an indication,
not an automatic full/clip decision. Missing list membership is not an exclusion.

**Kamran Khan — Ended** (user instruction, 6 November 2026). Leave the 10PM
reference entry in place, show its current ended status in the real-data beta,
and retain any historical observations. No exact cessation date was provided;
do not apply an invented end date to past episodes. No new playlist audit or
classification implementation is planned for this show. Nuqta/On the Front rules
are not extended to it. The next practical report task is the existing ten-chunk
Excel overflow handling (now implemented with expandable rows; see
`report-row-overflow.md`), not another Kamran Khan source request.

The user requested real-data clip/full training instead of synthetic training.
The [real-data training workflow](real-upload-training.md) now prepares blind
supervision and supports guarded offline fitting/evaluation. Its first 300-record
packet has zero reviewed labels, so no real-trained model exists yet. Program
grouping remains a separate task; this workflow does not implement it.

The original Khabar-first sequence was extended to all reference GNN shows at the
user's request. Independent review remains the next validation step for each:

1. Verify the supplied playlist through the official API and collect bounded,
   timestamped membership evidence.
2. Match member video IDs to existing real research records. Preserve source
   metadata; do not rewrite titles to force matches.
3. Use that evidence to propose program identity. Evaluate clip/full prediction
   and episode assignment separately.
4. Inspect dated and undated examples, short full candidates, long clips, delayed
   uploads and conflicts. Record independent labels outside model features.
5. Rebuild the isolated daily report and compare its included and excluded videos
   against checked examples before extending the approach to another program.

## How to update this register

Add a row/program entry with: channel, canonical show, playlist URL if available,
observed pattern, source/example IDs, counterexamples, validation status and next
check. Distinguish **user-observed**, **API-verified membership**, **independently
labeled**, **implemented** and **evaluated**. Never promote one status to another
without evidence. Do not put API keys, raw credentials or private labels here.
