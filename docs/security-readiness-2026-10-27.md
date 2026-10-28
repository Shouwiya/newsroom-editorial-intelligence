# Pre-deployment security pass — 27 October 2026

## Scope and limits

This is a repository review and disposable-database regression pass, not a
penetration-test certificate or a guarantee that every function is secure.
The supplied checklist is adapted to FastAPI/SQLAlchemy/PostgreSQL, not Supabase.
No production database, Google credentials, cloud account, DNS or TLS configuration
was changed. Existing unfinished program setup and unrelated work were preserved.
No UI redesign, classifier changes, deployment, commit or push is included.

## Remediation

- Next.js / eslint-config-next 16.2.12 -> 16.4.3; sharp override 0.35.3 -> 0.35.5;
  Vitest 4.1.10 -> 4.1.12. Updated affected transitive packages in BOTH npm locks
  because Docker installs from `apps/web/package-lock.json`, while CI uses the root.
- Python minimums: cryptography 50.0.2, PyJWT 2.15.1, httpx2 2.12, setuptools 84.1.
  SQLAlchemy is bounded below 2.1: its changed generic typing failed the existing
  application typecheck; patched 2.0.55 passes without changing query behavior.
  Tested a clean Python 3.11 environment; existing `.venv` and retrieval environments
  were not upgraded and must not be mistaken for the patched deployment environment.
- Added test-only numpy/scikit-learn dependencies so a fresh dev install can collect
  and run metadata classifier tests without downloading the optional embedding models.
- Added pinned `pip-audit` security extra and npm/Python audits to CI/verifier.
  Added an explicit verifier Python path and bounded frontend test concurrency.
- `rate_limits.py` now covers public invitation inspect/accept and admin invitation
  writes. Existing token digest, expiry, single-use, tenant and CSRF rules are retained.
- `config.py` rejects automatic schema creation in production: deploy through reviewed
  migrations instead. Local disposable test/demo schema creation still works.
- `observability.py` also redacts provider `?key=`, OAuth `?code=`, token query values
  and URL user/password credentials in messages/exceptions.
- `test_deployment_security.py` audits the mounted API route dependency inventory:
  explicitly allowlisted public routes only; all other API routes require current-user
  authentication; session mutation routes require CSRF. This checks dependency wiring,
  not a substitute for tenant/object authorization integration tests.

## Checklist evidence and boundaries

| Area | Repository evidence | Finding / remaining boundary |
| --- | --- | --- |
| Database access | `app/security.py`, tenant-scoped API/services, `test_tenant_integrity.py`, `test_rbac.py`, `test_program_registry.py`, `test_team_management.py` | No PostgreSQL RLS policies were found. Authorization is application-enforced; database must remain private. Do not expose this schema through a direct browser DB API. Live DB grants were not inspected. |
| Authentication | `app/api/auth.py`, `app/security.py`, `test_auth_security.py` | Password hashing, generic failed login, throttling, secure production cookies, session-version revocation and role checks exist. No MFA added; MFA at the hosting/provider accounts remains an operator requirement. |
| Invitations / races | `app/api/invitations.py`, `app/services/invitations.py`, `test_team_management.py` | Random token stored as digest; transactional single-use and concurrent acceptance tests. New rate limits cover anonymous endpoints. PostgreSQL race behavior still needs target-stack verification, not only SQLite tests. |
| Input / injection | `app/schemas.py`, `request_limits.py`, `test_transport_hardening.py`, report services | Parameterized ORM, strict schemas and bounded requests/imports. Static `SELECT 1` is the raw SQL found in app code. No NoSQL or SECURITY DEFINER procedures found. HTML report values escaped; CSV formula escaping exists. |
| Browser | `apps/web/src/proxy.ts`, `next.config.ts`, `src/lib/navigation.ts`, `src/lib/theme.ts`, `proxy.test.ts` | Nonce CSP, safe redirects, frame restrictions and other headers. Theme bootstrap is the app's raw HTML/script insertion; input is a fixed theme choice. Local storage holds display preferences, not session tokens. Final HTTPS origin/CSP needs browser QA on host. |
| Files / URLs | Logo validator in `schemas.py`, provider/OAuth modules | Logos accept bounded PNG/JPEG/WebP data with signature checks, not arbitrary server-fetched URLs. Provider endpoints are fixed Google HTTPS URLs. No audiovisual scraping added. |
| Secrets / logs | `.gitignore`, `observability.py`, env-driven config | Tracked-file key-pattern scan and Gitleaks 8.30.1 working-diff scan found no leaks. Gitleaks history scan covered 57 commits and reported six findings: two metric identifiers and four occurrences of historical CI test encryption configuration. Those CI jobs explicitly use test/demo SQLite; whether anyone reused their values outside CI cannot be established here. Previously exposed keys must still be confirmed revoked by the operator. |
| Infrastructure | `compose.yaml`, `infra/Caddyfile`, Dockerfiles, `test_deployment_security.py` | Containers use non-root app users; DB/Redis have no published host ports. Bundled Caddy is HTTP-only and assumes upstream TLS. Docker daemon unavailable here: no image build/runtime, image-vulnerability scan, firewall, certificate, encrypted-disk or restore verification. |
| Privacy / YouTube | `test_reviewer_readiness.py`, `test_youtube_retention.py`, `test_preapproval_youtube_gate.py`, `services/retention.py` | Existing consent, deletion/retention and derived-feature gates retained. This is not GDPR/CCPA legal certification or YouTube approval. Data-deletion page remains an operator-mediated request, not an automatic web deletion service. |
| ML / beta | `ai_beta_web.py`, `upload_ml/inference.py` | Synthetic AI beta is separate, loopback-only, with local demo credentials. Do not publish its launcher. Joblib artifacts must be trusted local artifacts: checksum is integrity checking, not proof that an untrusted model is safe. |

