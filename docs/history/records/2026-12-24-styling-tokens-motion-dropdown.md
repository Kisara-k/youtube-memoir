---
id: 2026-12-24-styling-tokens-motion-dropdown
title: One file for styling values, motion in every control, one custom dropdown
date: 2026-12-24
kind: decision
summary: Repeatable styling lives in ui-kit/tokens.css; controls answer hover, press and choice with short motion, also under reduced motion; no native select is left
tags: [ui, design]
decided-by: agent
related: [2026-12-15-ui-kit-controls]
commits: [68b4d43]
---

# One file for styling values, motion in every control, one custom dropdown

## Context
The owner asked for every repeatable styling detail in one shared place, with nothing new in
Settings yet, for more motion and affordance based on research and on Engram's look-and-feel work,
for the custom dropdown everywhere and never the built-in one, and for aligned Preferences fields.
How to do each was left to the agent.

## Decision
- **`ui-kit/tokens.css`** holds every repeatable value. The app's own alias layer
  (`styles/tokens.css`) is gone.
- **Dropdowns are `Select` and `Combobox`**, one component with and without search. This replaces the
  2026-12-15 choice of real `<select>` elements, which opened without the kit's motion and stayed
  native in Firefox. Cost: the keyboard handling is now ours.
- **The gliding highlight is CSS anchor positioning**, with no measuring in JavaScript. Browsers
  without `anchor-scope` get the previous fixed highlight.
- **Control feedback stays on under `prefers-reduced-motion`**; only loops stop. The old rule removed
  every transition, and the owner's Windows has animation effects off, so no motion would ever show.

## Alternatives considered
- A Motion setting (Engram has one, on by default): left out because nothing new goes into Settings yet.
- View transitions or a measured indicator for the toggle bar: more code for the same result.

## Evidence
- Computed styles of 522 rules before and after the token move: 26 differences, all intended.
- The day chart drew one element per day and account. One path per account looks the same; the
  longest block when switching to days was then 0.14 s.

## Consequences
- **Open risk, not accepted by the owner:** someone who turned animations off for comfort still sees
  this short motion. A Motion setting, or `--ui-motion-scale: 0` under the media query, would fix it.
- The kit is still a pilot here; `Libraries/theme-kit` is unchanged.
