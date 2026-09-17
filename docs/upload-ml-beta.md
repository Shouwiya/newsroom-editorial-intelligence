# Synthetic upload classifier beta

This is an experimental **synthetic-only** classifier, not an approved production
YouTube classifier. The production collection/classification routes are unchanged.
No claim about accuracy on real videos follows from these synthetic results.

## Data and isolation

`tools/upload_benchmark/corpus.py` creates 6,000 training, 1,800 validation and
1,200 test metadata records. `style_a.py`, `style_b.py` and `style_c.py` have
separate title inventories. Another 200 individually authored hypothetical cases
are loaded by `adversarial.py` from the ignored local file
`evaluation-private/upload-adversarial-v1.txt`. That private file is intentionally
not distributed with the application. Reproduction requires that local fixture
or a new, separately authored and versioned evaluation set.

Public metadata and private annotations are separate JSON files. The strict
`Metadata` schema rejects extra fields, including labels and scenario IDs.
Training reads training labels as y; inference never reads annotations. Episode
groups/reposts remain within splits. Normalized titles, seven-word shingles,
channels, program/alias families and episode groups are checked for cross-split
overlap. This detects specified leakage patterns, not every possible semantic
near-duplicate. Historical features use only prior observable records.

Important limitations: the generators share numeric distribution machinery.
Titles are deliberately not class-conditioned, so the corpus does not yet teach
rich editorial semantics. Playlist evidence is simulated and may carry an
unrealistically strong signal. Authored ground truth describes hypothetical
editorial intent, not reviewed footage. English BGE is not a validated Urdu
encoder. A low-confidence gate cannot recover information absent from metadata.

## Train, freeze, deploy

Use the retrieval virtual environment with the API `classification` extra.
From the repository root (PowerShell):

```powershell
$env:PYTHONPATH='apps/api;.'
$env:OPENBLAS_NUM_THREADS='4'
$env:OMP_NUM_THREADS='4'
venv/retrieval/Scripts/python.exe -m tools.upload_benchmark.run data/upload-classifier-v4
venv/retrieval/Scripts/python.exe -m tools.upload_benchmark.deploy data/upload-classifier-v4 data/ai-website-beta
```

Use a new directory for a new experiment. The existing frozen experiment is
`data/upload-classifier-v3`. `--resume` is only for an interrupted evaluation:
it verifies corpus hashes and identical selection, then reuses the original
frozen model/calibrator. It is not permission to tune using held-out outcomes.
Model artifacts use joblib and must come only from trusted local training;
checksum verification is integrity checking, not a safe pickle sandbox.

The pipeline combines normalized BGE title vectors, title/program semantic and
lexical similarity, duration/missingness, schedule offset/availability,
publication cycles, noisy playlist evidence, channel identity/unseen fallback,
and historical observable duration/cadence/offset statistics.

Logistic regression and LightGBM are compared in combined, title-only,
structured-only and no-channel modes. Selection uses validation macro F1;
the combined architecture is required for the primary comparison, while all
ablations are reported (including when structured-only does better).
Validation episode groups are partitioned into selection, calibration and
threshold subsets. A multinomial logistic calibrator fits log probabilities.
The gate maximizes validation macro F1 minus 0.25 times the clip-to-full error
fraction, with lower threshold tie-breaking. This is an experimental utility,
not a production safety guarantee. Both model class `unknown` and threshold
abstention become an unknown report row, but `decision_type` distinguishes them.
Confidence means maximum calibrated class probability; for an abstention it is
not the probability of the returned unknown class. The complete vector is shown.

## Application path

`deploy.py` copies only validated metadata and model/manifest into the marked
beta directory. `app.ai_beta_web.create_app` loads the frozen classifier.
`beta_ml_classification.import_metadata` imports the 1,200 sanitized test records
into the disposable beta, remapping fictional program names to the report's
configured reference programs without consulting labels. Consequently the UI
fixture is not byte-identical to the scored held-out corpus; UI behavior is not
an additional accuracy benchmark. Legacy synthetic records remain stored but
are not eligible for the ML report.

`refresh_predictions` constructs observable metadata, calls
`app.upload_ml.inference.Classifier.predict`, and persists prediction, probability
vector, decision type, model version, feature version/hash and prediction time in
the existing `VideoUploadClassification`. No database migration is required.
Changed metadata/history/configuration/model version invalidates cached predictions.
The adapter rejects non-synthetic/non-demo channels and videos.

