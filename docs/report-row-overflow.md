# Expandable report rows

The isolated beta report preview, daily XLSX and weekly ZIP now use expandable
programme blocks. Each slot has at least ten chunk rows. Its busiest channel
determines any extra rows, keeping all five columns aligned. Full Programme,
Sum, summary cells and later blocks move down. Every included candidate is
shown once. Unresolved/excluded evidence is not promoted into report totals.

The shared resolver is `apps/web/src/lib/reference-program-layout.mjs`. The
browser consumes it directly. The Artifact Tool exporter uses the same resolver
and emits a temporary layout manifest for the backend's native-preservation
adapter. Python does not independently calculate a different layout.

Normal days retain reference row positions. Overflow days retain column widths,
row styles/heights, colours, fonts, hyperlinks and native chart sizes, but become
taller. Chart formulas/caches, drawing positions, merges and print areas follow
the resolved rows. Expanded exports print landscape, one page wide with as many
vertical pages as needed. The reference workbook is never overwritten.

The same mechanism supports user-added slots. No new overflow worksheets, database
migrations, video collection, model changes or production-path changes are needed.

Regression coverage includes 0/10/11/25/100 clips, cumulative block offsets,
custom slots, zero versus missing views, formulas, counts, totals, native chart
references, source hyperlinks and original dimensions. `qa-report-overflow.mjs`
checks the saved 11-clip case in headless Chromium in both themes, daily downloads
and both seven-day ZIP bases. `verify-research-week-workbooks.py` reconciles each
daily workbook with saved source observations.

## Verification on 6 November 2026

- Backend and research tests: 696 passed. Frontend: 308 passed.
- Typecheck, lint, production build, Ruff and mypy passed.
- Headless Chromium: 1440, 768, 360 and 844px landscape, dark and light.
  Actual daily download and both weekly ZIP downloads passed. No runtime errors
  or page-level overflow. Screenshots are local under `artifacts/ui-review/report-overflow-*`.
- All fourteen saved-week exports reconciled with the source observations and
  retained three native charts. Artifact Tool formula scans found no errors.
- Native Microsoft Excel opened and recalculated all fourteen files read-only.
  The 27 October episode report retained Clip 11's hyperlink, 11-clip summary
  count, 44,100 full-upload views and 121,965 combined views for On the Front.
  Workbooks were closed without saving. This was automated Excel file verification,
  not a claim of manual UI inspection.
- Canonical verifier remains blocked at the existing Python vulnerability audit:
  48 findings in ten packages. Not bypassed or repaired as part of this layout task.

The permanent application SQLite database and original reference workbook stayed
unchanged. No collection or classifier predictions were changed. No commit or push.
