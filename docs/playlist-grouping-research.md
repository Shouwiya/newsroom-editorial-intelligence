# Playlist-assisted program and episode research

29 October 2026 (PKT). Local research only, using the existing AI beta Reports.

## Blank daily worksheet correction: publication date versus episode date

The 27 October worksheet was blank for Geo because its saved full-show uploads
did not contain explicit episode dates. For example, Report Card `T5UWvXoPT8w`
and Capital Talk `yhy8z6VdLt0` are stored, playlist-associated, model-predicted
full candidates published on that date, but neither title declares its episode
date. Expanding date syntax cannot recover a date that is absent.

The real research **website** daily view now defaults to `basis=publication`:
uploads grouped by their actual publication date in Asia/Karachi. Its alternative
`basis=episode` retains the previous behavior, including GNN's provisional links.
The API keeps `episode` as its default for existing consumers; the web explicitly
requests its selected basis. Both choices are prominently labelled and carried
through date navigation, daily downloads and weekly downloads. Publication mode
does not modify `episode_date`, class, confidence, source timestamp or stored data.
Unknown types, missing views, conflicting full candidates and missing show links
remain excluded. Publication grouping is NOT a claim of clip-to-episode membership.

For 27 October publication mode, Geo Report Card shows six clip candidates and
one full candidate; Capital Talk four and one; Khanzada two and one. The report
uses frozen model predictions, not new ground truth or content verification.
Original numeric YouTube links, reference dimensions and native chart/formula
structure are preserved. Coverage cards below the sheet explain absent show/date
evidence and link to all saved candidates without forcing a cell to be populated.

Open <http://127.0.0.3:4421/reports?demo=classifier&view=daily&report_date=2026-10-27&basis=publication>.
`scripts/qa-report-publication.mjs` verifies the actual beta, mode switching,
source-preserving dates/types/counts, dark/light responsive layouts and a native
XLSX/weekly download. `scripts/verify-research-week-workbooks.py --basis publication`
checks all seven exports against API values and reference dimensions.

## Geo integration (29 October 2026)

The isolated beta now consumes six reference-show summaries: the same three GNN
shows plus Geo Report Card, Capital Talk and the worksheet's `Shahzaib Khanzada`.
No live ORM records, production gates, ML weights/class predictions or reference
workbook have changed. The original synthetic report remains a separate tab.

### Scope and evidence

- Official Geo owner: `UC_vt34wimdCzdkrzVejwX9g`.
- Discovery: 2,837 public playlists, 57 `playlists.list` requests. No `search.list`.
- Complete selected scope: 18 October playlists. Report Card combines 13 monthly
  main/panelist lists (146 unique historical members); Capital Talk combines three
  lists (82 unique members); Khanzada combines the TV Clips and explicit full-show
  lists (90 unique members). Repeated memberships never duplicate report uploads.
- Intersection with the unchanged 5,415-upload week: 41 / 21 / 11 saved uploads;
  34 / 14 / 9 previously unassigned uploads gain proposed show identity.
- Geo episode links from publication sequence: **zero**. Undated uploads remain
  visible in program inboxes, not invented date-specific Excel rows.
- Host-only names, vlogs and HD Long Form collections are not sufficient evidence
  of the TV show. Shorts/Reels are outside the selected full/clip scope.

The initial adjacent-month scan stopped on a repeated pagination token for the
September Reema Omer Report Card playlist. It produced no completed collection
manifest. Complete individual scans were retained; no failed scan was substituted.
The subsequent explicit October-only collection reused 16 complete caches and
fetched two additional panelist lists. Its **63 new requests** are 57 discovery
plus six scan requests; this is **not** the total quota spent by the initial failed
attempt. That earlier attempt had a 200-request hard budget, so both attempts
together consumed at most 263 requests. Original evidence timestamps are preserved.
The saved 18 complete scans represent 58 historical scan requests, separate from
discovery and retries/failed attempts. Rendering/filtering the beta uses no quota.

Default collection scopes to the intake's month(s). Optional
`--include-adjacent-months` expands discovery explicitly; a playlist's month is
never used as an episode date. A repeated token, changing count, wrong owner,
expired observation or insufficient budget still fails closed. Complete cached
observations from a stopped scan can be reused; incomplete ones are rejected.

