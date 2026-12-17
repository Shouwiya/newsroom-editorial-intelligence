# Today — Studio composition (controlling override)

The first Signal pass was rejected as too similar to the previous dashboard.
Today is now a genuinely different mixed-width composition, not full-width bands.

- Upper grid: a peach uploads feature card and lilac/mint/blue supporting metrics
  in a narrow column; a wider independent activity chart beside them.
- Lower grid reverses the emphasis: visual upload cards occupy the wider column,
  with a compact update feed and evidence-check panel beside them.
- Scope is a compact toolbar, not a full-width boxed widget. Source is explicit
  in the uploads feature card and the existing YouTube attribution.
- Uploads default to cards. A table alternative retains all raw columns and row
  density controls. Search, chart bucket selection, freshness, and deep links stay.
- Existing tenant branding remains in the shell/actions. Color blocks separate
  information roles, not channels, performance scores, or invented trends.
- Decorative rings are static and non-data-bearing. No new animation package,
  external font, or continuous effects. Dark mode gets its own deeper color blocks.
- The chart, metric, and upload APIs/calculations do not change. Missing evidence
  remains missing; no charts or values are invented to improve screenshots.

Implemented in `today-studio.module.css`, avoiding more legacy global layout
overrides. Desktop columns stack deliberately on tablet/phone. Cards become more
visual on phones, while the complete table remains an opt-in alternative.

## Verification (2026-10-28)

- Frontend quality checks passed: lint, typecheck, 263 tests, production build.
- Relevant Chromium E2E passed: 14 tests across Today, smoke, operational flows,
  and the responsive design review. Screenshots were inspected after capture.
- Design review covers 1440/1200/768/360 in light and dark, reduced motion,
  keyboard navigation, table switching, search, scope changes, and empty evidence.
- Desktop assertions enforce the mixed-width summary/chart and uploads/sidebar
  arrangement. Mobile assertions check for page-level horizontal overflow.
- Preview files are ignored artifacts under `artifacts/ui-review/today-studio-*`.
- No backend, permanent database, or collection/calculation behavior changed.
