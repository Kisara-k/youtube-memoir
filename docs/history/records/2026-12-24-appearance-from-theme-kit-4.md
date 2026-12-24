---
title: The controls and the Appearance card come from theme-kit 4
date: 2026-12-24
kind: decision
summary: The ui-kit pilot moved into the shared library; every setting on the Appearance card is part of a preset; app-only tokens are in the app's own file
tags: [ui, design, settings, architecture]
decided-by: owner
owner-words: "No, everything visible in settings should be part of the preset. ... Then take these into the library" (2026-12-24)
related: [2026-12-24-general-rules-not-screens, 2026-12-24-transparency-setting, 2026-12-15-ui-kit-controls, 2026-12-15-presets]
---

# The controls and the Appearance card come from theme-kit 4

## Decision

| What | Before | Now | Why |
|---|---|---|---|
| Presets | Seven of the settings | All twelve on the card | The owner: everything visible in settings is part of the preset |
| `controls.toml` | Corners, borders, animations and transparency | Gone; all settings are in `appearance.toml` | One place, so a preset can hold them |
| `frontend/src/ui-kit` | This app's folder | `frontend/src/theme-kit/ui`, a copy of the library | The other apps use the same controls |
| Shared and app-only tokens | One file | The kit's `ui/tokens.css`, and `styles/tokens.css` here | A copy of the library must stay unchanged to be updated |

The owner approved the changes as a whole. Chosen by the agent: two token files and not one, the `--app-`
prefix, that applying a built-in preset also sets mode and contrast, and that an old `controls.toml` is
taken over once and kept as `controls.v2.toml`.

## Evidence
All twelve pages before and after, at the same settings: no difference in position, size, color, border or
motion of any control.
