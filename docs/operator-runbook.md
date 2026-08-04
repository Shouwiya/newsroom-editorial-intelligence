# Operator runbook

## Daily checks

1. Open **System health** and confirm database, Redis, worker, and scheduler
   telemetry is recent—not merely green.
2. Check the last successful upload discovery/statistics jobs and stale-channel
   count.
3. Review quota remaining and whether low-priority jobs were deferred.
4. Confirm the configured daily/48-hour report cadence generated and review
   each delivery state.
5. Triage critical alerts, assign an owner, and record resolution context.
6. Verify the nightly backup record and available disk space.

Freshness follows each channel's configured cadence: it remains fresh through
125% of the interval, delayed through twice the interval, and stale afterward.
System health applies the same rule to active channels.

Collection freshness is intentionally split into separate evidence:

- latest system collection activity (successful or unsuccessful work);
- latest successful upload discovery;
- latest successful collection completion;
- active-channel fresh, delayed, and overdue counts;
- each channel's last success and cadence-based grace deadline;
- latest stored video-statistics observation;
- worker and scheduler heartbeats.

Paused automatic collection and inactive channels are labeled `Paused` and
`Inactive`; neither is counted as overdue. A recent global activity timestamp
does not make an individually overdue channel fresh. Use **View details** in
Video Explorer or System Health to identify the channel and reason.

Both supported worker topologies recover abandoned `running` jobs after
`STALE_JOB_MINUTES`. A job with a current execution heartbeat is preserved. The
database-backed local worker performs this recovery before planning its next
scheduler cycle so an orphaned row cannot suppress new work for the channel.

## Common operations

From the repository root:

```powershell
docker compose up -d --build
docker compose ps
docker compose logs --since 30m api worker scheduler
docker compose exec api alembic upgrade head
docker compose exec api alembic current
docker compose exec api python -m app.cli seed-demo
docker compose exec api python -m app.cli collect --priority high
docker compose exec api python -m app.cli generate-report --type daily
```

Manual collection and report generation are also available to administrators
in the UI. Do not repeatedly retry a quota-blocked job; the quota service
records the reset boundary and defers non-critical work.

`alembic current` must report `20260804_0011 (head)`. Only run `seed-demo` in
an explicit `DEMO_MODE=true` evaluation environment.

## Guarded collection-data reset

The reset command never deletes or replaces the SQLite file. Stop every worker
and scheduler, confirm no collection request is running, create and integrity-
check an online SQLite backup, and then run the dry-run from `apps/api`:

```powershell
python -m app.cli reset-collection-data --dry-run --expected-database-path "D:\Omar version of gormet news\data\gnn-editorial.sqlite3"
```

Review every delete/update/preserved count. Execution requires the same exact
path plus `--execute --confirm RESET-COLLECTION-DATA`. It deletes only public
collection-derived videos and dependent observations/assignments, automatic
review items, collection jobs, derived recommendations/topics/reports, public
channel snapshots, expired leases, and transient service heartbeats. It resets
public channel cursors/freshness so the next collection uses the configured
24-hour initial window. Organizations, users, configured channels, Program
Registry data, settings, OAuth configuration, audit logs, quota aggregates, and
the per-request quota ledger are preserved. Quota requests formerly linked to
deleted jobs are retained with a null job reference.

The command refuses execution while a collection job is running or an
unexpired operational lease exists. Never use the permanent database for reset
tests; the automated suite uses an isolated temporary database.

Owned Analytics is a separate manual operation after an administrator
completes OAuth. Use **Collect owned analytics now** in Settings for the
default bounds or invoke:

```text
POST /api/owned-analytics/collect?lookback_days=28&video_limit=50
```

The request is CSRF-protected, limited to active organization-owned channels,
and never runs as part of the public collector. Inspect the returned row counts
and audit record; impressions and impression CTR are not collected. When OAuth
status reports `authorization_review_required`, an administrator must reconnect
the organization account before refresh or collection will resume.

For a locked local account, use the interactive private-host recovery command:

```powershell
docker compose exec -it api python -m app.cli reset-password --email user@example.com
```

Do not put the replacement password in the command line. The command revokes
all existing sessions for that account. Signed-in local users should normally
rotate their own password in Settings; identity-provider accounts remain
provider-managed.

## Incident priorities

- **Collector failed:** preserve last valid data, inspect correlation ID and
  provider error, confirm credentials/quota/network, then retry the idempotent
  job once the cause is corrected.
- **Stale data:** label intelligence stale, check worker/scheduler heartbeats,
  queue depth, and provider availability; do not present recommendations as
  current.
- **Quota critical:** pause low-priority refreshes, retain new-upload discovery,
  and review endpoint costs. Never add projects to evade quota.
- **Report failed:** basic generation should require only database availability
  and `BASIC_REPORTING_ENABLED=true`. Keep the prior immutable report available,
  inspect stored-data/migration errors, and regenerate only after recovery.
  Missing advanced approval, an API key, or SMTP must not block basic generation.
- **Database unavailable:** stop mutation jobs, restore connectivity, run
  readiness checks, and verify migration revision before resuming.
- **Suspected secret exposure:** revoke the credential, rotate it and relevant
  encryption/session keys, inspect audit/log destinations, and document scope.

## Safe update

1. Create and verify a database backup.
2. Record the currently running image tags and Git revision.
3. Pull/build the candidate images without stopping the current stack.
4. Read migration notes and run the database migration once.
5. Replace services with `docker compose up -d --build`.
6. Verify readiness, worker/scheduler heartbeats, a read-only dashboard query,
   and a small idempotent collection.
7. Roll back application images if validation fails. Do not downgrade the
   database unless a tested down-migration is explicitly documented.

See `backup-and-restore.md`, `troubleshooting.md`, and
`local-deployment.md` for detailed procedures.

The handoff environment could render configuration but could not start Compose
because its Docker daemon was unavailable. The first target-host operation must
include the full service health, scheduler, collection, report-storage, and
backup checks rather than assuming the profile has already run.
