# Troubleshooting

## First response

Do not delete volumes, clear queues, rerun migrations repeatedly, or rotate
credentials before identifying the failure. Record UTC time, user-visible
symptom, active provider/demo mode, last known good time, affected
organization/channel/job/report, and correlation ID.

From the repository root:

```powershell
docker compose config --quiet
docker compose ps
docker compose logs --since 30m api web worker scheduler postgres redis proxy
Invoke-RestMethod -Uri 'http://localhost:8080/api/health'
```

If the incident affects live intelligence, mark data stale and pause decisions
that depend on freshness.

## Stack does not start

Inspect interpolated configuration without printing `.env`:

```powershell
docker compose config --quiet
docker compose ps -a
docker compose logs --tail 200 postgres redis api web proxy
```

Common causes are unreplaced `CHANGE_ME` values,
`POSTGRES_PASSWORD_URLENCODED` not being the percent-encoded form of
`POSTGRES_PASSWORD`, a stopped Docker daemon, port 8080 already in use,
incomplete image build, or an API migration/bootstrap failure. Check the
daemon and port on Windows:

```powershell
docker info
Get-NetTCPConnection -LocalPort 8080 -ErrorAction SilentlyContinue |
  Select-Object LocalAddress,LocalPort,State,OwningProcess
```

If Python reports that `app.main`, `app.cli`, or `app.worker` is missing,
confirm the checkout contains the complete API package and rebuild the API
image. Do not work around a partial release by removing migrations,
bootstrapping, or the worker from Compose.

## Database or migration failure

```powershell
docker compose exec postgres sh -c 'pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
docker compose logs --tail 200 postgres api
docker compose exec api alembic current
docker compose exec api alembic heads
```

`current` should report immutable revision `20260804_0013 (head)`, reached
through `20260729_0001` and `20260730_0002`. Revision `0002` deliberately stops
if duplicate sign-in emails exist; resolve those addresses explicitly rather
than stamping or recreating the production database. Restore a staging copy,
reproduce the migration, and fix or roll back the application using the tested
release procedure. A downgrade from `0003` also stops if cooldown-era duplicate
alert fingerprints would violate the old permanent unique constraint; archive
or consolidate them through a reviewed data-change plan rather than deleting
them blindly.

## Local-account password recovery

A signed-in local user should rotate their password through **Settings →
Account password**. If they cannot sign in, an administrator can reset a
different same-organization account through the authenticated
`POST /api/users/{user_id}/reset-password` endpoint. An operator with private
host access can instead run:

```powershell
docker compose exec -it api python -m app.cli reset-password --email user@example.com
```

The CLI prompts for and confirms the new password; never add the password to
the command line or logs. A successful change/reset revokes all existing
sessions for that account. Identity-provider-managed accounts must be recovered
through their provider.

## Redis, worker, or scheduler failure

```powershell
docker compose exec redis redis-cli ping
docker compose exec worker celery -A app.worker.celery_app inspect ping
docker compose logs --tail 200 worker scheduler redis
```

Confirm Redis memory/eviction state, queue depth, and recent heartbeats. Restart
one failed service only after capturing logs:

```powershell
docker compose restart worker
```

Database job state and idempotency must make redelivery safe. Do not purge the
queue during a routine outage.

## Collection is stale

Check:

- last successful discovery and statistics jobs;
- current queue depth and worker/scheduler heartbeat;
- channel active/priority state and high-water cursor;
- YouTube provider configuration and key restriction;
- quota remaining, reset instant, and deferred queue;
- provider HTTP/error code and correlation ID.

```powershell
docker compose logs --since 2h worker scheduler api |
  Select-String -Pattern 'collection|youtube|quota|deferred|retry|correlation'
```

A manually enqueued job being accepted does not mean it completed. Run one
high-priority idempotent collection only after correcting the cause:

```powershell
docker compose exec api python -m app.cli collect --priority high
```

Do not add Google projects or keys to evade quota.

