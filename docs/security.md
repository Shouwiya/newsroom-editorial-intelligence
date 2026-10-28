# Security

## Security boundary

The reverse proxy is the only publicly reachable service. PostgreSQL, Redis,
worker, scheduler, Docker, and administrative service ports remain private.
The browser never receives Google API keys, OAuth refresh tokens, database
credentials, SMTP credentials, storage secrets, session signing keys, or token
encryption keys.

The pilot provides the control paths and credential-free security tests. A
production release additionally requires organization-specific secrets, TLS,
access review, dependency scans, backup/restore testing, and an operator
incident process.

## Authentication and authorization

- Production authentication uses signed JWTs in secure, HTTP-only, same-site
  cookies with expiry. Each token carries a user session version that the API
  checks against the database on every authenticated request. Password,
  role, or account-status changes increment that version and invalidate every
  older token for the account.
- Logout clears the caller's cookies and increments the account session version
  when the presented session is valid, immediately invalidating copied tokens
  from that session generation. Password, role, status, reset, and logout
  revocation all use the same server-side version check.
- Local passwords use PBKDF2-SHA256 with a per-password random salt and 600,000
  iterations.
- State-changing browser requests require CSRF protection. OAuth uses a signed,
  expiring, organization/user-bound state value plus a matching HTTP-only
  cookie. PKCE is not implemented by this server-side web-client flow.
- Login uses configurable account and client-IP failure windows with temporary
  lockout. Video search, report work, provider triggers, and sensitive
  administrative writes have configurable per-process rate limits. These are
  conservative abuse controls, not shared distributed enforcement or DDoS
  protection; Cloudflare rate limiting remains required at the public edge.
- Public invitation inspection/acceptance share a per-client limit of 30 requests
  per minute (`INVITATION_RATE_LIMIT_PER_MINUTE`). Invitation creation/revocation
  use the administrative-write limit. These limits do not replace the edge limiter.
- The API re-checks active user, role, organization, and object ownership on
  every request.
- Administrator, executive, editor, analyst, and viewer permissions have unit
  and integration tests. UI visibility is not a permission boundary.
- Bootstrap credentials must be unique/high-entropy from first use and removed
  from runtime configuration after the administrator row is established.
- Every signed-in local user can change their password in Settings by supplying
  the current password and a confirmed replacement of 12–1,024 characters.
  The replacement must differ from the stored password; success revokes all
  sessions, clears browser cookies, and requires reauthentication.
- An administrator can reset a different same-organization local account with
  `POST /api/users/{user_id}/reset-password`. Operators can recover a locked
  local account with the interactive
  `python -m app.cli reset-password --email ...` command, which avoids putting
  the password on the command line. Both paths revoke existing sessions.
  There is no email/forgot-password flow or administrator reset UI, and
  identity-provider accounts must be recovered through their provider.

## Secrets and encryption

Secrets are read from environment variables or a production secret manager,
validated at startup, redacted from structured logs, and excluded from error
responses. `.env` is local-only and must never be committed.

OAuth refresh tokens are encrypted with an application key separate from the
database. Rotating that key requires an explicit re-encryption procedure;
losing it requires users to authorize again. API keys are restricted by API,
application/network controls where supported, and least privilege. Revenue
scopes are not requested by default.

Changing session or token-encryption keys may invalidate sessions or OAuth
tokens. Back up and rotate deliberately; do not rotate them casually during an
application rollback.

## Request and data safety

- Pydantic schemas validate input; SQLAlchemy parameterization protects database
  queries; output is escaped by the web framework.
- The API process buffers and counts each HTTP request body before route
  parsing, rejects bodies above `MAX_REQUEST_BODY_BYTES` (10,485,760 bytes by
  default) with 413, and rejects malformed or conflicting `Content-Length`
  with 400. This also bounds chunked requests without that header. The included
  Caddy `/api/*` route has a matching `10MiB` edge limit; replacement proxies
  must retain a reviewed limit.
- Cursor, sort, and filter fields use allowlists.
- CSV imports enforce an allowlisted MIME declaration, a 5 MiB read limit,
  UTF-8 decoding, required schema, typed integer/timestamp validation, and the
  same 10,000-row payload maximum as JSON imports. Manual-import tags are
  stripped, limited to 100 per row, and constrained to 1–100 characters each.
  Imports do not inspect a file signature.
