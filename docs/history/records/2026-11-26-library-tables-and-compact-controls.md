---
id: 2026-11-26-library-tables-and-compact-controls
title: Shared library tables and compact controls
date: 2026-11-26
kind: decision
summary: Library views share column controls and scroll loading. Swatches are reusable and compact, and date and rename controls keep their layout
tags: [ui, settings]
decided-by: owner
owner-words: "Use infinite scrolling in videos, channels, searches etc same implementation as in overview" (2026-11-26)
related: [2026-11-26-custom-appearance-colors, 2026-11-26-resizable-columns]
---

# Shared library tables and compact controls

The owner supplied screenshots of scrollbars touching fills, oversized named color controls,
and table columns changing width during a rename. The existing Overview observer and Videos
column control were also duplicated or absent in other library views.

The app now uses a shared table shell and infinite scroll mechanism. The existing server paging
continues to support saved page links. Account rename and result tables use stable column geometry,
and an explicit right inset protects ranked rows from overlay scrollbars. The date field combines
ISO-order editing with the browser calendar.

[Goodnotes color presets](https://support.goodnotes.com/hc/en-us/articles/7353743265039-Add-and-manage-writing-tool-color-presets)
provided the add-slot interaction. The owner's calendar screenshot confirmed the compact swatch
presentation. Memoir shares saved colors across account and appearance controls per browser, while
assigned account colors stay with the library. The existing color editor and API were sufficient.

## Evidence

- `pwsh -NoProfile -File scripts/verify.ps1` passed ruff, 56 tests, frontend lint, type check and build.
- Verified in Edge on Windows with a 12-account synthetic library. Overview at 1024 px light and
  1600 px dark showed 10 complete rows and 16 px between the fill area and the outer scroll edge.
  Tested ranked append, account drag and the compact palette. Added two colors from the two
  account surfaces, reloaded, selected them for other accounts, accent and surfaces, and canceled
  another draft with Escape. Checked the running screens by inspection.
- Verified 50-row batches, next-page error and retry, filter reset, old page URLs, and independent
  column move, pointer resize, persistence and reset. Opening, canceling, failing and saving a rename
  kept measured row heights and column widths. Checked year-first input, invalid dates and the
  keyboard calendar trigger. Other browsers and the full personal library were not exercised.
