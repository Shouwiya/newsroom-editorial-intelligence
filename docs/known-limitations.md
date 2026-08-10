# Known limitations

## Pilot status

The repository establishes a production-oriented pilot architecture and a
credential-free synthetic evaluation path. Demo fixtures and provider mocks can
verify workflow and deterministic calculations, but they do not prove live
provider reliability, real newsroom usefulness, model accuracy, email
deliverability, or production capacity.

Before calling a capability active, verify its runtime module, migration,
background job, API, UI state, tests, and operational telemetry. A documented
adapter or configuration field alone is not implementation evidence.

## Public YouTube limits

- Competitor impressions, click-through rate, watch time, retention, unique
  viewers, revenue, traffic sources, devices, geography, and audience
  demographics are not public.
- Likes, comments, subscriber counts, tags, country, or language may be hidden
  or absent. They remain `null`, not zero.
- The official collector stores YouTube's category ID but does not call
  `videoCategories.list` or maintain a reviewed locale mapping, so the
  human-readable category label remains unavailable for live rows.
- Historical view-count snapshots cannot be reconstructed before monitoring
  begins. Current lifetime totals are not valid 1/6/24/48-hour observations.
- Initial official discovery imports at most four uploads-playlist pages
  (normally 200 videos). Incremental backlog recovery expands in ten-page steps
  but fails closed at 50 pages (2,500 playlist IDs) rather than silently
  advancing past an unseen backlog.
- Onboarding accepts an immutable channel ID, handle, or channel URL. Official
  collection canonicalizes a handle/URL row to the resolved `UC...` ID and
  fails closed if that ID is already configured. Until the first successful
  collection, owned Analytics should not be invoked for that handle-based row.
- Title, description, thumbnail, availability, or category changes that
  happened before monitoring cannot be recovered reliably.
- Shorts, premiere, scheduled, completed-live, and standard-video
  classifications are not always unambiguous from public fields.
- Public engagement is not viewer satisfaction, and monitored-attention share
  is not all of YouTube.

No credential can remove these competitor-data limits.

## Credential-gated capabilities

- Live public collection requires a restricted YouTube Data API key and
  legitimate quota.
- Owned analytics requires an OAuth client, exact redirect URI, consent/scopes,
  channel-owner authorization, encrypted token storage, and API availability.
  OAuth lifecycle management and a manual collector are implemented, but the
  collector is deliberately bounded to 28 completed reporting days and the 50
  most recent locally known videos per active owned channel. It stores watch
  time, average view duration/percentage, and subscriber gains/losses. The
  targeted report does not return thumbnail impressions or impression CTR,
  and no automatic owned-analytics schedule is included. Authorization review
  is enforced at the configured deadline and requires an administrator to
  reconnect. OAuth disconnect revokes/deletes the credential but does not
  automatically purge already stored owned Analytics snapshots; a tracked
  deletion operation is still required when consent or policy requires
  removal.
- SMTP delivery requires a reachable server, credentials, verified sender, and
  client-approved recipients.
- Hosted language/embedding calls and a predictive training pipeline are not
  implemented; configuration or a provider key would not activate them.
- Report artifacts use the configured local filesystem. S3-compatible/object
  storage requires a new reviewed adapter as well as provider credentials and
  a selected architecture.
- Public TLS, DNS, remote administration, monitoring, and off-site backups
  require infrastructure ownership and credentials.

Missing optional credentials must produce `disabled` or `not_configured`, never
a fake healthy/live state.

## Retention and deletion boundary

- The scheduled retention task enforces per-organization public/owned
  snapshot windows, deletes old public derived-metric rows, and redacts selected
  stale descriptive fields on public videos and channels.
- It preserves configured inventory identity and operational fields, including
  channel/video IDs, channel name, uploads-playlist ID, publication time, and
  duration. Because a live refresh can supply some of those values, the operator must
  include them in its field-level policy review rather than assuming all
  canonical rows are erased at the metadata cutoff.
