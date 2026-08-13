# Reporting Intelligence Roadmap Status

Branch: `feature/reporting-intelligence-roadmap`

> Historical status record: this file preserves the phase-by-phase implementation history from
> the branch named above. For the canonical current capability classification and activation
> boundaries, see [`product/CAPABILITY_MAP.md`](product/CAPABILITY_MAP.md). The branch label is
> historical context, not a statement about the current checkout.

## Baseline audit

- Preserved existing quota-safe scheduler, database leases, manual refresh limits, channel management, mobile pass, and public video classification work.
- Permanent SQLite data remains untouched; migrations and tests use temporary databases.
- User-local documents, generated QA files, and `reference/SM Analytics.xlsx` are preserved and excluded only through the local Git exclude file.
- Reference workbook inspection/export is blocked in this session because the required spreadsheet artifact runtime is unavailable. No alternate workbook library will be substituted.

## Ordered implementation checklist

- [x] Phase 1: separate event type, lifecycle state, and classification source; add admin confirmation, filters, CSV fields, safe backfill, UI, and tests.
- [x] Phase 2: replace user-facing average views/hour with observation-based 15m/1h/6h/24h/checkpoint metrics and age buckets.
- [x] Phase 3: verify/fix the currently implemented mobile workflows at supported widths.
- [x] Phase 4: add the Program Registry schema, validation, audited API, known-group
  import, responsive management UI, and tests.
- [x] Phase 5: add ordered deterministic video-to-program matching, manual correction,
  provenance/history, registry-rule management, collection integration, UI, and tests.
- [x] Phase 6: add an audited administrative review queue with stored-evidence sync,
  editorial proposals, all required decisions, role protection, UI, and tests.
- [x] Phase 7: add conservative clip/chunk, full-program, unknown, and excluded
  classification with approved rules, manual correction, queue integration, UI, and tests.
- [x] Phase 8: add immutable stored-data daily, 48-hour, custom, and broadcast-slot
  reports with checkpoint selection, print/CSV, regeneration, approval, and zero
  YouTube calls during generation.
- [ ] Phase 9+: continue only after earlier phases pass full quality gates.
- [x] Run temporary Alembic upgrade/check and backend/frontend quality gates.
- [x] Reconfirm start commands and clean status at final handoff.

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

Phase 2 milestone commit: `6f346b7 Replace hourly averages with observation windows`.

## Phase 3 verification

- Playwright checked 360px, 390px, 430px, 768px, and 1440px across Today, Video Explorer,
  Competitors, Settings, System Health, and Reports: 2 tests passed.
- The focused 360px flow covers navigation, 44px touch targets, Video Explorer cards, and
  video detail without visible page overflow.
- Fixed long health-diagnostic overflow, constrained service evidence at desktop widths, and
  excluded closed methodology/raw-data contents from layout.
- Program Registry and review-queue mobile checks remain dependent on Phases 4 and 6 because
  those routes do not exist yet.
- The in-app browser runtime was unavailable, so the repository's Playwright installation was
  used against an isolated migrated copy of the inactive local database. Demo mode remained
  disabled and the permanent database was untouched.

Exact next step: run the Phase 3 production build, commit the milestone, then implement the
Program Registry schema and API before building its management UI.

Phase 3 milestone commit: `d4575bd Improve mobile evidence workflows`.

## Phase 4 verification

- Added normalized program, alias, host, and effective-dated schedule tables in migration
  `20260804_0007`; no permanent database was opened or changed.
- Added administrator CRUD, channel/slot/state/search filters, CSRF and role protection,
  audit provenance, playlist validation, alias ambiguity protection, and schedule-overlap
  protection.
- Added an idempotent known-group import. It creates records only for already configured
  channels and reports missing groups such as Dunya without adding a channel.
- Added responsive `/programs` and `/programs/[id]` workflows with structured multilingual
  aliases, host lines, dynamic effective schedule periods, activation controls, and
  mobile cards.
- Full backend suite: 196 passed; Ruff and mypy passed. Focused Program Registry suite:
  4 passed.
