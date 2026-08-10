# Local single-machine deployment

## Supported profile

The low-cost deployment is Docker Compose on one always-on Linux host, or
Docker Desktop/WSL2 on Windows. It runs Caddy, Next.js, FastAPI, Celery worker,
Celery scheduler, PostgreSQL, Redis, local report storage, and an optional
nightly backup service. PostgreSQL is authoritative; SQLite is only a
zero-service development adapter.

The credential-free pilot runs with `DEMO_MODE=true`. Container bootstrap then
creates visibly synthetic fixtures idempotently; `python -m app.cli seed-demo`
is an explicit idempotent rerun, not a required second startup step. This
validates product workflow; it does not validate live YouTube, owned-channel
OAuth, SMTP, or production model behavior.

## Local automated collection

For a non-Compose development run, start the durable worker from `apps/api`
with scheduler ownership enabled:

```powershell
python -m app.local_worker --with-scheduler
```

Only one such local process should use `--with-scheduler`. Dashboard and API
web processes never start schedulers. By default, planning runs every 15
minutes on `Asia/Karachi` quarter-hour boundaries (`:00`, `:15`, `:30`, and
`:45`). The Settings toggle can pause new scheduled jobs while keeping manual
refresh available. The worker can also run one polling cycle with `--once`;
`--poll-seconds` controls worker polling. The optional
`--scheduler-interval-seconds` override is for diagnostics and intentionally
bypasses wall-clock alignment. Planned jobs are durable database records, so
queued work survives a process restart and jobs with expired database leases
can be recovered.

The production equivalent remains exactly one Celery beat instance plus one or
more Celery workers. Beat only plans durable database jobs; the workers claim
them and make YouTube provider calls.

## Existing-repository development processes

The current Windows development profile uses the root `.env` for FastAPI and
the local worker. From `apps/api`, run migrations and start the API:

```powershell
..\..\.venv\Scripts\python.exe -m alembic upgrade head
..\..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In this topology, the durable database worker is the queue consumer. If a
Redis URL is present but Redis is unavailable, `/api/ready` remains ready only
while a current healthy `database-local-worker` heartbeat exists; Redis is
still reported as unavailable rather than being presented as healthy.

In a second `apps/api` terminal, run exactly one local worker with scheduler
ownership:

```powershell
..\..\.venv\Scripts\python.exe -m app.local_worker --with-scheduler
```

In a repository-root terminal, make the non-secret frontend runtime values
explicit and start Next.js:

```powershell
$env:API_INTERNAL_URL='http://127.0.0.1:8000/api'
$env:NEXT_PUBLIC_API_BASE_URL='/api'
$env:NEXT_PUBLIC_DEMO_MODE='false'
npm.cmd run dev
```

Open `http://127.0.0.1:3000`. Do not place the YouTube key in a command, URL,
log, screenshot, or committed file. The API reads it from the ignored root
`.env` only when public collection runs.

An administrator can run a controlled collection for all active channels from
`apps/api` with `python -m app.cli collect`, or leave discovery to the single
scheduler owner. Confirm the configured quota reserve and absence of another
worker before a live smoke run. The currently recorded next roadmap milestone
must still add and verify the one-time 24-hour-only bootstrap/reset semantics;
do not assume the legacy collector has performed that reset.

Basic reports require no provider credential at generation time. In the web
application open **Reports**, use **Generate daily report**, or expand
**Configure report** for a custom UTC window or broadcast slot. The API/CLI
equivalent is:

```powershell
..\..\.venv\Scripts\python.exe -m app.cli generate-report --type daily
```

The persisted snapshot, print view, and normalized CSV all use stored data and
consume zero YouTube quota. SMTP is required only for the later delivery step.

## Host requirements

- 64-bit host with hardware supported by current Docker Engine/Desktop.
- Docker Engine with Compose v2, or current Docker Desktop with WSL2.
- At least 4 GB available RAM, 2 CPU cores, and 20 GB free disk for a pilot.
- Reliable time synchronization and the `Asia/Karachi` timezone configured.
- Port 8080 available to the local/private network.
- A separate external or network backup destination before production.
- A UPS is strongly recommended for an always-on workstation.