- It does not perform lineage-aware cleanup of API-derived values or references
  embedded in topics/video-topic links, recommendations/outcomes, alerts,
  report content/local HTML and CSV artifacts, or thumbnail-analysis rows.
- OAuth disconnect revokes/deletes the credential but is not an immediate
  authorized-data purge. The ordinary owned-data retention window may be much
  longer than a revocation/deletion deadline.

A production compliance process must track and verify deletion across those
descendants and artifacts; the scheduled source-table cleanup alone is not
sufficient.

- Removing organization policy acceptance stops new live derivation, hides
  direct per-video derived fields, removes stored live metrics from video
  ordering/filtering, redacts persisted recommendations/outcomes, topic
  analytics, and policy-tagged alerts, and hides/blocks policy-dependent report
  API access. Topic, recommendation, and alert protected-content searches and
  type/topic/priority filters are evaluated against the redacted presentation,
  with negative-search revocation regressions. Unfiltered archives can still
  show that a generic policy-limited row exists, without its protected identity
  or evidence. Previously written report artifacts also remain on the host
  filesystem, so live activation still requires host-level artifact
  access/deletion controls.

## Data and model maturity

- Comparable-age statistics require enough videos and actual snapshots at
  suitable ages. New channels frequently show `insufficient_data`.
- Reliable early-performance and outcome evaluation requires weeks or months
  of real collection; a synthetic training set cannot justify production
  activation.
- Predictive models remain inactive until chronological backtests beat
  deterministic baselines and pass calibration, leakage, cold-start, policy,
  and human review gates.
- Recommendations describe associations and trade-offs, not causality or
  guaranteed future views.
- No dedicated cannibalization estimator is implemented. Any manually observed
  overlap remains an association, not proof that one upload caused another to
  underperform.
- Topic/entity matching for English, Urdu, Roman Urdu, and mixed language can
  miss aliases, sarcasm, transliteration, fast-changing entities, and
  context-specific meaning. Analyst confirmation remains necessary.
- Competitor detail currently returns empty title-pattern and thumbnail-pattern
  arrays. There is no automated title-structure or publishing-time/format
  correlation analyzer in this release; those panels must not be read as a
  finding that no pattern exists.
- Thumbnail OCR/composition/embedding analysis is not implemented. Any future
  pipeline must prohibit facial recognition, identity inference, emotion
  inference, and protected-trait inference.

## Editorial and content limits

- No language-model provider is implemented. If one is added later, it cannot
  verify breaking-news facts independently; editors must still supply and
  verify factual constraints.
- Suggested titles and thumbnail briefs are directions, not authorization to
  publish unsupported claims, quotes, allegations, or misleading imagery.
- The product does not download competitor video/audio, extract unofficial
  captions, or provide a transcript corpus. Manual or authorized transcript
  text is a future, rights-dependent input.
- Competitor thumbnail URLs are displayed with source context. There is no
  server-side analysis pipeline, and thumbnails must not be copied or altered
  for owned-newsroom publication.
- Alerts may be late when collection is stale or quota-degraded. Manual and
  collection-generated duplicates with the same
  organization/type/channel/video/trigger fingerprint are suppressed for the
  configured `ALERT_COOLDOWN_MINUTES` window (120 minutes by default), after
  which the same condition may create a fresh notice. Quota alerts include the
  organization, quota day, and severity level in that fingerprint and apply the
  same cooldown independently to every organization.
- Organization alert sensitivity is enforced for collection-generated
  momentum alerts: `high` emits accelerating or breakout states, `standard`
  emits breakouts, and `low` emits only breakouts with relative performance at
  least 2.5 and medium/high confidence. Quota warning/critical percentages
  remain separate deployment settings.
- Recommendation content can be generated, reviewed, accepted/rejected,
  assigned, and linked to a published video, but this release has no endpoint
  for editing the generated recommendation fields in place.
- Linking captures adopted elements and the worker records matching-source
  6/24/48-hour and seven-day outcome windows. The schema exposes human
  assessment and learning-note fields, but no API or UI mutation is implemented
  for them.