### Shared date handling

`tools/private_classifier_demo.py::episode_candidate` now accepts explicit
English month-first/day-first/ordinal dates, compact `26OCT 2026`, unambiguous
numeric dates (`20.10.2026`, `10/20/2026`, `20-10-26`), year-first numeric dates,
Unicode dashes/spacing and Urdu month names/digits. Two-digit years use the nearby
publication year, not a library century pivot. Missing years, ambiguous numeric
dates, conflicting dates, invalid dates and future/teaser dates remain unresolved.
Prices, decimal amounts and month/year ranges are not episode dates.

Reprocessing repairs one unassigned GNN headline's compact `26OCT 2026` date.
Existing GNN program groups and their 16/21/16 sequence proposals remain unchanged.
All 5,415 classification objects and raw source fields are identical to baseline.

### Reproduce / inspect

```powershell
$env:PYTHONPATH = 'apps/api'
venv/retrieval/Scripts/python.exe -m tools.program_playlist_research collect-geo --start-date 2026-10-22 --end-date 2026-10-28 --output data/program-playlist-evidence/a-new-geo-cache --budget 120
venv/retrieval/Scripts/python.exe -m tools.program_playlist_research apply-reference --source data/private-classifier-demo/run-20261029-week --evidence data/program-playlist-evidence/gnn-all-20261029 --evidence data/program-playlist-evidence/geo-reference-oct-20261029 --output data/private-classifier-demo/a-new-combined-run
node scripts/qa-geo-playlists.mjs
```

The completed local run is
`data/private-classifier-demo/run-20261029-gnn-geo-playlists-v2/`. Open
<http://127.0.0.3:4421/reports?demo=classifier&channel=Geo&program=Report%20Card&view=uploads>.
The episode-basis Reports view and seven-file Excel export read explicit-date
proposals. The publication-basis view described above groups by actual upload
dates instead; neither reads hidden labels, infers missing episode dates or counts unknowns.
Independent clip/full and clip-to-episode accuracy remains unmeasured.

### Verification of this integration

The full backend/research regression run passed 531 tests; after the final parser
edge-case additions, the focused parser/playlist run passed 97 tests. The frontend
suite passed 284 tests and the final affected-component rerun passed 18 tests.
Ruff formatting/lint, strict mypy (106 files), frontend typecheck/lint and an
isolated production build passed. Headless Playwright exercised the actual beta
at 1440/768/360 in both themes with no page overflow or browser errors; generated
screenshots were visually inspected, not represented as manual browser operation.
The existing News Edge source-link/browser regression and the all-three-GNN-show
browser/export regression also passed. An old QA script's evidence-panel toggle
was corrected to open an already-persistent disclosure only when closed; no app
behavior or assertion was weakened.

All seven actual daily Excel exports were downloaded and checked against API
totals for all five channel columns. Native reference widths, heights, merges,
three charts and the separate evidence sheet were retained. Generated screenshots
and exports are ignored local artifacts, not source-control additions.

The canonical verifier was run, not bypassed. Both npm lockfile audits reported
zero vulnerabilities and `pip check` passed; verification then stopped at 48
existing Python dependency advisories across ten installed packages. No security
dependencies or live policy gates were changed in this feature. The permanent
SQLite file and reference workbook retain their original size/modification time.

## News Edge date-parser correction

The initial all-show result below missed real evidence. News Edge was recognized
by name and by the correct playlist, but `episode_candidate` accepted only
four-digit years. Titles ending `26 Oct 26` and `27 Oct 26` were therefore stored
without episode dates, excluded from daily cells and omitted as sequence anchors.
This was a parser defect, not proof that the show lacked dated uploads.

The shared research parser now accepts named-month dates with an explicit
two-digit year only when that year resolves within one year of publication. It
still rejects missing years, ambiguous numeric dates, invalid/conflicting dates,
distant short years and future episode dates. Cached GNN title-only proposals are
rebuilt from original titles before playlist enrichment, so membership is not
required to recognize News Edge and its explicit date. The complete LWDSM show
phrase is also recognized as a channel-scoped alias; a host mention alone is not.

Current run: `data/private-classifier-demo/run-20261029-news-edge-datefix-v2/`.
Model objects, source metadata, timestamps, expiry and all non-GNN rows are
unchanged. No retraining or invented clip/full labels occurred.

