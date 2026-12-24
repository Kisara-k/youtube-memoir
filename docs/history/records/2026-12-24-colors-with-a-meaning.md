---
title: Colors with a meaning are one value each, in the library
date: 2026-12-24
kind: decision
summary: Error, warning, success and information colors are values in theme-kit's tokens.css, named by what they say; charts and accounts keep their own colors
tags: [ui, design]
decided-by: owner
owner-words: "Don't call it red. Instead, call it like what it's used for. ... I should be able to tell you to just change the value in the that one CSS, and it's you no longer see that red thing anywhere." (2026-12-24)
related: [2026-12-24-appearance-from-theme-kit-4]
---

# Colors with a meaning are one value each, in the library

## Decision

| What | Before | Now | Why |
|---|---|---|---|
| Error, warning, success, information | Calculated by theme-kit's Python code, `--t-danger` and so on | Values at the top of the library's `tokens.css`, `--ui-danger` and so on | The owner wants to change one value and see it everywhere |

Chosen by the agent:
- The names danger, warning, success and info. Primer, Atlassian and Carbon name these colors by meaning too.
- Chart series and account colors stay this app's own: they tell accounts apart and say nothing about errors.
  One of the eight is red.

## Checked
With `--ui-danger-color` set to violet in the page, nine pages showed no red except account colors, chart
series and the Rose color to pick.
