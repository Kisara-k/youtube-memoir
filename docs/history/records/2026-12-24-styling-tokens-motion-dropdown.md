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

## What changed on screen
"Before" is what the owner saw: Windows animation effects are off there, so almost nothing in the app moved.

| What | Before | Now | Why |
|---|---|---|---|
| Pressing something clickable | Buttons moved down 1 px; most other things did nothing | It shrinks: 3% for buttons, toggles, chips, menu and list items, 10% for small things such as checkboxes and color circles | Shows the press registered before the result appears |
| Mouse over color circles, link icons and slider handles | Circles got brighter, link icons did nothing, handles grew 15% | All grow 10%; circles and link icons also get brighter | They have no background to highlight, so size shows they can be clicked |
| Mouse leaving a highlighted item | Highlight vanished at once | Highlight fades out in 0.15 s | Moving across a list no longer flickers |
| Mouse over a sidebar link | Same shade as the current page | Fainter shade than the current page | The current page stays recognizable |
| Picking a toggle option, sidebar page or Overview figure | Highlight jumped | Highlight slides there in 0.25 s | Shows what changed, from where to where |
| Chosen toggle option's text | Bolder than the others | Same weight as the others | The text no longer shifts when chosen |
| Switches, checkboxes, radio buttons | The knob slid and the mark grew in | The same with a slight bounce, and a switch's knob stretches while held | Shows the press registered |
| Dragging a slider | Handle 15% bigger | Handle 20% bigger with a pale circle around it | Shows the handle is held |
| Pressing a number field's arrow | The button changed color | The arrow also moves 2 px up or down | Shows which way the number went |
| Menus, dropdowns, calendar, tooltips, notifications | Appeared at once | Fade in while growing slightly, under 0.2 s; notifications also slide out | Shows where they came from |
| Moving from one tooltip to the next | Waited 0.35 s each time | The next shows at once | Reading several in a row has no waiting |
| Dropdowns | Drawn by the browser | The app's own; the playlist one can be searched | The owner asked for one custom dropdown everywhere |
| Bars behind the Overview lists | Changed length at once | Change length over 0.3 s | Shows how the ranking moved |
| Keyboard or text focus | A ring beside the control's own border, which looked like two borders | One line on every control | The owner saw a double border; the same problem was on buttons, checkboxes, switches and color circles |
| Preferences number fields | Uneven widths, columns not lined up | Same width, two columns | The owner asked for aligned columns |

Corrected the same day, after comparing screenshots of both versions: switches, checkboxes and radio
buttons were already animated; a "Download options" row was removed because the two versions are
pixel-identical; dialogs are styled but the app opens none.

Tried and removed the same day, both rejected by the owner:
- Text fields that brightened under the mouse.
- Growing: color circles, link icons and slider handles by 10% under the mouse, slider handles by 20%
  while dragged. "There should be no growing of any of this." Circles and link icons still get brighter,
  and a dragged handle still has its pale circle.

## Owner's review (same day)
"Consistency above all else. When applying a change, like the same change should happen to everywhere,
so the similar issue exists." The first focus fix covered only text fields, and the first motion pass
skipped tags, list rows, menu items, download options, table headers and links. Both now apply
everywhere through shared rules, and the principle is in DESIGN.md, "Controls".

## Alternatives considered
- A Motion setting (Engram has one, on by default): left out because nothing new goes into Settings yet.
- View transitions or a measured indicator for the toggle bar: more code for the same result.

## Evidence
- Computed styles of 522 rules before and after the token move: 26 differences, all intended.
- Every focusable control on all twelve pages, focused in turn: one focus line each.
- The day chart drew one element per day and account. One path per account looks the same; the
  longest block when switching to days was then 0.14 s.

## Consequences
- **Open risk, not accepted by the owner:** someone who turned animations off for comfort still sees
  this short motion. A Motion setting, or `--ui-motion-scale: 0` under the media query, would fix it.
- Focus is now 1 px wide instead of 2, so it is less prominent for keyboard users. `--ui-focus-width` sets it.
- The kit is still a pilot here; `Libraries/theme-kit` is unchanged.