- 26 October News Edge: full candidate `qpbblX_7h00` and three provisional clips.
- 27 October News Edge: full candidate `JMoaSYzmd5s` and five provisional clips.
- News Edge sequence proposals: 16, including eight inside the report week.
- Seven wide/ambiguous intervals and one undated non-clip remain unresolved.

The user's linked `_Aqo6BdTOMc` is in the same verified News Edge playlist. A
one-request official `videos.list` check confirmed GNN ownership and publication
at 29 October 13:00:22 PKT. It is outside the frozen 22–28 October publication
intake. The 28 October named full upload `AX8WkER6vdI` was published at 29 October
00:30:03 PKT, also outside that intake. Neither was silently copied into an earlier
publication window. A future intake needs an explicitly declared publication
lookahead to cover late uploads; the report's episode-date filter is separate.
The local demo remains a bounded snapshot, not a recurring collector.

`scripts/qa-news-edge-dates.mjs` checks the repaired actual IDs through the running
API and daily-report cells. Unit tests cover recognition without playlist
membership, short-year dates, century boundaries and rejected ambiguous dates.
The full backend/research run passed 487 tests. The final focused rerun, including
two extra partial-date safety cases, passed 86 tests. Ruff, mypy (107 files),
frontend typecheck/lint and the focused headless browser check passed. No frontend
component or workbook layout changed. The canonical verifier was rerun and still
stopped on the same 48 Python dependency security findings, without bypasses.

## Extension to all three reference GNN shows

The reference workbook names **Khabar Hai (7PM), LWDSM (8PM), News Edge (10PM)**.
LWDSM is the report's shorthand for Live with Dr. Shahid Masood. These historical
reference blocks are not a claim about the current broadcast schedule.

Official `playlists.list(channelId=...)` discovery found 208 public GNN playlists
in five pages. Show-title/alias matching found these six sources; no further URLs
were required from the user. Discovery is not omniscient: missing or ambiguous
show names stop collection rather than selecting an unrelated list.

| Show | Official playlist ID | Entries / cached scan requests |
| --- | --- | --- |
| Khabar Hai | `PLNSD0EXJ-HpIpegrHsSBKLgCSym6cZflp` — main | 4,935 / 101 (reused cache) |
| Khabar Hai | `PLNSD0EXJ-HpLycc4Hga-GGRQNo8W1Ez9W` — Clips | 4,090 / 84 |
| LWDSM | `PLNSD0EXJ-HpI2dx1FMTITt5ylb5-CJHVn` — main | 5,000 / 102 |
| LWDSM | `PLNSD0EXJ-HpKf15tK_GuMU7yWZKWS627l` — Latest | 1,588 / 34 |
| LWDSM | `PLNSD0EXJ-HpLbKANCWpDSnvlPzmkkPkuY` — Clips | 3,901 / 81 |
| News Edge | `PLNSD0EXJ-HpK_gY2a53RntX_mfd2JMX_w` | 4,013 / 83 |

Collection manifest: `data/program-playlist-evidence/gnn-all-20261029/manifest.json`.
The workflow used **389 new requests**, including five discovery requests. A
separate initial five-page discovery used five more: **394 new requests for this
extension**. The earlier 101-request Khabar scan was reused without refreshing its
timestamp. All six scans together represent 485 historical requests; that is not
the newly spent amount. The explicit workflow budget was 400, with a preflight
for all new scans. No automatic retries or video-detail/LLM calls were added.

Overlapping playlist entries are deduplicated by video ID per show. Actual source
playlist IDs remain on each matched upload. A Clips playlist can establish show
context but does not independently make a dated upload an episode anchor, and
does not force its predicted class to clip. Dated anchors require a non-Clips
source and that show's name (the complete show phrase, not merely the host's
name, for LWDSM). Each show's timeline is independent. Cross-show membership is
quarantined and cannot anchor other clips; conflicting owner/publication evidence,
incomplete scans and stale/future observations fail closed.

| Show | Matching week uploads | Newly associated with show | Tentative sequence links | Links inside episode-report week |
| --- | --- | --- | --- | --- |
| Khabar Hai | 28 | 24 | 16 | 11 |
| LWDSM | 28 | 21 | 21 | 18 |
| News Edge | 28 | 24 | 16 | 8 |