On Linux, enable Docker at boot:

```bash
sudo systemctl enable --now docker
docker version
docker compose version
timedatectl status
```

On Windows, enable Docker Desktop startup and WSL integration, then run all
repository commands from one PowerShell environment. Do not alternate between
Windows and WSL Docker contexts for the same stack.

## First credential-free start

From the repository root:

```powershell
Copy-Item .env.example .env
```

Generate a session/JWT secret:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Generate a separate Fernet token-encryption key only when OAuth is enabled:

```powershell
python -c "import base64,secrets; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())"
```

Edit `.env` and replace every `CHANGE_ME` value. `POSTGRES_PASSWORD` is the
literal database password. `POSTGRES_PASSWORD_URLENCODED` must contain the same
password with URL-reserved characters percent-encoded for the SQLAlchemy URL.
For local evaluation retain:

```dotenv
DEMO_MODE=true
SESSION_COOKIE_SECURE=false
```

Start and inspect the pilot:

```powershell
docker compose up -d --build
docker compose ps
docker compose logs --tail 100 api worker scheduler
Invoke-RestMethod -Uri 'http://localhost:8080/api/health'
```

Open `http://localhost:8080` and sign in with the bootstrap administrator from
`.env`. Use a unique generated password before first startup. A signed-in local
user can rotate it under **Settings → Account password**; success revokes every
existing session and requires a new sign-in. After the first administrator is
established and the password is rotated, remove bootstrap credentials from the
runtime environment. Stop without deleting data:

```powershell
docker compose down
```

Never use `docker compose down --volumes` as routine maintenance; it deletes
the database, queue persistence, report artifacts, and proxy state.

If a local user is locked out, an operator can reset the password without
placing it on the command line:

```powershell
docker compose exec -it api python -m app.cli reset-password --email user@example.com
```

The interactive command confirms the replacement and revokes all existing
sessions for the account.

## Production preparation

Before serving real editorial data:

1. Set the runtime to production, use unique high-entropy secrets, disable demo
   mode, do not run `seed-demo`, and remove bootstrap credentials after the
   first administrator exists.
2. Configure a restricted YouTube API key. Configure OAuth only if the channel owner has
   approved the scopes, redirect URI, and channel authorization.
3. Keep advanced live-derived metrics and every AI gate disabled unless there is an approved
   policy basis. Activation requires
   `ADVANCED_DERIVED_METRICS_ENABLED=true`, a valid
   `POLICY_AMENDMENT_ACCEPTED_AT`, and a per-organization reviewed policy
   reference plus administrator acceptance recorded in Settings.
   Even with approval, keep the feature disabled until the remaining
   filter-membership and local-artifact retraction gaps documented in
   `compliance.md` are closed and tested.
4. Configure retention, report time, quota thresholds, monthly budgets, and a
   host path on a different disk or backed-up mount:

   ```dotenv
   APP_ENV=production
   DEMO_MODE=false
   SESSION_COOKIE_SECURE=true
   CORS_ORIGINS=https://newsroom.example.com
   PUBLIC_APP_URL=https://newsroom.example.com
   TRUSTED_HOSTS=newsroom.example.com
   REPORT_STORAGE_PATH=/var/lib/newsroom/reports
   BACKUP_HOST_PATH=/srv/newsroom-backups
   BACKUP_RETENTION_DAYS=14
   ```

5. Configure SMTP only if tested delivery is required. Empty SMTP settings
   must remain visibly disabled.
6. Arrange HTTPS before setting secure cookies. The repository Caddy profile
   listens on HTTP port 8080 and has automatic HTTPS disabled; production must
   put a correctly configured TLS proxy/private HTTPS service in front of it
   or deploy a reviewed TLS-enabled Caddy configuration.
7. Use Tailscale or another private network for administration. Do not publish
   PostgreSQL, Redis, Docker, or administration ports.

