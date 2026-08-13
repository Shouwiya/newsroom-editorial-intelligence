# Product implementation sequence

Current as of: **13 August 2026**

Current production layout: **Intelligence**. `layout_preset = "intelligence"` is the canonical
future selector value; no runtime preset selector exists yet.

This sequence turns the approved Intelligence direction into the existing application without
forking the product, weakening policy controls, or pretending that absent data exists. The
archived Focus experiment is a future optional composition preset, not an implementation input
for the first production slice.

## Non-negotiable boundaries

1. Keep the existing Next.js application, API routes, tenant model and policy predicates.
2. Keep YouTube-derived features fail closed until the exact external use case is accepted.
3. Preserve raw metadata, raw statistics, simple disclosed movement, freshness, provenance,
   manual Program Registry, scheduler/quota health and pre-approval reports.
4. Treat `data/gnn-editorial.sqlite3` as protected. Use disposable databases for screenshots,
   migrations and destructive rehearsals.
5. Do not unlock a feature because a prototype contains a card, chart or navigation item.
6. Do not make a visual, functional, data or measurement parity claim without evidence for that
   specific dimension.

## Stage 0 - archive and truth inventory

Deliverables:

- Archive the exact Focus Version A artifact and available desktop-dark render.
- Publish the canonical capability map and competitive matrix.
- Record Intelligence as the current production layout and Focus as future
  `layout_preset = "focus"`.

Exit condition: every planned surface can point to one present capability class and one data
source. No runtime code is needed for this stage.

## Stage 1 - design-system foundation

Scope:

- Semantic light/dark and tenant-brand tokens.
- Server-authoritative tenant branding adapter.
- Application shell, page identity/freshness header, decision strip, panels, status chips,
  filters, tables, inspectors, loading/empty/stale/error/gated states and chart grammar.
- Accessibility, keyboard navigation, reduced motion and responsive contracts.

Exit condition: primitives have component tests and Storybook-equivalent fixture coverage (or an
existing repository-native visual harness); tenant accent changes never alter layout, policy or
data access.

## Stage 2 - one production vertical slice: Today

Scope:

- Apply the Intelligence page grammar to the real Today route.
- Use only existing raw/simple APIs for the initial manager summary, activity chart, recent
  uploads, selection inspector, freshness and operational exceptions.
- Keep charts and tables synchronized and share one URL-backed filter state.
- Include genuine unavailable, stale, partial-coverage and empty states.

Exit condition: desktop, tablet and 360 px mobile pass without horizontal page overflow; dark,
light and tenant-accent variants are verified; existing pre-approval gating and provenance tests
remain green. This is the first sensible implementation stopping boundary.

## Stage 3 - Content Performance and Video Explorer

Scope:

- Create the dedicated Content Performance route from existing observation data.
- Reuse Video Explorer's server-side search/filter/sort/pagination contract.
- Add coordinated chart/table selection, metric definitions, source links and export context.
- Define saved views separately before persisting them.

Exit condition: the table remains the evidence authority; chart values resolve to exact stored
observations and disclose actual windows/coverage.

## Stage 4 - Channel Intelligence

Scope:

- Recompose competitors/channel detail as an entity-first split view.
- Show raw channel metadata, recent uploads, observation history, freshness and collection state.
- Permit selectable raw series without a competitive score or derived rank.

Exit condition: no audience, demographic, watch-time, reach or sponsorship inference appears for
public competitor channels.

## Stage 5 - Programs and gated intelligence shells

Scope:

- Restyle manual Program Registry CRUD and history without changing its data model.
- Represent automatic matching, clip/full typing, topics, trends, opportunities, rankings,
  recommendations and derived alerts as explicit locked states.
- After external approval only, activate the exact accepted subset behind the same central gate,
  with API/UI/export/report tests.

Exit condition: an unapproved environment cannot create, query, filter, export or report any
gated result, including previously stored derived rows.

## Stage 6 - Reports, data quality and operations

Scope:

- Apply the shared design system to raw-only report archive/detail/print paths.
- Preserve stored-report lineage, regeneration, zero-provider-call behavior and CSV.
- Consolidate real stale, missing-observation, unavailable-statistic and scheduler evidence into
  a dedicated Data Quality workspace.
- Separate newsroom-facing collection status from platform-owner quota diagnostics.

Exit condition: reports remain reproducible from stored evidence; exceptions link to their source
records; no anomaly score is invented.

## Stage 7 - bounded monitoring, discovery and command search

Scope:

- Define tenant-owned saved searches and monitors over already collected, permitted inventory;
  do not present them as market-scale social listening.
- Separate operational alerts (new uploads, collection/freshness/observation/report failures and
  other factual events) from approval-gated derived alerts in generation, API, UI and tests.
- Add export history only after a durable export record can retain scope, filters, freshness,
  outcome and audit evidence.
- Evaluate bounded official YouTube channel discovery under an explicit quota budget; keep it
  separate from configured-channel detail and unavailable cross-platform/market-scale discovery.
- Build a factual Breaking Watch from explicit saved criteria before considering story clustering;
  inferred story/coverage acceleration remains approval-gated.
- Implement global cross-entity search only after each result type has a tenant/role-safe query
  contract and preserves its original policy gate.

Exit condition: no saved query, search result, alert or export can broaden source coverage, bypass
authorization, or expose an approval-gated field; operational and derived event types are
unambiguously separate.

## Stage 8 - organization, delivery and platform boundaries

Scope:

- Invitations, employee lifecycle, granular permissions and searchable audit log.
- Report schedules/recipients, verified SMTP, durable artifacts and object storage.
- Define a typed multi-source adapter boundary only after the YouTube domain is stable; provenance,
  identity and metric semantics must be explicit, and no additional platform is represented as
  connected without a lawful API/data contract.
- Later: SSO, customer API/BI connectors, native XLSX and deterministic server PDF.

Exit condition: every external integration has an owner, credential boundary, audit record,
failure state, retention/deletion contract and operational runbook.

## Stage 9 - optional Focus preset

Only after Intelligence is stable, decide whether Focus merits production implementation. If
approved, it must reuse the same routes, APIs, components, permissions and policy gates. Add only
composition variants under a typed organization preference; do not copy the standalone HTML or
create a second CSS/application branch.

## Verification cadence

For each stage:

1. Run the smallest focused tests while iterating.
2. Validate role, tenant, policy, stale/empty/error and responsive states.
3. Use a disposable database for any migration or destructive operational test.
4. Run the repository canonical verifier once after focused checks pass.
5. Inspect a clean checkout so ignored/untracked files cannot create false confidence.
6. Stop at the stage boundary if the next stage requires a new data provider, external approval,
   schema choice or user decision.

See [`CAPABILITY_MAP.md`](CAPABILITY_MAP.md) for activation truth and
[`../competitive/tubular-capability-matrix.md`](../competitive/tubular-capability-matrix.md) for
the evidence-based competitive gap analysis.
