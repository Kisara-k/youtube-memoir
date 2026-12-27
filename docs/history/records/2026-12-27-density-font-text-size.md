---
id: 2026-12-27-density-font-text-size
title: Density, Font and Text size from theme-kit 5.2.0
date: 2026-12-27
kind: decision
summary: Appearance gains Density, Font and Text size; heights, titles and chart labels follow them; no Zoom, the browser does it.
tags: [ui, appearance, theme-kit]
decided-by: agent
---

# Density, Font and Text size from theme-kit 5.2.0

## Context
The owner asked for these settings, and Zoom in desktop apps, in every app that uses theme-kit. The choices
below are the agent's.

## Decision
| What | Before | Now | Why |
|---|---|---|---|
| Appearance | theme-kit 5.0.1 | theme-kit 5.2.0: Density, Font, Text size; no Zoom | Owner asked for the settings; a browser already zooms |
| Ranked rows, Overview rows and header, wrapped table header | fixed 40, 42, 24, 44 px | app tokens, 4 to 6 px lower in compact | Compact shrinks fixed heights |
| Sidebar width | 216 px | 216 px, wider from text size 114% | "Imports and accounts" wrapped onto the next entry at 130% |
| Small text lines in cells | 18 px | 18 px times the text size | Text did not fit its line |
| Page title, empty state title, small group labels | own sizes | title roles of the kit (empty state 15 to 17 px) | Same thing, same style in every app |
| Chart axis labels and their margins | sized for 11 px text | follow the Text size setting | Labels collided |
| Video detail title | 20 px | 22 px (page title role) | It is the page's main item |
| Your comments, On your lists headings, picker groups | 12 px | 11 px group role | One style for group labels |
| Label on a thumbnail | own 10 px token | --ui-text-2xs (10.5 px) | Text sizes come from the kit |
| Tags, account rows for touch, download choice fields, Start button | fixed 22, 44 and 46, 24, 36 px | app tokens, lower in compact | Compact shrinks fixed heights |

## Evidence
`scripts/verify.ps1` passed. Headless Edge on a synthetic library, 1280 px wide: every screen at
comfortable, compact and compact with text size 130%; compact 130% also at 1024 px. The Appearance card has
no Zoom row and Ctrl with plus, minus and 0 is left to the browser.

## Consequences
Still open, in theme-kit (`web/ui`): the date field stays 132 px wide, so `YYYY-MM-DD` is cut at text size
130%; badge heights do not follow the text size; the number field's unit is cut by a few pixels.
Narrow library tables still cut some cells, more so at large text.