- The topic schema can store editorial confirmation on video-topic edges, but
  no API or UI confirmation mutation is implemented in this release.

## Pilot operational limits

- The single-machine profile has one physical failure domain. PostgreSQL,
  reports, and backups on the same disk are not resilient.
- Compose restart policies do not help when Docker or the host fails to start.
- The included Caddy pilot profile is HTTP-only on port 8080; reviewed TLS
  termination is required before secure-cookie internet production.
- SQLite is for zero-service development only and does not represent concurrent
  PostgreSQL/Celery behavior.
- Primary collection and topic lists have explicit request limits. `GET
  /api/users` and the per-video timeline, editorial-note, and owned-Analytics
  history endpoints still return the complete organization-scoped result.
  Large production histories need pagination or an enforced server-side cap.
- The local backup loop creates dumps and hashes, but an off-host encrypted copy
  and a restore drill are still required.
- The legacy Compose/Celery topology uses Redis and may redeliver queued work;
  the documented Railway topology instead uses the durable PostgreSQL queue
  through `DATABASE_WORKER_MODE=true`. Both depend on database idempotency.
- In the Redis/Celery topology, the production collection lease depends on Redis availability. It renews
  every third of its configured TTL and fails before provider-batch persistence
  if ownership is lost, but a single event-loop stall longer than the TTL can
  still lose the lease and abort that run.
- Revision `20260730_0003` allows the same alert fingerprint after its cooldown.
  Its downgrade deliberately refuses to restore the old permanent unique
  constraint if such duplicate fingerprints exist; archive or consolidate
  them under a reviewed plan before any attempted downgrade.
- Cloud provider deployment commands, availability targets, and cost estimates
  remain client decisions until a provider and region are selected.
- The current report generator creates HTML and CSV only; there is no PDF
  renderer. Email delivery can fail independently, while stored HTML and
  delivery state remain available.
- Operating-cost estimates are planning values, not invoices.
- The Docker CLI was available during the interrupted-build audit, but its
  daemon was not. The Compose services, health checks, worker/scheduler, and
  backup loop have not been runtime-verified in that environment.
- The OAuth callback returns a JSON status response instead of redirecting back
  to Settings. After successful consent, the administrator must navigate back
  to the application to see the connected state.
- Local users can change their password in Settings, administrators can reset
  another same-organization account through the API, and operators have an
  interactive CLI recovery command. There is no email/forgot-password flow or
  administrator reset UI. Identity-provider account recovery remains external.

## Compliance and client decisions

Official YouTube policy materials limit derived uses and distinguish permitted
simple calculations from additional approved/audited use cases. Live advanced
intelligence stays disabled unless the deployment operator documents a policy basis that permits
each use. The application enforces two technical gates: deployment-level policy
configuration and a per-organization reviewed reference/administrator
acceptance record. Passing those gates is not, by itself, legal permission.
Public non-authorized statistics also default to no more than 30 days'
retention. The operator must approve deletion, Privacy Notice, Terms, OAuth scopes,
report recipients, competitor set, alert thresholds, branding, backup
destination, and operational owners. The public legal pages truthfully describe
the prototype but deliberately omit an invented operator identity, contact, and
jurisdiction; those facts and final legal review remain pre-launch blockers.
Engineering controls do not replace counsel review or a YouTube compliance audit.

## Before production claims

Do not describe the system as production-ready until the complete verification
suite, clean-database migration, credentialed provider smoke test, quota
degradation, stale/error states, report generation, worker restart,
accessibility/security review, backup restore, browser console inspection, and
clean-clone startup have passed in the target environment. Record the results
and remaining exceptions rather than converting untested work into marketing
claims.

The clean migration gate must exercise immutable revisions `20260729_0001`,
`20260730_0002`, then `20260730_0003`; production rehearsal must use
PostgreSQL, even though the repository verification script also runs a fast
SQLite drift check.
