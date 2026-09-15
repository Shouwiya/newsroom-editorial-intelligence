# Program / clip report beta

Open **Reports → Open reference-style program & clip report** in the isolated AI website beta,
or `http://127.0.0.3:4421/reports/program-beta` after launching `Launch AI Website Beta.cmd`.

## Reference and layout

The supplied file is `reference/SM Analytics.xlsx`, sheet `M - Th`, not a PowerPoint.
It contains 7PM, 8PM and 10PM blocks, each with five channel/program columns, ten chunk rows,
a full-program row and sums. The separate summary contains chunk count, chunk views and
full-episode views. Its channel-column widths are approximately 9–10.33 Excel characters;
most data rows are 15 points and header rows approximately 43 points. These dimensions are
too cramped for readable interactive evidence. The web adaptation preserves the matrix and
orange/gray visual grammar, expands rows to 40px, and moves summaries below the matrix.
It is a structural reproduction, not a pixel-identical copy. Tables scroll locally on mobile.

The original 7PM ARY matrix has five populated clip cells while its summary says six.
The beta calculates counts and sums instead of copying that discrepancy. Original blank
8PM/10PM sections are populated with invented fixtures. Historical figures are not reconstructed.

## Isolation and data flow

`GET /api/ai-beta/program-report` exists only in `create_beta_app`, requires authentication,
and rejects users from any organization other than the beta corpus organization.
The fixture is generated in disposable **in-memory SQLite**, using the existing Organization,
Channel, Program, ProgramAlias, ProgramMatchRule, Video, VideoProgramMatch and
UploadClassificationRule models and their existing evaluators. No migration, persistent seeding,
collector call, transcript download or live record mutation occurs. The response is cached
in-process. Restarting the beta resets that cache.

Every channel/video is explicitly synthetic with DEMO provenance. Names from the reference
are used to make its layout recognizable, not to assert actual reporting by those broadcasters.
The program fixtures do not enter the existing transcript corpus or FAISS index. They are
metadata scenarios, **not new synthetic transcript content**. They do not become saved report
archive entries; this is a read-only beta experiment alongside the existing report workflow.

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
