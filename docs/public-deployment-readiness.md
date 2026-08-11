# Secure public deployment and YouTube review readiness

This document is a preparation checklist for the independent **Newsroom
Editorial Intelligence** prototype. It does not record a deployment, an
endorsement by a configured newsroom, or approval by Google or YouTube.

## Intended topology

```text
Internet
  -> Cloudflare proxied custom domain (HTTPS, managed DDoS, WAF, rate limits)
    -> Railway web service (only public Railway service)
      -> /api rewrite over Railway private networking
        -> FastAPI service
          -> private PostgreSQL
        -> database-backed worker/scheduler service
          -> private PostgreSQL
```

The API, worker/scheduler, and PostgreSQL must have no public Railway domain.
The web service is the only origin Cloudflare may reach. The application rate
limits are a conservative abuse backstop, not infrastructure DDoS protection.

## Deployment blockers before public access

The repository is ready to be configured, but public launch remains blocked
until the operator completes all of these external decisions and checks:

1. Create the Railway project/services and private PostgreSQL database.
2. Create a domain, add it to Cloudflare, and place the Railway web origin
   behind the proxied DNS record.
3. Set `NEXT_PUBLIC_PRIVACY_CONTACT_EMAIL` to the deployment operator's real,
   monitored privacy/security address and have the current Privacy Notice,
   Terms, and deletion procedure reviewed for the operator's jurisdiction. The
   in-app pages deliberately do not invent a legal entity, postal address, or
   configured-newsroom affiliation.
4. Select the Google Cloud project, restrict its server-side YouTube Data API
   key, document the exact use case, and submit any required YouTube API
   compliance audit. Do not change the existing project or key as part of code
   deployment preparation.
5. Provision off-service PostgreSQL backups/PITR, durable report storage, log
   monitoring, alert owners, and a tested restore/rollback procedure.
6. Run a real PostgreSQL migration and authenticated staging smoke test. The
   local verifier proves the complete migration chain on temporary SQLite but
   does not substitute for a PostgreSQL service test.
7. Run dependency, container, and secret scanning in CI and resolve findings.

## Railway services

Create these services manually from the same immutable Git commit. Do not add a
public domain to API, worker, or PostgreSQL.

### PostgreSQL

Use Railway PostgreSQL with private networking. Treat `DATABASE_URL` as a
secret. Enable the backup/PITR option appropriate to the selected plan before
storing production data. The application accepts provider-issued
`postgresql://` URLs and normalizes them to the installed psycopg v3 driver.

### API

- Dockerfile: `/apps/api/Dockerfile`
- Railway variable: `RAILWAY_DOCKERFILE_PATH=/apps/api/Dockerfile`
- Start command supplied by the image:

  ```text
  uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips $FORWARDED_ALLOW_IPS
  ```

- Liveness healthcheck: `/api/health`
- Readiness check for operator smoke tests: `/api/ready`
- No public domain.

Run migrations as a one-off release command before switching application
traffic:

```text
alembic upgrade head
alembic current
```

Do not run `--reload` or `AUTO_CREATE_SCHEMA=true` in production. The API image
uses Railway's injected `PORT`. Set `FORWARDED_ALLOW_IPS=*` only after confirming
the API has no public domain and accepts traffic exclusively from the private
web service; otherwise use the reviewed private proxy addresses.

### Database worker and scheduler

- Dockerfile: `/apps/api/Dockerfile`
- Start command:

  ```text
  python -m app.local_worker --with-scheduler
  ```

- `DATABASE_WORKER_MODE=true`
- `REDIS_URL=` (empty)
- No public domain or public port.
- Run exactly one scheduler owner. A second worker may be added later only
  after measuring load; it must run without `--with-scheduler`.

This topology deliberately uses the existing durable PostgreSQL job queue and
does not require Redis. Production validation rejects a configuration that
enables database-worker mode while also configuring Redis.

### Web entry point