`collection_in_progress` means another worker owns the channel lease.
`collection_lock_unavailable` means Redis could not provide the lease.
`collection_lock_lost` means renewal/ownership failed and the run stopped
before saving the fetched batch or cursor. Restore Redis and worker health
before retrying once. `youtube_upload_backlog_too_large` means the old
high-water boundary was still absent after 50 playlist pages; the committed
cursor was intentionally left unchanged, so investigate the channel/backlog
and do not bypass the cap casually.

## YouTube credential errors

- `not_configured`: `YOUTUBE_API_KEY` is empty or the live provider is not
  selected.
- `keyInvalid`/authentication failure: verify the key value and enabled YouTube
  Data API.
- `accessNotConfigured`: enable the API in the same Google project.
- `forbidden` or restriction failure: review API and egress/IP restrictions.
- `quotaExceeded`: inspect the quota ledger/reset; do not retry repeatedly.

Never log or paste the key. Revoke and rotate it if exposure is suspected.
Hidden public counts and unavailable videos are data states, not credential
errors.

## OAuth owned analytics is unavailable

Verify exact redirect URI, client ID/secret, token-encryption key, enabled
Analytics API, consent status, requested scopes, authorized GNN account, token
expiry/revocation, and system clock. Public competitor data must continue to
work independently.

If OAuth status or an API error reports
`oauth_authorization_review_required`, the configured review interval has
elapsed. An administrator must reconnect the organization account; retrying
refresh or collection cannot extend the stored authorization time.

An OAuth callback error should preserve high-level safe details and correlation
ID, not the authorization code or token. If the encryption key was lost, tokens
cannot be recovered; revoke them and authorize again.

The owned Analytics collector is not part of the public collection schedule.
After connection, invoke the authenticated, CSRF-protected
`POST /api/owned-analytics/collect` manually. Bounds are 1–28 completed days
and 1–50 recent locally known videos per selected owned channel. A successful
response can still contain `no_known_videos`; run public owned-channel
discovery first. Impressions and impression CTR are intentionally unavailable
from this targeted report, not a credential failure.

## Reports fail or are missing

```powershell
docker compose exec api sh -c 'test -w "$REPORT_STORAGE_PATH" && echo writable'
docker compose logs --since 2h api worker scheduler |
  Select-String -Pattern 'report|storage|smtp|delivery'
docker compose exec api python -m app.cli generate-report --type daily
```

Differentiate data-query, local storage, and delivery failures. Keep the prior
report with its original freshness. SMTP not configured means delivery is
disabled, not report generation failed. The current implementation creates
HTML and CSV only; PDF and cloud object storage are not configured features.

## Demo/live data confusion

Inspect `DEMO_MODE`, whether `python -m app.cli seed-demo` was run, the active
provider, and record provenance. In production `DEMO_MODE` must be false and
the seed command must not be run. Do not remove synthetic records with an
unreviewed bulk database command; restore a reviewed clean production database
before go-live.

## Incorrect timestamps

Database timestamps are UTC. Confirm host time synchronization, container `TZ`,
organization IANA timezone, and report-window settings:

```powershell
Get-Date
docker compose exec api date
docker compose exec postgres date
```

Do not shift stored UTC timestamps to repair a display-timezone error.

## Backup failure or low disk

```powershell
docker compose logs --since 48h backup
docker system df
Get-PSDrive -PSProvider FileSystem
```

Check `BACKUP_HOST_PATH`, permissions, free space, database credentials, latest
dump size/hash, and off-host copy. A running backup container is not proof of a
valid backup. Follow `backup-and-restore.md` and perform an isolated restore.

## Escalation record

Capture:

- release/image versions and Alembic revision;
- exact UTC start and last-good timestamps;
- correlation/job/channel/report IDs;
- sanitized relevant logs and provider status;
- data freshness and editorial impact;
- actions already attempted;
- credential/quota/config changes;
- recovery validation and follow-up owner.

Never include secrets, cookies, OAuth codes/tokens, private `.env` values, or
raw uploaded files in the escalation record.