- Frontend ESLint and typecheck passed; Vitest: 121 passed; production build passed.
- Playwright: 2 passed across 360px, 390px, 430px, 768px, and 1440px, now including the
  Program Registry. The run also verified populated report cards and recommendation cards
  do not create page-level overflow.
- Temporary SQLite migration upgraded to head, passed `alembic check`, downgraded to
  `20260804_0006`, re-upgraded to head, and passed `alembic check` again.

Exact next step: commit the Phase 4 milestone, then implement deterministic video-to-program
matching in the required playlist, exact-alias, approved-rule, upload-window, and unresolved
queue order.

Phase 4 milestone commit: `151f3a4 Add audited program registry`.

## Phase 5 verification

- Added migration `20260804_0008` for approved match rules, stored playlist membership,
  one current match per video, and append-only correction history.
- Matching order is official registered playlist, exact approved alias, approved contains or
  bounded regex, channel plus explicit upload window and alias evidence, then unresolved.
- Matching is channel-scoped and idempotent. Ambiguous candidates remain pending review;
  manual corrections are never silently overwritten by automated reruns.
- Program and rule changes re-evaluate affected stored videos. New public collection records
  are evaluated from stored metadata without an extra YouTube request.
- Added editor/admin evaluation, administrator-only correction and playlist confirmation,
  audit records, Program Registry rule management, and video-detail evidence/review UI.
- Focused backend Program Registry, matching, and collection suite: 22 passed; full backend
  suite: 204 passed. Ruff format/check and mypy passed.
- Focused frontend mutation/form suite: 36 passed; full Vitest suite: 125 passed. ESLint,
  typecheck, and production build passed.
- Playwright responsive coverage passed both tests across 360px, 390px, 430px, 768px,
  and 1440px. It caught and verified the fix for long stored match evidence at 360px.
- A fresh temporary SQLite database upgraded to `20260804_0008`, passed `alembic check`,
  downgraded to `20260804_0007`, re-upgraded, and passed `alembic check` again.
- The permanent SQLite database was not opened or changed.

Phase 5 milestone commit: `da2daee Add deterministic program matching`.

Repository-wide Ruff formatter cleanup: `90c2750 Apply backend formatter`.

Exact next step: start Phase 6 with a generic audited review-item model that reuses unresolved
match and live-event evidence without mutating canonical registry data automatically.

## Phase 6 verification

- Added migration `20260804_0009` for tenant-scoped review items and append-only decision
  history with evidence, confidence, proposals, status, reviewer, note, and timestamps.
- Stored-evidence synchronization idempotently creates or resolves unresolved program-match,
  ambiguous live-event, and outside-upload-window items without a YouTube API request.
- Editors and administrators can submit the remaining proposal/candidate item types. Automated
  detection of duplicate full programs and uncertain clip/full-program uploads remains correctly
  dependent on Phase 7 classification evidence.
- Administrator decisions support approve, reject, edit and approve, defer, and reopen. Approval
  records governance state only; it never silently changes Program Registry data.
- Added tenant/target validation, CSRF and role protection, audit logging, status/type filters,
  direct video/program links, evidence/proposal display, history, and responsive queue UI.
- Full backend suite: 207 passed; Ruff format/check and mypy passed.
- Full frontend suite: 130 passed; ESLint, typecheck, and production build passed.
- Playwright responsive coverage: 2 passed across 360px, 390px, 430px, 768px, and 1440px,
  including the new `/reviews` route.
- Fresh temporary SQLite migration upgraded to `20260804_0009`, passed `alembic check`,
  downgraded to `20260804_0008`, re-upgraded, and passed `alembic check` again.
- The permanent SQLite database was not opened or changed.

Exact next step: commit the Phase 6 milestone, then implement Phase 7 deterministic clip/chunk,
full-program, unknown, and excluded classification with manual correction and review integration.

Phase 6 milestone commit: `a97ef0b Add audited administrative review queue`.

## Phase 7 verification

- Added migration `20260804_0010` for approved per-program upload classification rules,
  one current classification per video, and append-only correction history.
- Supports clip/chunk, full program, unknown, and excluded. Approved playlist rules run before
  approved title contains/regex rules; conflicting approved rules remain unknown for review.
