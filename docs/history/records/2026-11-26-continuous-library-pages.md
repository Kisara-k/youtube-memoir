---
id: 2026-11-26-continuous-library-pages
title: Library results scroll with the document
date: 2026-11-26
kind: decision
summary: Library tables now scroll with the document and fit resized columns. Video heroes show the three preview frames
tags: [ui, media]
decided-by: owner
owner-words: "this implementation is bad don't put it containerized like this, it must not be capped at the bottom like this" (2026-11-26)
related: [2026-11-26-library-tables-and-compact-controls, 2026-11-26-resizable-columns]
---

# Library results scroll with the document

The previous library table had its own vertical scroll region. Older saved pixel widths could
also extend past its edge. The user asked for continuous document scrolling and width fitting.
The shared sentinel now observes the viewport, following the native browser pattern. Overview's
ranked cards still observe their own scrollports. Library headings stick below the filter bar.
Saved widths are projected onto the visible width and a resize transfers room across an interior
boundary. This keeps all table columns available without horizontal panning.

The video hero reuses its three numbered frame slots. The account grip is transparent on hover
and dragged rows use the same proportional fill as hovered rows. Edge uses 5 px scrollbars.

## Evidence

- Verified in desktop Edge at 1024 and 1600 px with synthetic data. The four library result views
  grew on document scroll, sticky headings cleared wrapped filters, and no horizontal overflow
  appeared with oversized legacy widths, keyboard resize, pointer resize or reload.
- Verified all three preview slots at both widths with an archived image, a mocked YouTube
  fallback, and an unavailable frame. Checked grip hover and the dragged fill, border and width.
- `pwsh -NoProfile -File scripts/verify.ps1` passed ruff, 56 tests, frontend lint, type check and
  build. Other browsers and live YouTube image delivery were not exercised.

Reference: [Intersection Observer viewport and sentinel pattern](https://web.dev/articles/intersectionobserver).
