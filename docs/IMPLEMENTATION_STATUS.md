# Reporting Intelligence Roadmap Status

Branch: `feature/reporting-intelligence-roadmap`

## Baseline audit

- Preserved existing quota-safe scheduler, database leases, manual refresh limits, channel management, mobile pass, and public video classification work.
- Permanent SQLite data remains untouched; migrations and tests use temporary databases.
- User-local documents, generated QA files, and `reference/SM Analytics.xlsx` are preserved and excluded only through the local Git exclude file.
- Reference workbook inspection/export is blocked in this session because the required spreadsheet artifact runtime is unavailable. No alternate workbook library will be substituted.

## Ordered implementation checklist

- [x] Phase 1: separate event type, lifecycle state, and classification source; add admin confirmation, filters, CSV fields, safe backfill, UI, and tests.
- [x] Phase 2: replace user-facing average views/hour with observation-based 15m/1h/6h/24h/checkpoint metrics and age buckets.
- [ ] Phase 3: verify/fix the requested mobile workflows at supported widths.
- [ ] Phase 4+: continue only after earlier phases pass full quality gates.
- [ ] Run temporary Alembic upgrade/check, backend/frontend quality gates, start commands, and clean-status verification.

## Phase 1 verification

- Focused backend event/provider/explorer suite: 27 passed.
- Full backend suite: 177 passed.
- Frontend lint and typecheck passed; Vitest: 116 passed.
- Next.js production build passed.
- Fresh temporary SQLite migration reached `20260804_0006 (head)` and `alembic check`
  reported no pending operations. The permanent database was not opened or changed.

Phase 1 milestone commit: `2355fc2 Clarify live event types and review provenance`.

## Phase 2 verification

- Pure calculation and SQLite API integration suite: 41 passed.
- Full backend suite: 192 passed; Ruff and mypy passed.
- Frontend typecheck passed; Vitest: 116 passed.
- Frontend lint and Next.js production build passed.
- Sustained 1h and recent 15m sorts are server-side; missing values sort last.
- CSV output includes rolling metrics, checkpoint statuses, actual durations, age buckets,
  and a non-YouTube calculation label.

Exact next step: run the full Phase 2 gates, commit the milestone, then verify the mobile V2
workflows at the requested viewport widths and fix only demonstrated usability defects.
