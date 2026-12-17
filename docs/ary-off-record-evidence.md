# Off the Record: conservative isolated beta rule

8 November 2026. This does not enable derived processing in production or modify
the live SQLite database, the frozen model, the synthetic corpus or the template.

## Verified example timing

Official YouTube API metadata, PKT:

| Upload | ARY, 5 November | Dedicated channel, 6 November |
|---|---|---|
| Full programme | `QSfhMEkWMg8`, 21:08:54 | `Bj0TXVIXg2A`, 12:30:38 |
| Rana Ehsan Afzal | `IZRq7dqZyvo`, 21:15:13 | `QVEYrLCuVtU`, 07:00:10 |
| NAB accountability | `-AVf0h7nOaA`, 21:24:37 | `T-yvhe_lf1M`, 09:00:17 |
| Rana Sanaullah | `qI1Qb9UMFEA`, 21:32:04 | `kEpvEnbAsaA`, 08:00:35 |

The full premiere ended at 21:53:08. ARY's clips were published **during** it, not
before its publication. A newest-first channel list displays those clips above
the full. The dedicated channel has later full/clip uploads with different IDs.
Metadata agreement is not proof of identical audio/video or a contractual arrangement.

Approved uploaders are ARY (`UCMmpLL2ucRHAXbNHiCPyIyg`) and
`@offtherecord-arynews` (`UCo9zKsIzs0C1ewWnFaYl9hA`). Official channel identity
and all eight details are fetched in two bounded requests by the explicit CLI.
No YouTube request is triggered by a page view. No audio is downloaded.

## Inclusion requirements

- Full candidates use the observed structured title family: Off The Record,
  Kashif Abbasi or Ashfaq Ishaq Satti, and an explicit date. No hard 25-minute
  class cutoff is used. Duration alone is never a full-programme decision.
- A canonical ARY full requires one uniquely matching dedicated full: normalized
  title, explicit date and duration agree. The delayed copy must follow ARY's
  availability and be within 36 hours. The 36h guard is experimental, not learned.
- Clip identity must appear in the video's own title or pre-boilerplate description.
  `#offtherecord` is recognized. The observed `#offthereport` spelling is scoped
  to these two approved uploaders; it is never sufficient on its own.
- Clip times must lie strictly after the ARY full's **publication/start**, not its
  premiere end, and before the matched delayed full. Intervening full candidates,
  missing boundaries and date/show conflicts prevent automatic links.
- Clip inclusion also requires a unique title/duration/episode match on both
  uploaders, shorter duration than the full, and agreement from both frozen ML
  predictions on `clip`. Unknown/model disagreements stay outside automatic totals.
- Prefer ARY for a matched full or clip. Keep the secondary upload's actual ID,
  counts, timestamps and exclusion reason. Never sum both view counts as if one
  video or automatically merge different IDs into a verified content identity.
- Shorts, promos, unfinished premieres, multiple matches and generic show mentions
  in channel-footer text do not establish a report entry. Topic/guest similarity
  does not establish which episode contains a clip.

This intentionally misses unmatched dedicated-only/main-only clips rather than
silently guessing. Explicit dates are checked for conflicts too. Metadata may be
copied or incorrect, and a late older clip can still match a plausible interval.
Content verification/independent labels are still needed before claiming accuracy.

## Current dataset and UI

The original October intake contains 1,559 ARY uploads and no Off the Record
title/description markers found in that bounded intake. This is not proof that
no episode aired. The current programme playlist only supplied November examples.
November uploads must not be used to populate October's workbook.

The new run adds a **separate eight-upload November 5 case study**, not eight rows
to the October dataset. It shows one preferred full and three preferred clip
candidates, with four secondary uploads excluded. All original October rows,
groups, model predictions, dates and daily totals remain unchanged. The sample
is independent of October result filters and does not claim complete day/week
coverage. Counts were observed on November 8, not historical seven-day views.

The rule was developed using these examples. They are not an independent accuracy
benchmark and eight selected examples do not establish 100% accuracy. UI scores
remain explicitly synthetic-calibrated model scores, not measured real accuracy.

## Architecture

- `research_off_record.py`: source allowlists, strict timestamps/retention, evidence
  extraction, publisher-family/full matching and conservative episode proposals.
- `off_record_research.py`: optional bounded official collection, frozen BGE +
  classifier inference on eight actual metadata records, new immutable run only.
  Example IDs select records for collection; **no video ID supplies a class**.
- `beta_classifier_review.py`: recomputes decisions and drops injected derived
  fields before serving the authenticated beta organization. Both parent rows and
  the separate sample require their original evidence and reject tampered links.
- `research_daily_report.py`: supports in-scope Off the Record decisions without
  letting excluded secondary/model-unknown rows inflate full-candidate totals.
- `off-record-evidence.tsx`: labelled November case study, actual uploader, PKT
  timestamps, model score, decisions and source links. No redesign of Reports.

Evidence stays under ignored `data/off-record-evidence`. Source observations expire
after 30 days; no old/fabricated data fallback. A refresh requires new evidence and
output directories. The sample is never fed into training as ground truth.

```powershell
$env:PYTHONPATH='apps/api;.'
venv/retrieval/Scripts/python.exe -m tools.off_record_research `
  --baseline data/private-classifier-demo/run-20261108-reporters-crosschannel-v1 `
  --evidence data/off-record-evidence/NEW-SNAPSHOT `
  --output data/private-classifier-demo/NEW-RUN --collect
```

No separate organization API, migration, organization switch, model training,
collection scheduler or production rule is added. The October Excel export path
and reference workbook remain intact; future in-scope evidence uses the existing
report policy and actual-uploader export fields.
