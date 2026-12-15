---
id: 2026-12-15-ui-kit-controls
title: Themed controls and control shape settings, piloted here as a copyable ui-kit
date: 2026-12-15
kind: decision
summary: No control is drawn by the browser any more; a ui-kit folder holds the control classes, component tokens and React controls, and Settings gains control corners and field and button borders
tags: [ui, design, settings]
related: [2026-12-12-theme-kit-2]
commits: []
---

# Themed controls and control shape settings, piloted here as a copyable ui-kit

Builds on [2026-12-12-theme-kit-2](2026-12-12-theme-kit-2.md). The owner found that the dropdowns
and number fields were the browser's own, that nothing controlled the corners or borders of
controls, and asked for a common CSS convention with standard components every app can copy,
grounded in apps that support custom themes. The owner also decided the order: build it in this app
first, and move it to theme-kit only if the result is accepted.

## Decision
- **`frontend/src/ui-kit/`** is one self-contained folder: `ui-kit.css` (component tokens and
  control classes), `NumberField`, `Calendar`, `toast` and `Tooltips`. Its README states the
  convention and the sources read. Decided by the agent from the owner's brief.
- **Convention:** three tiers of custom properties (system `--t-*`, component
  `--ui-<part>-<property>[-<state>]`, classes), the structure of Material 3, Primer, Web Awesome and
  Obsidian's documented variables. One setting drives every control corner, and only single-line
  controls can become pills (Radix Themes makes the same split).
- **Cascade layers** `ui-kit, app, theme, user`. The app stylesheet moved into `app`. `theme` and
  `user` are reserved for theme files and CSS snippets and load nothing yet.
- **Dropdowns stay real `<select>` elements**, drawn by CSS with `appearance: base-select`
  (Chrome and Edge 135+, Safari 27+). Rejected: a custom listbox in JavaScript, which would
  reimplement keyboard handling, type-ahead and accessibility that the element already has. Cost:
  Firefox still shows its own dropdown.
- **Number fields, the date popup, checkboxes and radios** are replaced or restyled, because CSS
  cannot reach the browser's spin buttons or calendar.
- **Control shape settings** (control corners, field borders, button borders) are this app's own
  for now: `controls.toml` beside the app's `appearance.toml`, rendered by `web/controls.py` and
  appended to `/api/theme.css`. Rejected: editing the vendored kit copy, which must stay identical
  to the library.
- **Borders below 3:1 are allowed, with a note.** theme-kit decision D7 kept control borders at 3:1
  always. The owner asked for control over them, so Subtle and None exist, Settings says they are
  below the guideline, and more contrast (the setting or the system's request) restores the full
  border. Checkboxes and radios always keep it.

## Consequences
- This reverses the kit research's "component tokens stay in each app" (04, section 5) for
  controls. Moving the folder and the three system variables into theme-kit is the open follow-up.
- The defaults (Match, Strong, None) reproduce the previous look, apart from the controls the
  browser used to draw.