- Dockerfile: `/apps/web/Dockerfile` with repository-root build context
- Railway variable: `RAILWAY_DOCKERFILE_PATH=/apps/web/Dockerfile`
- Start command supplied by the image: `node server.js`
- Healthcheck: `/login`
- Public custom domain: the single domain proxied by Cloudflare
- `API_INTERNAL_URL=http://api.railway.internal:<API_PORT>/api` using the
  actual private API port; Railway private DNS does not infer a service port.
- `NEXT_PUBLIC_API_BASE_URL=/api`
- `NEXT_PUBLIC_DEMO_MODE=false`
- `NEXT_PUBLIC_PRIVACY_CONTACT_EMAIL=<monitored public operator address>`

The web proxy rejects unexpected Host headers in production when
`PUBLIC_APP_URL` is configured. Remove the Railway-generated web domain when
the platform permits it; otherwise treat it as an origin-bypass risk, monitor
it, and keep the application Host check enabled.

## Required production variables

Use Railway secrets/references, never a committed file. This is a shape, not a
copy-paste secret set:

```dotenv
APP_ENV=production
DEMO_MODE=false
AUTO_CREATE_SCHEMA=false
DATABASE_URL=<Railway private PostgreSQL URL>
DATABASE_WORKER_MODE=true
REDIS_URL=
JWT_SECRET=<at least 32 high-entropy characters>
SESSION_COOKIE_SECURE=true
SESSION_TTL_MINUTES=480
PUBLIC_APP_URL=https://newsroom.example.com
CORS_ORIGINS=https://newsroom.example.com
TRUSTED_HOSTS=newsroom.example.com,api.railway.internal
FORWARDED_ALLOW_IPS=<reviewed private proxy addresses>
REPORT_STORAGE_PATH=/var/lib/newsroom/reports
YOUTUBE_API_KEY=<restricted server-side key>
BASIC_REPORTING_ENABLED=true
ADVANCED_DERIVED_METRICS_ENABLED=false
ADVANCED_DERIVED_INTELLIGENCE_ENABLED=false
AI_TOPIC_CLUSTERING_ENABLED=false
AI_VIDEO_CLASSIFICATION_ENABLED=false
AI_RECOMMENDATION_PHRASING_ENABLED=false
LOGIN_RATE_LIMIT_ATTEMPTS=8
LOGIN_RATE_LIMIT_IP_ATTEMPTS=32
LOGIN_RATE_LIMIT_WINDOW_SECONDS=300
LOGIN_RATE_LIMIT_LOCKOUT_SECONDS=900
SEARCH_RATE_LIMIT_PER_MINUTE=60
REPORT_RATE_LIMIT_PER_HOUR=20
PROVIDER_TRIGGER_RATE_LIMIT_PER_HOUR=10
ADMIN_WRITE_RATE_LIMIT_PER_MINUTE=60
```

Set `BOOTSTRAP_ADMIN_EMAIL` and `BOOTSTRAP_ADMIN_PASSWORD` only for the first
controlled bootstrap if needed. Remove both variables after verifying the
account and changing its password. OAuth and SMTP variables remain blank until
those optional integrations are deliberately approved and configured.

Production startup fails closed for SQLite, demo mode, insecure/default
secrets, insecure or wildcard CORS, missing/mismatched public origin and
trusted hosts, ambiguous queue topology, partial OAuth/SMTP configuration, and
AI flags that lack the recorded advanced-policy gates.

## Cloudflare configuration

Manually configure the custom domain:

1. Add the domain and create the proxied DNS record for the Railway web custom
   domain. Confirm the orange-cloud proxy is enabled.
2. Use Full (strict) HTTPS after Railway's origin certificate is valid. Redirect
   HTTP to HTTPS. Enable HSTS only after HTTPS is stable; the application emits
   HSTS only in production with an HTTPS `PUBLIC_APP_URL`.
3. Enable Cloudflare managed DDoS protection and the appropriate WAF managed
   rules. Begin new blocking rules in log/simulate mode where the plan allows.
4. Add a strict rate-limit rule for `POST /api/auth/login`, then separate rules
   for `/api/channels/*/refresh`, report generation, and unusually high `/api`
   request volume. Tune from observed legitimate newsroom traffic.
5. Restrict request body size at the edge to no more than
   `MAX_REQUEST_BODY_BYTES` and block unexpected methods.