`GET /api/ai-beta/program-report` invokes
`beta_program_dataset.stored_program_report(..., ml_only=True)`. Reports never
fall back to legacy rule labels. Program-mapping ambiguity, missing observations
and multiple full candidates are separate report exclusions, not model truth.
Missing title dates are grouped by publication day, **not verified episode day**.
This remains a limitation for delayed uploads. Unknown/abstained rows are excluded
from confirmed totals. Simulated view counts are explicitly synthetic.

The Excel route invokes the same report function, then
`scripts/export-program-report.mjs` and the native reference preservation adapter.
The reference sheet dimensions/styles/merges/charts/print layout are retained;
ML provenance is added to the separate Upload evidence sheet. The administrator
custom time/show feature is unchanged; unmapped programs remain empty.

## Verification and outputs

- `apps/api/tests/test_upload_ml.py`: strict features, history, frozen inference,
  label independence/unavailability, prediction persistence and report isolation.
- `tools/upload_benchmark/test_protocol.py`: leakage, grouping and abstention.
- `scripts/qa-ml-program-report.mjs`: authenticated browser report, six responsive
  dark/light screenshots, prediction provenance and actual Excel download.
- `scripts/verify-ml-workbook.py`: exported cells/totals and reference OOXML.
- `scripts/verify-ml-workbook.ps1`: native Excel read-only opening/chart rendering.

Full aggregate metrics and difficult cases are written under the experiment's
ignored `evaluation-private/`. Generated workbooks, screenshots, databases,
model artifacts, private annotations and the reference workbook are not Git assets.
No LLM fallback has been implemented; no mixed ML+LLM score is claimed.

## Frozen v3 result and acceptance record

Winner among the required combined-feature models: LightGBM. Validation macro F1
was 0.6836 versus logistic regression 0.4369. Structured-only LightGBM was slightly
better (0.6949); do not claim embeddings improved this experiment.
Frozen confidence threshold: 0.357535918993514. Model SHA256:
`6667c43e6d13601e871bd3849c7abc2d6f85924cc4beb9ffc1558d5e2899b989`.

| Metric | Held-out generated (1,200) | Authored adversarial (200) |
|---|---:|---:|
| Accuracy | 70.08% | 34.00% |
| Macro F1 | 0.6791 | 0.2786 |
| Non-unknown coverage | 80.92% | 98.50% |
| Threshold abstention | 0.17% | 0.50% |
| Accepted-prediction error | 28.22% | 65.99% |
| Clips mistaken for full programs | 114 / 606 | 36 / 68 |
| ECE | 0.0334 | 0.1491 |
| Rules-only accuracy | 36.33% | 32.50% |

All test channels/program families are unseen. Generated English/Roman Urdu/Urdu
accuracy is 70.25%/68.63%/71.51%, on 773/255/172 records respectively. Adversarial
accuracy is 34.27%/30.00%/33.33%, on 178/10/12 records. Language groups use synthetic
annotations, not independently validated linguistic tagging. These scores do not
establish multilingual competence.

The low abstention rate and adversarial failure mean **not production-ready**.
Threshold selection optimized the documented validation utility, not a guaranteed
precision target. No threshold/model was adjusted after seeing these test results.
Detailed per-class metrics, confusion matrices, confidence distributions, all
ablations and 20 inspected difficult cases are in the local
`data/upload-classifier-v3/evaluation-private/report.md` and `results.json`.

Browser QA at 1440, 768 and 360 pixels in both themes passed without page-level
horizontal overflow; the reference spreadsheet intentionally scrolls internally.
The beta cold-started with the experiment's annotation directory renamed out of
its expected path. Reports and Excel still worked and reconciled. The directory
was then restored. This is application dependency isolation, not an operating-system
permission boundary against arbitrary malicious code running as the same user.

On QA date 2026-07-15 the report contained 25 evidence rows, 18 included. Export
totals and clip/full cells matched the response, including B13=24,220. Native Excel
opened the workbook read-only and rendered its three reference charts.

Backend suite passed (seven skips); focused ML/beta/template/protocol tests passed.
Frontend: 251 tests passed with two workers; an earlier run timed out under heavy
concurrent training load and was rerun without increasing timeout limits.
Typecheck, ESLint, API Ruff and mypy passed. The canonical verifier remains
**failed** at the dependency audit: Next.js critical and sharp high advisories.
No security check was disabled; this is a local beta, not a release approval.
