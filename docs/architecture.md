# Architecture

## Shape

Newsroom Editorial Intelligence is a modular monolith with independently runnable
web, API, worker, and scheduler processes:

```text
Browser -> reverse proxy -> Next.js web
                       \-> FastAPI /api
                               |-> PostgreSQL
                               |-> Redis
                               |-> local report storage
                               \-> official Google APIs

Celery worker/scheduler -> same service layer -> PostgreSQL/Redis
```

The API is the authority for permissions, provenance, collection state,
derived metrics, editorial workflow, and audit records. The web application
does not receive API keys or OAuth tokens.

## Runtime components

- **Web:** Next.js with TypeScript, server rendering where useful, accessible
  HTML tables, route-level loading/error/empty states, and a token-driven
  editorial design system.
- **API:** FastAPI, Pydantic settings/schemas, SQLAlchemy 2, Alembic, consistent
  error envelopes, correlation IDs, structured logs, and server-side RBAC.
- **Database:** PostgreSQL is canonical. SQLite supports credential-free local
  evaluation but not concurrent production workloads.
- **Queue:** Celery with Redis provides scheduled collection, retries,
  heartbeats, report generation, and idempotent job execution.
- **Providers:** `YouTubeOfficialProvider`, `ManualImportProvider`, and
  `DemoProvider` implement the public/manual collection boundary.
  `YouTubeOwnedAnalyticsProvider` exposes capability status, while the actual
  owned Analytics query runs through a dedicated organization-scoped service
  because it needs stored OAuth credentials and database ownership checks.
- **Reports:** HTML and CSV artifacts are written atomically to
  `REPORT_STORAGE_PATH`. No S3/object-storage adapter is included in this
  release.
- **Schema:** immutable Alembic revision `20260729_0001` creates the original
  schema; `20260730_0002` widens provider counters and makes sign-in email
  globally unique; `20260730_0003` adds user session versions, explicit OAuth
  authorization-review time, and the index needed for bounded alert cooldowns.

## Trust boundaries

Browser requests terminate at the reverse proxy. Authentication is represented
by secure HTTP-only cookies in production. Every mutation re-checks role and
organization scope in the API. Google secrets, OAuth refresh tokens, encryption
keys, SMTP credentials, and database credentials are server-only. Provider
payloads are validated before persistence. The web CSP allowlists expected
YouTube thumbnail hosts; the server does not implement a
thumbnail-download/analysis pipeline.

## Data flow

1. An administrator registers a channel ID, handle, or URL. The first official
   collection reconciles it to the provider-resolved immutable `UC...` ID and
   fails closed if that ID already belongs to another organization inventory
   row.
2. On every collection cycle, the collector refreshes channel metadata and its
   uploads playlist with `channels.list`.
3. `playlistItems.list` starts from the newest page and walks toward the
   persisted last-seen-video high-water boundary. Provider page tokens are
   traversal-only and are not durable cursors.
4. Newly discovered and age-tier-due IDs are batched through `videos.list`;
   metadata is updated while statistics are snapshotted.
5. A deterministic analysis pass calculates comparable-age velocity,
   acceleration, engagement, saturation, and momentum.
6. Deterministic evidence builders generate recommendations. No language-model
   provider is called in this release.
7. Editors accept, assign, and link an owned publication with adopted elements.
   The workflow evaluator records matching-source 6/24/48-hour and seven-day
   observations when suitable snapshots exist.
8. Configured daily/48-hour schedules and on-demand reports query the same
   evidence, write local HTML/CSV artifacts, and retain delivery status.

Separately, an administrator completes the Google OAuth lifecycle for an
organization. An Analyst, Editor, or Administrator can manually trigger
`POST /api/owned-analytics/collect`, bounded to 28 completed days and 50 recent
locally known videos per active owned channel. Those daily snapshots are kept
separate from public observations. Impressions and impression CTR are not
collected by this targeted report. Once the configured authorization-review
deadline is reached, refresh and collection fail closed until an administrator
reconnects the organization account.

## Reliability model

Collection writes are transactionally idempotent. Jobs have correlation and
idempotency keys, retry counts, quota cost, and terminal error summaries.
Previous valid snapshots survive provider failures. Redis locks prevent
overlapping channel jobs. Staleness is calculated from recorded success
timestamps; absence of telemetry is `unknown`, never healthy.

## Deployment profiles

The low-cost profile uses Docker Compose on one Linux host or Docker Desktop/
WSL2, with local PostgreSQL, Redis, report storage, reverse proxy, health
checks, restart policies, and nightly backups. The cloud document describes a
target topology, but managed object storage requires implementation work; it is
not a configuration-only switch in the current codebase.
