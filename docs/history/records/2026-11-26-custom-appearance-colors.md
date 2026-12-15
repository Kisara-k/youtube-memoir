---
id: 2026-11-26-custom-appearance-colors
title: Custom appearance and account colors
date: 2026-11-26
kind: decision
summary: A shared picker adds custom accent, surface tint and account colors. Overview Accounts uses the same proportional fill as the ranked lists
tags: [ui, settings]
decided-by: owner
owner-words: "custom colors should be addable via color picker like the calendar reference" (2026-11-26)
related: [2026-11-26-overview-account-controls]
---

# Custom appearance and account colors

The ranked account rows had diverged from the other Overview cards after inline editing was
added. They now reuse the same row, heading and proportional watch fill, with account actions
in the row. Compact scrollbars use transparent tracks throughout the app.

Tempo's [`ColorEditor.tsx`](https://github.com/Kisara-k/calendar-app/blob/d0f679cfa7f426bdaa4f29713f0f2e1a14939472/components/calendar/ColorEditor.tsx)
uses `react-colorful` for its saturation area and hue slider. Memoir uses that library at 5.7.0
with a hex field and an explicit Apply action shared across all three color roles. The browser
can render the theme at first paint using CSS derivation from the saved hex, and the library can
store either legacy palette slots or hex tags without a database migration. A native color input
would have moved the preview and picking controls to a browser-specific dialog.

## Evidence

- Verified with the built frontend and 12 synthetic accounts in Edge 158.0.4370.45 on Windows.
  At 1024 px light and 1600 px dark, the scrollports showed ten full rows without page overflow.
  Accounts and videos used the same fill color. Edge measured an 8 px scrollbar with a transparent
  track and hidden arrow buttons. Drag auto-scroll, keyboard sorting, and ranked-list pagination
  continued to work.
- Applied custom account colors in Overview and Settings. Verified reload, chip and SVG chart
  rendering, hex validation, hue slider keyboard changes, Escape and outside-click focus, and
  switching back to presets. Theme colors applied on reload. In both modes, black, white and
  saturated yellow seeds produced at least 5.16:1 across the sampled button, focus, and text roles.
- `pwsh -NoProfile -File scripts/verify.ps1` passed ruff, 56 tests, frontend lint, type check and
  production build. Browser verification used synthetic data and desktop Edge.
