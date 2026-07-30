# Data model

The canonical schema is normalized and organization-scoped. UUID primary keys
avoid collisions across imports. All timestamps are UTC; display conversion
uses the organization's IANA timezone (default `Asia/Karachi`).

## Identity and administration

- `organizations`: name, slug, timezone, report schedule, branding, and
  timestamps.
- `users`: organization, email, display name, role (`administrator`,
  `executive`, `editor`, `analyst`, `viewer`), authentication provider,
  password hash, active state, session version, and last login. Sign-in email
  is globally unique so an email cannot ambiguously resolve across
  organizations. The session version invalidates older signed tokens after
  password, role, or account-status changes.
- `audit_logs`: actor, organization, action, target, correlation ID, safe
  before/after representations, and timestamp.
- `settings`: organization-level schedules, thresholds, retention, provider,
  budget, feature flags, and compliance review/acceptance records.

## Collection

- `channels`: YouTube ID, uploads playlist, handle, metadata, owned/competitor
  kind, priority, schedule, cursor, freshness, and current statistics.
- `channel_statistic_snapshots`: observed subscriber, view, and video totals.
- `videos`: unique YouTube ID, channel, metadata, publication time, type/live
  state, language, availability, metadata hash, audit payload, and compliance
  refresh deadline.
- `video_statistic_snapshots`: video, observation/bucket, views, likes, comments,
  concurrent viewers, source, job, and validity. A unique bucket constraint
  suppresses accidental duplicate observations.
- `owned_analytics_snapshots`: organization/video/day, metric scope, watch time,
  average view duration/percentage, subscriber gains/losses, dimensions, and
  authorized provenance. Impression and impression-CTR columns remain `null`
  for the implemented bounded report.
- `oauth_credentials`: one organization-scoped encrypted Google grant, scopes,
  expiry, authorization/review and refresh timestamps, and provider identifier.
- `collection_jobs`: idempotency key, job type/status, attempts, endpoint cost,
  counts, worker, error, correlation ID, and lifecycle timestamps.
- `quota_usage`: day and endpoint counters plus estimated remaining budget.

## Intelligence

- `derived_video_metrics`: video, calculation time, age, lifetime/windowed
  velocity, acceleration, engagement, channel-relative ratio/percentile,
  expected range, outlier score, momentum, confidence, model/feature versions,
  explanation, and compliance class.
- `topics` and `video_topics`: canonical topics, aliases/entities/language,
  lifecycle, deterministic or embedding detection provenance, confidence, and
  editorial confirmation.
- `thumbnail_analyses`: permitted OCR/composition features and model version;
  no identity or sensitive-trait inference.
- `model_versions`: training window, features, parameters, metrics, dataset
  hash, activation state, and rollback reference.

## Editorial workflow

- `recommendations`: type/topic, evidence JSON, action, title directions,
  thumbnail brief, format/window, expected range, confidence, limitations,
  version, state, assignment, notes, and expiry.
- `recommendation_outcomes`: linked GNN video, adopted elements, 6/24/48-hour
  and seven-day outcomes, expected-versus-actual result, and learning notes.
- `alerts`: trigger fingerprint/evidence, severity, assignment,
  acknowledgement, and resolution. The organization/fingerprint/creation-time
  index supports a configurable bounded duplicate cooldown rather than
  permanent uniqueness.
- `editorial_notes`: typed target, author, mentions, action owner/deadline, and
  completion. The current API exposes this workflow for video targets only.
- `reports`: type/window/version, freshness, artifact locations, recipients,
  generation state, and delivery state.

## Indexes and retention

Indexes cover organization, YouTube channel/video IDs, publication time,
snapshot time, topic, recommendation status, report window, job status, and
alert state. Public statistical history, authorized statistical history, and
public descriptive metadata have separate configurable retention/refresh
policies. The scheduled worker deletes source snapshots and old public-derived
metrics and redacts selected stale canonical metadata fields; it is not a
lineage-aware cascade into JSON evidence or report artifacts. See
`compliance.md` before live use.

Schema history is migration-driven. Immutable revision `20260729_0001` creates
the original normalized schema. `20260730_0002` widens provider-facing counters
to `BIGINT` and replaces organization-scoped email uniqueness with global
sign-in email uniqueness; it refuses to proceed if duplicate emails must first
be resolved. `20260730_0003` adds session versions and OAuth authorization time,
then replaces permanent alert-fingerprint uniqueness with an
organization/fingerprint/creation-time index for bounded cooldown checks.
