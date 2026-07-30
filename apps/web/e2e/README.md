# Browser end-to-end tests

`npm run test:e2e` is self-contained by default. Playwright starts:

- a FastAPI process on `127.0.0.1:4310`;
- a production-built Next.js process on `127.0.0.1:4311`;
- a fresh in-memory SQLite database.

The API is forced into `APP_ENV=test` and `DEMO_MODE=true`. YouTube, OAuth, SMTP,
Redis, and advanced live-data derivation are disabled. The database contains only
deterministic synthetic records and disappears with the managed API process. Reports
remain in that in-memory database, so the suite leaves no database, report, or secret
files behind.
The managed ports can be changed with `E2E_API_PORT` and `E2E_WEB_PORT`.

The desktop project covers login, dashboard/data access, the evidence-backed
recommendation decision flow, report generation/view/print provenance, and
administrator channel pause/resume/refresh. The mobile project preserves the
non-mutating smoke and security checks.

To test an already-running deployment, set `PLAYWRIGHT_BASE_URL`. Authenticated smoke
requires `E2E_EMAIL` and `E2E_PASSWORD`. Mutating operational tests remain skipped
unless `E2E_ALLOW_MUTATIONS=true`; set that flag only for an explicitly disposable
target.
