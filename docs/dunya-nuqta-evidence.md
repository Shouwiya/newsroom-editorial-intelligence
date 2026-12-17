# Dunya Nuqta e Nazar research evidence

Updated 6 November 2026, PKT. This document covers Nuqta only. On the Front now has
a [separate two-playlist audit](dunya-front-evidence.md). Kamran Khan is marked
**Ended** per user instruction; no exact end date or further audit was requested.
This is an isolated beta experiment, not a
production classifier, new training labels or a claim of measured accuracy.

## Current priority update: show first, upload order second

The user's revised priority is implemented in the isolated Nuqta beta:

1. Identify a full upload using the exact approved publisher playlist. Use its
   actual publication timestamp, never its playlist position or added-to-list time.
2. Establish each candidate clip's show using a channel-scoped title/alias,
   verified show membership or Nuqta-specific description marker. Generic channel
   boilerplate and temporal proximity cannot establish the show. The existing
   frozen model must still predict `clip`; this change is episode grouping, not
   retraining or silently changing the clip/full classifier.
3. Sort the full uploads chronologically. A show-identified clip strictly after
   one full and before the next gets the previous full's **PKT upload day** as a
   **provisional** episode date (`nuqta_upload_sequence`). Both boundaries are
   required. Intervals over 36h, duplicate dates/identities and equal timestamps
   are not forced. The 36h limit is an explicit safety bound, not a learned score.
4. Exact normalized synopsis matching is secondary: supported, unavailable,
   different, ambiguous or conflicting evidence is recorded. Missing/different
   synopsis text does not prevent an otherwise valid interval proposal. A unique
   positive match to a different full, or a conflicting explicit date, leaves the
   episode unresolved rather than hiding the disagreement.
5. Preserve the earlier exact-synopsis method as a bounded fallback when no safe
   interval exists. Explicit Shorts remain outside normal worksheet totals.

Current result: `data/private-classifier-demo/run-20261106-nuqta-order-v1/`.
On the unchanged 5,415-video intake, Nuqta has **14 primary interval proposals**,
of which **8 have exact synopsis corroboration**, plus **3 synopsis fallback
proposals**. One normal clip candidate remains unresolved, as do four excluded
Shorts. No positive interval/synopsis conflicts were found in this saved sample.
These are coverage counts, **not measured grouping accuracy**.

`J0GTdmaF2Vk`, which the user independently checked against the 27 October
programme, now proposes 27 October without needing a matching synopsis.
`JWT2QXbwlC0` was uploaded before that full, so the interval rule proposes **26
October**, not 27 October. `Ml1XdlRN1fo` similarly proposes 21 October from the
previous full, outside the report week. These remain visible provisional results:
neither late uploads nor pre-full clips can be proven correct by this heuristic.
The 27 October publication report still has five clips plus one full; the
episode-date report now has four interval-linked clips plus that full.

The original complete official membership cache supplies immediate neighbouring
full-upload boundaries from 21 and 29 October. These are source timestamps only:
no extra video statistics, view history or model predictions were invented.
This update made **zero additional YouTube requests**. All raw predictions,
observation timestamps, views and the four earlier channels remain unchanged.

Implementation adds `research_nuqta_sequence.sequence_window`, shared by the
offline enrichment tool and the API's provenance validator. The website and daily
report expose the method, secondary check and previous/next source links. The
live collector, production classification gates, original synthetic demo,
permanent SQLite and reference workbook are unchanged.

### Priority-update verification

- Backend/research suite: **652 passed**. After adding two further daily-report
  cases, the focused enrichment/API/report/policy suite passed **117 cases**.
- Frontend suite: **293 passed**. An additional daily interval-disclosure test
  was then added; the two focused review/report files passed **22 cases**.
- Typecheck, lint, isolated production build, Ruff and mypy (108 files) passed.
- Headless Chromium, not manual interactive testing: publication/episode report
  navigation, exact worksheet links, interval source disclosure, preserved raw
  predictions and four-channel regression; 1440/768/360/844 in both themes.
  Nuqta evidence was also checked at 1440/768/360 in both themes. No page-level
  overflow or runtime errors. Representative screenshots were visually inspected.
- `scripts/qa-report-publication.mjs --reference-channels --publisher-rule
  --nuqta-order --browser-only` passed. This run generated screenshots, **not new
  Excel artifacts**; native workbook verification below belongs to the previous
  export pass. The current backend/report tests preserve the existing export path.
