---
id: 2026-12-24-transparency-setting
title: Transparency effects is System, On or Off, like Animations
date: 2026-12-24
kind: decision
summary: Transparency effects sits below Animations with System, On, Off; System follows Windows, On wins over it; a preset's material no longer decides
tags: [ui, design, settings]
decided-by: owner
owner-words: "just like animations, use that like transparency effects system on or off, the same thing as animations. So by default, it's set to system." (2026-12-24)
related: [2026-12-24-animations-setting, 2026-12-15-presets]
---

# Transparency effects is System, On or Off, like Animations

## Decision

| What | Before | Now | Why |
|---|---|---|---|
| Transparency effects | A switch below Increase contrast, locked while Windows has transparency off | System, On, Off, below Animations; System is the default | The owner asked for the same choice as Animations |
| On, with Windows' transparency off | Not possible | See-through panels | On has to mean on |

Chosen by the agent:
- It is saved in `controls.toml`, is not part of a preset, and Reset keeps it, the same as Animations.
- It alone decides between see-through and solid panels. The kit's `material`, which presets carry, is
  ignored here, or System could still show solid panels with Windows' transparency on. So Graphite no
  longer brings solid panels.
- An earlier "off" on the old switch is not carried over: the default is System, as the owner said.
- Increase contrast and Windows contrast themes still give solid panels, even with On.

## How
The browser also reports Windows' setting (`prefers-reduced-transparency`), so for On the app drops that
condition from the stylesheet the kit renders (`web/controls.py`, `keep_glass`). The vendored kit is unchanged.
