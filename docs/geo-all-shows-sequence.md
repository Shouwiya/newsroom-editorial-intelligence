# All Geo reference shows: isolated beta extension

Later scoped addition: [Khanzada YouTube formats in Chunks](geo-khanzada-long-form.md)
records the owner's approval of the supplied long-form collections. The older
run and vlog exclusions described below remain historical; the new run includes
eligible YouTube formats with separate labels, not confirmed TV-excerpt claims.

8 November 2026 PKT. Extends the previously user-approved Report Card convention
to **Capital Talk** and **Aaj Shahzeb Khanzada Kay Saath** (worksheet key:
`Shahzaib Khanzada`). This covers all three Geo shows in the reference report,
not every programme on the Geo channel. Production classification/policy gates,
the synthetic demonstration, other channels and permanent SQLite are unchanged.

## Shared rule, separate show scope

- Valid show-linked title date first, then a dated show description header.
  Explicit dates are never overwritten by publication sequence.
- Complete official monthly Clips membership can identify a clip's show even
  without a show header. The month must match its PKT publication month.
- Khanzada's **TV Clips** list is distinct from vlogs, reels/Shorts and All HD
  Long Form collections. Host name alone is not the programme.
- Supported full uploads still require independent own-video show evidence.
  An undated supported full may use the explicitly labelled PKT upload-date
  fallback; this is not a verified broadcast date. Duration never forces type.
- Otherwise link a clip only strictly between a unique previous and next full
  **of that same show**, at most 36h apart, using actual publication timestamps.
  Assign the previous full's selected report date, not playlist month or position.
- Open, duplicate, backwards, simultaneous, conflicting or too-wide boundaries
  stay pending. A conflicted intervening full blocks bridging. Different shows
  never supply each other's anchors, even with identical upload times/dates.
- Full-to-next-full sequence fallback additionally requires consecutive programme
  dates. Two uploads only 24h apart can still span a missing episode when the
  channel is catching up; that gap must not attach undated clips to the older full.
- Links remain provisional: late clips can look normal and still be wrong.
  No audio/content analysis, new model training or accuracy claim.

## Source collection and actual results

Reused the 8 November channel inventory and the already collected 13 Report Card
sources. Refreshed **only five** changed Capital Talk/Khanzada October lists:
**17 official API requests**, cap25, no channel-wide rescan, search, retries or
media download. The collector rechecked each list's official owner, show identity
and count before/after complete pagination. Sources:

- `data/program-playlist-evidence/geo-report-card-oct-20261108/` (13 lists)
- `data/program-playlist-evidence/geo-other-oct-20261108/` (5 lists)

The new run is
`data/private-classifier-demo/run-20261108-geo-all-sequences-v1/`.
It preserves all **5,415** original video records' classifications, titles,
publication times and saved statistics. Membership refresh does not refresh the
retention clock on video statistics. Every non-Geo row is identical to the prior
run. No raw intake, prior run or evaluation labels were modified.

| Show | Loaded show-associated uploads | Description dates | Sequence links | Supported clips still undated |
|---|---:|---:|---:|---:|
| Report Card | 41 | 10 | 13 | 13 |
| Capital Talk | 21 | 19 | 0 | 0 |
| Shahzaib Khanzada | 55 | 12 | 0 | 0 |

These columns are not disjoint categories. Show association alone does not make
an upload eligible: Khanzada includes 42 excluded non-TV formats and 44 rows
without saved programme-playlist membership. Zero pending **supported clips**
does not mean all show-associated uploads are verified or classified.

Capital Talk and Khanzada needed no extra sequence guesses in this week because
their supported clips already had explicit headers. Do not invent additional
links merely to make the extension appear productive.

On the 27 October episode report the actual included candidates are:

| Show | Full uploads | Clip candidates |
|---|---:|---:|
| Report Card | 1 | 6 |
| Capital Talk | 1 | 4 |
| Shahzaib Khanzada | 1 | 1 |

The daily preview and downloadable real-data research Excel use the same report
builder, with deduplication, source links and provisional reasons. Views are the
old saved observation, not current counts or seven-day-after-upload measurements.

## Implementation and reproduction

- `research_geo_programs.py`: opt-in `programme_sequence`, per-show
  `link_geo_programmes`; legacy `link_report_card` entry point retained.
- `beta_classifier_review.py`: allowlisted `geo_sequence`, enabled show summary
  and full source/date/boundary recomputation on every load. Tampering fails closed.
- `geo_program_research.py`: `--all-geo-sequences`, new validated run only,
  no network or model inference during enrichment.
- `program_playlist_research.py`: optional one-day, same-month discovery cache
  and explicit show scope, without skipping live source validation or budget checks.
- `beta-classifier-review.tsx`: same cards/disclosures, show-specific labels and
  previous/next source links; unchanged themes/layout. Skill component guides
  were used to retain the existing UI, not introduce a redesign. Targeted design
  searches did not return relevant evidence-label guidance; no result was applied.

With `PYTHONPATH=apps/api`, choose a NEW output directory:

```powershell
venv/retrieval/Scripts/python.exe -m tools.geo_program_research `
  --baseline data/private-classifier-demo/run-20261106-dunya-front-v1 `
  --intake data/real-report-intake-week-20261022-28 `
  --playlists data/program-playlist-evidence/geo-other-oct-20261108 `
  --report-card-playlists data/program-playlist-evidence/geo-report-card-oct-20261108 `
  --all-geo-sequences `
  --output data/private-classifier-demo/NEW-geo-all-shows-run
```