## Hosting gates still required

1. Use a fresh patched deployment environment and rerun audits on the actual image.
   The untracked `pnpm-lock.yaml` predates this pass and is not maintained by the npm
   workflow. Explicitly select npm/root `package-lock.json` in hosting; do not silently
   deploy using that stale pnpm lockfile.
2. Choose the real HTTPS origin and configure frontend/backend hosts, same-origin
   `/api` proxy, secure cookies, CORS, HSTS and the correct trusted proxy chain.
   Set `APP_ENV=production`, `DEMO_MODE=false`, `AUTO_CREATE_SCHEMA=false` and unique
   secrets. Verify health probes work with production trusted-host restrictions.
3. Private PostgreSQL/queue; least-privilege runtime DB credentials; controlled
   migration credentials; encrypted backups off-host and an actual restore drill.
4. Configure distributed/edge abuse controls and trusted forwarding. Current limiters
   are per-process and selected-route only, not a global DDoS defence. Avoid many
   workers without a shared edge limit. Monitor memory/resource use under hostile load.
5. Review the historical CI-key findings for possible reuse, hosting/team permissions,
   MFA, expired reviewer accounts, incident/rotation procedure and retention jobs.
   Secret scanning cannot inspect other people's chats, cloud secret stores or copies
   outside this repository. No history rewriting or blanket finding suppression was done.
6. Run authenticated staging browser/DAST checks (OWASP ZAP was not run here), inspect
   deployed headers/cookies and capture the reviewer walkthrough. Keep experimental
   AI separate and disclose planned features to YouTube rather than enabling them.

## Verification

Verification continued on 28 October 2026. All database tests used disposable
databases; the permanent SQLite database and its migration state were not changed.

- Backend: 359 tests passed, including optional FAISS tests, with no skips.
- Frontend: 259 unit tests passed across 38 files.
- Production Next.js build, typecheck, lint, Ruff and mypy passed.
- Fresh-database migrations and migration drift check passed; Compose configuration
  validated. Docker daemon unavailable, so container builds/runtime were not tested.
- Both npm lockfile audits reported zero vulnerabilities; clean-environment Python
  `pip check` and `pip-audit` passed. The unpublished local project is not an advisory
  registry package and was reviewed separately.
- The canonical verifier reached its final E2E stage but failed a theme test: the
  test sampled an intermediate CSS transition colour. It now waits for the surface's
  animations to settle before capturing its expected colour; no assertion was removed.
  Its focused rerun passed at 2549/1440/768/360px (one duplicate mobile-project case
  intentionally skipped by the existing test matrix).
- Full production-build E2E rerun: **36 passed, 16 intentionally skipped, zero
  failures** (4.4 minutes). Skips are existing duplicate mobile-project exclusions;
  the desktop project itself exercises explicit phone/tablet viewport matrices.
  Lint and typecheck also passed again after the test-only correction.
- Canonical run status: all stages before E2E passed; its original E2E invocation
  failed as documented above. The complete E2E stage then passed independently.
  The entire verifier was not rerun end-to-end after that test-only correction.

A clean dependency scan means no known advisories reported for that scanned
dependency set at that time, not that the whole system is vulnerability-free.
See the history-scan findings above; that scan is not being represented as clean.
