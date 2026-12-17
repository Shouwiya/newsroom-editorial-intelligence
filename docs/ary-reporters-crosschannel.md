# ARY and The Reporters: isolated beta experiment

Implemented 8 November 2026. No production collector, approval gate, live SQLite,
synthetic corpus, reference workbook or trained model is changed.

## Sources

Logical report group: **ARY / The Reporters**. Actual uploaders remain distinct:

- ARY News: `UCMmpLL2ucRHAXbNHiCPyIyg`.
- The Reporters: `UC35hopk2N0bfT5e6yr9Em3g`.
- ARY programme playlist: `PLO3q98-xa4M0`.
- Dedicated clips: `PL4xQluBTLP-mLeQgF2TUz3i8tmmh2xT14`.
- Dedicated full copies: `PL4xQluBTLP-n3_mNd0BqDT42mZDRyV9pD`.

The official API verifies playlist ownership and each video's actual uploader.
Scan complete playlist memberships because playlist order is not chronological.
Then fetch bounded video details in batches of 50. This is an explicit offline
command, never a request on each page load. Budget: 80 requests, no retries,
500 source-detail records, 10,000 membership entries per list, 10,000 demo rows.
Private/deleted/missing details cannot supply anchors. A complete membership scan
does not prove every clip exists in the publisher's playlist.

## Decision path

1. Recognize a unique dated ARY programme from its approved show playlist and own
   show title. A positive duration supports availability, not a 25-minute cutoff.
   Explicit teaser/clip/highlight/Shorts markers cannot establish full anchors.
2. Prefer that ARY upload for the full-programme report. Never sum the dedicated
   delayed full copy. Duplicate ARY candidates stay unresolved, regardless of views.
3. Pair a dedicated full copy only when its normalized title, explicit episode date
   and duration exactly agree with one ARY candidate. Publication must follow ARY's
   availability and be within 36 hours. Use the premiere end when available.
   This is metadata corroboration, **not proof of identical audio/video**.
4. A dedicated clip-playlist member with an explicit show date uses that date.
   Conflicting/invalid explicit dates block automatic inclusion.
5. Otherwise, assign an undated clip only inside one closed interval:
   **ARY programme available < clip published < matched delayed full published**.
   An intervening ARY full candidate blocks the link. Save both boundary IDs.
6. All such timing links are provisional. Late clips from an older show can still
   appear inside an otherwise valid interval. No blanket previous-day subtraction,
   no open-ended carry, no generic-description or topic/guest similarity confirmation.

The 36-hour guard is experimental, not a trained threshold. No claim of 99/100%
accuracy, content matching, contract verification or new model training is made.
The early November examples supported this hypothesis, but do not establish a
permanent channel convention. Independent real labels/content checks are needed.

## October result and observation semantics

The new `run-20261108-reporters-crosschannel-v1` extends the preserved
`run-20261108-geo-longform-v1` baseline: **5,441 saved uploads, 26 added dedicated
uploads, 43 official API requests, 11 provisional timing links** (including dates
outside the selected reporting week). Twelve source-associated uploads have no
episode date. The dataset is not a claim of complete coverage.

Reference-week ARY/The Reporters included candidates:

| Episode date | Clips | Preferred full | Excluded linked copies | Saved-view total |
|---|---:|---:|---:|---:|
| 22 Oct | 0 | 0 | 0 | unavailable |
| 23 Oct | 2 | 1 | 1 | 4,902 |
| 24 Oct | 0 | 1 | 1 | 6,665 |
| 25 Oct | 0 | 0 | 0 | unavailable |
| 26 Oct | 3 | 1 | 1 | 6,516 |
| 27 Oct | 3 | 1 | 1 | 7,393 |
| 28 Oct | 0 | 0 | 0 | unavailable |

Missing/undated full candidates (including differently edited copies) are not
given dates simply to fill the sheet. A zero candidate count is not evidence of
zero broadcaster output. Unresolved clips remain visible in classifier evidence.

Source-detail collection covers 20–30 October to locate boundaries; supplemental
dedicated uploads include a one-day late-upload margin through 29 October.
Existing rows retain their original October observations. New counts were observed
on 8 November. Mixed observation times mean these are **saved-view totals**, not
same-age comparisons, historical seven-day views, or ARY-main-only performance.
The UI and Excel evidence preserve the actual uploader, video URL and observation
time. The reference ARY column remains a programme grouping, not an uploader rename.

Source snapshots are local ignored files under `data/reporters-crosschannel-evidence`.
The loader recomputes derived decisions, checks freshness (30 days), source identity,
row consistency and saved anchors. Injected derived evidence is ignored. No raw
source descriptions ship in the review API. Refreshing needs a new source directory
and a new output directory; it never overwrites the old snapshot.

## Code and repeatable command

- `research_reporters.py`: source schemas, matching, conservative timing proposal.
- `reporters_crosschannel_research.py`: bounded official collection and immutable
  new-run publication. Original classifications and non-ARY records are preserved.
- `beta_classifier_review.py`: source validation, re-derivation, actual-uploader CSV.
- `research_daily_report.py`: excluded mirrors never inflate full-candidate counts.
- `reporters-evidence.tsx`: source uploader and boundary links in evidence views.
- `export-program-report.mjs`: actual uploader on Upload evidence; original sheet
  layout and real-video cell hyperlinks are retained.

```powershell
$env:PYTHONPATH='apps/api;.'
venv/retrieval/Scripts/python.exe -m tools.reporters_crosschannel_research `
  --baseline data/private-classifier-demo/run-20261108-geo-longform-v1 `
  --evidence data/reporters-crosschannel-evidence/NEW-SNAPSHOT `
  --output data/private-classifier-demo/NEW-RUN --collect
```

Omit `--collect` to reuse a still-fresh source snapshot. Model artifacts must
already be cached; inference is offline and uses each new video's actual channel
ID, no synthetic-only features, labels or new LLM calls. It does not replace ML
predictions with the publisher rule. Reporting conventions are stored separately.