6. Minimize origin exposure: expose only the Railway web service, remove
   generated domains where supported, never publish database/worker/API, and
   keep the production Host allowlist enabled.
7. Configure security-event and origin-health alerts. Cloudflare and Railway do
   not make the service attack-proof.

## YouTube compliance reviewer access

Do not commit or hardcode reviewer credentials. Follow
[`youtube-reviewer-walkthrough.md`](youtube-reviewer-walkthrough.md). After the
isolated reviewer workspace exists, run this interactively inside a one-off API
shell with a short, explicit UTC expiry:

```text
python -m app.cli create-reviewer --email <reviewer-email> --organization-slug <workspace-slug> --expires-at <ISO-8601-UTC-expiry>
```

The command prompts twice without putting the password in process arguments,
creates a time-limited `platform_admin` account because the current YouTube
form requires full feature access, hashes the password, and writes an operator
audit record. Its expiry is enforced on login and every authenticated request.
Use a controlled reviewer workspace; the role can perform administrative
mutations. Transmit the URL, email, and temporary password through separate
approved channels. Reset, expire, or revoke it with:

```text
python -m app.cli reset-reviewer-password --email <reviewer-email>
python -m app.cli expire-reviewer --email <reviewer-email>
python -m app.cli revoke-reviewer --email <reviewer-email>
```

Each lifecycle command is restricted to accounts created by
`create-reviewer`; expiry/revocation invalidates existing sessions.
Record who authorized access, the review ticket/reference, issue time, expiry,
and revocation time outside the password channel.

Give the reviewer:

- `https://<domain>/privacy` and `/terms` before sign-in;
- the exact Google Cloud project number/name and API client identity;
- a concise use-case walkthrough with source labels and direct YouTube links;
- evidence that advanced derived metrics, AI classification, topic clustering,
  and recommendation phrasing are disabled;
- retention/deletion details and the monitored operator contact;
- a temporary full-access test account with sample/raw permitted data, an
  enforced expiry, and a documented instruction not to mutate the controlled
  reviewer workspace.

The application does not require YouTube OAuth for public Data API collection.
Do not add OAuth solely for an audit. If optional owned-channel Analytics is
later reviewed, its user authorization, revocation, and Authorized Data access
must be demonstrated separately.

## Backup, release, and recovery

Before every production release:

1. Confirm an automated PostgreSQL backup/PITR checkpoint and its owner.
2. Restore the latest backup into an isolated non-production database and run
   integrity/application smoke checks. Test restoration at least quarterly.
3. Run `alembic upgrade head` against a staging clone, then production as a
   one-off release command before deploying the matching API/worker images.
4. Deploy API, the single worker/scheduler, and web from one Git commit. Check
   `/api/health`, `/api/ready`, login, role boundaries, a stored-data read, and
   worker/scheduler heartbeat.
5. If health fails, restore the previous immutable image commit/digest. Do not
   run an untested Alembic downgrade. Use forward repair or a rehearsed restore
   when schema rollback is required.
6. Keep backups outside the application service/volume, encrypt them, restrict
   access, monitor age/failure, and document retention/deletion.

## Final pre-launch evidence

Record, without secrets:

- Git commit and image digests;
- clean canonical verifier output;
- clean PostgreSQL migration and model-drift result;
- Cloudflare DNS/TLS/WAF/rate-limit screenshots or exported rule references;
- Railway private/public service inventory and healthcheck results;
- backup and restore-drill reference;
- YouTube project/use case/key restriction and audit state;
- published legal/contact/deletion owner;
- reviewer account creation and revocation audit references.

Official references: [Railway healthchecks](https://docs.railway.com/deployments/healthchecks),
[Railway private networking](https://docs.railway.com/private-networking),
[Cloudflare WAF rate-limiting guidance](https://developers.cloudflare.com/waf/rate-limiting-rules/best-practices/),
[YouTube API Services Developer Policies](https://developers.google.com/youtube/terms/developer-policies),
and the [YouTube compliance guide](https://developers.google.com/youtube/terms/developer-policies-guide).
Re-check them immediately before deployment because provider requirements
change.
