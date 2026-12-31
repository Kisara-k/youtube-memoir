---
id: 2027-01-01-shared-parts-and-undo-from-theme-kit-5-13-0
title: Shared parts and Undo from theme-kit 5.13.0
date: 2027-01-01
kind: decision
summary: Search fields, notices, empty states, progress bars, dots and one-line text are the kit's; review decisions, moved archives and the account reset offer Undo.
tags: [ui, appearance, theme-kit]
decided-by: agent
related: [2026-12-27-density-font-text-size]
---

# Shared parts and Undo from theme-kit 5.13.0

## Context
The owner asked for every app to move to the current theme-kit, with the agent's judgment on what stays in the
app. The choices below are the agent's.

## Decision
| What | Before | Now | Why |
|---|---|---|---|
| Search in library tables and the playlist picker | own icon and padding around an input | `<SearchField>` | Same field in every app; Escape and a button clear it |
| Error boxes, notices, warnings | `.error-box`, `.notice`, `Warning` | `Notice` in `components/ui.tsx`, on the kit's `.notice` | One look, with an icon for the kind |
| Empty state, dots, one-line text, small notes, download and watched bars | own rules | `.empty`, `.dot`, `.truncate`, `.hint`, `.progress-bar` | Same thing, same style; bars are 4 px instead of 6 |
| Overall download bar | 10 px | 10 px, kept | It is the main item of that card |
| Start button, number field in a download choice | could get lower than their text | never lower than their text | Text stuck out at the densest levels |
| Account names in narrow columns, channel handles | cut without a sign, or under the "Subscribed" badge | end in an ellipsis | Layout check |
| Accounts table on Imports | at least 720 px | wider with the text size, then scrolls | Headers ran into each other |
| Review decision, archive moved to another account, account order and colors reset | no notification | a notification with Undo | Each already had a way back |

Kept: sidebar links, data tables, charts and account splits, skeletons, the drop zone, download choices.

## Consequences
Removing the API key has no Undo: the key is never kept or shown again.