- Alias/title structure, effective upload windows, and duration are stored only as supporting
  evidence. Duration never classifies an upload by itself and weak suggestions remain unknown.
- Automated classification is idempotent and manual corrections are preserved. Collection,
  registry, program-match, and rule changes re-evaluate affected stored videos without an
  additional YouTube request.
- Uncertain classifications and multiple same-program/date full-program candidates create
  review items. The design supports zero, one, or any dynamic number of clips and preserves
  multiple full uploads for review instead of discarding them.
- Added role/CSRF-protected APIs, audit logging, rule management on Program Registry entries,
  and evidence/manual-correction UI on video detail.
- Focused backend matching, classification, review, registry, and collection suite: 31 passed.
- Full backend suite: 213 passed; Ruff format/check and mypy passed.
- Focused frontend mutation/form suite: 45 passed; full frontend suite: 134 passed. ESLint,
  typecheck, and production build passed.
- Playwright responsive coverage: 2 passed across 360px, 390px, 430px, 768px, and 1440px,
  including the new classification evidence on video detail.
- The unskipped canonical verifier passed: npm production audit found 0 vulnerabilities,
  `pip check` found no broken requirements, frontend lint/typecheck/build and 134 tests
  passed, backend Ruff/mypy and 213 tests passed, temporary migration/drift and Compose
  validation passed, and Playwright finished with 17 passed and 2 intentional project skips.
- The verifier now propagates native command failures. E2E production-mode tests use a
  standard `next start` build while normal production builds retain standalone output.
- Fresh temporary SQLite migration upgraded to `20260804_0010`, passed `alembic check`,
  downgraded to `20260804_0009`, re-upgraded, and passed `alembic check` again.
- The permanent SQLite database was not opened or changed.

Exact next step: implement the Phase 8 stored-data slot report and persisted snapshot
semantics without calling YouTube during report generation.

Phase 7 milestone commit: `cdb8d99 Add conservative upload classification`.

## Phase 8 verification

- Added `report-v2` and `stored-report-v2` snapshots driven only by stored database
  records. Basic generation makes zero YouTube, OAuth, SMTP, model, or other provider
  requests and remains available with every AI/advanced feature gate disabled.
- Daily, 48-hour, weekly, manual UTC windows, and effective-dated broadcast-slot
  reports support active-channel selection and current/6h/12h/24h/48h view checkpoints.
- Snapshots retain original titles and direct links, stored current views/likes/comments,
  6h/24h observation movement, event/availability state, Program Registry match evidence,
  clip/full/unknown classification, per-row freshness, unassigned uploads, and explicit
  limitations. Combined upload views are never labeled reach or audience.
- Regeneration creates a linked new snapshot without overwriting the source. Editors and
  administrators can approve or return a report to draft; tenant, role, and CSRF checks
  protect the workflow.
- Normalized CSV and printable HTML are rendered from the persisted snapshot. CSV formula
  cells are escaped. Incomplete Program Registry mappings do not block generation.
- Added explicit default-off advanced intelligence/AI runtime flags while keeping
  `BASIC_REPORTING_ENABLED=true`; updated compliance, methodology, runbook, deployment,
  and environment-example documentation without changing the ignored root `.env`.
- Canonical verifier passed: npm production audit found 0 vulnerabilities, `pip check`
  found no broken requirements, frontend ESLint/typecheck/build and 136 tests passed,
  backend Ruff/mypy and 218 tests passed, fresh temporary migration/drift and Compose
  validation passed, and Playwright finished with 17 passed and 2 intentional project
  skips.
- Migration `20260804_0011` was also tested on a separate temporary SQLite database with
  upgrade to head, `alembic check`, downgrade to `20260804_0010`, re-upgrade, and a second
  clean drift check.
- The permanent SQLite database, collection records, API key, and live YouTube provider
  were not opened or changed.

Exact next step: inspect `reference/SM Analytics.xlsx` with the required spreadsheet
artifact workflow, then implement Phase 9 familiar and normalized Excel exports from the
persisted report snapshot with zero YouTube quota. The separate one-time permanent
collection-data reset from the newer UX brief has not started and still requires the
mandated verified backup, dependency inspection, row-count inventory, and dry-run plan.

