# Real clip/full-program training

29 October 2026 (PKT). Offline research only; no deployment or production writes.

## Current state

The collected week has 5,415 real YouTube metadata records. A blind, deterministic
300-upload supervision packet is prepared at
`data/real-upload-training/20261029-review-v1/`. It covers the five source channels
and several duration bands without consulting the synthetic-trained model.

**There are zero independently reviewed real labels. No real-data model has been
trained or substituted into the website.** Training refuses to run until sufficient
reviewed labels exist. The current demo's older synthetic-trained model remains
unchanged and must not be advertised as real-trained.

## Two different tasks

- Upload type: is a video a `clip`, `full_program`, or genuinely `unknown` after
  source inspection?
- Program/episode grouping: which show and which broadcast episode does it belong
  to? For example, a clip uploaded after midnight could belong to the previous
  day's Khabar Hai. A clip label alone does not answer that question.

This trainer handles upload type only. Playlist evidence can help show membership;
it is not automatically proof of full/clip type or episode date. The Khabar Hai
date observation remains a hypothesis in the [evidence register](program-evidence-register.md).

## Supervision files

| File | Purpose |
| --- | --- |
| `metadata.json` | Strict shared `Metadata` feature allowlist and separate video IDs; no ground truth, old predictions or reviewer information |
| `sources.json` | Original source URLs, source-channel identities and record hashes, for independent checking |
| `manifest.json` | Sample provenance, hashes and predeclared held-out channel |
| `evaluation-private/reviews.json` | Separate labels, evidence, reviewer, review timestamp and leakage groups; never read by runtime inference |

Unreviewed labels are null, not `unknown`. Use `unknown` only after inspecting the
source when the target cannot be determined. Inspect the full/clip relationship
using independent evidence, such as the source content/episode structure or an
explicit publisher inventory. Duration/date heuristics, an LLM's guess and the old
classifier's output do not constitute independent ground truth.

A completed review requires `label`, `label_source` (`source_review` or
`publisher_inventory`), `reviewer`, `reviewed_at` with timezone, a specific `evidence`
note and `leakage_group`. The metadata hash must match. Model-generated label-source
values, incomplete reviews, duplicate IDs and changed snapshots are rejected.
The software checks provenance fields; it cannot prove that an operator's evidence
statement is truthful. Evidence must actually be checked.

Default leakage groups conservatively combine a source channel and publication
day. During source review, connect related episodes, late clips and reposts across
days under the same group. This is evaluation bookkeeping, not a classifier feature
or automatic episode-assignment claim. Exact normalized-title duplicates are also
kept together automatically. Near-duplicates with rewritten titles need review.

## Training and evaluation protocol

`tools/real_upload_training.py` reuses the existing BGE title encoder and shared
structured feature pipeline. Reusing pretrained BGE weights/cache does not reuse
synthetic examples or the synthetic-trained clip/full model. The synthetic corpus
generator and its annotations are not called.

- All Dunya records, and any duplicate/group components linked to them, stay in
  the held-out test set. No Dunya identity is learned as a training-channel feature.
- Other reviewed group components are assigned deterministically to training,
  architecture selection, calibration or abstention-gate tuning (60/10/10/20).
- Logistic regression and LightGBM fit on training labels only. Selection uses
  selection macro-F1, not training or held-out test scores.
- Probability calibration uses separate calibration groups. The confidence gate
  uses separate gate groups and macro-F1 minus 0.25 times the clip-to-full error
  rate. A low-confidence decision may become `unknown`.
- Each class needs at least 20 training examples and five in each other partition.
  These are safety floors, not claims that this is enough for production quality.
- The chosen model, calibrator, threshold and dataset/review hashes are saved
  before held-out model scoring. Readiness checks class support; test performance
  never chooses the model, calibration or threshold.
- Test output includes accuracy, per-class precision/recall/F1, confusion matrix,
  coverage, accepted accuracy, clip-as-full errors, confidence distributions,
  ungated candidate comparisons and misclassified/unknown examples.
- Outputs go to a new directory. There is no overwrite/resume/test-retuning flag
  or automatic deployment. Once test results inform a change, obtain a new locked
  test collection before claiming fresh held-out improvement.

The 300-record sample deliberately increases duration/channel coverage. Metrics on
it are not natural upload-traffic prevalence metrics or proof of performance on
every broadcaster. One week, reviewer errors and unrecognized duplicate episodes
remain important limitations. More collection/labels may be needed to meet support
requirements; do not fabricate classes or weaken the protocol to get a score.

Playlist evidence, verified current schedules and genuine history remain missing
where they were not collected. A one-off scrape is not upload history. No transcript
features or inferred historical views are invented. Source observations expire
30 days after observation; preparing or labeling does not refresh that clock.
The loader rejects expired observations, but does not delete local source copies.

## Commands

From the repository root in PowerShell:

```powershell
$env:PYTHONPATH = 'apps/api'
venv/retrieval/Scripts/python.exe -m tools.real_upload_training status --dataset data/real-upload-training/20261029-review-v1
# Only after independent source reviews and sufficient split/class coverage:
venv/retrieval/Scripts/python.exe -m tools.real_upload_training train --dataset data/real-upload-training/20261029-review-v1 --output data/real-upload-training/20261029-model-v1
```

To prepare a new packet from a fresh intake, choose a new output directory:

```powershell
venv/retrieval/Scripts/python.exe -m tools.real_upload_training prepare --intake data/real-report-intake-week-20261022-28 --output data/real-upload-training/another-review-packet --size 300
```

The source packet and labels are ignored local data. Do not publish private labels,
raw credentials, observations or model binaries inadvertently. No live database,
production policy gate, original Excel or website route is modified by these commands.

## Transcripts: optional later, not a prerequisite

Start with metadata for upload type. If episode linking needs content evidence,
use publisher-provided caption files or appropriately authorized source material
for selective transcription, rather than assuming every public video has a freely
downloadable transcript through the Data API.

Official API caption-track listing costs 50 quota units and requires OAuth;
caption downloading costs 200 units and requires permission to edit the video.
These are quota units, not a dollar price. A normal public API key alone is not
sufficient. Access to competitors' caption files must not be assumed.
Sources: [captions.list](https://developers.google.com/youtube/data/reference/rest/v3/captions/list),
[captions.download](https://developers.google.com/youtube/data/reference/rest/v3/captions/download).

Cloud transcription cost depends on authorized audio minutes and provider pricing;
local transcription uses compute/time instead. No transcription service, footage
download, paid API or transcript acquisition has been enabled in this phase.
