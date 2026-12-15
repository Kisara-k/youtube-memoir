---
id: 2026-12-15-ui-kit-controls
title: Themed controls and control shape settings, piloted here as a copyable ui-kit
date: 2026-12-15
kind: decision
summary: No control is drawn by the browser any more; a ui-kit folder holds the control classes, component tokens and React controls; Settings uses wording from shipping apps, sliders for corner rounding and border strength, and applies everything at once
tags: [ui, design, settings]
decided-by: agent
related: [2026-12-12-theme-kit-2, 2026-12-12-theme-direct-save]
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
- **Corners and borders are continuous**: control corner rounding in px and three border strengths
  (panels, fields, buttons) as a share of the control border color. They are this app's own for
  now: `controls.toml` beside the app's `appearance.toml`, rendered by `web/controls.py` and
  appended to `/api/theme.css`. Rejected: editing the vendored kit copy, which must stay identical
  to the library.
- **Borders below 3:1 are allowed, silently.** theme-kit decision D7 kept control borders at 3:1
  always. The owner asked for control over them. Increase contrast (the setting or the system's
  request) restores the full field border, and checkboxes and radios always keep it.

## Settings redesign (same day, after the owner's review)
The first Appearance card used invented wording and named steps. The owner rejected it: "Contrast:
Standard / More", surface tints as color names, a "(this app)" heading, a 3:1 guideline note, and a
preview whose text size differed from the real controls. Decided by the owner: no guideline note,
ever; colors as swatches; research real apps before choosing wording or controls. Decided by the
agent from two research passes (sources in the ui-kit README):
- Wording from shipping apps: Increase contrast and Transparency effects as switches, Mode as
  System, Light, Dark, accent and background color as swatches.
- Sliders with an editable value for corner rounding and border strength. Precedent is thin
  (Vivaldi's Corner Rounding slider; Radix Themes, shadcn/ui and KDE use named steps), so the case
  rests on Microsoft's and Apple's slider guidance and on the live preview while dragging.
- Every setting applies at once, so the Preferences card lost its Save button (Microsoft, NN/g),
  and units moved from labels into the fields.
- One text size for every single-line control (`--ui-control-font-size`), which also makes the
  preview honest.
- This supersedes the theme-direct-save note that a continuous control needs its own preview:
  sliders preview through variables set on the page until the saved stylesheet arrives.

## Linked rows (same day, the owner's correction)
Corner rounding had one row for buttons and fields while border strength had separate rows. The
owner asked for the same rows in both groups and a link icon on Fields (to Panels) and Buttons (to
Fields), on by default, with a tooltip. `controls.toml` now has `field_corners` and `button_corners`
and a key left out means linked; older files load with the same look. A new install therefore has
field and button corners equal to the panel corners and borders equal to the panel border.

## Consequences
- This reverses the kit research's "component tokens stay in each app" (04, section 5) for
  controls. Moving the folder and the three system variables into theme-kit is the open follow-up.
- The defaults (Match, Strong, None) reproduce the previous look, apart from the controls the
  browser used to draw.