Existing Report Card-only caches remain readable. Restart only the isolated beta
to use updated Python code. Ordinary page reload/filter/download makes **zero**
YouTube requests. The separate source-discovery worker remains full-only.

### Programme report default

The real-data daily page always uses `basis=episode`, matching the API and
Excel export default. Legacy `view=daily&basis=publication` URLs redirect to
the same selected date with `basis=episode`; changing the default alone did not
correct an already-open publication URL. Deliberate upload-day inspection now
uses `view=published`, with a separate heading and an explicit non-programme-report
notice. Its date form retains that view; programme forms retain `view=daily`.
The API's explicit publication mode remains available for diagnostics and exports.
Geo full-programme dates retain title > description >
labelled PKT publication fallback; this UI correction does not rewrite observations
or attach undated clips to the wrong episode.

Regression case: `1kV07cNmkCI` is a 26 October programme uploaded at 00:09 PKT
on the 27th. It appears on the 26th by default and only on the 27th in explicit
publication mode. Four matching Vlog uploads remain excluded. Date-priority
checks: 79 focused backend tests, 34 focused frontend tests; typecheck/lint/build
pass. `scripts/qa-report-date-priority.mjs` verifies the running page, actual
episode-basis Excel download and mode switching at 1440/375/844 in both themes,
with zero runtime errors, page overflow or YouTube calls. No source data changed.

The expanded regression also checks both chunks: `M-88VYGiOm0` stays on 26 October
despite its 27 October PKT upload, while `9wkI4EP4HSs` stays on 27 October despite
its 28 October upload. Old publication URLs for all three days canonicalize before
rendering any programme totals. Read-only native XLSX inspection confirmed those
clip/full links occur once in the correct daily worksheet, not the adjacent day.
Latest focused checks: 122 backend and 37 frontend tests pass. The backend date
algorithm, frozen model predictions, saved metadata and production path were not
changed; this closes a route/view confusion rather than relabelling real records.
The full frontend rerun passed all **324 tests** with existing timeouts unchanged.
Upload-day evidence was also checked at 1440/375 in both themes, separately from
the programme view. The canonical verifier still stops at the same 48 Python
dependency findings; no dependency audit was bypassed.

### Delayed uploads and missing episodes

A full programme dated the 26th stays on the 26th even if uploaded on the 27th.
If the 27th's full programme has not arrived, its cell remains blank: the report
filters exact programme dates and never carries forward the latest known full.
If it arrives on the 28th with a valid 27th date, it enters the 27th's report only.
Independently dated clips can appear in a clips-only group while their full is
missing; this does not authorize reusing another episode's full programme.

Undated clips require the existing closed, unique publication interval plus
consecutive programme dates. Open boundaries or skipped episode dates remain
pending. The consecutive-date check is Geo research-only; the production path
and other channels' sequence policies are not modified. It does not prove content
membership or catch every late clip whose metadata gives no sign of a conflict.
The separately labelled upload-date fallback for an undated supported full is
still an estimate; missing metadata cannot reveal a hidden broadcast date.

Twelve new parameterized regression cases cover all three Geo shows: no next
full, a missing date despite a short upload interval, a dated clip without a full,
and the late arrival of the correct full. All 13 currently saved Geo sequence
links still validate unchanged. No saved observations or model predictions were
rewritten. Focused suite: 134 passed; strict mypy and Ruff pass.
After the scoped beta restart, live API checks covered all seven collected days:
170 included rows, 67 empty full-programme cells preserved as missing, no video
reused on another programme date, and no YouTube requests caused by the checks.
Full backend/research regression: **842 passed**, one existing AnyIO deprecation
warning. The canonical verifier still stops at the existing 48 Python dependency
findings. No tests, timeouts, model predictions or audit gates were weakened.

## Verification

- Parameterized legacy/three-show reader/report tests; same-time cross-show
  anchors, month mismatch, explicit/invalid dates, missing/conflicting boundaries,
  non-TV exclusions, duplicate membership and tamper rejection.
- Cached inventory age/month/owner and request-budget checks; no silent rescan.
- Focused frontend tests verify every show's labels and source links.
- `node scripts/qa-geo-all-sequences.mjs`: authenticated real running beta,
  all three show scopes/all seven daily totals, unchanged model/other channels,
  no duplicate videos, no excluded formats in totals, actual Excel download.
  Headless Chromium at 1440/768/360/844-landscape, both themes, no page overflow
  or runtime errors; 24 local screenshots `artifacts/ui-review/geo-all-*.png`.
  Automated screenshots were inspected; this was not manual interactive testing.
- XLSX download: `outputs/geo-all-sequences-20261108/report-2026-10-27.xlsx`.
- Full backend/research suite: **826 passed**, one Starlette/AnyIO deprecation
  warning. Focused frontend: **31 passed**. Typecheck, lint, build, Ruff and strict
  mypy pass. The first full-suite invocation used the minimal environment, which
  lacks NumPy; the full suite was rerun in the existing retrieval environment.
- Full frontend: **317 passed, 1 failed**. The existing 100-clip worksheet unit
  fixture exceeds its unchanged 5s timeout. Canonical verifier stops on 48 Python
  dependency findings in ten installed packages (npm high-severity gate passes).
  No timeout increase, test disablement or advisory bypass.
- Permanent SQLite and original workbook hashes unchanged; no deletes/commits/pushes.