## New UX brief — Milestone 1 verification

- Replaced the ambiguous collection timestamp with separate latest activity,
  successful collection, successful discovery, and video-statistics evidence.
- Added cadence-based fresh, grace-window, and overdue counts plus per-channel
  last-success/reason details. Paused and inactive channels never count as overdue.
- Video Explorer now uses the requested concise summary and **View details** control;
  System Health shows the same source-of-truth channel evidence.
- Administrator status now exposes worker/scheduler heartbeats, durable queue depth,
  failed job count, due channels/videos, quota protection, circuit breakers, and
  active/expired collection leases without exposing credentials.
- Local readiness recognizes a current healthy database-backed worker when optional
  Redis is unavailable; Redis remains visibly unavailable and was not configured.
- Stale-running job recovery is shared by Celery and the database-backed local
  worker. The local worker runs recovery before scheduling, preventing an abandoned
  `running` row from blocking that channel indefinitely while preserving jobs with
  a current execution heartbeat.
- Root runtime configuration points to
  `sqlite:///D:/Omar version of gormet news/data/gnn-editorial.sqlite3`; one logical
  API process and one logical local worker with scheduler use that configuration.
- Live verification after restart: API alive, database worker ready, worker active,
  scheduler active, queue empty, five active channels, four fresh, one overdue.
  GNN is the overdue channel; a recent global collection belonged to other channels,
  which explains the formerly contradictory stale banner.
- The pre-existing permanent database was one migration behind the running code.
  Before upgrading it, an online SQLite backup was written to
  `backups/gnn-before-migration-0011-20260805-000801.sqlite3` and passed
  `PRAGMA integrity_check`. The existing `0010 -> 0011` schema migration then
  completed, `alembic check` passed, the live database passed integrity again, and
  its report row count remained zero. No collection data was reset.
- Spreadsheet Phase 9 remains blocked because this session does not expose the
  spreadsheet skill's required `load_workspace_dependencies` / `@oai/artifact-tool`
  runtime. No substitute Excel library was used.
- Canonical verification passed: npm production audit found 0 vulnerabilities,
  `pip check` found no broken requirements, frontend lint/typecheck/build and 136
  tests passed, backend Ruff/mypy and 220 tests passed, a fresh temporary database
  upgraded through `0011` with no drift, Compose validation passed, and Playwright
  finished with 17 passed and 2 intentional project skips.

Exact next step: complete the separately mandated pre-reset dependency inventory,
row counts, dry-run deletion plan, and fresh verified backup, then perform the
authorized one-time collection-derived data reset and 24-hour bootstrap. Do not
delete or replace the permanent database file.

## New UX brief — Milestone 2 verification

- Added a guarded `reset-collection-data` operation with mandatory exact-path
  verification, read-only dry run, explicit `RESET-COLLECTION-DATA` confirmation,
  and refusal while collection jobs or operational leases are active.
- A destructive rehearsal ran only on the disposable
  `tmp/m2-reset-dryrun-20260804.sqlite3` backup. It passed integrity and
  foreign-key checks and preserved every protected table count.
- Stopped the API and worker after confirming zero active jobs and leases. The
  frontend remained running. Created the corruption-safe permanent-data backup
  `backups/gnn-before-fresh-data-reset-20260805-004505.sqlite3` (103,981,056
  bytes, SHA-256 `8b717ca0c040312d2db6029cc9f5fd8dadb8f61ebb986e589f1c90d4606fc81b`).
  Source and backup integrity were `ok`, and 16 compared table counts matched.
- The final dry run had no blockers. The authorized one-time reset removed
  6,680 public videos, 43,316 video-statistic snapshots, 101 channel-statistic
  snapshots, 423 collection jobs, 14,553 automatic review items plus histories,
  and 6,674 each of program-match and upload-classification current/history
  records. All other resettable tables contained zero records.
