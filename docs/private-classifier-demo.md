# Private clip/full-program research demo

For the recorded Khabar Hai playlist/date observations, what each clue identifies,
and the next research step, see the [program evidence register](program-evidence-register.md).
It records hypotheses separately from implemented and validated behavior.
The [real-data training workflow](real-upload-training.md) is separate: a blind
300-upload packet is prepared, but fitting is blocked until independently reviewed
labels exist. It does not replace this demo's current synthetic-trained model.
The optional [playlist grouping experiment](playlist-grouping-research.md) now
adds cached GNN Khabar Hai show associations and separately labeled publication-
sequence episode proposals, without changing those clip/full model predictions.

The main demo is now inside the **existing AI beta website**, under Reports:
<http://127.0.0.3:4421/reports>. Double-click `Launch AI Website Beta.cmd`.
**Excel report demo** retains the original synthetic worksheet, time/show controls
and `.xlsx` download. **Real-data AI review** shows the separate saved classifier
results with the same sidebar/themes, scoped filters, groups and review CSV.
Switching tabs uses client-side navigation; the selected Excel date is retained.

Results are exposed only by the explicit beta factory, require authentication and
the designated beta organization, and never enter the synthetic report database
or totals. Pagination bounds upload pages and group previews instead of sending
all 2,500 records to every browser render. Normal production API routes do not
include these research endpoints. Missing or expired results fail closed.

The standalone workspace at <http://127.0.0.1:4441/> is still available as an
optional tool. `Launch Private AI Demo.cmd` generates the result files if needed;
the first run can take a minute. Subsequent launches reuse the latest generated
run. The beta tab reads these same files without needing the standalone server.
This is not the raw evidence-only screen on port 4431. No API key or external LLM
is needed for classifier inference.

## Boundaries

- Official app routes, approval gates, configuration and databases are unchanged.
- This tool reads the original intake JSON, never the live SQLite database.
- Original IDs, titles, durations, counts, publication and observation times are
  preserved. Missing fields are not manufactured. No synthetic title remapping.
- Local inference is BGE title embeddings + the frozen LightGBM/calibrator bundle
  from `data/ai-website-beta/ml/artifact`. Its checksum is checked. The synthetic
  validation threshold is unchanged. This is **not training on real data**.
- The actual channel identity is an unseen-channel input to this synthetic-trained
  model. Its ML inputs lack playlist evidence, current schedules and prior upload history,
  not guessed from historical Excel slots or one-off collection order.
- All three class probabilities, top-class score, decision and artifact identity
  are retained. For abstentions, the top-class score is not the probability of
  `unknown`. Scores are calibrated on synthetic data only; they are not validated
  real-world confidence or measured accuracy.
- The baseline never links clips merely because their upload times are close.
  Channel-scoped exact reference phrases propose program membership. Generic
  single-word names (e.g. `Khabar`) are insufficient. Unseen aliases are unresolved.
  Unique explicit year-bearing title dates propose episode dates. Publication
  dates are never silently used as broadcast dates. Ambiguous numeric dates,
  conflicting dates and future-date teasers remain unresolved.
- In the baseline, named uploads without dates are in **program inboxes**, not episode groups.
  Clips-only groups and multiple full candidates remain visible. Grouping is a
  conservative metadata rule, not a second trained model or confirmed relationship.
  The optional playlist experiment separately proposes undated clip episode links
  inside closed, bounded dated-anchor intervals; those are visibly tentative and
  are not independently checked labels or proven relationships.
- There are no transcripts, video downloads, footage analysis, external LLMs,
  production report totals, retraining, or automated ground-truth labels here.

The server binds only `127.0.0.1`, checks Host, serves six allowlisted files, has
no write endpoints, no directory listing, no CORS, a restrictive CSP, and no-store
responses. Generated results live under ignored `data/private-classifier-demo/`.
Private use does not by itself establish platform permission; this research tool
does not assert YouTube approval or change the official app's policy status.

## Review and accuracy

Use Channel / Program / Model prediction / title search and the Episode groups,
All uploads and Unassigned views. Open source links to inspect evidence.
Download the CSV: predictions are separate from **blank** confirmed class, program
and episode-date columns. Formula-like text is escaped. Fill confirmed columns
independently after checking the source; predictions must not label their own test
set. Accuracy deliberately remains **Not measured** until such labels exist.

