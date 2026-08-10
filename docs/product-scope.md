# Product scope

## Product outcome

Newsroom Editorial Intelligence is an independent newsroom decision system for comparing public
YouTube performance, finding time-sensitive coverage gaps, turning evidence
into assigned editorial actions, and measuring what happened after publication.
It is not a general social-listening product, a video downloader, or a promise
that an algorithm can predict editorial success precisely.

The primary operating loop is:

1. Collect permitted public metadata and statistics from configured channels.
2. Compare videos at like-for-like ages and identify unusual momentum.
3. Group related stories and show the configured workspace's coverage position.
4. Create an evidence-backed recommendation with an owner and deadline.
5. Link the eventual owned-newsroom upload and measure the result.
6. Preserve the decision, evidence, adoption, and outcome for review.

## Pilot boundary

The pilot is designed to run without production credentials through the
explicit `DemoProvider`, mocked provider tests, and manual CSV/JSON imports.
Synthetic records must carry `Synthetic Demo Data` provenance and must never be
displayed as live. The deterministic scoring layer, editorial workflow, report
generation, system-health views, and quota simulation remain useful in that
mode.

Live public collection is activated only after a server-side YouTube Data API
key has been configured and an administrator has selected live mode. Owned-newsroom
analytics is a separate, optional activation requiring OAuth credentials,
consent configuration, and authorization by the channel owner. SMTP delivery
is an optional provider activation. Hosted language/embedding calls and cloud
object storage are not included providers; adding either requires
implementation and a selected architecture.

Presence of a schema, screen, adapter, or environment variable does not prove a
provider has been activated. System health exposes configured/runtime state,
while report evidence rows retain source provenance and channel freshness.

## Users and permissions

- **Administrator:** organization, user, channel, provider, retention,
  compliance, cost, and system operations.
- **Executive:** reports, outcomes, strategic comparisons, and read-only
  intelligence.
- **Editor:** recommendation review, acceptance/rejection, assignment, and
  publication linkage.
- **Analyst:** analysis, editorial notes, topic creation, and recommendation
  evidence.
- **Viewer:** read-only permitted views.

All permissions are enforced in the API and scoped by organization. Hiding a
control in the web application is not authorization.

## In-scope pilot capabilities

- More than 20 configurable competitor channels without a schema change.
- Official uploads-playlist discovery and batched video refresh when live
  credentials are present.
- Append-only channel and video statistic snapshots with freshness and
  provenance.
- Quota-aware, retryable, idempotent background collection.
- Comparable-age performance, velocity, acceleration, public engagement,
  channel-relative percentiles, momentum, cadence, attention share, and topic
  saturation.
- Today, competitors, videos, topics, recommendations, reports, action board,
  quota, and system-health workflows.
- Configurable scheduled and on-demand daily/48-hour in-app/HTML reports, CSV
  evidence export, local artifact storage, and delivery-state recording.
- Organization-scoped OAuth connect/refresh/revoke and bounded manual owned
  Analytics collection for watch time, average view duration/percentage, and
  subscriber gains/losses.
- Recommendation evidence, assignment, status, publication linkage, and
  6/24/48-hour and seven-day outcomes.
- Explicit empty, loading, stale, unavailable, insufficient-data, and demo
  states.
- Local single-machine deployment with PostgreSQL, Redis, worker, scheduler,
  reverse proxy, persistent storage, health checks, and backup procedures.

## Later activation or evidence requirements

- Owned impressions, CTR, retention, traffic sources, geography, device, and
  revenue are not collected by the current bounded Analytics query. Supporting
  any of them requires a permitted API report, appropriate scopes, channel-owner
  authorization, and separate implementation.
- Predictive 6/24/48-hour and seven-day models require sufficient real,
  chronological snapshots and must pass the activation gates in
  `ml-methodology.md`.
- Multilingual semantic clustering, thumbnail analysis/embeddings, and hosted
  language generation require new provider/pipeline implementations.
  Deterministic topic and recommendation rules are the current behavior.
- Live email delivery requires SMTP credentials and a verified sender.
- Cloud deployment requires a selected host, registry, managed database/Redis,
  a newly implemented object-store adapter (if local storage is unsuitable),
  secret manager, DNS, TLS, monitoring, and backup destination.
- Live advanced derived metrics require the runtime policy flag/timestamp and a
  per-organization reviewed policy reference plus administrator acceptance.
  These records do not replace platform approval or legal review. A remaining
  list-filter membership side channel and host-level report-artifact
  revocation/deletion gap, described in `compliance.md`, must be closed before
  activation.

## Explicit exclusions

- YouTube page scraping, session harvesting, CAPTCHA or anti-bot bypass, proxy
  rotation, quota sharding, and disposable accounts.
- Downloading competitor audiovisual content or unofficial transcript/caption
  extraction.
- Competitor impressions, CTR, retention, watch time, demographics, traffic
  sources, revenue, or other private analytics.
- Facial recognition, identity inference, emotion inference, or sensitive-trait
  inference.
- Publishing copied or altered competitor thumbnails.
- Fabricated missing observations, fabricated urgency, unsupported allegations,
  and exact future-performance claims.

## Product acceptance

The pilot is acceptable only when a clean database can be migrated, the stack
starts through the documented Compose command, mocked tests need no live
credentials, collection is idempotent, stale data is obvious, recommendations
cite inspectable evidence, and an editor can decide/assign a recommendation,
link an owned publication, and inspect subsequently measured outcome windows.
Human assessment/learning-note entry is not included. Production or ML
activation has its own additional gates; pilot acceptance must not be
represented as proof of live-provider or model performance.

The migration sequence begins at `20260729_0001` and currently ends at
`20260804_0013`. The Docker daemon was unavailable in the handoff environment,
so Compose startup remains a target-host acceptance gate rather than a
completed claim.