- Canonical verifier still stops at the existing Python dependency audit:
  **48 findings in 10 packages**. npm reported 8/14 moderate findings in the two
  lockfile audits. No dependency changes or bypass.
- Permanent database/reference file lengths and modification timestamps remain
  unchanged. No deletions, commits or pushes.

The sections below document the **earlier synopsis-first experiment** and its
historical verification results; they are not the current episode-linking policy.

## Source and observed pattern

User-supplied full-programme playlist:
<https://www.youtube.com/playlist?list=PLaH3tDQQle4s3FRgpDluBkDoi8ZnM3Ve9>.
The official API confirmed its title `Nuqta e Nazar`, Dunya ownership
`UCnMBV5Iw4WqKILKue1nP6Hg`, and a complete 4,452-entry membership scan.
Treating this exact source as full programmes is the user's publisher convention,
not an independently verified content label. Its title does not contain `full`.

The supplied November examples expose a stronger clue than headline wording:
`#NuqtaNazar` and an episode-specific paragraph beginning `In this episode of
Nuqta Nazar` occur before `About Channel`. The generic channel footer names other
shows and must never supply programme identity.

A bounded official `videos.list` check confirmed:

| Video | Duration | Publication UTC | Synopsis |
| --- | --- | --- | --- |
| `D5FX3LFiCAE` | 34m15s | 5 Nov 2026 17:22:51 | Same normalized episode synopsis |
| `MiwlsS8jmyk` | 8m34s | 5 Nov 2026 18:15:09 | Same normalized episode synopsis |

The second was published 52m18s after the first. Neither video's current
statistics were inserted into the older October report. Video content was not
played, downloaded, transcribed or fingerprinted.

## Implemented decisions

1. **Show identity:** Dunya-scoped title aliases accept Nuqta e Nazar, Nuqta Nazar,
   Nukta/Nuta variants and punctuation normalization. Explicit show hashtags or
   the show-specific description introduction can associate a generic headline.
   A host name, political topic, nearby timestamp or channel footer cannot.
2. **Report type:** verified membership in the exact approved playlist supplies
   a full-programme report decision with provenance and **no invented ML
   confidence**. The original frozen clip/full prediction is retained separately.
   Absence from that playlist does not automatically mean clip. Other uploads
   still require the existing model's clip prediction to enter clip totals.
3. **Reporting date:** the publication view uses the actual PKT upload date.
   This is a daily upload report, not a verified broadcast calendar or a seven-day
   view-age measurement.
4. **Explicit episode proposal:** for full-playlist members only, parse the date
   from a show-name heading in the original description. Do not scan arbitrary
   historical-event prose for dates. Conflicting header/title dates remain
   unresolved. The episode-date view preserves this separate date basis.
5. **Clip-to-episode proposal:** require an exact normalized substantive synopsis
   shared with exactly one loaded full-playlist member carrying an explicit
   episode date. The synopsis must have at least 40 words and 25 distinct words.
   The clip must be a model-predicted clip, without conflicting date syntax,
   within -6/+36 hours of that source. These are explicit conservative experiment
   bounds, not trained thresholds. Duplicate/reused full synopses abstain.
6. **Abstention:** a hashtag alone can identify a show but not a dated episode.
   Missing/full-source, changed synopsis, duplicate full, conflicting show/date,
   invalid dates, long delays and model unknowns do not get forced episode links.
   Explicit Shorts/reels markers stay outside normal clip/full worksheet totals.

The exact-synopsis method is a **description metadata fingerprint**, not audio
fingerprinting, semantic embeddings, an LLM or content verification. Publishers
can copy an incorrect description. Uniqueness is only measured in the loaded
intake, not the channel's entire history. The UI and exported reasons explicitly
call these tentative proposals. No 100% accuracy claim is justified.

## Results on the unchanged 22–28 October intake

- 939 original Dunya observations checked from the retained API chunks.
- 26 uploads have show-specific description evidence: 4 playlist full candidates
  and 22 other uploads, including 4 explicitly marked short-form uploads.
- 18 normal model-predicted clip candidates remain in the publication-date view.
- 4 full uploads gain explicit show-header episode dates.
- 11 normal clips have tentative exact-synopsis episode proposals.
- 7 other normal clip candidates have no synopsis episode link; the 4 short-form
  uploads also remain outside that linking/report scope.
