# Cloud-ready deployment

## Status and decision gate

The codebase has a cloud-deployable modular-monolith shape, but no cloud vendor
is selected and no object-storage adapter is implemented. A production cloud
deployment therefore requires client decisions for container hosting,
registry, managed PostgreSQL, managed Redis, durable report storage, secret
manager, DNS/TLS, email, monitoring, and backup retention, plus implementation
work where the local filesystem is insufficient. Vendor-specific deployment
commands cannot be truthful until those targets and credentials exist.

The Compose profile is the executable pilot. Cloud activation replaces
stateful containers with managed services; it does not create a second business
logic implementation.

## Reference topology

- TLS load balancer/reverse proxy exposes only web and `/api`.
- Web and API run as separate containers from immutable versioned images.
- Worker scales independently; exactly one scheduler/beat instance is active.
- Managed PostgreSQL is private, encrypted, backed up, and point-in-time
  recovery capable.
- Managed Redis is private, authenticated/TLS-enabled where supported, and
  configured with a no-eviction policy suitable for queues.
- The current report service writes to a local filesystem. A cloud deployment
  must either mount durable private storage or implement/test an
  S3-compatible adapter with encryption, lifecycle, and least privilege.
- Secrets come from the cloud secret manager at runtime.
- The cloud platform must route container logs and supply metrics/alerts.
  Audit-log export and a centralized telemetry integration are not included in
  the application release and require implementation.

Keep the API, worker, and scheduler on the same version. Never deploy a worker
whose schema expectations differ from the API.

## Build immutable images

Authenticate to the selected registry, then from the repository root:

```powershell
$registry = 'registry.example.com/gnn'
$version = '0.1.0-release.1'

docker build `
  --tag "$registry/editorial-api:$version" `
  .\apps\api

docker build `
  --file .\apps\web\Dockerfile `
  --build-arg NEXT_PUBLIC_API_BASE_URL=/api `
  --build-arg NEXT_PUBLIC_DEMO_MODE=false `
  --tag "$registry/editorial-web:$version" `
  .

docker push "$registry/editorial-api:$version"
docker push "$registry/editorial-web:$version"
```

Use a Git commit or signed release identifier instead of `latest`. Record image
digests after pushing:

```powershell
docker buildx imagetools inspect "$registry/editorial-api:$version"
docker buildx imagetools inspect "$registry/editorial-web:$version"
```

Image build success is not deployment success; run the repository verification
suite and scan the final images before promotion.

## Required configuration

At minimum provide:

- production runtime, timezone, strong session secret, secure-cookie mode, and
  approved HTTPS CORS origin;
- PostgreSQL and Redis TLS connection URLs;
- a writable `REPORT_STORAGE_PATH` on durable private storage, or a newly
  implemented/tested cloud-storage integration;
- restricted YouTube API key;
- OAuth client/secret/encryption key only when owned analytics is activated;
- SMTP only when email delivery is activated;
- deployment policy flag/timestamp, per-organization review/acceptance, and
  retention settings;
- monthly provider budgets and quota thresholds.

Do not use `NEXT_PUBLIC_*` for a secret. Prefer workload identity over static
storage credentials. Separate development, staging, and production databases,
OAuth clients, buckets, domains, and secrets.

## Migration and release order

1. Verify a current database backup/PITR checkpoint and test the migration in a
   staging copy.
2. Deploy a one-off API image as a migration job:

   ```text
   alembic upgrade head
   ```

3. Confirm `20260804_0013 (head)`, reached through the immutable
   `20260729_0001`, `20260730_0002`, then `20260730_0003`.
4. Deploy API and worker at the same version.
5. Deploy exactly one scheduler.
6. Deploy web, then switch load-balancer traffic.
7. Verify public liveness, authenticated readiness, database/Redis
   connectivity, worker/scheduler heartbeat, report storage, and a small
   idempotent collection. If owned Analytics is enabled, separately verify the
   OAuth lifecycle and a bounded manual owned-channel query.
8. Enable normal schedules only after the smoke test.

The cloud platform command wrapping the migration—for example, a Kubernetes
Job, ECS task, or provider run job—is intentionally a deployment decision. Add
the exact reviewed command to the client runbook before go-live.

## Scaling and reliability

- Scale API replicas statelessly behind the load balancer.
- Scale workers by measured queue and provider limits, not CPU alone.
- Keep one Beat scheduler or use a provider scheduler that preserves the same
  database job/idempotency boundary.
- Use distributed locks and database uniqueness even when only one worker is
  expected.
- Configure graceful termination longer than the maximum safe task shutdown
  period; jobs must be retryable after worker loss.
- Use connection pooling sized below managed database limits.
- Autoscaling must not multiply YouTube requests beyond the quota planner.
- If a later release adds an emergency discovery reserve or persisted per-job
  quota reservations, keep them global rather than per replica. Neither
  mechanism is implemented in this release.

## Network and security

Place PostgreSQL, Redis, worker, scheduler, and management endpoints in private
networks. Restrict service egress where practical to Google APIs, storage,
SMTP, and monitoring. YouTube thumbnail URLs are loaded by the user's browser,
not fetched by an application server; constrain them with the web CSP. Protect
administrative access with SSO, VPN/private access, and audited least privilege.
Enable WAF/rate limiting without treating it as a replacement for API
authorization.

Configure TLS, HSTS only after TLS is reliable, secret rotation, image
signature/provenance, vulnerability scanning, log redaction, and audit
retention before production.

## Backup, monitoring, and rollback

Enable managed PostgreSQL automated backups and point-in-time recovery. Apply
versioning/lifecycle and a separated backup to whichever durable report-storage
design is actually implemented. Redis is not the system of record. Test a
restore into an isolated environment before launch and at least quarterly.

Alert on:

- API error/latency and readiness;
- database connections/storage/replication;
- Redis memory/eviction and queue depth;
- worker and scheduler heartbeat;
- collection/report last success and stale channels;
- YouTube quota and provider budgets;
- report-storage and email failures;
- backup age and failed restore drills.

For rollback, restore the prior immutable image digests. Do not reverse a
database migration unless the exact downgrade was rehearsed. If a migration is
not backward compatible, use an expand/migrate/contract release sequence.

No cloud or full Compose runtime was exercised during the interrupted-build
handoff because the local Docker daemon was unavailable. Treat every command
above as a target-environment gate, not evidence of a completed deployment.
