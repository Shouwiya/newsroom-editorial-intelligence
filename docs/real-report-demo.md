# Real report metadata demo

This mode uses real API metadata, **not** a renamed synthetic corpus. Double-click
`Launch Real Report Demo.cmd`, then open `http://127.0.0.4:4431/reports`.
Local pilot login: `admin@demo.gnn.local` / `DemoPassword!123`.
Do not expose this local credential or the development servers publicly.

The website reuses the existing application, authentication, tenant scoping,
Video Explorer, Today, Program Registry and themes. Storage is exclusively
`data/real-report-demo/real.sqlite3`, guarded by `REAL_METADATA_ONLY`.
The original synthetic AI demo and live SQLite are not deleted or overwritten.
The new host has independent cookies and `.next-real-metadata` build output.

## Collection completed 29 October 2026 (PKT)

The supplied `yt-scraper-updated.zip` Python script's **official API function**
collected the newest 500 uploads each for GNN, Geo, ARY, SAMAA and Dunya.
Total: 2,500 returned video resources, 105 API requests. No yt-dlp fallback,
footage download, transcript retrieval, LLM call or model training was performed.
Raw intake, channel metadata, a source-code SHA-256 and actual per-batch statistic
observation times are saved locally under `data/real-report-intake-*`.
The source remains caller-provided code, not a bundled production dependency.
The collection's request tally is in its manifest, not the live app's quota ledger.
Do not run this one-off collection concurrently with production quota-intensive jobs.

The API snapshots retain real counts, including genuine zeros and missing counts.
Each upload has one actual observed statistics snapshot. The app does not invent
view history, movement, broadcast dates, program membership or clip/full labels.
The supplied script omits video thumbnails and live-event lifecycle fields;
those are not reconstructed as if returned by this intake.

## Reports and export

The pilot Reports view reads the SAME persisted Video/Channel/Snapshot records
as Video Explorer. It defaults to all collected publication dates, with channel
and PKT publication-date filters, bounded 50-item pages, direct source links,
observation timestamps and a scoped CSV download of every matching row.
Publication-day filtering is explicitly not broadcast-episode assignment.

The CSV opens in Excel and includes blank confirmed-class, confirmed-program and
confirmed-episode-date columns. The reference-styled full/clip workbook is NOT
populated with guessed classifications. Original synthetic workbook reports remain
available only in their separate synthetic demo. This is a raw evidence/report
integration, not a completed real-data automatic classification demo.

`/api/metadata-demo/report` and `/api/metadata-demo/report.csv` exist only in
`create_real_app`. Login and the pilot organization's session are required.
Cross-tenant channel IDs return 404. The normal production app does not expose
these routes. No model is loaded, no ground-truth labels are imported, and the
existing real-YouTube derivation approval gates remain disabled and unchanged.

## Episode grouping design (not implemented by this intake)

The identity should be **channel + program + broadcast episode date**. The group
contains zero or one confirmed canonical full upload and any number of linked
clips. A full upload is optional; clips-only episodes must remain representable.

Program aliases and an approved official playlist can help identify the program.
An explicit episode date corroborated by available metadata and a confirmed
schedule can support the episode association. Duration, publication proximity,
title embeddings and historical patterns are supporting evidence, not proof.
Clip/full type prediction is separate from program and episode identification.

Do not partition the timeline at each long upload. Delayed/yesterday's clips,
midnight uploads, repeat shows, unrelated interviews, missing full uploads and
duplicates break that rule. A clip near the next show can still belong to the
previous episode. Conflicts stay unassigned; duplicate full candidates do not
automatically resolve to the longest or most-viewed upload.

Before training: establish the permitted real-data use, independently label a
representative subset, confirm current program names/aliases/schedules, and keep
labels outside model features. Hold out entire episodes, duplicate families,
dates and some programs/channels. Evaluate wrong-episode assignments and false
full-program predictions separately. Do not report synthetic confidence as
real-world accuracy or let model predictions become their own training labels.

## Operations

The launcher reuses existing data. It does not recollect or modify source dates.
Stop with:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/real-report-demo.ps1 -Action Stop
```

Preparing a NEW isolated database from a completed official intake:

```powershell
$env:PYTHONPATH = 'apps/api'
.venv/Scripts/python.exe -m app.real_metadata_demo --prepare data/real-report-demo --intake data/real-report-intake-REPLACE_WITH_ACTUAL_FOLDER
```

Existing targets are refused. No source/synthetic database is reset or deleted.
The runtime has no collector worker and is not a production deployment. Real data
must be refreshed or deleted within the existing 30-day retention window, including
all copied intake/CSV files. The report hides expired rows; that is not a substitute
for running the application's retention/deletion workflow against this isolated DB
and removing expired exports. Do not leave an idle local demo stored indefinitely.

Automated Chromium/browser review: `node scripts/qa-real-metadata-demo.mjs`.
It verifies actual persisted counts, filters, CSV, both themes, responsive layouts
and no browser runtime errors. Images are ignored under `artifacts/ui-review/`.

Verification for this implementation: 388 backend tests, 265 frontend tests,
Ruff/format checks, backend mypy, frontend lint/typecheck and the production build
passed. Automated Chromium checked 1440/768/360 in both themes, filters, source
links and CSV download; screenshots were inspected. Dependency deprecation warnings
were non-fatal. No real-data classification accuracy is claimed.
