---
status: done
milestone: none (standalone change)
updated: 2026-12-12
---

# Shared theme kit and glass look

Pilot of the workspace theme kit (`C:\Dev\Agentic\Tooling\ui-theming\theme-kit`, vendored here)
with a glass look modeled on franziska-studio. Background:
`C:\Dev\Agentic\Tooling\ui-theming\INVESTIGATION.md`.

## Settled decisions
- **Vendored copy, not a package**: the kit is copied into `frontend/src/theme-kit/` and
  `src/youtube_memoir/web/theme_kit.py` with a version header. Repositories stay independent;
  rejected a `file:` dependency on the workspace (breaks cloning and CI).
- **Theme contract v1** (`theme.schema.json`): mode, accent seed, surface seed, material
  (glass or solid), radius, border. Everything else derives in CSS (OKLCH relative colors).
  Presets become hex seeds so a theme file means the same thing in every app.
- **Storage moves to the backend**: `appearance_source` (`local` or `shared`) and
  `appearance_theme` in the library settings. Shared themes live in
  `%APPDATA%\Agentic\theme\current.json` (override: `AGENTIC_THEME_FILE`), written atomically.
  `localStorage` remains only the pre-paint cache and the saved color palette.
- **Live sync without watchers in the browser**: the theme query refetches on window focus and
  every 15 s while the source is shared (a stat plus a small read).
- **Glass without blur on every card**: cards are translucent over a fixed, accent-tinted page
  glow; `backdrop-filter` only on sticky bars, sticky headers and popovers, where content passes
  beneath. Blur on every card costs paint time and adds nothing over a smooth gradient.
- **Default theme**: Franziska's green glass (surface `#2f6f5a`, accent `#5fe0a8`). Only the mode
  is carried over from the old browser-stored appearance; the old accent and surface presets are
  replaced by seed presets.

## Affected files
- `frontend/src/theme-kit/{theme.ts,theme-kit.css}`: vendored kit
- `frontend/src/styles/tokens.css`: memoir roles alias kit tokens; data colors stay
- `frontend/src/styles/app.css`: glass page glow, card hairline, sticky and popover blur
- `frontend/src/lib/appearance.ts`: adapter over the kit plus `/api/theme`
- `frontend/src/pages/SettingsPage.tsx`: sync switch, material, corners, borders
- `frontend/index.html`: pre-paint from the cached theme
- `src/youtube_memoir/web/theme_kit.py`, `web/app.py`, `library.py`: theme endpoints and storage
- `tests/test_theme.py`

## Tasks
- [x] Kit in Tooling (contract, CSS, TS, Python, check script) - verify: `Tooling/ui-theming/check.ps1` and this app's tests
- [x] Backend endpoints - verify: `uv run pytest tests/test_theme.py`
- [x] Frontend integration and settings - verify: `scripts/verify.ps1`, browser check of
  Overview, a library table and Settings in dark and light, glass and solid

## Risks
- Translucent cards change the contrast of muted text slightly; checked in both modes.
- Presets shift a little from the hand-tuned pairs because they now derive from seeds.