- Preserved exactly 2 organizations, 4 users, 5 configured channels, 8 audit
  records, 9 quota aggregates, and 4,218 YouTube request-ledger records. Quota
  requests were retained and their deleted job references became null. Program
  Registry, settings, OAuth configuration, and editorial notes were also
  preserved (each currently empty). The SQLite file itself was never replaced.
- Added a configurable 24-hour first-collection cutoff and 48-hour automatic
  observation horizon. Discovery uses uploads playlists, stops at the cutoff,
  batches `videos.list`, commits a newest-video high-water cursor, excludes old
  completed uploads from automatic refresh, and keeps upcoming/in-progress
  events lifecycle-aware. Administrators can request a quota-checked 25–720 hour
  historical import later; editors cannot.
- Before live bootstrap, quota state was normal: 433 units used, 7,567 usable
  units remaining, 2,000-unit reserve, and no circuit breaker/emergency stop.
  One scheduler pass queued five jobs; one bounded worker drained the queue from
  five to zero with five successes and 41 quota units consumed.
- Fresh bootstrap imported 831 videos and 831 first public-stat observations:
  ARY News 245, Dunya News 139, GNN 81, Geo News 186, and SAMAA TV 180. Every
  channel received one channel-stat snapshot, fresh timestamps, and a durable
  cursor. The oldest upload was 23.985 hours old at bootstrap; no older upload
  was imported. Duplicate video and snapshot groups were both zero.
- Post-reset/bootstrap integrity is `ok`, foreign-key violations are zero, and
  the schema remains `20260804_0011`. Authenticated live checks returned 200 for
  Today and Video Explorer at `http://127.0.0.1:3000`; the synthetic demo banner
  was absent. API, frontend, worker, and scheduler are running from the root
  environment with five of five channels fresh and queue depth zero.
- Canonical verification passed: npm production audit found 0 vulnerabilities,
  `pip check` found no broken requirements, frontend lint/typecheck/build and
  136 tests passed, backend Ruff/mypy and 224 tests passed, fresh migration/drift
  and Compose checks passed, and Playwright finished with 17 passed and 2
  intentional project skips.

Exact next step: implement Milestone 3 role-specific navigation and server-side
vendor-cost authorization without changing channel, collection, or credential
configuration.

## New UX brief — Milestone 3 verification

- The normal newsroom rail now prioritizes exactly Today, Competitors, Videos,
  Topics, Reports, and Actions. Recommendations and Alerts are grouped as
  Advanced; Program Registry, Review Queue, System Health, Compliance, and
  Setup are role-gated administration links rather than primary workflows.
- Added the explicit `platform_admin` role. It inherits organization-admin
  capabilities, while platform accounts remain invisible and unmanageable to
  ordinary organization administrators. No existing account was promoted or
  recreated; the permanent database currently has zero platform-admin users.
- Cost Control navigation, page data loading, `/api/system/costs`, and detailed
  `/api/system/quota` are platform-admin only. Organization administrators
  retain tenant-scoped service availability and freshness evidence, but their
  system-status response omits detailed provider quota. Direct endpoint calls
  from the existing organization administrator return 403.
- Removed placeholder monetary values. Optional approved budgets default to
  unavailable, and uninstrumented/provider-quota items return no inferred
  dollar cost. The ignored root `.env`, credentials, channels, collection
  policy, and compliance gates were not changed.
- Added role-boundary tests for navigation, direct cost/quota endpoints,
  system-health disclosure, platform-account management, and the restricted
  Cost Control page. Updated the responsive browser expectation to the new
  concise Videos label.
- Canonical verification passed: npm production audit found 0 vulnerabilities,
  `pip check` found no broken requirements, frontend ESLint/typecheck/build and
  141 tests passed, backend Ruff/mypy and 226 tests passed, a fresh temporary
  database upgraded through `20260804_0012` with no drift, Compose validation
  passed, and Playwright finished with 17 passed and 2 intentional project
  skips.
