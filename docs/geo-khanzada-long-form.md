# Khanzada YouTube formats in Chunks

Follow-up: [monthly source discovery](geo-programme-playlist-discovery.md) now
recognizes this official long-form/vlog family in future months without fixed
playlist IDs. The two IDs below are the original supplied source examples, not
an exhaustive permanent whitelist. Discovery does not import future videos or
modify the frozen October dataset.

8 November 2026. Beta research only; production collection, policy gates and
frozen ML predictions are unchanged.

## Approved scope

The workspace owner explicitly requested that YouTube-exclusive Khanzada vlogs
and long-form uploads contribute to Chunks for channel performance. They are not
necessarily excerpts of the TV broadcast. This supersedes the earlier blanket
exclusion only for the two supplied official Geo collections:

- October: <https://www.youtube.com/playlist?list=PLe0qsaTDMuMI>
- November: <https://www.youtube.com/playlist?list=PLbfhQGWz3Af0>

Official API scans verified the Geo owner, title and complete membership: 108
October entries (5 requests), 24 November entries (3 requests). An initial combined
metadata lookup used 1 request. Page loads and offline enrichment reuse the saved
evidence, not YouTube calls. These lists are not full-programme anchor sources and
are not added to automatic full-programme playlist discovery.

## Reporting rules

- A saved upload must belong to an approved source and have its own Khanzada show
  evidence, not merely a generic host name or channel footer.
- Explicit show-linked title date takes priority, then the dated show-description
  header. Copied descriptions can still be incorrect; this is not content proof.
- Vlog titles get `content_format=youtube_exclusive`; other approved long-form-only
  members get `youtube_long_form`. Both use the existing `clip` reporting bucket
  for the reference worksheet's Chunks, with a clearly labelled publisher rule.
- Undated YouTube formats never inherit a TV full-programme upload-order interval.
  Shorts, show conflicts and full/vlog conflicts remain excluded. No date is
  invented from playlist month, duration or the nearest episode.
- Membership in multiple sources does not duplicate a video. A supported TV full
  remains a full, and an ordinary TV clip overlapping the HD collection remains
  an ordinary clip. Different video IDs are not assumed to be media duplicates.
- Report and Excel evidence disclose the format policy. Publisher decisions have
  no fabricated ML confidence; original model predictions remain available.

## Saved October result

New isolated run: `data/private-classifier-demo/run-20261108-geo-longform-v1`.
All 5,415 original source records and frozen classifications are preserved. Every
non-Geo row is unchanged; previous runs remain intact.

Of 24 October playlist members already in the intake, 23 qualify as separate
YouTube formats (22 Vlog-titled, 1 other long-form). Twenty enter the 22–28 October
episode-date reports; three explicitly dated 21 October stay outside that week.
November membership matches no October-week source videos, so no pasted November
counts or invented records are inserted.

| Show date | Added YouTube formats | All Khanzada Chunks | Saved Chunk views |
|---|---:|---:|---:|
| 22 October | 7 | 8 | 90,535 |
| 23 October | 6 | 7 | 151,425 |
| 26 October | 3 | 5 | 63,750 |
| 27 October | 4 | 5 | 74,717 |

24, 25 and 28 October remain blank for this show; no older full programme or
chunks are carried forward. Counts are saved observations, not seven-day growth.

Of the previously discussed four 27 October uploads, `fZrkx08-9Z8` and
`WSJM6r8XOfs` match the approved list and explicit 26 October header, so enter that
date. `WvNiubafoIg` and `qD_Bj8ah9bs` have no saved approved membership and remain
excluded; their titles alone do not override that scope.

## Implementation and regression checks

`research_geo_programs.py` holds the narrow source/format policy and date guard.
`program_playlist_research.py` keeps official ownership/completeness checks.
`geo_program_research.py --khanzada-long-form` adds sources only to a new marked
research run. `research_daily_report.py` exposes the format to existing reports
and their evidence reasons. No database migration or production classifier change.

Tests cover source tampering, owner verification, pre-existing exclusions,
date priority, missing dates, duration independence, playlist overlap, unchanged
model predictions and export-facing provenance. `qa-report-date-priority.mjs`
checks the running beta across all seven days, actual downloads and responsive
light/dark layouts. This remains a reporting convention, not measured real-data
classification accuracy.

Verified on the running beta with headless Chromium at 1440px, 375px and
844px landscape in both themes; screenshots were inspected, not manual browser
testing. No page overflow or runtime errors. Seven-day API checks found no video
counted on two episode dates and exactly 20 included YouTube formats. Daily XLSX
and seven-file ZIP downloads succeeded. Read-only XLSX checks verified all seven
days' values, reference widths/heights/merges and three native charts per file.

Regression: 860 backend/research tests, 326 frontend tests, typecheck, lint,
production build, strict mypy and Ruff passed. Canonical verification stops at
the existing 48 Python dependency advisories in 10 installed packages; no bypass
or dependency changes. Permanent SQLite and reference workbook SHA-256 hashes
remain unchanged. No files deleted, commits created or pushes performed.