Production configuration validation also requires PostgreSQL, explicit
HTTPS CORS origins, local report storage, a secure cookie, and no placeholder
secrets. It requires either Redis/Celery or the explicitly enabled database-worker
topology described in `public-deployment-readiness.md`. If any OAuth value is set, client ID, client secret, and a valid Fernet
`TOKEN_ENCRYPTION_KEY` must be set together and the redirect URI must use
HTTPS.

Render and start the production profile:

```powershell
docker compose config --quiet
docker compose --profile production up -d --build
docker compose exec api alembic current
docker compose ps
```

The API container applies migrations and bootstraps configuration before
serving. A release is not healthy until API, web, proxy, worker, scheduler,
PostgreSQL, Redis, and backup telemetry are recent.

The migration chain is immutable: `20260729_0001` creates the original schema,
`20260730_0002` widens large counters and makes sign-in email globally unique,
`20260730_0003` adds session revocation, OAuth authorization-review time, and
bounded alert-cooldown indexing; later revisions add durable collection,
event/program/classification/review evidence; `20260804_0011` adds the
stored-report workflow; and revisions `0012` and `0013` add the platform-admin
boundary and normalized search fields. The preceding `alembic current` command
must report `20260804_0013 (head)`.

## Automatic restart

Compose services use `restart: unless-stopped`; Docker itself must start after
reboot. For a Linux host where the repository is installed at
`/opt/gnn-editorial-intelligence`, create a systemd unit containing:

```ini
[Unit]
Description=Newsroom Editorial Intelligence
Requires=docker.service
After=docker.service network-online.target
Wants=network-online.target

[Service]
Type=oneshot
RemainAfterExit=yes
WorkingDirectory=/opt/gnn-editorial-intelligence
ExecStart=/usr/bin/docker compose --profile production up -d
ExecStop=/usr/bin/docker compose stop
TimeoutStartSec=0

[Install]
WantedBy=multi-user.target
```

Then enable it:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now gnn-editorial.service
sudo systemctl status gnn-editorial.service
```

Use the actual Compose plugin path returned by `command -v docker`; do not copy
the unit blindly if Docker is installed elsewhere. On Windows, Docker Desktop
startup plus Compose restart policies is the supported pilot approach. A
machine that requires an interactive login after every reboot is not yet an
unattended production host.

## Monitoring

Daily checks:

```powershell
docker compose ps
docker compose logs --since 24h api worker scheduler backup
docker system df
Get-ChildItem -LiteralPath .\backups -File |
  Sort-Object LastWriteTime -Descending |
  Select-Object -First 5 Name,Length,LastWriteTime
```

Alert on disk usage, missing backup, stale collector/report success, worker or
scheduler heartbeat, queue depth, provider errors, and quota degradation.
Absence of telemetry is unknown, not operational.

The Docker daemon was unavailable in the implementation handoff environment,
so the complete Compose runtime and health-check sequence has not yet been
executed there. Run and record it on the intended host before relying on
restart, scheduler, or backup behavior.

## Safe update and rollback

1. Create and verify a database backup and record the current image IDs and
   Git revision.
2. Run `.\scripts\verify.ps1` and `docker compose config --quiet`.
3. Build candidate images before stopping the current stack.
4. Review migrations; apply forward migrations once.
5. Deploy with `docker compose --profile production up -d --build`.
6. Verify health, a read-only dashboard query, worker/scheduler heartbeat,
   backup service, and one small idempotent collection.
7. On application failure, restore the prior image tags and run
   `docker compose --profile production up -d`. Do not downgrade the database
   unless that exact down-migration was tested. In particular, revision
   `20260730_0003` cannot restore permanent alert-fingerprint uniqueness after
   cooldown-era duplicate fingerprints exist until those rows are reviewed and
   consolidated. `20260731_0005` aligns existing channel cadence values to 15
   minutes. Downgrading `20260730_0004` also removes scheduler leases and
   detailed quota-request history, so rehearse that downgrade only on a restored
   staging copy.

See `backup-and-restore.md` before production and `troubleshooting.md` for
incident commands.

The verification script's clean migration check uses SQLite to detect migration
drift. Rehearse the same immutable revisions against a restored PostgreSQL
staging copy before production, then run dependency/container scans and a
backup restore drill.
