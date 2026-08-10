# Deployment overview

For the current intended Railway private-network + Cloudflare public-edge
architecture, use [public deployment readiness](public-deployment-readiness.md).
No cloud resource has been created by this repository work.

The supported single-host production command is:

```powershell
Copy-Item .env.example .env
# edit .env and replace every CHANGE_ME value
# set POSTGRES_PASSWORD_URLENCODED to the percent-encoded form of POSTGRES_PASSWORD
docker compose --profile production up -d --build
docker compose ps
```

Run migrations with:

```powershell
docker compose exec api alembic upgrade head
docker compose exec api alembic current
```

The immutable migration chain begins at `20260729_0001` and currently ends at
`20260804_0013`; `current` must report `20260804_0013 (head)`. Rehearse it
against a PostgreSQL staging restore before production.

The production profile contains reverse proxy, web, API, Celery worker,
scheduler, PostgreSQL, Redis, persistent volumes, health checks, restart
policies, and bounded JSON log rotation. Only the reverse proxy should be
published. Do not expose PostgreSQL, Redis, API administration, or Docker
directly to the internet. Use a private network such as Tailscale for remote
administration and terminate TLS at the proxy.

Production configuration rejects demo mode, SQLite, a missing or ambiguous queue/report
storage, insecure cookies, placeholder/short secrets, wildcard/non-HTTPS CORS,
partial OAuth credentials, and HTTP OAuth redirects. Reports use local
filesystem storage only. The Docker daemon was unavailable in the handoff
environment, so Compose runtime health remains a target-host verification gate.

The low-cost and cloud-ready procedures, backup/restore commands, auto-start,
rollback, resource monitoring, and Windows/WSL guidance are detailed in
`local-deployment.md` and `cloud-deployment.md`.
