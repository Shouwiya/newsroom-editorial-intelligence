# Program / clip report beta

Open **Reports** at `http://127.0.0.3:4421/reports` after launching
`Launch AI Website Beta.cmd`. Select an episode date, inspect stored evidence, or choose
**Download Excel**. The older `/reports/program-beta` URL remains an alias.

## Reference and layout

The supplied file is `reference/SM Analytics.xlsx`, sheet `M - Th`, not a PowerPoint.
It contains 7PM, 8PM and 10PM blocks, each with five channel/program columns, ten chunk rows,
a full-program row and sums. The separate summary contains chunk count, chunk views and
full-episode views. Its channel-column widths are approximately 9–10.33 Excel characters;
most data rows use the 14.4-point default, with explicit overrides, and header rows are
approximately 43 points. The export now uses the **original workbook package**, not a recreated
table: exact column widths, row attributes, 49 merged ranges, original fonts/fills/borders,
rotated summary labels, native chart styling/anchors, zoom and print settings remain intact.
The original print area is intentionally preserved as `I1:X36` (it excludes the third block).

The website uses extracted XML styles and measurements read from Microsoft Excel at 96 DPI.
All three grids/charts/summaries occupy their original relative positions on a white worksheet,
including in dark mode. The surrounding app remains themed. Mobile scrolls the fixed-size
worksheet instead of widening cells. Browser SVG charts follow the source design; native
Excel chart rendering remains authoritative, not a promised browser pixel-for-pixel match.

Template channel labels are retained to preserve the reference. In this beta they are **display
aliases only**, explicitly mapped to the stored fictional channels outside the grid and in the
evidence sheet. Neither the template labels nor simulated values assert real broadcaster results.
Episode date and synthetic labeling replace the original title text. The original reference file
is not edited. More than ten clips per program causes an explicit refusal, never silent truncation.

The original 7PM ARY matrix has five populated clip cells while its summary says six.
The beta calculates counts and sums instead of copying that discrepancy. Original blank
8PM/10PM sections are populated with invented fixtures. Historical figures are not reconstructed.

## Isolation and data flow

`GET /api/ai-beta/program-report` exists only in `create_beta_app`, requires authentication,
and rejects users from any organization other than the beta corpus organization.
The report reads the isolated beta's **persisted synthetic database**, using existing Program,
ProgramAlias, ProgramMatchRule, Video, VideoProgramMatch, UploadClassificationRule and
VideoStatisticSnapshot models. These are the same videos visible in Video Explorer.
An additive, transactional `program-behavior-v2` seed installs seven episode dates across
15 programs on the existing five fictional channels. Installation is idempotent: restarting
does not overwrite observations, regenerate dates, or extend the fixture window. The seed
rejects real/non-DEMO channels or videos. No migration, collector call, transcript download
or live record mutation occurs. Reports are calculated from stored observations on each request.

View histories simulate early bursts, slow growth, delayed pickup and plateaus, varied upload
delays, missing observations and collection gaps. These are deterministic test assumptions,
**not an empirically calibrated model of YouTube behavior**. The report uses the latest stored
observation before its displayed cutoff. Dates and full/clip ambiguity remain explicit.

Every channel/video is explicitly synthetic with DEMO provenance. Names from the reference
are used to make its layout recognizable, not to assert actual reporting by those broadcasters.
The program fixtures do not enter the existing transcript corpus or FAISS index. They are
metadata scenarios, **not new synthetic transcript content**. They do not become saved report
archive entries; this is a read-only beta report, not an immutable report archive.

## Excel download

`GET /api/ai-beta/program-report/export.xlsx?report_date=YYYY-MM-DD` has the same session and
tenant restrictions as the report. The workbook retains the original **M - Th** sheet
and adds an **Upload evidence** sheet containing included and excluded source rows. Formulas link
source views and calculate counts/totals, preserving missing values separately from zero.
The exporter recalculates and reconciles totals against the API before returning the file.
Only one export runs at a time; unavailable tooling returns an explicit error, not a fake file.

This local beta uses Node and the installed `@oai/artifact-tool` runtime at
`~/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules`, or the path
specified by `NEI_ARTIFACT_NODE_MODULES`. That runtime is a deployment prerequisite, not a
bundled repository dependency. The normal production report export is unchanged.

Pipeline: synthetic metadata → existing channel-scoped program rules → existing upload-type
rules → explicit episode-date extraction → duration consistency check → included evidence or
excluded review queue → computed report. Duration bands are demo-specific, not learned or
validated broadcast rules. The review queue is inspectable but does not yet persist corrections.

## Why clips need not have a parent upload

A program/date group can contain clips even when no full episode is observed. The beta deliberately
includes that case. It never creates a fake parent or changes missing full-episode views to zero.
Missing observations are `null` / an em dash; zero is reserved for an actual observed zero.
Chunk numbering is publication order per channel, not cross-channel semantic alignment.
Summing clip and full-program views is upload-view arithmetic, not unique audience reach.

Dates in titles are metadata evidence, not verification of video content. Publication time alone
does not establish broadcast date. An explicit date survives a next-day upload; missing, invalid
or conflicting dates remain unresolved. Old dated clips, very short uploads labelled full program,
and duplicate full candidates are excluded. Multiple full candidates require canonical selection;
the longest or most-viewed video does not automatically win.

## Public references examined (2026-09-16)

- [GNN on YouTube: Khabar Hai, 20 June 2024](https://www.youtube.com/watch?v=CWxnBOGJa6A):
  the public title identifies the show/date and the listing publishes it on 2024-06-20.
  The description also advertises other programs: generic description links must not be treated
  as proof that this video belongs to all those programs.
- [Geo's official Report Card episode page, 20 June 2024](https://www.geo.tv/shows/report-card/550219-report-card-geo-news-20th-june-2024)
  corroborates the reference program/date, not a clip-parent relationship.
- [YouTube video resource](https://developers.google.com/youtube/v3/docs/videos):
  `snippet.publishedAt` concerns publication (not necessarily initial upload or broadcast);
  `contentDetails.duration` provides ISO-8601 length. Neither field establishes episode membership.

Exact playback durations, a real matched full/clip pair, and historical snapshot counts were
**not verified** in this pass. No real durations are invented. Public examples are links outside
the synthetic fixtures; no real media or transcripts were downloaded.

## AI boundary / continuation

No trained episode classifier is implemented or claimed here. The existing MiniLM reranker
scores query relevance, not full-program probability. This fixture's successful tests are not
an accuracy benchmark. Before enabling learned classification:

1. Assemble reviewed, permission-appropriate metadata examples across programs and dates;
   label program identity, episode date and upload type separately, including unknowns.
2. Use channel-scoped title/alias and official playlist evidence; duration distributions and
   upload timing are supporting features, not absolute rules. Keep description boilerplate out.
3. Split evaluation by program/date, not random clips from the same episode. Measure wrong
   episode assignment, false full-program detection, abstention and clips-only recall.
4. Run model suggestions behind review, retain evidence/version and explicit unknowns, then
   connect approved classifications to the existing stored-report architecture. Preserve the
   current production policy gate; synthetic success does not authorize live derived analysis.

Run `node scripts/qa-program-report.mjs` against the running beta for isolated browser checks.

Exact-template export requires the supplied local `reference/SM Analytics.xlsx`. That private
reference is git-ignored and is not published with the repository. A deployment must provision
it locally; the exporter does not silently substitute an approximate workbook when it is absent.
