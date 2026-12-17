# Newsroom Intelligence — Signal design system

## Brief

A paid editorial workspace for busy social-media teams, including people who are
not comfortable with dense analytics tools. Modern and distinctive, but calm,
readable, and predictable. The daily job is to understand the evidence and get a
report out, not learn the internals of the collection system.

UI/UX Pro Max informs accessibility, hierarchy, progressive disclosure, and QA.
Its generic enterprise landing-page pattern and code-like heading typography
were rejected: this is an operational product, not a developer console or sales
website. daisyUI supplies component semantics; existing tenant/theme tokens remain
the source of color identity. No new component library or animation dependency.

## Direction: Signal

- Cool paper canvas, white working surfaces, ink typography, and a restrained
  customer-brand accent. Dark mode uses deep blue-grey surfaces, not pure black.
- A distinctive square signal mark and confident headings provide personality.
  Data stays quiet: no decorative gradients behind charts or distracting bloom.
- One clear primary action per screen. Supporting actions remain visibly secondary.
- Comfortable navigation, plain-language labels, and an obvious current location.
- Real data, source attribution, freshness, and evidence gaps are never disguised.

## System

| Role | Light | Dark |
| --- | --- | --- |
| Canvas | #F2F5F7 | #10171F |
| Working surface | #FFFFFF | #18222D |
| Raised/subtle surface | #EAF0F4 | #202D3A |
| Primary text | #172C3A | #F3F7FA |
| Supporting text | #536674 | #B8C7D3 |
| Muted text | #5B6D7B | #A5B7C6 |
| Borders | #D5DFE6 | #344555 |

Tenant accents remain configurable through the existing branding pipeline.
Analytical series and semantic status colors remain independent of branding.

- Native system sans-serif: no network font dependency. 16px body; 14px supporting
  labels; 32–44px page titles; 32–36px key numbers. Tabular numeric figures.
- 4/8px spacing rhythm. 24–32px desktop gutters; 16px phone gutters.
- 44px minimum primary controls. Visible labels, keyboard focus, and selected state.
- 16–20px workspace radii; 10–12px controls. Shadows reserved for floating layers.
- Motion is brief, interruptible, and non-blocking. Honor reduced-motion. Existing
  chart animation controls remain available; no new continuously running effects.

## Today composition

The original band-based Today composition was rejected visually. The controlling
composition is now [pages/today.md](pages/today.md): mixed-width, colored summary
cards beside the chart, then a wider visual upload list beside compact update and
evidence panels. Do not revert it to full-width metric/chart/table bands.
Source and freshness stay explicit, never a performance score. Phones keep the
navigation drawer and default upload cards, with the full raw table optional.

## Delivery stages

1. Shared system, persistent navigation, Today. Preserve data contracts and routes.
2. Competitors, Video Explorer, Reports using this system, without changing exports.
3. Remaining pages, empty/error/loading states, mobile and theme regression QA.
   Remove obsolete legacy style layers only after their consumers are migrated
   and compared visually; stage one is isolated in `workspace-design.css`.

## Acceptance

- Test at 1440, 1200, 768, and 360px in both themes, plus reduced motion and zoom.
- No page-level horizontal overflow; intentional table scrolling only when needed.
- Body and supporting text meet 4.5:1; meaningful controls have clear focus.
- Existing auth, tenant scoping, policy gates, source attribution, and data remain.
- Unit, typecheck, lint, production build, and relevant browser flows pass.
- Save and inspect screenshots. Do not call an unfinished stage complete.
