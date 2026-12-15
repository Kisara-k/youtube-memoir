---
id: 2026-11-26-overview-account-controls
title: Edit account appearance in Overview
date: 2026-11-26
kind: decision
summary: Shared account rows adopt Tempo's vertical sorting and named swatches, with stable settings and room for ten Overview rows
tags: [ui, settings]
decided-by: owner
owner-words: "use the reference calendar project in the ui design skill to use a proper drag system to rearrange accounts" (2026-11-26)
related: [2026-11-26-music-per-video-and-display-preferences]
---

# Edit account appearance in Overview

The owner wanted to reorder and recolor accounts where they compare activity, and wanted wider ranked
lists with about ten rows visible. Flex shrinking caused the existing rows to compress as pages loaded.

Tempo Calendar revision [`d0f679c`](https://github.com/Kisara-k/calendar-app/tree/d0f679cfa7f426bdaa4f29713f0f2e1a14939472)
supplied the sortable interaction, neutral surfaces, accent family and account swatches. Memoir uses
Tempo's dnd-kit versions and sensor layout. A dedicated grip keeps sorting separate from the swatch
picker. Native HTML drag would need independent keyboard, touch and scroll handling.

The account list stays editable under activity filters. Overview and Settings share the existing
library preferences, and palette slots retain their numeric IDs. Existing selected accents remain
selectable. Tempo supplies the default accent for new appearance settings.

## Evidence

- Verified on Windows 11 24H2 (build 26100) in Edge 158.0.4370.45 against a built frontend, with 12
  synthetic accounts and over 25 ranked entries. At 1024 px light and 1600 px dark, the scrollports
  each show ten 42 px rows without horizontal overflow. The video scrollport measured 728 px and
  742 px wide respectively. Its heading stayed pinned and scrolling fetched the next page.
- Verified pointer drag preview and drop beyond the initial ten rows, keyboard drop and Escape
  cancellation, and move buttons. The swatch picker opened next to its control, flipped above it
  near the viewport edge, and restored focus on Escape. Order and colors persisted across reload
  and both views. Accounts stayed editable with an empty activity selection. An injected save
  failure restored the previous swatch, and an account edit preserved an unsaved Settings draft.
- `pwsh -NoProfile -File scripts/verify.ps1` passed ruff, 56 tests, frontend lint, type check and
  production build. Calculated white text contrast across the nine accent presets was 4.71:1 or
  higher in both themes. Physical touch and screen reader behavior were not tested.
