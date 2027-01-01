---
id: 2027-01-02-undo-for-what-is-easily-regretted
title: Undo for what is easily regretted
date: 2027-01-02
kind: decision
summary: Renames, moved archives, review decisions, resets, lists and download filters have Undo; the API key, pins, imports and downloads do not.
tags: [ui]
decided-by: agent
---

# Undo for what is easily regretted

## Context
The owner asked for Undo in every app wherever it is reasonable and can be added cleanly, in familiar words. Which
actions get it is the agent's choice.

## Decision
| Action | Undo | How |
|---|---|---|
| Account renamed, archive moved, review decision | Yes | The backend puts the old value back and refuses when it has changed since (`was` in the request); twice is harmless |
| Account order and colors reset | Yes | Refused when either was set again since |
| Columns reset | Yes, as in Spotify Memoir | Kept by the page; the notification closes with it |
| Archives taken off the list before importing | Yes | Kept by the page, with the names typed |
| Filter of a download replaced (All, None, Defaults), conditions removed | Yes | Kept by the page; refused when the filter has changed since |
| API key removed | No | A secret, never kept |
| Stopping a download | No | Starting again continues |
| Pins, filters, selections, sorting, Preferences | No | The control itself takes it back |
| Import, rebuild, reading lists, download, backup | No | They only add, or compute the same again. Imports and accounts cannot be removed in the app |

The Undo button in the review table is the kit's `UndoButton`.