- The release displays allowlisted YouTube-hosted thumbnail URLs in the web UI
  but does not contain a server-side thumbnail download/OCR pipeline.
- Competitor audiovisual files and unofficial captions are not fetched.
- Report HTML escapes evidence inserted into its fixed template; CSV protects
  against spreadsheet formula injection.
- Error responses contain stable codes, safe messages, field errors, and a
  correlation ID—not stack traces or provider payloads.

## Browser and network controls

Web responses set a nonce-based Content Security Policy; API responses
set `X-Content-Type-Options`, clickjacking, referrer, and permissions-policy
headers. Production responses also set restrictive API CSP, cross-origin
isolation headers, and HSTS after startup validation confirms an HTTPS public
origin and secure cookies. Production CORS and trusted-host validation require
explicit values and reject wildcard or local-only host configuration.

Remote administration uses a private network such as Tailscale. Do not publish
PostgreSQL, Redis, Docker, or an unauthenticated health detail endpoint to the
internet. `/api/health` is an unauthenticated process-liveness probe and
`/api/ready` exposes only `ready`/`unavailable` state for database and Redis so
an orchestrator can gate traffic. `/api/system/status` requires authentication
for detailed telemetry. Restrict even the two minimal probe paths at the edge
when deployment policy does not permit public health signals.

## Audit and logging

Structured logs contain timestamp, severity, service, job/correlation IDs,
safe target IDs, endpoint, retry, quota, duration, and error code. They never
contain secrets, authorization headers, cookies, OAuth codes/tokens, uploaded
file contents, or full unsafe provider responses.

Audit records cover password/user changes, roles, credentials/provider state,
compliance acceptance, model activation, recommendation workflow, collection,
and report delivery. No audit-log browsing/export API or automated audit
retention job is included; production database access and retention/export
policy must be explicitly assigned.

OAuth disconnect is audited and revokes/deletes the encrypted credential. It
does not automatically delete previously collected owned Analytics snapshots;
the production deletion procedure must cover those records explicitly.

## Production release checks

From the repository root, run the supported project checks and image build:

```powershell
npm audit --omit=dev
.\scripts\verify.ps1
docker compose build
docker compose config
```

The verification script runs npm audits on both the workspace and standalone
Docker lockfiles, including development dependencies, plus `pip check` and
`pip-audit`. Install `apps/api[dev,security]` in a fresh Python environment first;
`scripts/verify.ps1 -ApiPython <path-to-python>` selects that environment. CI also
runs these dependency scans. The local unpublished project has no advisory
database entry; its source requires the separate application review/tests.
The verifier does not itself run a secret scanner or container scanner.
Also run a secret scan, authenticated
authorization tests, CSRF/OAuth-state tests, file-abuse tests, final-image
inspection, and a staging backup restore. Security findings require triage;
blindly applying dependency upgrades in production is not an acceptable
remediation procedure.

## Credential and production gates

Live public collection requires a restricted Google API key. Owned analytics
requires OAuth credentials and channel-owner authorization. SMTP, monitoring, cloud
hosting, DNS/TLS, and off-site backups each require their own credentials and
operational owner. Hosted-model calls and object storage additionally require
adapters that are not present in this release. Missing optional credentials
must produce a clear disabled/not-configured state.

Production startup rejects demo mode, automatic schema creation, SQLite, an ambiguous or missing queue topology/report storage,
insecure cookies, placeholder/short secrets, wildcard or non-HTTPS CORS,
partial OAuth configuration, non-HTTPS OAuth redirects, an incomplete SMTP
host/sender or username/password pair, and configured SMTP without TLS. SMTP
STARTTLS uses the platform's verified default certificate context. The Docker
daemon was unavailable in the handoff environment, so these controls still
require a full target-host Compose and TLS verification.

If a secret may have leaked: disable the affected provider, revoke and rotate
the credential, invalidate relevant sessions, inspect audit/log destinations,
determine exposure scope, restore service with the replacement secret, and
record the incident. Never paste the suspected secret into a ticket or chat.
