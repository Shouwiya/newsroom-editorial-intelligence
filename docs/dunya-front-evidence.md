# Dunya / On the Front: source and grouping experiment

6 November 2026, PKT. Isolated AI beta only. No production collector/classifier
changes, model training, media downloads, transcripts or audio fingerprints.
This is metadata-assisted reporting, not measured real-data classification accuracy.

## User-supplied sources, checked through the official API

| Publisher designation | Verified playlist title | ID | Complete entries |
| --- | --- | --- | ---: |
| Clips/chunks | On The Front / Chunks | `PLaH3tDQQle4son29_5q4JN5M8niCDct_t` | 3,577 |
| Full programmes | On The Front With Kamran Shahid | `PLaH3tDQQle4tvfUAWO-JmauO_98HatgaF` | 1,229 |

[Clip source](https://www.youtube.com/playlist?list=PLaH3tDQQle4son29_5q4JN5M8niCDct_t)
and [full source](https://www.youtube.com/playlist?list=PLaH3tDQQle4tvfUAWO-JmauO_98HatgaF).
Both are owned by Dunya `UCnMBV5Iw4WqKILKue1nP6Hg`. Ownership, member IDs,
publication times and complete count reconciliation were checked. These checks
do not independently establish the content/type of every playlist member.

The two scans used 101 API attempts: 72 + 25 pages and four identity/count checks.
Their collection selection inspection used one more request, and the preliminary
two-playlist inspection used one: **103 official API attempts this turn**.
No `search.list`, new video-statistics batches, media or LLM calls. Page refreshes
and rebuilding the saved report use the cache, not more YouTube calls.

Cache: `data/program-playlist-evidence/dunya-front-20261106/`.
Result: `data/private-classifier-demo/run-20261106-dunya-front-v1/`.
Original observations remain the 5,415-upload **22–28 October** intake; saved views
were observed on 29 October. Current playlist membership does not manufacture
new video observations or historical seven-day view counts. Original retention
times are preserved. Adjacent 21/29 October full-upload timestamps are boundary
metadata only, not extra videos with invented statistics.

## Actual patterns inspected

- The retained descriptions use `#OnTheFront` before `About Channel` even when
  the topic headline does not name the show. A host name alone is not show proof.
- The generic Dunya footer names On the Front on unrelated videos. Including
  footer text makes 935 of the 939 Dunya observations mention the show phrase.
  It must not identify the show. Only the show-specific prefix is used.
- Four saved full-list uploads run 2,266–3,001 seconds. The 41 saved clip-list
  uploads run 195–665 seconds. These observed ranges are not universal cutoffs.
- The original model predicts one of those full-list uploads as `clip`:
  `EK79GWPU-90`, 37m46s. Its publisher report designation is shown separately;
  the original prediction/probability is never overwritten or called ground truth.
- `11937IR8mdY` and `mixi5nzFFlw` have the same headline but different upload
  timestamps and dated description headings. Headline equality does not establish
  a duplicate or the episode; boundaries use source IDs and timestamps.
- On the Front's synopsis often starts `In this episode, ...`, without naming
  the show. That generic phrase can corroborate an already identified show, but
  cannot identify it. Matching retains the earlier substantive-length/uniqueness
  safeguards and is metadata fingerprinting, not audio/content verification.

## Implemented priority and separate decisions

1. **Show identity:** verified programme-list membership, channel-scoped show
   names, or a specific description hashtag/introduction above the footer can
   propose On the Front. Missing playlist membership is not an exclusion.
2. **Upload type:** exact user-designated full/Chunks list membership supplies a
   visibly labelled publisher report convention, with no fabricated ML confidence.
   The frozen BGE + LightGBM prediction is kept separately. Conflicting full/clip
   memberships or show evidence require review rather than a forced report type.
   An unlisted video retains the existing ML decision; neither presence nor
   absence of a show phrase automatically makes it a full programme or a clip.
3. **Duration:** the user clarified that about **25 minutes or more + a show
   title suggests a possible full programme**, never an automatic decision.
   Shorter duration does not prove clip; longer duration does not prove full.
   Display-only checks are recomputed from validated metadata, not trusted cached
   labels, and cannot mutate model probabilities or create a publisher rule.
4. **Dates:** explicit show-heading dates in full descriptions remain separate
   from actual PKT publication/report dates. Conflicting dates remain unresolved.
5. **Episode proposal:** use the same show-first priority requested for Nuqta:
   sort known full uploads chronologically; a show-identified clip strictly between
   a full and the next full can propose the earlier full's PKT upload day.
   Require unique closed boundaries within 36h. The bound is a declared safeguard,
   not a learned confidence. Playlist order/addition date are never upload order.
6. **Secondary check/fallback:** compare the exact normalized substantive synopsis
   against loaded full sources. Missing/different text does not block a valid
   interval. A unique positive match to another full or conflicting explicit date
   prevents a forced link. Preserve exact-synopsis fallback within -6/+36h when no
   safe interval exists. Reused summaries are not unique corroboration.
7. **Keep exceptions:** Shorts remain outside normal programme totals. Missing,
   duplicate, contradictory or wide boundaries do not become confirmed episodes.
   No inferred link becomes an independent training/evaluation label.

Nuqta's earlier show markers, intervals, synopsis checks and original results are
retained. This explicit On the Front configuration does not enable the convention
for Kamran Khan or other channels. Kamran Khan has since been marked **Ended**
by the user (no end date supplied) and is not a pending audit target; historical
records/reference names are retained. Audio verification remains a separate planned
phase requiring an appropriate audio source and independent validation.

## Results, not accuracy

55 saved uploads have On the Front show evidence: four full-list candidates,
41 normal clip-list candidates and ten excluded Shorts. There are **33 interval
proposals**, 25 additionally supported by the shared synopsis, and **eight
synopsis fallback proposals**. No positive cross-evidence conflicts were found in
this particular saved sample. Eight interval-linked clips point to 21 October,
outside the reporting week; they are not silently reassigned to fill 22 October.

| Date | Publication view: full / clips | Episode proposal view: full / clips | Excluded Shorts published |
| --- | --- | --- | ---: |
| 22 Oct | 1 / 11 | 1 / 8 | 0 |
| 23 Oct | 0 / 5 | 0 / 0 | 4 |
| 24 Oct | 0 / 0 | 0 / 0 | 0 |
| 25 Oct | 0 / 0 | 0 / 0 | 0 |
| 26 Oct | 1 / 4 | 1 / 11 | 0 |
| 27 Oct | 1 / 10 | 1 / 11 | 3 |
| 28 Oct | 1 / 11 | 1 / 3 | 3 |

In this saved week the normal candidates already occur in the supplied lists.
Out-of-list discovery is covered by fake unit fixtures, **not claimed as measured
real-world recall**. All 41 normal clips receiving a proposal is coverage, not
proof the dates are correct. Upload order, titles, hashtags and descriptions can
share the same editorial mistake; they are not independent probability votes.
Late clips, pre-full clips, missing full uploads, reuploads and reused content still
need independently checked labels and, later, validated audio matching.

## Existing Excel capacity boundary

Update after this investigation: expandable rows now resolve this limitation in
the browser, daily XLSX and weekly ZIP. See `report-row-overflow.md`. The following
describes the original guard at the time of the investigation, not the current exporter.

The exact reference has ten chunk cells per programme. This data exceeds it on
22/28 October in publication mode and 26/27 October in episode mode. The UI keeps
all candidates in the overflow evidence view. Existing XLSX/weekly exports reject
overflow with HTTP 422 instead of silently truncating to ten. The original
reference workbook/dimensions have not been changed and no new XLSX artifacts
were authored in this pass. A decision on reference-preserving overflow export
is still needed; this is not a claim that all seven Excel downloads now succeed.

## Implementation and verification

- `research_dunya_programs.py`: explicit per-show source/marker configuration and
  non-decisional duration/title checks. Original production registries untouched.
- `tools/dunya_nuqta_research.py`: shared audited-show enrichment, default Nuqta
  behaviour retained. Generic description paragraphs cannot identify the show.
- `tools/program_playlist_research.py`: bounded audited-source collection and
  reuse; exact Chunks/full roles, cross-show/type conflicts, shared enrichment.
- `beta_classifier_review.py`: typed, source-scoped interval validation and
  recomputed display checks; tenant/auth/expiry guards retained.
- `research_report_policy.py`, `research_daily_report.py`: separate publisher/ML
  types and provisional grouping into the existing 8PM Dunya report column.
- Existing review/report components plus `research-type-checks.tsx`: readable
  provenance and collapsed supporting checks, no layout/CSS/theme redesign.
- Backend/research full suite: **686 passed**. Focused enrichment/API/report
  regression: **149 passed**. Full frontend: **296 passed**. Typecheck, lint,
  isolated production build, Ruff and mypy (109 files) passed.
- `node scripts/qa-dunya-front.mjs` passed using headless Chromium, not manual
  interactive browsing: 1440/768/360/844 in dark/light for the source and 8PM
  report evidence views, full-list/model disagreement, source links, original
  Nuqta results and the explicit HTTP 422 overflow rejection. No page-level
  horizontal overflow or runtime errors. Representative screenshots were visually
  inspected; saved under `artifacts/ui-review/dunya-front-*.png` (ignored by Git).
- Canonical verifier stops at **48 existing Python vulnerability findings in ten
  packages**. npm audits reported 8/14 moderate findings. No dependency changes,
  ignored advisories or bypasses.
- Permanent SQLite/reference workbook lengths and timestamps unchanged. Original
  ML predictions, views, titles and observation times unchanged. Other four
  channels and Nuqta rows retained. No deletions, commits or pushes.

Open <http://127.0.0.3:4421/reports?demo=classifier&view=uploads&channel=Dunya&program=On%20the%20Front>
for evidence. On the daily report choose **8PM** for the On the Front column.
