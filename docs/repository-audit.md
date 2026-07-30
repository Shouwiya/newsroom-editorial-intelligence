# Repository audit

Audited: 2026-07-30  
Workspace: `D:\Omar version of gormet news`

## Starting point

The supplied workspace was initially empty and was not a Git repository. There
was no prior source, schema, deployment metadata, or user-authored history to
preserve. The current repository is therefore a greenfield implementation, not
a migration of an earlier application.

The workspace still has no Git metadata. Release operators must establish a
versioned source-control baseline and record the exact commit/image digests
before treating a deployment as reproducible.

## Implemented conventions

- Monorepo with `apps/web` (Next.js/TypeScript) and `apps/api`
  (FastAPI/Python).
- npm workspaces with committed lockfiles; Python dependencies are declared and
  constrained in `apps/api/pyproject.toml`.
- PostgreSQL in production; SQLite is an intentionally limited zero-service
  development and test adapter.
- Redis/Celery for production scheduling, distributed collection locking, and
  background execution.
- Alembic exclusively owns deployed schema changes. Immutable revision
  `20260729_0001` creates the original schema and `20260730_0002` hardens large
  counters and globally unique sign-in emails. `20260730_0003` adds
  session-version revocation, OAuth authorization-review timestamps, and
  bounded alert-cooldown indexing.
- HTTP APIs are rooted at `/api`; list endpoints use bounded limits and cursor
  pagination where implemented.
- Synthetic records are available only when `DEMO_MODE=true` and carry
  `Synthetic Demo Data` provenance.
- Docker Compose is the supported single-machine profile; reports are written
  to the configured local filesystem.

## Interrupted-build reconciliation

The continuation audit rechecked the implementation rather than assuming every
scaffolded provider was active. In particular:

- Official public collection uses a last-seen-video high-water cursor, bounded
  newest-first playlist traversal, batched video details, and age-tier refresh
  selection. It still refreshes channel metadata with `channels.list` on every
  collection cycle.
- Organization-scoped YouTube OAuth connect, callback, encrypted token storage,
  refresh, status, revoke, disconnect, and enforced authorization-review paths
  are implemented.
- Signed-in local users can change their password in Settings; administrators
  can reset another same-organization local account through the API, and an
  interactive operator CLI supports lockout recovery. Password, role, and
  account-status changes revoke existing sessions through a database-checked
  session version.
- Owned Analytics collection is an explicit bounded manual trigger at
  `POST /api/owned-analytics/collect`; it is not part of the scheduled public
  collector. The query is limited to 28 completed days and 50 recent locally
  known videos per active owned channel. It does not collect impressions or
  impression CTR.
- New live YouTube-derived metric generation and direct per-video presentation
  require both deployment-level policy configuration and a per-organization
  reviewed reference/administrator acceptance record. Video ordering/filtering
  plus recommendation/topic/alert/outcome/report presentation now follow that
  organization gate. A remaining read-side gap permits list-filter membership
  inference for some redacted rows, and API revocation does not delete local
  report artifact files; see `compliance.md`.
- HTML and CSV report artifacts use local filesystem storage only. Cloud object
  storage remains a deployment design requirement, not an included adapter.

## Verification boundary

The repository verification script covers dependency consistency, web
lint/typecheck/unit/build, API format/lint/typecheck/tests, a clean SQLite
Alembic upgrade plus drift check, Compose rendering, and browser smoke tests.
Production activation still requires a PostgreSQL migration rehearsal, a
credentialed Google smoke test, SMTP testing if enabled, and a backup restore
drill.

A fresh one-off `pip-audit` on 2026-07-30 reported no known vulnerabilities in
resolved Python dependencies; it skipped the local unpublished application
package because that package is not available from PyPI. The repeatable
verification script still needs a pinned Python vulnerability scan in CI.

The immutable `20260730_0003` migration was exercised as a clean upgrade,
checked for schema drift, downgraded to `20260730_0002`, and re-upgraded
successfully. Production still requires the same rehearsal against a
PostgreSQL staging restore.

The Docker CLI was present during this audit, but the Docker daemon was
unavailable. Compose runtime startup, service health checks, worker/scheduler
execution, and the backup loop therefore remain unverified in this handoff
environment. This exception must remain visible until the stack passes on the
target host.

Live provider behavior also cannot be validated without GNN-controlled Google
credentials and consent. Privacy Policy and Terms content remains placeholder
material pending counsel approval.
