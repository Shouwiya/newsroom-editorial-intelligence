# Geo full-programme playlist discovery

## 8 November extension: monthly formats

The automatic beta source checker now covers **full programmes and clips for all
three configured Geo shows**, plus the owner-approved **Khanzada YouTube vlog /
long-form family**. It no longer needs hardcoded October/November long-form IDs.
For example, an official `Shahzeb Khanzada All HD Long Form Videos (December 2026)`
or `Shahzaib Khanzada Vlogs (Dec 2026)` can be discovered in December. Collections
without a unique month/year, unrelated hosts/shows, Shorts/Reels, and mixed Full /
Clips / Vlogs labels are not automatically promoted. Sample mismatches remain
`needs_review`; no playlist is proof of video type or episode membership.

The worker searches current/previous PKT months on its next daily scan, including
December/January year rollover. The original daily reservation, cross-process
lock, 150-request cap, no-page-scan rule and 30-day expiry remain. It verifies the
official inventory each time, reuses unchanged supporting membership/sample
evidence for at most seven days without refreshing observation timestamps, and
rechecks changed sources. New current-month long-form sources are prioritized;
sources beyond the budget remain explicitly unchecked/review-required.

An already-spent day's quota is **not** reset by deploying this change. Existing
full-only cached scans are labelled as such until the next scheduled attempt.
The endpoint keeps backwards-compatible cached full sources and adds format
labels plus `last_completed_scope`, `missing_by_kind`, and
`report_ingestion_automatic=false` so discovery cannot be mistaken for ingestion.

**This is source discovery, not automatic collection of December videos.** The
October research snapshot, model predictions and daily workbook stay unchanged.
The existing official playlist-collection/enrichment path now recognizes future
monthly long-form family names; it still needs a real source intake and produces
a new isolated run. No production collector or database changes are made.

The date funnel remains video-specific: explicit show-linked title date, then
dated show description. Only supported full programmes can use the labelled PKT
upload-day fallback; normal undated TV clips can use the existing guarded closed
publication interval. YouTube vlog/long-form uploads never use that TV interval.
Playlist month never becomes a programme date. Tests cover a new December ID with
an explicit November show date to enforce this distinction.

The original full-only implementation and its first real scan are recorded below
for historical context; their exclusions do not describe the new discovery scope.

Extension verification: 883 backend/research tests and 328 frontend tests pass;
Ruff, strict mypy, typecheck, lint and production build pass. Future-month tests
exercise a new December playlist ID, PKT month/year rollover, source-format
conflicts, official ownership, quota exhaustion, seven-day cache rechecks,
missing sources and legacy same-day quota preservation. Headless Chromium
checked the actual running beta at 1440/768/360/844-landscape in both themes,
including keyboard disclosure operation and daily-report rendering. Screenshots
were inspected; no manual interactive-browser claim is made. No page overflow or
runtime errors were found. Cached reads and the restart retained today's 77
requests; the UI explicitly identifies that last completed scan as full-only.

The saved 5,415-upload dataset still has 20 included YouTube-format uploads in its
collected week, with no cross-date duplicates. Permanent SQLite and reference
workbook SHA-256 hashes are unchanged. Canonical verification still stops at the
existing 48 Python dependency advisories in 10 installed packages; no bypass.
Generated screenshots/test reports are local. No deletes, commits or pushes.

Implemented for the isolated AI beta on 7 November 2026. This pass discovers
full-programme playlist sources for the existing Geo reference shows: Report Card,
Capital Talk and Aaj Shahzeb Khanzada (worksheet canonical name Shahzaib Khanzada).
It does not implement clip classification/grouping or change frozen ML predictions.

## Behaviour

- Reuses the existing official-channel, fully paginated `discover` workflow with
  an opt-in full-programmes-only mode. Existing clip/GNN/Dunya modes are unchanged.
- Selects the current and previous PKT calendar months, including year rollover.
  Normalizes punctuation/case and known month misspellings such as Novermber.
  Bounded fuzzy show-name matching proposes candidates such as Repor Card.
  String similarity is not a classifier confidence or evidence of programme type.
- Requires an explicit Full token and excludes Clips, Chunks, Shorts, Reels,
  Vlogs, Teasers and Highlights collections. Ambiguous multi-show names and dates
  are not automatically selected. Multiple full playlists per month are retained.
- Traverses membership completely within budget, deduplicates member IDs, checks
  channel ownership and rechecks playlist identity/count. Repeated tokens,
  ownership changes and incomplete/count-changing scans fail closed.
