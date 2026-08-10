# Newsroom Editorial Intelligence API

FastAPI service for newsroom competitive-video collection, transparent analytics,
editorial recommendations, reports, alerts, and operational health. Public YouTube
collection uses only the official Data API. Browser scraping, account-session
harvesting, quota sharding, and unofficial transcript extraction are intentionally
absent.

## Data and policy boundary

- Raw public records are labelled `YouTube Public Data API`.
- First-party OAuth metrics use a separate `owned_analytics_snapshots` table and are
  labelled `GNN Authorized YouTube Analytics`.
- Manual records and synthetic demo records retain their own provenance.
- Calculations over any live YouTube API Data are disabled by default. They require
  both `ADVANCED_DERIVED_METRICS_ENABLED=true` and a documented
  `POLICY_AMENDMENT_ACCEPTED_AT` timestamp. `DEMO_MODE=true` never grants live-data
  permission.
- Public statistical snapshots default to a maximum 30-day retention. Authorized
  owned data has a separate retention setting.
- Demo data is generated only when `DEMO_MODE=true`, carries `[SYNTHETIC]` titles,
  and never represents actual channels, stories, or audience behavior.

## Native setup (PowerShell, Python 3.11)

Run these commands from the repository root:

```powershell
Set-Location apps/api
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
Copy-Item .env.example .env
```

For a credential-free synthetic workspace, set these values in `apps/api/.env`:

```dotenv
AUTO_CREATE_SCHEMA=false
DEMO_MODE=true
JWT_SECRET=replace-with-at-least-32-random-characters
```

Initialize or upgrade the database, then start the API:

```powershell
alembic upgrade head
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

The API is at `http://127.0.0.1:8000/api`, OpenAPI at
`http://127.0.0.1:8000/api/docs`, liveness at `/api/health`, and database readiness
at `/api/ready`.

Demo login when both bootstrap variables are blank:

- Email: `admin@demo.gnn.local`
- Password: `DemoPassword!123`

When `BOOTSTRAP_ADMIN_EMAIL` and `BOOTSTRAP_ADMIN_PASSWORD` are set, the
synthetic demo workspace uses those administrator credentials instead.

The demo account is created only with `DEMO_MODE=true`. For non-demo initial setup,
set both `BOOTSTRAP_ADMIN_EMAIL` and `BOOTSTRAP_ADMIN_PASSWORD`, run the migration,
and start the API once. Remove the plaintext bootstrap password from the environment
after the account exists.

Operational CLI commands use the same validated environment:

```powershell
python -m app.cli seed
python -m app.cli create-admin --email admin@example.com
python -m app.cli generate-report --organization-slug gourmet-news-network --type daily
```

`create-admin` prompts for the password without placing it in shell history.

## Worker and scheduler

Local development can use the durable database queue without Redis. Run one
explicit scheduler owner together with the local worker:

```powershell
python -m app.local_worker --with-scheduler
```

Do not run that flag in more than one local process. API and dashboard web
processes never start a scheduler. The default planner is aligned to Karachi
quarter-hours (`:00`, `:15`, `:30`, and `:45`); each organization can pause new
automatic jobs from Settings without disabling manual refresh.

Production uses Redis-backed Celery workers and exactly one Celery beat process:

```powershell
celery -A app.worker.celery_app worker --loglevel=INFO
celery -A app.worker.celery_app beat --loglevel=INFO
```

Beat plans durable database jobs; only workers execute the YouTube provider.
The schedule also includes reports, worker heartbeats, and public-snapshot
retention. Collection jobs use database idempotency keys and recoverable leases.
Standard work is deferred at the configured usable budget so the protected
reserve remains available for discovery, bounded retries, and administrator
emergencies. No request may pass the hard emergency stop.

## PostgreSQL

Models use SQLAlchemy 2 portable types and constraints. Set a PostgreSQL URL before
running migrations:

```powershell
$env:DATABASE_URL = "postgresql+psycopg://gnn:password@127.0.0.1:5432/gnn"
alembic upgrade head
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

The runtime package includes the Psycopg 3 binary driver. SQLite remains the local
development default.

## Quality checks

```powershell
ruff format --check app tests
ruff check app tests
mypy app
pytest
```

Run a clean migration check against a temporary SQLite database:

```powershell
$env:DATABASE_URL = "sqlite:///./data/migration-check.db"
alembic upgrade head
alembic current
```

## Provider behavior

- `YouTubeOfficialProvider` resolves channels once, persists the uploads playlist,
  discovers via `playlistItems.list`, and batches `videos.list`. It uses bounded
  exponential backoff and records endpoint usage.
- `DemoProvider` is deterministic and refuses to run outside demo mode.
- `ManualImportProvider` accepts validated JSON or UTF-8 CSV as a contingency.
- `YouTubeOwnedAnalyticsProvider` is a credential-gated stub. OAuth state and cookie
  checks are implemented, while token exchange is deliberately returned as
  `501 oauth_exchange_not_implemented` until encrypted token lifecycle and client
  authorization are production-reviewed.

CSV imports are limited to 5 MiB. Required columns are
`youtube_video_id,channel_youtube_id,channel_name,title,published_at,view_count`.
Optional columns are `like_count,comment_count,description,duration_seconds,tags`;
use `|` between tags. CSV exports escape spreadsheet-formula prefixes.

## Important limitations

- YouTube's Data API does not expose a definitive Shorts flag; non-live uploads
  remain `standard` unless a reliable permitted signal is added.
- Public competitor impressions, CTR, retention, watch time, unique viewers,
  revenue, traffic sources, and demographics are never claimed.
- The predictive model registry is present, but training remains honestly blocked
  until a sufficient time-split, policy-permitted dataset exists.
- PDF rendering and encrypted OAuth token exchange are not enabled in this backend
  phase. Reports provide responsive/printable HTML and CSV.
- SMTP delivery is attempted only when explicit SMTP credentials are configured.