The original October 28 intake remains a separate bounded sample (500 uploads per
channel). The current research run uses a new **22–28 October 2026 PKT** backfill:
**5,415 records** (GNN 522, Geo 1,418, ARY 1,559, Samaa 977, Dunya 939), collected
with **241 official API requests**. All five public uploads-playlist scans reached
the older-date boundary. No detail response was missing for a listed in-window
ID. Private/unlisted/unavailable uploads are not guaranteed to appear.

`tools/collect_research_week.py` uses the supplied scraper's official uploads
playlist method, with explicit PKT boundaries, a 400-request ceiling, no retries,
no search.list or yt-dlp fallback, <=500 rows per intake chunk and <=10,000 rows
per research run. These are safety bounds, not SQLite's database-size limits.
The original metadata-pilot SQLite cap is unchanged. One-off requests are counted
in the intake manifest, not written into the live app's quota ledger/database.

After collection, the frozen model predicted 5,232 clips, 168 full programs and
15 unknowns. This is inference, not retraining or an accuracy measurement.
Before playlist enrichment, exact-name matching recognizes 89 program candidates; only 10 also have
explicit episode dates. Most clips remain unassigned. Reference names/schedules
are historical, aliases/playlist evidence are not yet configured for this real
corpus, and the grouping rules have not been validated against independent labels.

### Daily real-data report previews

The [GNN playlist extension](playlist-grouping-research.md#extension-to-all-three-reference-gnn-shows)
now supplies show associations and separately labeled tentative episode links for
all three reference shows: Khabar Hai, LWDSM, News Edge. Public playlist IDs were
discovered and ownership checked via the official API. The saved all-show run is
`data/private-classifier-demo/run-20261029-news-edge-datefix-v2/`; page views use this local
cache, not fresh API requests. This does not retrain or correct the clip/full model.

Inside Real-data AI review, choose **Daily report & Excel**. Select one of the
seven dates and use 7PM/8PM/10PM to navigate the original reference blocks. Only
channel + configured program + an episode-date proposal may enter a daily preview.
The baseline uses explicit title dates; the optional playlist experiment separately
labels its tentative closed-interval sequence proposals. Unknown predictions, missing counts and duplicate full
candidates are excluded. Undated clips are not silently assigned to publication
day or attached to a nearby full upload. The counts in the view describe separate
publication and episode-date populations, including late-upload cases.

**Download daily Excel** produces the original `M - Th` sheet plus `Upload
evidence`. **Download all 7 daily files** bundles seven such workbooks in a ZIP.
This is seven daily reports, not a same-age/day-seven performance report or one
weekly aggregate. The original synthetic demo remains separate and unchanged.
Main-sheet dimensions, merged ranges, styles, chart references and drawing anchors
come from the supplied reference. New research evidence-sheet formatting is
separate. More than ten linked clips in a reference column causes a visible
export error instead of truncating the source rows.

The real preview labels its values **RESEARCH PREDICTIONS**. Current observed views
are not historical views at seven days old, confirmed episode totals, or measured
classification accuracy. Collecting older metadata cannot recreate observations
that were never saved. The previous synthetic path's two-day-end cutoff is also
not a seven-day maturity rule.

## Rebuild deliberately

Run from the repository root in PowerShell, choosing a **new** output directory:

```powershell
$env:PYTHONPATH = 'apps/api'
venv/retrieval/Scripts/python.exe -m tools.private_classifier_demo build --intake data/real-report-intake-week-20261022-28 --output data/private-classifier-demo/another-run
venv/retrieval/Scripts/python.exe -m tools.private_classifier_demo serve --output data/private-classifier-demo/another-run --port 4442
```

Model artifacts must already be cached. Existing output directories are never
overwritten. The launcher reuses an existing server on its port, so use a different
port or stop that specific research process before inspecting a rebuilt run.
Expired source data is rejected. Serving stops 30 days after the **earliest original
observation**, not generation/file-copy time. It does not automatically delete
source/backup files: keep local exports according to the applicable retention
requirements. Do not publish the generated data, model artifacts or private labels.

Tests: `PYTHONPATH=apps/api .venv/Scripts/python.exe -m pytest tools/test_private_classifier_demo.py`
and `node scripts/qa-private-classifier-demo.mjs` against the running local server.
