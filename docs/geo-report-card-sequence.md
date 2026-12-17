# Geo Report Card: monthly playlists and provisional upload sequence

User-approved convention added on 8 November 2026 (PKT), isolated beta only.
It supersedes the requirement for an explicit show/date description on every
Report Card clip. The initial scope below was Report Card only; the subsequent
all-Geo extension is documented in [geo-all-shows-sequence.md](geo-all-shows-sequence.md).

## Rules

1. Discover official Geo-owned lists for the selected month, combining general,
   HD and panelist-specific Report Card Clips. Traverse completely, verify owner
   and deduplicate video IDs. Panelists are not separate programmes. Existing
   bounded typo matching handles `Repor Card`; playlist month is not episode date.
2. Actual membership in a **Clips** list for the video's publication month may
   identify a Report Card clip without a show header. This is a publisher convention,
   not an ML probability or content proof. Mixed lists without a Clip designation
   supply context only. Vlogs, Shorts/reels and conflicting shows/types stay excluded.
3. Valid show-linked title and description dates take priority. Never move a dated
   clip to a newer full programme merely because it was uploaded nearby.
4. Otherwise sort loaded, independently show-identified full candidates by actual
   publication time, never playlist position. A clip strictly between a unique
   previous and next full, in an interval no wider than 36h, receives the previous
   full's report date as `geo_upload_sequence`. That full's date follows title >
   description > labelled PKT publication fallback.
5. Missing/open boundaries, duplicate full dates, non-increasing dates, simultaneous
   uploads, wider gaps and intervening conflicting full candidates stay unresolved.
   Only full uploads in the loaded observation window are anchors; clips after the
   last known full remain pending until the next full is available.

A late clip can still appear between the wrong full programmes. Links are explicitly
**provisional**, not 100% accurate or content-verified. No audio, transcripts,
embeddings, LLM calls, training labels or model retraining were introduced.

## Actual check and output

The official API scan traversed **2,893 Geo playlists** and completely collected
**13 October Report Card lists**, using **99 requests** of a 150-request cap.
No automatic retries or `search.list`. Collection:
`data/program-playlist-evidence/geo-report-card-oct-20261108/`.

The new run retains the same **5,415 original video observations**:
`data/private-classifier-demo/run-20261108-geo-report-card-sequence-v1/`.
It adds **13 provisional links** in the week. On **27 October**, one full and six
clip candidates are included: saved clip views **13,808**, full views **10,105**,
total **23,913**. These are old saved observations, not November live views or
numbers copied from user screenshots. The six clip IDs are:

`GBwIMVB90hM`, `ND__N9MCHx8`, `qfYEhvH9v-Y`, `MP7JFKinnIw`, `hKKRxR8MsNw`, `U8LprTOFJfY`.

They follow full `T5UWvXoPT8w`. The UI exposes both previous/next full links, the
provisional warning and unchanged model scores in the existing evidence disclosures.
Daily preview and real Excel export share the same rows. The synthetic Excel demo
and the production YouTube path remain separate.

New playlist observations are dated 8 November, not backdated. Original video
titles, times, view observations and classification objects are unchanged. Other
channels are unchanged. Membership collection does not refresh the retention clock
on old statistics; source observations retain their actual timestamps.

## Code and reproduction

- `research_geo_programs.py`: opt-in metadata convention and `link_report_card`,
  reusing existing bounded `sequence_window`.
- `program_playlist_research.py::collect_geo`: optional configured-program filter;
  a Report Card audit does not traverse unrelated programme memberships.
- `geo_program_research.py`: optionally replace only Report Card factual sources,
  rebuild from the original baseline, validate, atomically publish a NEW run.
- `beta_classifier_review.py`: allowlisted opt-in/method; recompute decisions on
  read and reject tampered dates, boundary IDs and cross-show/channel scope.
- `research_daily_report.py`: labelled publisher types and provisional links,
  deduplicated totals, no fabricated model confidence.

From the repository root, with `PYTHONPATH=apps/api`, choose a NEW output name:

```powershell
venv/retrieval/Scripts/python.exe -m tools.geo_program_research `
  --baseline data/private-classifier-demo/run-20261106-dunya-front-v1 `
  --intake data/real-report-intake-week-20261022-28 `
  --playlists data/program-playlist-evidence/geo-reference-oct-20261029 `
  --report-card-playlists data/program-playlist-evidence/geo-report-card-oct-20261108 `
  --report-card-sequence `
  --output data/private-classifier-demo/NEW-report-card-sequence-run
```

This is a bounded research collection, not a per-page or automatic clip crawler.
Loading/filtering the website makes no additional YouTube requests. The existing
automatic full-programme-source scheduler remains full-only.

## Verification

- Full backend/research suite: **767 passed**. The first run exposed nine Dunya
  positive-fixture failures after PKT midnight: headers formatted UTC dates while
  anchors used PKT dates. Pinning those relative fixtures to midday UTC restored
  consistent test inputs; production Dunya matching was not modified. All existing
  conflict tests remain enabled, and the full rerun passed.
- Focused backend integration: 163 passed; Report Card-specific tests: 16 passed.
  Cases include missing/duplicate/conflicting boundaries, explicit dates, late clips,
  wrong months/formats/shows, source-budget preflight, tampered dates and anchor IDs.
- Focused frontend: 29 passed. Typecheck, lint, production build and strict mypy
  passed. The previous full-frontend 100-clip fixture timeout remains documented
  separately; no timeout was increased and no test was disabled by this change.
- Headless Chromium verified 1440/768/360/844-landscape in both themes, no page
  overflow/runtime errors, all seven daily totals, source boundary links and the
  real daily Excel download. PNG artifacts are under
  `artifacts/ui-review/report-card-sequence-*.png` (local, ignored).
- Read-only native XLSX inspection confirmed six links at `M - Th!C2:C7`, one full
  link at `C12`, and cached `C13=23913` from
  `IF(COUNT(C2:C12)=0,"",SUM(C2:C12))`. No spreadsheet was rewritten during that check.
- The canonical verifier still stops at 48 dependency vulnerability findings in
  10 installed Python packages. It was not bypassed or bundled with dependency changes.
- Original workbook/permanent SQLite hashes are unchanged. No files deleted,
  no commits and no pushes.
