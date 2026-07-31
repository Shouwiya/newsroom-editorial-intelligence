# Mobile usability

The authenticated dashboard supports phone, tablet, and desktop layouts. Product interface copy remains English. Collected YouTube titles are displayed exactly as supplied by YouTube, including English, Urdu, or mixed-script titles, with `dir="auto"` where titles are rendered.

## Supported widths

The responsive acceptance suite checks these viewport widths:

- 360 px
- 390 px
- 430 px
- 768 px

The desktop layout remains active above the navigation breakpoint of 64 rem.

## Interaction rules

- The primary navigation becomes a focus-trapped drawer, closes on route changes and Escape, and leaves the menu trigger available.
- Page-level horizontal overflow is prohibited. Wide data tables retain their own touch-scrolling region and show a mobile swipe hint.
- Video filters and channel selectors expand in the document flow on narrow screens instead of opening beyond the viewport.
- Settings, channel-management, OAuth, and footer actions stack to full-width touch controls.
- Charts remain width-responsive, while raw values stay available in scrollable semantic tables.
- Forms use a 16 px mobile input size to prevent browser zoom on focus.

## Validation

Run the full web quality gate:

```bash
npm run quality:web
```

Run the responsive browser checks with the managed synthetic runtime:

```bash
npm run test:e2e
```

The responsive Playwright specification also asserts that the document itself does not become wider than the viewport at the supported widths. Intentional table and action-board overflow must remain contained within their local scrolling regions.
