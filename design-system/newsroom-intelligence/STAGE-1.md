# Stage 1 handoff — 28 October 2026

**Today composition superseded:** the user rejected this first pass as too similar
to the old dashboard. Continue from `pages/today.md` and `today-studio.module.css`.
The notes below record the initial Signal pass, not its visual acceptance.

Implemented the Signal shared shell and Today redesign. This is stage 1 of 3,
not a claim that all product pages have been redesigned.

## Delivered

- `apps/web/src/app/workspace-design.css`: scoped design layer, semantic palette,
  comfortable navigation, light/dark styling, responsive Today composition.
- `apps/web/src/components/app-shell.tsx`: labelled navigation lists, readable
  company identity, genuine account menu, no non-working search shortcut hint.
- `apps/web/src/components/today-intelligence.tsx`: simpler daily header, scope
  controls, readable icon-led metrics, separate chart and upload sections,
  mobile upload rows, functional link to all uploads, fewer inert controls.
- Existing tenant identity/custom accents, chart selection, filters, provenance,
  evidence gaps, data-quality disclosures, and source attribution remain.
- A fast sign-out now uses a document replacement after successful CSRF-protected
  logout so pending workspace navigation cannot replace the login screen.
- Video Explorer's presentation toggles remain disabled until hydration. No
  Video Explorer visual redesign or sorting changes were made in this stage.

## Verification

- `npm run quality:web`: PASS, including lint, typecheck, 262 tests / 38 files,
  and optimized production build. Build used the existing `NEI_STRESS_TEST=true`
  separate output directory to preserve the running development server.
- Production Chromium: 14/14 tests passed across `smoke.spec.ts`,
  `operational-flow.spec.ts`, and `stage-one-design.spec.ts`.
- Today: 1440/1200/768/360px, dark and light, reduced motion, no page overflow,
  aligned heading/filter/metrics, readable tenant header with measured contrast,
  primary control sizes, upload evidence/source links, empty search, time-range
  navigation, chart-mode switching, keyboard drawer dismissal and focus return.
- Short 844x390 landscape drawer: settings link scrolled into view and reachable.
- Saved and visually inspected Chromium screenshots under
  `artifacts/ui-review/stage-1-today-*`. Generated artifacts remain ignored.
- Screenshots use clearly labelled disposable synthetic data, not live records.
- No backend code, production database, classification model, policy gates,
  reference workbook, or Excel export behavior changed. No commit or push.

Initial unrestricted parallel validation caused report-test and browser timeouts
under CPU contention. Vitest now uses two workers, matching `scripts/verify.ps1`.
No assertions or timeouts were relaxed. The final canonical frontend and browser
runs passed. Existing Vite config-loader deprecation warning is non-fatal.

## Continue with stage 2

Read `MASTER.md` and preserve the current uncommitted work. Apply Signal to
Competitors, Video Explorer, and Reports. Preserve real/synthetic separation,
raw-only policy behavior, chart data/selection, existing report generation and
reference Excel output. Do not restart Today, reset files, commit, or push.

Stage 3 remains the remaining routes, loading/error/empty states, removal of
obsolete style layers once migrated, and broader accessibility/theme/mobile QA.
This stage's checks do not constitute a full WCAG conformance audit.