News Edge has eight proposals for 20–21 October outside the report week and eight
for 26–27 October inside it. The original blank result was repaired by the parser
correction above; unresolved candidates are not force-filled.
Khabar has eight ambiguous/wide intervals. One Khabar anchor and one LWDSM anchor
disagree with the frozen model's type; these remain visible review cases, not
automatic corrections. Real grouping/type accuracy remains **unmeasured**.

Saved run: `data/private-classifier-demo/run-20261029-news-edge-datefix-v2/`. Its 5,415 source
uploads, all classification objects, and non-GNN records are unchanged from the
baseline. No real training labels were created. The beta's Real-data AI review
shows all three coverage cards and filters. Daily report & Excel consumes the
same saved proposals in the existing 7PM/8PM/10PM blocks. For 27 October GNN has
six Khabar clips plus one full candidate, and three LWDSM clips plus one full
candidate; News Edge has five clips and one full candidate. On 22 October News Edge has one dated full
candidate. Every total remains a labeled research proposal.

Offline reproduction (use a new output directory):

```powershell
$env:PYTHONPATH = 'apps/api'
venv/retrieval/Scripts/python.exe -m tools.program_playlist_research apply-gnn --source data/private-classifier-demo/run-20261029-week --evidence data/program-playlist-evidence/gnn-all-20261029 --output data/private-classifier-demo/another-gnn-playlist-run
```

The original synthetic Excel tab, workbook dimensions and live production path
are unchanged. Opening the beta makes no YouTube requests. The single-show
experiment below is retained as the historical first scan, not the total cost or
scope of this extension.

Initial extension verification, before the parser correction: 474 backend/research tests and 277 frontend tests
passed, as did Ruff, mypy, frontend typecheck/lint and an isolated production
build. `scripts/qa-playlist-research.mjs` exercised the running beta with headless
Chromium at 1440/768/360 in light/dark themes, keyboard-operated source disclosures,
show filters, all time slots and source evidence. It imported all seven actual
daily Excel downloads read-only with Artifact Tool and matched the GNN clip/full
cells and totals to the daily API data. No native Excel/manual browser inspection
is claimed. Screenshots are ignored under `artifacts/ui-review/gnn-all-playlists-*`.
The full canonical verifier was not bypassed: it stopped at 48 existing Python
dependency security findings across ten installed packages; both npm audits were
clean. The permanent SQLite and supplied workbook retain their previous sizes
and modification times. No files were deleted, committed or pushed.

## User observation being tested

The user surveyed GNN and reports that dated/named full programs are usually
followed by their clips before the next full program. Clips often lack the show
name/date. A show playlist can supply program context, but its position order is
not necessarily video publication order. This is a program-specific hypothesis,
not independently checked episode labels or a universal broadcaster rule.

## Observed collection and cost

The official API confirmed the supplied playlist belongs to GNN:
<https://www.youtube.com/playlist?list=PLNSD0EXJ-HpIpegrHsSBKLgCSym6cZflp>.
Its title is `Khabar Hai | Saeed Qazi` and the completed scan contains 4,935 entries.

The collector used 99 `playlistItems.list` pages and two `playlists.list`
ownership/count checks: **101 requests / quota units** in about 62 seconds.
A separate initial inspection used one additional unit: **102 units for this
turn's playlist work**. This is separate from the earlier 241-request week backfill.
No video-detail requests, transcripts, footage downloads or LLM calls were needed
for this join against already-collected uploads.

Each list call costs one unit and playlist pages contain at most 50 items. For a
stable nonempty playlist with N entries, this collector estimates
`2 + ceil(N / 50)` requests. Actual attempts are counted, including errors. It
preflights the estimate against an explicit 120-request default budget, performs
no automatic retries, checks repeated pagination tokens and rejects an incomplete
or count-changing traversal. An unsorted playlist cannot be safely cut short merely
because one page contains old publication dates. The API does not provide a
transactional history snapshot; equal counts do not prove nothing changed mid-scan.

