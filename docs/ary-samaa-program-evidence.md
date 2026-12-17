# ARY and SAMAA programme evidence

Audited **3 November 2026 (PKT)**, ARY first and SAMAA second. The reporting
population is the existing **22–28 October** intake. This is not a new/live video
backfill. Views retain their original 29 October observation times. Playlist
membership was observed on 3 November and is not historical broadcast truth.
Dunya was not included in this original audit. It now has separate
[Nuqta](dunya-nuqta-evidence.md) and [On the Front](dunya-front-evidence.md)
experiments; Kamran Khan is now marked **Ended** per user instruction, not a
pending playlist audit.

## Approved Straight Talk reporting convention (3 November update)

The user confirmed that `PLlnT0gly5Xc7Xi7NZLFH2jAs6giXV_vCh` is the full-programme
playlist, and that programme reporting should use the upload date. The beta now
applies this **exact SAMAA/Straight Talk source rule** in the publication-date
report. It does not generalize the rule to other playlists/channels or to clips.

The four saved-week members in that full playlist now supply report type
`full_program`, method `publisher_playlist_rule` and **no invented probability**.
Original ML predictions, scores, source records and unresolved episode dates
remain unchanged. This is a configured publisher-evidence rule, not retraining.
Membership in a conflicting Clips/Shorts list, missing views and duplicate full
candidates still prevent automatic inclusion. The episode-date view stays strict.

For **27 October**, Straight Talk has **7 clips and 1 full-programme upload**.
The full upload is `3F9dRxjFnzU` with **6,592 saved views**. The four Straight Talk
model/publisher disagreements described in the original audit below are resolved
for upload-date reporting by this approved rule; the six other SAMAA disagreements
remain excluded. No classification labels were changed for training/evaluation.

The user's example `Ur-aT7M68OM` is present in the saved playlist evidence with
publication `2026-11-02T19:15:08Z`, or **3 November 00:15:08 PKT**. Its reporting
date under this convention is 3 November, not a claimed 2 November broadcast date.
It is outside the old 22–28 October video intake and is **not** fabricated into
that report. Applying this rule/reusing the verified cache makes no API calls.

Implementation: `research_report_policy.py` computes the policy separately from
ML. The existing beta loader exposes it alongside the unchanged prediction;
daily JSON, worksheet and Excel consume the same effective report decision.

Policy-update verification: 595 backend/research tests and 291 frontend tests
passed, as did Ruff, configured mypy (107 files), typecheck, lint and production
build. Headless browser checks passed at 1440/768/360/844px in both themes. All
seven actual daily Excel files retain native dimensions/merges/three charts and
match the backend. The sample full row has 6,592 views and a blank confidence
cell, with publisher-rule provenance. No API collection, live DB/reference edits,
commits or pushes occurred. The canonical verifier remains blocked by the same
48 Python security findings; no audit was bypassed.

## What the system can establish

1. **Upload type:** the unchanged, synthetic-trained BGE-title + LightGBM model
   predicts clip/full/unknown. There are no new ground-truth labels, retraining,
   or measured real-world accuracy claims.
2. **Show identity:** a channel-scoped explicit phrase/alias or actual video-ID
   membership in a publisher-owned show playlist proposes the show. Generic
   words, a host name alone, a related topic or a description link are not enough.
   Conflicting shows stay unassigned.
3. **Episode:** use the shared parser's explicit, unambiguous title date.
   Otherwise leave it unknown. ARY/SAMAA do **not** inherit GNN's provisional
   upload-order assumption. Publication time, playlist position/addition time,
   and a playlist's month cannot supply a missing episode date.

The default publication-date worksheet shows a show's uploads published on that
PKT day. It does not claim those clips belong to the full upload in the same
column. The episode-date report remains separate.

## 1. ARY News

The official API confirmed channel `UCMmpLL2ucRHAXbNHiCPyIyg` as ARY News.
Discovery inspected 286 publisher playlists, followed by these complete scans:

| Show | Audited playlist | Entries | Saved-week matches |
| --- | --- | ---: | ---: |
| The Reporters | [The Reporters](https://www.youtube.com/playlist?list=PLO3q98-xa4M0) | 125 | 6 |
| The Reporters | [Main archive](https://www.youtube.com/playlist?list=PLS19FEYA85Dh_L601LpdUwxixse7xTOiO) | 1,475 | 0 |
| Khabar | [KHABAR Mohammad Malick Kay Sath](https://www.youtube.com/playlist?list=PLS_Or4_W4Me0) | 91 | 5 |
| Khabar | [Main archive](https://www.youtube.com/playlist?list=PLS19FEYA85Dhaq_Bk0cBqXkAnBRAAdzON) | 364 | 0 |
| Off the Record | [2026 list](https://www.youtube.com/playlist?list=PLU0CkNp2yWiY) | 1 | 0 |
| Off the Record | [Archive](https://www.youtube.com/playlist?list=PLS19FEYA85DiJ6_Z4CzuEdrPiNv3rSPXf) | 1,572 | 0 |

The new Off the Record list contains a 2 November upload, outside the saved week.
The archive also has no intersection. This does **not** prove that no episode
aired or that another official channel has no uploads. Its report column stays
blank rather than substituting a different programme/year.

Actual title checks:

- [Governor’s Rule vs Imran Khan’s Meeting](https://www.youtube.com/watch?v=AleeiWSczTI)
  contains `The Reporters | 27th Oct 26`, lasts 2,376 seconds and is in the show
  playlist. The parser supplies a title-date proposal for 27 October. The model
  independently predicts full_program.
- [Will PTI appoint a new KP CM?](https://www.youtube.com/watch?v=h6cNxWV38ns)
  uses `26th Oct 26`. The existing parser supports ordinal days and short years
  near publication without treating publication itself as an episode date.
- [Governor’s Rule & Emergency in KPK](https://www.youtube.com/watch?v=ws25KfiPDss)
  names The Reporters but has no episode date. It lasts 2,005 seconds and the
  model predicts clip. Duration does not confirm/correct that type; the mixed
  playlist supplies no independent full/clip label. This remains a review case.
- [KHABAR: KP Governor’s Rule](https://www.youtube.com/watch?v=Mv9H3JM2M5Y)
  uses the complete show-and-host phrase, lasts 2,704 seconds and is in Khabar's
  playlist. Its missing episode date remains unknown.

Audited aliases cover Mohammad/Muhammad and Saath/Sath spellings of the
**complete Khabar + Malick phrase**. Bare Khabar, Bakhabar Savera and a host
interview are not aliases. Four of the six Reporters members have explicit
title-date proposals; two do not. All five Khabar members are undated. No new
ARY clip-to-specific-episode links are asserted.

## 2. SAMAA TV

The official API confirmed channel `UCJekW1Vj5fCVEGdye_mBN6Q` as SAMAA TV.
Discovery inspected 561 publisher playlists. Shorts lists were identified by
title, but not traversed/added to the programme report scope.

| Show | Audited playlist | Entries | Saved-week matches |
| --- | --- | ---: | ---: |
| Straight Talk | [Full Programs](https://www.youtube.com/playlist?list=PLlnT0gly5Xc7Xi7NZLFH2jAs6giXV_vCh) | 1,930 | 4 |
| Straight Talk | [Clips](https://www.youtube.com/playlist?list=PLlnT0gly5Xc51dwyAkY4rx8ghF7_cHBQP) | 1,428 | 7 |
| Straight Talk | [Alternate Clips](https://www.youtube.com/playlist?list=PLlnT0gly5Xc5DzgjFvNnGU9Kqk0E7Ry56) | 200 | 11 |
| Nadeem Malik | [Full Programs](https://www.youtube.com/playlist?list=PLlnT0gly5Xc4yGViy0BzaVMmoeOrV-uJi) | 4,296 | 4 |
| Nadeem Malik | [Clips](https://www.youtube.com/playlist?list=PLlnT0gly5Xc7XARi_uB2h8rDRUzBKWY69) | 1,881 | 16 |
| Nadeem Malik | [Best Clips archive](https://www.youtube.com/playlist?list=PLlnT0gly5Xc6KlKtgH0r7q0duxtRp8tFl) | 1,624 | 0 |
| Nadeem Malik | [Season 1](https://www.youtube.com/playlist?list=PLlnT0gly5Xc6DBzUUVZZFrXht1umzSEwW) | 319 | 0 |
| Red Line | [Full Programs](https://www.youtube.com/playlist?list=PLlnT0gly5Xc4-Vgbqadmqe2uwYzKKkzK8) | 1,645 | 5 |
| Red Line | [Clips](https://www.youtube.com/playlist?list=PLlnT0gly5Xc6QkAcRbf0u8PYdsSeFBV8q) | 1,428 | 12 |

Deduplicating by video ID gives **17 Straight Talk, 20 Nadeem Malik and 17 Red
Line** matched saved uploads. These are proposed show associations, not checked
episode labels.

Actual title checks:

- [Trump may start a major war](https://www.youtube.com/watch?v=BNU1lJnikTQ)
  has no show name. Membership in Straight Talk's Clips playlist supplies show
  context. It still has no established episode.
- [PTI needs independent decisions](https://www.youtube.com/watch?v=S7--u8Ij2F8)
  gains the same context through membership, not topic similarity/upload adjacency.
- [PTI loses power in KP](https://www.youtube.com/watch?v=3F9dRxjFnzU) names
  Straight Talk and lasts 2,064 seconds. Its Full Programs membership disagrees
  with the frozen model's clip prediction. It is flagged and excluded from
  worksheet totals, not used to relabel its own training data.
- [Big meeting in Iran](https://www.youtube.com/watch?v=QGeqpKPg-ac) has the same
  full-playlist/model disagreement for Nadeem Malik Live (2,036 seconds).
- `Nadeem Malik Shocking Analysis` without Live is not enough title-only show
  evidence. Membership can supply that context.
- `... | Red Line | SAMAA TV` and `Red Line With Talat Hussain` are observed
  identifiers. Ordinary prose such as `crossed a red line` is rejected.

All 54 matched SAMAA records lack explicit episode dates. Ten disagree with the
publisher's type label: **4 Straight Talk, 2 Nadeem Malik, 4 Red Line**. Playlist
labels are not ground truth either. These are conflicts needing independent
checking, not ten established model errors.

## Implementation and cost

`research_program_identity.py` owns channel-scoped identities/aliases.
`program_playlist_research.py collect-reference` accepts explicit audited IDs,
validates owner/show, preflights bounded full scans and reuses complete, fresh
caches with their original clock. Incomplete scans, repeated tokens, wrong
owners and ambiguous shows fail closed. Duplicate memberships count once.

For **ARY/SAMAA**, full-playlist versus clip prediction, clip-playlist versus
full prediction, or conflicting publisher type lists sets
`playlist_type_conflict`. The beta UI exposes the reason and daily JSON/Excel
exclude the record without changing its prediction. Mixed playlists cannot
establish a type. This check does not retroactively change GNN/Geo inclusion.

The existing beta schema/UI supports 12 programme summaries. Individual source
details, inboxes, worksheet, hyperlinks and exports consume the same saved
results. No separate classifier API, migration or production gate was added.
All **5,415** original source records and predictions are unchanged. GNN/Geo
worksheet columns, live SQLite and the reference workbook are unchanged.

- ARY: **96 API attempts** (7 identity/discovery + 46 initial scans + 43 final
  archive inspection/traversal calls).
- SAMAA: **331 API attempts** (14 identity/discovery, including an interrupted
  inspection, + 307 initial scans + 10 final Season 1 inspection/traversal calls).
- Total: **427**. No automatic retries, footage, transcripts, LLM calls or
  video-detail requests. The used methods cost one unit each under the
  [official quota table](https://developers.google.com/youtube/v3/determine_quota_cost).
- Offline reapplication and website viewing consume **zero additional calls**.
  These lists are unsorted; the first old member is not a safe stopping boundary.
  No recurring collector was enabled. Observations still expire after 30 days.

Ignored local collections: `data/program-playlist-evidence/ary-reference-20261103-v2/`
and `samaa-reference-20261103-v2/`. Earlier individual audit caches are retained.
The result is `data/private-classifier-demo/run-20261103-reference-four-channels-v3/`.

Rebuild offline from the **original** baseline into a **new** directory:

```powershell
$env:PYTHONPATH = 'apps/api'
venv/retrieval/Scripts/python.exe -m tools.program_playlist_research apply-reference --source data/private-classifier-demo/run-20261029-week --evidence data/program-playlist-evidence/gnn-all-20261029 --evidence data/program-playlist-evidence/geo-reference-oct-20261029 --evidence data/program-playlist-evidence/ary-reference-20261103-v2 --evidence data/program-playlist-evidence/samaa-reference-20261103-v2 --output data/private-classifier-demo/another-reference-run
```

Already-enriched results are rejected so old guesses cannot become new evidence.
Universal exact clip-to-episode matching and real-model accuracy remain
unresolved. The later Dunya source/title audits are linked above and do not
change the ARY/SAMAA rules recorded here.

## Verification performed

- 584 backend/research tests and 290 frontend tests passed. The final focused
  frontend rerun passed 24 tests. Ruff, configured mypy (106 source files in the
  ML environment), frontend typecheck/lint and an isolated production build pass.
- `node scripts/qa-report-publication.mjs --reference-channels` exercised the
  actual authenticated beta with headless Chromium at 1440, 768, 360 and 844px
  landscape, both themes and reduced motion. It checked ARY/SAMAA source details,
  conflict exclusions, date-basis switching, no page overflow/browser errors and
  worksheet source links. The GNN News Edge browser regression also passed.
- Actual XLSX/weekly downloads were imported/rendered with Artifact Tool. All
  seven workbooks passed native package checks against the daily API: values,
  original row heights/column widths/merges, three native charts, and evidence
  sheets. The sample formula-error scan found no matches. Screenshots/renders
  were inspected; no native Excel or manual interactive-browser check is claimed.
- All 5,415 original source records and class predictions were compared exactly.
  GNN/Geo worksheet columns match the previous run on all seven days under both
  date bases. Live SQLite/reference sizes and modification times are unchanged.
- The unskipped canonical verifier still stops at **48 existing Python security
  findings across ten packages**. npm audits report 16 moderate findings; no
  audit bypass or dependency changes were made. The default `.venv` also lacks
  NumPy for a standalone mypy run; the correctly configured ML environment passes.
- No files were deleted, committed or pushed. Research caches, downloaded test
  exports and screenshots remain ignored local artifacts.
