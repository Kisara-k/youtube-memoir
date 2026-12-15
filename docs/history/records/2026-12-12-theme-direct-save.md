---
id: 2026-12-12-theme-direct-save
title: Appearance changes save at once; the preview path is removed
date: 2026-12-12
kind: decision
summary: Settings customization no longer previews unsaved CSS and commits after 0.4 s; each click saves its override, as VS Code's Settings editor does
tags: [ui, settings]
decided-by: owner
owner-words: "yes" (2026-12-12)
related: [2026-12-12-theme-kit-2]
commits: []
---

# Appearance changes save at once; the preview path is removed

Refines [2026-12-12-theme-kit-2](2026-12-12-theme-kit-2.md).

## Decision
Each customization click now saves its override straight away. Removed: `POST /api/theme/preview`,
the unsaved-draft state, the 0.4 s commit timer and the injected preview stylesheet.

## Why
The preview path came from a design review finding that assumed drag controls writing many times a
second. This page has none: presets and segmented buttons are single clicks, and the color picker
applies on confirm. None of the researched apps separates preview from saving; VS Code's Settings
editor writes straight away. The theme-kit research (`Tooling/ui-theming/research/05`, "Revisited
after the pilot") records the reasoning. If a continuous control is added later, it needs its own
preview again.
