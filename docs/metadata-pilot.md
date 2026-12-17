# Real-metadata report pilot

The previous SQLite failure was a per-statement bound-parameter limit, not a
maximum database/video count. The retention fix uses 500 IDs per query. This
separate pilot also uses bounded writes, with an intentionally small **500 unique
videos per reference channel / 2,500 total** dataset cap. That cap is a product
choice for a first labeling/export batch, not a SQLite storage limit.

## Scope and current boundary

Reference: the supplied private `reference/SM Analytics.xlsx`, `M - Th`, headers
`B1:F1`, `B21:F21`, `B39:F39`, dated 20 June 2024. The existing report constants
are reused rather than a second conflicting program registry:

| Channel | 7PM reference | 8PM reference | 10PM reference |
| --- | --- | --- | --- |
| GNN | Khabar Hai | LWDSM | News Edge |
| Geo | Report Card | Capital Talk | Shahzaib Khanzada |
| ARY | The Reporters | Off the Record | Khabar |
| Samaa | Straight Talk | Nadeem Malik | Red Line |
| Dunya | Nuqta e Nazar | On the Front | Kamran Khan |

Names are candidate context only, not assigned labels. Current schedules, current
names/aliases and playlist roles have **not** been verified. Feature exports leave
`slot_minutes=null` and playlist evidence `missing` rather than claim the historical
schedule is current. Publication date is not assigned as broadcast/episode date.

No data is fetched automatically. The supplied ZIP contains a program, not an
exported dataset. Supply bounded, official YouTube Data API JSON exports with their
actual observation timestamps and confirmed channel IDs. The scraper's **API mode**
produces the supported shape; its `yt-dlp` fallback is not accepted as an alternative
to the API's restrictions. Declaring `youtube_api` records the operator's declaration,
not independent proof of provenance. Do not relabel scraped data as official API data.

This step prepares metadata and blank labeling files. It does **not** train,
predict, enable live classification, change Reports, or import records into the
synthetic beta. Existing policy/approval gates are untouched. GNN's permission is
not, by itself, proof of YouTube's approval of the intended use. Classification and
training on real records need a separately verified permitted basis.

Relevant official references, checked 29 October 2026:

- [YouTube Developer Policies, scraping and data handling](https://developers.google.com/youtube/terms/developer-policies)
- [Additional derived metrics policies and acceptance requirements](https://developers.google.com/youtube/terms/derived-metrics-policy)

## Import and export

From the repository root in PowerShell, using the existing API environment:

```powershell
$env:PYTHONPATH = 'apps/api'
.venv/Scripts/python.exe -m app.metadata_pilot --help

# Replace placeholders. Use the source's real collection time, not today's time
# merely because an old file was copied. Each input contains at most 500 items.
.venv/Scripts/python.exe -m app.metadata_pilot import 'path/to/gnn.json' `
  --channel GNN --channel-id 'UC_CONFIRMED_CHANNEL_ID' `
  --source youtube_api --observed-at 'ACTUAL_ISO_TIMESTAMP_WITH_TIMEZONE'

# Repeat for Geo, ARY, Samaa and Dunya using their own confirmed IDs and files.
# Use a NEW output directory for each export. Existing exports are never replaced.
.venv/Scripts/python.exe -m app.metadata_pilot export 'outputs/report-pilot-batch-01'
```

Default storage: `data/report-metadata-pilot/metadata-pilot.sqlite3`, plus a required
`METADATA_PILOT_ONLY` marker. There is no `DATABASE_URL` option. Existing unmarked
directories, application databases and database symlinks are rejected. No migration,
network, worker, live SQLite access, index update or model loading occurs.

Imports validate before writing. One transaction covers all batches; a bad row,
conflicting channel, cap violation or failed SQL batch cannot partly persist an
import. Identical repeated video IDs are deduplicated. Conflicting duplicates fail.
Re-importing the same observation is idempotent. Only a newer observed snapshot can
replace existing values; older/conflicting observations are refused. This pilot
keeps **one current observation per video**, not a fabricated view history. More
than 500 unique videos in a channel is an explicit error, never silent truncation.
It does not try to filter by program title during intake: that would hide difficult
negatives and bias a future classification benchmark.

Each export contains:

- `videos.csv`: Excel-readable raw metadata, source video URLs, nullable public
  counts and actual observation times. Formula-like text is escaped for Excel;
  original title text remains unchanged in SQLite and feature JSON.
- `metadata.json`: strict shared `Metadata` inputs with IDs outside the feature
  object. No labels, synthetic identifiers, scenario tags or reference answers.
  Missing publication times exclude only that row from this feature file, not
  from the raw CSV. Missing duration/counts remain missing; zero remains zero.
- `labels-to-review.csv`: video ID/URL with **blank** confirmed class, program,
  episode date, reviewer and notes. Use `clip`, `full_program` or `unknown` only
  after checking source evidence. This file is never read by the importer or
  inference code. Retain unknowns and difficult negatives, not just easy positives.
- `manifest.json`: counts, expiry, source declaration, historical reference
  context and explicit limitations. No model accuracy is asserted.

Source records must have an actual observation within the last 30 days. Expired
pilot rows are removed on import/export; a stale dataset cannot be re-exported.
This standalone CLI has no background retention job. Refresh or delete idle pilot
storage and **all copied CSV/JSON/annotation exports** by the manifest expiry.
Copying a file is not refreshing its data. Do not copy a database while an import
is active; use the CSV/JSON export as the portable handoff.

For training later: confirm the permitted basis, obtain independently reviewed
labels, verify current registry context, and group episodes/duplicates/dates plus
hold-out programs/channels before any training. Keep labels outside features and
freeze the test set. The existing synthetic-trained model's scores are not
real-world accuracy. A real-video classifier/demo is a subsequent integration,
not something this metadata-preparation command claims to have completed.
