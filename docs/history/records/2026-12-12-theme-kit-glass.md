---
id: 2026-12-12-theme-kit-glass
title: Appearance moves to the shared theme-kit, with a glass look and optional cross-app sync
date: 2026-12-12
kind: decision
summary: Theme roles derive from two seeds via the vendored workspace theme-kit; the backend stores this app's theme or follows a shared file other apps can use; default look is franziska-studio's green glass
tags: [ui, design, settings]
decided-by: owner
owner-words: "do it, use a glass theme like the existing Franziska app if the youtube memoir doesn't do that already" (2026-12-12)
related: []
commits: []
---

# Appearance moves to the shared theme-kit, with a glass look and optional cross-app sync

The owner wants one customizable styling system across their apps (colors, accent, borders,
corners, light and dark), with some apps syncing their theme locally and others not, and asked for a
glass look like franziska-studio. An investigation
(`C:\Dev\Agentic\Tooling\ui-theming\INVESTIGATION.md`) compared Obsidian, VS Code, Zed, base16 and
others; this app is the pilot.

## Decision
- **Vendored kit**: `frontend/src/theme-kit/` (CSS and TS) and `web/theme_kit.py` are copies of
  `C:\Dev\Agentic\Tooling\ui-theming\theme-kit` 1.0.0, never edited here. Rejected: a `file:`
  dependency on the workspace (breaks the repository's independence).
- **Contract v1**: mode, accent seed, surface seed, material, radius, border. Every field has a
  default, so damaged or older files still load (VS Code's model).
- **Roles derive from seeds** in OKLCH rather than hand-tuned pairs per preset. The old named presets
  (Tempo, cool, warm and so on) became hex seeds and shift slightly.
- **Storage**: `appearance_source` and `appearance_theme` library settings; shared theme in
  `%APPDATA%\Agentic\theme\current.json` (`AGENTIC_THEME_FILE` overrides), written atomically. The
  browser keeps a pre-paint cache and the saved palette only. On first run only the old light or dark
  choice carries over from `localStorage`.
- **Sync** is per app, default off. The page refetches the theme on focus, on becoming visible, and
  every 15 s while visible and synced. A browser cannot watch files.
- **Glass without blur on every card**: blur only where content passes beneath (filter bar,
  popovers, dialogs). Cards are translucent over a fixed glow.

## Verification
`powershell -NoProfile -File scripts/verify.ps1` passed (ruff, 77 tests including
`tests/test_theme.py`, lint, type check, build). The browser on the test library (`.library`, the
shared file redirected to a scratch path) showed:
- Overview, Settings and Videos in dark glass and light glass at 1366 px
- the opaque sticky table header
- sync on writing the shared file
- an external edit of the file applied on window focus (dark, solid, violet, cool, round, strong)
- the cached theme applied before first paint on reload
- sync off restoring this app's own theme and leaving the shared file unchanged