Sources: [playlistItems.list](https://developers.google.com/youtube/data/reference/rest/v3/playlistItems/list),
[playlists.list](https://developers.google.com/youtube/data/reference/rest/v3/playlists/list).

Cached evidence: `data/program-playlist-evidence/khabar-hai-20261029/evidence.json`.
Opening/filtering/refreshing the website reads local results and consumes **zero
additional YouTube quota**. Re-applying cached evidence is also offline. A future
explicit full rescan costs roughly the same again; no unverified head-only
incremental refresh or recurring collector has been added.

## What the experiment does

1. Verify playlist owner and configured show identity, then traverse every page.
2. Match actual video IDs against the saved real-data week. A link mentioned in a
   description is not treated as membership. Preserve original title, counts,
   publication/observation times and all clip/full predictions.
3. Propose the show from playlist membership. Quarantine conflicting title/show
   evidence rather than attaching it to a different program.
4. Build dated/named anchor candidates from publisher-owned playlist uploads.
   These are metadata candidates, not confirmed full episodes. Ignore future
   publication times. Keep duplicate entries from counting as multiple uploads.
5. Sort candidates by **video publication timestamp**, never playlist position or
   playlist-added timestamp. For a predicted clip without a usable title date,
   propose the preceding dated anchor's episode only when a following anchor
   closes a non-conflicting interval of at most 36 hours.
6. Keep explicit title dates intact. Open boundaries, duplicate anchor dates,
   non-increasing episode dates, conflicting/invalid dates, and wider intervals
   remain unresolved. The 36-hour maximum is a declared, configurable safety
   assumption, not a fitted classifier or accuracy guarantee. Weekend/missing-show
   gaps can therefore remain unresolved even when a relationship might be real.

The method does not infer transcripts, watch content, retrain the classifier,
rewrite classes from title dates, create training labels, or confirm report totals.
It can still link a delayed clip incorrectly inside an otherwise valid interval;
independent episode checks are required before measuring correctness.

## Output on the existing 22–28 October intake

- 28 of the 5,415 saved uploads match this official playlist.
- 24 gain a proposed show association that exact title matching had missed.
- 16 receive tentative upload-sequence episode links: five to 21 October, five to
  26 October and six to 27 October. The five linked to 21 October are outside the
  selected episode-report week, although their publication falls in the intake.
- Eight remain unresolved due to ambiguous or wide anchor intervals.
- One dated/named anchor candidate disagrees with the unchanged model type. The
  UI exposes this disagreement; it is not automatically corrected or counted as
  an independently established classification error.
- Clip/full predictions changed: zero. Real-data classification/grouping accuracy:
  not measured. The real-supervision packet still has zero reviewed labels.

On 27 October, the GNN daily research preview now has six clip candidates and one
full-program candidate. Its sequence-derived episode links and totals remain
explicitly unverified proposals, not confirmed broadcast reporting.

The original ten-chunk reference layout remains unchanged. If a future group
exceeds that capacity, the page exposes all candidates separately and export
refuses to silently truncate. Other channels and synthetic report totals are not
changed by the playlist experiment.

## Code and launch

- `tools/program_playlist_research.py`: bounded collection, cached join and sequence hypotheses.
- `tools/private_classifier_demo.py::group_items`: shared research group construction.
- `apps/api/app/services/beta_classifier_review.py`: authenticated beta-only allowlisted presentation.
- `apps/api/app/services/research_daily_report.py`: preserved evidence reasons in daily proposals.
- `apps/web/src/components/beta-classifier-review.tsx`: playlist coverage, cost and uncertainty labels.

Open <http://127.0.0.3:4421/reports?demo=classifier&channel=GNN&program=Khabar%20Hai&view=uploads>.
Daily example: <http://127.0.0.3:4421/reports?demo=classifier&view=daily&report_date=2026-10-27>.

Reproduce offline against the original baseline, choosing a new output directory:

```powershell
$env:PYTHONPATH = 'apps/api'
venv/retrieval/Scripts/python.exe -m tools.program_playlist_research apply --source data/private-classifier-demo/run-20261029-week --evidence data/program-playlist-evidence/khabar-hai-20261029 --output data/private-classifier-demo/another-playlist-run
```

Chaining enrichment runs is rejected so previous sequence guesses cannot become
explicit title dates. Rebuild from the baseline above. A new result does not refresh the original
observation retention clock. Source and playlist evidence expire after 30 days;
local copies are not automatically deleted by this research tool. Live SQLite,
production APIs/policy gates and the reference workbook are unchanged.