- Before the permanent `0011 -> 0012` migration, an online SQLite backup was
  written to `backups/gnn-before-migration-0012-20260805-011423.sqlite3`
  (103,981,056 bytes, SHA-256
  `b13eb00f57ac85174d2697d8b41216a3373779c45351e61eae832bf8117acadf`).
  Source and backup integrity were `ok`, and eight compared table counts
  matched. The migrated database is at `20260804_0012`, integrity is `ok`, and
  foreign-key violations are zero. Collection jobs legitimately advanced as
  the scheduler queued and completed five due refreshes; all 15 jobs succeeded.
- Authenticated live checks at `http://127.0.0.1:3000` returned the six primary
  links, hid Cost Control from the organization administrator, and showed no
  synthetic-demo banner. API readiness is 200 and the restarted local worker
  and scheduler have healthy current heartbeats.

Exact next step: implement Milestone 4 Video Explorer defaults, essential-column
view, compact methodology text, explicit preference persistence, and viewport-
aware tooltip behavior without changing collection or channel configuration.

## New UX brief — Milestone 4 verification

- Video Explorer now opens to the last 24 hours, newest published video first,
  across all active monitored channels. The six primary sort choices are Newest,
  Current views, Views gained 15m, 1h, 6h, and 24h; sustained pace is no longer
  promoted as the default decision signal.
- A signed-in browser remembers the time window and sort only after the user
  explicitly changes either control. URL parameters remain authoritative for
  shared and bookmarked views, and no preference write occurs on a default page
  load.
- The default table is limited to Video, Channel, Published, Current views,
  Views gained 6h, Views gained 24h, and Last refreshed. Recent/sustained pace,
  event provenance, classification evidence, observation duration, correction
  state, engagement, and advanced derived fields remain available through the
  Columns control or metric help without fabricating unavailable evidence.
- Replaced the large methodology panel with the compact sentence “Views are
  public lifetime totals. Movement columns use stored observations.” Detailed
  definitions remain available from accessible help controls.
- Replaced table-bound help bubbles with a body-portal tooltip that repositions
  on scroll/resize, flips above when needed, remains inside the viewport, closes
  on Escape/outside interaction, and uses `aria-describedby` for the triggering
  control.
- Focused Vitest coverage passed (38 tests). Targeted Playwright coverage passed
  at widths 360, 390, 430, 768, and 1440 pixels, including a tooltip opened from
  the table's far-right edge; the selected desktop projects completed with 8
  passes and 3 intentional mobile-project skips.
- Canonical verification passed: npm production audit found 0 vulnerabilities,
  `pip check` found no broken requirements, frontend ESLint/typecheck/build and
  143 tests passed, backend Ruff/mypy and 226 tests passed, a fresh temporary
  database upgraded through `20260804_0012` with no drift, Compose validation
  passed, and Playwright finished with 18 passes and 3 intentional project
  skips.

Exact next step: implement Milestone 5 deterministic server-side English and
Urdu search normalization for title, channel, program name, and aliases, while
preserving all existing filters and pagination semantics.

## New UX brief — Milestone 5 verification

- Diagnosed the misleading live search behavior. SQLite's legacy case handling
  was not a sufficient multilingual contract, and matching boilerplate YouTube
  descriptions made `live` return 865 mostly irrelevant records. Search is now
  limited to the user-facing inventory contract: original title, channel name,
  assigned approved program name/alias, exact internal or YouTube video ID,
  channel handle/ID, and policy-permitted topic labels.
- Added stored comparison text for video titles, channel names, program names,
  and program aliases. It uses Unicode NFKC, case folding, punctuation/symbol/
  separator normalization, and collapsed whitespace. Source titles and all
  other display text remain byte-for-byte unchanged by search.
- Search remains a server-side substring query and composes with existing
  channel, time, format, provenance, policy, sorting, export, and cursor
  pagination behavior. User wildcard characters are escaped rather than being
  interpreted as SQL wildcard instructions.
- Added coverage for uppercase and lowercase LIVE, full-width NFKC text, mixed
  English/Urdu, punctuation, straight/curly apostrophes, channel names,
  assigned program canonical names and aliases, exact video IDs, combined
  filters, cursor pagination, and clearing the query to restore all results.
  The complete backend suite passes with 229 tests.