- `JWT2QXbwlC0` mentions 27 October **1947** in its topic title. That historical
  event date is no longer presented as this show's broadcast episode date.
- The 27 October `JWT2QXbwlC0` clip was published at 16:28:37 UTC, before the
  full upload `p06ZbchQhJM` at 17:00:10 UTC. Upload order is not a reliable sole rule.

| PKT upload date | Normal clip candidates | Full candidates | Excluded short-form |
| --- | ---: | ---: | ---: |
| 22 Oct | 4 | 1 | 0 |
| 23 Oct | 1 | 0 | 4 |
| 24 Oct | 0 | 0 | 0 |
| 25 Oct | 0 | 0 | 0 |
| 26 Oct | 4 | 1 | 0 |
| 27 Oct | 5 | 1 | 0 |
| 28 Oct | 4 | 1 | 0 |

On 27 October, full `p06ZbchQhJM` has 6,053 saved views; the five clip candidates
have 33,086 combined saved views. The publication report total is 39,139.
Those five have only show-level evidence, so the episode-date report includes
the full candidate but does **not** claim those five belong to its episode.
The 28 October full `Sb-_VffV8w4` has four matching synopsis clip proposals.

## Implementation and isolation

- `apps/api/app/services/research_program_identity.py`: channel-scoped aliases.
- `tools/program_playlist_research.py`: bounded Dunya single-show collection,
  full ownership/count reconciliation and existing multi-channel enrichment.
- `tools/dunya_nuqta_research.py`: original source comparison, description parsing,
  hashes, explicit headings, conservative episode proposals and exclusions.
- `apps/api/app/services/research_report_policy.py`: exact publisher full source,
  separate reporting-date convention, original ML confidence untouched.
- `apps/api/app/services/beta_classifier_review.py`: typed provenance and matching
  anchor validation. Reject foreign, absent, nonunique or contradictory sources.
- `apps/api/app/services/research_daily_report.py`: existing report/Excel path.
- Existing UI components show rule provenance and tentative description links.
  daisyUI/UI-UX guidance was limited to readable evidence labels; no redesign.

The raw description loader revalidates the original official intake and compares
all allowlisted raw values, hashes and observation times to the original report.
Only description text is read as added evidence, never arbitrary labels or extra
fields. Raw descriptions never become frozen-model features. Raw text remains in
the original intake; derived results store hashes and matching explanations.
Re-enrichment cannot use a previous description-derived run as its own source.

Saved sources: `data/program-playlist-evidence/dunya-nuqta-20261106/`.
Active result: `data/private-classifier-demo/run-20261106-dunya-nuqta-v2/`.
Earlier runs retained. The website selects the newest marked run; retention
continues from original observations, not file-copy or rebuild times.

API requests used this turn: 1 initial source inspection, 93 for the collection
(1 selection inspection + 90 pages + 2 identity/count checks), and 1 batch for
the two linked November examples: **95 attempts**. No `search.list`, media,
transcripts or LLM calls. Enrichment, browsing saved reports and exports make
zero additional YouTube calls.

## Verification

- Full backend plus research tooling: 627 passed, one existing dependency warning.
- Full frontend: 292 passed. Typecheck, lint, Ruff and mypy passed (107 files).
- Isolated production build passed.
- Headless Chromium: 1440/768/360/844 landscape in light/dark for the report;
  1440/768/360 in both themes for Nuqta evidence. No page overflow/runtime errors.
  Screenshots and the native worksheet render were visually inspected.
- All seven daily Excel exports preserve native reference dimensions, merges,
  three charts, values and blue source links. Artifact Tool formula-error scan
  found no errors in the sample export. No manual native Excel claim.
- Regression asserts all four earlier channels and every raw ML prediction are
  unchanged. One pre-existing date-sensitive test needed an explicit collected
  week rather than deriving its scope from today's date.
- Canonical verifier rerun: blocked at 48 existing Python vulnerability findings
  in 10 packages. npm reported 8/13 moderate findings in the two lockfile audits.
  No audit bypass or dependency changes.
- Permanent SQLite and original reference workbook unchanged. No files deleted,
  commits created or pushes performed.

Open <http://127.0.0.3:4421/reports?demo=classifier&view=uploads&channel=Dunya&program=Nuqta%20e%20Nazar>
for evidence, or switch to Daily report & Excel. The saved intake is still
22–28 October; the linked November examples were inspected, not backfilled.
