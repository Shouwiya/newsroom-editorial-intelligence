# Geo show, clip/full and episode metadata conventions

Implemented on 7 November 2026 in the isolated AI beta. This is not a trained
real-data classifier, an accuracy claim or verified video-content matching.
The production collector, registry and policy gates are unchanged.

Update 8 November: the subsequent [Report Card-only playlist/sequence convention](geo-report-card-sequence.md)
supersedes this first pass's strict own-header gate for monthly Report Card Clips
members. Capital Talk/Khanzada rules are unchanged; sequence links are provisional
and never overwrite explicit dates.

## Observed patterns and safeguards

| Show | Show/date evidence in a video's own description | Supporting playlist families |
| --- | --- | --- |
| Report Card | `Report Card | 4th November 2026` | Full, general Clips, HD Clips, panelist-specific Report Card Clips |
| Capital Talk | `Hamid Mir – Capital Talk – Geo News | 5th November 2026` | Monthly Full Programs and Clips |
| Aaj Shahzeb Khanzada | `Aaj Shahzeb Khanzada Kay Saath - Geo News | 5th November 2026` | Monthly Full Program and **TV Clips** |

The user's November examples are parser test cases, not invented rows in the
real October intake. Each full/clip decision is separate from show/date extraction.
Guest/host-only analysis, a topic hashtag and a matching date do not independently
identify a TV programme. The saved intake also contains Khanzada **Vlog** titles
with copied TV-show headers: those are explicitly excluded, not silently treated
as TV clips. Reels/Shorts and All HD Long Form collections are separate formats.

Description parsing stops before channel boilerplate, generic programme summaries,
social links and the Timings footer. Those schedule lines are not treated as a
verified current broadcast schedule. Only a dated show heading supplies a
description episode date; historical/event dates in topics are ignored.

## Separate decisions

1. Determine the channel-scoped show from explicit title/description evidence.
   Reconcile this with official playlist memberships; conflicting shows require review.
2. Determine upload type independently. Consistent Full or Clips playlist
   designations plus the video's own show evidence supply a **labelled publisher
   rule**, not an ML probability. The frozen BGE + LightGBM prediction remains
   intact and visible. Missing playlists do not erase a valid description/show
   match; type remains an unverified ML prediction. Full/clip playlist conflicts,
   contradictory explicit type titles and non-TV formats do not get a publisher rule.
   Duration alone never forces a type. `Full statement` is not `Full programme`.
3. Choose the report episode date: valid show-linked title date first, otherwise
   a unique explicit show-description header date. Retain a conflicting description
   date when title priority applies. Invalid, ambiguous, future and multiple dates
   do not silently become today's date.
4. A supported **full upload only** may use the user's labelled PKT publication-date
   fallback when both show dates are absent. It appears as that convention in the
   research sheet, not a verified broadcast date. It never gives a date to clips.
   Undated clips remain unresolved; no Geo upload-order guess was introduced.
5. Group by channel + show + selected date. Clips-only groups remain valid.
   Multiple full candidates require review. Deduplicate overlapping general,
   HD and panelist playlists by video ID before summing actual saved observations.

Monthly discovery can inspect full and clip source candidates together using
the existing bounded `discover`/`collect_geo` workflow. It now tolerates explicit
Geo Full/Clips playlist spelling errors such as `Repor Card`, and the existing
month normalizer handles `Novermber`. Ambiguous show names and host-only vlog
collections are not fuzzy-mapped to a TV programme. Playlist month/position is
never an episode date. The existing **automatic daily source panel remains
full-programme discovery only**; this pass does not add an automatic clip crawler.

## Implementation and source isolation

- `app/services/research_geo_programs.py`: pure header/show/date evidence and
  publisher type convention; no model, network, ORM or evaluation-label reader.
- `tools/geo_program_research.py`: validates original official intake and exact
  complete cached memberships, then creates a NEW result run. Existing runs,
  source files, observation times and classification objects are preserved.
- `app/services/beta_classifier_review.py`: allowlists the bounded source prefix,
  version and membership IDs; recomputes the decision on read and rejects
  inconsistent stored dates/shows or cross-channel/source evidence. Only extracted
  header lines, not the whole prefix, are exposed by the review API.
- `research_report_policy.py` and `research_daily_report.py`: shared daily preview
  and Excel data path. Publisher-derived types have no fabricated model confidence.
  Playlist-only show proposals and explicit non-TV formats stay outside totals.
- Existing Reports evidence disclosures show the extracted header, playlist check,
  date conflict and original synthetic-calibrated ML score separately. Theme and
  layout components are reused, not redesigned.

Applied to 5,415 existing saved uploads from 22–28 October. Reused 18 complete Geo
playlist observations and the original descriptions; **zero new API requests**.
41 uploads receive explicit Geo description-header dates: Report Card 10, Capital
Talk 19 and Khanzada 12. Four use title dates and two supported full uploads use
the labelled publication fallback. These are coverage counts, not accuracy.
Other channels and all frozen classification objects have unchanged JSON values.
New run: `data/private-classifier-demo/run-20261107-geo-headers-v1/`.

Reproduce with a NEW output name, from the repository root with `PYTHONPATH=apps/api`:

```powershell
venv/retrieval/Scripts/python.exe -m tools.geo_program_research `
  --baseline data/private-classifier-demo/run-20261106-dunya-front-v1 `
  --intake data/real-report-intake-week-20261022-28 `
  --playlists data/program-playlist-evidence/geo-reference-oct-20261029 `
  --output data/private-classifier-demo/NEW-geo-headers-run
```

No transcription, embeddings, inference, external LLM, scraping or live database
mutation happens during this enrichment. Descriptions may be copied incorrectly;
audio/content verification and independently labelled real-data evaluation remain
separate future work. New metadata does not retroactively replace old saved views.

## Verification and remaining failures

- Full backend/research run: 750 passed. Latest focused tests after the final
  full-upload fallback convention and extra discovery case: 120 passed, including
  30 Geo tests. Existing other-channel, API scope and retention tests are retained.
- Focused frontend review tests: 19 passed. Full frontend: **314 passed, one failed**.
  The unchanged 100-clip worksheet fixture exceeds Vitest's 5-second timeout
  (about 6.5 seconds), both in the full run and alone. No timeout was raised and
  no failing test was disabled or weakened. This remains a separate performance/test issue.
- Frontend typecheck, lint and production build passed. Backend formatting/lint
  passed; mypy passed for 113 source files using the existing retrieval environment.
  The minimal `.venv` cannot run that mypy check successfully because NumPy is absent;
  no environment packages were changed by this task.
- Headless Chromium checked the running beta at 1440/768/360/844-landscape in both
  themes, expanded source evidence, no horizontal overflow or runtime errors, all
  seven daily API totals and a real Excel download. Screenshots are local under
  `artifacts/ui-review/geo-descriptions-*.png`. The exported 27 October workbook is
  `outputs/geo-descriptions-20261107/report-2026-10-27.xlsx`. This was automated
  browser QA plus visual inspection of screenshot artifacts, not interactive manual browsing.
- The canonical verifier stops at **48 Python dependency vulnerability findings
  across 10 packages**. It was not bypassed; dependency remediation is not bundled
  into this Geo change. The npm high-severity gates passed with moderate findings.
- Original workbook and permanent SQLite SHA-256 values match their pre-task
  values. Other channels, raw intake, old runs and frozen predictions are preserved.
  No files deleted, no commits, no pushes.