- A clean temporary SQLite database upgraded through `20260804_0013` and
  Alembic reported no model drift. Before the permanent schema migration, an
  online backup was written to
  `backups/gnn-before-migration-0013-20260805-015847.sqlite3` (103,981,056
  bytes, SHA-256
  `5595c32584efdd218e3d5906ff11ad103c5c6ec8027151f0628e488332901419`).
  Source and backup integrity were `ok`; the backup contained 5 channels, 0
  programs, 0 program aliases, and 862 videos at revision `20260804_0012`.
- The worker safely drained the already queued refresh jobs before migration,
  importing four newly discovered videos. The permanent database is now at
  `20260804_0013` with 5 channels and 866 videos; all normalized fields are
  populated, integrity is `ok`, and foreign-key violations are zero. No record
  was deleted or reset.
- Authenticated live verification returned 28 results for `live`, all 28 with
  visibly matching title text, and one exact match for an exact YouTube video
  ID. These were stored-database queries and made no YouTube provider request.
  API readiness is 200, the queue is empty, the local worker/scheduler is
  healthy, and the frontend remains available on port 3000.
- Canonical verification passed: npm production audit found 0 vulnerabilities,
  `pip check` found no broken requirements, frontend ESLint/typecheck/build and
  143 tests passed, backend Ruff/mypy and 229 tests passed, a fresh temporary
  database upgraded through `20260804_0013` with no drift, Compose validation
  passed, and Playwright finished with 18 passes and 3 intentional project
  skips.

Exact next step: implement Milestone 6 Program Registry Simple Mode and
evidence-backed candidate assistance without silently creating programs.

## New UX brief — Milestone 6 verification

- Program creation now defaults to Simple Mode with Channel and Program name as
  the only required fields. Broadcast slot is optional, and a program with an
  unknown slot can be saved. The canonical display name continues to become an
  approved exact alias automatically.
- Playlist ID/URL, additional multilingual aliases, hosts, state, effective
  dates, expected upload windows, broadcast days, timezone, schedule notes, and
  newsroom notes are preserved inside a collapsed Advanced details control.
  Existing multi-period schedules remain editable without flattening history.
- Added deterministic recurring-title assistance over the latest seven days.
  It groups exact normalized title segments that recur in at least two distinct
  videos, excludes channel names, boilerplate, date-only labels, URLs, hashtags,
  and very long segments, proposes a slot only when publication timing is
  sufficiently concentrated, and shows direct source links and sample titles.
  Results are capped at 20 grouped decisions rather than a video-by-video queue.
- Candidates never create registry data automatically. Administrators can
  explicitly Approve, open Edit to review prefilled simple fields, or Ignore.
  Approval creates the canonical program, preserves the candidate phrase as an
  alias, adds an audited approved-contains rule, re-evaluates existing videos,
  and applies that rule to future deterministic matches. Ignore stores a
  tenant-scoped bounded decision in existing application settings. Both write
  routes require administrator authorization and CSRF protection.
- The existing idempotent Import known groups workflow remains available and
  still creates no channels. `reference/SM Analytics.xlsx` was preserved, but
  the spreadsheet skill's required artifact runtime is unavailable in this
  session. The workbook was not inspected with an alternate library, its
  columns were not guessed, and workbook import remains visibly unavailable.
- Focused verification passed: backend Ruff/mypy and 6 Program Registry tests,
  frontend ESLint/TypeScript and 34 form/mutation tests. Authenticated live
  read-only verification returned 200, showed Simple Mode with Advanced details
  closed, and displayed 20 grouped candidates. No permanent program, alias,
  candidate decision, channel, or credential record was changed.
- Canonical verification passed: npm production audit found 0 vulnerabilities,
  `pip check` found no broken requirements, frontend ESLint/typecheck/build and
  146 tests passed, backend Ruff/mypy and 231 tests passed, a fresh temporary
  database upgraded through `20260804_0013` with no model drift, Compose
  validation passed, and Playwright finished with 18 passes and 3 intentional
  project skips.

Exact next step: measure the actual seven-day upload-type distribution, then
redesign review as grouped exception handling while keeping AI classification
disabled for live public data.
