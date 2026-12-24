---
id: 2026-12-24-animations-setting
title: Animations setting, and number field arrows that mirror each other
date: 2026-12-24
kind: decision
summary: Settings has Animations (System, On, Off); System follows Windows, so reduced motion turns motion off; step arrows are placed from their own edges
tags: [ui, design, settings]
decided-by: owner
owner-words: "Just like how there is a setting for mode which has system, light and dark, below that add animations that also says system on and off." (2026-12-24)
related: [2026-12-24-styling-tokens-motion-dropdown]
---

# Animations setting, and number field arrows that mirror each other

## Context
The owner: "Just like how there is a setting for mode which has system, light and dark, below that add
animations that also says system on and off." And on the number field's arrows: "Make sure like they're
both equally and symmetrically placed."

## Decision

| What | Before | Now | Why |
|---|---|---|---|
| Animations setting | None; motion always played, even with Windows' Animation effects off | System, On, Off, below Mode; System is the default | The owner asked for it |
| Animations off | Not possible | Nothing moves, fades or changes size; colors still answer hover and press | Off has to mean off |
| Number field arrows | The upper one could sit up to a pixel closer to its edge | Both the same distance from their own edge | The owner saw the uneven gap |
| Pressing an arrow | It moved 2 px | It moves 1 px, both arrows alike | 2 px took it nearly to the border |

This replaces "Control feedback stays on under `prefers-reduced-motion`" in the related record and closes
its open risk.

Chosen by the agent: Animations is saved in `controls.toml` with the corners and borders, is not part of a
preset, and Reset keeps it, because it is how the app behaves and not a look.

## Cause of the uneven arrows
Each arrow was a small icon centered in its half of the field. At 125% scaling the halves are not whole
pixels, and rounding moved one icon and not the other. Now one hangs from the top edge and one from the
bottom, in a box whose height is a multiple of 4 px (whole pixels at 125, 150 and 175%).

## Evidence
- Difference between the two gaps, in screen pixels, at 100, 125, 150, 175 and 200% scaling and ten
  vertical positions each. Before: up to 0.77 at 125% (100 and 125% measured). After: 0.05 or less, both field sizes.
- `--t-motion` 1 and 0, and unset with the browser forced to reduced motion: on, off, off.

## Consequences
- Someone with Windows' Animation effects off sees no motion until they choose On.
