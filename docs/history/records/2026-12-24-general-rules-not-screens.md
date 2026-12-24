---
id: 2026-12-24-general-rules-not-screens
title: A UI request is a general rule, made once in the kit
date: 2026-12-24
kind: decision
summary: Feedback about one screen becomes a shared rule or part in ui-kit that every screen uses; toggle bars, label rows, linked sliders and color circles moved there
tags: [ui, design]
decided-by: owner
owner-words: "The changes should apply generally and as general principles, not for the specific interface I pointed out." (2026-12-24)
related: [2026-12-24-styling-tokens-motion-dropdown, 2026-12-24-animations-setting, 2026-12-24-transparency-setting]
---

# A UI request is a general rule, made once in the kit

## Decision
A request that points at one screen is read as a rule for everything of the same kind. It is made once, in
`frontend/src/ui-kit`, and every screen uses that. A page holds only what it shows and saves.

## What moved
The earlier changes were checked for anything that worked on one screen or was written more than once.

| What | Before | Now |
|---|---|---|
| Toggle bars | The same markup written out in 12 places | `ToggleBar`; Day, Week, Month, Year is one `GranularityToggle` |
| Controls on one left edge | Markup and styles of the Appearance card | `FieldRow`, width in `--ui-label-width` |
| Linked sliders that move together | Code for the six Appearance sliders | `LinkedSliders`, for any property and any number of rows |
| Color circles | App styles | Kit styles |
| Fade out, shrink when pressed | Lists of this app's class names | Every button, link and checkbox by default; `.pressable` for other rows, tiles and tags |
| Grow on hover | Repeated per control | One rule |
| Sliding highlight | Named the sidebar and Overview | Any `.glide` group, from `aria-pressed` or `aria-current` |
| Focus line around bare links | A list of link classes | Every link without a surface |

Already shared before: tokens, the focus line, dropdowns, number fields, tooltips, Animations, Transparency.

## Evidence
Position, size and 14 style values of every link, button, field and card on all twelve pages, before and
after: the same, apart from an unused transition on the number field arrows.

With Increase contrast on, a linked Buttons border now shows 100%, which is what it already had.
