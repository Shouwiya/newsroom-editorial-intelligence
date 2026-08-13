# Focus layout archive

Status: archived design reference, not production UI

Archived: 13 August 2026

Future preset identifier: `layout_preset = "focus"`

## Non-runtime boundary

**Focus is not the current production layout.** The current production layout is named
**Intelligence**, with the Version C graphite/slate system as its approved craft reference.
`intelligence` and `focus` are canonical preset identifiers for a future typed selector; the
current application does not yet expose a runtime layout-preset control.

This directory preserves an earlier, deliberately quieter composition so the design work is
not lost. Nothing in this directory is imported by the Next.js application, shipped as a
second application, or selectable at runtime. A future implementation may introduce
`layout_preset = "focus"` only through the same application, routes, data contracts, policy gates,
permissions, and reusable component system used by Intelligence.

## Preserved artifacts

| Artifact | Purpose | SHA-256 |
| --- | --- | --- |
| [`newsroom-intelligence-canvas-version-a.html`](newsroom-intelligence-canvas-version-a.html) | Exact standalone Version A interaction prototype | `60075ed145bc49fb8a4667e9cee94c3b4ce2ff319790951f06a92df380627090` |
| [`newsroom-intelligence-canvas-version-a-desktop-dark.png`](newsroom-intelligence-canvas-version-a-desktop-dark.png) | Exact available desktop-dark render | `4fc6e93814ccd4d7643d70b1aa677da435286147e7a99876c441db808c266bd7` |

The files were copied without modification from the preserved Codex visualization workspace.
The duplicate Version A preview file was intentionally not archived. No dedicated Version A
tablet or mobile renders existed on 13 August 2026, so none have been invented or relabeled.

Original source directory:

`C:\Users\GNG\.codex\visualizations\2026\07\29\019faf91-a689-7cd2-a24e-bc232fb6582c`

The hashes above are the equality check between that source and this archive. The external
workspace is not a runtime dependency; this repository copy is the durable design record.

## Design intent

Focus is a manager-first layout for rapid orientation. It reduces simultaneous analytical
controls and emphasizes a single newsroom briefing, the most important current evidence, and
the next useful drill-down. Its value is compositional restraint rather than a different brand
or a separate product.

The archived Today concept follows this hierarchy:

1. Persistent product shell and organization context.
2. Page identity, reporting time, data source, and freshness.
3. Morning briefing that states the current evidence boundary.
4. Four-item decision strip: uploads observed, selected-entity view movement, observation
   coverage, and collection state.
5. One primary activity workspace with filters and a purpose-specific chart.
6. Recent public uploads as direct evidence with a row-level inspector.
7. Secondary operational evidence for publishing cadence and observation completeness.
8. Chart grammar and methodology available through progressive disclosure.

The sample values inside the standalone HTML remain prototype fixtures. They are not current
production records and must never be presented as live data.

## Focus versus Intelligence

| Concern | Focus, archived future preset | Intelligence, current production direction |
| --- | --- | --- |
| Primary user moment | Fast briefing and executive orientation | Continuous analyst and newsroom-manager investigation |
| Simultaneous density | Lower; one dominant question at a time | Higher; metric strip, filters, chart, activity, and evidence table coexist |
| Default interaction | Read the briefing, then drill into evidence | Filter, compare, select, inspect, and export within a working canvas |
| Tables | Compact supporting evidence | First-class analytical workspace |
| Charts | One primary visual plus limited operational context | Larger coordinated chart/table compositions and richer inspection |
| Intended future use | Optional tenant/workspace preference | Default production layout preset |

Focus must not become a simplified fork of the product. It is a different arrangement of the
same truthful capabilities, not a reduced capability tier.

## Future implementation notes

If Focus is later approved for production:

- Introduce a typed `layout_preset` organization preference with `intelligence` as the safe
  default and `focus` as an explicitly selected alternative.
- Resolve the preset in the server-authoritative tenant branding/configuration adapter. Do not
  trust a query string or browser-only preference for permissions or data availability.
- Reuse the production shell, page header, freshness, metric, chart, filter, table, inspector,
  loading, empty, stale, error, and gated-state components.
- Keep route URLs, API requests, saved-view semantics, accessibility behavior, telemetry, and
  YouTube policy predicates identical across presets.
- Implement only composition variants. Do not copy this standalone HTML into React and do not
  create a second CSS or component codebase.
- Design and test new Focus-specific desktop, tablet, and 360 px responsive compositions before
  activation; the archive contains no authoritative Version A tablet/mobile references.
- Test dark and light themes, tenant accents, keyboard navigation, reduced motion, overflow,
  role boundaries, and every unavailable-data state before making the preset selectable.

## Archive limitations

- The prototype is a design artifact, not a production accessibility or security attestation.
- Its controls and routes are illustrative and are not proof of implemented application
  behavior.
- Prototype data is synthetic/sample data.
- Version A predates the final Version C material and chart-color decisions; future Focus work
  should inherit the current production token system instead of preserving obsolete colors.
