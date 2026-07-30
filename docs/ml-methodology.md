# Machine-learning methodology

## Activation status

The pilot's active intelligence layer is deterministic. It provides
comparable-age medians and percentiles, robust deviation, velocity,
acceleration, cadence, saturation, recent-channel baselines, and transparent
momentum thresholds. This is the cold-start behavior and remains the fallback
after predictive models are introduced.

Predictive output must not be labeled active merely because model tables or
registry endpoints exist. The current `/api/models/train` endpoint deliberately
returns `model_training_not_ready`; no training pipeline is implemented.
Production activation requires enough real chronological data, both runtime
and organization policy gates, a successful backtest, model review, and an
administrator selecting a specific validated version.

## Prediction targets

Candidate targets are log-transformed views at 6, 24, and 48 hours and seven
days, channel-relative percentile, probability of crossing the channel's
historical 75th/90th percentile, and probability that acceleration persists.
Targets are built only from observations inside explicit age tolerances.
Missing targets remain missing; later lifetime totals are not relabeled as
early observations.

Predictions are returned as ranges or calibrated probabilities with confidence
and sample size. The interface must not claim that a title will produce an
exact percentage gain.

## Feature rules

Feature versions may include:

- channel scale, recent baseline, cadence, subscriber count when public, and
  time since a comparable topic;
- publication hour/day in the organization and channel context, time since
  previous upload, and proximity to topic emergence or competitor uploads;
- title/description length, entities, numerals, punctuation, language,
  urgency patterns, verified-fact constraints, and similarity to prior work;
- permitted thumbnail OCR, text overlap, composition, contrast, brightness,
  non-identifying face presence, and visual distinctiveness;
- format, duration bucket, topic, saturation, and recent upload volume.

No feature may use future observations, competitor private metrics, protected
or sensitive traits, face identity, unofficial captions, or post-publication
data when predicting at publication time. Each training row records feature
version, target cutoff, source provenance, and observation availability.

## Data split and evaluation

Use chronological train, validation, and test periods with rolling-origin
backtests. Random splits are prohibited because they leak future channel/topic
patterns. Report:

- mean and median absolute error;
- root mean squared logarithmic error where appropriate;
- rank correlation or ranking quality;
- precision/recall for breakout classifications;
- probability calibration and calibration error;
- results by channel, topic, format, age, and cold-start segment;
- comparison with historical median, recent baseline, and simple percentile
  baselines;
- feature ablations and confidence intervals where practical.

An activation candidate must improve a predeclared primary metric over the
deterministic baseline, avoid material regression in priority segments, have
acceptable calibration, contain no leakage, and be reproducible from its
dataset hash. Exact thresholds belong to organization/model settings and are
approved before training, not chosen after viewing the test result.

## Model registry

The current registry schema stores organization, name/version, model type,
training-period bounds, feature version, parameters, evaluation metrics,
dataset hash, status, active flag, and rollback model reference. The activation
endpoint accepts only a row whose status is `validated`, deactivates other
active rows for that organization, and audits activation.

No artifact store, trainer-created registry record, shadow inference, rollback
endpoint, or drift evaluator is implemented. A production training pipeline
must extend the evidence to include validation/test periods, artifact and
environment checksums, segmented results, creator/reviewer, policy state, and
rollback reason. Insufficient outcome data must remain `unknown`, not healthy.

## Explainability

Interpretable tabular models such as gradient-boosted trees are preferred.
Store the original numerical feature attribution (for example, SHAP) and a
plain-language rendering. An explanation is evidence about model behavior, not
proof of causality. The report keeps the model and feature versions used.

## Topic and thumbnail intelligence

English, Urdu, Roman Urdu, and mixed-language text currently use deterministic
topic mappings and stored aliases/entities. Embeddings and clustering are
future provider-backed enhancements. Video-topic edges store method,
confidence, and an editorial-confirmation field, but this release has no API
or UI mutation path for that field. Treat automatically detected edges as
unconfirmed until a reviewed confirmation workflow is implemented.

Thumbnail analysis is a future design. The current release displays attributed,
allowlisted YouTube thumbnail URLs but has no server-side fetch/OCR/embedding
pipeline. Any later implementation must use HTTPS with public-network checks,
size/pixel/format limits, decompression-bomb protection, short raw-image
retention, and no identity or sensitive-trait inference.

## Recommendation generation

Hosted language generation is also a future design. The current service uses
deterministic recommendation/report text and has no hosted-model API call.
Any later model may phrase only a structured evidence packet and must not
invent facts, urgency, titles, or expected results; it needs evidence-hash
caching, output validation, and a deterministic fallback.

## Later activation procedure

The current readiness probe can be called as follows:

```powershell
Invoke-RestMethod `
  -Method Post `
  -Uri 'http://localhost/api/models/train' `
  -WebSession $session `
  -ContentType 'application/json' `
  -Body '{"target":"views_24h","mode":"backtest"}'
```

Review the resulting dataset hash, time windows, segmented metrics, calibration,
and policy state before calling the model activation endpoint. At present this
request returns HTTP 409 with the available derived-row count and minimum
recommended rows. A future training implementation must produce a validated
registry record before activation; endpoint shape alone is not evidence that a
production model exists.