- Inspects at most five deterministic, unique video samples per candidate using
  each video's own title/description and owner. Publisher boilerplate is ignored.
  A missing sample or conflicting show keeps the source for review. Durations
  are exposed, never used as an automatic 25-minute classification threshold.
- Supporting means sampled video metadata supports show identity. It does not
  prove every member is a full episode, establish a broadcast date or supply labels.

## Schedule and safety

The beta launcher enables `NEI_PROGRAMME_PLAYLIST_REFRESH=true`. A backend lifecycle
worker checks whether a PKT-day attempt is due, on startup and hourly thereafter.
One attempt per day is durably reserved before network access. OS file locking
prevents simultaneous workers, and restart/failure does not reset the daily guard.
No page request triggers discovery. The scheduler only runs while this backend
is running. The first restart after downtime catches up, without replaying missed days.

Each attempt has a maximum 150 official API requests, counting failures. It uses
the existing configured server-side YouTube key, never exposes it, never uses
search.list, and performs no automatic network retries. This is a bounded research
budget, not a guarantee about other consumers of the project's shared quota.

State is atomically stored under `data/ai-website-beta/programme-playlists/`.
Failed scans retain prior evidence without refreshing observation times or publishing
partial scans. Removed sources are marked not seen. Evidence expires after 30 days;
expired or corrupt data is not presented as active. No application DB/migration,
production registry, collector, classification model or Excel template is modified.

Authenticated read-only status: `GET /api/ai-beta/programme-playlists`, restricted
to the beta organisation; unrelated tenant sessions receive 404. Production does
not mount this route or scheduler. Status is visible in the collapsible Geo
full-programme source panel in Real-data AI review and daily report views.

## Actual first check

Official API scan: 2,890 Geo playlists, 77 requests, seven candidate full-programme
lists across October and November. No November source is missing for the three shows.

| Show | Month | Playlist | Result |
| --- | --- | --- | --- |
| Report Card | November | PLE4hrKL7hXZA | Supporting, 5 members / 5 samples |
| Capital Talk | November | PLdAmb6nCOf4o | Supporting, 4 members / 4 samples |
| Shahzeb Khanzada | November | PLYi3GNlRHdPo | Supporting, 6 members / 5 samples |
| Report Card | October | PLYZ_gspIxVsk | Needs review, incomplete/conflicting member-owner evidence |
| Capital Talk | October | PLPSrtb1lVaKM | Supporting, 16 members / 5 samples |
| Capital Talk | October | PLE53e7pWkAsQ | Needs review, inconsistent sampled show evidence |
| Shahzeb Khanzada | October | PLZZGO4ja67zw | Needs review, incomplete/conflicting member-owner evidence |

These are observations on 7 November, not backdated playlist membership. They
do not overwrite the old 22–28 October video intake, saved view counts or episode links.

## Agreed Report Card date policy (now implemented separately)

For future full-programme report-date handling, the user chose: explicit title
date first; otherwise the show-specific description date; otherwise PKT publication
date as a labelled fallback. Preserve conflicting evidence and the original timestamps.
That convention is not proof of a broadcast date, nor a full-versus-clip decision.
This monthly discovery pass does not silently apply it to clips or other shows.
The subsequent [Geo description-evidence pass](geo-description-evidence.md) applies
the separately observed show-header conventions to Report Card, Capital Talk and
Khanzada clips/full uploads. The automatic source panel above remains full-only.

## Verification

- Full backend/research suite: 722 passed. After the final missing-key/lifecycle
  cases and cache normalization, the focused programme-source suite: 28 passed.
- Full frontend suite: 313 passed; typecheck, lint and production build passed.
  Backend Ruff and mypy passed.
- Headless Chromium checked the running beta at 1440, 768, 360 and 844 landscape
  in both themes, native disclosure keyboard operation, no page overflow/runtime
  errors, and the existing daily worksheet. Screenshots are local under
  `artifacts/ui-review/programme-sources-*.png`; they are not committed.
- Repeated page reads and a backend restart retained the same 77 requests and
  daily attempt timestamp: UI use does not spend more YouTube quota.
- The canonical verifier stopped at dependency security advisories. This was not
  bypassed; dependency remediation is separate from programme-source discovery.
- Permanent SQLite and reference workbook SHA-256 hashes are unchanged. No
  production data, classifier predictions, model artifacts or clip groups were
  changed. No commit or push was performed.
